from __future__ import annotations

from typing import Optional

from ..models import ProfileTheme, UnlockedProfileTheme, Profile
from ..services.vip import get_active_vip_plan


def user_can_use_theme(user, theme: ProfileTheme) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False

    if not theme or not theme.is_active or not theme.is_selectable:
        return False

    if theme.source_type == ProfileTheme.SourceType.SYSTEM:
        return True

    if theme.source_type == ProfileTheme.SourceType.ADMIN:
        return user.is_staff or user.is_superuser

    if theme.source_type == ProfileTheme.SourceType.SEASONAL:
        return True

    if theme.source_type == ProfileTheme.SourceType.VIP:
        required = (theme.vip_level_required or "").upper()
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

    if theme.source_type == ProfileTheme.SourceType.ACHIEVEMENT:
        return UnlockedProfileTheme.objects.filter(
            user=user,
            theme=theme,
        ).exists()

    return False


def unlock_theme_for_user(user, theme: Optional[ProfileTheme], *, achievement=None) -> None:
    if not user or not theme:
        return

    UnlockedProfileTheme.objects.get_or_create(
        user=user,
        theme=theme,
        defaults={"source_achievement": achievement},
    )


def resolve_profile_theme(profile: Profile) -> dict:
    theme = getattr(profile, "active_theme", None)
    if theme and theme.is_active:
        return {
            "key": theme.key,
            "title": theme.title,
            "css_class": theme.css_class or "",
            "header_css_class": getattr(theme, "header_css_class", "") or "",
            "preview_color": theme.preview_color,
        }

    return {
        "key": "",
        "title": "",
        "css_class": "",
        "header_css_class": "",
        "preview_color": "",
    }