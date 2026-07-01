from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import render, redirect, get_object_or_404

from .forms import RegisterForm, ProfileUpdateForm, NotificationPreferenceForm
from .models import User, NotificationPreference


class AlgoLoginView(LoginView):
    template_name = "accounts/login.html"


class AlgoLogoutView(LogoutView):
    next_page = "accounts:login"


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard:index")

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Welcome to AlgoTrade! Your account has $100,000 in paper trading capital to start with.")
            return redirect("dashboard:index")
    else:
        form = RegisterForm()

    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile(request, username):
    profile_user = get_object_or_404(User, username=username)
    is_own_profile = request.user == profile_user
    context = {
        "profile_user": profile_user,
        "is_own_profile": is_own_profile,
    }
    return render(request, "accounts/profile.html", context)


@login_required
def edit_profile(request):
    if request.method == "POST":
        form = ProfileUpdateForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated.")
            return redirect("accounts:profile", username=request.user.username)
    else:
        form = ProfileUpdateForm(instance=request.user)

    return render(request, "accounts/edit_profile.html", {"form": form})


@login_required
def notification_settings(request):
    prefs, _ = NotificationPreference.objects.get_or_create(user=request.user)
    if request.method == "POST":
        form = NotificationPreferenceForm(request.POST, instance=prefs)
        if form.is_valid():
            form.save()
            messages.success(request, "Notification preferences saved.")
            return redirect("accounts:notification_settings")
    else:
        form = NotificationPreferenceForm(instance=prefs)

    return render(request, "accounts/notification_settings.html", {"form": form})
