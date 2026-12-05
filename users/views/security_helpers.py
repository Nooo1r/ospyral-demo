import pyotp
from django.utils import timezone
from ..forms import TOTPCodeForm

from django.contrib import messages
from django.shortcuts import redirect

def mask_email(email: str) -> str:
    try:
        name, dom = email.split("@", 1)
        return (name[0] + "***@" + dom) if name else "***@" + dom
    except Exception:
        return "***"


def verify_totp_once(totp_obj, code: str) -> bool:
    code = (code or "").strip().replace(" ", "")
    if not code or not totp_obj or not totp_obj.secret:
        return False

    totp = pyotp.TOTP(totp_obj.secret)
    now_ts = timezone.now().timestamp()

    matched_step = None
    for offset in (-1, 0, 1):
        ts = now_ts + (offset * totp.interval)
        candidate = totp.at(ts)
        if candidate == code:
            matched_step = int(ts // totp.interval)
            break

    if matched_step is None:
        return False

    if matched_step <= (totp_obj.last_used_step or 0):
        return False

    totp_obj.last_used_step = matched_step
    totp_obj.save(update_fields=["last_used_step"])
    return True

def require_totp_if_enabled(request, *, redirect_to="user_settings") -> bool:
    totp = getattr(request.user, "totp", None)
    if not (totp and totp.enabled):
        return True

    code_form = TOTPCodeForm(request.POST)
    if not code_form.is_valid():
        messages.error(request, "Введите код 2FA.")
        return False

    if not verify_totp_once(totp, code_form.cleaned_data["totp_code"]):
        messages.error(request, "Неверный код 2FA.")
        return False

    return True



def user_nsfw_enabled(user) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False

    profile = getattr(user, "profile", None)
    return bool(
        profile
        and profile.show_nsfw
        and profile.nsfw_age_confirmed
    )


def can_bypass_nsfw_guard(user, owner_id=None) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False

    if getattr(user, "is_staff", False) or getattr(user, "is_superuser", False):
        return True

    if owner_id is not None and getattr(user, "id", None) == owner_id:
        return True

    return False


def ensure_nsfw_access(request, obj, *, owner_id=None, redirect_to="user_settings"):
    is_nsfw = bool(getattr(obj, "nsfw", False))
    if not is_nsfw:
        return None

    if can_bypass_nsfw_guard(request.user, owner_id=owner_id):
        return None

    if user_nsfw_enabled(request.user):
        return None

    messages.error(
        request,
        "Этот материал содержит контент 18+. Чтобы получить доступ, включите отображение взрослого контента и подтвердите возраст в настройках."
    )
    return redirect(redirect_to)


