
from django.shortcuts import render, redirect, get_object_or_404


from django.utils.text import slugify
from django.contrib import messages

from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType


from django.views.decorators.http import require_POST

import json

from django.core.paginator import Paginator


from django.utils import timezone
from django.utils.translation import gettext as _

from ..services.achievements import update_achievements_after_product_creation
from .security_helpers import ensure_nsfw_access

from django.db import transaction, connection

from django.db.models import (
    Count, Avg, Q, F, Subquery, 
    OuterRef, IntegerField,
)
from django.db.models.functions import Coalesce
from django.db.models.expressions import OrderBy


from django.conf import settings

from io import BytesIO


from django.http import (
    HttpResponse, FileResponse,
    HttpResponseRedirect, 
    HttpResponseForbidden, 
)

from django.urls import reverse

from ..purchase import process_purchase



from ..forms import (
    TextProductForm, NSFW_CATEGORY_VALUES
)

from .profile import get_template_limit_state, notify_user

from ..models import (
    TextProductOrder, TextProduct,
    TextProductRating, VIPSubscription,
    CreationTemplateBalance,
    CopyrightRecord, DeviceAccount,
    CreationQuotaLog, Notification,
)

SEPARATOR = "\n\n---PAGEBREAK---\n\n"


def get_copyright_record_for(obj):

    if obj is None or not getattr(obj, "pk", None):
        return None

    ct = ContentType.objects.get_for_model(obj.__class__)
    return (
        CopyrightRecord.objects
        .filter(content_type=ct, object_id=obj.pk)
        .order_by("created_at")
        .first()
    )


def split_into_pages(text: str, target_chars: int = 1800):
    parts = []
    buf = []
    count = 0
    for para in text.split("\n\n"):
        if count + len(para) + 2 > target_chars and buf:
            parts.append("\n\n".join(buf).strip())
            buf, count = [], 0
        buf.append(para)
        count += len(para) + 2
    if buf:
        parts.append("\n\n".join(buf).strip())
    # пустые уберём
    return [p for p in parts if p]

def annotate_priority_by_popularity(qs, user_field: str = "owner"):

    vip_boost_sq = (
        VIPSubscription.objects
        .filter(
            user_id=OuterRef(f"{user_field}__id"),
            end_at__gt=timezone.now()
        )
        .select_related("plan")
        .order_by("-plan__popularity_boost", "-end_at")
        .values("plan__popularity_boost")[:1]
    )

    return (
        qs.select_related(f"{user_field}__profile")
          .annotate(
              owner_pop=Coalesce(F(f"{user_field}__profile__popularity"), 0),
              vip_boost=Coalesce(Subquery(vip_boost_sq, output_field=IntegerField()), 0),
          )
          .annotate(priority=F("owner_pop") + F("vip_boost"))
    )

def spend_template_for_creation(user):

    with transaction.atomic():
        balance_obj = CreationTemplateBalance.get_for_user(user)
        if balance_obj.balance <= 0:
            raise ValueError("Недостаточно шаблонов для создания продукта.")
        balance_obj.balance = F("balance") - 1
        balance_obj.save(update_fields=["balance"])
        balance_obj.refresh_from_db()
        return balance_obj.balance


def _same_owner_by_device(user1, user2) -> bool:
    return DeviceAccount.have_common_device(user1, user2)


@login_required
def edit_text_product(request, pk):
    prod = get_object_or_404(
        TextProduct,
        pk=pk,
        owner=request.user,
        status__in=[TextProduct.Status.DRAFT, TextProduct.Status.REJECTED]
    )

    if request.method == 'POST':
        form = TextProductForm(request.POST, instance=prod, user=request.user)
        if 'save_later' in request.POST:
            if form.is_valid():
                form.save(owner=request.user)
                messages.success(request, "Черновик обновлён.")
                return HttpResponseRedirect(reverse('portfolio') + '#drafts')
            return render(request, 'add_text_product.html', {'form': form, 'is_edit': True, 'product': prod}, status=400)

        if 'submit_review' in request.POST:
            if form.is_valid():
                prod = form.save(owner=request.user)
                prod.submit_for_review()
                notify_user(
                    user=request.user,
                    request=request,
                    title="Продукт отправлен на модерацию",
                    message_text=f"Ваш текстовый продукт «{prod.title}» отправлен на проверку.",
                    level=Notification.Level.INFO,
                    category=Notification.Category.MODERATION,
                    delivery_mode=Notification.DeliveryMode.BOTH,
                    link=reverse('portfolio') + '#pending',
                )
                return HttpResponseRedirect(reverse('portfolio') + '#pending')
            return render(request, 'add_text_product.html', {'form': form, 'is_edit': True, 'product': prod}, status=400)

        return render(request, 'add_text_product.html', {'form': form, 'is_edit': True, 'product': prod}, status=400)

    initial = {
        'content': prod.decrypt_content() or '',
        'pages_meta': json.dumps(getattr(prod, "pages_meta", []) or [], ensure_ascii=False),
    }
    form = TextProductForm(instance=prod, initial=initial, user=request.user)
    return render(request, 'add_text_product.html', {'form': form, 'is_edit': True, 'product': prod})


@login_required
@require_POST
def submit_text_product(request, pk):
    prod = get_object_or_404(
        TextProduct,
        pk=pk,
        owner=request.user,
        status=TextProduct.Status.DRAFT,
    )

    prod.submit_for_review()

    notify_user(
        user=request.user,
        request=request,
        title="Продукт отправлен на модерацию",
        message_text=f"Ваш текстовый продукт «{prod.title}» отправлен на проверку.",
        level=Notification.Level.INFO,
        category=Notification.Category.MODERATION,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/portfolio/",
    )
    return redirect("portfolio")


@login_required
def owner_text_product(request, pk: int):

    product = get_object_or_404(TextProduct, pk=pk, owner=request.user)

    content = product.decrypt_content()

    sales_count = TextProductOrder.objects.filter(
        product=product,
        status__in=[TextProductOrder.Status.HELD, TextProductOrder.Status.COMPLETED],
    ).count()
    avg_rating = product.ratings.aggregate(avg=Avg('rating'))['avg']
    can_edit    = product.status in [TextProduct.Status.DRAFT, TextProduct.Status.REJECTED]
    can_submit  = product.status == TextProduct.Status.DRAFT
    can_stop = (
        product.status == TextProduct.Status.APPROVED
        and product.is_active
        and not getattr(product, "auto_hidden_by_reports", False)
    )

    can_resume = (
        product.status == TextProduct.Status.APPROVED
        and not product.is_active
        and not getattr(product, "auto_hidden_by_reports", False)
    )
    can_delete  = True

    urls = {
        'edit':          reverse('edit_text_product', kwargs={'pk': product.pk}),
        'submit':        reverse('submit_text_product', kwargs={'pk': product.pk}),
        'stop_sale':     reverse('stop_sale_text_product', kwargs={'pk': product.pk}),
        'resume_sale':   reverse('resume_sale_text_product', kwargs={'pk': product.pk}),
        'delete':        reverse('delete_text_product', kwargs={'pk': product.pk}),
        'ack_reject':    reverse('acknowledge_rejection', kwargs={'pk': product.pk}),
        'public_preview':reverse('public_view_text_product', kwargs={'product_id': product.pk}),
    }

    context = {
        'product': product,
        'content': content,
        'sales_count': sales_count,
        'avg_rating': avg_rating,
        'can_edit': can_edit,
        'can_submit': can_submit,
        'can_stop': can_stop,
        'can_resume': can_resume,
        'can_delete': can_delete,
        'urls': urls,
        'quality': product.quality,
        'uniqueness': product.uniqueness,
        'spelling': product.spelling,
        'blocked_until': product.blocked_until,
        'block_reason': product.block_reason,
        'rejection_reason': product.rejection_reason,
        'copyright_record': get_copyright_record_for(product),
    }
    return render(request, 'text_products/owner_panel.html', context)


@login_required
def download_text(request, product_id):
    tp = get_object_or_404(TextProduct, pk=product_id)

    nsfw_block = ensure_nsfw_access(
        request,
        tp,
        owner_id=tp.owner_id,
    )
    if nsfw_block:
        return nsfw_block

    access = tp.get_access_state(request.user)

    if not access["has_access"]:
        return HttpResponseForbidden("Недоступно для скачивания")

    if tp.is_deleted and not (access["is_owner"] or access["is_staff"]):
        return HttpResponseForbidden("Продукт удалён")

    content = tp.decrypt_content() or ""
    buf = BytesIO(content.encode("utf-8"))

    safe_title = slugify(tp.title) or f"text-{tp.id}"
    fname = f"{safe_title}.txt"

    return FileResponse(buf, as_attachment=True, filename=fname)


@login_required
def read_text_product(request, product_id):
    product = get_object_or_404(TextProduct, id=product_id)

    nsfw_block = ensure_nsfw_access(
        request,
        product,
        owner_id=product.owner_id,
    )
    if nsfw_block:
        return nsfw_block

    access = product.get_access_state(request.user)

    if not access["has_access"]:
        messages.error(request, "У вас нет доступа к этому текстовому продукту.")
        return redirect("public_view_text_product", product_id=product.id)

    decrypted_content = product.decrypt_content() or ""

    pages = decrypted_content.split(SEPARATOR) if decrypted_content else [""]
    pages = [p for p in pages if p is not None]

    if not pages:
        pages = [""]

    try:
        start_page = int(request.GET.get("page", "1"))
    except (TypeError, ValueError):
        start_page = 1

    start_page = max(1, min(start_page, len(pages)))

    return render(request, "text_reader.html", {
        "product": product,
        "pages_json": json.dumps(pages, ensure_ascii=False),
        "pages_count": len(pages),
        "start_page": start_page,
    })



@login_required
@require_POST
def delete_text_product(request, pk):
    prod = get_object_or_404(TextProduct, pk=pk, owner=request.user)

    prod.is_active = False
    prod.is_deleted = True
    prod.save(update_fields=['is_active', 'is_deleted'])

    notify_user(
        user=request.user,
        request=request,
        title="Продукт удалён",
        message_text=f"«{prod.title}» был удалён.",
        level=Notification.Level.WARNING,
        category=Notification.Category.SYSTEM,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link=reverse('portfolio') + '?tab=drafts',
    )
    return redirect(reverse('portfolio') + '?tab=drafts')


@login_required
@require_POST
def stop_sale_text_product(request, pk):
    prod = get_object_or_404(TextProduct, pk=pk, owner=request.user)
    if prod.status != TextProduct.Status.APPROVED:
        messages.error(request, "Можно приостанавливать только одобренные продукты.")
        return redirect(reverse('portfolio') + '?tab=on_sale')

    prod.is_active = False
    prod.save(update_fields=['is_active'])

    notify_user(
        user=request.user,
        request=request,
        title="Продажа продукта приостановлена",
        message_text=f"«{prod.title}» снят с продажи.",
        level=Notification.Level.INFO,
        category=Notification.Category.SYSTEM,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link=reverse('portfolio') + '?tab=on_sale',
    )
    return redirect(reverse('portfolio') + '?tab=on_sale')


@login_required
@require_POST
def resume_sale_text_product(request, pk):
    prod = get_object_or_404(TextProduct, pk=pk, owner=request.user)

    if prod.status != TextProduct.Status.APPROVED:
        messages.error(request, "Можно возобновлять продажу только одобренных продуктов.")
        return redirect(reverse('portfolio') + '?tab=on_sale')

    if getattr(prod, "auto_hidden_by_reports", False):
        messages.error(
            request,
            "Этот продукт временно скрыт системой репортов и не может быть возвращён в продажу владельцем."
        )
        return redirect(reverse('portfolio') + '?tab=on_sale')

    prod.is_active = True
    prod.save(update_fields=['is_active'])

    notify_user(
        user=request.user,
        request=request,
        title="Продажа продукта возобновлена",
        message_text=f"«{prod.title}» снова доступен для покупки.",
        level=Notification.Level.SUCCESS,
        category=Notification.Category.SYSTEM,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link=reverse('portfolio') + '?tab=on_sale',
    )
    return redirect(reverse('portfolio') + '?tab=on_sale')


@login_required
@require_POST
def acknowledge_rejection(request, pk):
    prod = get_object_or_404(
        TextProduct,
        pk=pk,
        owner=request.user,
        status=TextProduct.Status.REJECTED,
    )
    prod.status = TextProduct.Status.DRAFT
    prod.rejection_reason = ""
    prod.is_active = False
    prod.save(update_fields=["status", "rejection_reason", "is_active"])
    notify_user(
        user=request.user,
        request=request,
        title="Продукт возвращён в черновики",
        message_text="Причина отказа принята, продукт переведён в черновики для доработки.",
        level=Notification.Level.INFO,
        category=Notification.Category.MODERATION,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/portfolio/",
    )
    return redirect("portfolio")



@login_required
def public_view_text_product(request, product_id):
    product = get_object_or_404(TextProduct, pk=product_id)

    nsfw_block = ensure_nsfw_access(
        request,
        product,
        owner_id=product.owner_id,
    )
    if nsfw_block:
        return nsfw_block

    if product.owner_id == request.user.id:
        return redirect("owner_text_product", pk=product.id)

    access = product.get_access_state(request.user)

    if not access["has_access"]:
        if product.is_deleted:
            from django.http import Http404
            raise Http404("Этот продукт был удален.")

        if (
            product.status != TextProduct.Status.APPROVED
            or not product.is_active
            or getattr(product, "auto_hidden_by_reports", False)
        ):
            from django.http import Http404
            raise Http404("Продукт недоступен.")

    decrypted_content = product.decrypt_content() if access["has_access"] else None

    avg_rating = product.ratings.aggregate(avg=Avg("rating"))["avg"]
    user_rating = (
        TextProductRating.objects
        .filter(product=product, user=request.user)
        .values_list("rating", flat=True)
        .first()
    )

    keywords = [k.strip() for k in (product.keywords or "").split(",") if k.strip()]
    pages_meta = getattr(product, "pages_meta", []) or []
    pages_meta_json = json.dumps(pages_meta, ensure_ascii=False)
    seconds_to_autorelease = (
        access["escrow"].seconds_to_autorelease if access["escrow"] else None
    )
    return render(request, "view_text_product.html", {
        "product": product,
        "can_view_content": access["has_access"],
        "decrypted_content": decrypted_content,
        "keywords": keywords,
        "user_rating": user_rating,
        "avg_rating": avg_rating,
        "order": access["last_order"],
        "escrow": access["escrow"],
        "pages_meta_json": pages_meta_json,
        "has_purchased": access["has_completed_purchase"] or access["access_by_escrow"],
        "seconds_to_autorelease": seconds_to_autorelease,
        "CHAIN_ID": settings.CHAIN_ID,
        "ESCROW_ADDRESS": settings.ESCROW_CONTRACT_ADDRESS,
        "copyright_record": get_copyright_record_for(product),
    })



@login_required
def catalog_text_products(request):

    q        = (request.GET.get('q') or '').strip()
    cat      = (request.GET.get('cat') or '').strip()
    ccy      = (request.GET.get('ccy') or '').strip()

    nsfw_param = (request.GET.get('nsfw') or '').strip()
    nsfw = ""  # Explicit default for profiles with NSFW disabled.

    profile = getattr(request.user, "profile", None)
    nsfw_allowed = bool(profile and profile.show_nsfw and profile.nsfw_age_confirmed)

    if not nsfw_allowed and cat in NSFW_CATEGORY_VALUES:
        cat = ""
    else:
        if nsfw_param in ("", "1", "only"):
            nsfw = nsfw_param or "1"
        else:
            nsfw = "1"

    pmin_raw = (request.GET.get('price_min') or '').strip()
    pmax_raw = (request.GET.get('price_max') or '').strip()
    sort_ui  = (request.GET.get('sort') or 'new').strip()
    page_raw = (request.GET.get('page') or '1').strip()

    try:
        page = max(int(page_raw), 1)
    except ValueError:
        page = 1

    qs = (
        TextProduct.objects
        .filter(
            status=TextProduct.Status.APPROVED,
            is_active=True,
            is_deleted=False,
            auto_hidden_by_reports=False,
        )
        .select_related('owner__profile')
        .annotate(
            avg_rating=Avg('ratings__rating', distinct=True),
            ratings_count=Count('ratings', distinct=True),
        )
    )

    now = timezone.now()
    qs = qs.filter(Q(blocked_until__isnull=True) | Q(blocked_until__lte=now))

    if q:
        if connection.vendor == "sqlite":
            needle = q.casefold()
            ids = [pk for pk, title, keywords in qs.values_list("pk", "title", "keywords")
                   if needle in f"{title} {keywords or ''}".casefold()]
            qs = qs.filter(pk__in=ids)
        else:
            qs = qs.filter(Q(title__icontains=q) | Q(keywords__icontains=q))

    if cat:
        qs = qs.filter(category=cat)

    if ccy:
        qs = qs.filter(currency=ccy)

    if nsfw == "":
        qs = qs.filter(nsfw=False)
    elif nsfw == "only":
        qs = qs.filter(nsfw=True)

    def as_decimal(x):
        try:
            from decimal import Decimal
            d = Decimal(str(x))
            return d if d >= 0 else None
        except Exception:
            return None

    pmin = as_decimal(pmin_raw)
    pmax = as_decimal(pmax_raw)
    if pmin is not None:
        qs = qs.filter(price__gte=pmin)
    if pmax is not None:
        qs = qs.filter(price__lte=pmax)


    qs = annotate_priority_by_popularity(qs, user_field="owner")

    ORDER_MAP = {
        'new':        ('created_at', True),
        'price_asc':  ('price', False),
        'price_desc': ('price', True),
        'rating':     ('avg_rating', True),
    }
    field, desc = ORDER_MAP.get(sort_ui, ('created_at', True))

    if field == "avg_rating":
        qs = qs.order_by(
            OrderBy(F("avg_rating"), descending=desc, nulls_last=True),
            OrderBy(F("priority"), descending=True, nulls_last=True),
            OrderBy(F("created_at"), descending=True),
        )
    elif field == "price":
        qs = qs.order_by(
            OrderBy(F("price"), descending=desc),
            OrderBy(F("priority"), descending=True, nulls_last=True),
            OrderBy(F("created_at"), descending=True),
        )
    else:
        qs = qs.order_by(
            OrderBy(F("created_at"), descending=True),
            OrderBy(F("priority"), descending=True, nulls_last=True),
        )

    paginator = Paginator(qs, 24)
    page_obj  = paginator.get_page(page)

    categories = []

    raw_cats = TextProduct._meta.get_field("category").choices
    for item in raw_cats:
        if isinstance(item[1], (list, tuple)):
            for v, label in item[1]:
                if nsfw_allowed or v not in NSFW_CATEGORY_VALUES:
                    categories.append((v, label))
        else:
            v, label = item
            if nsfw_allowed or v not in NSFW_CATEGORY_VALUES:
                categories.append((v, label))

    currencies = list(TextProduct._meta.get_field('currency').choices)

    context = {
        'q': q, 'cat': cat, 'ccy': ccy, 'nsfw': nsfw,
        'pmin': pmin_raw, 'pmax': pmax_raw,
        'sort': sort_ui,
        'categories': categories,
        'currencies': currencies,
        'page': page_obj,
        'page_obj': page_obj,
        'products': page_obj.object_list,
    }
    return render(request, 'catalog_text_products.html', context)




@login_required
def add_text_product(request):
    user = request.user

    blocked, until, templates_left, remaining_seconds = get_template_limit_state(user)

    if request.method == "GET":
        if blocked and templates_left <= 0:
            messages.info(
                request,
                _("Создание продукта временно недоступно до окончания ограничения."),
            )
            return redirect("create_product_hub")

        form = TextProductForm(user=request.user)
        return render(request, "add_text_product.html", {
            "form": form,
            "blocked": blocked,
            "until": until,
            "remaining_seconds": remaining_seconds,
            "templates_left": templates_left,
        })

    if templates_left <= 0 and blocked:
        messages.error(
            request,
            _("Бесплатные шаблоны закончились. Дождитесь появления следующего или зайдите позже в мастерскую."),
        )
        return redirect("create_product_hub")

    draft_count = TextProduct.objects.filter(
        owner=user,
        status=TextProduct.Status.DRAFT,
        is_deleted=False,
    ).count()

    form = TextProductForm(request.POST, user=request.user)

    action_save = "save_later" in request.POST
    action_submit = "submit_review" in request.POST

    if not action_save and not action_submit:
        return render(request, "add_text_product.html", {
            "form": form,
            "blocked": blocked and templates_left <= 0,
            "until": until if (blocked and templates_left <= 0) else None,
            "remaining_seconds": remaining_seconds if (blocked and templates_left <= 0) else 0,
            "templates_left": templates_left,
        }, status=400)

    if action_save and draft_count >= 5:
        messages.error(
            request,
            _("У вас уже 5 черновиков — удалите старый, чтобы создать новый."),
        )
        return redirect("portfolio")

    if not form.is_valid():
        return render(request, "add_text_product.html", {
            "form": form,
            "blocked": False,
            "until": None,
            "remaining_seconds": 0,
            "templates_left": templates_left,
        }, status=400)

    try:
        with transaction.atomic():
            spend_template_for_creation(user)

            prod = form.save(owner=user, commit=False)
            if action_submit:
                prod.submit_for_review(commit=False)
            prod.save()

            CreationQuotaLog.objects.create(
                user=user,
                reason=CreationQuotaLog.Reason.TEXT_CREATED,
            )

    except ValueError:
        messages.error(request, _("Недостаточно шаблонов для создания продукта."))
        return render(request, "add_text_product.html", {
            "form": form,
            "blocked": False,
            "until": None,
            "remaining_seconds": 0,
            "templates_left": templates_left,
        }, status=400)

    update_achievements_after_product_creation(user)

    if action_submit:
        notify_user(
            user=request.user,
            request=request,
            title="Продукт отправлен на модерацию",
            message_text=f"Ваш текстовый продукт «{prod.title}» отправлен на проверку.",
            level=Notification.Level.INFO,
            category=Notification.Category.MODERATION,
            delivery_mode=Notification.DeliveryMode.BOTH,
            link=reverse("portfolio") + "#pending",
        )
        return HttpResponseRedirect(reverse("portfolio") + "#pending")

    messages.success(request, _("Черновик сохранён — вы можете закончить его позже."))
    return HttpResponseRedirect(reverse("portfolio") + "#drafts")




@login_required
def view_text_product(request, product_id):
    return public_view_text_product(request, product_id)



@login_required
@require_POST
def rate_text_product(request, product_id):
    product = get_object_or_404(
        TextProduct,
        id=product_id,
        status=TextProduct.Status.APPROVED,
        is_deleted=False,
    )

    access = product.get_access_state(request.user)
    if not (access["has_completed_purchase"] or access["access_by_escrow"]):
        messages.error(request, "Оценку может оставить только покупатель.")
        return redirect("public_view_text_product", product_id=product.id)

    try:
        rating_val = int(request.POST.get("rating"))
    except (ValueError, TypeError):
        messages.error(request, "Некорректная оценка.")
        return redirect("public_view_text_product", product_id=product.id)

    if not (1 <= rating_val <= 5):
        messages.error(request, "Оценка должна быть от 1 до 5.")
        return redirect("public_view_text_product", product_id=product.id)

    _, created = TextProductRating.objects.get_or_create(
        product=product,
        user=request.user,
        defaults={"rating": rating_val},
    )

    if created:
        messages.success(request, "Спасибо за вашу оценку!")
    else:
        messages.info(request, "Вы уже оценили этот продукт, изменить оценку нельзя.")

    return redirect("public_view_text_product", product_id=product.id)




@login_required
@require_POST
@transaction.atomic
def buy_text_product(request, product_id):
    product = get_object_or_404(
        TextProduct,
        pk=product_id,
        status=TextProduct.Status.APPROVED,
        is_active=True,
        is_deleted=False,
    )

    nsfw_block = ensure_nsfw_access(
        request,
        product,
        owner_id=product.owner_id,
    )
    if nsfw_block:
        return nsfw_block

    now = timezone.now()
    if product.blocked_until and product.blocked_until > now:
        messages.error(request, "Этот продукт временно недоступен для покупки.")
        return redirect("public_view_text_product", product_id=product.id)
    
    if product.owner_id == request.user.id:
        messages.error(request, "Вы не можете покупать собственный продукт.")
        return redirect("view_text_product", product_id=product.id)

    if _same_owner_by_device(request.user, product.owner):
        messages.error(
            request,
            "Покупка собственных продуктов с других аккаунтов на одном устройстве запрещена."
        )
        return redirect("view_text_product", product_id=product.id)

    existing = TextProductOrder.objects.filter(
        user=request.user, product=product
    ).order_by('-id').first()

    if existing:
        if existing.status == TextProductOrder.Status.REFUNDED:
            messages.info(request, "Этот продукт был возвращён. Повторная покупка недоступна. Если это ошибка — напишите в поддержку.")
        else:
            messages.info(request, "Вы уже совершали покупку этого продукта.")
        return redirect("public_view_text_product", product_id=product.id)

    result = process_purchase(request.user, TextProduct, product_id, currency=product.currency)

    if isinstance(result, HttpResponse):
        try:
            reason = result.content.decode('utf-8').strip()
        except Exception:
            reason = ""
        if result.status_code == 403 and reason:
            messages.error(request, reason)
        elif result.status_code == 403:
            messages.error(request, "Недостаточно средств или нет доступа к покупке.")
        else:
            messages.error(request, "Не удалось оформить покупку.")
        return redirect('public_view_text_product', product_id=product.id)

    if result is None:
        messages.info(request, "Вы уже купили этот продукт.")
        return redirect('public_view_text_product', product_id=product.id)

    notify_user(
        user=request.user,
        request=request,
        title="Покупка оформлена",
        message_text="Заказ на текстовый продукт оформлен, а средства зарезервированы в эскроу до подтверждения.",
        level=Notification.Level.SUCCESS,
        category=Notification.Category.PURCHASE,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/purchases/",
    )

    if product.owner_id != request.user.id:
        notify_user(
            user=product.owner,
            title="Новая продажа",
            message_text=f"Ваш текстовый продукт «{product.title}» был приобретён. Средства пока удерживаются в эскроу.",
            level=Notification.Level.SUCCESS,
            category=Notification.Category.SALE,
            delivery_mode=Notification.DeliveryMode.INBOX,
            link="/sales/",
        )

    return redirect('public_view_text_product', product_id=product.id)



