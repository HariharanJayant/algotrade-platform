from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User, NotificationPreference


@admin.register(User)
class AlgoUserAdmin(UserAdmin):
    list_display = ["username", "email", "paper_balance", "risk_tolerance", "is_verified_trader", "is_staff"]
    list_filter = ["risk_tolerance", "is_verified_trader", "is_staff", "is_active"]
    fieldsets = UserAdmin.fieldsets + (
        ("Trading profile", {
            "fields": ("bio", "risk_tolerance", "paper_balance", "is_verified_trader", "email_notifications_enabled"),
        }),
    )


@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = ["user", "notify_on_trade_fill", "notify_on_strategy_signal", "notify_on_backtest_complete"]
