"""Compatibility endpoints for private demo downloads and existing bookmarks."""
from io import BytesIO
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST
from users.models import Artwork
from .services import MODELS, has_access, purchase, visible_products

def _product(request, kind, pk):
    model = MODELS.get(kind)
    if model is None:
        raise Http404
    product = get_object_or_404(model.objects.select_related("owner", "owner__profile"), pk=pk)
    accessible = has_access(request.user, kind, product)
    if not accessible and not visible_products(model).filter(pk=pk).exists():
        raise Http404
    return product, accessible

@require_POST
@login_required
def buy(request, kind, pk):
    _product(request, kind, pk)
    try:
        order, created = purchase(request.user, kind, pk)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
        return redirect("checkout", kind=kind, pk=pk)
    messages.success(request, "Тестовая покупка завершена. Контент открыт." if created else "Эта работа уже куплена.")
    return redirect("detail", kind=kind, pk=pk)

def image(request, pk, variant):
    product = get_object_or_404(Artwork, pk=pk)
    if variant == "original":
        if not has_access(request.user, "art", product):
            raise PermissionDenied
        field = product.original_image
    elif variant == "preview":
        if not has_access(request.user, "art", product) and not visible_products(Artwork).filter(pk=pk).exists():
            raise Http404
        field = product.preview_image
    else:
        raise Http404
    if not field or not field.storage.exists(field.name):
        raise Http404
    response = FileResponse(field.open("rb"), content_type="image/png" if field.name.lower().endswith(".png") else "image/jpeg")
    response["Cache-Control"] = "private, no-store" if variant == "original" else "public, max-age=300"
    return response

@login_required
def download(request, kind, pk):
    product, accessible = _product(request, kind, pk)
    if not accessible:
        raise PermissionDenied
    if kind == "text":
        response = FileResponse(BytesIO((product.decrypt_content() or "").encode("utf-8")),
                                as_attachment=True, filename=f"ospyral-text-{pk}.txt", content_type="text/plain; charset=utf-8")
    else:
        if not product.original_image:
            raise Http404
        extension = product.original_image.name.rsplit(".", 1)[-1]
        response = FileResponse(product.original_image.open("rb"), as_attachment=True,
                                filename=f"ospyral-art-{pk}.{extension}")
    response["Cache-Control"] = "private, no-store"
    return response

def health(request):
    return HttpResponse("ok", content_type="text/plain")

