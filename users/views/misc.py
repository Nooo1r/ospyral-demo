from django.shortcuts import render, redirect

from django.utils import timezone

from ..forms import CustomUserCreationForm

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse

from ..context_processors import wallet_summary

def home_view(request):
    show_login_modal = True 
    show_register_modal = False 

    context = {
        'show_login_modal': show_login_modal,
        'show_register_modal': show_register_modal,
    }
    return render(request, 'home.html', context)

def test_form(request):
    form = CustomUserCreationForm()
    return render(request, 'test_form.html', {'form': form})

def rules_overview(request):
    return render(request, 'rules_overview.html')


def support(request):
    return render(request, 'support.html')


def about_us(request):
    return render(request, 'about_us.html')

def resume(request):
    return render(request, 'resume.html')


def banned_page(request):
    if not request.user.is_authenticated:
        return redirect("home")

    user = request.user

    if not user.is_banned:
        return redirect("home")

    if user.ban_until and timezone.now() >= user.ban_until:
        user.is_banned = False
        user.ban_reason = ""
        user.ban_until = None
        user.save(update_fields=["is_banned", "ban_reason", "ban_until"])
        return redirect("home")

    until = user.ban_until
    reason = (user.ban_reason or "").strip() or "Нарушение правил платформы"

    is_permanent = until is None
    seconds_left = None
    ban_until_iso = ""

    if until is not None:
        until_local = timezone.localtime(until)
        now_local = timezone.localtime(timezone.now())
        seconds_left = max(0, int((until_local - now_local).total_seconds()))
        ban_until_iso = until_local.isoformat()

    return render(
        request,
        "banned.html",
        {
            "reason": reason,
            "ban_until": timezone.localtime(until) if until else None,
            "ban_until_iso": ban_until_iso,
            "seconds_left": seconds_left,
            "is_permanent": is_permanent,
        },
        status=403,
    )


@login_required
def sidebar_wallet_summary_api(request):
    data = wallet_summary(request)

    return JsonResponse({
        "osp": str(data.get("sidebar_osp_balance") or 0),
        "ton": str(data.get("sidebar_ton_balance") or 0),
        "usdt": str(data.get("sidebar_usdt_balance") or 0),
    })
