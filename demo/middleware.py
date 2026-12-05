"""Keep the upstream templates intact while resolving assets locally."""
import html
import json
import re

from django.conf import settings


class OfflineAssetsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        path = settings.BASE_DIR / "static/vendor/offline/asset-map.json"
        self.assets = json.loads(path.read_text()) if path.exists() else {}

    def __call__(self, request):
        response = self.get_response(request)
        if response.streaming or "text/html" not in response.get("Content-Type", ""):
            return response
        text = response.content.decode(response.charset)
        for remote, local in self.assets.items():
            text = text.replace(remote, settings.STATIC_URL + local)
        if 'id="purchaseForm"' in text:
            script = '<script src="' + settings.STATIC_URL + 'vendor/offline/checkout.js" defer></script>'
            text = text.replace("</body>", script + "</body>")
        # Upstream reader uses escapejs inside an HTML attribute. Decode the JS
        # escapes and HTML-escape it so the unchanged reader JS receives valid JSON.
        if request.resolver_match and request.resolver_match.url_name == "read_text_product":
            def fix_pages(match):
                value = html.unescape(match.group(1))
                value = re.sub(r"\\u([0-9a-fA-F]{4})", lambda token: chr(int(token.group(1), 16)), value)
                return 'data-pages="' + html.escape(value, quote=True) + '"'
            text = re.sub(r'data-pages="([^"]*)"', fix_pages, text)
        response.content = text.encode(response.charset)
        if response.has_header("Content-Length"):
            response["Content-Length"] = len(response.content)
        return response
