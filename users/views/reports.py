from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from ..forms import ReportCreateForm
from ..models import CustomUser, TextProduct, Artwork, Report, Notification

from .profile import notify_user

from ..services.reports import (
    can_user_submit_report,
    recalc_and_apply_report_risk,
    ReportSubmitDenied,
)

def _client_ip(request):
    xff = (request.META.get("HTTP_X_FORWARDED_FOR") or "").strip()
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def _build_report_snapshot_for_user(user_obj):
    return {
        "snapshot_title": f"Профиль @{user_obj.username}",
        "snapshot_owner_username": user_obj.username or "",
        "snapshot_url": reverse("user_profile", kwargs={"username": user_obj.username}),
        "snapshot_meta": {
            "type": "user",
            "user_id": user_obj.id,
            "username": user_obj.username,
            "email": getattr(user_obj, "email", "") or "",
            "is_active": bool(getattr(user_obj, "is_active", False)),
            "is_banned": bool(getattr(user_obj, "is_banned", False)),
        },
    }


def _build_report_snapshot_for_text(product):
    return {
        "snapshot_title": product.title or f"TextProduct #{product.pk}",
        "snapshot_owner_username": getattr(product.owner, "username", "") or "",
        "snapshot_url": reverse("public_view_text_product", kwargs={"product_id": product.pk}),
        "snapshot_meta": {
            "type": "text_product",
            "product_id": product.pk,
            "owner_id": product.owner_id,
            "status": product.status,
            "is_active": bool(getattr(product, "is_active", False)),
            "is_deleted": bool(getattr(product, "is_deleted", False)),
            "price": str(getattr(product, "price", "") or ""),
            "currency": getattr(product, "currency", "") or "",
        },
    }


def _build_report_snapshot_for_art(art):
    return {
        "snapshot_title": art.title or f"Artwork #{art.pk}",
        "snapshot_owner_username": getattr(art.owner, "username", "") or "",
        "snapshot_url": reverse("view_artwork_public", kwargs={"artwork_id": art.pk}),
        "snapshot_meta": {
            "type": "artwork",
            "artwork_id": art.pk,
            "owner_id": art.owner_id,
            "status": art.status,
            "is_active": bool(getattr(art, "is_active", False)),
            "is_deleted": bool(getattr(art, "is_deleted", False)),
            "price": str(getattr(art, "price", "") or ""),
            "currency": getattr(art, "currency", "") or "",
        },
    }


def _create_report(request, *, target_obj, target_user, snapshot_builder):
    if target_user.id == request.user.id:
        messages.error(request, "Нельзя отправить жалобу на самого себя.")
        return None
    try:
        can_user_submit_report(request.user)
    except ReportSubmitDenied as exc:
        messages.error(request, str(exc))
        return None


    form = ReportCreateForm(request.POST)
    if not form.is_valid():
        first_error = None
        for _, errs in form.errors.items():
            if errs:
                first_error = errs[0]
                break
        messages.error(request, first_error or "Некорректные данные формы.")
        return None

    ct = ContentType.objects.get_for_model(target_obj.__class__)
    existing = Report.objects.filter(
        reporter=request.user,
        content_type=ct,
        object_id=target_obj.pk,
        status__in=[Report.Status.NEW, Report.Status.IN_REVIEW],
    ).first()

    if existing:
        messages.info(request, "У вас уже есть активная жалоба на этот объект.")
        return existing

    snapshot = snapshot_builder(target_obj)

    report = form.save(commit=False)
    report.reporter = request.user
    report.target_user = target_user
    report.content_type = ct
    report.object_id = target_obj.pk
    report.reporter_ip = _client_ip(request)
    report.reporter_user_agent = (request.META.get("HTTP_USER_AGENT") or "")[:1000]

    report.snapshot_title = snapshot["snapshot_title"]
    report.snapshot_owner_username = snapshot["snapshot_owner_username"]
    report.snapshot_url = snapshot["snapshot_url"]
    report.snapshot_meta = snapshot["snapshot_meta"]

    reason = report.reason_code
    if reason in {Report.Reason.SCAM, Report.Reason.IMPERSONATION, Report.Reason.PROHIBITED_CONTENT}:
        report.priority = Report.Priority.HIGH
    elif reason in {Report.Reason.COPYRIGHT, Report.Reason.HARASSMENT, Report.Reason.NSFW}:
        report.priority = Report.Priority.NORMAL
    else:
        report.priority = Report.Priority.NORMAL

    report.save()

    try:
        recalc_and_apply_report_risk(target_obj)
    except Exception:
        pass

    notify_user(
        user=request.user,
        request=request,
        title="Жалоба отправлена",
        message_text="Ваша жалоба была отправлена модерации и ожидает рассмотрения.",
        level=Notification.Level.WARNING,
        category=Notification.Category.MODERATION,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/settings/"
    )
    return report


@login_required
@require_POST
def report_user_view(request, username):
    target_user = get_object_or_404(CustomUser, username=username)
    _create_report(
        request,
        target_obj=target_user,
        target_user=target_user,
        snapshot_builder=_build_report_snapshot_for_user,
    )
    return redirect("user_profile", username=username)


@login_required
@require_POST
def report_text_product_view(request, product_id):
    product = get_object_or_404(TextProduct, pk=product_id)
    _create_report(
        request,
        target_obj=product,
        target_user=product.owner,
        snapshot_builder=_build_report_snapshot_for_text,
    )
    return redirect("public_view_text_product", product_id=product_id)


@login_required
@require_POST
def report_artwork_view(request, artwork_id):
    art = get_object_or_404(Artwork, pk=artwork_id)
    _create_report(
        request,
        target_obj=art,
        target_user=art.owner,
        snapshot_builder=_build_report_snapshot_for_art,
    )
    return redirect("view_artwork_public", artwork_id=artwork_id)