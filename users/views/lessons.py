
from django.shortcuts import render, get_object_or_404, redirect

from django.db.models import Q
from django.core.paginator import Paginator

from django.contrib.auth.decorators import login_required
from decimal import Decimal
from django.contrib import messages

from .profile import notify_user
from ..models import Lesson, UserProductCooldown, Notification

from ..forms import LessonForm


COOLDOWN_ENABLED = True
def check_creation_cooldown(user):
    if getattr(user, 'is_staff', False):
        return (False, None)
    return UserProductCooldown.get_state(user)


@login_required
def lesson_academy(request):
    user = request.user

    q        = (request.GET.get('q') or '').strip()
    cat      = (request.GET.get('cat') or '').strip()
    lang     = (request.GET.get('lang') or '').strip()
    diff     = (request.GET.get('diff') or '').strip()
    live     = (request.GET.get('live') or '').strip()
    pmin_raw = (request.GET.get('price_min') or '').strip()
    pmax_raw = (request.GET.get('price_max') or '').strip()
    sort_ui  = (request.GET.get('sort') or 'new').strip()
    page_raw = (request.GET.get('page') or '1').strip()

    try:
        page_num = max(int(page_raw), 1)
    except ValueError:
        page_num = 1

    qs = (
        Lesson.objects
        .filter(status=Lesson.Status.PUBLISHED)
        .select_related('owner__profile')
    )

    if q:
        qs = qs.filter(
            Q(title__icontains=q) |
            Q(description__icontains=q) |
            Q(tags__icontains=q) |
            Q(instructor__icontains=q)
        )

    if cat:
        qs = qs.filter(category=cat)

    if lang:
        qs = qs.filter(languages__icontains=lang)

    if diff:
        qs = qs.filter(difficulty_level=diff)

    if live == 'live':
        qs = qs.filter(is_live=True)
    elif live == 'recorded':
        qs = qs.filter(is_live=False)

    def as_decimal(x):
        try:
            d = Decimal(str(x))
            return d if d >= 0 else None
        except Exception:
            return None

    pmin = as_decimal(pmin_raw)
    pmax = as_decimal(pmax_raw)

    if pmin is not None:
        qs = qs.filter(price__gte=pmin)
    if pmax is not None:
        qs = qs.filter(price__lte=pmax)

    if sort_ui == 'price_asc':
        qs = qs.order_by('price', '-created_at')
    elif sort_ui == 'price_desc':
        qs = qs.order_by('-price', '-created_at')
    elif sort_ui == 'rating':
        qs = qs.order_by('-rating', '-enrollment_count', '-created_at')
    elif sort_ui == 'popular':
        qs = qs.order_by('-enrollment_count', '-created_at')
    else:
        qs = qs.order_by('-created_at')

    categories_qs = (
        Lesson.objects
        .filter(status=Lesson.Status.PUBLISHED)
        .values_list('category', flat=True)
        .distinct()
        .order_by('category')
    )
    categories = [(c, c) for c in categories_qs if c]

    difficulties = list(Lesson.Difficulty.choices)

    paginator = Paginator(qs, 18)
    page = paginator.get_page(page_num)

    context = {
        'page': page,
        'lessons': page.object_list,

        'q': q,
        'cat': cat,
        'lang': lang,
        'diff': diff,
        'live': live,
        'pmin': pmin_raw,
        'pmax': pmax_raw,
        'sort': sort_ui,

        'categories': categories,
        'difficulties': difficulties,
    }
    return render(request, 'lesson_academy.html', context)


@login_required
def add_lesson(request):
    if request.method == 'POST':
        form = LessonForm(request.POST, request.FILES)
        if form.is_valid():
            lesson = form.save(commit=False)
            lesson.owner = request.user
            lesson.save()
            notify_user(
                user=request.user,
                request=request,
                title="Урок создан",
                message_text=f"Урок «{lesson.title}» успешно создан.",
                level=Notification.Level.SUCCESS,
                category=Notification.Category.SYSTEM,
                delivery_mode=Notification.DeliveryMode.BOTH,
                link="/lesson-academy/",
            )
            return redirect('lesson_academy')
    else:
        form = LessonForm()
    return render(request, 'add_lesson.html', {'form': form})


@login_required
def edit_lesson(request, lesson_id):
    lesson = get_object_or_404(Lesson, id=lesson_id, owner=request.user)
    if request.method == 'POST':
        form = LessonForm(request.POST, request.FILES, instance=lesson)
        if form.is_valid():
            form.save()
            notify_user(
                user=request.user,
                request=request,
                title="Урок обновлён",
                message_text=f"Урок «{lesson.title}» успешно обновлён.",
                level=Notification.Level.SUCCESS,
                category=Notification.Category.SYSTEM,
                delivery_mode=Notification.DeliveryMode.BOTH,
                link="/lesson-academy/",
            )
            return redirect('lesson_academy')
    else:
        form = LessonForm(instance=lesson)
    return render(request, 'lesson_form.html', {'form': form, 'mode': 'edit'})


@login_required
def enroll_lesson(request, lesson_id):
    lesson = get_object_or_404(Lesson, id=lesson_id, status=Lesson.Status.PUBLISHED)
    if lesson.max_students and lesson.enrollment_count >= lesson.max_students:
        messages.error(request, 'Все места заняты.')
        return redirect('lesson_academy')

    lesson.enrollment_count += 1
    lesson.save(update_fields=['enrollment_count'])
    notify_user(
        user=request.user,
        request=request,
        title="Запись на урок подтверждена",
        message_text=f"Вы успешно записались на урок: {lesson.title}.",
        level=Notification.Level.SUCCESS,
        category=Notification.Category.SYSTEM,
        delivery_mode=Notification.DeliveryMode.BOTH,
        link="/lesson-academy/",
    )

    if lesson.owner_id != request.user.id:
        notify_user(
            user=lesson.owner,
            title="Новая запись на урок",
            message_text=f"На ваш урок «{lesson.title}» записался новый пользователь.",
            level=Notification.Level.SUCCESS,
            category=Notification.Category.SYSTEM,
            delivery_mode=Notification.DeliveryMode.INBOX,
            link="/lesson-academy/",
        )

    return redirect('lesson_academy')

