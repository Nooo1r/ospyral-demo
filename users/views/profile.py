
from django.shortcuts import render, redirect, get_object_or_404
import pyotp

import os, random, string, secrets
import json, uuid, hashlib

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required

from django.contrib.sessions.models import Session

from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect

from django.contrib.auth import update_session_auth_hash

from .security_helpers import mask_email, verify_totp_once, require_totp_if_enabled

from django.core.mail import EmailMessage

from ..services.vip import get_active_vip_plan
from ..services.profile_backgrounds import user_can_use_background, resolve_profile_background
from ..services.profile_themes import user_can_use_theme, resolve_profile_theme

from django.core.files.base import ContentFile

from django.utils import timezone, translation

from django.db.models import (
    Count, Avg, Q, F, Value,
)
from django.db.models.functions import Coalesce

from asgiref.sync import async_to_sync

from django.conf import settings

from datetime import timedelta

from django.utils.dateformat import format as date_format

from django.core.paginator import Paginator

from PIL import Image
from io import BytesIO

from django.http import JsonResponse

from ..forms import (
    ProfileEditForm, ProfileThemeForm, FIXED_COLORS,
    AccountDeletionConfirmForm, LanguageSettingsForm,
    ChangePasswordSettingsForm, NSFWSettingsForm,
    PasswordConfirmationForm, TOTPCodeForm,
    TOTPDisableForm, AccountDeletionRequestForm,
    RevokeSessionForm,
)

from ..models import (
    TextProductOrder, ArtworkOrder, Visit,
    CustomUser, Profile, AccountDeletionCode,
    Artwork, TextProduct, Gift, GiftInventoryItem, News,
    CreationTemplateBalance, UserAchievement,
    GiftTokenBalance, CreationQuotaLog, 
    GiftTemplate, VIPPlan,
    TelegramLinkToken, UserSession, UserTOTP,
    SecurityEvent, PartnerBotStartToken, PartnerApplication,
    EmailChangeRequest, TelegramApprovalRequest,
    SupportBotStartToken, StoredVIPReward, RecoveryPhraseAccessSession,
    ProfileBackgroundTheme, ProfileTheme,
    Notification,
)


def _soft_delete_user_and_products(user: "CustomUser", profile: "Profile", *, days_grace: int = 7):
    now = timezone.now()
    scheduled = now + timedelta(days=days_grace)

    profile.deletion_confirmed_at = now
    profile.deletion_scheduled_at = scheduled
    profile.save(update_fields=[
        "deletion_confirmed_at",
        "deletion_scheduled_at",
    ])

    user.is_active = False
    update_fields = ["is_active"]

    if hasattr(user, "is_banned"):
        user.is_banned = True
        user.ban_reason = "Аккаунт помечен к удалению по запросу пользователя."
        user.ban_until = scheduled
        update_fields += ["is_banned", "ban_reason", "ban_until"]

    user.save(update_fields=update_fields)

    TextProduct.objects.filter(owner=user).update(is_listed=False, is_active=False)
    Artwork.objects.filter(owner=user).update(is_listed=False, is_active=False)


def register_profile_visit(request, visited_user):
    if not visited_user or (request.user.is_authenticated and request.user == visited_user):
        return

    if request.user.is_authenticated:
        _, created = Visit.objects.get_or_create(
            visited=visited_user,
            visitor=request.user,
            defaults={
                "ip_address": (request.META.get("REMOTE_ADDR") or "")[:64],
            },
        )
        if created:
            Profile.objects.filter(user=visited_user).update(
                popularity=F("popularity") + 1
            )
        return

    key = f"visited_profile_{visited_user.pk}"
    if not request.session.get(key):
        Profile.objects.filter(user=visited_user).update(
            popularity=F("popularity") + 1
        )
        request.session[key] = True



def _norm_text(p: TextProduct):
    owner = getattr(p, "owner", None)
    owner_name = None
    if owner:
        try:
            owner_name = owner.get_display_name() or owner.username
        except Exception:
            owner_name = getattr(owner, "username", None)

    return {
        "type": "text",
        "id": p.pk,
        "title": p.title,
        "status": p.status,
        "is_active": bool(getattr(p, "is_active", False)),
        "created_at": getattr(p, "created_at", None),
        "updated_at": getattr(p, "updated_at", None),
        "price": getattr(p, "price", None),
        "currency": getattr(p, "currency", None) or "OSP",
        "currency_label": p.get_currency_display() if hasattr(p, "get_currency_display") else (getattr(p, "currency", None) or "OSP"),
        "description": (getattr(p, "description", "") or "").strip(),
        "nsfw": bool(getattr(p, "nsfw", False)),
        "category": getattr(p, "category", "") or "",
        "category_label": p.get_category_display() if hasattr(p, "get_category_display") else (getattr(p, "category", "") or ""),
        "author_name": owner_name or "Unknown author",
        "accent_color": getattr(getattr(owner, "profile", None), "bg_color", "") or "#5b61dc",
    }


def _norm_art(a: Artwork):
    ca = getattr(a, "created_at", None) or getattr(a, "created", None)

    owner = getattr(a, "owner", None)
    owner_name = None
    if owner:
        try:
            owner_name = owner.get_display_name() or owner.username
        except Exception:
            owner_name = getattr(owner, "username", None)

    cover_url = ""
    try:
        cover_url = a.get_cover_url()
    except Exception:
        cover_url = ""

    return {
        "type": "art",
        "id": a.pk,
        "title": a.title,
        "status": a.status,
        "is_active": bool(getattr(a, "is_active", False)),
        "created_at": ca,
        "updated_at": getattr(a, "updated_at", None),
        "price": getattr(a, "price", None),
        "currency": getattr(a, "currency", None) or "OSP",
        "currency_label": a.get_currency_display() if hasattr(a, "get_currency_display") else (getattr(a, "currency", None) or "OSP"),
        "description": (getattr(a, "description", "") or "").strip(),
        "nsfw": bool(getattr(a, "nsfw", False)),
        "category": getattr(a, "category", "") or "",
        "category_label": a.get_category_display() if hasattr(a, "get_category_display") else (getattr(a, "category", "") or ""),
        "author_name": owner_name or "Unknown author",
        "cover_url": cover_url,
        "accent_color": getattr(getattr(owner, "profile", None), "bg_color", "") or "#141419",
    }




def _split_portfolio_items(items):
    texts = [it for it in items if it.get("type") == "text"]
    arts = [it for it in items if it.get("type") == "art"]
    return texts, arts


def _paginate_items(request, items, per_page=24):
    paginator = Paginator(items, per_page)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)
    return page_obj, list(page_obj.object_list)


def _paginate_named(request, items, param_name: str, per_page: int = 12):
    paginator = Paginator(items, per_page)
    page_number = request.GET.get(param_name)
    return paginator.get_page(page_number)


def _build_gift_groups(gifts):
    groups = []
    seen = {}

    for gift in gifts:
        tpl_id = gift.template_id or 0

        if tpl_id not in seen:
            group = {
                "template_id": tpl_id,
                "template": gift.template,
                "items": [],
                "count": 0,
            }
            seen[tpl_id] = group
            groups.append(group)

        seen[tpl_id]["items"].append(gift)
        seen[tpl_id]["count"] += 1

    return groups


def check_creation_quota(user):

    if getattr(user, "is_staff", False):
        return (False, None, "")

    plan = get_active_vip_plan(user)
    now = timezone.now()

    if plan and plan.level == VIPPlan.Level.GALAXY:
        window_start = now - timedelta(hours=24)
        cnt_24h = CreationQuotaLog.objects.filter(user=user, created_at__gte=window_start).count()
        if cnt_24h >= 2:
            oldest = CreationQuotaLog.objects.filter(user=user, created_at__gte=window_start).order_by("created_at").first()
            until = oldest.created_at + timedelta(hours=24)
            return (True, until, "GALAXY daily quota 2/24h")
        return (False, None, "")

    if plan and plan.level == VIPPlan.Level.STAR:
        # 1 в 24ч
        last = CreationQuotaLog.objects.filter(user=user).order_by("-created_at").first()
        if last and last.created_at + timedelta(hours=24) > now:
            return (True, last.created_at + timedelta(hours=24), "STAR 1/24h")
        return (False, None, "")

    if plan and plan.level == VIPPlan.Level.GOLD:
        last = CreationQuotaLog.objects.filter(user=user).order_by("-created_at").first()
        if last and last.created_at + timedelta(hours=48) > now:
            return (True, last.created_at + timedelta(hours=48), "GOLD 1/48h")
        return (False, None, "")

    last = CreationQuotaLog.objects.filter(user=user).order_by("-created_at").first()
    if last and last.created_at + timedelta(hours=72) > now:
        return (True, last.created_at + timedelta(hours=72), "BASIC 1/72h")
    return (False, None, "")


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

def _make_6_digit_code() -> str:
    return f"{random.randint(0, 999999):06d}"


def _hash_email_change_code(salt: str, code: str) -> str:
    payload = f"{salt}:{code}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _build_tg_approval_token() -> str:
    return secrets.token_hex(16)


def _security_event_title(event_type: str) -> str:
    mapping = {
        SecurityEvent.Type.LOGIN_OK: "Успешный вход",
        SecurityEvent.Type.LOGIN_FAIL: "Неудачная попытка входа",
        SecurityEvent.Type.PASSWORD_CHANGED: "Пароль изменён",
        SecurityEvent.Type.TG_LINKED: "Telegram привязан",
        SecurityEvent.Type.TG_UNLINKED: "Telegram отвязан",
        SecurityEvent.Type.EMAIL_CHANGE_REQUEST: "Запрошена смена email",
        SecurityEvent.Type.EMAIL_CHANGED: "Email изменён",
        SecurityEvent.Type.TOTP_ENABLED: "2FA включён",
        SecurityEvent.Type.TOTP_DISABLED: "2FA отключён",
        SecurityEvent.Type.SESSION_REVOKED: "Сессия завершена",
    }
    return mapping.get(event_type, event_type.replace("_", " ").title())


def _security_event_description(event) -> str:
    meta = event.meta or {}

    if event.event_type == SecurityEvent.Type.LOGIN_OK:
        via = meta.get("via")
        if via == "password":
            return "Вход выполнен по паролю."
        if via:
            return f"Вход выполнен через: {via}."
        return "Вход в аккаунт выполнен успешно."

    if event.event_type == SecurityEvent.Type.LOGIN_FAIL:
        reason = meta.get("reason")
        return f"Неудачная попытка входа. Причина: {reason}." if reason else "Неудачная попытка входа."

    if event.event_type == SecurityEvent.Type.PASSWORD_CHANGED:
        return "Пароль аккаунта был успешно изменён."

    if event.event_type == SecurityEvent.Type.TG_LINKED:
        username = meta.get("telegram_username")
        if username:
            return f"Telegram-аккаунт @{username} был привязан."
        return "Telegram-аккаунт был привязан."

    if event.event_type == SecurityEvent.Type.TG_UNLINKED:
        username = meta.get("telegram_username")
        if username:
            return f"Telegram-аккаунт @{username} был отвязан."
        return "Telegram-аккаунт был отвязан."

    if event.event_type == SecurityEvent.Type.EMAIL_CHANGE_REQUEST:
        new_email = meta.get("new_email")
        if new_email:
            return f"Отправлен запрос на смену email на {new_email}."
        return "Отправлен запрос на смену email."

    if event.event_type == SecurityEvent.Type.EMAIL_CHANGED:
        old_email = meta.get("old_email")
        new_email = meta.get("new_email")
        if old_email and new_email:
            return f"Email изменён: {old_email} → {new_email}."
        if new_email:
            return f"Email изменён на {new_email}."
        return "Email аккаунта был изменён."

    if event.event_type == SecurityEvent.Type.TOTP_ENABLED:
        return "Двухфакторная аутентификация была включена."

    if event.event_type == SecurityEvent.Type.TOTP_DISABLED:
        return "Двухфакторная аутентификация была отключена."

    if event.event_type == SecurityEvent.Type.SESSION_REVOKED:
        if meta.get("all_except_current"):
            return "Все другие активные сессии были завершены."
        session_id = meta.get("session_id")
        if session_id:
            return f"Одна из сессий была завершена. ID: {session_id}."
        return "Сессия была завершена."

    if not meta:
        return ""

    try:
        return json.dumps(meta, ensure_ascii=False, indent=2)
    except Exception:
        return str(meta)


def _serialize_security_event(event):
    return {
        "id": event.id,
        "title": _security_event_title(event.event_type),
        "created_at": event.created_at,
        "ip": event.ip,
        "description": _security_event_description(event),
    }


def notify_user(
    *,
    user,
    request=None,
    message_text: str,
    title: str = "",
    link: str = "",
    level: str = Notification.Level.INFO,
    category: str = Notification.Category.SYSTEM,
    delivery_mode: str = Notification.DeliveryMode.BOTH,
):
    notification = None

    if delivery_mode in (
        Notification.DeliveryMode.INBOX,
        Notification.DeliveryMode.BOTH,
    ):
        notification = Notification.objects.create(
            user=user,
            title=(title or "").strip()[:140],
            message=(message_text or "").strip(),
            link=(link or "").strip(),
            level=level,
            category=category,
            delivery_mode=delivery_mode,
        )

        keep_ids = list(
            Notification.objects.filter(
                user=user,
                delivery_mode__in=[
                    Notification.DeliveryMode.INBOX,
                    Notification.DeliveryMode.BOTH,
                ],
            )
            .order_by("-created_at", "-id")
            .values_list("id", flat=True)[:100]
        )

        Notification.objects.filter(
            user=user,
            delivery_mode__in=[
                Notification.DeliveryMode.INBOX,
                Notification.DeliveryMode.BOTH,
            ],
        ).exclude(id__in=keep_ids).delete()

    if request is not None and delivery_mode in (
        Notification.DeliveryMode.TOAST,
        Notification.DeliveryMode.BOTH,
    ):
        tag_map = {
            Notification.Level.INFO: "info",
            Notification.Level.SUCCESS: "success",
            Notification.Level.WARNING: "warning",
            Notification.Level.ERROR: "error",
            Notification.Level.URGENT: "error",
        }
        extra_tags = tag_map.get(level, "info")
        text = (title or message_text or "").strip()
        messages.add_message(request, messages.INFO, text, extra_tags=extra_tags)

    return notification


@login_required
def dashboard(request):
    top_sales_users = (
        CustomUser.objects.select_related('profile')
        .annotate(
            text_sales=Count('text_orders', distinct=True),
            art_sales=Count('artwork_orders', distinct=True),
        )
        .annotate(sales_count=F('text_sales') + F('art_sales'))
        .order_by('-sales_count')[:3]
    )

    top_popular_users = (
        CustomUser.objects.select_related('profile')
        .annotate(popularity=Coalesce(F('profile__popularity'), Value(0)))
        .order_by('-popularity')[:3]
    )

    top_texts = TextProduct.objects.select_related('owner').filter(
        status=TextProduct.Status.APPROVED,
        is_active=True
    ).annotate(
        sales=Count('orders')
    ).order_by('-sales')[:3]

    top_artworks = (Artwork.objects.select_related('owner')
        .filter(status=Artwork.Status.APPROVED, is_active=True)
        .annotate(sales=Count('orders'))
        .order_by('-sales')[:3]
    )

    orders_count = TextProductOrder.objects.count() + ArtworkOrder.objects.count()

    sessions = Session.objects.filter(expire_date__gte=timezone.now())
    user_ids = {s.get_decoded().get('_auth_user_id') for s in sessions if s.get_decoded().get('_auth_user_id')}
    visits_count = len(user_ids)

    products_total = (
        TextProduct.objects.filter(status=TextProduct.Status.APPROVED, is_active=True).count()
        +
        Artwork.objects.filter(status=Artwork.Status.APPROVED, is_active=True)
                       .filter(Q(available_copies__gt=0) | Q(available_copies__isnull=True)).count()
    )

    news_items = News.objects.filter(is_published=True).order_by('-published_at')[:10]

    unread_notifications = request.user.notifications.filter(
        delivery_mode__in=[
            Notification.DeliveryMode.INBOX,
            Notification.DeliveryMode.BOTH,
        ],
        is_read=False,
    )

    if request.GET.get('welcome') == '1':
        messages.success(request, 'Добро пожаловать на панель управления!')

    return render(request, 'dashboard.html', {
        'top_sales_users': top_sales_users,
        'top_popular_users': top_popular_users,
        'top_popular_products': list(top_texts) + list(top_artworks),
        'orders_count': orders_count,
        'visits_count': visits_count,
        'product_count': products_total,
        'news_items': news_items,
        'unread_notifications': unread_notifications,
    })


@login_required
def edit_profile(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)

    if request.method == "POST":
        which = (request.POST.get("which") or "user").strip()

        if which == "user":
            form = ProfileEditForm(
                request.POST,
                request.FILES,
                instance=request.user,
            )
            theme_form = ProfileThemeForm(
                prefix="theme",
                instance=profile,
                user=request.user,
            )

            if form.is_valid():
                form.save()
                messages.success(request, "Профиль обновлён.")
                return redirect("edit_profile")

        elif which == "theme":
            form = ProfileEditForm(instance=request.user)
            theme_form = ProfileThemeForm(
                request.POST,
                prefix="theme",
                instance=profile,
                user=request.user,
            )

            if theme_form.is_valid():
                theme_form.save()
                messages.success(request, "Тема профиля обновлена.")
                return redirect("edit_profile")

        else:
            form = ProfileEditForm(instance=request.user)
            theme_form = ProfileThemeForm(
                prefix="theme",
                instance=profile,
                user=request.user,
            )
            messages.error(request, "Неизвестный тип формы.")

    else:
        form = ProfileEditForm(instance=request.user)
        theme_form = ProfileThemeForm(
            prefix="theme",
            instance=profile,
            user=request.user,
        )

    popularity = profile.popularity
    active_plan = get_active_vip_plan(request.user)
    vip_boost = active_plan.popularity_boost if active_plan else 0

    all_backgrounds = list(
        ProfileBackgroundTheme.objects.filter(
            is_active=True,
            is_selectable=True,
        ).order_by("sort_order", "id")
    )

    all_themes = list(
        ProfileTheme.objects.filter(
            is_active=True,
            is_selectable=True,
        ).order_by("sort_order", "id")
    )

    available_themes = [
        t for t in all_themes
        if user_can_use_theme(request.user, t)
    ]

    available_backgrounds = [
        bg for bg in all_backgrounds
        if user_can_use_background(request.user, bg)
        and bg.source_type != ProfileBackgroundTheme.SourceType.VIP
    ]

    active_background_payload = resolve_profile_background(profile)
    active_theme_payload = resolve_profile_theme(profile)


    text_products = (
        TextProduct.objects
        .filter(owner=request.user, status=TextProduct.Status.APPROVED, is_active=True)
        .annotate(
            sales_count=Count(
                "orders",
                filter=Q(orders__status__in=[
                    TextProductOrder.Status.HELD,
                    TextProductOrder.Status.COMPLETED,
                ]),
                distinct=True,
            ),
            avg_rating=Avg("ratings__rating"),
            ratings_count=Count("ratings", distinct=True),
        )
    )

    artworks = (
        Artwork.objects
        .filter(owner=request.user, status=Artwork.Status.APPROVED, is_active=True)
        .filter(Q(available_copies__gt=0) | Q(available_copies__isnull=True))
        .annotate(
            sales_count=Count(
                "orders",
                filter=Q(orders__status__in=[
                    ArtworkOrder.Status.COMPLETED,
                    ArtworkOrder.Status.RELEASED,
                ]),
                distinct=True,
            )
        )
        .prefetch_related("pages")
        .order_by("-updated_at", "-created_at")
    )
    
    total_products_count = text_products.count() + artworks.count()

    achievements_qs = (
        UserAchievement.objects
        .filter(user=request.user)
        .select_related("achievement")
        .order_by("-unlocked_at")
    )

    gifts_qs = (
        Gift.objects
        .filter(recipient=request.user)
        .select_related("sender", "template")
        .order_by("-sent_at")
    )

    all_gift_groups = _build_gift_groups(gifts_qs)
    gift_groups_page_obj = _paginate_named(request, all_gift_groups, "gifts_page", per_page=12)
    gift_groups = list(gift_groups_page_obj.object_list)

    achievements_page_obj = _paginate_named(request, list(achievements_qs), "ach_page", per_page=12)
    achievements = list(achievements_page_obj.object_list)


    me = (
        request.user.__class__.objects
        .filter(pk=request.user.pk)
        .annotate(
            text_sales=Count("text_orders", distinct=True),
            art_sales=Count(
                "artwork_orders",
                filter=Q(artwork_orders__status__in=[
                    ArtworkOrder.Status.COMPLETED,
                    ArtworkOrder.Status.RELEASED,
                ]),
                distinct=True,
            ),
        )
        .annotate(total_sales=F("text_sales") + F("art_sales"))
        .values("total_sales", "text_sales", "art_sales")
        .first()
        or {"total_sales": 0, "text_sales": 0, "art_sales": 0}
    )


    gift_group_payloads_json = {}

    for group in gift_groups:
        tpl_id = group["template_id"]
        payload = []

        for gift in group["items"]:
            payload.append({
                "sender": gift.sender.get_display_name() if gift.sender else "Неизвестный отправитель",
                "sent_at": timezone.localtime(gift.sent_at).strftime("%d.%m.%Y %H:%M") if gift.sent_at else "",
                "message": (gift.message or "").strip(),
                "can_view_message": True,
            })

        gift_group_payloads_json[tpl_id] = json.dumps(payload, ensure_ascii=False)

    return render(request, "profile.html", {
        "form": form,
        "theme_form": theme_form,
        "profile": profile,
        "popularity_base": popularity,
        "vip_boost": vip_boost,
        "text_products": text_products,
        "artworks": artworks,
        "achievements": achievements,
        "fixed_colors": FIXED_COLORS,
        "total_sales": me["total_sales"],
        "sales_breakdown": me,
        "active_plan": active_plan,
        "vip_level": active_plan.level if active_plan else None,
        "gifts": gifts_qs,
        "gift_groups": gift_groups,
        "gift_groups_page_obj": gift_groups_page_obj,
        "achievements": achievements,
        "achievements_page_obj": achievements_page_obj,
        "gift_group_payloads_json": gift_group_payloads_json,
        "lessons": [],
        "total_products_count": total_products_count,
        "available_backgrounds": available_backgrounds,
        "active_background_payload": active_background_payload,
        "available_themes": available_themes,
        "active_theme_payload": active_theme_payload,
        "gift_group_payloads_json": gift_group_payloads_json,
    })

@login_required
@require_POST
@csrf_protect
def delete_avatar(request):
    user = request.user

    old_name = user.profile_image.name if user.profile_image else None

    if old_name:
        storage = user.profile_image.storage
        user.profile_image.delete(save=False)
        user.profile_image = ''
        user.save(update_fields=['profile_image'])

        if storage.exists(old_name):
            storage.delete(old_name)

    return JsonResponse({
        "ok": True,
        "url": user.profile_image_url,
    })


@login_required
def user_settings(request):
    current_language = getattr(request, "LANGUAGE_CODE", settings.LANGUAGE_CODE)
    if "-" in current_language:
        current_language = current_language.split("-")[0]

    profile, _ = Profile.objects.get_or_create(user=request.user)

    pending_deletion = bool(
        profile.deletion_requested_at and not profile.deletion_confirmed_at
    )

    sessions_qs = (
        UserSession.objects
        .filter(user=request.user, revoked_at__isnull=True)
        .order_by("-last_seen", "-id")
    )
    sessions = list(sessions_qs[:8])
    has_more_sessions = sessions_qs.count() > 8

    security_events_qs = (
        SecurityEvent.objects
        .filter(user=request.user)
        .order_by("-created_at", "-id")
    )
    security_events = [_serialize_security_event(e) for e in security_events_qs[:8]]
    has_more_security_events = security_events_qs.count() > 8

    totp = getattr(request.user, "totp", None)

    recovery_phrase = getattr(request.user, "recovery_phrase", None)
    recovery_phrase_once = request.session.pop("recovery_phrase_once", None)

    recovery_show_token = request.session.get("recovery_show_token", "")
    recovery_show_pending = False
    if recovery_show_token:
        rs = RecoveryPhraseAccessSession.objects.filter(
            token=recovery_show_token,
            user=request.user,
            purpose=RecoveryPhraseAccessSession.Purpose.SHOW,
            status=RecoveryPhraseAccessSession.Status.PENDING,
        ).first()
        recovery_show_pending = bool(rs and not rs.is_expired())

    return render(request, "user_settings.html", {
        "profile": profile,
        "current_language": current_language,
        "languages": settings.LANGUAGES,
        "pending_deletion": pending_deletion,

        "sessions": sessions,
        "has_more_sessions": has_more_sessions,

        "security_events": security_events,
        "has_more_security_events": has_more_security_events,

        "totp_enabled": bool(totp and totp.enabled),

        "current_session_key": request.session.session_key,
        "totp_pending_secret": request.session.get("totp_pending_secret", ""),
        "tg_link_token_once": request.session.pop("tg_link_token_once", None),
        "masked_email": mask_email(request.user.email),
        "link_bot_username": getattr(settings, "LINK_BOT_USERNAME", "ospyral_link_bot").lstrip("@"),

        "support_bot_username": getattr(settings, "SUPPORT_BOT_USERNAME", "ospyral_support_bot").lstrip("@"),
        "can_open_support_bot": bool(
            profile.telegram_chat_id and profile.telegram_verified_at
        ),

        "language_form": LanguageSettingsForm(
            languages=settings.LANGUAGES,
            initial={"language": current_language}
        ),
        "change_password_form": ChangePasswordSettingsForm(user=request.user),
        "nsfw_form": NSFWSettingsForm(
            profile=profile,
            initial={
                "show_nsfw": profile.show_nsfw,
                "confirm_adult": profile.nsfw_age_confirmed,
            }
        ),
        "password_confirm_form": PasswordConfirmationForm(user=request.user),
        "totp_code_form": TOTPCodeForm(),
        "totp_disable_form": TOTPDisableForm(user=request.user),
        "deletion_request_form": AccountDeletionRequestForm(user=request.user),
        "deletion_confirm_form": AccountDeletionConfirmForm(),
        "partners_bot_username": getattr(settings, "PARTNERS_BOT_USERNAME", "ospyral_partners_bot").lstrip("@"),
        "can_open_partner_bot": bool(
            profile.telegram_chat_id and profile.telegram_verified_at
        ),

        "recovery_phrase_exists": bool(recovery_phrase),
        "recovery_phrase_created_at": getattr(recovery_phrase, "created_at", None),
        "recovery_phrase_rotated_at": getattr(recovery_phrase, "rotated_at", None),
        "recovery_phrase_once": recovery_phrase_once,
        "recovery_show_pending": recovery_show_pending,
    })


@login_required
def settings_security_logs(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)

    security_events_qs = (
        SecurityEvent.objects
        .filter(user=request.user)
        .order_by("-created_at", "-id")
    )

    security_events = [_serialize_security_event(e) for e in security_events_qs]

    return render(request, "user_settings.html", {
        "profile": profile,
        "current_language": getattr(request, "LANGUAGE_CODE", settings.LANGUAGE_CODE).split("-")[0],
        "languages": settings.LANGUAGES,
        "pending_deletion": bool(
            profile.deletion_requested_at and not profile.deletion_confirmed_at
        ),

        "sessions": list(
            UserSession.objects
            .filter(user=request.user, revoked_at__isnull=True)
            .order_by("-last_seen", "-id")[:8]
        ),
        "has_more_sessions": False,

        "security_events": security_events,
        "has_more_security_events": False,
        "showing_all_security_logs": True,

        "totp_enabled": bool(getattr(getattr(request.user, "totp", None), "enabled", False)),

        "current_session_key": request.session.session_key,
        "totp_pending_secret": request.session.get("totp_pending_secret", ""),
        "tg_link_token_once": request.session.pop("tg_link_token_once", None),
        "masked_email": mask_email(request.user.email),
        "link_bot_username": getattr(settings, "LINK_BOT_USERNAME", "ospyral_link_bot").lstrip("@"),

        "support_bot_username": getattr(settings, "SUPPORT_BOT_USERNAME", "ospyral_support_bot").lstrip("@"),
        "can_open_support_bot": bool(profile.telegram_chat_id and profile.telegram_verified_at),

        "language_form": LanguageSettingsForm(
            languages=settings.LANGUAGES,
            initial={"language": getattr(request, "LANGUAGE_CODE", settings.LANGUAGE_CODE).split("-")[0]}
        ),
        "change_password_form": ChangePasswordSettingsForm(user=request.user),
        "nsfw_form": NSFWSettingsForm(
            profile=profile,
            initial={
                "show_nsfw": profile.show_nsfw,
                "confirm_adult": profile.nsfw_age_confirmed,
            }
        ),
        "password_confirm_form": PasswordConfirmationForm(user=request.user),
        "totp_code_form": TOTPCodeForm(),
        "totp_disable_form": TOTPDisableForm(user=request.user),
        "deletion_request_form": AccountDeletionRequestForm(user=request.user),
        "deletion_confirm_form": AccountDeletionConfirmForm(),
        "partners_bot_username": getattr(settings, "PARTNERS_BOT_USERNAME", "ospyral_partners_bot").lstrip("@"),
        "can_open_partner_bot": bool(profile.telegram_chat_id and profile.telegram_verified_at),
    })


@login_required
@require_POST
@csrf_protect
def settings_partner_start(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)

    if not profile.telegram_chat_id or not profile.telegram_verified_at:
        messages.error(request, "Сначала привяжите Telegram-аккаунт в настройках.")
        return redirect("user_settings")

    has_open = PartnerApplication.objects.filter(
        user=request.user,
        status__in=[
            PartnerApplication.Status.NEW,
            PartnerApplication.Status.IN_REVIEW,
            PartnerApplication.Status.WAITING_REPLY,
        ],
    ).exists()
    if has_open:
        messages.info(request, "У вас уже есть активная партнёрская заявка. Дождитесь ответа или завершения текущей.")
        return redirect("user_settings")

    recent = PartnerApplication.objects.filter(
        user=request.user,
        created_at__gte=timezone.now() - timedelta(days=14),
    ).exists()
    if recent:
        messages.info(request, "Новая заявка на партнёрство доступна не чаще одного раза в 14 дней.")
        return redirect("user_settings")

    PartnerBotStartToken.objects.filter(
        user=request.user,
        used_at__isnull=True,
    ).delete()

    raw_token = secrets.token_hex(16)
    PartnerBotStartToken.objects.create(
        user=request.user,
        token=raw_token,
        expires_at=timezone.now() + timedelta(minutes=10),
        issued_for_chat_id=profile.telegram_chat_id,
        ip=request.META.get("REMOTE_ADDR"),
        user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:1000],
    )

    bot_username = getattr(settings, "PARTNERS_BOT_USERNAME", "ospyral_partners_bot").lstrip("@")
    return redirect(f"https://t.me/{bot_username}?start=partner_{raw_token}")


@login_required
@require_POST
@csrf_protect
def settings_change_language(request):
    form = LanguageSettingsForm(request.POST, languages=settings.LANGUAGES)
    if not form.is_valid():
        messages.error(request, "Выбран недопустимый язык.")
        return redirect("user_settings")

    lang = form.cleaned_data["language"]
    translation.activate(lang)
    response = redirect("user_settings")
    response.set_cookie(
        settings.LANGUAGE_COOKIE_NAME,
        lang,
        max_age=60 * 60 * 24 * 365,
    )
    messages.success(request, "Язык интерфейса обновлён.")
    return response

@login_required
@require_POST
@csrf_protect
def settings_change_password(request):
    form = ChangePasswordSettingsForm(request.POST, user=request.user)
    if not form.is_valid():
        for _, errors in form.errors.items():
            for err in errors:
                messages.error(request, err)
        return redirect("user_settings")

    if not require_totp_if_enabled(request):
        return redirect("user_settings")

    new_password = form.cleaned_data["new_password1"]
    request.user.set_password(new_password)
    request.user.save(update_fields=["password"])
    update_session_auth_hash(request, request.user)

    SecurityEvent.objects.create(
        user=request.user,
        event_type=SecurityEvent.Type.PASSWORD_CHANGED
    )

    notify_user(
        user=request.user,
        request=request,
        title="Пароль изменён",
        message_text="Пароль вашего аккаунта был успешно обновлён.",
        level=Notification.Level.SUCCESS,
        category=Notification.Category.SECURITY,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/settings/",
    )
    return redirect("user_settings")



@login_required
@require_POST
@csrf_protect
def settings_update_nsfw(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    form = NSFWSettingsForm(request.POST, profile=profile)

    if not form.is_valid():
        for _, errors in form.errors.items():
            for err in errors:
                messages.error(request, err)
        return redirect("user_settings")

    show_nsfw = bool(form.cleaned_data["show_nsfw"])
    confirm_adult = bool(form.cleaned_data["confirm_adult"])

    profile.show_nsfw = show_nsfw

    if confirm_adult and not profile.nsfw_age_confirmed:
        profile.nsfw_age_confirmed = True
        profile.nsfw_confirmed_at = timezone.now()

    profile.save(update_fields=["show_nsfw", "nsfw_age_confirmed", "nsfw_confirmed_at"])
    messages.success(request, "Настройки NSFW-контента обновлены.")
    return redirect("user_settings")


@login_required
@require_POST
@csrf_protect
def settings_tg_link_start(request):
    form = PasswordConfirmationForm(request.POST, user=request.user)
    if not form.is_valid():
        messages.error(request, "Пароль указан неверно.")
        return redirect("user_settings")

    profile, _ = Profile.objects.get_or_create(user=request.user)

    if profile.telegram_chat_id and profile.telegram_verified_at:
        messages.info(request, "Telegram уже привязан к вашему аккаунту.")
        return redirect("user_settings")

    TelegramLinkToken.objects.filter(
        user=request.user,
        used=False,
        expires_at__gte=timezone.now(),
    ).delete()

    token = secrets.token_hex(16)
    TelegramLinkToken.objects.create(
        user=request.user,
        token=token,
        expires_at=timezone.now() + timedelta(minutes=10),
        used=False,
    )

    request.session["tg_link_token_once"] = token
    notify_user(
        user=request.user,
        request=request,
        title="Токен привязки Telegram создан",
        message_text="Откройте бота и выполните команду /link TOKEN.",
        level=Notification.Level.SUCCESS,
        category=Notification.Category.SECURITY,
        delivery_mode=Notification.DeliveryMode.TOAST,
        link="/settings/",
    )
    return redirect("user_settings")



@login_required
@require_POST
@csrf_protect
def settings_tg_unlink(request):
    form = PasswordConfirmationForm(request.POST, user=request.user)
    if not form.is_valid():
        messages.error(request, "Пароль указан неверно.")
        return redirect("user_settings")

    if not require_totp_if_enabled(request):
        return redirect("user_settings")


    profile = request.user.profile
    old_chat_id = profile.telegram_chat_id
    old_username = profile.telegram_username

    profile.telegram_chat_id = None
    profile.telegram_username = ""
    profile.telegram_verified_at = None
    profile.save(update_fields=["telegram_chat_id", "telegram_username", "telegram_verified_at"])

    TelegramLinkToken.objects.filter(
        user=request.user,
        used=False,
        expires_at__gte=timezone.now(),
    ).delete()

    SecurityEvent.objects.create(
        user=request.user,
        event_type=SecurityEvent.Type.TG_UNLINKED,
        meta={
            "telegram_chat_id": old_chat_id,
            "telegram_username": old_username,
        },
    )

    notify_user(
        user=request.user,
        request=request,
        title="Telegram отвязан",
        message_text="Привязка Telegram-аккаунта была удалена.",
        level=Notification.Level.WARNING,
        category=Notification.Category.SECURITY,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/settings/",
    )
    return redirect("user_settings")


@login_required
@require_POST
@csrf_protect
def settings_revoke_session(request):
    form = RevokeSessionForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Некорректный идентификатор сессии.")
        return redirect("user_settings")

    sid = form.cleaned_data["session_id"]
    s = UserSession.objects.filter(user=request.user, id=sid, revoked_at__isnull=True).first()
    if not s:
        messages.error(request, "Сессия не найдена.")
        return redirect("user_settings")

    s.revoked_at = timezone.now()
    s.save(update_fields=["revoked_at"])
    Session.objects.filter(session_key=s.session_key).delete()

    SecurityEvent.objects.create(
        user=request.user,
        event_type=SecurityEvent.Type.SESSION_REVOKED,
        meta={"session_id": sid},
    )

    notify_user(
        user=request.user,
        request=request,
        title="Сессия завершена",
        message_text=f"Одна из активных сессий была завершена. ID: {sid}.",
        level=Notification.Level.WARNING,
        category=Notification.Category.SECURITY,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/settings/",
    )
    return redirect("user_settings")



@login_required
@require_POST
@csrf_protect
def settings_revoke_all_sessions(request):
    current = request.session.session_key
    qs = UserSession.objects.filter(user=request.user, revoked_at__isnull=True).exclude(session_key=current)
    keys = list(qs.values_list("session_key", flat=True))
    qs.update(revoked_at=timezone.now())

    if keys:
        Session.objects.filter(session_key__in=keys).delete()

    SecurityEvent.objects.create(
        user=request.user,
        event_type=SecurityEvent.Type.SESSION_REVOKED,
        meta={"all_except_current": True},
    )

    notify_user(
        user=request.user,
        request=request,
        title="Другие сессии завершены",
        message_text="Все другие активные сессии вашего аккаунта были завершены.",
        level=Notification.Level.WARNING,
        category=Notification.Category.SECURITY,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/settings/",
    )
    return redirect("user_settings")


@login_required
@require_POST
@csrf_protect
def settings_totp_begin(request):
    form = PasswordConfirmationForm(request.POST, user=request.user)
    if not form.is_valid():
        messages.error(request, "Пароль указан неверно.")
        return redirect("user_settings")

    secret = pyotp.random_base32()
    request.session["totp_pending_secret"] = secret
    notify_user(
        user=request.user,
        request=request,
        title="Секрет 2FA создан",
        message_text="Отсканируйте QR-код или введите ключ вручную, чтобы завершить настройку.",
        level=Notification.Level.SUCCESS,
        category=Notification.Category.SECURITY,
        delivery_mode=Notification.DeliveryMode.TOAST,
        link="/settings/",
    )
    return redirect("user_settings")


@login_required
@require_POST
@csrf_protect
def settings_totp_confirm(request):
    secret = request.session.get("totp_pending_secret", "")
    if not secret:
        messages.error(request, "Сессия настройки 2FA не найдена. Начните заново.")
        return redirect("user_settings")

    form = TOTPCodeForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Введите код 2FA.")
        return redirect("user_settings")

    code = form.cleaned_data["totp_code"]

    obj, _ = UserTOTP.objects.get_or_create(user=request.user, defaults={"secret": secret})
    obj.secret = secret
    obj.enabled = False
    obj.enabled_at = None
    obj.last_used_step = 0
    obj.save(update_fields=["secret", "enabled", "enabled_at", "last_used_step"])

    if not verify_totp_once(obj, code):
        messages.error(request, "Неверный код 2FA.")
        return redirect("user_settings")

    obj.enabled = True
    obj.enabled_at = timezone.now()
    obj.save(update_fields=["enabled", "enabled_at"])

    request.session.pop("totp_pending_secret", None)
    SecurityEvent.objects.create(
        user=request.user,
        event_type=SecurityEvent.Type.TOTP_ENABLED
    )

    notify_user(
        user=request.user,
        request=request,
        title="2FA включён",
        message_text="Двухфакторная аутентификация была успешно включена для вашего аккаунта.",
        level=Notification.Level.SUCCESS,
        category=Notification.Category.SECURITY,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/settings/",
    )
    return redirect("user_settings")

@login_required
@require_POST
@csrf_protect
def settings_totp_disable(request):
    form = TOTPDisableForm(request.POST, user=request.user)
    if not form.is_valid():
        for _, errors in form.errors.items():
            for err in errors:
                messages.error(request, err)
        return redirect("user_settings")

    obj = getattr(request.user, "totp", None)
    if not obj or not obj.enabled:
        messages.error(request, "2FA не включён.")
        return redirect("user_settings")

    if not verify_totp_once(obj, form.cleaned_data["totp_code"]):
        messages.error(request, "Неверный код 2FA.")
        return redirect("user_settings")

    obj.enabled = False
    obj.save(update_fields=["enabled"])

    SecurityEvent.objects.create(
        user=request.user,
        event_type=SecurityEvent.Type.TOTP_DISABLED
    )

    notify_user(
        user=request.user,
        request=request,
        title="2FA отключён",
        message_text="Двухфакторная аутентификация была отключена для вашего аккаунта.",
        level=Notification.Level.WARNING,
        category=Notification.Category.SECURITY,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/settings/",
    )
    return redirect("user_settings")


@login_required
@require_POST
@csrf_protect
def settings_request_deletion(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)

    if profile.deletion_requested_at and not profile.deletion_confirmed_at:
        notify_user(
            user=request.user,
            request=request,
            title="Запрос на удаление уже создан",
            message_text="Проверьте почту и введите код подтверждения удаления.",
            level=Notification.Level.INFO,
            category=Notification.Category.SECURITY,
            delivery_mode=Notification.DeliveryMode.TOAST,
            link="/settings/",
        )
        return redirect("user_settings")

    form = AccountDeletionRequestForm(request.POST, user=request.user)
    if not form.is_valid():
        messages.error(request, "Пароль указан неверно.")
        return redirect("user_settings")

    if not require_totp_if_enabled(request):
        return redirect("user_settings")


    AccountDeletionCode.objects.filter(user=request.user, used=False).delete()

    adc, code = AccountDeletionCode.issue_for_user(request.user, ttl_minutes=30)
    expires = adc.expires_at

    profile.deletion_requested_at = timezone.now()
    profile.deletion_confirmed_at = None
    profile.deletion_scheduled_at = None
    profile.save(update_fields=[
        "deletion_requested_at",
        "deletion_confirmed_at",
        "deletion_scheduled_at",
    ])

    EmailMessage(
        subject="Подтверждение удаления аккаунта Ospyral",
        body=(
            "Вы запросили удаление аккаунта Ospyral.\n\n"
            f"Код подтверждения: {code}\n"
            f"Код действителен до {expires.strftime('%H:%M %d.%m.%Y')}.\n\n"
            "После подтверждения аккаунт будет деактивирован, "
            "ваши продукты будут сняты с продажи, но останутся доступными у тех "
            "пользователей, которые уже их приобрели.\n"
            "В течение 7 дней после подтверждения вы сможете запросить "
            "восстановление через поддержку, пока данные окончательно не удалены."
        ),
        to=[request.user.email]
    ).send()

    notify_user(
        user=request.user,
        request=request,
        title="Запрошено удаление аккаунта",
        message_text="На ваш email отправлен код подтверждения удаления аккаунта.",
        level=Notification.Level.WARNING,
        category=Notification.Category.SECURITY,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/settings/",
    )
    return redirect("user_settings")

@login_required
@require_POST
@csrf_protect
def settings_confirm_deletion(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    form = AccountDeletionConfirmForm(request.POST)

    if not form.is_valid():
        for _, errors in form.errors.items():
            for err in errors:
                messages.error(request, err)
        return redirect("user_settings")

    if not require_totp_if_enabled(request):
        return redirect("user_settings")

    code_input = form.cleaned_data["delete_code"]

    adc = (
        AccountDeletionCode.objects
        .filter(
            user=request.user,
            used=False,
            expires_at__gte=timezone.now(),
        )
        .order_by("-created_at")
        .first()
    )

    if not adc or not adc.check_code(code_input):
        messages.error(request, "Неверный или просроченный код подтверждения удаления.")
        return redirect("user_settings")

    adc.used = True
    adc.save(update_fields=["used"])

    notify_user(
        user=request.user,
        request=request,
        title="Аккаунт поставлен на удаление",
        message_text=(
            "Аккаунт деактивирован и поставлен в очередь на окончательное удаление "
            "через 7 дней."
        ),
        level=Notification.Level.URGENT,
        category=Notification.Category.SECURITY,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/support/",
    )

    _soft_delete_user_and_products(request.user, profile, days_grace=7)
    logout(request)
    return redirect("home")


@login_required
@require_POST
@csrf_protect
def settings_email_change_begin(request):
    form = PasswordConfirmationForm(request.POST, user=request.user)
    if not form.is_valid():
        messages.error(request, "Пароль указан неверно.")
        return redirect("user_settings")
    
    if not require_totp_if_enabled(request):
        return redirect("user_settings")


    profile, _ = Profile.objects.get_or_create(user=request.user)
    if not profile.telegram_chat_id or not profile.telegram_verified_at:
        messages.error(request, "Сначала привяжите и подтвердите Telegram.")
        return redirect("user_settings")

    new_email = (request.POST.get("new_email") or "").strip().lower()
    if not new_email:
        messages.error(request, "Укажите новый email.")
        return redirect("user_settings")

    if new_email == (request.user.email or "").strip().lower():
        messages.error(request, "Это уже ваш текущий email.")
        return redirect("user_settings")

    if CustomUser.objects.filter(email__iexact=new_email).exclude(pk=request.user.pk).exists():
        messages.error(request, "Этот email уже используется другим аккаунтом.")
        return redirect("user_settings")

    EmailChangeRequest.objects.filter(
        user=request.user,
        used=False,
        expires_at__gte=timezone.now(),
    ).delete()

    TelegramApprovalRequest.objects.filter(
        user=request.user,
        purpose=TelegramApprovalRequest.Purpose.EMAIL_CHANGE,
        status=TelegramApprovalRequest.Status.PENDING,
        expires_at__gte=timezone.now(),
    ).delete()

    salt = secrets.token_hex(8)
    code = _make_6_digit_code()

    email_req = EmailChangeRequest.objects.create(
        user=request.user,
        new_email=new_email,
        salt=salt,
        code_hash=_hash_email_change_code(salt, code),
        expires_at=timezone.now() + timedelta(minutes=15),
        used=False,
    )

    tg_req = TelegramApprovalRequest.objects.create(
        user=request.user,
        purpose=TelegramApprovalRequest.Purpose.EMAIL_CHANGE,
        token=_build_tg_approval_token(),
        status=TelegramApprovalRequest.Status.PENDING,
        expires_at=timezone.now() + timedelta(minutes=15),
        email_change_request=email_req,
        meta={
            "current_email": request.user.email,
            "new_email": new_email,
        },
    )

    SecurityEvent.objects.create(
        user=request.user,
        event_type=SecurityEvent.Type.EMAIL_CHANGE_REQUEST,
        meta={
            "new_email": new_email,
            "telegram_approval_token": tg_req.token,
        },
    )

    from ..services.telegram_security import send_email_change_approval_message
    async_to_sync(send_email_change_approval_message)(
        chat_id=profile.telegram_chat_id,
        approval_token=tg_req.token,
        current_email=request.user.email,
        new_email=new_email,
        expires_at=tg_req.expires_at,
    )

    notify_user(
        user=request.user,
        request=request,
        title="Запрошена смена email",
        message_text=f"Создан запрос на смену email на {new_email}. Подтвердите его в Telegram.",
        level=Notification.Level.WARNING,
        category=Notification.Category.SECURITY,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/settings/",
    )

    return redirect("user_settings")


@login_required
@require_POST
@csrf_protect
def settings_support_start(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)

    if not profile.telegram_chat_id or not profile.telegram_verified_at:
        messages.error(request, "Сначала привяжите и подтвердите Telegram в настройках.")
        return redirect("user_settings")

    SupportBotStartToken.objects.filter(
        user=request.user,
        used_at__isnull=True,
    ).delete()

    raw_token = secrets.token_hex(16)
    SupportBotStartToken.objects.create(
        user=request.user,
        token=raw_token,
        expires_at=timezone.now() + timedelta(minutes=10),
        issued_for_chat_id=profile.telegram_chat_id,
        ip=request.META.get("REMOTE_ADDR"),
        user_agent=(request.META.get("HTTP_USER_AGENT") or "")[:1000],
    )

    bot_username = getattr(settings, "SUPPORT_BOT_USERNAME", "ospyral_support_bot").lstrip("@")
    return redirect(f"https://t.me/{bot_username}?start=support_{raw_token}")



@login_required
def user_profile_view(request, username):
    visited_user = get_object_or_404(CustomUser.objects.select_related("profile"), username=username)

    if request.user == visited_user:
        return redirect("edit_profile")

    register_profile_visit(request, visited_user)

    profile, _ = Profile.objects.get_or_create(user=visited_user)
    popularity = profile.popularity
    active_plan = get_active_vip_plan(visited_user)
    vip_boost = active_plan.popularity_boost if active_plan else 0

    active_background_payload = resolve_profile_background(profile)
    active_theme_payload = resolve_profile_theme(profile)


    text_products = (
        TextProduct.objects
        .filter(owner=visited_user, status=TextProduct.Status.APPROVED, is_active=True)
        .annotate(
            total_sales=Count(
                "orders",
                filter=Q(orders__status__in=[
                    TextProductOrder.Status.HELD,
                    TextProductOrder.Status.COMPLETED,
                ]),
                distinct=True,
            ),
            avg_rating=Avg("ratings__rating"),
            ratings_count=Count("ratings", distinct=True),
        )
    )

    artworks = (
        Artwork.objects
        .filter(owner=visited_user, status=Artwork.Status.APPROVED, is_active=True)
        .filter(Q(available_copies__gt=0) | Q(available_copies__isnull=True))
        .annotate(
            sales_count=Count(
                "orders",
                filter=Q(orders__status__in=[
                    ArtworkOrder.Status.COMPLETED,
                    ArtworkOrder.Status.RELEASED,
                ]),
                distinct=True,
            )
        )
        .prefetch_related("pages")
        .order_by("-updated_at", "-created_at")
    )

    agg = (
        CustomUser.objects
        .filter(pk=visited_user.pk)
        .annotate(
            text_sales=Coalesce(
                Count(
                    "text_orders",
                    filter=Q(text_orders__status__in=[
                        TextProductOrder.Status.HELD,
                        TextProductOrder.Status.COMPLETED,
                    ]),
                    distinct=True,
                ),
                0,
            ),
            art_sales=Coalesce(
                Count(
                    "artwork_orders",
                    filter=Q(artwork_orders__status__in=[
                        ArtworkOrder.Status.COMPLETED,
                        ArtworkOrder.Status.RELEASED,
                    ]),
                    distinct=True,
                ),
                0,
            ),
        )
        .annotate(total_sales=F("text_sales") + F("art_sales"))
        .values("total_sales", "text_sales", "art_sales")
        .first()
        or {"total_sales": 0, "text_sales": 0, "art_sales": 0}
    )

    total_products_count = text_products.count() + artworks.count()

    achievements_qs = (
        UserAchievement.objects
        .filter(user=visited_user)
        .select_related("achievement")
        .order_by("-unlocked_at")
    )

    gifts_qs = (
        Gift.objects
        .filter(recipient=visited_user)
        .select_related("template", "sender")
        .order_by("-sent_at")
    )

    all_gift_groups = _build_gift_groups(gifts_qs)
    gift_groups_page_obj = _paginate_named(request, all_gift_groups, "gifts_page", per_page=12)
    gift_groups = list(gift_groups_page_obj.object_list)

    achievements_page_obj = _paginate_named(request, list(achievements_qs), "ach_page", per_page=12)
    achievements = list(achievements_page_obj.object_list)

    gift_group_payloads_json = {}
    for group in gift_groups:
        tpl_id = group["template_id"]
        payload = []

        for gift in group["items"]:
            payload.append({
                "sender": gift.sender.get_display_name() if gift.sender else "Неизвестный отправитель",
                "sent_at": timezone.localtime(gift.sent_at).strftime("%d.%m.%Y %H:%M") if gift.sent_at else "",
                "message": "",
                "can_view_message": False,
            })

        gift_group_payloads_json[tpl_id] = json.dumps(payload, ensure_ascii=False)

    gift_send_token = None
    my_gift_items = None

    if request.user != visited_user:
        my_gift_items = (
            GiftInventoryItem.objects
            .filter(user=request.user, amount__gt=0)
            .select_related("template")
            .order_by("template__rarity", "template__title")
        )
        if my_gift_items.exists():
            gift_send_token = uuid.uuid4().hex
            request.session["gift_send_token"] = gift_send_token


    return render(request, "user_profile.html", {
        "visited_user": visited_user,
        "profile": profile,
        "popularity_base": popularity,
        "vip_boost": vip_boost,
        "text_products": text_products,
        "artworks": artworks,
        "achievements": achievements,
        "total_sales": agg["total_sales"],
        "sales_breakdown": agg,
        "gift_send_token": gift_send_token,
        "my_gift_items": my_gift_items,
        "total_products_count": total_products_count,
        "active_background_payload": active_background_payload,
        "active_theme_payload": active_theme_payload,
        "active_plan": active_plan,

        "gift_group_payloads_json": gift_group_payloads_json,
        "gifts": gifts_qs,
        "gift_groups": gift_groups,
        "gift_groups_page_obj": gift_groups_page_obj,
        "achievements": achievements,
        "achievements_page_obj": achievements_page_obj,
        "gift_group_payloads_json": gift_group_payloads_json,
    })


@login_required
def portfolio(request):
    tab = request.GET.get("tab", "drafts")

    if tab == "pending":
        tab = "review"
    elif tab == "published":
        tab = "on_sale"

    allowed = {"drafts", "review", "on_sale", "rejected", "purchased", "items"}
    if tab not in allowed:
        tab = "drafts"
        
    user = request.user

    q = (request.GET.get("q") or "").strip()
    sort_param = request.GET.get("sort") or ""

    tp_qs = TextProduct.objects.filter(owner=user, is_deleted=False)

    drafts_texts   = tp_qs.filter(status=TextProduct.Status.DRAFT)
    pending_texts  = tp_qs.filter(status=TextProduct.Status.PENDING)
    rejected_texts = tp_qs.filter(status=TextProduct.Status.REJECTED)
    on_sale_texts  = tp_qs.filter(status=TextProduct.Status.APPROVED)

    drafts_art   = Artwork.objects.filter(owner=user, status=Artwork.Status.DRAFT,    is_deleted=False)
    pending_art  = Artwork.objects.filter(owner=user, status=Artwork.Status.PENDING,  is_deleted=False)
    rejected_art = Artwork.objects.filter(owner=user, status=Artwork.Status.REJECTED, is_deleted=False)
    on_sale_art  = Artwork.objects.filter(owner=user, status=Artwork.Status.APPROVED, is_active=True, is_deleted=False)

    drafts  = list(map(_norm_text, drafts_texts)) + list(map(_norm_art, drafts_art))
    on_sale = list(map(_norm_text, on_sale_texts)) + list(map(_norm_art, on_sale_art))

    review_pending  = list(map(_norm_text, pending_texts))  + list(map(_norm_art, pending_art))
    review_rejected = list(map(_norm_text, rejected_texts)) + list(map(_norm_art, rejected_art))
    for it in review_pending:
        it["moderation_state"] = "pending"
    for it in review_rejected:
        it["moderation_state"] = "rejected"
    review = review_pending + review_rejected

    purchased_texts    = TextProduct.objects.filter(orders__user=user).distinct()
    purchased_artworks = Artwork.objects.filter(orders__user=user).distinct()
    purchased = list(map(_norm_text, purchased_texts)) + list(map(_norm_art, purchased_artworks))

    drafts_text_items, drafts_art_items = _split_portfolio_items(drafts)
    review_text_items, review_art_items = _split_portfolio_items(review)
    rejected_text_items, rejected_art_items = _split_portfolio_items(review_rejected)
    on_sale_text_items, on_sale_art_items = _split_portfolio_items(on_sale)
    purchased_text_items, purchased_art_items = _split_portfolio_items(purchased)

    profile = getattr(request.user, "profile", None)
    elements_balance = profile.elements_balance if profile else 0

    tpl_balance = CreationTemplateBalance.get_for_user(request.user)
    templates_left = tpl_balance.balance

    gift_items = (
        GiftInventoryItem.objects
        .filter(user=request.user, amount__gt=0)
        .select_related("template")
        .order_by("template__rarity", "template__title")
    )

    vip_rewards = (
        StoredVIPReward.objects
        .filter(
            user=request.user,
            status=StoredVIPReward.Status.STORED,
        )
        .select_related("plan", "source_template", "source_gift")
        .order_by("-created_at", "-id")
    )

    page_obj = None

    if tab == "drafts":
        merged = drafts_text_items + drafts_art_items
        page_obj, paged = _paginate_items(request, merged, per_page=24)
        drafts_text_items, drafts_art_items = _split_portfolio_items(paged)

    elif tab == "review":
        merged = review_text_items + review_art_items
        page_obj, paged = _paginate_items(request, merged, per_page=24)
        review_text_items, review_art_items = _split_portfolio_items(paged)

    elif tab == "rejected":
        merged = rejected_text_items + rejected_art_items
        page_obj, paged = _paginate_items(request, merged, per_page=24)
        rejected_text_items, rejected_art_items = _split_portfolio_items(paged)

    elif tab == "on_sale":
        merged = on_sale_text_items + on_sale_art_items
        page_obj, paged = _paginate_items(request, merged, per_page=24)
        on_sale_text_items, on_sale_art_items = _split_portfolio_items(paged)

    elif tab == "purchased":
        merged = purchased_text_items + purchased_art_items
        page_obj, paged = _paginate_items(request, merged, per_page=24)
        purchased_text_items, purchased_art_items = _split_portfolio_items(paged)


    context = {
        "tab": tab,
        "drafts": drafts,
        "on_sale": on_sale,
        "review": review,
        "purchased": purchased,
        "q": q,
        "sort": sort_param,
        "drafts_count": len(drafts),
        "on_sale_count": len(on_sale),
        "review_count": len(review),
        "elements_balance": elements_balance,
        "templates_left": templates_left,
        "gift_items": gift_items,
        "vip_rewards": vip_rewards,
        "rejected": review_rejected,

        "drafts_text_items": drafts_text_items,
        "drafts_art_items": drafts_art_items,

        "review_text_items": review_text_items,
        "review_art_items": review_art_items,

        "rejected_text_items": rejected_text_items,
        "rejected_art_items": rejected_art_items,

        "on_sale_text_items": on_sale_text_items,
        "on_sale_art_items": on_sale_art_items,

        "purchased_text_items": purchased_text_items,
        "purchased_art_items": purchased_art_items,
        "page_obj": page_obj,
    }
    return render(request, "portfolio.html", context)


@login_required
def notifications_list(request):
    category = (request.GET.get("category") or "").strip().lower()
    level = (request.GET.get("level") or "").strip().lower()
    status = (request.GET.get("status") or "").strip().lower()

    qs = (
        Notification.objects
        .filter(
            user=request.user,
            delivery_mode__in=[
                Notification.DeliveryMode.INBOX,
                Notification.DeliveryMode.BOTH,
            ],
        )
        .order_by("-created_at", "-id")
    )

    valid_categories = {choice[0] for choice in Notification.Category.choices}
    valid_levels = {choice[0] for choice in Notification.Level.choices}

    if category in valid_categories:
        qs = qs.filter(category=category)

    if level in valid_levels:
        qs = qs.filter(level=level)

    if status == "unread":
        qs = qs.filter(is_read=False)
    elif status == "read":
        qs = qs.filter(is_read=True)

    paginator = Paginator(qs, 25)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render(request, "notifications.html", {
        "notifications": page_obj.object_list,
        "page_obj": page_obj,
        "selected_category": category,
        "selected_level": level,
        "selected_status": status,
        "notification_categories": Notification.Category.choices,
        "notification_levels": Notification.Level.choices,
        "unread_notifications_count": Notification.objects.filter(
            user=request.user,
            delivery_mode__in=[
                Notification.DeliveryMode.INBOX,
                Notification.DeliveryMode.BOTH,
            ],
            is_read=False,
        ).count(),
    })

@login_required
@require_POST
@csrf_protect
def notifications_clear_all(request):
    Notification.objects.filter(
        user=request.user,
        delivery_mode__in=[
            Notification.DeliveryMode.INBOX,
            Notification.DeliveryMode.BOTH,
        ],
    ).delete()

    messages.success(request, "Все уведомления очищены.")
    return redirect("notifications_list")


@login_required
@require_POST
@csrf_protect
def notification_mark_read(request, notification_id: int):
    notification = get_object_or_404(
        Notification,
        id=notification_id,
        user=request.user,
    )

    if notification.delivery_mode in (
        Notification.DeliveryMode.INBOX,
        Notification.DeliveryMode.BOTH,
    ):
        notification.mark_as_read()

    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER") or "/notifications/"
    return redirect(next_url)


@login_required
@require_POST
@csrf_protect
def notifications_mark_all_read(request):
    Notification.objects.filter(
        user=request.user,
        delivery_mode__in=[
            Notification.DeliveryMode.INBOX,
            Notification.DeliveryMode.BOTH,
        ],
        is_read=False,
    ).update(
        is_read=True,
        read_at=timezone.now(),
    )

    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER") or "/notifications/"
    return redirect(next_url)


@login_required
@require_POST
@csrf_protect
def upload_avatar(request):
    f = request.FILES.get("avatar")
    if not f:
        return JsonResponse({"ok": False, "error": "Файл не передан"}, status=400)

    if f.size > 5 * 1024 * 1024:
        return JsonResponse({"ok": False, "error": "Файл больше 5 МБ"}, status=400)

    allowed_exts = {".png", ".jpg", ".jpeg", ".webp"}
    allowed_mimes = {"image/png", "image/jpeg", "image/webp"}

    ext = os.path.splitext(f.name)[1].lower()
    if ext not in allowed_exts:
        return JsonResponse({"ok": False, "error": "Недопустимое расширение файла"}, status=400)

    content_type = (getattr(f, "content_type", "") or "").lower()
    if content_type and content_type not in allowed_mimes:
        return JsonResponse({"ok": False, "error": "Недопустимый тип содержимого"}, status=400)

    try:
        raw = f.read()
        img = Image.open(BytesIO(raw))
        img.load()
        real_fmt = (img.format or "").upper()
        if real_fmt not in {"PNG", "JPEG", "WEBP"}:
            return JsonResponse({"ok": False, "error": "Недопустимый формат изображения"}, status=400)

        max_pixels = 20_000_000
        if img.width * img.height > max_pixels:
            return JsonResponse({"ok": False, "error": "Слишком большое разрешение изображения"}, status=400)
    except Exception:
        return JsonResponse({"ok": False, "error": "Не удалось прочитать изображение"}, status=400)

    try:
        img = img.convert("RGBA")
    except Exception:
        return JsonResponse({"ok": False, "error": "Проблема при обработке изображения"}, status=400)

    crop_x = request.POST.get("crop_x")
    crop_y = request.POST.get("crop_y")
    crop_size = request.POST.get("crop_size")
    crop_dw = request.POST.get("crop_display_w")
    crop_dh = request.POST.get("crop_display_h")

    if all([crop_x, crop_y, crop_size, crop_dw, crop_dh]):
        try:
            crop_x = float(crop_x)
            crop_y = float(crop_y)
            crop_size = float(crop_size)
            crop_dw = float(crop_dw)
            crop_dh = float(crop_dh)

            if crop_dw > 0 and crop_dh > 0 and crop_size > 0:
                scale_x = img.width / crop_dw
                scale_y = img.height / crop_dh

                left = int(round(crop_x * scale_x))
                top = int(round(crop_y * scale_y))
                side_x = int(round(crop_size * scale_x))
                side_y = int(round(crop_size * scale_y))
                side = min(side_x, side_y)

                left = max(0, min(left, img.width - side))
                top = max(0, min(top, img.height - side))
                side = max(1, min(side, img.width - left, img.height - top))

                img = img.crop((left, top, left + side, top + side))
        except Exception:
            return JsonResponse({"ok": False, "error": "Некорректные параметры кадрирования"}, status=400)
    else:
        w, h = img.size
        side = min(w, h)
        left = (w - side) // 2
        top = (h - side) // 2
        img = img.crop((left, top, left + side, top + side))


    out = BytesIO()
    img.save(out, format="PNG", optimize=True)
    out.seek(0)

    old_name = request.user.profile_image.name if request.user.profile_image else None
    filename = f"avatars/{request.user.pk}/{uuid.uuid4().hex}.png"
    request.user.profile_image.save(filename, ContentFile(out.read()), save=True)

    if old_name and old_name != request.user.profile_image.name:
        storage = request.user.profile_image.storage
        if storage.exists(old_name):
            storage.delete(old_name)

    return JsonResponse({"ok": True, "url": request.user.profile_image_url})


@login_required
def create_product_hub(request):

    profile = getattr(request.user, "profile", None)
    elements_balance = profile.elements_balance if profile else 0

    gift_balances = (
        GiftTokenBalance.objects
        .filter(user=request.user)
        .order_by("rarity")
    )

    gift_items = (
        GiftInventoryItem.objects
        .filter(user=request.user, amount__gt=0)
        .select_related("template")
        .order_by("template__rarity", "template__title")
    )


    blocked, until, templates_left, remaining_seconds = get_template_limit_state(request.user)
    
    forge_token = uuid.uuid4().hex
    request.session["gift_forge_token"] = forge_token

    last_forge_template = None
    last_id = request.session.pop("last_forge_result_id", None)
    if last_id:
        try:
            last_forge_template = GiftTemplate.objects.get(pk=last_id)
        except GiftTemplate.DoesNotExist:
            last_forge_template = None

    return render(request, "create_product_hub.html", {
        "blocked": blocked,
        "until": until,
        "remaining_seconds": remaining_seconds,
        "templates_left": templates_left,
        "elements_balance": elements_balance,
        "gift_balances": gift_balances,
        "gift_items": gift_items,
        "gift_forge_token": forge_token,
        "last_forge_template": last_forge_template
    })

