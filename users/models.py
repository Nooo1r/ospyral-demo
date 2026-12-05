from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.core.files.base import ContentFile
from django.conf import settings
from django.templatetags.static import static
from cryptography.fernet import Fernet
from django.utils import timezone
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from PIL import Image, ImageFilter
import io, base64, hashlib, os, secrets, json
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db.models import Q

from django.utils.translation import gettext_lazy as _

from django.db import IntegrityError

from django.contrib.auth.hashers import make_password, check_password

import uuid
from django.db.models.signals import post_save

from django.dispatch import receiver
from django.core.validators import RegexValidator
from datetime import timedelta

HEX_66 = RegexValidator(r'^0x[a-fA-F0-9]{64}$', _('Ожидается 0x + 64 hex-символа.'))

class PasswordResetSession(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", _("Ожидает подтверждения")
        USED = "USED", _("Использована")
        EXPIRED = "EXPIRED", _("Просрочена")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="password_reset_sessions",
    )

    token = models.CharField(max_length=64, db_index=True)

    email_code_hash = models.CharField(max_length=64, blank=True, default="")
    tg_code_hash    = models.CharField(max_length=64, blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )

    device_id = models.CharField(max_length=128, blank=True, default="", db_index=True)

    def is_expired(self):
        return timezone.now() > self.expires_at

    def is_locked(self):
        return bool(self.locked_until and timezone.now() < self.locked_until)

    def __str__(self):
        return f"pwd_reset {self.user_id} {self.status} {self.token}"


class RecoveryPhrase(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="recovery_phrase",
    )

    phrase_hash = models.CharField(max_length=256)

    phrase_encrypted = models.TextField()

    auth_key_hash = models.CharField(max_length=256)

    kdf_salt = models.CharField(max_length=64)  # base64
    kdf_iters = models.PositiveIntegerField(default=200_000)

    created_at = models.DateTimeField(auto_now_add=True)
    rotated_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"RecoveryPhrase({self.user_id})"

    @staticmethod
    def normalize_phrase(words: str) -> str:
        s = (words or "").strip().lower()
        s = " ".join(s.split())
        return s

    @staticmethod
    def _derive_fernet_key(auth_key: str, salt_b64: str, iters: int) -> bytes:
        salt = base64.b64decode(salt_b64.encode("ascii"))
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            (auth_key or "").encode("utf-8"),
            salt,
            int(iters),
            dklen=32,
        )
        return base64.urlsafe_b64encode(dk)

    @classmethod
    def create_new(cls, user, words: str, auth_key: str, *, iters: int = 200_000):

        norm = cls.normalize_phrase(words)

        salt = os.urandom(16)
        salt_b64 = base64.b64encode(salt).decode("ascii")

        fkey = cls._derive_fernet_key(auth_key, salt_b64, iters)
        f = Fernet(fkey)
        enc = f.encrypt(norm.encode("utf-8")).decode("utf-8")

        obj = cls(
            user=user,
            phrase_hash=make_password(norm),
            phrase_encrypted=enc,
            auth_key_hash=make_password(auth_key),
            kdf_salt=salt_b64,
            kdf_iters=iters,
        )
        obj.save()
        return obj

    def check_phrase(self, words: str) -> bool:
        norm = self.normalize_phrase(words)
        return check_password(norm, self.phrase_hash)

    def check_auth_key(self, auth_key: str) -> bool:
        return check_password(auth_key, self.auth_key_hash)

    def decrypt_phrase(self, auth_key: str) -> str:
        if not self.check_auth_key(auth_key):
            raise ValueError("bad_auth_key")
        fkey = self._derive_fernet_key(auth_key, self.kdf_salt, self.kdf_iters)
        f = Fernet(fkey)
        return f.decrypt(self.phrase_encrypted.encode("utf-8")).decode("utf-8")


class RecoveryPhraseAccessSession(models.Model):
    class Purpose(models.TextChoices):
        SHOW = "SHOW", _("Показ слов")
        ROTATE = "ROTATE", _("Пересоздание слов")
        RESET = "RESET", _("Сброс пароля по словам")

    class Status(models.TextChoices):
        PENDING = "PENDING", _("Ожидает подтверждения")
        VERIFIED = "VERIFIED", _("Подтверждена")
        USED = "USED", _("Использована")
        EXPIRED = "EXPIRED", _("Просрочена")
        CANCELED = "CANCELED", _("Отменена")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="recovery_access_sessions",
    )

    token = models.CharField(max_length=64, unique=True, db_index=True)

    purpose = models.CharField(
        max_length=16,
        choices=Purpose.choices,
        db_index=True,
    )

    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)

    attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    device_id = models.CharField(max_length=128, blank=True, default="", db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=1000, blank=True, default="")

    verified_at = models.DateTimeField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "purpose", "status", "expires_at"]),
        ]

    def is_expired(self):
        return timezone.now() > self.expires_at

    def is_locked(self):
        return bool(self.locked_until and timezone.now() < self.locked_until)

    def __str__(self):
        return f"recovery_access user={self.user_id} purpose={self.purpose} status={self.status}"


class EmailVerification(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="email_verifications",
    )
    salt = models.CharField(max_length=32, default="", blank=True)
    code_hash = models.CharField(max_length=64, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    @staticmethod
    def hash_code(salt: str, code: str) -> str:
        payload = f"{salt}:{(code or '').strip()}".encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    @classmethod
    def issue_for_user(cls, user, *, ttl_minutes: int = 30):
        code = f"{secrets.randbelow(1_000_000):06d}"
        salt = secrets.token_hex(16)
        obj = cls.objects.create(
            user=user,
            salt=salt,
            code_hash=cls.hash_code(salt, code),
            expires_at=timezone.now() + timedelta(minutes=ttl_minutes),
        )
        return obj, code

    def check_code(self, code: str) -> bool:
        expected = self.hash_code(self.salt, code)
        return secrets.compare_digest(self.code_hash, expected)

    def is_expired(self):
        return timezone.now() > self.expires_at

    def __str__(self):
        return f"EmailVerification(user={self.user_id}, expires_at={self.expires_at.isoformat()})"


class AccountDeletionCode(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="account_deletion_codes",
    )
    salt = models.CharField(max_length=32, default="", blank=True)
    code_hash = models.CharField(max_length=64, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    used = models.BooleanField(default=False)

    @staticmethod
    def hash_code(salt: str, code: str) -> str:
        payload = f"{salt}:{(code or '').strip()}".encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    @classmethod
    def issue_for_user(cls, user, *, ttl_minutes: int = 30):
        code = f"{secrets.randbelow(1_000_000):06d}"
        salt = secrets.token_hex(16)
        obj = cls.objects.create(
            user=user,
            salt=salt,
            code_hash=cls.hash_code(salt, code),
            expires_at=timezone.now() + timedelta(minutes=ttl_minutes),
            used=False,
        )
        return obj, code

    def check_code(self, code: str) -> bool:
        expected = self.hash_code(self.salt, code)
        return secrets.compare_digest(self.code_hash, expected)

    def is_expired(self):
        return timezone.now() > self.expires_at

    def __str__(self):
        return f"AccountDeletionCode(user={self.user_id}, used={self.used}, expires_at={self.expires_at.isoformat()})"

    class Meta:
        indexes = [
            models.Index(fields=["user", "used", "expires_at"]),
        ]


class CustomUserManager(BaseUserManager):
    def create_user(self, email, username, password=None, **extra_fields):
        if not email:
            raise ValueError(_("Email обязателен"))
        if not username:
            raise ValueError(_("Username обязателен"))
        email = self.normalize_email(email)
        user = self.model(email=email, username=username, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, username, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(email, username, password, **extra_fields)

class CustomUser(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    username = models.CharField(max_length=150, unique=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    profile_image = models.ImageField(upload_to='profile_images/', null=True, blank=True)


    is_email_verified = models.BooleanField(
        default=False,
        help_text=_("True после успешного ввода кода из письма")
    )
    objects = CustomUserManager()


    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    @property
    def profile_image_url(self):
        if self.profile_image:
            return self.profile_image.url
        return static('images/spyral.svg')
    
    def full_name(self) -> str:
        prof = getattr(self, "profile", None)
        if prof and prof.display_name:
            return prof.display_name.strip()
        return self.username

    def get_full_name(self) -> str:
        return self.full_name()

    def get_display_name(self) -> str:
        return self.full_name()

    def get_short_name(self) -> str:
        return self.full_name()

    def __str__(self):
        return self.email

    is_banned = models.BooleanField(
        default=False,
        help_text=_("Отметка для полной блокировки пользователя")
    )
    ban_reason = models.CharField(
        max_length=200,
        blank=True,
        help_text=_("Причина блокировки")
    )
    ban_until = models.DateTimeField(
        null=True, blank=True,
        help_text=_("Дата окончания бана (пусто — навсегда)")
    )

    is_under_report_review = models.BooleanField(
        default=False,
        db_index=True,
        help_text=_("Аккаунт находится под проверкой из-за большого числа репортов"),
    )
    report_review_started_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text=_("Когда аккаунт был помечен как under review"),
    )

    def is_active_user(self):
        if self.is_banned:
            if self.ban_until and timezone.now() >= self.ban_until:
                self.is_banned = False
                self.ban_reason = ''
                self.ban_until = None
                self.save(update_fields=['is_banned','ban_reason','ban_until'])
            else:
                return False
        return self.is_active


class BannedFingerprint(models.Model):

    ip_hash = models.CharField(max_length=64, blank=True, db_index=True)
    ua_hash = models.CharField(max_length=64, blank=True, db_index=True)
    device_id = models.CharField(max_length=128, blank=True, db_index=True)
    reason = models.CharField(max_length=200, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def active(self):
        return not self.expires_at or self.expires_at > timezone.now()


def _device_guard_enabled() -> bool:

    if hasattr(settings, "DEVICE_GUARD_ENABLED"):
        return bool(getattr(settings, "DEVICE_GUARD_ENABLED"))
    return not bool(getattr(settings, "DEBUG", False))


class TelegramLinkToken(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tg_link_tokens",
    )
    token = models.CharField(max_length=64, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    used = models.BooleanField(default=False, db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "used", "expires_at"]),
        ]

    def is_expired(self):
        return timezone.now() > self.expires_at

    def __str__(self):
        return f"tg_link_token user={self.user_id} used={self.used}"


class UserTOTP(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="totp")
    secret = models.CharField(max_length=64)
    enabled = models.BooleanField(default=False)
    enabled_at = models.DateTimeField(null=True, blank=True)
    last_used_step = models.BigIntegerField(default=0)



class SecurityEvent(models.Model):
    class Type(models.TextChoices):
        LOGIN_OK = "LOGIN_OK", _("Login OK")
        LOGIN_FAIL = "LOGIN_FAIL", _("Login Fail")
        PASSWORD_CHANGED = "PASSWORD_CHANGED", _("Password Changed")
        TG_LINKED = "TG_LINKED", _("Telegram Linked")
        TG_UNLINKED = "TG_UNLINKED", _("Telegram Unlinked")
        EMAIL_CHANGE_REQUEST = "EMAIL_CHANGE_REQUEST", _("Email Change Requested")
        EMAIL_CHANGED = "EMAIL_CHANGED", _("Email Changed")
        TOTP_ENABLED = "TOTP_ENABLED", _("TOTP Enabled")
        TOTP_DISABLED = "TOTP_DISABLED", _("TOTP Disabled")
        SESSION_REVOKED = "SESSION_REVOKED", _("Session Revoked")
        
        RECOVERY_PHRASE_CREATED = "RECOVERY_PHRASE_CREATED", _("Recovery Phrase Created")
        RECOVERY_PHRASE_VIEW_STARTED = "RECOVERY_PHRASE_VIEW_STARTED", _("Recovery Phrase View Started")
        RECOVERY_PHRASE_VIEW_SUCCESS = "RECOVERY_PHRASE_VIEW_SUCCESS", _("Recovery Phrase View Success")
        RECOVERY_PHRASE_VIEW_FAIL = "RECOVERY_PHRASE_VIEW_FAIL", _("Recovery Phrase View Fail")
        RECOVERY_PHRASE_ROTATED = "RECOVERY_PHRASE_ROTATED", _("Recovery Phrase Rotated")
        RECOVERY_RESET_STARTED = "RECOVERY_RESET_STARTED", _("Recovery Reset Started")
        RECOVERY_RESET_SUCCESS = "RECOVERY_RESET_SUCCESS", _("Recovery Reset Success")
        RECOVERY_RESET_FAIL = "RECOVERY_RESET_FAIL", _("Recovery Reset Fail")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="security_events")
    event_type = models.CharField(max_length=64, choices=Type.choices)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True, default="")
    meta = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

class UserSession(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="user_sessions")
    session_key = models.CharField(max_length=40, unique=True, db_index=True)
    device_id = models.CharField(max_length=128, blank=True, default="", db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "revoked_at", "last_seen"]),
        ]

    def is_active(self):
        return self.revoked_at is None


class EmailChangeRequest(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="email_change_requests",
    )
    new_email = models.EmailField(db_index=True)

    salt = models.CharField(max_length=32, default="", blank=True)
    code_hash = models.CharField(max_length=64)

    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)
    used_at = models.DateTimeField(null=True, blank=True)

    def is_expired(self):
        return timezone.now() > self.expires_at

    class Meta:
        indexes = [
            models.Index(fields=["user", "used", "expires_at"]),
        ]


class TelegramApprovalRequest(models.Model):
    class Purpose(models.TextChoices):
        EMAIL_CHANGE = "EMAIL_CHANGE", _("Email Change")
        TG_UNLINK = "TG_UNLINK", _("Telegram Unlink")
        PASSWORD_CHANGE = "PASSWORD_CHANGE", _("Password Change")
        WITHDRAW_CONFIRM = "WITHDRAW_CONFIRM", _("Withdraw Confirm")

    class Status(models.TextChoices):
        PENDING = "PENDING", _("Pending")
        APPROVED = "APPROVED", _("Approved")
        DECLINED = "DECLINED", _("Declined")
        EXPIRED = "EXPIRED", _("Expired")
        CANCELED = "CANCELED", _("Canceled")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="telegram_approvals",
    )

    purpose = models.CharField(max_length=32, choices=Purpose.choices, db_index=True)
    token = models.CharField(max_length=64, unique=True, db_index=True)

    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)

    approved_at = models.DateTimeField(null=True, blank=True)
    declined_at = models.DateTimeField(null=True, blank=True)

    telegram_chat_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    telegram_message_id = models.BigIntegerField(null=True, blank=True)

    email_change_request = models.OneToOneField(
        "EmailChangeRequest",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="telegram_approval",
    )

    meta = models.JSONField(default=dict, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "purpose", "status", "expires_at"]),
        ]

    def is_expired(self):
        return timezone.now() > self.expires_at

    def __str__(self):
        return f"tg_approval user={self.user_id} purpose={self.purpose} status={self.status}"


class DeviceAccount(models.Model):

    device_id = models.CharField(max_length=128, db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="device_links",
    )
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("device_id", "user")

    def __str__(self):
        return f"{self.device_id} -> {self.user_id}"

    @classmethod
    def accounts_count(cls, device_id: str) -> int:
        if not _device_guard_enabled():
            return 0
        if not device_id:
            return 0
        return (
            cls.objects.filter(device_id=device_id)
            .values("user_id")
            .distinct()
            .count()
        )

    @classmethod
    def have_common_device(cls, u1, u2) -> bool:
        if not _device_guard_enabled():
            return False
        if not u1 or not u2 or u1.id == u2.id:
            return False
        dev_ids = list(
            cls.objects.filter(user=u1)
            .values_list("device_id", flat=True)
        )
        if not dev_ids:
            return False
        return cls.objects.filter(user=u2, device_id__in=dev_ids).exists()

class PartnerBotStartToken(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="partner_bot_start_tokens",
    )
    token = models.CharField(max_length=64, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)

    issued_for_chat_id = models.BigIntegerField(
        null=True,
        blank=True,
        help_text=_("Telegram chat_id, который уже привязан к профилю на момент выдачи токена"),
    )

    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["user", "expires_at"]),
            models.Index(fields=["issued_for_chat_id", "expires_at"]),
        ]

    def is_expired(self):
        return timezone.now() > self.expires_at

    @property
    def is_used(self):
        return self.used_at is not None

    def __str__(self):
        return f"partner_bot_start user={self.user_id} used={self.is_used}"


class PartnerApplication(models.Model):
    class Category(models.TextChoices):
        INTEGRATION = "INTEGRATION", "Интеграция"
        PROMO = "PROMO", "Реклама / промо"
        COLLAB = "COLLAB", "Коллаборация"
        INVESTOR = "INVESTOR", "Инвестор / бизнес"
        EDUCATION = "EDUCATION", "Автор / образование"
        OTHER = "OTHER", "Другое"

    class Status(models.TextChoices):
        NEW = "NEW", "Новая"
        IN_REVIEW = "IN_REVIEW", "На рассмотрении"
        WAITING_REPLY = "WAITING_REPLY", "Ожидает ответа"
        APPROVED = "APPROVED", "Одобрена"
        DECLINED = "DECLINED", "Отклонена"
        SPAM = "SPAM", "Спам"
        DONE = "DONE", "Завершена"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="partner_applications",
    )

    telegram_chat_id = models.BigIntegerField(db_index=True)
    telegram_username = models.CharField(max_length=64, blank=True, default="")

    email_snapshot = models.EmailField()
    display_name_snapshot = models.CharField(max_length=150, blank=True, default="")

    category = models.CharField(max_length=32, choices=Category.choices, db_index=True)
    company_name = models.CharField(max_length=200, blank=True, default="")
    website = models.URLField(blank=True, default="")
    proposal_text = models.TextField()
    expected_result = models.TextField()

    proposal_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
        db_index=True,
    )

    source = models.CharField(
        max_length=32,
        default="telegram_partners_bot",
        db_index=True,
    )

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    admin_chat_id = models.BigIntegerField(null=True, blank=True)
    admin_message_id = models.BigIntegerField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "status", "created_at"]),
            models.Index(fields=["telegram_chat_id", "created_at"]),
        ]
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        normalized = " ".join((self.proposal_text or "").strip().lower().split())
        self.proposal_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"PartnerApplication#{self.pk} user={self.user_id} status={self.status}"


class SupportBotStartToken(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="support_bot_start_tokens",
    )
    token = models.CharField(max_length=64, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)

    issued_for_chat_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=1000, blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["user", "used_at", "expires_at"]),
        ]

    def is_expired(self):
        return timezone.now() > self.expires_at


class SupportTicket(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", _("Open")
        IN_PROGRESS = "IN_PROGRESS", _("In Progress")
        WAITING_USER = "WAITING_USER", _("Waiting User")
        CLOSED = "CLOSED", _("Closed")


    class Priority(models.TextChoices):
        LOW = "LOW", _("Low")
        NORMAL = "NORMAL", _("Normal")
        HIGH = "HIGH", _("High")


    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="support_tickets",
    )
    profile = models.ForeignKey(
        "Profile",
        on_delete=models.CASCADE,
        related_name="support_tickets",
    )

    public_id = models.CharField(max_length=20, unique=True, db_index=True)

    subject = models.CharField(max_length=200)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)

    telegram_chat_id = models.BigIntegerField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "status", "created_at"]),
            models.Index(fields=["telegram_chat_id", "status"]),
        ]

    def __str__(self):
        return f"{self.public_id} {self.user_id} {self.status}"


class SupportTicketMessage(models.Model):
    class AuthorType(models.TextChoices):
        USER = "USER", _("User")
        STAFF = "STAFF", _("Staff")
        SYSTEM = "SYSTEM", _("System")


    ticket = models.ForeignKey(
        SupportTicket,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    author_type = models.CharField(max_length=10, choices=AuthorType.choices, db_index=True)
    author_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="support_ticket_messages",
    )

    text = models.TextField()
    telegram_message_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["ticket", "created_at"]),
        ]



class BanRecord(models.Model):

    user       = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ban_records")
    action     = models.CharField(max_length=16, choices=(("BAN","BAN"),("UNBAN","UNBAN")))
    reason     = models.CharField(max_length=255, blank=True)
    until      = models.DateTimeField(null=True, blank=True)
    moderator  = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="moderated_bans")
    created_at = models.DateTimeField(auto_now_add=True)

HEX_COLOR_VALIDATOR = RegexValidator(
    regex=r'^#[0-9A-Fa-f]{6}$',
    message=_('Цвет должен быть в формате #RRGGBB')
)

class Profile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )

    bio = models.CharField(
        max_length=150,
        blank=True,
        default="",
        verbose_name=_("Описание профиля"),
    )

    display_name = models.CharField(
        max_length=150,
        blank=True,
        default="",
        verbose_name=_("Отображаемое имя"),
        help_text=_("Необязательно. Если пусто — используется username."),
    )

    bg_color = models.CharField(
        max_length=7,
        validators=[HEX_COLOR_VALIDATOR],
        blank=True,
        default="#3498db",
        help_text=_("Цвет фона профиля/ленты (#RRGGBB)"),
    )

    active_background = models.ForeignKey(
        "ProfileBackgroundTheme",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="active_on_profiles",
        help_text=_("Активная фоновая тема профиля нового типа"),
    )

    active_theme = models.ForeignKey(
        "ProfileTheme",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="profiles_using_theme",
    )

    popularity = models.PositiveIntegerField(default=0)
    elements_balance = models.PositiveIntegerField(default=0)

    show_nsfw = models.BooleanField(
        default=False,
        help_text="Показывать ли NSFW-контент пользователю",
    )
    nsfw_age_confirmed = models.BooleanField(
        default=False,
        help_text="Пользователь подтвердил, что ему 18+",
    )
    nsfw_confirmed_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Когда пользователь впервые подтвердил возраст 18+",
    )

    telegram_chat_id = models.BigIntegerField(
        unique=True,
        null=True,
        blank=True,
        help_text="chat_id привязанного Telegram",
    )
    telegram_username = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text="username в Telegram (опционально)",
    )
    telegram_verified_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Когда Telegram был подтверждён",
    )

    deletion_requested_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Когда пользователь запросил удаление аккаунта",
    )
    deletion_scheduled_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Когда планируется финальное удаление",
    )

    deletion_confirmed_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Когда пользователь подтвердил удаление аккаунта",
    )

    class Meta:
        indexes = [
            models.Index(fields=["popularity"]),
            models.Index(fields=["show_nsfw"]),
        ]

    def get_effective_background(self):

        bg = self.active_background
        if not bg or not bg.is_active:
            return None
        return bg

    def has_background_unlocked(self, background) -> bool:
        if not background:
            return False
        return self.user.unlocked_profile_backgrounds.filter(background=background).exists()

    def __str__(self):
        return self.display_name.strip() or self.user.username


class VIPPlan(models.Model):
    class Level(models.TextChoices):
        GOLD   = "GOLD",   "Gold VIP"
        STAR   = "STAR",   "Star VIP"
        GALAXY = "GALAXY", "Galaxy VIP"

    code = models.CharField(max_length=50, unique=True)
    title = models.CharField(max_length=100)
    price_osp_micros = models.BigIntegerField()

    duration_days = models.PositiveIntegerField(default=30)
    is_active = models.BooleanField(default=True)

    level = models.CharField(
        max_length=20,
        choices=[('GOLD', 'Gold'), ('STAR', 'Star'), ('GALAXY', 'Galaxy')],
        default='GOLD'
    )

    popularity_boost = models.IntegerField(default=0)
    daily_quota = models.PositiveIntegerField(default=0)       
    min_interval_days = models.PositiveIntegerField(default=0) 

    def __str__(self):
        return f"{self.title} — {self.price_osp_micros/1_000_000:.6f} OSP"



class GiftRarity(models.TextChoices):
    COMMON  = "COMMON",  "Обычный"
    BRONZE  = "BRONZE",  "Бронзовый"
    SILVER  = "SILVER",  "Серебряный"
    GOLD    = "GOLD",    "Золотой"
    STAR    = "STAR",    "Звёздный"
    GALAXY  = "GALAXY",  "Галактический"

class GiftKind(models.TextChoices):
    BOOK   = "BOOK",   "Книга"
    PEN    = "PEN",    "Ручка"
    SCROLL = "SCROLL", "Свиток"
    STAR   = "STAR",   "Звезда"
    OTHER  = "OTHER",  "Другое"

GIFT_UPGRADE_CHAIN = {
    GiftRarity.COMMON:  GiftRarity.BRONZE,
    GiftRarity.BRONZE:  GiftRarity.SILVER,
    GiftRarity.SILVER:  GiftRarity.GOLD,
    GiftRarity.GOLD:    GiftRarity.STAR,
    GiftRarity.STAR:    GiftRarity.GALAXY,
}


class GiftTokenBalance(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="gift_token_balances",
    )
    rarity = models.CharField(max_length=16, choices=GiftRarity.choices)
    amount = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "rarity"],
                name="uniq_gift_token_balance_user_rarity",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "rarity"]),
        ]


class GiftTemplate(models.Model):

    slug = models.SlugField(
        max_length=50,
        unique=True,
        help_text="Уникальный ключ подарка, напр. 'book_common'",
    )
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)

    rarity = models.CharField(
        max_length=16,
        choices=GiftRarity.choices,
        help_text="Редкость подарка (Common / Bronze / ...)",
    )
    kind = models.CharField(
        max_length=20,
        choices=GiftKind.choices,
        default=GiftKind.OTHER,
        help_text="Тип/вид подарка (книга, ручка и т.п.)",
    )

    icon = models.CharField(
        max_length=255,
        blank=True,
        help_text="Мелкая иконка, путь к SVG/PNG в static, напр. 'images/gifts/book_common.svg'",
    )
    splash_image = models.CharField(
        max_length=255,
        blank=True,
        help_text="Большая заставка при показе подарка, путь в static",
    )
    lottie_json = models.CharField(
        max_length=255,
        blank=True,
        help_text="Путь к Lottie JSON в static, напр. 'lottie/gifts/book_common.json'",
    )

    model_3d = models.CharField(
        max_length=255,
        blank=True,
        help_text="Путь к .glb/.gltf в static, напр. 'models/gifts/cheese_common.glb'",
    )

    reward_popularity = models.IntegerField(
        default=0,
        help_text="Сколько популярности выдать получателю",
    )
    reward_elements = models.PositiveIntegerField(
        default=0,
        help_text="Сколько элементов выдать получателю",
    )
    reward_templates = models.PositiveIntegerField(
        default=0,
        help_text="Сколько 'шаблонов создания' (CreationTemplateBalance) выдать",
    )
    reward_osp_micros = models.BigIntegerField(
        default=0,
        help_text="Сколько OSP в микро-юнитах выдать (1 OSP = 1e6 или 1e18 микров в зависимости от настроек)",
    )
    reward_vip_level = models.CharField(
        max_length=20,
        choices=VIPPlan.Level.choices,
        blank=True,
        help_text="Какой уровень VIP выдать ('STAR', 'GALAXY' и т.п.)",
    )
    reward_vip_days = models.PositiveIntegerField(
        default=0,
        help_text="На сколько дней выдать VIP",
    )

    is_active = models.BooleanField(
        default=True,
        help_text="Если выключено — подарок не появляется в интерфейсе, но история не ломается",
    )

    class Meta:
        ordering = ["rarity", "title"]

    def __str__(self):
        return f"{self.title} ({self.get_rarity_display()})"

    def icon_url(self):
        if self.icon:
            return static(self.icon)
        return ""

    def splash_url(self):
        if self.splash_image:
            return static(self.splash_image)
        return ""

    def model_3d_url(self):

        return static(self.model_3d) if self.model_3d else ""


class GiftInventoryItem(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="gift_inventory",
    )
    template = models.ForeignKey(
        GiftTemplate,
        on_delete=models.PROTECT,
        related_name="inventory_items",
    )
    amount = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "template"],
                name="uniq_gift_inventory_user_template",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "template"]),
        ]
        verbose_name = "Подарок в инвентаре"
        verbose_name_plural = "Подарки в инвентаре"



class Currency(models.TextChoices):
    USDT = "USDT", "USDT (Jetton on TON)"
    OSP  = "OSP",  "Ospyral Coin"
    TON  = "TON",  "TON"

TON_DECIMALS = 9

USDT_DECIMALS = int(getattr(settings, "TON_USDT_DECIMALS", 6))

OSP_DECIMALS = 6

CURRENCY_DECIMALS = {
    Currency.TON: TON_DECIMALS,
    Currency.USDT: USDT_DECIMALS,
    Currency.OSP: OSP_DECIMALS,
}

def to_minor_units(amount: Decimal, currency: str) -> int:
    d = CURRENCY_DECIMALS[currency]
    return int((amount * (Decimal(10) ** d)).to_integral_value())

def from_minor_units(amount_units: int, currency: str) -> Decimal:
    d = CURRENCY_DECIMALS[currency]
    return (Decimal(amount_units) / (Decimal(10) ** d))



def generate_wallet_address():
    return uuid.uuid4().hex


@receiver(post_save, sender=CustomUser)
def create_user_profile_and_wallet(sender, instance, created, **kwargs):
    if created:
        Profile.objects.get_or_create(user=instance)

        for currency, prefix in (
            (Currency.OSP, "osp"),
            (Currency.TON, "ton"),
            (Currency.USDT, "usdt"),
        ):
            CryptoWallet.objects.get_or_create(
                user=instance,
                currency=currency,
                defaults={
                    "address": f"{prefix}:{generate_wallet_address()}",
                    "chain_id": 0,
                    "balance": Decimal("0"),
                    "balance_micros": 0,
                },
            )

        CreationTemplateBalance.objects.get_or_create(
            user=instance,
            defaults={"balance": 1}
        )



class CryptoWallet(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='crypto_wallets')
    currency = models.CharField(max_length=4, choices=Currency.choices)
    address = models.CharField(max_length=128, unique=True)
    balance = models.DecimalField(max_digits=30, decimal_places=18, default=0)
    balance_micros = models.BigIntegerField(default=0)
    last_scanned_block = models.BigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    chain_id = models.IntegerField(default=getattr(settings, "CHAIN_ID", 56))

    class Meta:
        unique_together = ("user", "currency")
        constraints = [
            models.CheckConstraint(condition=~Q(address=""), name="crypto_wallet_address_not_empty"),
            models.CheckConstraint(condition=Q(balance_micros__gte=0), name="crypto_wallet_balance_micros_gte_0"),
        ]

    def sync_decimal_balance(self, *, save: bool = False):
        self.balance = from_minor_units(int(self.balance_micros), self.currency)
        if save:
            self.save(update_fields=["balance"])

    @property
    def balance_display(self) -> Decimal:
        return from_minor_units(int(self.balance_micros), self.currency)

    @property
    def available_minor(self) -> int:
        return int(self.balance_micros)

    @property
    def available_decimal(self) -> Decimal:
        return from_minor_units(int(self.balance_micros), self.currency)



class CryptoTransaction(models.Model):

    class TxType(models.TextChoices):
        DEPOSIT = "deposit", "Deposit"
        ESCROW = "escrow", "Escrow"
        RELEASE = "release", "Release"
        PURCHASE = "purchase", "Purchase"

        FEE_INCOME = "fee_income", "Fee income"
        VIP_INCOME = "vip_income", "VIP income"
        STORE_INCOME = "store_income", "Store income"
        SALE_INCOME = "sale_income", "Sale income"
        SALE_FEE_INCOME = "sale_fee_income", "Sale fee income"
        WITHDRAWAL = "withdrawal", "Withdrawal"

    wallet = models.ForeignKey(
        CryptoWallet,
        on_delete=models.CASCADE,
        related_name='txs'
    )
    tx_type = models.CharField(
        max_length=32,
        choices=TxType.choices
    )
    amount = models.DecimalField(max_digits=30, decimal_places=18)
    amount_micros = models.BigIntegerField(default=0)
    tx_hash = models.CharField(max_length=66, blank=True)
    reference = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["wallet", "created_at"]),
            models.Index(fields=["reference"]),
            models.Index(fields=["tx_hash"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["wallet", "reference"],
                condition=~Q(reference=""),
                name="uniq_crypto_tx_wallet_reference_nonempty",
            ),
            models.UniqueConstraint(
                fields=["wallet", "tx_hash"],
                condition=~Q(tx_hash=""),
                name="uniq_crypto_tx_wallet_txhash_nonempty",
            ),
        ]


class ExternalWalletLink(models.Model):
    class Provider(models.TextChoices):
        TON_CONNECT = "TON_CONNECT", "TON Connect"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="external_wallet_links",
    )
    currency = models.CharField(max_length=4, choices=Currency.choices)
    address = models.CharField(max_length=128, unique=True)
    network = models.CharField(max_length=32, blank=True, default="")
    provider = models.CharField(
        max_length=32,
        choices=Provider.choices,
        default=Provider.TON_CONNECT,
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "currency"],
                name="uniq_external_wallet_link_user_currency",
            ),
            models.CheckConstraint(
                condition=~Q(address=""),
                name="external_wallet_link_address_not_empty",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "currency"]),
            models.Index(fields=["currency", "verified_at"]),
        ]

    def __str__(self):
        return f"{self.user_id}:{self.currency}:{self.address}"


class UserProductCooldown(models.Model):
    user          = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='creation_cooldowns')
    until         = models.DateTimeField(db_index=True)
    reason        = models.CharField(max_length=64, blank=True, default='')
    last_triggered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['user', 'until'])]

    @classmethod
    def trigger(cls, user, reason: str = ''):
        now = timezone.now()
        until = now + timedelta(days=3)
        return cls.objects.create(user=user, until=until, reason=reason)

    @classmethod
    def get_state(cls, user):
        rec = cls.objects.filter(user=user).order_by('-until').first()
        if rec and rec.until > timezone.now():
            return True, rec.until
        return False, None

class News(models.Model):
    title = models.CharField(max_length=200)
    content = models.TextField()
    published_at = models.DateTimeField(default=timezone.now)
    is_published = models.BooleanField(default=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='news_authored'
    )

    class Meta:
        ordering = ['-published_at']

    def __str__(self):
        return f"{self.published_at:%Y-%m-%d} — {self.title}"

class CreationTemplateBalance(models.Model):

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="template_balance"
    )
    balance = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username}: {self.balance} шаблонов"

    @staticmethod
    def get_for_user(user):

        obj, created = CreationTemplateBalance.objects.get_or_create(
            user=user,
            defaults={"balance": 1}
        )
        return obj


class Visit(models.Model):
    visited = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='visits_received',
        null=False
    )
    visitor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='visits_made',
        null=False
    )
    ip_address = models.CharField(max_length=64, blank=True, null=True)
    visited_at = models.DateTimeField(auto_now_add=True)




class TextProduct(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    
    description = models.TextField(blank=True, null=True, help_text="Краткое описание продукции")
    CATEGORY_CHOICES = [
        ('Аналитика и Исследования', (
            ('geopolitics',          'Геополитика'),
            ('economy_finance',    'Экономика и финансы'),
            ('social_processes',   'Социальные процессы'),
            ('scientific_reviews',      'Научные обзоры'),
        )),
        ('Психология и Человеческое поведение', (
            ('behavioral_psychology',      'Поведенческая психология'),
            ('dark_psychology',    'Темная психология'),
            ('emotional_intelligence',          'Эмоциональный интеллект'),
            ('self_analysis_control',  'Самоанализ и самоконтроль'),
        )),
        ('Философия и Мировоззрение', (
            ('ethics_morality',         'Этика и мораль'),
            ('logic_rationality','Логика и рациональность'),
            ('ontology_thinking',  'Онтология, мышление'),
            ('modern_philosophy','Современная философия'),
        )),
        ('Бизнес и Стратегия', (
            ('entrepreneurship',            'Предпринимательство'),
            ('strategic_analysis',        'Стратегический анализ'),
            ('negotiations_influence',         'Переговоры и влияние'),
            ('marketing_positioning', 'Маркетинг и позиционирование'),
        )),
        ('Искусство и Культура', (
            ('art_history',    'История искусства'),
            ('music_literature',   'Музыка и литература'),
            ('cultural_studies',         'Культурология'),
            ('work_analysis',   'Анализ произведений'),
        )),
        ('Образование и Научпоп', (
            ('educational_texts',   'Обучающие тексты'),
            ('guides_handbooks',   'Справочники, гайды'),
            ('concepts_review',      'Разбор понятий'),
            ('methods_practice',  'Методики и практики'),
        )),
        ('Литературная авторская проза', (
            ('essays',                 'Эссе'),
            ('literary_sketches','Литературные зарисовки'),
            ('mini_novels',          'Мини-романы'),
            ('dialogues_manifestos',    'Диалоги/манифесты'),
        )),
        ('Концепции и Идеи', (
            ('theories_hypotheses',     'Теории и гипотезы'),
            ('new_world_models',     'Новые модели мира'),
            ('manifestos',             'Манифесты'),
            ('ideas_visualization',    'Визуализация идей'),
        )),
        ('Саморазвитие и внутренняя система', (
            ('discipline',             'Дисциплина'),
            ('principles_values',   'Принципы и ценности'),
            ('goal_setting',         'Целеполагание'),
            ('personal_strategy',   'Личная стратегия'),
        )),
        ('Опасные системы и закрытые знания (NSFW)', (
            ('manipulation_systems',           'Манипуляционные системы'),
            ('social_engineering',             'Социальная инженерия'),
            ('control_influence',     'Системы подчинения и влияния'),
            ('disruptive_thinking',        'Подрывные модели мышления'),
            ('mass_control_structures',                'Структуры контроля и управление массами'),
            ('cognitive_traps',               'Когнитивные ловушки и архитектура убеждения'),
        )),
        ('Эротические материалы (NSFW)', (
            ('erotica_psychosexual',      'Эротика и психосексуальные модели'),
            ('provocative_literature',            'Провокационная литература'),
            ('power_domination_psych',    'Психология власти и доминирования'),
            ('intimate_manifestos',         'Интимные философские манифесты'),
            ('corporeality_borders',                   'Телесность и границы восприятия'),
        )),
    ]
    category     = models.CharField(
        max_length=100,
        choices=CATEGORY_CHOICES,
        blank=True, null=True,
        help_text="Категория продукта"
    )

    keywords     = models.CharField(
        max_length=200,
        blank=True, null=True,
        help_text="Теги через #, не больше 10"
    )

    encrypted_content = models.TextField()

    price = models.DecimalField(
        max_digits=10,                
        decimal_places=2,            
        validators=[
            MinValueValidator(0),   
            MaxValueValidator(Decimal('10000000.00'))  
        ],
        help_text="Цена от 0 до 10 000 000.00, с точностью до сотых"
    )

    currency     = models.CharField(
        max_length=4,
        choices=Currency.choices,
        default=Currency.USDT
    )

    pages        = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(100)],
        help_text="Количество страниц (1–100)"
    )

    pages_meta = models.JSONField(default=list, blank=True)

    nsfw = models.BooleanField(
        default=False,
        help_text="Отметьте, если содержимое может быть эротическим (NSFW)"
    )


    blocked_until    = models.DateTimeField(null=True, blank=True,
                            help_text="Не продавать до указанной даты")
    block_reason     = models.CharField(max_length=80, blank=True, null=True)


    auto_hidden_by_reports = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name="Автоскрыт по репортам",
    )
    auto_hidden_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Дата автоскрытия",
    )
    auto_hidden_reason = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="Причина автоскрытия",
    )


    class Status(models.TextChoices):
       DRAFT     = 'draft',     'Черновик'
       PENDING   = 'pending',   'На рассмотрении'
       APPROVED  = 'approved',  'Одобрен'
       REJECTED  = 'rejected',  'Отклонён'

    def can_edit(self, user) -> bool:
        if getattr(user, "is_staff", False):
            return True
        return self.status != TextProduct.Status.APPROVED

    def clean(self):
        if self.pk:
            original = TextProduct.objects.filter(pk=self.pk).only("status").first()
            if original and original.status == TextProduct.Status.APPROVED:
                raise ValidationError("Редактирование одобренного продукта запрещено.")
        super().clean()


    status           = models.CharField(
       max_length=10,
       choices=Status.choices,
       default=Status.DRAFT,
       db_index=True
    )
    rejection_reason = models.TextField(blank=True, null=True)
    is_active        = models.BooleanField(default=True)
    is_deleted       = models.BooleanField(default=False, db_index=True)


    created_at = models.DateTimeField(auto_now_add=True)

    quality = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Качество (0-100)",
    )
    uniqueness = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Уникальность (0-100)",
    )
    spelling = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Правописание (0-100)",
    )

    def encrypt_content(self, plaintext):

        f = Fernet(settings.ENCRYPTION_KEY)
        return f.encrypt(plaintext.encode('utf-8')).decode('utf-8')

    def decrypt_content(self):

        f = Fernet(settings.ENCRYPTION_KEY)
        try:
            return f.decrypt(self.encrypted_content.encode('utf-8')).decode('utf-8')
        except Exception:
            return None
        
    def submit_for_review(self, commit=True):
        if self.status != self.Status.DRAFT:
            raise ValueError("На проверку можно отправлять только черновик.")

        self.status = self.Status.PENDING
        self.is_active = False
        self.rejection_reason = ""

        if commit:
            self.save(update_fields=["status", "is_active", "rejection_reason"])

    def mark_approved(self):
        self.status = self.Status.APPROVED
        self.is_active = True
        self.save(update_fields=['status', 'is_active'])
        try:
            CopyrightRecord.create_for_object(self)
        except Exception:
            pass

    def mark_rejected(self, reason: str):
        self.status = self.Status.REJECTED
        self.rejection_reason = reason
        self.is_active = False
        self.save(update_fields=['status','rejection_reason','is_active'])
        CreationQuotaLog.objects.create(user=self.owner, reason=CreationQuotaLog.Reason.REJECTED)
    
    def get_access_state(self, user):
        if not getattr(user, "is_authenticated", False):
            return {
                "is_owner": False,
                "is_staff": False,
                "has_completed_purchase": False,
                "access_by_escrow": False,
                "has_access": False,
                "last_order": None,
                "escrow": None,
            }

        is_owner = (self.owner_id == user.id)
        is_staff = getattr(user, "is_staff", False)

        relevant_statuses = [
            TextProductOrder.Status.HELD,
            TextProductOrder.Status.COMPLETED,
        ]

        last_order = (
            self.orders
            .filter(user=user, status__in=relevant_statuses)
            .order_by("-id")
            .first()
        )

        has_completed_purchase = self.orders.filter(
            user=user,
            status=TextProductOrder.Status.COMPLETED,
        ).exists()

        escrow = None
        access_by_escrow = False

        if last_order and last_order.status == TextProductOrder.Status.HELD:
            ct = ContentType.objects.get_for_model(TextProductOrder)
            escrow = (
                Escrow.objects
                .filter(order_ct=ct, order_id=last_order.id)
                .order_by("-id")
                .first()
            )
            if escrow and escrow.status == Escrow.Status.HELD:
                access_by_escrow = True

        base_access = is_owner or is_staff or has_completed_purchase or access_by_escrow

        if self.is_deleted and not (is_owner or is_staff):
            has_access = False
        else:
            has_access = base_access

        return {
            "is_owner": is_owner,
            "is_staff": is_staff,
            "has_completed_purchase": has_completed_purchase,
            "access_by_escrow": access_by_escrow,
            "has_access": has_access,
            "last_order": last_order,
            "escrow": escrow,
        }

    def can_access(self, user) -> bool:
        return self.get_access_state(user)["has_access"]


    def __str__(self):
        if self.status == self.Status.APPROVED:
            return f"{self.title} (одобрен)"
        else:
            return f"{self.title} (не одобрен)"
        
    class Meta:
        indexes = [
            models.Index(fields=["status", "is_active", "is_deleted", "created_at"]),
            models.Index(fields=["category", "status", "is_active"]),
            models.Index(fields=["currency", "status", "is_active"]),
            models.Index(fields=["nsfw", "status", "is_active"]),
            models.Index(fields=["price", "status", "is_active"]),
        ]


class TextProductRating(models.Model):
    product = models.ForeignKey(TextProduct, on_delete=models.CASCADE, related_name='ratings')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text="Оценка от 1 до 5"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('product', 'user')
        constraints = [
            models.CheckConstraint(
                condition=Q(rating__gte=1) & Q(rating__lte=5),
                name="text_product_rating_between_1_and_5",
            ),
        ]

    def __str__(self):
        return f"{self.user.username} rated {self.product.title}: {self.rating}"

class TextProductOrder(models.Model):

    class Status(models.TextChoices):
        PENDING   = "PENDING", "Ожидание оплаты"
        HELD      = "HELD", "Эскроу удержание"
        COMPLETED = "COMPLETED", "Завершено"
        REFUNDED  = "REFUNDED", "Возврат"
        CANCELED  = "CANCELED", "Отменено"

    def save(self, *args, **kwargs):
        if not self.public_order_no:
            self.public_order_no = _gen_public_order_no()
        if not self.payment_ref:
            self.payment_ref = _gen_payment_ref("pay")
        super().save(*args, **kwargs)

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='text_orders')
    product = models.ForeignKey(TextProduct, on_delete=models.CASCADE, related_name='orders')

    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)

    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sold_text_orders",
    )
    
    product_title_snapshot = models.CharField(max_length=200)
    currency_paid = models.CharField(max_length=4, choices=Currency.choices, db_index=True)

    amount_micros_paid = models.BigIntegerField()
    unit_price_snapshot = models.DecimalField(max_digits=10, decimal_places=2)

    platform_fee_micros = models.BigIntegerField(default=0)
    net_to_seller_micros = models.BigIntegerField(default=0)

    escrow_id = models.BigIntegerField(null=True, blank=True, db_index=True)

    purchased_at = models.DateTimeField(auto_now_add=True)

    external_order_id = models.CharField(
        max_length=66, blank=True, null=True, db_index=True, validators=[HEX_66],
        help_text="ID заказа в смарт-контракте (uint256/bytes32/строка)"
    )
    deposit_tx = models.CharField(
        max_length=66, blank=True, null=True, db_index=True, validators=[HEX_66],
        help_text="tx hash депозита в эскроу"
    )
    release_tx = models.CharField(
        max_length=66, blank=True, null=True, db_index=True, validators=[HEX_66],
        help_text="tx hash релиза продавцу"
    )
    refund_tx = models.CharField(
        max_length=66, blank=True, null=True, db_index=True, validators=[HEX_66],
        help_text="tx hash возврата покупателю"
    )
    escrow_timeout_at = models.DateTimeField(
        blank=True, null=True,
        help_text="Срок, после которого возможен таймаут (по данным контракта)"
    )

    onchain_status = models.CharField(
        max_length=24, blank=True, null=True, db_index=True,
        help_text="CREATED/DEPOSITED/RELEASED/REFUNDED/TIMEOUT"
    )

    public_order_no = models.CharField(
        max_length=32,
        null=True,
        blank=True,
        help_text="Публичный номер заказа для пользователя/поддержки"
    )

    payment_ref = models.CharField(
        max_length=40,
        null=True,
        blank=True,
        help_text="Сквозной идентификатор платежного потока (order/escrow/ledger/dispute)"
    )

    def clean(self):
        super().clean()

        if self.user_id and self.product_id and self.product.owner_id == self.user_id:
            raise ValidationError("Нельзя покупать собственный продукт.")

        if self.user_id and self.product_id:
            exists_qs = TextProductOrder.objects.filter(
                user_id=self.user_id,
                product_id=self.product_id,
                status__in=[
                    self.Status.PENDING,
                    self.Status.HELD,
                    self.Status.COMPLETED,
                ],
            )
            if self.pk:
                exists_qs = exists_qs.exclude(pk=self.pk)

            if exists_qs.exists():
                raise ValidationError("Активный заказ на этот продукт уже существует.")

    class Meta:
        unique_together = ("user", "product")
        constraints = [
            models.UniqueConstraint(
                fields=["user", "product"],
                condition=Q(status__in=["PENDING", "HELD", "COMPLETED"]),
                name="uniq_active_text_order_per_user_product",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "status", "purchased_at"]),
            models.Index(fields=["product", "status", "purchased_at"]),
            models.Index(fields=["seller", "status", "purchased_at"]),
            models.Index(fields=["currency_paid", "status"]),
        ]

    def __str__(self):
        return f"{self.user.username} купил текст «{self.product_title_snapshot}»"


class TextReadingProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    product = models.ForeignKey(TextProduct, on_delete=models.CASCADE)
    last_page = models.PositiveSmallIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("user", "product")
        indexes = [models.Index(fields=["user", "updated_at"])]


class Artwork(models.Model):

    class Status(models.TextChoices):
        DRAFT    = 'draft',    'Черновик'
        PENDING  = 'pending',  'На модерации'
        APPROVED = 'approved', 'Одобрен'
        REJECTED = 'rejected', 'Отклонён'

    OWNER_CHOICES = [
        ('cg', 'Компьютерная графика'),
        ('painting', 'Живопись'),
        ('drawing', 'Рисунок'),
        ('photo', 'Фотография'),
        ('digital', 'Цифровая иллюстрация'),
    ]

    owner          = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='artworks'
    )
    title = models.CharField(
        max_length=28,
        help_text="Название: от 1 до 28 символов"
    )
    
    keywords = models.CharField(
        max_length=200,
        blank=True, null=True,
        help_text="Теги через #, не больше 10"
    )

    currency = models.CharField(
        max_length=4,
        choices=Currency.choices,
        default=Currency.OSP,
        help_text="Выберите валюту"
    )
    
    description    = models.TextField(blank=True)
    price          = models.DecimalField(max_digits=10, decimal_places=2)

    category       = models.CharField(
        'Категория',
        max_length=20,
        choices=OWNER_CHOICES,
        default='cg'
    )

    original_image = models.ImageField(
        upload_to='artworks/originals/',
        null=True, blank=True
    )

    preview_image  = models.ImageField(
        upload_to='artworks/previews/', 
        blank=True, null=True
    )
    
    thumbnail      = models.ImageField(
        upload_to='artworks/thumbnails/', 
        blank=True, null=True
    )

    nsfw = models.BooleanField(
        default=False,
        help_text="Отметьте, если содержимое может быть эротическим (NSFW)"
    )


    blocked_until    = models.DateTimeField(null=True, blank=True,
                            help_text="Не продавать до указанной даты")
    block_reason     = models.CharField(max_length=80, blank=True, null=True)

    is_deleted = models.BooleanField(default=False, db_index=True)
    is_approved    = models.BooleanField(default=False)
    created_at     = models.DateTimeField(auto_now_add=True)
    approved_at    = models.DateTimeField(blank=True, null=True)
    rejection_reason = models.TextField(blank=True, null=True)
    
    censored_areas = models.JSONField(default=list, blank=True)
    
    available_copies = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    auto_hidden_by_reports = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name="Автоскрыт по репортам",
    )
    auto_hidden_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Дата автоскрытия",
    )
    auto_hidden_reason = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="Причина автоскрытия",
    )

    def __str__(self):
        return self.title

    def can_edit(self, user) -> bool:
        if getattr(user, "is_staff", False):
            return True
        return self.status != self.Status.APPROVED

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        update_fields_set = set(update_fields) if update_fields else None

        if getattr(self, "currency", None) == "USD":
            self.currency = Currency.USDT

        service_only_fields = {"status", "is_active", "approved_at", "is_approved", "rejection_reason", "blocked_until", "available_copies"}
        if not update_fields_set or not update_fields_set.issubset(service_only_fields):
            self.full_clean()

        image_changed = False
        if self.pk and (not update_fields_set or "original_image" in update_fields_set):
            try:
                old = Artwork.objects.only("original_image").get(pk=self.pk)
                old_name = old.original_image.name if old.original_image else None
                new_name = self.original_image.name if self.original_image else None
                image_changed = old_name != new_name
            except Artwork.DoesNotExist:
                pass

        super().save(*args, **kwargs)

        should_regenerate = self.original_image and (
            image_changed or not self.preview_image or not self.thumbnail
        )
        if should_regenerate:
            self._generate_preview()
            self._generate_thumbnail()
            super().save(update_fields=["preview_image", "thumbnail"])

    def _generate_preview(self):
        img = Image.open(self.original_image.path).convert('RGB')

        for a in (self.censored_areas or []):
            try:
                x = int(a.get("x", 0))
                y = int(a.get("y", 0))
                w = int(a.get("w", 0))
                h = int(a.get("h", 0))
            except (TypeError, ValueError, AttributeError):
                continue

            if w <= 0 or h <= 0:
                continue

            x = max(0, min(x, img.width))
            y = max(0, min(y, img.height))
            x2 = max(x, min(x + w, img.width))
            y2 = max(y, min(y + h, img.height))

            if x2 <= x or y2 <= y:
                continue

            region = img.crop((x, y, x2, y2)).filter(ImageFilter.GaussianBlur(radius=15))
            img.paste(region, (x, y))

        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=85)
        name = f'preview_{self.pk}.jpg'
        self.preview_image.save(name, ContentFile(buf.getvalue()), save=False)

    def _generate_thumbnail(self, size=(200,200)):

        img = Image.open(self.original_image.path).convert('RGB')
        min_side = min(img.width, img.height)
        left   = int((img.width  - min_side) / 2)
        top    = int((img.height - min_side) / 2)
        right  = left + min_side
        bottom = top  + min_side
        img = img.crop((left, top, right, bottom))
        img = img.resize(size, Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=75)
        name = f'thumb_{self.pk}.jpg'
        self.thumbnail.save(name, ContentFile(buf.getvalue()), save=False)

    @property
    def is_listed(self) -> bool:
        now = timezone.now()
        if self.is_deleted:
            return False
        if self.status != self.Status.APPROVED:
            return False

        if not self.is_active:
            return False
        if getattr(self, "auto_hidden_by_reports", False):
            return False

        if self.blocked_until and self.blocked_until > now:
            return False
        if self.available_copies <= 0:
            return False
        return True

    def get_cover_url(self):

        cover_c = getattr(self, "cover_censored_image", None)
        if cover_c:
            try:
                return cover_c.url
            except Exception:
                pass

        preview = getattr(self, "preview_image", None)
        if preview:
            try:
                return preview.url
            except Exception:
                pass

        rel = getattr(self, "pages", None) or getattr(self, "artworkpage_set", None)
        first_page = rel.order_by("order", "id").first() if rel else None
        if first_page:
            ci = getattr(first_page, "censored_image", None)
            if ci:
                try:
                    return ci.url
                except Exception:
                    pass

        return static("images/placeholder.png")


    def get_cover_image_url(self):
        return self.get_cover_url()

    def submit_for_review(self):

        self.is_active = False
        self.status = self.Status.PENDING
        self.rejection_reason = ""
        self.save(update_fields=["status", "is_active", "rejection_reason"])

    def mark_approved(self):
        from django.utils import timezone
        self.status = self.Status.APPROVED
        self.is_active = True
        self.approved_at = timezone.now()
        self.is_approved = True
        self.save(update_fields=["status", "is_active", "approved_at", "is_approved"])

        try:
            CopyrightRecord.create_for_object(self)
        except Exception:
            pass


    def mark_rejected(self, reason: str):
        self.status = self.Status.REJECTED
        self.rejection_reason = (reason or "")[:2000]
        self.is_active = False
        self.is_approved = False
        self.save(update_fields=["status", "rejection_reason", "is_active", "is_approved"])
        CreationQuotaLog.objects.create(user=self.owner, reason=CreationQuotaLog.Reason.REJECTED)

    def clean(self):
        super().clean()

        if self.currency == "USD":
            self.currency = Currency.USDT

        if self.currency == Currency.USDT and self.price is not None and self.price < Decimal("5.00"):
            raise ValidationError({"price": "Минимальная цена для USDT — 5 USDT."})

        if not self.pk:
            return

        original = type(self).objects.filter(pk=self.pk).first()
        if not original:
            return

        if original.status == self.Status.APPROVED:
            allowed_fields = {"is_active", "blocked_until", "available_copies"}

            protected_fields = [
                "title",
                "keywords",
                "currency",
                "description",
                "price",
                "category",
                "original_image",
                "preview_image",
                "thumbnail",
                "nsfw",
                "is_deleted",
                "is_approved",
                "approved_at",
                "rejection_reason",
                "censored_areas",
            ]

            changed_forbidden = []

            def _file_name(v):
                return getattr(v, "name", None)

            for field in protected_fields:
                old_val = getattr(original, field, None)
                new_val = getattr(self, field, None)

                if hasattr(old_val, "name") or hasattr(new_val, "name"):
                    if _file_name(old_val) != _file_name(new_val):
                        changed_forbidden.append(field)
                else:
                    if old_val != new_val:
                        changed_forbidden.append(field)

            if not changed_forbidden:

                for f in self._meta.concrete_fields:
                    name = f.name
                    if name in allowed_fields or name == "id":
                        continue
                    old_val = getattr(original, name, None)
                    new_val = getattr(self, name, None)

                    if hasattr(old_val, "name") or hasattr(new_val, "name"):
                        if _file_name(old_val) != _file_name(new_val):
                            changed_forbidden.append(name)
                            break
                    else:
                        if old_val != new_val:
                            changed_forbidden.append(name)
                            break

            if changed_forbidden:
                raise ValidationError(
                    f"Редактирование одобренного артворка запрещено. "
                    f"Изменять можно только: {', '.join(sorted(allowed_fields))}."
                )

    status    = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.DRAFT
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["owner", "id"]),
            models.Index(fields=["owner", "status", "id"]),
            models.Index(fields=["status", "id"]),
            models.Index(fields=["currency", "price", "id"]),
            models.Index(fields=["category", "nsfw", "id"]),
            models.Index(fields=["blocked_until"]),
            models.Index(
                fields=["approved_at", "id"],
                name="artwork_public_feed_idx",
                condition=Q(
                    status="approved",
                    is_active=True,
                    is_deleted=False,
                    available_copies__gt=0,
                ),
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(available_copies__gte=0),
                name="artwork_available_copies_nonnegative",
            ),
        ]


class CopyrightRecord(models.Model):
    class ProductKind(models.TextChoices):
        TEXT = "text", "Текстовый продукт"
        ARTWORK = "artwork", "Артворк"
        LESSON = "lesson", "Урок"
        OTHER = "other", "Иной объект"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="copyright_records",
    )

    author_id_snapshot = models.IntegerField()
    author_display = models.CharField(
        max_length=200,
        help_text="Отображаемое имя автора на момент фиксации (username / display_name)",
    )

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey("content_type", "object_id")

    product_title = models.CharField(max_length=255)
    product_type = models.CharField(
        max_length=20,
        choices=ProductKind.choices,
        default=ProductKind.OTHER,
        db_index=True,
    )
    product_uuid = models.CharField(
        max_length=64,
        unique=True,
        db_index=True,
        help_text="Уникальный идентификатор продукта в системе Ospyral (внутренний).",
    )

    content_fingerprint = models.CharField(
        max_length=128,
        blank=True,
        help_text="SHA-256 отпечаток зафиксированной версии контента.",
    )

    author_confirmed_originality = models.BooleanField(
        default=True,
        help_text="Пользователь подтвердил оригинальность/законность публикации при отправке формы.",
    )
    author_confirmed_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Когда запись была зафиксирована системой после подтверждений автора.",
    )
    legal_text_version = models.CharField(
        max_length=32,
        default="v1",
        help_text="Версия юридического текста/декларации, действовавшая на момент фиксации.",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    platform_signature = models.CharField(
        max_length=255,
        default="Ospyral Platform (ospyral.com)",
        help_text="Строка-подпись платформы внизу документа.",
    )

    class Meta:
        indexes = [
            models.Index(fields=["product_type", "product_uuid"]),
            models.Index(fields=["owner", "created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["content_type", "object_id"],
                name="uniq_copyright_record_per_object",
            ),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"Авторское свидетельство #{self.pk} для {self.product_title}"

    @staticmethod
    def _normalize_text(value: str) -> str:
        return " ".join((value or "").strip().split())

    @classmethod
    def _build_fingerprint(cls, obj) -> str:
        payload = {
            "model": obj.__class__.__name__,
            "object_id": obj.pk,
            "title": cls._normalize_text(getattr(obj, "title", "")[:255]),
        }

        model_name = obj.__class__.__name__

        if model_name == "TextProduct":
            try:
                plaintext = obj.decrypt_content() or ""
            except Exception:
                plaintext = ""

            payload.update({
                "content": plaintext,
                "pages": getattr(obj, "pages", None),
                "pages_meta": getattr(obj, "pages_meta", None),
                "category": getattr(obj, "category", None),
                "price": str(getattr(obj, "price", "") or ""),
                "currency": getattr(obj, "currency", "") or "",
                "nsfw": bool(getattr(obj, "nsfw", False)),
            })

        elif model_name == "Artwork":
            payload.update({
                "description": cls._normalize_text(getattr(obj, "description", "") or ""),
                "category": getattr(obj, "category", None),
                "price": str(getattr(obj, "price", "") or ""),
                "currency": getattr(obj, "currency", "") or "",
                "nsfw": bool(getattr(obj, "nsfw", False)),
                "original_image": getattr(getattr(obj, "original_image", None), "name", "") or "",
            })

        elif model_name == "Lesson":
            payload.update({
                "description": cls._normalize_text(getattr(obj, "description", "") or ""),
            })

        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @classmethod
    def create_for_object(cls, obj):
        owner = getattr(obj, "owner", None)
        if owner is None or not getattr(obj, "pk", None):
            return None

        ct = ContentType.objects.get_for_model(obj.__class__)
        model_name = obj.__class__.__name__

        if model_name == "TextProduct":
            product_type = cls.ProductKind.TEXT
        elif model_name == "Artwork":
            product_type = cls.ProductKind.ARTWORK
        elif model_name == "Lesson":
            product_type = cls.ProductKind.LESSON
        else:
            product_type = cls.ProductKind.OTHER

        product_uuid = f"{model_name.lower()}-{obj.pk}"

        try:
            display = owner.get_display_name()
        except Exception:
            display = getattr(owner, "username", str(owner.pk))

        defaults = {
            "owner": owner,
            "author_id_snapshot": owner.pk,
            "author_display": display,
            "product_title": getattr(obj, "title", "")[:255],
            "product_type": product_type,
            "product_uuid": product_uuid,
            "content_fingerprint": cls._build_fingerprint(obj),
            "author_confirmed_originality": True,
            "author_confirmed_at": timezone.now(),
            "legal_text_version": "v1",
        }

        record, _ = cls.objects.update_or_create(
            content_type=ct,
            object_id=obj.pk,
            defaults=defaults,
        )
        return record

    def generate_certificate_text(self):
        created_local = timezone.localtime(self.created_at)
        dt_str = created_local.strftime("%d.%m.%Y %H:%M:%S %Z")
        product_type_label = self.get_product_type_display()
        originality_label = "Да" if self.author_confirmed_originality else "Нет"
        confirmed_at_str = (
            timezone.localtime(self.author_confirmed_at).strftime("%d.%m.%Y %H:%M:%S %Z")
            if self.author_confirmed_at else "Не зафиксировано"
        )

        return f"""
СВИДЕТЕЛЬСТВО О ФИКСАЦИИ АВТОРСКИХ ПРАВ № {self.pk}

1. Сведения об авторе (правообладателе)
   • Идентификатор учётной записи на платформе Ospyral: {self.author_id_snapshot}
   • Отображаемое имя на момент фиксации: {self.author_display}

2. Сведения об объекте авторского права
   • Наименование (заголовок): {self.product_title}
   • Тип объекта: {product_type_label}
   • Внутренний идентификатор продукта в системе Ospyral: {self.product_uuid}
   • Контрольный отпечаток версии (SHA-256): {self.content_fingerprint or "Не сформирован"}

3. Фиксация факта в системе
   • Дата и время фиксации в системе Ospyral (по времени сервера): {dt_str}
   • Техническая привязка объекта: content_type={self.content_type.model}, object_id={self.object_id}

4. Подтверждение автора
   • Подтверждение оригинальности / законных оснований публикации: {originality_label}
   • Время фиксации подтверждения: {confirmed_at_str}
   • Версия правового текста платформы: {self.legal_text_version}

5. Заявление об авторских правах
   5.1. Все личные неимущественные и имущественные права на указанный объект
        принадлежат автору (правообладателю), указанному в разделе 1.
   5.2. Платформа Ospyral не приобретает исключительных прав на контент и
        выступает в качестве технического регистратора и хранителя записи
        о факте фиксации указанного объекта.
   5.3. Любое использование объекта третьими лицами допускается только в
        объёме и на условиях, определённых автором (правообладателем) и
        действующим законодательством об авторском праве.

6. Подтверждение платформой
   Данный документ сформирован автоматически информационной системой
   Ospyral на основании данных учётной записи пользователя и параметров
   созданного объекта. Запись хранится в журнале системы и может быть
   использована как дополнительное электронное доказательство момента
   фиксации контента и его версии.

   Настоящее свидетельство не заменяет официальную регистрацию авторских
   прав в государственных реестрах и не является юридической консультацией.

{self.platform_signature}
""".strip()



class ArtworkRating(models.Model):
    artwork = models.ForeignKey(Artwork, on_delete=models.CASCADE, related_name='ratings')
    user    = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    rating  = models.PositiveSmallIntegerField(help_text="Оценка от 1 до 5")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('artwork', 'user')


class Purchase(models.Model):
    user         = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='purchases')
    artwork      = models.ForeignKey(Artwork, on_delete=models.CASCADE, related_name='purchases')
    purchased_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} → {self.artwork.title} @ {self.purchased_at}"

def _gen_payment_ref(prefix: str = "pay") -> str:
    return f"{prefix}_{secrets.token_hex(6)}"

def _gen_public_order_no() -> str:
    d = timezone.now().strftime("%Y%m%d")
    tail = secrets.token_hex(3).upper()
    return f"ORD-{d}-{tail}"

class ArtworkImage(models.Model):
    artwork    = models.ForeignKey(Artwork, on_delete=models.CASCADE, related_name='pages')
    image      = models.ImageField(upload_to='artworks/series/')
    censored_image = models.ImageField(
        upload_to='artworks/censored/',
        blank=True, null=True
    )
    order          = models.PositiveIntegerField(default=0)


    class Meta:
        ordering = ['order']
        unique_together = [('artwork', 'order')]

    def __str__(self):
        return f'{self.artwork.title} — страница {self.order}'

class ArtworkOrder(models.Model):
    class Status(models.TextChoices):
        PENDING  = 'PENDING',  'Ожидание'
        RELEASED = 'RELEASED', 'Выполнено'
        REFUNDED = 'REFUNDED', 'Возврат'
        COMPLETED  = 'COMPLETED',   'Завершён' 

    def save(self, *args, **kwargs):
        if not self.payment_ref:
            self.payment_ref = _gen_payment_ref("pay")

        if self.public_order_no:
            return super().save(*args, **kwargs)

        last_exc = None
        for _ in range(5):
            self.public_order_no = _gen_public_order_no()
            try:
                return super().save(*args, **kwargs)
            except IntegrityError as exc:
                last_exc = exc
                self.public_order_no = None

        if last_exc:
            raise last_exc
        raise IntegrityError("Failed to generate unique public_order_no for ArtworkOrder")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='artwork_orders'
    )
    artwork = models.ForeignKey(
        'Artwork',
        on_delete=models.CASCADE,
        related_name='orders'
    )

    tx_hash = models.CharField(
        max_length=128,
        null=True, blank=True,
        db_index=True,
        help_text="tx hash (для onchain), для OSP может быть пустым",
    )

    amount = models.DecimalField(
        max_digits=30,
        decimal_places=0,
        help_text="Сумма в базовой единице (wei, satoshi и т.д.)"
    )
    escrow_released = models.BooleanField(
        default=False,
        help_text="Флаг, что эскроу было освобождено"
    )
    released_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Когда эскроу было освобождено"
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="Время создания записи"
    )

    external_order_id = models.CharField(
        max_length=66, blank=True, null=True, db_index=True, validators=[HEX_66],
        help_text="ID заказа в смарт-контракте (uint256/bytes32/строка)"
    )
    deposit_tx = models.CharField(
        max_length=66, blank=True, null=True, db_index=True, validators=[HEX_66],
        help_text="tx hash депозита в эскроу"
    )
    release_tx = models.CharField(
        max_length=66, blank=True, null=True, db_index=True, validators=[HEX_66],
        help_text="tx hash релиза продавцу"
    )
    refund_tx = models.CharField(
        max_length=66, blank=True, null=True, db_index=True, validators=[HEX_66],
        help_text="tx hash возврата покупателю"
    )
    escrow_timeout_at = models.DateTimeField(
        blank=True, null=True,
        help_text="Срок, после которого возможен таймаут (по данным контракта)"
    )

    onchain_status = models.CharField(
        max_length=24, blank=True, null=True, db_index=True,
        help_text="CREATED/DEPOSITED/RELEASED/REFUNDED/TIMEOUT"
    )

    public_order_no = models.CharField(
        max_length=32,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
        help_text="Публичный номер заказа для пользователя/поддержки"
    )

    payment_ref = models.CharField(
        max_length=40,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
        help_text="Сквозной идентификатор платежного потока (order/escrow/ledger/dispute)"
    )

    class Meta:
        indexes = [
            models.Index(fields=["user", "artwork", "status", "created_at"]),
            models.Index(fields=["artwork", "status", "created_at"]),
            models.Index(fields=["public_order_no"]),
            models.Index(fields=["payment_ref"]),
            models.Index(fields=["tx_hash"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "artwork"],
                condition=Q(status__in=["PENDING", "COMPLETED", "RELEASED"]),
                name="uniq_active_artworkorder_per_user_artwork",
            ),

            models.UniqueConstraint(
                fields=["tx_hash"],
                condition=Q(tx_hash__isnull=False) & ~Q(tx_hash=""),
                name="uniq_artworkorder_tx_hash_when_present",
            ),

            models.UniqueConstraint(
                fields=["user", "artwork", "external_order_id"],
                name="uniq_artwork_order_user_artwork_external",
            ),
        ]


class Gift(models.Model):
    sender = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="gifts_sent")
    recipient = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="gifts_received")

    template = models.ForeignKey(
        "GiftTemplate",
        on_delete=models.PROTECT,
        related_name="gifts",
    )

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.CharField(max_length=36)
    content_object = GenericForeignKey("content_type", "object_id")

    message = models.TextField(blank=True, help_text="Ваше сообщение-поздравление")
    sent_at = models.DateTimeField(default=timezone.now, db_index=True)

    reward_applied = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Награда уже выдана",
    )

    class Meta:
        indexes = [
            models.Index(fields=["recipient", "sent_at"]),
            models.Index(fields=["sender", "sent_at"]),
            models.Index(fields=["recipient", "reward_applied"]),
        ]

    def __str__(self):
        return f"Подарок [{self.template}] от {self.sender.username} к {self.recipient.username}"



class Lesson(models.Model):
    class Status(models.TextChoices):
        DRAFT     = 'draft', 'Черновик'
        PUBLISHED = 'published', 'Опубликован'
        COMPLETED = 'completed', 'Завершен'
        PAUSED    = 'paused', 'В паузе'

    class Difficulty(models.TextChoices):
        BEGINNER     = 'beginner', 'Начальный'
        INTERMEDIATE = 'intermediate', 'Средний'
        EXPERT       = 'expert', 'Экспертный'

    class Category(models.TextChoices):
        ART        = 'art', 'Искусство'
        SCIENCE    = 'science', 'Наука'
        PHILOSOPHY = 'philosophy', 'Философия'
        MUSIC      = 'music', 'Музыка'
        OTHER      = 'other', 'Другое'

    owner            = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='lessons', db_index=True, null=True, blank=True,)
    title            = models.CharField(max_length=200)
    description      = models.TextField()
    tags             = models.CharField(max_length=300, blank=True, help_text='Через запятую')
    price            = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)], db_index=True)
    session_count    = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    duration         = models.DurationField(null=True, blank=True, help_text='Общая длительность')
    start_time       = models.DateTimeField(null=True, blank=True, db_index=True)
    cover_image      = models.ImageField(upload_to='lesson_covers/', null=True, blank=True)
    lesson_link      = models.URLField(blank=True, help_text="Ссылка на урок или платформу")
    languages        = models.CharField(max_length=200, blank=True, help_text='Например: English, Russian')
    difficulty_level = models.CharField(max_length=20, choices=Difficulty.choices, default=Difficulty.BEGINNER, db_index=True)
    category         = models.CharField(max_length=32, choices=Category.choices, default=Category.OTHER, db_index=True)
    instructor       = models.CharField(max_length=120, blank=True)
    max_students     = models.PositiveIntegerField(null=True, blank=True)
    enrollment_count = models.PositiveIntegerField(default=0)
    is_live          = models.BooleanField(default=False, db_index=True)
    resources_link   = models.URLField(blank=True, null=True)
    rating           = models.FloatField(default=0, validators=[MinValueValidator(0), MaxValueValidator(5)], db_index=True)
    status           = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False, db_index=True)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['owner', 'status']),
            models.Index(fields=['is_live', 'status']),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(max_students__isnull=True) | Q(enrollment_count__lte=models.F('max_students')),
                name='lesson_enrollment_not_exceed_max'
            ),
            models.CheckConstraint(
                condition=Q(rating__gte=0) & Q(rating__lte=5),
                name='lesson_rating_range_0_5'
            ),
        ]

    def __str__(self):
        return self.title

    @property
    def seats_left(self):
        if self.max_students is None:
            return None
        return max(self.max_students - self.enrollment_count, 0)




class Notification(models.Model):
    class Level(models.TextChoices):
        INFO = "info", "Обычное"
        SUCCESS = "success", "Успех"
        WARNING = "warning", "Предупреждение"
        ERROR = "error", "Ошибка"
        URGENT = "urgent", "Экстренное"

    class Category(models.TextChoices):
        SYSTEM = "system", "Системное"
        PURCHASE = "purchase", "Покупки"
        SALE = "sale", "Продажи"
        MODERATION = "moderation", "Модерация"
        SECURITY = "security", "Безопасность"
        GIFT = "gift", "Подарки"
        VIP = "vip", "VIP"
        OTHER = "other", "Другое"

    class DeliveryMode(models.TextChoices):
        TOAST = "toast", "Только toast"
        INBOX = "inbox", "Только страница"
        BOTH = "both", "Toast и страница"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )

    title = models.CharField(
        max_length=140,
        blank=True,
        default="",
        help_text="Краткий заголовок уведомления",
    )
    message = models.TextField()
    link = models.URLField(blank=True)

    level = models.CharField(
        max_length=16,
        choices=Level.choices,
        default=Level.INFO,
        db_index=True,
    )
    category = models.CharField(
        max_length=24,
        choices=Category.choices,
        default=Category.SYSTEM,
        db_index=True,
    )
    delivery_mode = models.CharField(
        max_length=16,
        choices=DeliveryMode.choices,
        default=DeliveryMode.BOTH,
        db_index=True,
    )

    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "is_read", "created_at"]),
            models.Index(fields=["user", "delivery_mode", "created_at"]),
            models.Index(fields=["user", "category", "created_at"]),
            models.Index(fields=["user", "level", "created_at"]),
        ]

    def __str__(self):
        base = self.title or self.message[:30]
        return f"Уведомление для {self.user.username}: {base}"

    def mark_as_read(self, *, commit=True):
        if self.is_read:
            return
        self.is_read = True
        self.read_at = timezone.now()
        if commit:
            self.save(update_fields=["is_read", "read_at"])

    @property
    def title_or_fallback(self):
        return self.title or "Уведомление"


class RefundRequest(models.Model):
    ORDER_TYPES = [
        ('artwork', 'ArtworkOrder'),
        ('text', 'TextProductOrder'),
    ]
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
    order_type = models.CharField(max_length=10, choices=ORDER_TYPES)
    order_id = models.PositiveIntegerField()
    reason = models.TextField()
    status = models.CharField(max_length=10, choices=[
        ('pending', 'Ожидает'),
        ('approved', 'Одобрена'),
        ('rejected', 'Отклонена')
    ], default='pending')
    moderator_comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.get_order_type_display()} #{self.order_id} от {self.user.username}"


class PaymentOrder(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Ожидает оплаты'),
        ('paid',    'Оплачен'),
        ('failed',  'Отменён'),
    ]

    user       = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='payment_orders'
    )
    artwork    = models.ForeignKey(
        'Artwork',
        on_delete=models.CASCADE,
        related_name='payment_orders'
    )
    amount     = models.DecimalField(
        max_digits=20,
        decimal_places=8,
        validators=[MinValueValidator(Decimal('0.00000001'))]
    )
    currency   = models.CharField(
        max_length=4,
        choices=Currency.choices,
        default=Currency.USDT
    )
    status     = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default='pending',
        db_index=True
    )
    tx_hash    = models.CharField(
        max_length=66,
        blank=True,
        help_text="Хэш транзакции on-chain после оплаты"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        unique_together = ('user', 'artwork', 'status')

    def __str__(self):
        return f"Order#{self.pk} {self.artwork.title} for {self.amount} {self.currency}"


class ChainCursor(models.Model):
    class Network(models.TextChoices):
        ETHEREUM_SEPOLIA = "ethereum-sepolia", "Ethereum Sepolia"
        ETHEREUM_MAINNET = "ethereum-mainnet", "Ethereum Mainnet"

    network     = models.CharField(max_length=64, choices=Network.choices)
    contract    = models.CharField(max_length=42, help_text="Адрес контракта (checksum, 0x...)", db_index=True)
    last_block  = models.BigIntegerField(default=0, help_text="Последний обработанный блок (включительно)")
    updated_at  = models.DateTimeField(auto_now=True)
    note        = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        unique_together = (("network", "contract"),)
        indexes = [
            models.Index(fields=["network", "contract"]),
        ]

    def __str__(self):
        return f"{self.network}:{self.contract} @ {self.last_block}"


class Report(models.Model):
    class Reason(models.TextChoices):
        SPAM = "SPAM", "Спам"
        SCAM = "SCAM", "Мошенничество"
        HARASSMENT = "HARASSMENT", "Оскорбления / травля"
        IMPERSONATION = "IMPERSONATION", "Выдаёт себя за другого"
        COPYRIGHT = "COPYRIGHT", "Нарушение авторских прав"
        NSFW = "NSFW", "Недопустимый 18+ контент"
        PROHIBITED_CONTENT = "PROHIBITED_CONTENT", "Запрещённый контент"
        MISLEADING = "MISLEADING", "Обман / вводит в заблуждение"
        OTHER = "OTHER", "Другое"

    class Status(models.TextChoices):
        NEW = "NEW", "Новая"
        IN_REVIEW = "IN_REVIEW", "На рассмотрении"
        RESOLVED = "RESOLVED", "Подтверждена"
        REJECTED = "REJECTED", "Отклонена"
        CLOSED = "CLOSED", "Закрыта"

    class Priority(models.TextChoices):
        LOW = "LOW", "Низкий"
        NORMAL = "NORMAL", "Обычный"
        HIGH = "HIGH", "Высокий"
        CRITICAL = "CRITICAL", "Критический"

    class Resolution(models.TextChoices):
        NONE = "NONE", "Без решения"
        NO_VIOLATION = "NO_VIOLATION", "Нарушение не подтверждено"
        CONTENT_REMOVED = "CONTENT_REMOVED", "Контент снят"
        USER_WARNED = "USER_WARNED", "Пользователь предупреждён"
        USER_BANNED = "USER_BANNED", "Пользователь заблокирован"
        OTHER = "OTHER", "Другое"

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reports_sent",
        verbose_name="Кто отправил жалобу",
    )

    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reports_received",
        verbose_name="На кого жалоба",
    )

    content_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        verbose_name="Тип объекта",
    )
    object_id = models.PositiveBigIntegerField(verbose_name="ID объекта")
    content_object = GenericForeignKey("content_type", "object_id")

    reason_code = models.CharField(
        max_length=32,
        choices=Reason.choices,
        db_index=True,
        verbose_name="Причина",
    )
    message = models.TextField(
        blank=True,
        default="",
        verbose_name="Комментарий отправителя",
    )

    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.NEW,
        db_index=True,
        verbose_name="Статус",
    )
    priority = models.CharField(
        max_length=16,
        choices=Priority.choices,
        default=Priority.NORMAL,
        db_index=True,
        verbose_name="Приоритет",
    )
    resolution_code = models.CharField(
        max_length=32,
        choices=Resolution.choices,
        default=Resolution.NONE,
        verbose_name="Решение",
    )

    admin_comment = models.TextField(
        blank=True,
        default="",
        verbose_name="Комментарий модератора",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reports_reviewed",
        verbose_name="Проверил",
    )
    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Дата проверки",
    )

    reporter_ip = models.GenericIPAddressField(
        null=True,
        blank=True,
        verbose_name="IP отправителя",
    )
    reporter_user_agent = models.CharField(
        max_length=1000,
        blank=True,
        default="",
        verbose_name="User-Agent отправителя",
    )

    snapshot_title = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="Снапшот названия",
    )
    snapshot_owner_username = models.CharField(
        max_length=150,
        blank=True,
        default="",
        verbose_name="Снапшот владельца",
    )
    snapshot_url = models.CharField(
        max_length=500,
        blank=True,
        default="",
        verbose_name="Снапшот ссылки",
    )
    snapshot_meta = models.JSONField(
        default=dict,
        blank=True,
        verbose_name="Снапшот метаданных",
    )

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    counts_for_risk = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Учитывать в risk-score",
    )

    is_archived = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name="В архиве",
    )
    archived_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Дата архивации",
    )
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reports_archived",
        verbose_name="Архивировал",
    )

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["reason_code", "created_at"]),
            models.Index(fields=["target_user", "status", "created_at"]),
            models.Index(fields=["reporter", "created_at"]),
            models.Index(fields=["content_type", "object_id", "status"]),
            models.Index(fields=["is_archived", "status", "created_at"]),
            models.Index(fields=["counts_for_risk", "status", "created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["reporter", "content_type", "object_id"],
                condition=Q(status__in=["NEW", "IN_REVIEW"]),
                name="uniq_active_report_per_user_target",
            ),
        ]
        verbose_name = "Репорт"
        verbose_name_plural = "Репорты"

    def __str__(self):
        return f"Report #{self.pk} {self.reason_code} -> {self.target_user_id}"

    @property
    def target_label(self):
        if self.snapshot_title:
            return self.snapshot_title
        obj = self.content_object
        if obj is None:
            return f"{self.content_type} #{self.object_id}"
        return str(obj)


class Dispute(models.Model):
    class Status(models.TextChoices):
        OPENED   = "OPENED", "Открыт"
        RESOLVED = "RESOLVED", "Закрыт"

    escrow = models.OneToOneField('Escrow', on_delete=models.CASCADE, related_name='dispute')
    opened_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='opened_disputes')
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPENED)

    reason = models.TextField(blank=True)
    evidence_url = models.URLField(blank=True)

    moderator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='moderated_disputes')
    moderator_decision = models.CharField(max_length=32, blank=True)
    decision_tx = models.CharField(max_length=80, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def is_open(self):
        return self.status == self.Status.OPENED

    def __str__(self):
        return f"Dispute #{self.pk} for escrow {self.escrow_id}"

class OspTopUpOrder(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING"
        CONFIRMED = "CONFIRMED"
        CANCELED = "CANCELED"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="osp_topups")
    amount_usd_micros = models.BigIntegerField()
    reference = models.CharField(max_length=64, db_index=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    def mark_confirmed(self):
        self.status = self.Status.CONFIRMED
        self.confirmed_at = timezone.now()
        self.save(update_fields=["status", "confirmed_at"])



class VIPSubscription(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="vip_subscriptions")
    plan = models.ForeignKey(VIPPlan, on_delete=models.PROTECT)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def active(self):
        return self.end_at >= timezone.now()

    @staticmethod
    def grant_or_extend(user, plan):
        now = timezone.now()
        last = (
            VIPSubscription.objects
            .filter(user=user)
            .order_by('-end_at')
            .first()
        )
        if last and last.end_at >= now:
            start = last.end_at
        else:
            start = now
        end = start + timedelta(days=plan.duration_days)
        return VIPSubscription.objects.create(user=user, plan=plan, start_at=start, end_at=end)


class VIPGiftRecord(models.Model):

    user       = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="vip_gifts")
    plan       = models.ForeignKey('VIPPlan', on_delete=models.PROTECT, related_name="gift_records")
    reason     = models.CharField(max_length=255, blank=True)
    starts_at  = models.DateTimeField()
    ends_at    = models.DateTimeField(null=True, blank=True)
    moderator  = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="vip_gifts_made")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class CreationQuotaLog(models.Model):
    class Reason(models.TextChoices):
        TEXT_CREATED    = "TEXT_CREATED"
        TEXT_SUBMITTED  = "TEXT_SUBMITTED"
        ART_CREATED     = "ART_CREATED"
        ART_SUBMITTED   = "ART_SUBMITTED"
        REJECTED        = "REJECTED"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="creation_logs")
    reason = models.CharField(max_length=20, choices=Reason.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "created_at"])]


class StoredVIPReward(models.Model):
    class Status(models.TextChoices):
        STORED = "STORED", "Stored"
        ACTIVATED = "ACTIVATED", "Activated"
        CANCELED = "CANCELED", "Canceled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="stored_vip_rewards",
    )

    plan = models.ForeignKey(
        VIPPlan,
        on_delete=models.PROTECT,
        related_name="stored_rewards",
    )

    days = models.PositiveIntegerField()

    source_gift = models.ForeignKey(
        "Gift",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="stored_vip_rewards",
    )

    source_template = models.ForeignKey(
        "GiftTemplate",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="stored_vip_rewards",
    )

    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.STORED,
        db_index=True,
    )

    activated_subscription = models.ForeignKey(
        "VIPSubscription",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="activation_sources",
    )

    note = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    activated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "status", "created_at"]),
        ]

    def __str__(self):
        return f"StoredVIPReward(user={self.user_id}, plan={self.plan_id}, days={self.days}, status={self.status})"

class ProfileTheme(models.Model):
    class SourceType(models.TextChoices):
        SYSTEM = "SYSTEM", "Системная"
        ACHIEVEMENT = "ACHIEVEMENT", "Достижение"
        VIP = "VIP", "VIP"
        SEASONAL = "SEASONAL", "Сезонная"
        ADMIN = "ADMIN", "Админская"

    key = models.SlugField(max_length=64, unique=True)
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")

    source_type = models.CharField(
        max_length=20,
        choices=SourceType.choices,
        default=SourceType.SYSTEM,
        db_index=True,
    )

    header_css_class = models.CharField(
        max_length=120,
        blank=True,
        default="",
        verbose_name="CSS-класс шапки",
        help_text="Класс для верхней шапки профиля (.profile-background)",
    )

    preview_color = models.CharField(max_length=20, blank=True, default="")
    css_class = models.CharField(max_length=120, blank=True, default="")

    vip_level_required = models.CharField(max_length=20, blank=True, default="")

    is_active = models.BooleanField(default=True)
    is_selectable = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=100)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "id"]
        verbose_name = "Тема профиля"
        verbose_name_plural = "Темы профиля"

    def __str__(self):
        return self.title


class ProfileBackgroundTheme(models.Model):
    class SourceType(models.TextChoices):
        SYSTEM = "SYSTEM", "Системная"
        VIP = "VIP", "VIP"
        ACHIEVEMENT = "ACHIEVEMENT", "Достижение"
        SEASONAL = "SEASONAL", "Сезонная"
        ADMIN = "ADMIN", "Админская"

    class RenderMode(models.TextChoices):
        COLOR = "COLOR", "Обычный цвет"
        CSS_CLASS = "CSS_CLASS", "CSS-класс"
        IMAGE = "IMAGE", "Изображение"
        SCRIPTED = "SCRIPTED", "Скриптовый эффект"

    key = models.SlugField(
        max_length=64,
        unique=True,
        help_text="Уникальный ключ темы, например: vip_gold, first_creator, supernova",
    )
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")

    source_type = models.CharField(
        max_length=24,
        choices=SourceType.choices,
        default=SourceType.SYSTEM,
        db_index=True,
    )
    render_mode = models.CharField(
        max_length=24,
        choices=RenderMode.choices,
        default=RenderMode.CSS_CLASS,
    )

    preview_image = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Путь к preview-изображению в static, например images/profile_backgrounds/vip_gold_preview.webp",
    )

    css_class = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text="CSS-класс темы, например bg--vip-gold или bg--achievement-supernova",
    )

    image_path = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Путь к фоновому изображению в static, если render_mode=IMAGE",
    )

    renderer_key = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text="Ключ предопределённого JS-рендерера, например stars_parallax",
    )

    renderer_config = models.JSONField(
        default=dict,
        blank=True,
        help_text="Настройки рендерера scripted-фона",
    )

    vip_level_required = models.CharField(
        max_length=20,
        choices=VIPPlan.Level.choices,
        blank=True,
        default="",
        help_text="Если тема VIP-зависимая — минимальный уровень VIP",
    )

    is_active = models.BooleanField(default=True)
    is_selectable = models.BooleanField(
        default=True,
        help_text="Можно ли выбирать тему пользователю вручную",
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]
        indexes = [
            models.Index(fields=["source_type", "is_active", "sort_order"]),
            models.Index(fields=["key"]),
        ]

    def __str__(self):
        return f"{self.title} [{self.key}]"

    def preview_url(self):
        if self.preview_image:
            return static(self.preview_image)
        return ""

    def image_url(self):
        if self.image_path:
            return static(self.image_path)
        return ""


class Achievement(models.Model):

    class ConditionType(models.TextChoices):
        TOTAL_CREATED_PRODUCTS = "TOTAL_CREATED_PRODUCTS", "Всего созданных продуктов"
        POPULARITY_REACHED = "POPULARITY_REACHED", "Достигнута популярность"
        TOTAL_GIFTS_RECEIVED = "TOTAL_GIFTS_RECEIVED", "Всего полученных подарков"
        TOTAL_SALES_VALUE = "TOTAL_SALES_VALUE", "Общая сумма продаж"
        FORGE_FAIL_STREAK = "FORGE_FAIL_STREAK", "Неудачные плавки подряд"

    key = models.SlugField(
        max_length=50,
        unique=True,
        help_text="Уникальный ключ (используется в коде, напр. first_creation)",
    )
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)

    condition_type = models.CharField(
        max_length=64,
        choices=ConditionType.choices,
    )
    condition_value = models.PositiveIntegerField(
        help_text="Порог значения для срабатывания (например, 10 продуктов)."
    )

    icon = models.CharField(
        max_length=255,
        blank=True,
        help_text="Путь к SVG в static, напр. 'images/achievements/first_creation.svg'",
    )

    reward_popularity = models.IntegerField(default=0)
    reward_elements = models.PositiveIntegerField(default=0)

    reward_theme = models.ForeignKey(
        "ProfileTheme",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="achievement_rewards",
        verbose_name="Награда: тема профиля",
    )


    reward_background = models.ForeignKey(
        "ProfileBackgroundTheme",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rewarded_by_achievements",
        help_text="Фон профиля, который разблокируется этим достижением",
    )

    reward_gift_rarity = models.CharField(
        max_length=16,
        choices=GiftRarity.choices,
        blank=True,
    )
    reward_gift_amount = models.PositiveIntegerField(default=0)

    reward_vip_level = models.CharField(
        max_length=20,
        choices=VIPPlan.Level.choices,
        blank=True,
    )
    reward_vip_days = models.PositiveIntegerField(default=0)

    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name

    def icon_url(self):
        if self.icon:
            return static(self.icon)
        return ""


class UserAchievement(models.Model):

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="user_achievements",
    )
    achievement = models.ForeignKey(
        Achievement,
        on_delete=models.CASCADE,
        related_name="user_achievements",
    )
    unlocked_at = models.DateTimeField(auto_now_add=True)
    is_seen = models.BooleanField(default=False)

    class Meta:
        unique_together = ("user", "achievement")
        ordering = ["-unlocked_at"]

    def __str__(self):
        return f"{self.user.username} → {self.achievement.key}"


class UnlockedProfileBackground(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="unlocked_profile_backgrounds",
    )
    background = models.ForeignKey(
        "ProfileBackgroundTheme",
        on_delete=models.CASCADE,
        related_name="unlocked_for_users",
    )

    source_achievement = models.ForeignKey(
        "Achievement",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="background_unlocks",
    )

    unlocked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "background")
        ordering = ["-unlocked_at"]
        indexes = [
            models.Index(fields=["user", "unlocked_at"]),
        ]

    def __str__(self):
        return f"{self.user_id} -> {self.background_id}"


class UnlockedProfileTheme(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="unlocked_profile_themes",
    )
    theme = models.ForeignKey(
        "ProfileTheme",
        on_delete=models.CASCADE,
        related_name="user_unlocks",
    )
    source_achievement = models.ForeignKey(
        "Achievement",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="theme_unlocks",
    )
    unlocked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "theme")
        ordering = ["-unlocked_at"]
        indexes = [
            models.Index(fields=["user", "theme"]),
            models.Index(fields=["user", "unlocked_at"]),
        ]
        verbose_name = "Разблокированная тема профиля"
        verbose_name_plural = "Разблокированные темы профиля"

    def __str__(self):
        return f"{self.user} → {self.theme}"


class UserAchievementStats(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="achievement_stats",
    )

    forge_fail_streak = models.PositiveIntegerField(default=0)
    best_forge_fail_streak = models.PositiveIntegerField(default=0)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"AchievementStats(user={self.user_id})"


@receiver(post_save, sender=TextProduct)
def create_copyright_for_textproduct(sender, instance, created, **kwargs):
    # Для текстовых продуктов сертификат создаётся только после одобрения.
    return


@receiver(post_save, sender=Artwork)
def create_copyright_for_artwork(sender, instance, created, **kwargs):
    # Для артворков сертификат создаётся только после одобрения.
    return


@receiver(post_save, sender=Lesson)
def create_copyright_for_lesson(sender, instance, created, **kwargs):

    if not created:
        return
    try:
        CopyrightRecord.create_for_object(instance)
    except Exception:
        pass


class LedgerEntry(models.Model):
    class Side(models.TextChoices):
        DEBIT  = "DEBIT"
        CREDIT = "CREDIT"

    class Kind(models.TextChoices):
        TOPUP_OSP_SOFT      = "TOPUP_OSP_SOFT"
        TOPUP_TON           = "TOPUP_TON"
        TOPUP_USDT          = "TOPUP_USDT"
        WITHDRAWAL_TON      = "WITHDRAWAL_TON"
        PURCHASE_VIP        = "PURCHASE_VIP"
        PURCHASE_ELEMENTS   = "PURCHASE_ELEMENTS"
        PURCHASE_PRODUCT    = "PURCHASE_PRODUCT"
        ESCROW_HOLD         = "ESCROW_HOLD"
        ESCROW_RELEASE      = "ESCROW_RELEASE"
        ESCROW_REFUND       = "ESCROW_REFUND"
        REVERSAL            = "REVERSAL"
        SALE_FEE            = "SALE_FEE"
        SALE_INCOME         = "SALE_INCOME"
        WITHDRAWAL_REQUEST  = "WITHDRAWAL_REQUEST"
        WITHDRAWAL_REFUND   = "WITHDRAWAL_REFUND"
        WITHDRAWAL_OUT      = "WITHDRAWAL_OUT"


    user    = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ledger_entries")
    wallet  = models.ForeignKey("users.CryptoWallet", on_delete=models.CASCADE, related_name="ledger_entries")
    side    = models.CharField(max_length=6, choices=Side.choices)
    kind    = models.CharField(max_length=32, choices=Kind.choices)
    currency= models.CharField(max_length=4)
    amount_micros = models.BigIntegerField()
    balance_after_micros = models.BigIntegerField()
    reference = models.CharField(max_length=128, blank=True, db_index=True)
    external_tx_hash = models.CharField(max_length=66, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


    class Meta:
        indexes = [
            models.Index(fields=["reference"], name="idx_ledger_reference"),
            models.Index(fields=["user", "wallet", "created_at"]),
            models.Index(fields=["reference"]),
            models.Index(fields=["kind", "created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["wallet", "kind", "reference"],
                condition=~Q(reference=""),
                name="uniq_ledger_wallet_kind_ref_nonempty",
            ),
        ]


    def __str__(self):
        sign = "+" if self.side == self.Side.CREDIT else "-"
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {self.kind} {sign}{self.amount_micros}μ {self.currency}"


class DepositIntent(models.Model):

    class Status(models.TextChoices):
        ACTIVE   = "ACTIVE"
        CREDITED = "CREDITED"
        EXPIRED  = "EXPIRED"
        CANCELED = "CANCELED"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="deposit_intents")
    currency = models.CharField(max_length=16, choices=Currency.choices)
    amount_micros = models.BigIntegerField()
    credited_at = models.DateTimeField(null=True, blank=True)


    comment = models.CharField(max_length=64)
    pay_to = models.CharField(max_length=128)

    started_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()

    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    matched_tx_ref = models.CharField(max_length=128, blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Purpose(models.TextChoices):
        DEPOSIT = "DEPOSIT"
        TON_QUOTE = "TON_QUOTE"

    purpose = models.CharField(
        max_length=16,
        choices=Purpose.choices,
        default=Purpose.DEPOSIT,
        db_index=True,
    )

    product_ct = models.ForeignKey(
        ContentType, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    product_id = models.PositiveIntegerField(null=True, blank=True)

    base_amount_usdt_micros = models.BigIntegerField(null=True, blank=True)
    ton_usdt_rate_snapshot = models.DecimalField(
        max_digits=20, decimal_places=10, null=True, blank=True
    )
    premium_bps = models.IntegerField(null=True, blank=True)


    class Meta:
        indexes = [
            models.Index(fields=["currency", "status", "expires_at"]),
            models.Index(fields=["currency", "comment"]),
            models.Index(fields=["user", "created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(fields=["currency", "comment"], name="uniq_deposit_comment_per_currency"),
            models.CheckConstraint(condition=Q(amount_micros__gt=0), name="deposit_amount_gt_0"),
        ]

    def __str__(self):
        return f"[{self.currency}] {self.user_id} {self.amount_micros} {self.status} {self.comment}"



class Escrow(models.Model):
    class Status(models.TextChoices):
        HELD      = "HELD", "Held"
        RELEASED  = "RELEASED", "Released"
        REFUNDED  = "REFUNDED", "Refunded"
        DISPUTED  = "DISPUTED", "Disputed"

    order_ct   = models.ForeignKey(ContentType, on_delete=models.CASCADE, db_index=True)
    order_id   = models.PositiveIntegerField(db_index=True)
    order_obj  = GenericForeignKey('order_ct', 'order_id')

    amount_micros = models.BigIntegerField()  # >= 0

    buyer   = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='escrows_as_buyer')
    seller  = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='escrows_as_seller')

    buyer_address  = models.CharField(max_length=64, blank=True, null=True, db_index=True)
    seller_address = models.CharField(max_length=64, blank=True, null=True, db_index=True)

    status  = models.CharField(max_length=16, choices=Status.choices, default=Status.HELD, db_index=True)
    held_at = models.DateTimeField(auto_now_add=True)
    auto_release_at = models.DateTimeField(db_index=True)
    released_at = models.DateTimeField(null=True, blank=True)

    currency = models.CharField(max_length=4, choices=Currency.choices, db_index=True)

    dispute_reason = models.TextField(blank=True, default="")
    dispute_created_at = models.DateTimeField(null=True, blank=True)
    moderator_approved_refund = models.BooleanField(default=False)

    disputed = models.BooleanField(default=False, db_index=True)
    moderator_locked = models.BooleanField(default=False, db_index=True)

    inventory_reserved = models.BooleanField(default=False, db_index=True)

    idempotency_key = models.CharField(max_length=64, unique=True)

    external_order_id = models.CharField(max_length=66, blank=True, null=True, db_index=True)
    deposit_tx  = models.CharField(max_length=66, blank=True, null=True, db_index=True)
    release_tx  = models.CharField(max_length=66, blank=True, null=True, db_index=True)
    refund_tx   = models.CharField(max_length=66, blank=True, null=True, db_index=True)
    refunded_at = models.DateTimeField(null=True, blank=True)

    last_chain_tx_hash = models.CharField(max_length=66, blank=True, null=True, db_index=True)

    payment_ref = models.CharField(
        max_length=40,
        blank=True,
        default="",
        db_index=True,
        help_text="Сквозной идентификатор платежа (дублируется из заказа для быстрых фильтров)"
    )

    class Meta:
        unique_together = [('order_ct', 'order_id')]
        indexes = [
            models.Index(fields=['order_ct', 'order_id', 'status']),
            models.Index(fields=['auto_release_at']),
            models.Index(fields=['external_order_id']),
            models.Index(fields=['status', 'disputed', 'moderator_locked', 'auto_release_at']),
        ]

    def mark_disputed(self, reason: str = ""):
        self.disputed = True
        self.moderator_locked = True
        if reason:
            self.dispute_reason = reason[:2000]
        self.dispute_created_at = timezone.now()
        self.save(update_fields=["disputed", "moderator_locked", "dispute_reason", "dispute_created_at"])

    def mark_released(self, tx_hash=None, when=None):
        if self.status == self.Status.REFUNDED or self.refunded_at:
            raise ValueError("Cannot release: escrow already refunded")
        if tx_hash: 
            self.release_tx = tx_hash
        self.status = self.Status.RELEASED
        if when: 
            self.released_at = when
        self.save(update_fields=['release_tx', 'status', 'released_at'])

    def mark_refunded(self, tx_hash=None, when=None):
        if self.status == self.Status.RELEASED or self.released_at:
            raise ValueError("Cannot refund: escrow already released")
        if tx_hash:
            self.refund_tx = tx_hash
        self.status = self.Status.REFUNDED
        if when:
            self.refunded_at = when
        self.save(update_fields=['refund_tx', 'status', 'refunded_at'])

    @property
    def seconds_to_autorelease(self) -> int | None:
        if not self.auto_release_at:
            return None
        delta = (self.auto_release_at - timezone.now()).total_seconds()
        return max(int(delta), 0)


class WithdrawRequest(models.Model):
    class Status(models.TextChoices):
        PENDING_REVIEW = "PENDING_REVIEW", "Pending review"
        APPROVED       = "APPROVED", "Approved"
        REJECTED       = "REJECTED", "Rejected"
        SENT           = "SENT", "Sent"
        CONFIRMED      = "CONFIRMED", "Confirmed"
        FAILED         = "FAILED", "Failed"
        CANCELED       = "CANCELED", "Canceled"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="withdraw_requests")
    currency = models.CharField(max_length=4, choices=Currency.choices)

    amount_micros = models.BigIntegerField()
    amount = models.DecimalField(max_digits=30, decimal_places=18, default=0)

    to_address = models.CharField(max_length=128)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.PENDING_REVIEW, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)

    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="approved_withdrawals"
    )
    approved_at = models.DateTimeField(null=True, blank=True)

    sent_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    tx_ref = models.CharField(max_length=128, blank=True, default="")
    rejection_reason = models.TextField(blank=True, default="")

    hold_ref = models.CharField(max_length=64, blank=True, default="", db_index=True)
    refund_ref = models.CharField(max_length=64, blank=True, default="", db_index=True)
    out_ref = models.CharField(max_length=64, blank=True, default="", db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "currency", "created_at"]),
            models.Index(fields=["status", "created_at"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(amount_micros__gt=0), name="withdraw_amount_gt_0"),
            models.CheckConstraint(condition=~Q(to_address=""), name="withdraw_to_address_not_empty"),

            models.UniqueConstraint(
                fields=["hold_ref"],
                condition=~Q(hold_ref=""),
                name="uniq_withdraw_hold_ref_nonempty",
            ),
            models.UniqueConstraint(
                fields=["refund_ref"],
                condition=~Q(refund_ref=""),
                name="uniq_withdraw_refund_ref_nonempty",
            ),
            models.UniqueConstraint(
                fields=["out_ref"],
                condition=~Q(out_ref=""),
                name="uniq_withdraw_out_ref_nonempty",
            ),
        ]

    def __str__(self):
        return f"WithdrawRequest#{self.pk} {self.user_id} {self.currency} {self.amount_micros} {self.status}"



class AuditEvent(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80)
    object_type = models.CharField(max_length=80, blank=True, default="")
    object_id = models.CharField(max_length=64, blank=True, default="")
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True, default="")
    meta = models.JSONField(default=dict, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["created_at"]),
            models.Index(fields=["action"]),
            models.Index(fields=["actor"]),
        ]


