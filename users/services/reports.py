from datetime import timedelta

from django.contrib.contenttypes.models import ContentType
from django.db.models import Count, Q
from django.utils import timezone

from ..models import Report, TextProduct, Artwork, CustomUser


REPORT_COOLDOWN_SECONDS = 60
REPORT_LIMIT_HOUR = 5
REPORT_LIMIT_DAY = 20

AUTO_FREEZE_UNIQUE_REPORTERS = 7
AUTO_FREEZE_SEVERE_MIN = 2

SEVERE_REASONS = {
    Report.Reason.SCAM,
    Report.Reason.IMPERSONATION,
    Report.Reason.PROHIBITED_CONTENT,
}


class ReportSubmitDenied(Exception):
    pass


def can_user_submit_report(user):
    if not user or not user.is_authenticated:
        raise ReportSubmitDenied("Необходимо войти в аккаунт.")

    if getattr(user, "is_banned", False):
        raise ReportSubmitDenied("Для заблокированных аккаунтов отправка репортов недоступна.")

    if not getattr(user, "is_email_verified", False):
        raise ReportSubmitDenied("Сначала подтвердите email, чтобы отправлять жалобы.")

    now = timezone.now()

    last_report = (
        Report.objects
        .filter(reporter=user)
        .order_by("-created_at")
        .only("created_at")
        .first()
    )
    if last_report and (now - last_report.created_at).total_seconds() < REPORT_COOLDOWN_SECONDS:
        raise ReportSubmitDenied("Слишком часто. Попробуйте отправить жалобу чуть позже.")

    hour_ago = now - timedelta(hours=1)
    day_ago = now - timedelta(days=1)

    hour_count = Report.objects.filter(reporter=user, created_at__gte=hour_ago).count()
    if hour_count >= REPORT_LIMIT_HOUR:
        raise ReportSubmitDenied("Превышен лимит жалоб за последний час.")

    day_count = Report.objects.filter(reporter=user, created_at__gte=day_ago).count()
    if day_count >= REPORT_LIMIT_DAY:
        raise ReportSubmitDenied("Превышен суточный лимит жалоб.")

    return True


def _active_reports_qs_for_object(obj):
    ct = ContentType.objects.get_for_model(obj.__class__)
    return Report.objects.filter(
        content_type=ct,
        object_id=obj.pk,
        status__in=[Report.Status.NEW, Report.Status.IN_REVIEW],
        is_archived=False,
        counts_for_risk=True,
    )


def _apply_object_freeze(obj, *, reason: str):
    now = timezone.now()

    if isinstance(obj, TextProduct):
        changed = False

        if not getattr(obj, "auto_hidden_by_reports", False):
            obj.auto_hidden_by_reports = True
            changed = True

        if not getattr(obj, "auto_hidden_at", None):
            obj.auto_hidden_at = now
            changed = True

        if getattr(obj, "auto_hidden_reason", "") != reason:
            obj.auto_hidden_reason = reason
            changed = True

        if getattr(obj, "is_active", False):
            obj.is_active = False
            changed = True

        if changed:
            obj.save(update_fields=[
                "auto_hidden_by_reports",
                "auto_hidden_at",
                "auto_hidden_reason",
                "is_active",
            ])
        return True

    if isinstance(obj, Artwork):
        changed = False

        if not getattr(obj, "auto_hidden_by_reports", False):
            obj.auto_hidden_by_reports = True
            changed = True

        if not getattr(obj, "auto_hidden_at", None):
            obj.auto_hidden_at = now
            changed = True

        if getattr(obj, "auto_hidden_reason", "") != reason:
            obj.auto_hidden_reason = reason
            changed = True

        if getattr(obj, "is_active", False):
            obj.is_active = False
            changed = True

        if changed:
            obj.save(update_fields=[
                "auto_hidden_by_reports",
                "auto_hidden_at",
                "auto_hidden_reason",
                "is_active",
            ])
        return True

    if isinstance(obj, CustomUser):
        changed = False
        if not getattr(obj, "is_under_report_review", False):
            obj.is_under_report_review = True
            changed = True
        if not getattr(obj, "report_review_started_at", None):
            obj.report_review_started_at = now
            changed = True
        if changed:
            obj.save(update_fields=[
                "is_under_report_review",
                "report_review_started_at",
            ])
        return True

    return False


def recalc_and_apply_report_risk(obj):
    qs = _active_reports_qs_for_object(obj)

    unique_reporters = (
        qs.values("reporter_id")
        .distinct()
        .count()
    )

    severe_unique_reporters = (
        qs.filter(reason_code__in=SEVERE_REASONS)
        .values("reporter_id")
        .distinct()
        .count()
    )

    if isinstance(obj, (TextProduct, Artwork)):
        if unique_reporters >= AUTO_FREEZE_UNIQUE_REPORTERS and severe_unique_reporters >= AUTO_FREEZE_SEVERE_MIN:
            reason = (
                f"Автоскрытие по репортам: {unique_reporters} уникальных жалобщиков, "
                f"{severe_unique_reporters} серьёзных оснований."
            )
            return _apply_object_freeze(obj, reason=reason)

    if isinstance(obj, CustomUser):
        if unique_reporters >= 10:
            reason = f"Аккаунт помечен under review: {unique_reporters} уникальных жалоб."
            return _apply_object_freeze(obj, reason=reason)

    return False


def archive_report(report, actor):
    if report.is_archived:
        return False

    report.is_archived = True
    report.archived_at = timezone.now()
    report.archived_by = actor
    report.save(update_fields=["is_archived", "archived_at", "archived_by"])
    return True


def unarchive_report(report):
    if not report.is_archived:
        return False

    report.is_archived = False
    report.archived_at = None
    report.archived_by = None
    report.save(update_fields=["is_archived", "archived_at", "archived_by"])
    return True

def lift_report_freeze(obj):
    if isinstance(obj, TextProduct):
        changed = False

        if getattr(obj, "auto_hidden_by_reports", False):
            obj.auto_hidden_by_reports = False
            changed = True

        if getattr(obj, "auto_hidden_at", None) is not None:
            obj.auto_hidden_at = None
            changed = True

        if getattr(obj, "auto_hidden_reason", ""):
            obj.auto_hidden_reason = ""
            changed = True

        # Возвращаем в активное состояние только если объект не удалён и не заблокирован другой логикой
        if hasattr(obj, "is_active") and not obj.is_active and not getattr(obj, "is_deleted", False):
            obj.is_active = True
            changed = True

        if changed:
            obj.save(update_fields=[
                "auto_hidden_by_reports",
                "auto_hidden_at",
                "auto_hidden_reason",
                "is_active",
            ])
        return changed

    if isinstance(obj, Artwork):
        changed = False

        if getattr(obj, "auto_hidden_by_reports", False):
            obj.auto_hidden_by_reports = False
            changed = True

        if getattr(obj, "auto_hidden_at", None) is not None:
            obj.auto_hidden_at = None
            changed = True

        if getattr(obj, "auto_hidden_reason", ""):
            obj.auto_hidden_reason = ""
            changed = True

        if hasattr(obj, "is_active") and not obj.is_active and not getattr(obj, "is_deleted", False):
            obj.is_active = True
            changed = True

        if changed:
            obj.save(update_fields=[
                "auto_hidden_by_reports",
                "auto_hidden_at",
                "auto_hidden_reason",
                "is_active",
            ])
        return changed

    if isinstance(obj, CustomUser):
        changed = False

        if getattr(obj, "is_under_report_review", False):
            obj.is_under_report_review = False
            changed = True

        if getattr(obj, "report_review_started_at", None) is not None:
            obj.report_review_started_at = None
            changed = True

        if changed:
            obj.save(update_fields=[
                "is_under_report_review",
                "report_review_started_at",
            ])
        return changed

    return False