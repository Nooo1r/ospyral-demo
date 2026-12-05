
from django.shortcuts import render, redirect, get_object_or_404


import base64, uuid, json

from django.db.models import Max

from django.contrib import messages

from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType

from django.views.decorators.http import require_POST

from django.utils import timezone


from django.core.paginator import Paginator
from django.core.files.base import ContentFile

from django.utils.translation import gettext as _
from django.db.models.functions import Coalesce

from django.templatetags.static import static

from django.db import transaction

from django.db.models import (
    Avg, Q, F, 
    Subquery, Case, When,
    OuterRef, IntegerField,
)

from .profile import check_creation_quota, notify_user

from django.conf import settings


from decimal import Decimal, InvalidOperation



from PIL import Image, ImageOps
from io import BytesIO
import zipfile

from django.http import (
    HttpResponse, FileResponse,
    JsonResponse, 
    HttpResponseForbidden, 
    HttpResponseBadRequest
)

from django.urls import reverse

from ..purchase import process_purchase

from .security_helpers import ensure_nsfw_access

from ..forms import (
    ArtworkForm, ArtworkImageForm,
)

from ..services.achievements import update_achievements_after_product_creation

from ..models import (
    Currency, ArtworkOrder,
    ArtworkImage, Artwork,
    Escrow, VIPSubscription,
    CreationQuotaLog, ArtworkRating,
    CreationTemplateBalance, CopyrightRecord,
    UserProductCooldown, Notification,
)


COOLDOWN_ENABLED = True
def check_creation_cooldown(user):
    if getattr(user, 'is_staff', False):
        return (False, None)
    return UserProductCooldown.get_state(user)



def _to_dec_or_none(s):
    if s is None or str(s).strip() == "":
        return None
    try:
        return Decimal(str(s).strip())
    except (InvalidOperation, ValueError):
        return None


def _get_artwork_access_state(user, art):
    if not getattr(user, "is_authenticated", False):
        return {
            "is_owner": False,
            "is_staff": False,
            "has_completed_purchase": False,
            "access_by_escrow": False,
            "has_access": False,
            "last_order": None,
            "escrow": None,
            "seconds_to_autorelease": None,
        }

    is_owner = (art.owner_id == user.id)
    is_staff = getattr(user, "is_staff", False)

    has_completed_purchase = ArtworkOrder.objects.filter(
        user=user,
        artwork=art,
        status__in=[ArtworkOrder.Status.COMPLETED, ArtworkOrder.Status.RELEASED],
    ).exists()

    last_order = ArtworkOrder.objects.filter(user=user, artwork=art).order_by("-id").first()

    escrow = None
    access_by_escrow = False
    seconds_to_autorelease = None

    if last_order:
        ct = ContentType.objects.get_for_model(ArtworkOrder)
        escrow = Escrow.objects.filter(order_ct=ct, order_id=last_order.id).first()
        if escrow:
            access_by_escrow = (escrow.status == Escrow.Status.HELD)
            seconds_to_autorelease = escrow.seconds_to_autorelease

    has_access = is_owner or is_staff or has_completed_purchase or access_by_escrow
    return {
        "is_owner": is_owner,
        "is_staff": is_staff,
        "has_completed_purchase": has_completed_purchase,
        "access_by_escrow": access_by_escrow,
        "has_access": has_access,
        "last_order": last_order,
        "escrow": escrow,
        "seconds_to_autorelease": seconds_to_autorelease,
    }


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


def get_template_limit_state(user):

    if user.is_staff or user.is_superuser:
        balance = CreationTemplateBalance.get_for_user(user)
        return False, None, balance.balance or 99_999, 0

    balance_obj = CreationTemplateBalance.get_for_user(user)
    templates_left = balance_obj.balance

    if templates_left > 0:
        return False, None, templates_left, 0

    blocked, until, reason = check_creation_quota(user)
    now = timezone.now()

    if not blocked:
        balance_obj.balance = 1
        balance_obj.save(update_fields=["balance"])
        return False, None, 1, 0

    remaining_seconds = 0
    if until and until > now:
        remaining_seconds = int((until - now).total_seconds())

    return True, until, 0, remaining_seconds


@login_required
def artwork_store(request):
    now = timezone.now()
    qs = (
        Artwork.objects
        .filter(
            status=Artwork.Status.APPROVED,
            is_active=True,
            auto_hidden_by_reports=False,
            available_copies__gt=0,
        )
        .filter(Q(blocked_until__isnull=True) | Q(blocked_until__lt=now))
        .select_related('owner__profile')
        .annotate(avg_rating=Avg('ratings__rating'))
    )
    q    = (request.GET.get("q") or "").strip()
    cat  = (request.GET.get("cat") or "").strip()

    nsfw_param = (request.GET.get("nsfw") or "").strip()

    profile = None
    if request.user.is_authenticated:
        profile = getattr(request.user, "profile", None)

    nsfw_allowed = bool(profile and profile.show_nsfw and profile.nsfw_age_confirmed)

    if not nsfw_allowed:
        nsfw = ""
    else:
        if nsfw_param in ("", "1", "only"):
            nsfw = nsfw_param or "1"
        else:
            nsfw = "1"

    ccy  = (request.GET.get("ccy") or "").strip()
    pmin_raw = request.GET.get("price_min")
    pmax_raw = request.GET.get("price_max")
    sort = (request.GET.get("sort") or "new").strip()

    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(keywords__icontains=q))
    if cat:
        qs = qs.filter(category=cat)

    if nsfw == "only":
        qs = qs.filter(nsfw=True)
    elif nsfw == "1":
        pass
    else:
        qs = qs.filter(nsfw=False)

    if ccy:
        qs = qs.filter(currency=ccy)

    pmin = _to_dec_or_none(pmin_raw)
    pmax = _to_dec_or_none(pmax_raw)

    if pmin is not None and pmin < 0:
        pmin = Decimal("0")
    if pmax is not None and pmax < 0:
        pmax = Decimal("0")

    if pmin is not None and pmax is not None and pmin > pmax:
        pmin, pmax = pmax, pmin

    if pmin is not None:
        qs = qs.filter(price__gte=pmin)
    if pmax is not None:
        qs = qs.filter(price__lte=pmax)

    qs = annotate_priority_by_popularity(qs, user_field="owner")

    if sort == "price_asc":
        qs = qs.order_by("price", "-approved_at")
    elif sort == "price_desc":
        qs = qs.order_by("-price", "-approved_at")
    else:
        qs = qs.order_by("-approved_at", "-id")

    paginator = Paginator(qs, 20)
    page = paginator.get_page(request.GET.get("page", 1))

    categories = [("cg","Компьютерная графика"), ("painting","Живопись"), ("drawing","Рисунок"), ("photo","Фотография"), ("digital","Цифровая иллюстрация")]
    currencies = [("OSP","OSP"), ("USDT","USDT")]

    return render(request, "artwork_store.html", {
        "page": page,
        "q": q, "cat": cat, 
        "nsfw": nsfw or "", 
        "ccy": ccy,
        "pmin": pmin_raw, 
        "pmax": pmax_raw, 
        "sort": sort,
        "categories": categories, 
        "currencies": currencies,
    })


def spend_template_for_creation(user):

    with transaction.atomic():
        balance_obj = CreationTemplateBalance.get_for_user(user)
        if balance_obj.balance <= 0:
            raise ValueError("Недостаточно шаблонов для создания продукта.")
        balance_obj.balance = F("balance") - 1
        balance_obj.save(update_fields=["balance"])
        balance_obj.refresh_from_db()
        return balance_obj.balance


@login_required
def serve_full_page(request, page_id):
    page = get_object_or_404(ArtworkImage.objects.select_related("artwork"), pk=page_id)
    art = page.artwork

    nsfw_block = ensure_nsfw_access(
        request,
        art,
        owner_id=art.owner_id,
    )
    if nsfw_block:
        return nsfw_block

    access = _get_artwork_access_state(request.user, art)
    if not access["has_access"]:
        return HttpResponseForbidden("Нет доступа")

    file_field = page.image
    try:
        content_type = getattr(file_field.file, "content_type", None) or "application/octet-stream"
    except Exception:
        content_type = "application/octet-stream"

    return FileResponse(file_field.open("rb"), content_type=content_type)



@login_required
def view_artwork_private(request, artwork_id):
    artwork = get_object_or_404(Artwork, pk=artwork_id, owner=request.user)

    if artwork.owner_id != request.user.id and not request.user.is_staff:
        return HttpResponseForbidden("Нет доступа")

    pages = artwork.pages.order_by('order').all()

    return render(request, 'artwork_detail_private.html', {
        'artwork': artwork,
        'pages': pages,
        'has_access': True,
        'copyright_record': get_copyright_record_for(artwork),
    })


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


@login_required
def view_artwork_public(request, artwork_id):
    artwork = get_object_or_404(Artwork, pk=artwork_id)

    nsfw_block = ensure_nsfw_access(
        request,
        artwork,
        owner_id=artwork.owner_id,
    )
    if nsfw_block:
        return nsfw_block

    if artwork.owner_id == request.user.id:
        return redirect('view_artwork_private', artwork_id=artwork_id)

    if not request.user.is_staff and not artwork.is_listed and not _get_artwork_access_state(request.user, artwork)["has_access"]:
        return HttpResponseForbidden("Артворк недоступен")

    now = timezone.now()

    if not request.user.is_staff and not _get_artwork_access_state(request.user, artwork)["has_access"]:
        if (
            artwork.status != Artwork.Status.APPROVED
            or not artwork.is_active
            or artwork.is_deleted
            or getattr(artwork, "auto_hidden_by_reports", False)
            or not artwork.is_listed
            or (artwork.blocked_until and artwork.blocked_until > now)
        ):
            return HttpResponseForbidden("Артворк недоступен")

    access = _get_artwork_access_state(request.user, artwork)

    pages = artwork.pages.order_by('order').all()
    avg_rating = artwork.ratings.aggregate(avg=Avg('rating'))['avg']
    user_rating = ArtworkRating.objects.filter(
        artwork=artwork,
        user=request.user
    ).values_list('rating', flat=True).first()

    return render(request, 'artwork_detail_public.html', {
        'artwork': artwork,
        'has_access': access["has_access"],
        'pages': pages,
        'order': access["last_order"],
        'escrow': access["escrow"],
        'avg_rating': avg_rating,
        'user_rating': user_rating,
        'seconds_to_autorelease': access["seconds_to_autorelease"],
        'CHAIN_ID': settings.CHAIN_ID,
        'ESCROW_ADDRESS': settings.ESCROW_CONTRACT_ADDRESS,
    })




@login_required
def artwork_viewer(request, artwork_id):
    art = get_object_or_404(Artwork, pk=artwork_id)

    nsfw_block = ensure_nsfw_access(
        request,
        art,
        owner_id=art.owner_id,
    )
    if nsfw_block:
        return nsfw_block

    access = _get_artwork_access_state(request.user, art)
    has_access = access["has_access"]

    if art.owner_id != request.user.id and not request.user.is_staff and not has_access:
        now = timezone.now()
        if (
            art.status != Artwork.Status.APPROVED
            or not art.is_active
            or art.is_deleted
            or not art.is_listed
            or (art.blocked_until and art.blocked_until > now)
        ):
            return HttpResponseForbidden("Артворк недоступен")

    pages = art.pages.order_by("order", "id")
    images = []

    placeholder_url = static("images/placeholder.png")

    for p in pages:
        if has_access:
            url = reverse("serve_full_page", args=[p.id])
            kind = "original"
        else:
            if p.censored_image:
                url = p.censored_image.url
                kind = "censored"
            elif art.preview_image:
                url = art.preview_image.url
                kind = "preview"
            elif getattr(art, "cover_censored_image", None):
                url = art.cover_censored_image.url
                kind = "cover_censored"
            else:
                url = placeholder_url
                kind = "locked"

        images.append({
            "url": url,
            "num": p.order + 1,
            "kind": kind,
            "page_id": p.id,
        })

    try:
        start = int(request.GET.get("page", "1"))
    except (TypeError, ValueError):
        start = 1

    start = max(1, min(start, len(images))) if images else 1

    return render(request, "artwork_viewer.html", {
        "artwork": art,
        "images": images,
        "start_page": start,
        "has_access": has_access,
    })



@login_required
@require_POST
def save_censored_page(request, page_id):
    return censor_artwork_page(request, page_id)


@login_required
def submit_for_review(request, pk):
    art = get_object_or_404(
        Artwork,
        pk=pk,
        owner=request.user,
        status=Artwork.Status.DRAFT,
    )

    if art.pages.count() == 0:
        messages.error(request, "Нельзя отправить артворк без загруженных страниц.")
        return redirect("artwork_detail", pk=pk)

    if art.status != Artwork.Status.DRAFT:
        messages.warning(request, "Этот артворк уже отправлен на модерацию.")
        return redirect("portfolio")

    try:
        art.submit_for_review()
    except Exception as e:
        messages.error(request, str(e))
        return redirect("artwork_detail", pk=pk)

    try:
        subject = f"Новый артворк на модерацию: {art.title}"
        body = (
            f"Артворк #{art.pk}\n"
            f"Название: {art.title}\n"
            f"Автор: {request.user.username}\n"
            f"NSFW: {'да' if art.nsfw else 'нет'}\n"
            f"Страниц: {art.pages.count()}\n"
        )

    except Exception:
        pass

    notify_user(
        user=request.user,
        request=request,
        title="Артворк отправлен на модерацию",
        message_text=f"Ваш артворк «{art.title}» отправлен на модерацию и ожидает проверки.",
        level=Notification.Level.INFO,
        category=Notification.Category.MODERATION,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/portfolio/",
    )
    return redirect("portfolio")


def _crop_square_cover(uploaded_file, crop_x, crop_y, crop_size, display_w, out_size=1024):

    im = Image.open(uploaded_file)
    im = ImageOps.exif_transpose(im)
    im = im.convert("RGB")

    display_w = max(1, int(display_w))
    scale = im.width / float(display_w)

    sx = int(crop_x * scale)
    sy = int(crop_y * scale)
    ss = int(crop_size * scale)

    sx = max(0, min(sx, im.width - 1))
    sy = max(0, min(sy, im.height - 1))
    ss = max(1, ss)

    ss = min(ss, im.width - sx, im.height - sy)

    cropped = im.crop((sx, sy, sx + ss, sy + ss))
    cropped = cropped.resize((out_size, out_size), Image.LANCZOS)

    buf = BytesIO()
    cropped.save(buf, format="JPEG", quality=90, optimize=True)
    return ContentFile(buf.getvalue(), name="cover.jpg")


@login_required
def artwork_create(request):
    user = request.user

    blocked, until, templates_left, remaining_seconds = get_template_limit_state(user)

    if blocked and templates_left <= 0:
        msg = _("Создание продукта временно недоступно до окончания ограничения.")
        if request.method != "GET":
            msg = _("Бесплатные шаблоны закончились. Дождитесь появления следующего или зайдите позже в мастерскую.")
            messages.error(request, msg)
        else:
            messages.info(request, msg)
        return redirect("create_product_hub")

    if request.method == "GET":
        form = ArtworkForm(user=request.user)
        return render(
            request,
            "artwork/artwork_create.html",
            {
                "form": form,
                "blocked": blocked,
                "until": until,
                "remaining_seconds": remaining_seconds,
                "templates_left": templates_left,
                "nsfw_allowed": getattr(form, "nsfw_allowed", False),
            },
        )

    form = ArtworkForm(request.POST, request.FILES, user=request.user)

    if form.is_valid():
        try:
            with transaction.atomic():
                spend_template_for_creation(user)

                art = form.save(commit=False)
                art.owner = user

                crop_x = form.cleaned_data.get("crop_x")
                crop_y = form.cleaned_data.get("crop_y")
                crop_size = form.cleaned_data.get("crop_size")
                display_w = form.cleaned_data.get("crop_display_w")

                if (
                    art.original_image
                    and crop_x is not None
                    and crop_y is not None
                    and crop_size is not None
                    and display_w
                    and int(crop_size) > 0
                ):
                    try:
                        cropped_file = _crop_square_cover(
                            uploaded_file=art.original_image,
                            crop_x=int(crop_x),
                            crop_y=int(crop_y),
                            crop_size=int(crop_size),
                            display_w=int(display_w),
                            out_size=1024,
                        )
                        art.original_image.save(cropped_file.name, cropped_file, save=False)
                    except Exception:
                        messages.warning(
                            request,
                            _("Артворк будет создан без корректной обработки обложки."),
                        )

                art.save()

                CreationQuotaLog.objects.create(
                    user=user,
                    reason=CreationQuotaLog.Reason.ART_CREATED,
                )

            update_achievements_after_product_creation(user)

            notify_user(
                user=request.user,
                request=request,
                title="Артворк создан",
                message_text=f"Артворк «{art.title}» успешно создан. Теперь добавьте страницы и подготовьте его к публикации.",
                level=Notification.Level.SUCCESS,
                category=Notification.Category.SYSTEM,
                delivery_mode=Notification.DeliveryMode.BOTH,
                link=reverse("artwork_pages", kwargs={"pk": art.pk}),
            )

            return redirect("artwork_pages", pk=art.pk)

        except ValueError:
            messages.error(request, _("Недостаточно шаблонов для создания продукта."))

        art.save()

        CreationQuotaLog.objects.create(
            user=user,
            reason=CreationQuotaLog.Reason.ART_CREATED,
        )

        try:
            spend_template_for_creation(user)
        except ValueError:
            messages.warning(
                request,
                _("Артворк создан, но возникла внутренняя ошибка при списании шаблона."),
            )

        update_achievements_after_product_creation(user)

        notify_user(
            user=request.user,
            request=request,
            title="Артворк создан",
            message_text=f"Артворк «{art.title}» успешно создан. Теперь добавьте страницы и подготовьте его к публикации.",
            level=Notification.Level.SUCCESS,
            category=Notification.Category.SYSTEM,
            delivery_mode=Notification.DeliveryMode.BOTH,
            link=reverse("artwork_pages", kwargs={"pk": art.pk}),
        )

        return redirect("artwork_pages", pk=art.pk)



    return render(
        request,
        "artwork/artwork_create.html",
        {
            "form": form,
            "blocked": blocked,
            "until": until,
            "remaining_seconds": remaining_seconds,
            "templates_left": templates_left,
            "nsfw_allowed": getattr(form, "nsfw_allowed", False),
        },
        status=400,
    )



@login_required
def artwork_pages(request, pk):

    artwork = get_object_or_404(Artwork, pk=pk, owner=request.user)
    existing_pages = artwork.pages.order_by('order').all()
    return render(request, 'artwork/artwork_pages.html', {
        'artwork':       artwork,
        'existing_pages': existing_pages,
        'has_pages':      existing_pages.exists(),
    })

@login_required
@require_POST
def reorder_artwork_pages(request, pk: int):
    try:
        payload = json.loads(request.body.decode("utf-8"))
        ids = payload.get("order", [])
        if not isinstance(ids, list):
            return HttpResponseBadRequest("Invalid payload")
        ids = [int(x) for x in ids]
    except Exception:
        return HttpResponseBadRequest("Invalid JSON")

    artwork = get_object_or_404(Artwork, pk=pk)

    if artwork.owner_id != request.user.id:
        return HttpResponseForbidden("Not allowed")

    qs = ArtworkImage.objects.filter(artwork_id=pk, id__in=ids)
    if qs.count() != len(set(ids)):
        return HttpResponseBadRequest("Unknown page ids")

    whens = [When(id=page_id, then=pos) for pos, page_id in enumerate(ids)]

    with transaction.atomic():
        qs.update(order=Case(*whens, output_field=IntegerField()))

    return JsonResponse({"ok": True})


@login_required
@require_POST
@transaction.atomic
def create_artwork_page(request, pk):
    if 'image' not in request.FILES:
        return HttpResponseBadRequest("Неверный запрос")

    artwork = get_object_or_404(
        Artwork.objects.select_for_update(),
        pk=pk,
        owner=request.user
    )

    pages_qs = artwork.pages.all()
    if pages_qs.count() >= 10:
        return JsonResponse({'success': False, 'errors': 'Достигнут лимит: не более 10 страниц.'}, status=400)

    max_order = pages_qs.aggregate(m=Max("order"))["m"]
    next_order = 0 if max_order is None else max_order + 1

    form = ArtworkImageForm(
        data={'order': next_order},
        files={'image': request.FILES['image']}
    )
    if not form.is_valid():
        return JsonResponse({'success': False, 'errors': form.errors.get_json_data()}, status=400)

    page = form.save(commit=False)
    page.artwork = artwork
    page.save()

    return JsonResponse({
        'success': True,
        'page_id': page.id,
        'url': page.image.url
    })


@login_required
@require_POST
@transaction.atomic
def delete_artwork_page(request, page_id):
    page = get_object_or_404(
        ArtworkImage.objects.select_related("artwork"),
        pk=page_id,
        artwork__owner=request.user
    )
    artwork = page.artwork
    page.delete()

    remaining = list(artwork.pages.order_by('order', 'id'))
    changed = []
    for idx, p in enumerate(remaining):
        if p.order != idx:
            p.order = idx
            changed.append(p)

    if changed:
        ArtworkImage.objects.bulk_update(changed, ["order"])

    return JsonResponse({'success': True})

@login_required
@require_POST
def censor_artwork_page(request, page_id):
    page = get_object_or_404(ArtworkImage, pk=page_id, artwork__owner=request.user)
    data_url = (request.POST.get("editedImage") or "").strip()
    if not data_url:
        return JsonResponse({"success": False, "errors": "Нет данных изображения"}, status=400)

    try:
        header, encoded = data_url.split(",", 1)
    except ValueError:
        return JsonResponse({"success": False, "errors": "Неправильный формат dataURL"}, status=400)

    header = header.lower().strip()
    if not header.startswith("data:image/") or ";base64" not in header:
        return JsonResponse({"success": False, "errors": "Допустим только data:image/*;base64"}, status=400)

    try:
        binary_data = base64.b64decode(encoded, validate=True)
    except Exception:
        return JsonResponse({"success": False, "errors": "Повреждённые данные изображения"}, status=400)

    max_size = 10 * 1024 * 1024
    if len(binary_data) > max_size:
        return JsonResponse({"success": False, "errors": "Файл слишком большой"}, status=400)

    try:
        img = Image.open(BytesIO(binary_data))
        img = ImageOps.exif_transpose(img)
        img.load()
    except Exception:
        return JsonResponse({"success": False, "errors": "Не удалось прочитать изображение"}, status=400)

    max_pixels = 20_000_000
    if img.width * img.height > max_pixels:
        return JsonResponse({"success": False, "errors": "Слишком большое разрешение изображения"}, status=400)

    img = img.convert("RGB")

    out = BytesIO()
    img.save(out, format="JPEG", quality=92, optimize=True)
    out.seek(0)

    file_name = f"censored_{uuid.uuid4().hex[:10]}.jpg"
    content_file = ContentFile(out.getvalue(), name=file_name)

    if page.censored_image:
        page.censored_image.delete(save=False)

    page.censored_image = content_file
    page.save(update_fields=["censored_image"])

    return JsonResponse({
        "success": True,
        "url": page.censored_image.url,
    })


@login_required
def artwork_detail(request, pk):

    artwork = get_object_or_404(Artwork, pk=pk, owner=request.user)
    pages   = artwork.pages.order_by('order').all()

    if not pages.exists():
        messages.error(request, "Добавьте хотя бы одну страницу, чтобы перейти к предпросмотру.")
        return redirect('artwork_pages', pk=artwork.pk)
    
    return render(request, 'artwork/artwork_detail.html', {
        'artwork': artwork,
        'pages':    pages,
    })


@login_required
@require_POST
@transaction.atomic
def buy_artwork(request, artwork_id):
    user = request.user

    art = get_object_or_404(
        Artwork,
        pk=artwork_id,
        status=Artwork.Status.APPROVED,
        is_active=True,
        is_deleted=False,
        available_copies__gt=0,
    )

    nsfw_block = ensure_nsfw_access(
        request,
        art,
        owner_id=art.owner_id,
    )
    if nsfw_block:
        return nsfw_block

    existing_order = ArtworkOrder.objects.filter(
        user=user,
        artwork=art,
        status__in=[
            ArtworkOrder.Status.PENDING,
            ArtworkOrder.Status.COMPLETED,
            ArtworkOrder.Status.RELEASED,
        ],
    ).exists()

    if existing_order:
        messages.info(request, "У вас уже есть активный или завершённый заказ на этот артворк.")
        return redirect('view_artwork_public', artwork_id=art.id)

    with transaction.atomic():
        art = Artwork.objects.select_for_update().get(
            pk=artwork_id,
            status=Artwork.Status.APPROVED,
            is_active=True,
            is_deleted=False,
        )
        if ArtworkOrder.objects.filter(
            user=request.user,
            artwork=art,
            status__in=[ArtworkOrder.Status.PENDING, ArtworkOrder.Status.COMPLETED, ArtworkOrder.Status.RELEASED],
        ).exists():
            messages.info(request, "У вас уже есть активный или завершённый заказ на этот артворк.")
            return redirect("view_artwork_public", artwork_id=art.id)

    result = process_purchase(user, Artwork, art.id, currency=art.currency)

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
        return redirect('view_artwork_public', artwork_id=art.id)

    if result is None:
        messages.info(request, "Вы уже купили этот артворк.")
        return redirect('view_artwork_public', artwork_id=art.id)

    if art.currency == Currency.USDT:

        notify_user(
            user=request.user,
            request=request,
            title="Заказ создан",
            message_text="Заказ на артворк создан. Следуйте инструкциям по оплате USDT.",
            level=Notification.Level.SUCCESS,
            category=Notification.Category.PURCHASE,
            delivery_mode=Notification.DeliveryMode.BOTH,
            link="/purchases/",
        )

        if art.owner_id != request.user.id:
            notify_user(
                user=art.owner,
                title="Новый заказ на артворк",
                message_text=f"На ваш артворк «{art.title}» создан новый заказ. Ожидается оплата.",
                level=Notification.Level.INFO,
                category=Notification.Category.SALE,
                delivery_mode=Notification.DeliveryMode.INBOX,
                link="/sales/",
            )

        return redirect('view_artwork_public', artwork_id=art.id)

    notify_user(
        user=request.user,
        request=request,
        title="Покупка оформлена",
        message_text="Заказ на артворк оформлен, а средства зарезервированы в эскроу до подтверждения.",
        level=Notification.Level.SUCCESS,
        category=Notification.Category.PURCHASE,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/purchases/",
    )

    if art.owner_id != request.user.id:
        notify_user(
            user=art.owner,
            title="Новая продажа",
            message_text=f"Ваш артворк «{art.title}» был приобретён. Средства пока удерживаются в эскроу.",
            level=Notification.Level.SUCCESS,
            category=Notification.Category.SALE,
            delivery_mode=Notification.DeliveryMode.INBOX,
            link="/sales/",
        )

    return redirect('view_artwork_public', artwork_id=art.id)



@login_required
def rate_artwork(request, artwork_id):
    artwork = get_object_or_404(Artwork, id=artwork_id)

    has_purchased = ArtworkOrder.objects.filter(
        user=request.user,
        artwork=artwork,
        status__in=[ArtworkOrder.Status.COMPLETED, ArtworkOrder.Status.RELEASED],
    ).exists()

    if not has_purchased:
        messages.error(request, "Оценку может оставить только покупатель.")
        return redirect('view_artwork_public', artwork_id=artwork.id)

    if ArtworkRating.objects.filter(artwork=artwork, user=request.user).exists():
        messages.info(request, "Вы уже оценили этот артворк, изменить оценку нельзя.")
        return redirect('view_artwork_public', artwork_id=artwork.id)

    if request.method == 'POST':
        try:
            rating_val = int(request.POST.get('rating'))
        except (ValueError, TypeError):
            messages.error(request, "Некорректная оценка.")
            return redirect('view_artwork_public', artwork_id=artwork.id)

        if 1 <= rating_val <= 5:
            ArtworkRating.objects.create(artwork=artwork, user=request.user, rating=rating_val)
            messages.success(request, "Спасибо за вашу оценку!")
        else:
            messages.error(request, "Оценка должна быть от 1 до 5.")

    return redirect('view_artwork_public', artwork_id=artwork.id)



@login_required
@require_POST
def delete_artwork(request, pk):
    art = get_object_or_404(Artwork, pk=pk, owner=request.user)
    art.is_active = False
    art.is_deleted = True
    art.save(update_fields=["is_active","is_deleted"])

    notify_user(
        user=request.user,
        request=request,
        title="Артворк удалён из продажи",
        message_text=f"«{art.title}» был удалён из продажи.",
        level=Notification.Level.WARNING,
        category=Notification.Category.SYSTEM,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/portfolio/",
    )
    return redirect('portfolio')



@login_required
@require_POST
def toggle_sale_artwork(request, pk):
    art = get_object_or_404(Artwork, pk=pk, owner=request.user)

    if art.status != Artwork.Status.APPROVED:
        return HttpResponseBadRequest("Нельзя менять продажу для этого статуса")

    if getattr(art, "auto_hidden_by_reports", False):
        messages.error(
            request,
            "Этот артворк временно скрыт системой репортов и не может быть возвращён в продажу владельцем."
        )
        return render(request, "partials/_artwork_sale_button.html", {"artwork": art, "request": request})

    art.is_active = not art.is_active
    art.save(update_fields=["is_active"])
    return render(request, "partials/_artwork_sale_button.html", {"artwork": art, "request": request})


@login_required
def download_artwork_zip(request, artwork_id):
    art = get_object_or_404(Artwork, pk=artwork_id)

    nsfw_block = ensure_nsfw_access(
        request,
        art,
        owner_id=art.owner_id,
    )
    if nsfw_block:
        return nsfw_block

    access = _get_artwork_access_state(request.user, art)

    if not access["has_access"]:
        return HttpResponseForbidden("Недоступно для скачивания")

    buf = BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        for p in art.pages.order_by('order', 'id'):
            file = p.image
            file.open("rb")
            try:
                ext = (file.name.rsplit('.', 1)[-1] or 'jpg').lower()
                zf.writestr(f"{p.order:03d}.{ext}", file.read())
            finally:
                file.close()

    buf.seek(0)
    fname = f"{art.title}.zip"
    return FileResponse(buf, as_attachment=True, filename=fname)


@login_required
@require_POST
def stop_sale_artwork(request, pk):
    art = get_object_or_404(Artwork, pk=pk, owner=request.user)
    if art.status != Artwork.Status.APPROVED:
        messages.error(request, "Приостановить можно только одобренный артворк.")
        return redirect(reverse('portfolio') + '?tab=on_sale')
    if art.is_active:
        art.is_active = False
        art.save(update_fields=["is_active"])
        notify_user(
            user=request.user,
            request=request,
            title="Продажа артворка приостановлена",
            message_text=f"«{art.title}» временно снят с продажи.",
            level=Notification.Level.INFO,
            category=Notification.Category.SYSTEM,
            delivery_mode=Notification.DeliveryMode.BOTH,
            link="/portfolio/",
        )
    return redirect(reverse('portfolio') + '?tab=on_sale')


@login_required
@require_POST
def resume_sale_artwork(request, pk):
    art = get_object_or_404(Artwork, pk=pk, owner=request.user)

    if art.status != Artwork.Status.APPROVED:
        messages.error(request, "Возобновить продажу можно только для одобренного артворка.")
        return redirect(reverse('portfolio') + '?tab=on_sale')

    if getattr(art, "auto_hidden_by_reports", False):
        messages.error(
            request,
            "Этот артворк временно скрыт системой репортов и не может быть возвращён в продажу владельцем."
        )
        return redirect(reverse('portfolio') + '?tab=on_sale')

    if not art.is_active:
        art.is_active = True
        art.save(update_fields=["is_active"])
        notify_user(
            user=request.user,
            request=request,
            title="Продажа артворка возобновлена",
            message_text=f"«{art.title}» снова доступен для покупки.",
            level=Notification.Level.SUCCESS,
            category=Notification.Category.SYSTEM,
            delivery_mode=Notification.DeliveryMode.BOTH,
            link="/portfolio/",
        )

    return redirect(reverse('portfolio') + '?tab=on_sale')



