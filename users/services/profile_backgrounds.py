from __future__ import annotations

from typing import Optional

from ..models import ProfileBackgroundTheme, UnlockedProfileBackground, Profile
from ..services.vip import get_active_vip_plan


def user_can_use_background(user, background: ProfileBackgroundTheme) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False

    if not background or not background.is_active or not background.is_selectable:
        return False

    if background.source_type == ProfileBackgroundTheme.SourceType.SYSTEM:
        return True

    if background.source_type == ProfileBackgroundTheme.SourceType.ADMIN:
        return user.is_staff or user.is_superuser

    if background.source_type == ProfileBackgroundTheme.SourceType.SEASONAL:
        return True

    if background.source_type == ProfileBackgroundTheme.SourceType.VIP:
        required = (background.vip_level_required or "").upper()
        if not required:
            return True

        plan = get_active_vip_plan(user)
        if not plan:
            return False

        level = (plan.level or "").upper()
        if required == "GOLD":
            return level in {"GOLD", "STAR", "GALAXY"}
        if required == "STAR":
            return level in {"STAR", "GALAXY"}
        if required == "GALAXY":
            return level == "GALAXY"
        return False

    if background.source_type == ProfileBackgroundTheme.SourceType.ACHIEVEMENT:
        return UnlockedProfileBackground.objects.filter(
            user=user,
            background=background,
        ).exists()

    return False


def unlock_background_for_user(user, background: Optional[ProfileBackgroundTheme], *, achievement=None) -> None:
    if not user or not background:
        return

    UnlockedProfileBackground.objects.get_or_create(
        user=user,
        background=background,
        defaults={"source_achievement": achievement},
    )


def resolve_profile_background(profile: Profile) -> dict:
    """
    Единая точка резолва фона для шаблонов.
    Использует active_background, а при его отсутствии
    возвращает только базовый цвет профиля.
    """
    bg = profile.get_effective_background()
    if bg:
        return {
            "mode": bg.render_mode,
            "key": bg.key,
            "title": bg.title,
            "css_class": bg.css_class or "",
            "image_url": bg.image_url(),
            "renderer_key": bg.renderer_key or "",
            "renderer_config": bg.renderer_config or {},
            "color": profile.bg_color or "#3498db",
        }

    return {
        "mode": "",
        "key": "",
        "title": "",
        "css_class": "",
        "image_url": "",
        "renderer_key": "",
        "renderer_config": {},
        "color": profile.bg_color or "#3498db",
    }