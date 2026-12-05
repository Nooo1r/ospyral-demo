"""Contract checks for preserving the beta's actual interface and its flows."""
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from .test_demo import DemoFixture
from demo.services import purchase
from users.models import Artwork


class OriginalAssetTests(SimpleTestCase):
    def test_original_templates_styles_and_scripts_match_source_manifest(self):
        manifest = json.loads((settings.BASE_DIR / "docs/original-ui-manifest.json").read_text())
        for name, expected in manifest["sha256"].items():
            with self.subTest(file=name):
                self.assertEqual(hashlib.sha256((settings.BASE_DIR / name).read_bytes()).hexdigest(), expected)

    def test_all_replaced_remote_assets_exist_locally(self):
        mapping = json.loads((settings.BASE_DIR / "static/vendor/offline/asset-map.json").read_text())
        for local in mapping.values():
            self.assertTrue((settings.BASE_DIR / "static" / local).is_file(), local)


class OriginalFlowTests(DemoFixture, TestCase):
    def test_legacy_demo_entry_redirects_to_original_home(self):
        for user in (None, self.reader):
            with self.subTest(authenticated=user is not None):
                if user:
                    self.client.force_login(user)
                response = self.client.get("/demo/", follow=True)
                self.assertEqual(response.redirect_chain, [("/", 301)])
                self.assertTemplateUsed(response, "home.html")
                self.assertContains(response, 'href="/login/"')
                self.assertNotContains(response, "Демонстрация Ospyral")

    def test_native_original_confirmation_requires_agreement(self):
        self.client.force_login(self.reader)
        url = reverse("confirm_text_purchase", args=[self.text.pk])
        initial = self.balance(self.reader)
        response = self.client.post(url, {"pay_currency": "OSP"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.balance(self.reader), initial)
        response = self.client.post(url, {"pay_currency": "OSP", "agree": "on"})
        self.assertContains(response, "Заказ оформлен")
        self.assertTemplateUsed(response, "purchase_confirm.html")
        self.assertEqual(self.balance(self.reader), initial-int(self.text.price*1_000_000))

    def test_original_json_api_is_offline_and_idempotent(self):
        self.client.force_login(self.reader)
        url = reverse("api_purchase_product", args=["text", self.text.pk])
        before = self.balance(self.reader)
        first = self.client.post(url, {"currency": "OSP"}, content_type="application/json")
        second = self.client.post(url, {"currency": "OSP"}, content_type="application/json")
        self.assertEqual(first.json()["order_id"], second.json()["order_id"])
        self.assertEqual(self.balance(self.reader), before-int(self.text.price*1_000_000))
        self.assertEqual(self.client.post(url, {"currency": "TON"}, content_type="application/json").status_code, 400)

    def test_reader_receives_valid_json_in_original_attribute(self):
        class ReaderParser(HTMLParser):
            pages = None
            def handle_starttag(self, tag, attrs):
                data = dict(attrs)
                if data.get("id") == "readerRoot":
                    self.pages = json.loads(data["data-pages"])
        purchase(self.reader, "text", self.text.pk)
        self.client.force_login(self.reader)
        response = self.client.get(reverse("read_text_product", args=[self.text.pk]))
        parser = ReaderParser()
        parser.feed(response.content.decode())
        self.assertEqual(parser.pages, [self.text.decrypt_content()])

    def test_purchased_last_artwork_copy_remains_viewable(self):
        Artwork.objects.filter(pk=self.art.pk).update(available_copies=1)
        purchase(self.reader, "art", self.art.pk)
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(reverse("view_artwork_public", args=[self.art.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("artwork_viewer", args=[self.art.pk])).status_code, 200)

    def test_remote_wallet_operations_are_rejected(self):
        self.client.force_login(self.reader)
        for name in ("start_ton_deposit", "verify_ton_deposit", "create_withdraw_request", "wallet_connect_ton_proof_verify"):
            response = self.client.post(reverse(name), {}, content_type="application/json")
            self.assertEqual(response.status_code, 403)
            self.assertFalse(response.json()["ok"])
