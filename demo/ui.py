"""Original Ospyral UI with explicit offline boundaries for demo operations."""
import json
from functools import wraps
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from users import forms
from users.models import Artwork, ArtworkImage, CustomUser, Profile, TextProduct, Notification
from users.views import artworks, profile, text_products
from . import source_pages
from .art import prepare_preview
from .services import ACCOUNTS, MODELS, has_access, initialize_balance, purchase, visible_products


def login_view(request):
    form = forms.CustomAuthenticationForm(request, data=request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        if not request.POST.get("agree_rules"):
            form.add_error(None, "Подтвердите согласие с правилами.")
        else:
            login(request, form.get_user())
            destination = request.POST.get("next") or request.GET.get("next")
            if destination and url_has_allowed_host_and_scheme(destination, {request.get_host()}):
                return redirect(destination)
            return redirect("dashboard")
    return render(request, "registration/login.html", {"form": form, "show_captcha": False, "site_key": ""})


def register_view(request):
    form = forms.CustomUserCreationForm(request.POST if request.method == "POST" else None)
    form.fields["cf_turnstile_response"].required = False
    if request.method == "POST" and form.is_valid():
        if not request.POST.get("agree_rules"):
            form.add_error(None, "Подтвердите согласие с правилами.")
        else:
            with transaction.atomic():
                user = form.save(commit=False)
                user.is_email_verified = True
                user.save()
                initialize_balance(user)
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            return redirect("dashboard")
    return render(request, "registration/register.html", {"form": form, "site_key": ""})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("home")


def launcher(request):
    return render(request, "demo/launcher.html")


@require_POST
def enter_demo(request, role):
    if role not in ACCOUNTS:
        raise Http404
    user = get_object_or_404(CustomUser, email=ACCOUNTS[role]["email"], is_active=True)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("dashboard")


@login_required
def checkout(request, kind, pk):
    model = MODELS.get(kind)
    if model is None:
        raise Http404
    product = get_object_or_404(model, pk=pk)
    if has_access(request.user, kind, product):
        return detail(request, kind, pk)
    if not visible_products(model).filter(pk=pk).exists():
        raise Http404
    form = forms.ConfirmPurchaseForm(request.POST if request.method == "POST" else None)
    context = {"kind": kind, "object": product, "price": product.price,
               "currency": product.currency, "form": form,
               "rules_url": reverse("rules_overview"), "policy_url": reverse("rules_overview")+"#security"}
    if request.method == "POST" and form.is_valid():
        if request.POST.get("pay_currency", "OSP") != "OSP":
            messages.error(request, "В демо доступны только тестовые OSP.")
        else:
            try:
                order, _ = purchase(request.user, kind, pk)
            except ValidationError as exc:
                messages.error(request, " ".join(exc.messages))
            else:
                context.update(order=order, purchase_done=True, author_username=product.owner.username)
                for user, title, category in (
                    (request.user, "Тестовая покупка завершена", Notification.Category.PURCHASE),
                    (product.owner, "Новая тестовая продажа", Notification.Category.SALE),
                ):
                    profile.notify_user(user=user, request=request if user==request.user else None,
                        title=title, message_text=f"«{product.title}»: расчёт тестовыми OSP завершён.",
                        category=category, level=Notification.Level.SUCCESS,
                        delivery_mode=Notification.DeliveryMode.BOTH, link=reverse("wallets"))
    return render(request, "purchase_confirm.html", context)


def confirm_text_purchase(request, product_id):
    return checkout(request, "text", product_id)


def confirm_artwork_purchase(request, artwork_id):
    return checkout(request, "art", artwork_id)


@require_POST
@login_required
def api_purchase_product(request, kind, product_id):
    if kind not in MODELS:
        raise Http404
    try:
        payload = json.loads(request.body or "{}")
        if not isinstance(payload, dict):
            raise ValueError
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "Некорректный запрос."}, status=400)
    if payload.get("currency", "OSP") != "OSP":
        return JsonResponse({"ok": False, "error": "В демо доступны только тестовые OSP."}, status=400)
    get_object_or_404(MODELS[kind], pk=product_id)
    try:
        order, _ = purchase(request.user, kind, product_id)
    except (ValidationError, PermissionDenied) as exc:
        return JsonResponse({"ok": False, "error": " ".join(exc.messages) if isinstance(exc, ValidationError) else str(exc)}, status=400)
    order_links = request.session.get("demo_order_links", {})
    order_links[str(order.pk)] = {"kind": kind, "pk": product_id}
    request.session["demo_order_links"] = order_links
    return JsonResponse({"ok": True, "order_id": order.pk, "public_order_no": order.public_order_no,
                         "payment_ref": order.payment_ref, "escrow": None,
                         "external_order_id": None, "deposit_tx": None, "release_tx": None, "refund_tx": None})


@login_required
def order_detail(request, order_id):
    target = request.session.get("demo_order_links", {}).get(str(order_id))
    if not target:
        raise Http404
    return redirect("detail", kind=target["kind"], pk=target["pk"])


@require_POST
@login_required
def buy_text_product(request, product_id):
    return _buy(request, "text", product_id)


@require_POST
@login_required
def buy_artwork(request, artwork_id):
    return _buy(request, "art", artwork_id)


def _buy(request, kind, pk):
    get_object_or_404(MODELS[kind], pk=pk)
    try:
        purchase(request.user, kind, pk)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    return redirect("public_view_text_product" if kind=="text" else "view_artwork_public", **{
        "product_id" if kind=="text" else "artwork_id": pk})


@login_required
def detail(request, kind, pk):
    if kind == "text":
        return text_products.public_view_text_product(request, pk)
    if kind == "art":
        return artworks.view_artwork_public(request, pk)
    raise Http404


def original_creation(view):
    """Keep the source forms/draft flow; approve submitted demo works locally."""
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        with transaction.atomic():
            response = view(request, *args, **kwargs)
            if request.method == "POST" and request.user.is_authenticated and response.status_code < 400:
                for model in (TextProduct, Artwork):
                    for product in model.objects.filter(owner=request.user, status="pending"):
                        product.mark_approved()
                        if model is Artwork and product.original_image:
                            prepare_preview(product)
        return response
    return wrapped


@login_required
def media(request, filename):
    """Original templates use ImageField URLs; authorize each file by its record."""
    allowed = Artwork.objects.filter(preview_image=filename).exists() or Artwork.objects.filter(thumbnail=filename).exists()
    allowed = allowed or ArtworkImage.objects.filter(censored_image=filename).exists()
    allowed = allowed or CustomUser.objects.filter(profile_image=filename).exists()
    if not allowed:
        original = Artwork.objects.filter(original_image=filename).first()
        page = ArtworkImage.objects.filter(image=filename).select_related("artwork").first()
        original = original or (page.artwork if page else None)
        if not original or not has_access(request.user, "art", original):
            raise PermissionDenied
    path = (Path(settings.MEDIA_ROOT) / filename).resolve()
    if not path.is_relative_to(Path(settings.MEDIA_ROOT).resolve()) or not path.is_file():
        raise Http404
    response = FileResponse(path.open("rb"))
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
def unavailable(request, **kwargs):
    """Explicitly refuse external integrations; source page layout is unchanged."""
    if request.method == "POST" or request.path.startswith(("/api/", "/wallets/ton/", "/wallets/usdt/")):
        return JsonResponse({"ok": False, "error": "Внешние операции отключены в автономной демоверсии."}, status=403)
    messages.info(request, "Внешние операции отключены в демоверсии. Используйте тестовые OSP.")
    return redirect("user_settings" if request.path.startswith(("/settings/", "/security/")) else "wallets")


def auth_page(request):
    if request.method == "POST":
        messages.info(request, "Почта отключена в демо. Данные тестовых аккаунтов указаны в README.")
        return redirect("login")
    templates = {
        "forgot_password": "registration/forgot_password.html",
        "forgot_password_confirm": "registration/forgot_password_confirm.html",
        "forgot_password_words": "registration/forgot_password_words.html",
        "login_totp": "registration/login_totp.html",
        "verify_email": "registration/verify_email.html",
    }
    return render(request, templates.get(request.resolver_match.url_name, "registration/login.html"),
                  {"form": forms.CustomAuthenticationForm(request)})


@login_required
def donate_osp_view(request):
    from decimal import Decimal
    return render(request, "donate_osp.html", {"presets": [5,10,25,50,100,250,500,1000],
        "amount": Decimal("10"), "min_amount": Decimal("1"), "max_amount": Decimal("10000"),
        "ton_rate": Decimal("2"), "ton_quote_amount": Decimal("5"), "ton_premium_bps": 0,
        "deposits_enabled": False, "usdt_verification_ready": False})
