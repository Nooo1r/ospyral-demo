from __future__ import annotations

import datetime as dt
from decimal import Decimal

from django.db import transaction
from django.db.models import F, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.translation import gettext as _

from ..models import (
    Achievement, UserAchievement,
    Profile, GiftTokenBalance,
    VIPPlan, VIPSubscription,
    VIPGiftRecord,
    Notification, TextProduct,
    Artwork, Lesson, Gift,
    UserAchievementStats,
    TextProductOrder,
    ArtworkOrder,
)

from ..services.profile_backgrounds import unlock_background_for_user
from ..services.profile_themes import unlock_theme_for_user

def get_user_created_products_count(user) -> int:
    text_count = TextProduct.objects.filter(owner=user, is_deleted=False).count()
    art_count = Artwork.objects.filter(owner=user, is_deleted=False).count()

    lesson_qs = Lesson.objects.filter(owner=user)
    if hasattr(Lesson, "is_deleted"):
        lesson_qs = lesson_qs.filter(is_deleted=False)
    lesson_count = lesson_qs.count()

    return text_count + art_count + lesson_count


def get_user_popularity_value(user) -> int:
    profile, _ = Profile.objects.get_or_create(user=user)
    return int(profile.popularity or 0)


def get_user_received_gifts_count(user) -> int:
    return Gift.objects.filter(recipient=user).count()


def get_user_total_sales_value(user) -> Decimal:
    text_sum = (
        TextProductOrder.objects
        .filter(
            seller=user,
            status=TextProductOrder.Status.COMPLETED,
        )
        .aggregate(total=Coalesce(Sum("unit_price_snapshot"), Decimal("0")))
        ["total"]
        or Decimal("0")
    )

    art_statuses = []
    if hasattr(ArtworkOrder.Status, "COMPLETED"):
        art_statuses.append(ArtworkOrder.Status.COMPLETED)
    if hasattr(ArtworkOrder.Status, "RELEASED"):
        art_statuses.append(ArtworkOrder.Status.RELEASED)

    art_qs = ArtworkOrder.objects.filter(seller=user)
    if art_statuses:
        art_qs = art_qs.filter(status__in=art_statuses)

    if hasattr(ArtworkOrder, "unit_price_snapshot"):
        art_sum = art_qs.aggregate(
            total=Coalesce(Sum("unit_price_snapshot"), Decimal("0"))
        )["total"] or Decimal("0")
    else:
        art_sum = Decimal("0")

    return Decimal(text_sum) + Decimal(art_sum)


def get_user_forge_fail_streak(user) -> int:
    stats, _ = UserAchievementStats.objects.get_or_create(user=user)
    return int(stats.forge_fail_streak or 0)


def get_achievement_current_value(user, achievement: Achievement):
    ct = achievement.condition_type

    if ct == Achievement.ConditionType.TOTAL_CREATED_PRODUCTS:
        return get_user_created_products_count(user)

    if ct == Achievement.ConditionType.POPULARITY_REACHED:
        return get_user_popularity_value(user)

    if ct == Achievement.ConditionType.TOTAL_GIFTS_RECEIVED:
        return get_user_received_gifts_count(user)

    if ct == Achievement.ConditionType.TOTAL_SALES_VALUE:
        return get_user_total_sales_value(user)

    if ct == Achievement.ConditionType.FORGE_FAIL_STREAK:
        return get_user_forge_fail_streak(user)

    return 0


def apply_achievement_rewards(user, achievement: Achievement) -> None:
    profile, _ = Profile.objects.get_or_create(user=user)
    fields_to_update = []

    if achievement.reward_popularity:
        profile.popularity = (profile.popularity or 0) + achievement.reward_popularity
        fields_to_update.append("popularity")

    if achievement.reward_elements:
        profile.elements_balance = (profile.elements_balance or 0) + achievement.reward_elements
        fields_to_update.append("elements_balance")


    if fields_to_update:
        profile.save(update_fields=fields_to_update)

    if achievement.reward_gift_rarity and achievement.reward_gift_amount > 0:
        token, _ = GiftTokenBalance.objects.get_or_create(
            user=user,
            rarity=achievement.reward_gift_rarity,
            defaults={"amount": 0},
        )
        token.amount = F("amount") + achievement.reward_gift_amount
        token.save(update_fields=["amount"])
        token.refresh_from_db(fields=["amount"])

    if achievement.reward_vip_level and achievement.reward_vip_days > 0:
        plan = (
            VIPPlan.objects
            .filter(level=achievement.reward_vip_level, is_active=True)
            .order_by("price_osp_micros")
            .first()
        )
        if plan:
            now = timezone.now()
            last = (
                VIPSubscription.objects
                .filter(user=user)
                .order_by("-end_at")
                .first()
            )

            start = last.end_at if last and last.end_at >= now else now
            end = start + dt.timedelta(days=achievement.reward_vip_days)

            VIPSubscription.objects.create(
                user=user,
                plan=plan,
                start_at=start,
                end_at=end,
            )

            VIPGiftRecord.objects.create(
                user=user,
                plan=plan,
                reason=f"achievement:{achievement.key}",
                starts_at=start,
                ends_at=end,
                moderator=None,
            )

    if achievement.reward_theme_id:
        unlock_theme_for_user(
            user,
            achievement.reward_theme,
            achievement=achievement,
        )

    if achievement.reward_background_id:
        unlock_background_for_user(
            user,
            achievement.reward_background,
            achievement=achievement,
        )


def evaluate_achievements_for_user(user) -> None:
    candidates = Achievement.objects.filter(is_active=True).order_by("id")

    for achievement in candidates:
        current_value = get_achievement_current_value(user, achievement)

        if Decimal(str(current_value)) < Decimal(str(achievement.condition_value)):
            continue

        with transaction.atomic():
            _, created = UserAchievement.objects.get_or_create(
                user=user,
                achievement=achievement,
            )
            if not created:
                continue

            apply_achievement_rewards(user, achievement)

            try:
                Notification.objects.create(
                    user=user,
                    title=_("Новое достижение!"),
                    body=_("Вы получили достижение «%(name)s».") % {
                        "name": achievement.name
                    },
                )
            except Exception:
                pass

def register_forge_attempt_result(user, *, is_fail: bool) -> None:
    stats, _ = UserAchievementStats.objects.get_or_create(user=user)

    if is_fail:
        stats.forge_fail_streak = (stats.forge_fail_streak or 0) + 1
        stats.best_forge_fail_streak = max(
            stats.best_forge_fail_streak or 0,
            stats.forge_fail_streak,
        )
    else:
        stats.forge_fail_streak = 0

    stats.save(update_fields=["forge_fail_streak", "best_forge_fail_streak", "updated_at"])
    update_achievements_after_forge_streak_change(user)


def update_achievements_after_product_creation(user) -> None:
    evaluate_achievements_for_user(user)


def update_achievements_after_popularity_change(user) -> None:
    evaluate_achievements_for_user(user)


def update_achievements_after_gift_received(user) -> None:
    evaluate_achievements_for_user(user)


def update_achievements_after_sales_change(user) -> None:
    evaluate_achievements_for_user(user)


def update_achievements_after_forge_streak_change(user) -> None:
    evaluate_achievements_for_user(user)