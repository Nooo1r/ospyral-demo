"""Offline settlement using the original Ospyral models and integer balances."""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from users.models import (
    Artwork, ArtworkOrder, CryptoWallet, Currency, LedgerEntry,
    TextProduct, TextProductOrder, to_minor_units,
)

PLATFORM_EMAIL = "platform@demo.example"
DEMO_PASSWORD = "OspyralDemo2026!"
ACCOUNTS = {
    "reader": {"email": "reader@demo.example", "username": "demo_reader",
               "name": "Алекс · читатель", "bio": "Исследую идеи и собираю цифровое искусство."},
    "creator": {"email": "creator@demo.example", "username": "demo_creator",
                "name": "Мира · автор", "bio": "Пишу о творчестве и создаю генеративные миры."},
}
MODELS = {"text": TextProduct, "art": Artwork}
ORDER_MODELS = {"text": TextProductOrder, "art": ArtworkOrder}


def visible_products(model):
    now = timezone.now()
    products = model.objects.filter(
        status="approved", is_active=True, is_deleted=False,
        auto_hidden_by_reports=False, nsfw=False,
    ).filter(Q(blocked_until__isnull=True) | Q(blocked_until__lte=now))
    if model is Artwork:
        products = products.filter(available_copies__gt=0)
    return products.select_related("owner", "owner__profile")


def has_access(user, kind, product):
    if not user.is_authenticated:
        return False
    if product.owner_id == user.pk:
        return True
    lookup = {"product" if kind == "text" else "artwork": product, "user": user}
    return ORDER_MODELS[kind].objects.filter(
        **lookup, status__in=["COMPLETED", "RELEASED"]
    ).exists()


def initialize_balance(user):
    """Grant a new demo user a fictional starting balance exactly once."""
    wallet = CryptoWallet.objects.get(user=user, currency=Currency.OSP)
    reference = f"demo:welcome:{user.pk}"
    with transaction.atomic():
        wallet = CryptoWallet.objects.select_for_update().get(pk=wallet.pk)
        if LedgerEntry.objects.filter(wallet=wallet, reference=reference).exists():
            return
        amount = to_minor_units(Decimal(settings.DEMO_START_BALANCE), Currency.OSP)
        wallet.balance_micros += amount
        wallet.sync_decimal_balance(save=True)
        wallet.save(update_fields=["balance_micros"])
        LedgerEntry.objects.create(
            user=user, wallet=wallet, side=LedgerEntry.Side.CREDIT,
            kind=LedgerEntry.Kind.TOPUP_OSP_SOFT, currency=Currency.OSP,
            amount_micros=amount, balance_after_micros=wallet.balance_micros,
            reference=reference,
        )


def _book(wallet, amount, side, kind, reference):
    wallet.balance_micros += amount if side == LedgerEntry.Side.CREDIT else -amount
    wallet.sync_decimal_balance()
    wallet.save(update_fields=["balance_micros", "balance"])
    LedgerEntry.objects.create(
        user=wallet.user, wallet=wallet, side=side, kind=kind, currency=Currency.OSP,
        amount_micros=amount, balance_after_micros=wallet.balance_micros,
        reference=reference,
    )


@transaction.atomic
def purchase(user, kind, product_id):
    """Idempotent demo purchase, debit, settlement, and stock update in one transaction.

    SQLite's IMMEDIATE transactions serialize writers; select_for_update also
    expresses the locks required if the demo later uses PostgreSQL.
    """
    if kind not in MODELS:
        raise ValidationError("Неизвестный тип работы.")
    model, order_model = MODELS[kind], ORDER_MODELS[kind]
    product = model.objects.select_for_update().get(pk=product_id)
    if product.owner_id == user.pk:
        raise PermissionDenied("Собственная работа уже доступна в портфолио.")
    lookup = {"user": user, "product" if kind == "text" else "artwork": product}
    existing = order_model.objects.filter(**lookup).first()
    if existing:
        if existing.status in ("COMPLETED", "RELEASED"):
            return existing, False
        raise ValidationError("Для этой работы уже существует заказ.")
    if not visible_products(model).filter(pk=product.pk).exists():
        raise ValidationError("Работа больше не доступна для покупки.")
    if product.currency != Currency.OSP or product.price <= 0:
        raise ValidationError("Демо поддерживает только покупки за тестовые OSP.")
    wallets = {
        wallet.user_id: wallet for wallet in CryptoWallet.objects.select_for_update()
        .select_related("user").filter(currency=Currency.OSP)
        .filter(Q(user_id__in=[user.pk, product.owner_id]) | Q(user__email=PLATFORM_EMAIL))
        .order_by("pk")
    }
    buyer, seller = wallets[user.pk], wallets[product.owner_id]
    platform = next((w for w in wallets.values() if w.user.email == PLATFORM_EMAIL), None)
    if platform is None:
        raise ValidationError("Сначала выполните python manage.py demo_setup.")
    amount = to_minor_units(product.price, Currency.OSP)
    if buyer.balance_micros < amount:
        raise ValidationError("Недостаточно тестовых OSP. Выберите работу дешевле или сбросьте демо.")
    fee = amount // 10
    if kind == "text":
        order = order_model.objects.create(
            **lookup, status="COMPLETED", seller=product.owner,
            product_title_snapshot=product.title, currency_paid=Currency.OSP,
            amount_micros_paid=amount, unit_price_snapshot=product.price,
            platform_fee_micros=fee, net_to_seller_micros=amount-fee,
        )
    else:
        order = order_model.objects.create(
            **lookup, status="COMPLETED", amount=amount,
            escrow_released=True, released_at=timezone.now(),
        )
        model.objects.filter(pk=product.pk).update(available_copies=F("available_copies") - 1)
    reference = order.payment_ref
    _book(buyer, amount, LedgerEntry.Side.DEBIT, LedgerEntry.Kind.PURCHASE_PRODUCT, reference)
    _book(seller, amount-fee, LedgerEntry.Side.CREDIT, LedgerEntry.Kind.SALE_INCOME, reference)
    _book(platform, fee, LedgerEntry.Side.CREDIT, LedgerEntry.Kind.SALE_FEE, reference)
    return order, True
