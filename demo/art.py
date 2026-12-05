"""Deterministic, locally generated demo illustrations; no downloads or user media."""
import io
import math
import random

from django.core.files.base import ContentFile
from PIL import Image, ImageDraw, ImageOps


def prepare_preview(product):
    """Publish a smaller watermarked preview while keeping the original private."""
    with product.original_image.open("rb") as source:
        image = ImageOps.exif_transpose(Image.open(source)).convert("RGB")
        image.thumbnail((480, 480), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, image.height-28, image.width, image.height), fill=(18, 18, 25))
    draw.text((12, image.height-20), "OSPYRAL / DEMO PREVIEW", fill=(210, 198, 167))
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=80)
    # Overwrite a stable preview name instead of accumulating copies on setup.
    filename = f"artworks/previews/demo-preview-{product.pk}.jpg"
    if product.preview_image.storage.exists(filename):
        product.preview_image.storage.delete(filename)
    product.preview_image.save(f"demo-preview-{product.pk}.jpg", ContentFile(output.getvalue()), save=False)
    type(product).objects.filter(pk=product.pk).update(preview_image=product.preview_image.name)


def illustration(seed=0):
    rng = random.Random(seed)
    size = 1000
    palettes = [(119, 105, 242), (240, 173, 91), (74, 187, 175), (212, 117, 158)]
    color = palettes[seed % len(palettes)]
    image = Image.new("RGB", (size, size), (10, 12, 22))
    draw = ImageDraw.Draw(image)
    for radius in range(460, 5, -3):
        glow = (1-radius/480) * .35
        tint = tuple(int(12 + channel * glow) for channel in color)
        draw.ellipse((500-radius, 500-radius, 500+radius, 500+radius), fill=tint)
    for index in range(70):
        points = []
        for step in range(361):
            angle = math.radians(step)
            radius = 100 + index*4 + 35*math.sin(angle*3+index*.07+seed)
            points.append((500+math.cos(angle)*radius, 500+math.sin(angle)*radius*.77))
        tint = tuple(min(255, int(c*(.35+.65*index/70))) for c in color)
        draw.line(points, fill=tint, width=2)
    for _ in range(95):
        x, y = rng.randrange(size), rng.randrange(size)
        draw.ellipse((x, y, x+2, y+2), fill=(115, 120, 150))
    output = io.BytesIO()
    image.save(output, format="PNG")
    return ContentFile(output.getvalue(), name=f"demo-orbit-{seed}.png")
