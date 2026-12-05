
from django.contrib.auth.models import AnonymousUser
from django.urls import reverse
from django.conf import settings
from decimal import Decimal

from .models import Notification

TON_NANO = Decimal("1000000000")


def wallet_summary(request):
    data = {
        "sidebar_osp_balance": None,
        "sidebar_ton_balance": None,
        "sidebar_usdt_balance": None,
        "wallet_deposit_url": reverse("wallets") + "?tab=deposit",
    }

    user = getattr(request, "user", AnonymousUser())
    if not getattr(user, "is_authenticated", False):
        return data

    try:
        w = user.crypto_wallets.filter(currency="OSP").only("balance").first()
        if w:
            data["sidebar_osp_balance"] = w.balance
    except Exception:
        pass

    try:
        w = user.crypto_wallets.filter(currency="TON").only("balance_micros", "balance").first()
        if w:
            nano = getattr(w, "balance_micros", None)
            if nano is not None:
                data["sidebar_ton_balance"] = (Decimal(nano) / TON_NANO)
            else:
                data["sidebar_ton_balance"] = w.balance
    except Exception:
        pass

    try:
        usdt_decimals = int(getattr(settings, "TON_USDT_DECIMALS", 6))
        q = Decimal(1).scaleb(-usdt_decimals)

        w = user.crypto_wallets.filter(currency="USDT").only("balance_micros", "balance").first()
        if w:
            base = getattr(w, "balance_micros", None)
            if base is not None:
                data["sidebar_usdt_balance"] = (Decimal(base) / (Decimal(10) ** usdt_decimals)).quantize(q)
            else:
                data["sidebar_usdt_balance"] = w.balance
    except Exception:
        pass

    return data

def sidebar_notifications(request):
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {"unread_notifications_count": 0}

    count = Notification.objects.filter(
        user=request.user,
        delivery_mode__in=[
            Notification.DeliveryMode.INBOX,
            Notification.DeliveryMode.BOTH,
        ],
        is_read=False,
    ).count()

    return {"unread_notifications_count": count}


def config_warnings(request):
    warnings = []

    required = [
        ("USDT_TOKEN_ADDRESS", getattr(settings, "USDT_TOKEN_ADDRESS", "")),
        ("USDT_DECIMALS", getattr(settings, "USDT_DECIMALS", "")),
        ("ESCROW_CONTRACT_ADDRESS", getattr(settings, "ESCROW_CONTRACT_ADDRESS", "")),
    ]
    for key, val in required:
        if not val:
            warnings.append(f"Отсутствует настройка {key} — ончейн-логика может не работать.")

    return {"ADMIN_CONFIG_WARNINGS": warnings}


def get_admin_nav_context(request):
    return {
        "review_text_products_urls": (
            "review_text_products",
            "approve_text_product",
            "reject_text_product",
            "text_product_detail",
        ),
        "review_artworks_urls": (
            "review_artworks",
            "approve_artwork",
            "reject_artwork",
            "artwork_detail",
        ),
        "disputes_urls": (
            "disputes_list",
            "dispute_detail",
            "approve_refund",
            "reject_refund",
            "dispute_release",
            "dispute_refund",
        ),
        "user_urls": (
            "user_search",
            "user_detail",
            "user_edit",
            "ban_user",
            "unban_user",
            "block_device",
            "unblock_device",
            "grant_vip",
            "admin_give_gift",
            "revoke_vip",
            "delete_user_text_product",
            "delete_user_artwork",
        ),
        "news_urls": (
            "news_list",
            "news_create",
            "news_edit",
            "news_delete",
        ),
        "osp_urls": (
            "grant_osp",
            "grant_osp_success",
        ),
        "finance_urls": (
            "finance_dashboard",
            "admin_purchases",
            "admin_sales",
            "admin_ledger",
            "admin_transactions",
            "withdrawals_list",
            "withdrawals_detail",
            "withdrawals_approve",
            "withdrawals_reject",
            "withdrawals_cancel",
            "withdrawals_mark_sent",
            "withdrawals_run_check_sent",
            "admin_escrows",
        ),
    }
