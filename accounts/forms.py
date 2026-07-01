from django import forms
from django.contrib.auth.forms import UserCreationForm, UserChangeForm

from .models import User, NotificationPreference


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ["username", "email", "password1", "password2"]

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
            NotificationPreference.objects.get_or_create(user=user)
        return user


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "bio", "risk_tolerance", "email_notifications_enabled"]
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 4}),
        }


class NotificationPreferenceForm(forms.ModelForm):
    class Meta:
        model = NotificationPreference
        fields = [
            "notify_on_trade_fill",
            "notify_on_strategy_signal",
            "notify_on_backtest_complete",
            "notify_on_marketplace_activity",
        ]
