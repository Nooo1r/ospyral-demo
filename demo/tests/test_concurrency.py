"""Real independent SQLite connections exercise competing purchase requests."""
import io
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import close_old_connections
from django.test import TransactionTestCase, override_settings

from demo.services import ACCOUNTS, initialize_balance, purchase
from users.models import Artwork, ArtworkOrder, CryptoWallet, CustomUser, TextProduct, TextProductOrder


class ConcurrentPurchaseTests(TransactionTestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)
        media_settings = override_settings(MEDIA_ROOT=Path(self.media_dir.name))
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        call_command("demo_setup", stdout=io.StringIO())
        self.reader = CustomUser.objects.get(email=ACCOUNTS["reader"]["email"])

    def run_competing(self, user_ids, kind, product_id):
        barrier = Barrier(len(user_ids))

        def worker(user_id):
            close_old_connections()
            try:
                user = CustomUser.objects.get(pk=user_id)
                barrier.wait(timeout=10)
                order, created = purchase(user, kind, product_id)
                return (order.pk, created)
            except ValidationError:
                return None
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=len(user_ids)) as pool:
            return list(pool.map(worker, user_ids))

    def test_parallel_retries_create_one_order_and_one_debit(self):
        product = TextProduct.objects.first()
        results = self.run_competing([self.reader.pk, self.reader.pk], "text", product.pk)
        self.assertEqual(sum(created for _, created in results), 1)
        self.assertEqual(TextProductOrder.objects.count(), 1)
        wallet = CryptoWallet.objects.get(user=self.reader, currency="OSP")
        self.assertEqual(wallet.balance_micros, 1_000_000_000-int(product.price*1_000_000))

    def test_two_buyers_cannot_buy_the_same_last_copy(self):
        other = CustomUser.objects.create_user("second@demo.example", "second_reader", "DemoPass928!")
        initialize_balance(other)
        product = Artwork.objects.first()
        Artwork.objects.filter(pk=product.pk).update(available_copies=1)
        results = self.run_competing([self.reader.pk, other.pk], "art", product.pk)
        self.assertEqual(sum(result is not None for result in results), 1)
        self.assertEqual(ArtworkOrder.objects.count(), 1)
        product.refresh_from_db()
        self.assertEqual(product.available_copies, 0)
        wallets = CryptoWallet.objects.filter(user_id__in=[self.reader.pk, other.pk], currency="OSP")
        self.assertEqual(sum(w.balance_micros for w in wallets), 2_000_000_000-int(product.price*1_000_000))
