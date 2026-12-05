import io
import tempfile
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command, CommandError
from django.db.models import Sum
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from demo.services import ACCOUNTS, DEMO_PASSWORD, PLATFORM_EMAIL, initialize_balance, purchase
from users.models import Artwork, ArtworkOrder, CryptoWallet, Currency, LedgerEntry, TextProduct, TextProductOrder


class DemoFixture:
    @classmethod
    def setUpClass(cls):
        cls.media_dir = tempfile.TemporaryDirectory()
        cls.media_settings = override_settings(MEDIA_ROOT=Path(cls.media_dir.name))
        cls.media_settings.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.media_settings.disable()
        cls.media_dir.cleanup()

    @classmethod
    def setUpTestData(cls):
        call_command("demo_setup", stdout=io.StringIO())
        cls.reader = get_user_model().objects.get(email=ACCOUNTS["reader"]["email"])
        cls.creator = get_user_model().objects.get(email=ACCOUNTS["creator"]["email"])
        cls.text = TextProduct.objects.order_by("pk").first()
        cls.art = Artwork.objects.order_by("pk").first()

    def balance(self, user):
        return CryptoWallet.objects.get(user=user, currency=Currency.OSP).balance_micros


class DemoTests(DemoFixture, TestCase):
    def test_public_and_authenticated_pages_render(self):
        for url, template in (("/", "home.html"), ("/login/", "registration/login.html"), ("/register/", "registration/register.html")):
            with self.subTest(url=url):
                self.assertTemplateUsed(self.client.get(url), template)
        self.client.force_login(self.reader)
        pages = {
            "/dashboard/": "dashboard.html", "/text-products/catalog/": "catalog_text_products.html",
            "/artwork/store/": "artwork_store.html", "/lessons/academy/": "lesson_academy.html",
            "/portfolio/": "portfolio.html", "/edit_profile/": "profile.html", "/settings/": "user_settings.html",
            "/create/": "create_product_hub.html", "/text-products/add/": "add_text_product.html",
            "/artwork/create/": "artwork/artwork_create.html", "/lesson/add/": "add_lesson.html",
            "/user/demo_creator/": "user_profile.html", "/notifications/": "notifications.html",
            "/wallets/": "wallets.html", "/wallets/deposit/ton/": "wallets_deposit_ton.html",
            "/wallets/deposit/usdt/": "wallets_deposit_usdt.html", "/wallets/withdraw/": "wallets_withdraw.html",
            "/purchases/": "purchases.html", "/sales/": "sales.html", "/ledger/": "ledger_history.html",
            "/vip/": "vip_plans.html", "/refunds/": "refund_hub.html", "/donate/osp/": "donate_osp.html",
            "/rules/": "rules_overview.html", "/about-us/": "about_us.html", "/support/": "support.html",
            f"/text-products/public/{self.text.pk}/": "view_text_product.html",
            f"/artwork/{self.art.pk}/": "artwork_detail_public.html",
            f"/buy/text/{self.text.pk}/confirm/": "purchase_confirm.html",
        }
        for url, template in pages.items():
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, template)

    def test_text_is_locked_until_purchase_then_downloadable(self):
        url = reverse("public_view_text_product", args=[self.text.pk])
        secret = self.text.decrypt_content().split("\n")[0]
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.reader)
        self.assertNotContains(self.client.get(url), secret)
        self.assertEqual(self.client.get(reverse("download", args=["text", self.text.pk])).status_code, 403)
        self.client.post(reverse("buy", args=["text", self.text.pk]))
        self.assertContains(self.client.get(url), secret)
        reader = self.client.get(reverse("read_text_product", args=[self.text.pk]))
        self.assertTemplateUsed(reader, "text_reader.html")
        download = self.client.get(reverse("download", args=["text", self.text.pk]))
        self.assertIn(secret.encode(), b"".join(download.streaming_content))
        self.assertContains(self.client.get("/purchases/"), self.text.title)

    def test_purchase_settles_exact_balances_and_balanced_ledger(self):
        platform = get_user_model().objects.get(email=PLATFORM_EMAIL)
        before = {u.pk: self.balance(u) for u in (self.reader, self.creator, platform)}
        order, created = purchase(self.reader, "text", self.text.pk)
        amount = int(self.text.price * 1_000_000)
        self.assertTrue(created)
        self.assertEqual(self.balance(self.reader), before[self.reader.pk] - amount)
        self.assertEqual(self.balance(self.creator), before[self.creator.pk] + amount*9//10)
        self.assertEqual(self.balance(platform), before[platform.pk] + amount//10)
        entries = LedgerEntry.objects.filter(reference=order.payment_ref)
        self.assertEqual(entries.count(), 3)
        self.assertEqual(entries.filter(side="DEBIT").aggregate(total=Sum("amount_micros"))["total"],
                         entries.filter(side="CREDIT").aggregate(total=Sum("amount_micros"))["total"])
        self.assertEqual(order.unit_price_snapshot, self.text.price)

    def test_repeated_purchase_does_not_charge_twice(self):
        first, _ = purchase(self.reader, "text", self.text.pk)
        balance = self.balance(self.reader)
        second, created = purchase(self.reader, "text", self.text.pk)
        self.assertFalse(created)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(balance, self.balance(self.reader))
        self.assertEqual(TextProductOrder.objects.count(), 1)
        self.assertEqual(LedgerEntry.objects.filter(reference=first.payment_ref).count(), 3)

    def test_art_purchase_reduces_stock_once_and_unlocks_original(self):
        url = reverse("image", args=[self.art.pk, "original"])
        self.assertEqual(self.client.get(url).status_code, 403)
        before = self.art.available_copies
        purchase(self.reader, "art", self.art.pk)
        purchase(self.reader, "art", self.art.pk)
        self.art.refresh_from_db()
        self.assertEqual(self.art.available_copies, before-1)
        self.client.force_login(self.reader)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertTrue(b"".join(response.streaming_content))

    def test_original_storage_is_not_publicly_mounted(self):
        self.assertEqual(self.client.get(self.art.original_image.url).status_code, 302)
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(self.art.original_image.url).status_code, 403)
        preview = self.client.get(self.art.preview_image.url)
        self.assertEqual(preview.status_code, 200)
        self.assertTrue(b"".join(preview.streaming_content))

    def test_insufficient_balance_has_no_partial_effects(self):
        CryptoWallet.objects.filter(user=self.reader, currency="OSP").update(balance_micros=0, balance=0)
        before = self.balance(self.creator)
        with self.assertRaises(ValidationError):
            purchase(self.reader, "art", self.art.pk)
        self.art.refresh_from_db()
        self.assertEqual(self.art.available_copies, 25)
        self.assertFalse(ArtworkOrder.objects.exists())
        self.assertEqual(self.balance(self.creator), before)

    def test_ledger_failure_rolls_back_order_balances_and_stock(self):
        balance = self.balance(self.reader)
        with patch("demo.services._book", side_effect=RuntimeError("simulated failure")):
            with self.assertRaises(RuntimeError):
                purchase(self.reader, "art", self.art.pk)
        self.art.refresh_from_db()
        self.assertEqual(self.art.available_copies, 25)
        self.assertFalse(ArtworkOrder.objects.exists())
        self.assertEqual(self.balance(self.reader), balance)

    def test_cannot_buy_own_work(self):
        with self.assertRaises(PermissionDenied):
            purchase(self.creator, "text", self.text.pk)
        self.assertFalse(TextProductOrder.objects.exists())

    def test_unavailable_or_non_demo_currency_cannot_be_bought(self):
        for changes in ({"is_active": False}, {"status": "draft"}, {"available_copies": 0},
                        {"is_deleted": True}, {"auto_hidden_by_reports": True}, {"currency": "USDT"}):
            with self.subTest(changes=changes):
                baseline = {field: getattr(self.art, field) for field in changes}
                Artwork.objects.filter(pk=self.art.pk).update(**changes)
                with self.assertRaises(ValidationError):
                    purchase(self.reader, "art", self.art.pk)
                Artwork.objects.filter(pk=self.art.pk).update(**baseline)
        self.assertFalse(ArtworkOrder.objects.exists())

    def test_posted_price_is_ignored(self):
        self.client.force_login(self.reader)
        balance = self.balance(self.reader)
        self.client.post(reverse("buy", args=["text", self.text.pk]), {"price": "0.01"})
        self.assertEqual(self.balance(self.reader), balance-int(self.text.price*1_000_000))

    def test_csrf_and_post_required_for_login_logout_and_purchase(self):
        csrf = Client(enforce_csrf_checks=True)
        self.assertEqual(csrf.get("/demo/enter/reader/").status_code, 405)
        self.assertEqual(csrf.post("/demo/enter/reader/").status_code, 403)
        csrf.force_login(self.reader)
        self.assertEqual(csrf.get(reverse("buy", args=["text", self.text.pk])).status_code, 405)
        self.assertEqual(csrf.post(reverse("buy", args=["text", self.text.pk])).status_code, 403)
        self.assertEqual(csrf.get("/logout/").status_code, 405)
        self.assertEqual(csrf.post("/logout/").status_code, 403)
        csrf.get("/login/")
        token = csrf.cookies["csrftoken"].value
        result = csrf.post(reverse("buy", args=["text", self.text.pk]), {"csrfmiddlewaretoken": token})
        self.assertEqual(result.status_code, 302)

    def test_invalid_kind_is_404(self):
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(f"/works/wallet/{self.text.pk}/").status_code, 404)

    def test_registration_and_email_login(self):
        response = self.client.post("/register/", {
            "username": "new_reader", "email": "new@demo.example", "agree_rules": "on",
            "password1": "LocalDemoPass928!", "password2": "LocalDemoPass928!",
        })
        self.assertRedirects(response, "/dashboard/")
        user = get_user_model().objects.get(email="new@demo.example")
        self.assertEqual(self.balance(user), 1_000_000_000)
        self.client.post("/logout/")
        response = self.client.post("/login/", {"email": user.email, "password": "LocalDemoPass928!", "agree_rules": "on"})
        self.assertRedirects(response, "/dashboard/")

    def test_publication_is_encrypted_published_and_escaped(self):
        self.client.force_login(self.creator)
        response = self.client.post("/text-products/add/", {
            "title": "Новая история", "description": "Подробное описание новой истории",
            "price": "12.35", "currency": "OSP", "category": "essays", "pages": "1",
            "content": "<script>alert(1)</script> Мой новый текст.", "pages_meta": "[]",
            "author_confirms_originality": "on", "author_confirms_responsibility": "on", "submit_review": "1",
        })
        self.assertEqual(response.status_code, 302)
        product = TextProduct.objects.get(title="Новая история")
        self.assertEqual(product.status, "approved")
        self.assertNotIn("Мой новый текст", product.encrypted_content)
        self.assertIn("Мой новый текст", product.decrypt_content())
        self.assertNotIn("<script>", product.decrypt_content())
        self.assertContains(self.client.get("/text-products/catalog/"), product.title)

    def test_artwork_publication_uses_original_upload_form(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from demo.art import illustration
        self.client.force_login(self.reader)
        image = SimpleUploadedFile("orbit.png", illustration(1).read(), content_type="image/png")
        response = self.client.post("/artwork/create/", {
            "title": "Моя орбита", "description": "Новая геометрия", "price": "25.50", "currency": "OSP",
            "category": "digital", "available_copies": "5", "original_image": image,
            "author_confirms_originality": "on", "author_confirms_responsibility": "on",
        })
        self.assertEqual(response.status_code, 302)
        product = Artwork.objects.get(title="Моя орбита")
        self.assertEqual(product.status, "draft")
        self.assertTrue(product.original_image.storage.exists(product.original_image.name))
        self.assertTemplateUsed(self.client.get(response.url), "artwork/artwork_pages.html")

    def test_invalid_publication_does_not_create_product(self):
        self.client.force_login(self.reader)
        count = TextProduct.objects.count()
        response = self.client.post("/text-products/add/", {"title": "Пустой текст", "description": "Тест", "price": "-1", "submit_review": "1"})
        self.assertEqual(response.status_code, 400)
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(TextProduct.objects.count(), count)

    def test_search_filters_and_empty_state(self):
        self.client.force_login(self.reader)
        response = self.client.get("/text-products/catalog/", {"q": self.text.title[:10].lower()})
        self.assertContains(response, self.text.title)
        self.assertNotContains(response, self.art.title)
        self.assertContains(self.client.get("/text-products/catalog/?q=no-such-work-123"), "Ничего не найдено")

    def test_welcome_credit_is_idempotent_and_fractional_money_is_visible(self):
        initialize_balance(self.reader)
        self.assertEqual(self.balance(self.reader), 1_000_000_000)
        TextProduct.objects.filter(pk=self.text.pk).update(price=Decimal("12.35"))
        self.client.force_login(self.reader)
        self.assertContains(self.client.get("/text-products/catalog/"), "12,35")
        purchase(self.reader, "text", self.text.pk)
        self.assertContains(self.client.get("/ledger/"), "12350000")

    def test_demo_setup_is_idempotent_and_reset_requires_confirmation(self):
        counts = (get_user_model().objects.count(), TextProduct.objects.count(), Artwork.objects.count())
        balance = self.balance(self.reader)
        call_command("demo_setup", stdout=io.StringIO())
        self.assertEqual(counts, (get_user_model().objects.count(), TextProduct.objects.count(), Artwork.objects.count()))
        self.assertEqual(balance, self.balance(self.reader))
        with self.assertRaises(CommandError):
            call_command("demo_setup", reset=True, stdout=io.StringIO())
        self.assertEqual(balance, self.balance(self.reader))

    def test_anonymous_private_pages_redirect_to_login(self):
        for url in ("/dashboard/", "/portfolio/", "/purchases/", "/wallets/", "/create/", "/text-products/catalog/", "/artwork/store/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)
