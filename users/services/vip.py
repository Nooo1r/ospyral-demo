from django.utils import timezone
from ..models import VIPSubscription

def get_active_vip_plan(user):
    sub = (
        VIPSubscription.objects
        .select_related("plan")
        .filter(user=user, end_at__gt=timezone.now())
        .order_by("-end_at")
        .first()
    )
    return sub.plan if sub else None