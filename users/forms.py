from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth import get_user_model, authenticate
from django.contrib.auth.backends import ModelBackend
from .models import TextProduct, Currency
import bleach, json
from django.forms import modelformset_factory
import re
from PIL import Image
from io import BytesIO
from django.core.files.uploadedfile import InMemoryUploadedFile
from django.core.exceptions import ValidationError

from django.forms.widgets import HiddenInput
from django.utils.translation import gettext_lazy as _

from django.core.validators import MinValueValidator, MaxValueValidator
from decimal import Decimal
from django.db.models import Q

from .services.profile_backgrounds import user_can_use_background
from .services.profile_themes import user_can_use_theme

from .models import (
    Artwork, Lesson, Profile, 
    ArtworkImage, GiftTemplate, 
    ProfileBackgroundTheme,
    ProfileTheme, Report,
)

CustomUser = get_user_model()

SEPARATOR = "\n\n---PAGEBREAK---\n\n"

NSFW_CATEGORY_VALUES = {
    "manipulation_systems", "social_engineering", "control_influence",
    "disruptive_thinking", "mass_control_structures", "cognitive_traps",
    "erotica_psychosexual", "provocative_literature", "power_domination_psych",
    "intimate_manifestos", "corporeality_borders",
}

BLEACH_ALLOWED_TAGS = set(bleach.sanitizer.ALLOWED_TAGS).union({"p", "br", "strong", "em", "ul", "li", "a"})
BLEACH_ALLOWED_ATTRS = {"a": ["href", "title", "rel", "target"]}
BLEACH_ALLOWED_PROTOCOLS = {"http", "https", "mailto"}


def _normalize_uploaded_raster(uploaded_file, *, max_bytes: int, max_pixels: int, out_format: str = "JPEG"):
    if not uploaded_file:
        return uploaded_file

    if uploaded_file.size > max_bytes:
        raise ValidationError(
            _("Максимальный размер файла — %(size)d МБ.") % {
                "size": max_bytes // (1024 * 1024)
            }
        )

    valid_mime = {"image/jpeg", "image/png"}
    if getattr(uploaded_file, "content_type", None) not in valid_mime:
        raise ValidationError(_("Допустим только JPEG или PNG."))

    try:
        uploaded_file.seek(0)
        img = Image.open(uploaded_file)
        img.verify()
    except Exception:
        raise ValidationError(_("Файл повреждён или не является корректным изображением."))

    try:
        uploaded_file.seek(0)
        img = Image.open(uploaded_file)
        img.load()
    except Exception:
        raise ValidationError(_("Не удалось прочитать изображение."))

    if img.width * img.height > max_pixels:
        raise ValidationError(_("Слишком большое разрешение изображения."))

    img = img.convert("RGB")

    out = BytesIO()
    if out_format.upper() == "JPEG":
        img.save(out, format="JPEG", quality=92, optimize=True)
        ext = "jpg"
        content_type = "image/jpeg"
    else:
        img.save(out, format="PNG", optimize=True)
        ext = "png"
        content_type = "image/png"

    out.seek(0)

    base_name = getattr(uploaded_file, "name", "image")
    safe_base = re.sub(r"[^A-Za-z0-9._-]+", "_", base_name.rsplit(".", 1)[0])[:80] or "image"

    normalized = InMemoryUploadedFile(
        file=out,
        field_name=getattr(uploaded_file, "field_name", None),
        name=f"{safe_base}.{ext}",
        content_type=content_type,
        size=out.getbuffer().nbytes,
        charset=None,
    )
    return normalized


class CustomUserCreationForm(UserCreationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({'class': 'form-control'})

    class Meta:
        model = CustomUser
        fields = ['username', 'email', 'password1', 'password2']
        
    cf_turnstile_response = forms.CharField(
        widget=forms.HiddenInput(),
        required=True
    )
    
    def clean_email(self):
        email = self.cleaned_data.get("email", "") or ""
        email = email.strip().lower()
        if CustomUser.objects.filter(email=email).exists():
            raise forms.ValidationError(_("Пользователь с таким email уже существует."))
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"].strip().lower()
        if commit:
            user.save()
        return user


class EmailBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        email = kwargs.get('email', username)
        try:
            user = CustomUser.objects.get(email=email.strip().lower())
        except CustomUser.DoesNotExist:
            return None
        if user.check_password(password):
            return user
        return None


class CustomAuthenticationForm(AuthenticationForm):
    email = forms.EmailField(label=_("Email"), required=True)
    password = forms.CharField(label=_("Пароль"), widget=forms.PasswordInput, required=True)

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        super().__init__(request, *args, **kwargs)
        if 'username' in self.fields:
            del self.fields['username']
        for field in self.fields.values():
            field.widget.attrs.update({'class': 'form-control'})
        self.fields['email'].widget.attrs['placeholder'] = _("Введите email")
        self.fields['password'].widget.attrs['placeholder'] = _("Введите пароль")

    def clean(self):
        email = self.cleaned_data.get('email')
        password = self.cleaned_data.get('password')

        if email and password:
            email = email.strip().lower()
            self.user_cache = authenticate(self.request, email=email, password=password)
            if self.user_cache is None:
                self.add_error(None, _("Неверный email или пароль."))
                return self.cleaned_data
            else:
                self.confirm_login_allowed(self.user_cache)
        return self.cleaned_data

    def get_user(self):
        return self.user_cache



class ProfileEditForm(forms.ModelForm):
    display_name = forms.CharField(
        label=_("Отображаемое имя"),
        max_length=150,
        required=False,
    )
    bio = forms.CharField(
        label=_("Описание профиля"),
        max_length=150,
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    class Meta:
        model = CustomUser
        fields = ["username", "profile_image"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        profile = getattr(self.instance, "profile", None)
        if profile:
            self.fields["display_name"].initial = profile.display_name
            self.fields["bio"].initial = profile.bio

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip()
        qs = CustomUser.objects.filter(username__iexact=username).exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(_("Пользователь с таким именем уже существует."))
        return username

    def save(self, commit=True):
        user = super().save(commit=False)

        if commit:
            user.save()

        profile, _ = Profile.objects.get_or_create(user=user)
        profile.display_name = (self.cleaned_data.get("display_name") or "").strip()
        profile.bio = (self.cleaned_data.get("bio") or "").strip()

        if commit:
            profile.save(update_fields=["display_name", "bio"])

        return user


FIXED_COLORS = [
    "#4086f7", "#f05522", "#f0224b", "#752938",
    "#29752e", "#62bd68", "#8abfbb", "#bfb48a",
    "#cc0e11", "#1d172b", "#806a76", "#cadbc8",
]


class ProfileThemeForm(forms.ModelForm):
    bg_color = forms.ChoiceField(
        choices=[(c, c) for c in FIXED_COLORS],
        required=False,
        widget=forms.RadioSelect,
    )

    active_background = forms.ModelChoiceField(
        queryset=ProfileBackgroundTheme.objects.none(),
        required=False,
        empty_label=_("Без дополнительного фона"),
        widget=forms.RadioSelect,
    )

    class Meta:
        model = Profile
        fields = ["bg_color", "active_theme", "active_background"]

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

        self.fields["active_background"].queryset = ProfileBackgroundTheme.objects.filter(
            is_active=True,
            is_selectable=True,
        ).order_by("sort_order", "id")

        self.fields["active_theme"].queryset = ProfileTheme.objects.filter(
            is_active=True,
            is_selectable=True,
        ).order_by("sort_order", "id")


    def clean_active_theme(self):
        theme = self.cleaned_data.get("active_theme")
        if not theme:
            return None

        if not self.user:
            raise forms.ValidationError(_("Пользователь не определён."))

        if not user_can_use_theme(self.user, theme):
            raise forms.ValidationError(_("Эта тема вам недоступна."))

        return theme

    def clean_active_background(self):
        bg = self.cleaned_data.get("active_background")
        if not bg:
            return None

        if not self.user:
            raise forms.ValidationError(_("Пользователь не определён."))

        if not user_can_use_background(self.user, bg):
            raise forms.ValidationError(_("Этот фон вам недоступен."))

        return bg

    def clean_bg_color(self):
        value = (self.cleaned_data.get("bg_color") or "").strip()
        return value or "#3498db"



class ProfileBackgroundApplyForm(forms.Form):
    background_id = forms.IntegerField(min_value=1)


class TextProductForm(forms.ModelForm):
 
    title = forms.CharField(
        min_length=5, max_length=60,
        widget=forms.TextInput(attrs={
            'placeholder': _('Название продукта'),
            'minlength': '5', 'maxlength': '60'
        }),
        label=_("Название")
    )
    description = forms.CharField(
        min_length=10, max_length=300,
        widget=forms.Textarea(attrs={
            'rows': 3,
            'placeholder': _('Краткое описание (10–300 симв.)'),
            'minlength': '10', 'maxlength': '300'
        }),
        label=_("Краткое описание")
    )
    content = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 15, 'cols': 80}),
        label=_("Контент продукта")
    )
    currency = forms.ChoiceField(
        choices=TextProduct._meta.get_field('currency').choices,
        widget=forms.Select(attrs={'id': 'id_currency'}),
        initial=TextProduct._meta.get_field('currency').default
    )

    price = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[
            MinValueValidator(0),
            MaxValueValidator(Decimal('10000000.00'))
        ],
        widget=forms.NumberInput(attrs={
            'min': '0',
            'max': '10000000',
            'step': '0.01',
            'class': 'form-control',
        }),
        help_text=_("От 0 до 10 000 000.00, не более двух знаков после точки")
    )

    pages = forms.IntegerField(
        min_value=1, max_value=100,
        label=_("Страницы")
    )

    keywords = forms.CharField(
        required=False,
        label=_("Теги"),
        help_text=_("Введите теги через #, не больше 10")
    )

    author_confirms_responsibility = forms.BooleanField(
        required=True,
        label=_(
            "Я подтверждаю, что полностью несу ответственность за содержание "
            "и последствия публикации данного продукта, включая соблюдение "
            "законодательства и правил платформы Ospyral."
        ),
        error_messages={
            "required": _(
                "Чтобы продолжить, подтвердите, что вы несёте ответственность "
                "за содержание продукта."
            ),
        },
    )

    author_confirms_originality = forms.BooleanField(
        required=True,
        label=_(
            "Я подтверждаю, что размещаемый продукт является оригинальным "
            "или используется на законных основаниях и не нарушает авторские "
            "и смежные права третьих лиц."
        ),
        error_messages={
            "required": _(
                "Чтобы продолжить, подтвердите оригинальность продукта и отсутствие "
                "нарушения авторских прав."
            ),
        },
    )
    pages_meta = forms.CharField(required=False, widget=forms.HiddenInput())
    
    class Meta:
        model = TextProduct
        fields = ['title', 'description', 'category', 'keywords', 'currency', 'price', 'pages', 'content', 'pages_meta']

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

        profile = getattr(user, "profile", None) if user else None
        nsfw_allowed = bool(
            profile and profile.show_nsfw and profile.nsfw_age_confirmed
        )

        filtered_choices = []
        for item in self.fields["category"].choices:
            if isinstance(item[1], (list, tuple)):
                group_label = item[0]
                group_items = []
                for value, label in item[1]:
                    if value in NSFW_CATEGORY_VALUES and not nsfw_allowed:
                        continue
                    group_items.append((value, label))
                if group_items:
                    filtered_choices.append((group_label, group_items))
            else:
                value, label = item
                if value in NSFW_CATEGORY_VALUES and not nsfw_allowed:
                    continue
                filtered_choices.append((value, label))

        self.fields["category"].choices = filtered_choices

    def clean_content(self):
        content = self.cleaned_data.get("content", "") or ""

        clean_content = bleach.clean(
            content,
            tags=BLEACH_ALLOWED_TAGS,
            attributes=BLEACH_ALLOWED_ATTRS,
            protocols=BLEACH_ALLOWED_PROTOCOLS,
            strip=True,
            strip_comments=True,
        )

        from bleach.linkifier import Linker

        def add_target_rel(attrs, new=False):
            href = (attrs.get((None, "href"), "") or "").strip()

            # дополнительная страховка от странных схем
            lowered = href.lower()
            if lowered.startswith(("javascript:", "data:", "vbscript:", "file:")):
                attrs.pop((None, "href"), None)
                attrs.pop((None, "title"), None)

            attrs[(None, "target")] = "_blank"

            existing_rel = attrs.get((None, "rel"), "") or ""
            tokens = set(filter(None, existing_rel.split()))
            tokens.update({"nofollow", "noopener", "noreferrer"})
            attrs[(None, "rel")] = " ".join(sorted(tokens))
            return attrs

        linker = Linker(
            callbacks=[add_target_rel],
            skip_tags={"pre", "code"},
            parse_email=False,
        )
        clean_content = linker.linkify(clean_content)

        if len(clean_content) > 200_000:
            self._warn_long_content = True

        return clean_content

    BASE_PAGE_CAPACITY = 2500
    CAPACITY_STEP = 2500
    MAX_PAGE_CAPACITY = 10000
    TOTAL_SLOTS_LIMIT = 100


    def _clamp_capacity(self, value):
        try:
            n = int(value)
        except (TypeError, ValueError):
            n = self.BASE_PAGE_CAPACITY

        n = max(self.BASE_PAGE_CAPACITY, min(self.MAX_PAGE_CAPACITY, n))
        n = round(n / self.CAPACITY_STEP) * self.CAPACITY_STEP
        return int(n)


    def _page_slots(self, capacity):
        return max(1, int(self._clamp_capacity(capacity) / self.BASE_PAGE_CAPACITY))


    def _split_pages(self, content: str):
        if not content:
            return [""]
        parts = content.split(SEPARATOR)
        return parts if parts else [""]


    def _parse_pages_meta(self, actual_pages: int):
        raw = (self.cleaned_data.get("pages_meta") or "").strip()
        parsed = []

        if raw:
            try:
                data = json.loads(raw)
                if isinstance(data, list):
                    parsed = data
            except Exception:
                parsed = []

        normalized = []
        for i in range(actual_pages):
            item = parsed[i] if i < len(parsed) and isinstance(parsed[i], dict) else {}
            normalized.append({
                "align": str(item.get("align") or "left"),
                "fontSize": str(item.get("fontSize") or "16"),
                "capacity": self._clamp_capacity(item.get("capacity")),
            })

        return normalized

    def clean(self):
        cleaned = super().clean()
        currency = cleaned.get('currency')
        price    = cleaned.get('price')
        pages    = cleaned.get('pages')
        content  = cleaned.get('content') or ''

        actual_pages = len(content.split(SEPARATOR)) if content else 1
        if actual_pages < 1:
            actual_pages = 1

        if not (1 <= actual_pages <= 100):
            self.add_error('pages', _('Количество страниц должно быть от 1 до 100.'))
        if pages != actual_pages:
            cleaned['pages'] = actual_pages
            pages = actual_pages

        page_texts = self._split_pages(content)
        actual_pages = len(page_texts) if page_texts else 1

        meta = self._parse_pages_meta(actual_pages)

        used_slots = sum(self._page_slots(m["capacity"]) for m in meta)
        if used_slots > self.TOTAL_SLOTS_LIMIT:
            self.add_error(
                'pages',
                _('Превышен общий лимит: %(used)s / %(limit)s слотов.') % {
                    'used': used_slots,
                    'limit': self.TOTAL_SLOTS_LIMIT,
                }
            )

        for idx, txt in enumerate(page_texts):
            cap = meta[idx]["capacity"]
            if len(txt or "") > cap:
                self.add_error(
                    'content',
                    _('Страница %(page)s превышает лимит: %(current)s / %(limit)s символов.') % {
                        'page': idx + 1,
                        'current': len(txt),
                        'limit': cap,
                    }
                )
                break

        self._normalized_pages_meta = meta

        if currency == Currency.USDT and price is not None and price < 5:
            self.add_error('price', _('Минимальная цена в USDT — 5.'))



        raw = (cleaned.get('keywords') or '').strip()
        tokens = re.findall(r"[A-Za-zА-Яа-я0-9_]{3,30}", raw.replace("#", " "))

        tags = []
        seen = set()
        for t in tokens:
            t = t.lower()
            if t not in seen:
                seen.add(t)
                tags.append(t)

        if len(tags) > 10:
            self.add_error('keywords', _('Не более 10 тегов.'))

        self._parsed_tags = tags


        category = cleaned.get("category")
        is_nsfw_category = bool(category in NSFW_CATEGORY_VALUES)

        profile = getattr(self.user, "profile", None) if self.user else None
        nsfw_allowed = bool(
            profile and profile.show_nsfw and profile.nsfw_age_confirmed
        )

        if is_nsfw_category:
            if not nsfw_allowed:
                self.add_error(
                    "category",
                    _("Чтобы выбрать категорию 18+, сначала включите отображение взрослого контента и подтвердите возраст в настройках.")
                )
            self.instance.nsfw = True

            if currency != Currency.OSP:
                self.add_error(
                    "currency",
                    _("Продукты с NSFW-контентом могут продаваться только за внутреннюю валюту OSP.")
                )
        else:
            self.instance.nsfw = False


        return cleaned



    def save(self, commit=True, owner=None):
        instance = super(TextProductForm, self).save(commit=False)
        content = self.cleaned_data.get('content', '')
        instance.encrypted_content = instance.encrypt_content(content)

        if owner:
            instance.owner = owner

        tags = getattr(self, "_parsed_tags", None)
        if tags is not None:
            instance.keywords = ",".join(tags)

        instance.nsfw = getattr(self.instance, "nsfw", instance.nsfw)

        meta = getattr(self, "_normalized_pages_meta", None)
        if meta is not None and hasattr(instance, "pages_meta"):
            instance.pages_meta = meta

        if commit:
            instance.save()
            self.save_m2m()

        return instance

class ArtworkForm(forms.ModelForm):

    crop_x = forms.IntegerField(required=False, widget=forms.HiddenInput)
    crop_y = forms.IntegerField(required=False, widget=forms.HiddenInput)
    crop_size = forms.IntegerField(required=False, widget=forms.HiddenInput)
    crop_display_w = forms.IntegerField(required=False, widget=forms.HiddenInput)
    crop_display_h = forms.IntegerField(required=False, widget=forms.HiddenInput)

    title = forms.CharField(
        min_length=1, max_length=28,
        widget=forms.TextInput(attrs={'maxlength': '28'}),
        label=_("Название")
    )
    description = forms.CharField(
        min_length=10, max_length=300,
        required=False,
        widget=forms.Textarea(attrs={'rows': 3, 'maxlength': '300'}),
        label=_("Описание")
    )

    available_copies = forms.IntegerField(
        min_value=1,
        max_value=4000,
        initial=1,
        label=_("Количество копий"),
        help_text=_("Количество копий для продажи")
    )

    keywords = forms.CharField(
        required=False,
        label=_("Теги"),
        help_text=_("Введите до 10 тегов через #")
    )
    
    price = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'input price-input',
            'inputmode': 'decimal',
            'step': '0.01',
            'pattern': r'^\d{1,8}(\.\d{0,2})?$',
            'maxlength': '11',
            'placeholder': '0.00',
            'min': '0',
            'max': '10000000',
        }),
        label=_('Цена'),
        help_text=_('Только две цифры после точки (напр., 12.34)'),
    )

    currency = forms.ChoiceField(
        choices=Artwork._meta.get_field('currency').choices,
        initial=Artwork._meta.get_field('currency').default,
        widget=forms.RadioSelect,
        label=_("Валюта")
    )

    nsfw = forms.BooleanField(
        required=False,
        label=_("NSFW"),
        widget=forms.CheckboxInput(attrs={
            "class": "nsfw-checkbox",
        })
    )
    author_confirms_responsibility = forms.BooleanField(
        required=True,
        label=_(
            "Я подтверждаю, что полностью несу ответственность за содержание "
            "и распространение данного альбома изображений, включая соблюдение "
            "законодательства и правил платформы Ospyral."
        ),
        error_messages={
            "required": _(
                "Чтобы продолжить, подтвердите, что вы несёте ответственность "
                "за содержание альбома."
            ),
        },
    )

    author_confirms_originality = forms.BooleanField(
        required=True,
        label=_(
            "Я подтверждаю, что все загружаемые изображения являются оригинальными "
            "либо используются на законных основаниях и их публикация не нарушает "
            "авторские и смежные права третьих лиц."
        ),
        error_messages={
            "required": _(
                "Чтобы продолжить, подтвердите оригинальность изображений "
                "и отсутствие нарушения авторских прав."
            ),
        },
    )

    class Meta:
        model = Artwork
        fields = ['title', 'available_copies', 'description', 'keywords',
                  'category', 'currency', 'price', 'original_image', 'nsfw']

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

        profile = getattr(user, "profile", None) if user else None
        self.nsfw_allowed = bool(
            profile and profile.show_nsfw and profile.nsfw_age_confirmed
        )

    def clean_original_image(self):
        img = self.cleaned_data.get("original_image")
        return _normalize_uploaded_raster(
            img,
            max_bytes=10 * 1024 * 1024,
            max_pixels=30_000_000,
            out_format="JPEG",
        )

    def clean_keywords(self):
        tags_str = self.cleaned_data.get('keywords', '') or ''
        tags = re.findall(r'#([A-Za-zА-Яа-яЁё0-9_\\-]{3,30})', tags_str)

        if len(tags) > 10:
            raise forms.ValidationError(_('Не более 10 тегов.'))

        normalized = []
        for t in tags:
            t = t.strip().lower()
            if t not in normalized:
                normalized.append(t)

        return ','.join(normalized)

    def clean(self):
        cleaned = super().clean()
        nsfw = bool(cleaned.get("nsfw"))

        if nsfw and not getattr(self, "nsfw_allowed", False):
            self.add_error(
                "nsfw",
                _("Чтобы отметить артворк как 18+, сначала включите отображение взрослого контента и подтвердите возраст в настройках.")
            )
            nsfw = False
            cleaned["nsfw"] = False


        self.instance.nsfw = nsfw

        currency = cleaned.get("currency")
        price = cleaned.get("price")

        if nsfw and currency != Currency.OSP:
            self.add_error(
                "currency",
                _("NSFW-артворки могут продаваться только за внутреннюю валюту OSP.")
            )

        if currency == Currency.USDT and price is not None and price < Decimal("5.00"):
            self.add_error("price", _("Минимальная цена при оплате в USDT — 5.00 USDT."))

        return cleaned
        
class ArtworkImageForm(forms.ModelForm):
    class Meta:
        model = ArtworkImage
        fields = ['image', 'order']
        widgets = {'order': HiddenInput()}

    def clean_image(self):
        image = self.cleaned_data.get("image")
        return _normalize_uploaded_raster(
            image,
            max_bytes=5 * 1024 * 1024,
            max_pixels=20_000_000,
            out_format="JPEG",
        )


    def save(self, commit=True):
        instance = super().save(commit=False)
        image = self.cleaned_data.get('image')
        if image:
            img = Image.open(image)
            max_width = 1200
            if img.width > max_width:
                ratio = max_width / float(img.width)
                new_height = int(img.height * ratio)
                img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

            buffer = BytesIO()
            fmt = 'JPEG' if image.content_type == 'image/jpeg' else 'PNG'

            if fmt == 'JPEG' and img.mode != 'RGB':
                img = img.convert('RGB')
            img.save(buffer, format=fmt, quality=80, optimize=True)
            buffer.seek(0)

            new_image = InMemoryUploadedFile(
                buffer,
                field_name='image',
                name=image.name,
                content_type=image.content_type,
                size=buffer.getbuffer().nbytes,
                charset=None
            )
            instance.image = new_image

        if commit:
            instance.save()
        return instance
    
ArtworkImageFormSet = modelformset_factory(
    ArtworkImage,
    form=ArtworkImageForm,
    fields=['image', 'order'],
    extra=0,
    max_num=10,
    validate_max=True,
    can_delete=True
)

class ArtworkUploadForm(forms.ModelForm):
    class Meta:
        model = Artwork
        fields = ['title', 'description', 'price', 'original_image']


class ArtworkCensorForm(forms.Form):
    censored_areas = forms.CharField(widget=forms.HiddenInput)


class LessonForm(forms.ModelForm):
    class Meta:
        model = Lesson
        fields = [
            'title', 'description', 'tags', 'price', 'session_count', 'duration',
            'start_time', 'cover_image', 'lesson_link', 'languages', 'difficulty_level',
            'category', 'instructor', 'max_students', 'is_live', 'resources_link', 'status'
        ]

    def clean_tags(self):
        raw = (self.cleaned_data.get('tags') or '').strip()
        tags = [t.strip().lower() for t in raw.split(',') if t.strip()]

        uniq = []
        for t in tags:
            if t not in uniq:
                uniq.append(t)

        if len(uniq) > 10:
            raise forms.ValidationError(_("Не более 10 тегов."))
        return ','.join(uniq)

    def clean_price(self):
        value = self.cleaned_data.get("price")
        if value is not None and value < 0:
            raise forms.ValidationError(_("Цена не может быть отрицательной."))
        return value


    def clean(self):
        cleaned = super().clean()

        max_students = cleaned.get("max_students")
        session_count = cleaned.get("session_count")
        duration = cleaned.get("duration")

        if max_students is not None and max_students <= 0:
            self.add_error("max_students", _("Количество мест должно быть больше 0."))

        if session_count is not None and session_count <= 0:
            self.add_error("session_count", _("Количество сессий должно быть больше 0."))

        if duration is not None and duration <= 0:
            self.add_error("duration", _("Длительность должна быть больше 0."))

        return cleaned


class ReportCreateForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ["reason_code", "message"]
        widgets = {
            "reason_code": forms.Select(attrs={"class": "form-control"}),
            "message": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 4,
                "maxlength": 1000,
                "placeholder": _("Кратко опишите проблему"),
            }),
        }
        labels = {
            "reason_code": _("Причина жалобы"),
            "message": _("Комментарий"),
        }

    def clean_message(self):
        value = (self.cleaned_data.get("message") or "").strip()
        if len(value) > 1000:
            raise forms.ValidationError(_("Комментарий слишком длинный."))
        return value



class DisputeOpenForm(forms.Form):
    order_type = forms.ChoiceField(
        choices=[
            ('text', _("Текстовый продукт")),
            ('art', _("Артворк")),
        ]
    )
    order_id = forms.IntegerField(min_value=1)
    reason = forms.CharField(
        min_length=10,
        max_length=399,
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': _('Опишите проблему')})
    )


class ConfirmPurchaseForm(forms.Form):
    agree = forms.BooleanField(
        required=True,
        label=_("Я подтверждаю покупку и согласен с Правилами и Политикой сайта")
    )


class AdminGiveGiftForm(forms.Form):
    template = forms.ModelChoiceField(
        queryset=GiftTemplate.objects.filter(is_active=True).order_by("rarity", "title"),
        label=_("Подарок"),
        help_text=_("Выберите один из существующих шаблонов подарков")
    )
    message = forms.CharField(
        label=_("Сообщение получателю"),
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text=_("Необязательное небольшое сообщение, которое увидит пользователь")
    )


class LanguageSettingsForm(forms.Form):
    language = forms.ChoiceField(choices=())

    def __init__(self, *args, languages=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["language"].choices = list(languages or [])


class PasswordConfirmationForm(forms.Form):
    confirm_password = forms.CharField(
        label=_("Подтверждение пароля"),
        widget=forms.PasswordInput,
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_confirm_password(self):
        value = self.cleaned_data["confirm_password"]
        if not self.user or not self.user.check_password(value):
            raise forms.ValidationError(_("Пароль указан неверно."))
        return value


class ChangePasswordSettingsForm(forms.Form):
    current_password = forms.CharField(label=_("Текущий пароль"), widget=forms.PasswordInput)
    new_password1 = forms.CharField(label=_("Новый пароль"), widget=forms.PasswordInput)
    new_password2 = forms.CharField(label=_("Повторите новый пароль"), widget=forms.PasswordInput)

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        value = self.cleaned_data["current_password"]
        if not self.user or not self.user.check_password(value):
            raise forms.ValidationError(_("Текущий пароль указан неверно."))
        return value

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("new_password1")
        p2 = cleaned.get("new_password2")

        if p1 and p2 and p1 != p2:
            raise forms.ValidationError(_("Новые пароли не совпадают."))

        if p1:
            from django.contrib.auth.password_validation import validate_password
            validate_password(p1, user=self.user)

        return cleaned


class EmailChangeStartForm(PasswordConfirmationForm):
    new_email = forms.EmailField(label=_("Новый email"))

    def clean_new_email(self):
        value = (self.cleaned_data.get("new_email") or "").strip().lower()
        if not value:
            raise forms.ValidationError(_("Укажите новый email."))

        if self.user and value == (self.user.email or "").strip().lower():
            raise forms.ValidationError(_("Это уже ваш текущий email."))

        qs = CustomUser.objects.filter(email__iexact=value)
        if self.user:
            qs = qs.exclude(pk=self.user.pk)
        if qs.exists():
            raise forms.ValidationError(_("Этот email уже используется другим аккаунтом."))

        return value



class NSFWSettingsForm(forms.Form):
    show_nsfw = forms.BooleanField(required=False)
    confirm_adult = forms.BooleanField(required=False)

    def __init__(self, *args, profile=None, **kwargs):
        self.profile = profile
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        show_nsfw = bool(cleaned.get("show_nsfw"))
        confirm_adult = bool(cleaned.get("confirm_adult"))

        already_confirmed = bool(
            self.profile and self.profile.nsfw_age_confirmed
        )

        if show_nsfw and not (confirm_adult or already_confirmed):
            raise forms.ValidationError(
                _("Чтобы включить NSFW, нужно подтвердить возраст 18+.")
            )

        return cleaned


class TOTPCodeForm(forms.Form):
    totp_code = forms.CharField(label=_("Код 2FA"), max_length=16)

    def clean_totp_code(self):
        value = (self.cleaned_data.get("totp_code") or "").strip().replace(" ", "")
        if not value:
            raise forms.ValidationError(_("Введите код 2FA."))
        return value


class TOTPDisableForm(PasswordConfirmationForm, TOTPCodeForm):
    pass


class LoginTOTPForm(TOTPCodeForm):
    remember_device = forms.BooleanField(required=False)


class RevokeSessionForm(forms.Form):
    session_id = forms.IntegerField(min_value=1)


class AccountDeletionRequestForm(forms.Form):
    confirm_password = forms.CharField(
        label=_("Подтверждение пароля"),
        widget=forms.PasswordInput,
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_confirm_password(self):
        value = self.cleaned_data["confirm_password"]
        if not self.user or not self.user.check_password(value):
            raise forms.ValidationError(_("Пароль указан неверно."))
        return value


class AccountDeletionConfirmForm(forms.Form):
    delete_code = forms.CharField(label=_("Код удаления"), max_length=6)

    def clean_delete_code(self):
        value = (self.cleaned_data.get("delete_code") or "").strip()
        if not value:
            raise forms.ValidationError(_("Введите код подтверждения удаления."))
        if not value.isdigit() or len(value) != 6:
            raise forms.ValidationError(_("Код должен состоять из 6 цифр."))
        return value