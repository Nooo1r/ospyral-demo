"""Compatibility boundary: original UI views use offline demo settlement."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponseForbidden

from demo.services import purchase
from .models import Artwork


def process_purchase(user, product_model, product_id, currency=None, quote_comment=None):
    if currency not in (None, "", "OSP"):
        return HttpResponseForbidden("В демо доступны только тестовые OSP.")
    try:
        order, _ = purchase(user, "art" if product_model is Artwork else "text", product_id)
        return order
    except (ValidationError, PermissionDenied) as exc:
        return HttpResponseForbidden(" ".join(exc.messages) if isinstance(exc, ValidationError) else str(exc))
