
from django.shortcuts import render, redirect, get_object_or_404

import random, datetime as dt

from django.contrib import messages

from django.contrib.auth.decorators import login_required

from django.views.decorators.http import require_POST
from django.contrib.contenttypes.models import ContentType

from django.utils import timezone

from decimal import Decimal

from django.db.models import F

from django.db import transaction, IntegrityError

from collections import Counter
from django.urls import reverse

from ..services.achievements import (
    update_achievements_after_gift_received,
    register_forge_attempt_result,
)

from django.http import (
    Http404,
    HttpResponseBadRequest
)

from .profile import notify_user

from ..models import (
    CustomUser, CreationTemplateBalance,
    GiftInventoryItem, GiftRarity,
    GiftTemplate, Gift, CryptoWallet,
    GIFT_UPGRADE_CHAIN, LedgerEntry,
    Profile, GiftTokenBalance,
    Currency, VIPPlan, VIPSubscription,
    VIPGiftRecord, DeviceAccount,
    StoredVIPReward, Notification,
)

FORGE_FAIL_CHANCE = {
    "ELEMENTS": 5,
    GiftRarity.COMMON: 10,
    GiftRarity.BRONZE: 15,
    GiftRarity.SILVER: 20,
    GiftRarity.GOLD:   30,
    GiftRarity.STAR:   40,
}

FORGE_LABELS = {
    "ELEMENTS": "элементы",
    GiftRarity.COMMON: "обычные подарки",
    GiftRarity.BRONZE: "бронзовые подарки",
    GiftRarity.SILVER: "серебряные подарки",
    GiftRarity.GOLD:   "золотые подарки",
    GiftRarity.STAR:   "звёздные подарки",
    GiftRarity.GALAXY: "галактические подарки",
}

VIP_LEVEL_PRIORITY = {
    VIPPlan.Level.GOLD: 1,
    VIPPlan.Level.STAR: 2,
    VIPPlan.Level.GALAXY: 3,
}

def get_active_vip_subscription(user):
    now = timezone.now()
    return (
        VIPSubscription.objects
        .select_related("plan")
        .filter(user=user, end_at__gte=now)
        .order_by("-end_at", "-id")
        .first()
    )


def _store_gift_vip_reward(recipient, template: GiftTemplate, reason: str = "", gift=None):
    plan = (
        VIPPlan.objects
        .filter(level=template.reward_vip_level, is_active=True)
        .order_by("price_osp_micros")
        .first()
    )
    if not plan:
        return None

    if template.reward_vip_days <= 0:
        return None

    reward = StoredVIPReward.objects.create(
        user=recipient,
        plan=plan,
        days=template.reward_vip_days,
        source_gift=gift,
        source_template=template,
        note=reason or f"gift:{template.slug}",
    )

    VIPGiftRecord.objects.create(
        user=recipient,
        plan=plan,
        reason=reason or f"gift:{template.slug}",
        starts_at=timezone.now(),
        ends_at=None,
        moderator=None,
    )

    notify_user(
        user=recipient,
        title="Получен VIP-бонус",
        message_text=f"В ваш инвентарь добавлен VIP-бонус: {plan.title} на {template.reward_vip_days} дн.",
        level=Notification.Level.SUCCESS,
        category=Notification.Category.VIP,
        delivery_mode=Notification.DeliveryMode.INBOX,
        link=f"{reverse('portfolio')}?tab=items",
    )


    return reward


def _same_owner_by_device(user1, user2) -> bool:

    return DeviceAccount.have_common_device(user1, user2)


def _create_gift_record(sender, recipient, template: GiftTemplate, message: str = "") -> Gift:
    ct_user = ContentType.objects.get_for_model(CustomUser)
    return Gift.objects.create(
        sender=sender,
        recipient=recipient,
        template=template,
        content_type=ct_user,
        object_id=str(recipient.pk),
        message=(message or "")[:1000],
    )



def forge_single_attempt(user, source):

    fail_chance = FORGE_FAIL_CHANCE.get(source)
    if fail_chance is None:
        raise ValueError("Нельзя плавить эту редкость")

    roll = random.randint(1, 100)
    is_fail = roll <= fail_chance

    if source == "ELEMENTS":
        to_rarity = GiftRarity.COMMON
    else:
        to_rarity = GIFT_UPGRADE_CHAIN.get(source)
        if not to_rarity:
            raise ValueError("Эта редкость не имеет следующей ступени")

    from_label = FORGE_LABELS.get(source, str(source))
    to_label   = FORGE_LABELS.get(to_rarity, str(to_rarity))

    with transaction.atomic():
        if source == "ELEMENTS":
            profile, _ = Profile.objects.select_for_update().get_or_create(user=user)
            current = profile.elements_balance or 0
            if current < 5:
                raise ValueError("Недостаточно элементов")

            current -= 5

            if is_fail:
                current += 1
                profile.elements_balance = current
                profile.save(update_fields=["elements_balance"])
                register_forge_attempt_result(user, is_fail=True)
                return False, from_label, from_label

            tpl = choose_random_gift_template(GiftRarity.COMMON)
            if tpl is None:
                current += 5
                profile.elements_balance = current
                profile.save(update_fields=["elements_balance"])
                raise ValueError("Нет доступных шаблонов обычных подарков.")

            profile.elements_balance = current
            profile.save(update_fields=["elements_balance"])

            add_gift_to_inventory(user, tpl, count=1)
            register_forge_attempt_result(user, is_fail=False)
            return True, from_label, to_label

        token_from, _ = GiftTokenBalance.objects.select_for_update().get_or_create(
            user=user,
            rarity=source,
            defaults={"amount": 0},
        )

        if token_from.amount < 5:
            raise ValueError("Недостаточно подарков для плавки")

        current = token_from.amount - 5

        if is_fail:
            current += 1
            token_from.amount = current
            token_from.save(update_fields=["amount"])
            register_forge_attempt_result(user, is_fail=True)
            return False, from_label, from_label

        token_from.amount = current
        token_from.save(update_fields=["amount"])

        tpl = choose_random_gift_template(to_rarity)
        if tpl is None:
            token_from.amount = current + 5
            token_from.save(update_fields=["amount"])
            raise ValueError("Нет шаблонов подарков нужной редкости.")

        add_gift_to_inventory(user, tpl, count=1)
        register_forge_attempt_result(user, is_fail=False)
        return True, from_label, to_label



def choose_random_gift_template(rarity: str, recipient=None) -> GiftTemplate | None:
    qs = GiftTemplate.objects.filter(rarity=rarity, is_active=True)

    total = qs.count()
    if total == 0:
        return None

    if recipient and total > 1:
        last_gift = (
            Gift.objects
            .filter(recipient=recipient, template__rarity=rarity)
            .select_related("template")
            .order_by("-sent_at")
            .first()
        )
        if last_gift and last_gift.template_id:
            qs = qs.exclude(id=last_gift.template_id)

    ids = list(qs.values_list("id", flat=True))
    if not ids:
        return None

    chosen_id = random.choice(ids)
    return GiftTemplate.objects.get(pk=chosen_id)


def apply_gift_rewards_once(gift_id: int):
    with transaction.atomic():
        gift = (
            Gift.objects
            .select_for_update()
            .select_related("recipient", "template")
            .get(pk=gift_id)
        )

        if gift.reward_applied:
            return gift

        _apply_gift_rewards(
            recipient=gift.recipient,
            template=gift.template,
            reason=f"gift:{gift.pk}",
        )

        gift.reward_applied = True
        update_achievements_after_gift_received(gift.recipient)
        gift.save(update_fields=["reward_applied"])

    return gift


def create_random_gift_from_token(sender, recipient, rarity: str, message: str = ""):
    if sender == recipient:
        raise ValueError("Нельзя отправлять подарок самому себе")

    if rarity not in GiftRarity.values:
        raise ValueError("Неизвестная редкость подарка")

    if _same_owner_by_device(sender, recipient):
        raise ValueError("Нельзя отправлять подарки самому себе с других аккаунтов на одном устройстве.")

    template = choose_random_gift_template(rarity, recipient=recipient)
    if template is None:
        raise ValueError("Нет доступных шаблонов подарков этой редкости")

    with transaction.atomic():
        balance, _ = GiftTokenBalance.objects.select_for_update().get_or_create(
            user=sender,
            rarity=rarity,
            defaults={"amount": 0},
        )
        if balance.amount <= 0:
            raise ValueError("Недостаточно подарочных токенов")

        balance.amount = F("amount") - 1
        balance.save(update_fields=["amount"])

        gift = _create_gift_record(
            sender=sender,
            recipient=recipient,
            template=template,
            message=message,
        )
        apply_gift_rewards_once(gift.pk)

    return gift


def send_gift_from_inventory(sender, recipient, template: GiftTemplate, message: str = ""):
    if sender == recipient:
        raise ValueError("Нельзя отправлять подарок самому себе")

    if _same_owner_by_device(sender, recipient):
        raise ValueError("Нельзя отправлять подарки самому себе с других аккаунтов на одном устройстве.")

    with transaction.atomic():
        consume_gift_from_inventory(sender, template, count=1)

        gift = _create_gift_record(
            sender=sender,
            recipient=recipient,
            template=template,
            message=message,
        )

        apply_gift_rewards_once(gift.pk)

    return gift


def _apply_gift_rewards(recipient, template: GiftTemplate, reason: str = ""):
    profile, _ = Profile.objects.get_or_create(user=recipient)

    profile_updates = {}
    if template.reward_popularity:
        profile_updates["popularity"] = F("popularity") + template.reward_popularity

    if template.reward_elements:
        profile_updates["elements_balance"] = F("elements_balance") + template.reward_elements

    if profile_updates:
        Profile.objects.filter(pk=profile.pk).update(**profile_updates)

    if template.reward_templates:
        tpl_balance = CreationTemplateBalance.get_for_user(recipient)
        CreationTemplateBalance.objects.filter(pk=tpl_balance.pk).update(
            balance=F("balance") + template.reward_templates
        )

    if template.reward_osp_micros:
        micros = int(template.reward_osp_micros)
        if micros > 0:
            wallet = (
                CryptoWallet.objects
                .select_for_update()
                .get(user=recipient, currency=Currency.OSP)
            )

            new_balance_micros = wallet.balance_micros + micros
            wallet.balance_micros = new_balance_micros
            wallet.balance = Decimal(new_balance_micros) / Decimal("1000000")
            wallet.save(update_fields=["balance_micros", "balance"])

            LedgerEntry.objects.create(
                user=recipient,
                wallet=wallet,
                side=LedgerEntry.Side.CREDIT,
                kind=LedgerEntry.Kind.TOPUP_OSP_SOFT,
                currency=Currency.OSP,
                amount_micros=micros,
                balance_after_micros=new_balance_micros,
                reference=reason or f"gift:{template.slug}",
            )

    if template.reward_vip_level and template.reward_vip_days > 0:
        gift_obj = None
        if reason.startswith("gift:"):
            try:
                gift_id = int(reason.split(":", 1)[1])
                gift_obj = Gift.objects.filter(pk=gift_id).first()
            except Exception:
                gift_obj = None

        _store_gift_vip_reward(
            recipient=recipient,
            template=template,
            reason=reason,
            gift=gift_obj,
        )


def add_gift_to_inventory(user, template: GiftTemplate, count: int = 1):
    if count <= 0:
        return

    with transaction.atomic():
        try:
            item, _ = GiftInventoryItem.objects.select_for_update().get_or_create(
                user=user,
                template=template,
                defaults={"amount": 0},
            )
        except IntegrityError:
            item = GiftInventoryItem.objects.select_for_update().get(
                user=user,
                template=template,
            )

        item.amount = F("amount") + count
        item.save(update_fields=["amount"])


def consume_gift_from_inventory(user, template: GiftTemplate, count: int = 1):
    if count <= 0:
        return

    with transaction.atomic():
        try:
            item = GiftInventoryItem.objects.select_for_update().get(
                user=user,
                template=template,
            )
        except GiftInventoryItem.DoesNotExist:
            raise ValueError("У вас нет такого подарка.")

        if item.amount < count:
            raise ValueError("У вас недостаточно таких подарков.")

        new_amount = item.amount - count
        if new_amount == 0:
            item.delete()
        else:
            item.amount = new_amount
            item.save(update_fields=["amount"])


def activate_stored_vip_reward(user, reward_id: int):
    with transaction.atomic():
        reward = (
            StoredVIPReward.objects
            .select_for_update()
            .select_related("plan")
            .get(pk=reward_id, user=user)
        )

        if reward.status != StoredVIPReward.Status.STORED:
            raise ValueError("Этот VIP-бонус уже недоступен для активации.")

        now = timezone.now()

        active_sub = (
            VIPSubscription.objects
            .select_for_update()
            .select_related("plan")
            .filter(user=user, end_at__gte=now)
            .order_by("-end_at", "-id")
            .first()
        )

        if active_sub:
            current_priority = VIP_LEVEL_PRIORITY.get(active_sub.plan.level, 0)
            new_priority = VIP_LEVEL_PRIORITY.get(reward.plan.level, 0)

            if new_priority < current_priority:
                raise ValueError(
                    f"Сейчас у вас активен более высокий VIP ({active_sub.plan.title}). "
                    f"Сначала дождитесь его окончания."
                )

            if new_priority > current_priority:
                active_sub.end_at = now
                active_sub.save(update_fields=["end_at"])

        start = now
        end = start + dt.timedelta(days=reward.days)

        subscription = VIPSubscription.objects.create(
            user=user,
            plan=reward.plan,
            start_at=start,
            end_at=end,
        )

        reward.status = StoredVIPReward.Status.ACTIVATED
        reward.activated_subscription = subscription
        reward.activated_at = now
        reward.save(update_fields=[
            "status",
            "activated_subscription",
            "activated_at",
        ])

        VIPGiftRecord.objects.create(
            user=user,
            plan=reward.plan,
            reason=f"activate_stored_vip:{reward.pk}",
            starts_at=start,
            ends_at=end,
            moderator=None,
        )

        return subscription


@login_required
@require_POST
def activate_vip_reward_view(request, reward_id):
    try:
        activate_stored_vip_reward(request.user, reward_id)
        subscription = activate_stored_vip_reward(request.user, reward_id)
        notify_user(
            user=request.user,
            request=request,
            title="VIP активирован",
            message_text=f"VIP успешно активирован до {subscription.end_at:%d.%m.%Y %H:%M}.",
            level=Notification.Level.SUCCESS,
            category=Notification.Category.VIP,
            delivery_mode=Notification.DeliveryMode.BOTH,
            link=f"{reverse('portfolio')}?tab=items",
        )
    except StoredVIPReward.DoesNotExist:
        messages.error(request, "VIP-награда не найдена.")
    except ValueError as e:
        messages.error(request, str(e))
    except Exception:
        messages.error(request, "Не удалось активировать VIP-награду.")

    return redirect(f"{reverse('portfolio')}?tab=items")


@login_required
@require_POST
def gift_forge(request):
    source_code = request.POST.get("source")

    token_form = request.POST.get("gift_forge_token")
    token_session = request.session.get("gift_forge_token")

    if not token_form or token_form != token_session:
        return HttpResponseBadRequest("invalid forge token")

    request.session["gift_forge_token"] = None

    source_map = {
        "elements": "ELEMENTS",
        "common":   GiftRarity.COMMON,
        "bronze":   GiftRarity.BRONZE,
        "silver":   GiftRarity.SILVER,
        "gold":     GiftRarity.GOLD,
        "star":     GiftRarity.STAR,
    }

    source = source_map.get(source_code)

    if not source:
        messages.error(request, "Некорректный тип плавки.")
        return redirect("create_product_hub")

    try:
        success, from_label, to_label = forge_single_attempt(request.user, source)
    except ValueError as e:
        messages.error(request, str(e))
        return redirect("create_product_hub")

    if success:
        notify_user(
            user=request.user,
            request=request,
            title="Плавка удалась",
            message_text=f"Удача! 5 × {from_label} переплавились в 1 × {to_label}.",
            level=Notification.Level.SUCCESS,
            category=Notification.Category.GIFT,
            delivery_mode=Notification.DeliveryMode.BOTH,
            link=reverse("create_product_hub"),
        )
    else:
        notify_user(
            user=request.user,
            request=request,
            title="Плавка не удалась",
            message_text=f"5 × {from_label} превратились в 1 × {from_label}.",
            level=Notification.Level.WARNING,
            category=Notification.Category.GIFT,
            delivery_mode=Notification.DeliveryMode.BOTH,
            link=reverse("create_product_hub"),
        )

    return redirect("create_product_hub")


@login_required
@require_POST
def gift_model_preview(request, slug):
    tpl = get_object_or_404(GiftTemplate, slug=slug, is_active=True)

    model_url = tpl.model_3d_url()
    if not model_url:
        raise Http404("Для этого подарка ещё нет 3D-модели.")

    return render(request, "gifts/model_preview.html", {
        "gift_template": tpl,
        "model_url": model_url,
    })



@login_required
@require_POST
def gift_forge_inventory(request):
    token_form = request.POST.get("gift_forge_token")
    token_session = request.session.get("gift_forge_token")

    if not token_form or token_form != token_session:
        return HttpResponseBadRequest("invalid forge token")

    request.session["gift_forge_token"] = None

    target_code = (request.POST.get("target_rarity") or "").strip().lower()
    target_map = {
        "bronze": GiftRarity.BRONZE,
        "silver": GiftRarity.SILVER,
        "gold":   GiftRarity.GOLD,
        "star":   GiftRarity.STAR,
        "galaxy": GiftRarity.GALAXY,
    }
    target_rarity = target_map.get(target_code)
    if not target_rarity:
        messages.error(request, "Выберите корректную целевую редкость.")
        return redirect("create_product_hub")

    source_rarity = None
    for src, dst in GIFT_UPGRADE_CHAIN.items():
        if dst == target_rarity:
            source_rarity = src
            break

    if not source_rarity:
        messages.error(request, "Нельзя создать подарок этой редкости через плавку.")
        return redirect("create_product_hub")

    slot_ids = [s for s in request.POST.getlist("source_templates") if s]
    if len(slot_ids) != 5:
        messages.error(request, "Нужно выбрать ровно 5 подарков для переплавки.")
        return redirect("create_product_hub")

    counts = Counter(slot_ids)

    try:
        with transaction.atomic():
            locked_items_by_tpl_id = {}

            for tpl_id_str, cnt in counts.items():
                tpl_id = int(tpl_id_str)
                item = (
                    GiftInventoryItem.objects
                    .select_for_update()
                    .select_related("template")
                    .get(user=request.user, template_id=tpl_id)
                )

                if not item.template.is_active:
                    raise ValueError("Один из выбранных подарков сейчас недоступен.")

                if item.template.rarity != source_rarity:
                    raise ValueError("Все переплавляемые подарки должны быть одной и той же (исходной) редкости.")

                if item.amount < cnt:
                    raise ValueError("Недостаточно выбранных подарков для переплавки.")

                locked_items_by_tpl_id[tpl_id] = item

            for tpl_id_str, cnt in counts.items():
                tpl_id = int(tpl_id_str)
                item = locked_items_by_tpl_id[tpl_id]
                consume_gift_from_inventory(request.user, item.template, count=cnt)

            fail_chance = FORGE_FAIL_CHANCE.get(source_rarity)
            if fail_chance is None:
                raise ValueError("Эту редкость нельзя переплавлять.")

            roll = random.randint(1, 100)
            is_fail = roll <= fail_chance

            from_label = FORGE_LABELS.get(source_rarity, str(source_rarity))
            to_label = FORGE_LABELS.get(target_rarity, str(target_rarity))

            result_template = None

            if is_fail:
                restore_tpl_id = int(random.choice(slot_ids))
                restore_item = locked_items_by_tpl_id[restore_tpl_id]
                add_gift_to_inventory(request.user, restore_item.template, count=1)

                notify_user(
                    user=request.user,
                    request=request,
                    title="Плавка не удалась",
                    message_text=f"5 × {from_label} превратились в 1 × {from_label}.",
                    level=Notification.Level.WARNING,
                    category=Notification.Category.GIFT,
                    delivery_mode=Notification.DeliveryMode.BOTH,
                    link=reverse("create_product_hub"),
                )
            else:
                result_template = choose_random_gift_template(target_rarity)
                if result_template is None:
                    raise ValueError("Нет доступных шаблонов подарков этой редкости.")

                add_gift_to_inventory(request.user, result_template, count=1)

                notify_user(
                    user=request.user,
                    request=request,
                    title="Плавка удалась",
                    message_text=f"Удача! 5 × {from_label} переплавились в 1 × {to_label}.",
                    level=Notification.Level.SUCCESS,
                    category=Notification.Category.GIFT,
                    delivery_mode=Notification.DeliveryMode.BOTH,
                    link=reverse("create_product_hub"),
                )

            if result_template:
                request.session["last_forge_result_id"] = result_template.id

    except GiftInventoryItem.DoesNotExist:
        messages.error(request, "Не удалось найти выбранные подарки в инвентаре.")
    except ValueError as e:
        messages.error(request, str(e))

    return redirect("create_product_hub")



@login_required
@require_POST
def send_gift_view(request, username):
    token_form = request.POST.get("gift_send_token")
    token_session = request.session.get("gift_send_token")

    if not token_form or token_form != token_session:
        return HttpResponseBadRequest("invalid gift token")

    request.session["gift_send_token"] = None

    recipient = get_object_or_404(CustomUser, username=username)
    template_id = request.POST.get("template_id")
    message = (request.POST.get("message") or "").strip()

    try:
        tpl = GiftTemplate.objects.get(pk=template_id, is_active=True)
    except (GiftTemplate.DoesNotExist, ValueError, TypeError):
        messages.error(request, "Выбран некорректный подарок.")
        return redirect("user_profile", username=recipient.username)

    try:
        send_gift_from_inventory(
            sender=request.user,
            recipient=recipient,
            template=tpl,
            message=message,
        )
    except ValueError as e:
        messages.error(request, str(e))
    else:
        notify_user(
            user=request.user,
            request=request,
            title="Подарок отправлен",
            message_text=f"Подарок «{tpl.title}» был успешно отправлен пользователю @{recipient.username}.",
            level=Notification.Level.SUCCESS,
            category=Notification.Category.GIFT,
            delivery_mode=Notification.DeliveryMode.BOTH,
            link=reverse("user_profile", kwargs={"username": recipient.username}),
        )

        notify_user(
            user=recipient,
            title="Вы получили подарок",
            message_text=f"Пользователь @{request.user.username} отправил вам подарок «{tpl.title}».",
            level=Notification.Level.SUCCESS,
            category=Notification.Category.GIFT,
            delivery_mode=Notification.DeliveryMode.INBOX,
            link=reverse("user_profile", kwargs={"username": request.user.username}),
        )

    return redirect("user_profile", username=recipient.username)


def craft_common_gift_from_elements(user, count: int = 1):
    if count <= 0:
        raise ValueError("count must be > 0")

    cost = 5 * count

    with transaction.atomic():
        profile, _ = Profile.objects.select_for_update().get_or_create(user=user)

        if (profile.elements_balance or 0) < cost:
            raise ValueError("Недостаточно элементов")

        Profile.objects.filter(pk=profile.pk).update(
            elements_balance=F("elements_balance") - cost
        )

        token, _ = GiftTokenBalance.objects.select_for_update().get_or_create(
            user=user,
            rarity=GiftRarity.COMMON,
            defaults={"amount": 0},
        )
        GiftTokenBalance.objects.filter(pk=token.pk).update(
            amount=F("amount") + count
        )


def upgrade_gift_rarity(user, from_rarity: str, count: int = 1):
    if count <= 0:
        raise ValueError("count must be > 0")

    to_rarity = GIFT_UPGRADE_CHAIN.get(from_rarity)
    if not to_rarity:
        raise ValueError("Нельзя апгрейдить эту редкость дальше")

    need = 5 * count

    with transaction.atomic():
        token_from, _ = GiftTokenBalance.objects.select_for_update().get_or_create(
            user=user,
            rarity=from_rarity,
            defaults={"amount": 0},
        )
        if token_from.amount < need:
            raise ValueError("Недостаточно жетонов для апгрейда")

        GiftTokenBalance.objects.filter(pk=token_from.pk).update(
            amount=F("amount") - need
        )

        token_to, _ = GiftTokenBalance.objects.select_for_update().get_or_create(
            user=user,
            rarity=to_rarity,
            defaults={"amount": 0},
        )
        GiftTokenBalance.objects.filter(pk=token_to.pk).update(
            amount=F("amount") + count
        )

    return to_rarity