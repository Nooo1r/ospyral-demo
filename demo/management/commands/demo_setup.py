from decimal import Decimal

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction

from demo.art import illustration, prepare_preview
from demo.services import ACCOUNTS, DEMO_PASSWORD, PLATFORM_EMAIL, initialize_balance
from users.models import Artwork, ArtworkImage, Currency, CustomUser, TextProduct, CreationTemplateBalance, VIPPlan


TEXTS = [
    ("Архитектура творческой привычки", "discipline", "35.00",
     "Как превратить случайное вдохновение в устойчивую практику — без гонки за продуктивностью.",
     "Творчество начинается с внимания\n\nВыделите пятнадцать минут, в которые вы ничего не обязаны создавать. Посмотрите на свет, запишите вопрос, зарисуйте предмет. Цель — заметить то, мимо чего обычно проходите.\n\nМаленький ритуал\n\nВыберите одно место и одно время. Уберите лишние вкладки. Подготовьте материалы заранее. Повторяемость освобождает внимание для самой работы.\n\nОт наблюдения к работе\n\nСоберите три наблюдения и попробуйте найти между ними связь. Сделайте небольшой законченный фрагмент: абзац, рисунок, звуковой эскиз. Завершение маленькой задачи полезнее бесконечного планирования большого проекта.\n\nРефлексия\n\nРаз в неделю задавайте себе два вопроса: что мне было интересно и что я хочу попробовать дальше? Пусть ответы определяют следующий шаг."),
    ("Город, который умеет слушать", "essays", "20.00",
     "Небольшое эссе о прогулках, тишине и историях, спрятанных в повседневных маршрутах.",
     "На рассвете город звучит иначе. Улица, которая днём спорит с автобусами, теперь разговаривает с ветром. Я иду без наушников и замечаю, что знакомые дома не одинаково отвечают на шаги.\n\nУ старой булочной пахнет тёплым тестом. В окне напротив человек поливает растение. Эти маленькие события не попадают в путеводители, но именно они делают место своим.\n\nМы привыкли измерять путь временем. Сегодня я измеряю его встречами: с полосой света на стене, с шелестом дерева, с вопросом, который давно откладывал.\n\nВ конце прогулки я записываю три детали. Так возникает личная карта города — карта внимания, которую невозможно купить готовой."),
    ("Композиция: ритм и пауза", "work_analysis", "50.00",
     "Практическое введение в визуальный ритм на примере простых форм и свободного пространства.",
     "Ритм появляется там, где есть повторение. Нарисуйте пять одинаковых кругов: взгляд начнёт двигаться от одного к другому. Измените размер одного круга — появится акцент.\n\nПауза — это пространство между элементами. Она помогает заметить связь, а не только сами объекты. Попробуйте увеличить один промежуток вдвое и сравните ощущение движения.\n\nУпражнение\n\nСделайте три композиции из семи прямоугольников. В первой используйте равные интервалы, во второй — постепенно растущие, в третьей — один неожиданный разрыв. Сохраните одинаковые размеры холста и цвета.\n\nСравните результаты\n\nГде взгляд останавливается? Что кажется спокойным, а что напряжённым? Запишите наблюдения до того, как начнёте улучшать рисунки. Здесь нет единственного правильного ответа: важна способность осознанно выбирать выразительные средства."),
]
ARTS = [
    ("Орбиты тишины", "Ритм света и тонких линий в фиолетовом пространстве.", "80.00"),
    ("Золотой час", "Тёплая геометрия воображаемого заката.", "65.00"),
    ("Прилив", "Исследование повторения, глубины и холодного света.", "45.00"),
    ("Сад созвездий", "Мягкие траектории между далёкими точками.", "95.00"),
]


class Command(BaseCommand):
    help = "Create the isolated demo database and fictional sample content (safe to repeat)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Erase ALL local demo database records first.")
        parser.add_argument("--yes", action="store_true", help="Confirm erasing the local demo records.")

    def handle(self, *args, **options):
        if not getattr(settings, "DEMO_MODE", False):
            raise CommandError("This command requires the isolated demo settings.")
        if options["reset"] and not options["yes"]:
            raise CommandError("Reset erases all local demo accounts, works and purchases. Add --yes to confirm.")
        call_command("migrate", interactive=False, verbosity=0)
        if options["reset"]:
            call_command("flush", interactive=False, verbosity=0)
        with transaction.atomic():
            self.seed()
        self.stdout.write(self.style.SUCCESS("Ospyral demo is ready. Open http://127.0.0.1:8000/"))
        for account in ACCOUNTS.values():
            self.stdout.write(f"{account['email']} / {DEMO_PASSWORD}")

    def seed(self):
        platform, created = CustomUser.objects.get_or_create(
            email=PLATFORM_EMAIL, defaults={"username": "demo_platform", "is_email_verified": True}
        )
        if created:
            platform.set_unusable_password()
            platform.save(update_fields=["password"])
        for account in ACCOUNTS.values():
            user, created = CustomUser.objects.get_or_create(
                email=account["email"],
                defaults={"username": account["username"], "is_email_verified": True},
            )
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save(update_fields=["password"])
                user.profile.display_name = account["name"]
                user.profile.bio = account["bio"]
                user.profile.save(update_fields=["display_name", "bio"])
            initialize_balance(user)
            CreationTemplateBalance.objects.filter(user=user, balance=1).update(balance=20)
        author = CustomUser.objects.get(email=ACCOUNTS["creator"]["email"])
        for title, category, price, description, content in TEXTS:
            if not TextProduct.objects.filter(owner=author, title=title).exists():
                product = TextProduct(owner=author, title=title, description=description,
                                      category=category, price=Decimal(price), currency=Currency.OSP,
                                      pages=1)
                product.encrypted_content = product.encrypt_content(content)
                product.save()
                product.mark_approved()
        for index, (title, description, price) in enumerate(ARTS):
            if not Artwork.objects.filter(owner=author, title=title).exists():
                product = Artwork.objects.create(
                    owner=author, title=title, description=description, price=Decimal(price),
                    currency=Currency.OSP, category="digital", available_copies=25,
                    original_image=illustration(index),
                )
                product.mark_approved()
                prepare_preview(product)
        for product in Artwork.objects.filter(owner=author):
            ArtworkImage.objects.get_or_create(artwork=product, order=0, defaults={
                "image": product.original_image.name, "censored_image": product.preview_image.name,
            })
        for level, price in (("GOLD", 100), ("STAR", 250), ("GALAXY", 500)):
            VIPPlan.objects.get_or_create(code=f"demo-{level.lower()}", defaults={
                "title": f"{level.title()} VIP", "level": level, "price_osp_micros": price*1_000_000,
                "duration_days": 30,
            })
