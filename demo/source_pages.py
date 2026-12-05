"""Original local page/context functions, extracted without integration imports.

These functions retain the beta's rendering code. Real payment operations are
implemented separately in demo.ui; no blockchain or bot modules are imported.
"""
from decimal import Decimal
from datetime import datetime
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q, Prefetch
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from users.models import (ArtworkOrder, CryptoTransaction, CryptoWallet, Currency,
    ExternalWalletLink, LedgerEntry, Profile, TextProductOrder, VIPPlan, VIPSubscription,
    WithdrawRequest, Notification)
from users.forms import DisputeOpenForm

VIP_LEVEL_RANK = {"GOLD": 1, "STAR": 2, "GALAXY": 3}


def get_or_create_internal_wallet(user_id, currency):
    return CryptoWallet.objects.get(user_id=user_id, currency=currency)


def usd_to_micros(value):
    return int(Decimal(value) * 1_000_000)

# Source: users/views/wallets.py:110
def _get_user_registered_at(user):
    registered_at = getattr(user, "created_at", None)
    if not registered_at:
        return None

    try:
        if timezone.is_naive(registered_at):
            registered_at = timezone.make_aware(registered_at, timezone.get_current_timezone())
    except Exception:
        pass

    now = timezone.now()
    if registered_at > now:
        return None

    return registered_at

# Source: users/views/wallets.py:128
def _get_withdraw_cooldown_state(user):
    cooldown_h = int(getattr(settings, "WITHDRAWALS_NEW_ACCOUNT_COOLDOWN_HOURS", 72))
    registered_at = _get_user_registered_at(user)

    if not cooldown_h or not registered_at:
        return {
            "registered_at": registered_at,
            "cooldown_hours": cooldown_h,
            "cooldown_until": None,
            "is_in_cooldown": False,
            "cooldown_seconds_left": 0,
        }

    cooldown_until = registered_at + timezone.timedelta(hours=cooldown_h)
    now = timezone.now()
    is_in_cooldown = now < cooldown_until
    seconds_left = int((cooldown_until - now).total_seconds()) if is_in_cooldown else 0

    return {
        "registered_at": registered_at,
        "cooldown_hours": cooldown_h,
        "cooldown_until": cooldown_until,
        "is_in_cooldown": is_in_cooldown,
        "cooldown_seconds_left": max(0, seconds_left),
    }

# Source: users/views/wallets.py:583
def _get_external_wallet_link(user, currency: str):
    return (
        ExternalWalletLink.objects
        .filter(user=user, currency=currency)
        .order_by("-verified_at", "-id")
        .first()
    )

# Source: users/views/wallets.py:98
def _usdt_verification_ready() -> bool:
    return bool(str(getattr(settings, "TON_USDT_JETTON_MASTER", "") or "").strip())

# Source: users/views/wallets.py:155
def _build_wallets_base_context(request):
    for currency in (Currency.OSP, Currency.TON, Currency.USDT):
        get_or_create_internal_wallet(request.user.id, currency)

    wallets = request.user.crypto_wallets.prefetch_related(
        Prefetch(
            'txs',
            queryset=CryptoTransaction.objects.filter(tx_type='deposit').order_by('-created_at'),
            to_attr='deposit_txs'
        )
    )

    deposit_presets = [5, 10, 25, 50, 100, 250, 500, 1000]

    ledger_qs = LedgerEntry.objects.filter(user=request.user).order_by("-created_at")
    page_obj = Paginator(ledger_qs, 20).get_page(request.GET.get("page", 1))

    text_purchases = TextProductOrder.objects.filter(
        user=request.user,
        status__in=[TextProductOrder.Status.HELD, TextProductOrder.Status.COMPLETED],
    ).select_related("product", "product__owner")

    art_purchases = ArtworkOrder.objects.filter(
        user=request.user,
        status__in=[ArtworkOrder.Status.COMPLETED, ArtworkOrder.Status.RELEASED],
    ).select_related("artwork", "artwork__owner")

    text_sales = TextProductOrder.objects.filter(
        product__owner=request.user,
        status__in=[TextProductOrder.Status.HELD, TextProductOrder.Status.COMPLETED],
    ).select_related("user", "product")

    art_sales = ArtworkOrder.objects.filter(
        artwork__owner=request.user,
        status__in=[ArtworkOrder.Status.COMPLETED, ArtworkOrder.Status.RELEASED],
    ).select_related("user", "artwork")

    unread_notifications = request.user.notifications.filter(
        delivery_mode__in=[
            Notification.DeliveryMode.INBOX,
            Notification.DeliveryMode.BOTH,
        ],
        is_read=False,
    )

    withdrawals_enabled = bool(getattr(settings, "WITHDRAWALS_ENABLED", False))
    deposits_enabled = bool(getattr(settings, "DEPOSITS_ENABLED", True))

    ton_min_nano = int(getattr(settings, "WITHDRAWALS_MIN_TON_NANO", 0))
    ton_daily_limit_nano = int(getattr(settings, "WITHDRAWALS_DAILY_LIMIT_TON_NANO", 0))

    usdt_min_base = int(getattr(settings, "WITHDRAWALS_MIN_USDT_BASE", 0))
    usdt_daily_limit_base = int(getattr(settings, "WITHDRAWALS_DAILY_LIMIT_USDT_BASE", 0))
    usdt_decimals = int(getattr(settings, "TON_USDT_DECIMALS", 6))
    q_usdt = Decimal(1).scaleb(-usdt_decimals)

    withdraw_min_ton = (Decimal(ton_min_nano) / Decimal("1000000000")).quantize(Decimal("0.000000001"))
    withdraw_daily_limit_ton = (Decimal(ton_daily_limit_nano) / Decimal("1000000000")).quantize(Decimal("0.000000001"))

    withdraw_min_usdt = (Decimal(usdt_min_base) / (Decimal(10) ** usdt_decimals)).quantize(q_usdt)
    withdraw_daily_limit_usdt = (Decimal(usdt_daily_limit_base) / (Decimal(10) ** usdt_decimals)).quantize(q_usdt)

    withdraw_require_2fa = bool(getattr(settings, "WITHDRAWALS_REQUIRE_2FA", True))
    withdraw_cooldown_hours = int(getattr(settings, "WITHDRAWALS_NEW_ACCOUNT_COOLDOWN_HOURS", 72))
    cooldown_state = _get_withdraw_cooldown_state(request.user)

    withdraw_requests = (
        WithdrawRequest.objects
        .filter(user=request.user)
        .order_by("-created_at")[:10]
    )

    ton_wallet = next((w for w in wallets if w.currency == Currency.TON), None)
    usdt_wallet = next((w for w in wallets if w.currency == Currency.USDT), None)

    ton_external_wallet = _get_external_wallet_link(request.user, Currency.TON)
    usdt_external_wallet = _get_external_wallet_link(request.user, Currency.USDT)


    return {
        'wallets': wallets,
        'deposit_presets': deposit_presets,
        'page_obj': page_obj,
        'text_purchases': text_purchases,
        'art_purchases': art_purchases,
        'text_sales': text_sales,
        'art_sales': art_sales,
        'unread_notifications': unread_notifications,

        'withdrawals_enabled': withdrawals_enabled,
        'deposits_enabled': deposits_enabled,

        'usdt_verification_ready': _usdt_verification_ready(),

        'withdraw_ton_min_nano': ton_min_nano,
        'withdraw_ton_daily_limit_nano': ton_daily_limit_nano,
        'withdraw_min_ton': withdraw_min_ton,
        'withdraw_daily_limit_ton': withdraw_daily_limit_ton,

        'withdraw_usdt_min_base': usdt_min_base,
        'withdraw_usdt_daily_limit_base': usdt_daily_limit_base,
        'withdraw_min_usdt': withdraw_min_usdt,
        'withdraw_daily_limit_usdt': withdraw_daily_limit_usdt,
        'usdt_decimals': usdt_decimals,

        'withdraw_require_2fa': withdraw_require_2fa,
        'withdraw_cooldown_hours': withdraw_cooldown_hours,

        'withdraw_requests': withdraw_requests,

        'ton_wallet': ton_wallet,
        'usdt_wallet': usdt_wallet,

        'ton_external_wallet': ton_external_wallet,
        'usdt_external_wallet': usdt_external_wallet,
        'withdraw_default_ton_address': (ton_external_wallet.address if ton_external_wallet else ""),

        'user_registered_at': cooldown_state["registered_at"],
        'withdraw_cooldown_until': cooldown_state["cooldown_until"],
        'is_withdraw_in_cooldown': cooldown_state["is_in_cooldown"],
        'withdraw_cooldown_seconds_left': cooldown_state["cooldown_seconds_left"],

        'tonconnect_network': str(getattr(settings, "TON_CONNECT_NETWORK", "-239")),

        'tonconnect_manifest_url': (
            f"{(getattr(settings, 'PUBLIC_BASE_URL', '') or request.build_absolute_uri('/').rstrip('/')).rstrip('/')}/tonconnect-manifest.json"
        ),
    }

# Source: users/views/wallets.py:286
@login_required
def wallets_view(request):
    ctx = _build_wallets_base_context(request)
    ctx["tab"] = request.GET.get("tab", "balance")
    return render(request, 'wallets.html', ctx)

# Source: users/views/wallets.py:293
@login_required
def wallets_deposit_ton_view(request):
    ctx = _build_wallets_base_context(request)
    ctx["tab"] = "deposit_ton"
    return render(request, "wallets_deposit_ton.html", ctx)

# Source: users/views/wallets.py:300
@login_required
def wallets_deposit_usdt_view(request):
    ctx = _build_wallets_base_context(request)
    ctx["tab"] = "deposit_usdt"
    return render(request, "wallets_deposit_usdt.html", ctx)

# Source: users/views/wallets.py:307
@login_required
def wallets_withdraw_view(request):
    ctx = _build_wallets_base_context(request)
    ctx["tab"] = "withdraw"
    return render(request, "wallets_withdraw.html", ctx)

ELEMENT_PACKS = (
    {
        "code": "spark-50",
        "title": "Spark Pack",
        "elements": 50,
        "badge": "Старт",
        "note": "Быстрый вход в систему элементов.",
    },
    {
        "code": "pulse-100",
        "title": "Pulse Pack",
        "elements": 100,
        "badge": "База",
        "note": "Комфортный запас для обычной активности.",
    },
    {
        "code": "forge-250",
        "title": "Forge Pack",
        "elements": 250,
        "badge": "Популярно",
        "note": "Самый удобный объём для регулярного использования.",
    },
    {
        "code": "nova-500",
        "title": "Nova Pack",
        "elements": 500,
        "badge": "Усиление",
        "note": "Для тех, кто хочет держать серьёзный запас.",
    },
    {
        "code": "zenith-1000",
        "title": "Zenith Pack",
        "elements": 1000,
        "badge": "Максимум",
        "note": "Крупный набор для долгой работы без пополнений.",
    },
)

# Source: users/views/payments.py:611
def _osp_micros_to_decimal(amount_micros: int) -> Decimal:
    return (Decimal(int(amount_micros)) / Decimal("1000000")).quantize(Decimal("0.01"))

# Source: users/views/payments.py:615
def _vip_level_rank(level: str) -> int:
    return VIP_LEVEL_RANK.get(str(level or "").upper(), 0)

# Source: users/views/payments.py:619
def _vip_duration_label(days: int) -> str:
    if days == 7:
        return "7 дней"
    if days == 30:
        return "30 дней"
    if days == 180:
        return "180 дней"
    if days == 365:
        return "365 дней"
    return f"{days} дней"

# Source: users/views/payments.py:631
def _get_active_vip_subscription(user):
    now = timezone.now()
    return (
        VIPSubscription.objects
        .select_related("plan")
        .filter(user=user, end_at__gte=now)
        .order_by("-end_at", "-id")
        .first()
    )

# Source: users/views/payments.py:642
def _build_element_packs():
    packs = []
    for raw in ELEMENT_PACKS:
        elements = int(raw["elements"])
        price_osp = Decimal(elements) / Decimal("10")
        price_micros = int(usd_to_micros(price_osp))

        item = dict(raw)
        item["price_osp_micros"] = price_micros
        item["price_osp_display"] = _osp_micros_to_decimal(price_micros)
        packs.append(item)
    return packs

# Source: users/views/payments.py:718
@login_required
def vip_plans_view(request):
    osp_wallet = get_or_create_internal_wallet(request.user.id, Currency.OSP)
    osp_wallet = CryptoWallet.objects.get(pk=osp_wallet.pk)

    profile, _ = Profile.objects.get_or_create(user=request.user)
    current = _get_active_vip_subscription(request.user)

    if current:
        current.level_rank = _vip_level_rank(current.plan.level)

    plans = list(VIPPlan.objects.filter(is_active=True).order_by("price_osp_micros", "duration_days", "id"))
    plans_by_level = {
        VIPPlan.Level.GOLD: [],
        VIPPlan.Level.STAR: [],
        VIPPlan.Level.GALAXY: [],
    }

    for plan in plans:
        plan.level_rank = _vip_level_rank(plan.level)
        plan.duration_label = _vip_duration_label(int(plan.duration_days))
        plan.price_osp_display = _osp_micros_to_decimal(plan.price_osp_micros)
        plans_by_level.setdefault(plan.level, []).append(plan)

    element_packs = _build_element_packs()

    return render(request, "vip_plans.html", {
        "plans": plans,
        "plans_by_level": plans_by_level,
        "current": current,
        "osp_wallet": osp_wallet,
        "profile": profile,
        "element_packs": element_packs,
        "elements_rate_hint": "10 элементов = 1 OSP",
    })

# Source: users/views/payments.py:994
@login_required
def ledger_history(request):

    qs = LedgerEntry.objects.filter(user=request.user).order_by("-created_at")

    q = (request.GET.get("q") or "").strip()
    kind = (request.GET.get("kind") or "").strip()
    side = (request.GET.get("side") or "").strip()
    currency = (request.GET.get("currency") or "").strip()
    date_from = request.GET.get("from") or ""
    date_to   = request.GET.get("to") or ""

    if q:
        qs = qs.filter(Q(reference__icontains=q) | Q(external_tx_hash__icontains=q))

    if kind:
        qs = qs.filter(kind=kind)

    if side in ("DEBIT","CREDIT"):
        qs = qs.filter(side=side)

    if currency:
        qs = qs.filter(currency=currency)

    try:
        if date_from:
            dtf = datetime.fromisoformat(date_from)
            qs = qs.filter(created_at__date__gte=dtf.date())
        if date_to:
            dtt = datetime.fromisoformat(date_to)
            qs = qs.filter(created_at__date__lte=dtt.date())
    except Exception:
        pass

    if request.GET.get("export") == "csv":
        import csv
        resp = HttpResponse(content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="ledger.csv"'
        w = csv.writer(resp)
        w.writerow(["created_at","side","kind","currency","amount_micros","balance_after_micros","reference","external_tx_hash"])
        for e in qs:
            w.writerow([
                e.created_at.isoformat(),
                e.side, e.kind, e.currency,
                e.amount_micros, e.balance_after_micros,
                e.reference, e.external_tx_hash
            ])
        return resp

    page = int(request.GET.get("page", "1") or 1)
    paginator = Paginator(qs, 30)
    page_obj = paginator.get_page(page)

    kinds = [(k, k) for k, _ in LedgerEntry.Kind.choices]
    sides = [(s, s) for s, _ in LedgerEntry.Side.choices]
    currencies = [("OSP","OSP"),("USDT","USDT")]

    qs_params = request.GET.copy()
    qs_params.pop("page", None)
    qs_params.pop("export", None)
    qs_base = qs_params.urlencode()

    return render(request, "ledger_history.html", {
        "page_obj": page_obj,
        "kinds": kinds, "sides": sides, "currencies": currencies,
        "q": q, "kind": kind, "side": side, "currency": currency,
        "from": date_from, "to": date_to,
        "qs_base": qs_base,
    })

# Source: users/views/payments.py:1065
@login_required
def my_purchases_view(request):

    text_qs = TextProductOrder.objects.filter(
        user=request.user,
        status__in=[TextProductOrder.Status.HELD, TextProductOrder.Status.COMPLETED]
    ).select_related("product", "product__owner")
    art_qs  = ArtworkOrder.objects.filter(user=request.user, status__in=[ArtworkOrder.Status.COMPLETED, ArtworkOrder.Status.RELEASED]).select_related("artwork", "artwork__owner")
    purchases = list(text_qs) + list(art_qs)

    paginator = Paginator(purchases, 20)
    page_obj = paginator.get_page(request.GET.get("page", 1))
    return render(request, "purchases.html", {"page_obj": page_obj})

# Source: users/views/payments.py:1079
@login_required
def my_sales_view(request):

    text_qs = TextProductOrder.objects.filter(
        product__owner=request.user,
        status__in=[TextProductOrder.Status.HELD, TextProductOrder.Status.COMPLETED]
    ).select_related("user", "product")
    art_qs  = ArtworkOrder.objects.filter(artwork__owner=request.user, status__in=[ArtworkOrder.Status.COMPLETED, ArtworkOrder.Status.RELEASED]).select_related("user", "artwork")
    sales = list(text_qs) + list(art_qs)

    paginator = Paginator(sales, 20)
    page_obj = paginator.get_page(request.GET.get("page", 1))
    return render(request, "sales.html", {"page_obj": page_obj})

# Source: users/views/payments.py:1095
@login_required
def refunds_hub(request):

    text_orders = (TextProductOrder.objects
        .filter(
            user=request.user,
            status__in=[TextProductOrder.Status.HELD, TextProductOrder.Status.COMPLETED]
        )
        .select_related('product','product__owner')
        .order_by('-purchased_at')[:50])

    art_orders = (ArtworkOrder.objects
        .filter(user=request.user,
                status__in=[ArtworkOrder.Status.COMPLETED,
                            ArtworkOrder.Status.RELEASED,
                            ArtworkOrder.Status.PENDING])
        .select_related('artwork','artwork__owner')
        .order_by('-created_at')[:50])

    initial = {'order_type': '', 'order_id': ''} 
    selected = None
    ot = request.GET.get('type')
    oid = request.GET.get('order')
    if ot in {'text','art'} and oid and oid.isdigit():
        initial = {'order_type': ot, 'order_id': int(oid)}
        if ot == 'text':
            order = (TextProductOrder.objects
                     .select_related('product','product__owner')
                     .filter(id=int(oid), user=request.user).first())
            if order:
                product = order.product
                category_val = (product.get_category_display()
                                if hasattr(product, 'get_category_display')
                                else getattr(product, 'category', None))
                selected = {
                    'otype': 'text',
                    'type': 'Текстовый продукт',
                    'order_id': order.id,
                    'product_id': product.id,
                    'price': getattr(product, "price", None),
                    'seller': getattr(product.owner, 'username', str(product.owner)),
                    'buyer': getattr(request.user, 'username', str(request.user)),
                    'category': category_val or '—',
                }
        else:
            order = (ArtworkOrder.objects
                     .select_related('artwork','artwork__owner')
                     .filter(id=int(oid), user=request.user).first())
            if order:
                art = order.artwork
                category_val = (art.get_category_display()
                                if hasattr(art, 'get_category_display')
                                else getattr(art, 'category', None))
                selected = {
                    'otype': 'art',
                    'type': 'Артворк',
                    'order_id': order.id,
                    'product_id': art.id,
                    'price': getattr(art, "price", None),
                    'seller': getattr(art.owner, 'username', str(art.owner)),
                    'buyer': getattr(request.user, 'username', str(request.user)),
                    'category': category_val or '—',
                }

    form = DisputeOpenForm(initial=initial)
    return render(request, 'refund_hub.html', {
        'form': form,
        'text_orders': text_orders,
        'art_orders': art_orders,
        'selected': selected,
        'tab': 'refunds',
        'sort': request.GET.get('sort', ''),
    })

