from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.http import HttpResponse, Http404, HttpResponseForbidden
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from ..models import CopyrightRecord, TextProduct, Artwork



def _get_object_by_kind(kind: str, pk: int):
    if kind == "text":
        return get_object_or_404(TextProduct, pk=pk)
    if kind == "artwork":
        return get_object_or_404(Artwork, pk=pk)
    raise Http404("Неизвестный тип объекта")


def _get_safe_back_url(request, kind: str, obj):
    next_url = (request.GET.get("next") or "").strip()

    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url

    if kind == "text":
        return reverse("owner_text_product", kwargs={"pk": obj.pk})

    if kind == "artwork":
        return reverse("view_artwork_private", kwargs={"artwork_id": obj.pk})

    return reverse("portfolio")


def get_copyright_record_for(obj):
    if obj is None or not getattr(obj, "pk", None):
        return None

    ct = ContentType.objects.get_for_model(obj.__class__)
    return (
        CopyrightRecord.objects
        .filter(content_type=ct, object_id=obj.pk)
        .order_by("-created_at")
        .first()
    )


@login_required
def copyright_certificate_view(request, kind, pk):
    obj = _get_object_by_kind(kind, pk)

    if request.user != obj.owner and not request.user.is_staff:
        return HttpResponseForbidden("Нет доступа к документу авторских прав.")

    record = get_copyright_record_for(obj)
    if not record:
        raise Http404("Документ авторских прав ещё не создан.")

    back_url = _get_safe_back_url(request, kind, obj)

    return render(request, "legal/copyright_certificate.html", {
        "object": obj,
        "record": record,
        "certificate_text": record.generate_certificate_text(),
        "kind": kind,
        "back_url": back_url,
    })


@login_required
def download_copyright_certificate(request, kind, pk):
    obj = _get_object_by_kind(kind, pk)

    if request.user != obj.owner and not request.user.is_staff:
        return HttpResponseForbidden("Нет доступа к документу авторских прав.")

    record = get_copyright_record_for(obj)
    if not record:
        raise Http404("Документ авторских прав ещё не создан.")

    text = record.generate_certificate_text()
    filename = f"ospyral_copyright_{kind}_{record.product_uuid}.txt"

    response = HttpResponse(text, content_type="text/plain; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response