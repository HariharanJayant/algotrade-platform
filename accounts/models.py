"""
Custom user model for the AlgoTrade platform.

We extend Django's AbstractUser rather than using a separate profile model
so that the user object carries the fields most frequently needed across
the app (paper trading balance, risk tolerance, verification status)
without extra joins.
"""

from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.urls import reverse


class User(AbstractUser):
    RISK_LOW = "low"
    RISK_MEDIUM = "medium"
    RISK_HIGH = "high"
    RISK_CHOICES = [
        (RISK_LOW, "Conservative"),
        (RISK_MEDIUM, "Balanced"),
        (RISK_HIGH, "Aggressive"),
    ]

    bio = models.TextField(blank=True, default="")
    avatar_initials = models.CharField(max_length=4, blank=True, default="")
    risk_tolerance = models.CharField(max_length=10, choices=RISK_CHOICES, default=RISK_MEDIUM)

    # Paper trading wallet. Live trading balances live with the broker and
    # are fetched live through the broker adapter -- we never mirror real
    # money balances in our own database.
    paper_balance = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("100000.00"))

    is_verified_trader = models.BooleanField(
        default=False,
        help_text="Verified traders can list paid strategies on the marketplace.",
    )

    email_notifications_enabled = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.username

    def get_absolute_url(self):
        return reverse("accounts:profile", kwargs={"username": self.username})

    def save(self, *args, **kwargs):
        if not self.avatar_initials and self.username:
            self.avatar_initials = self.username[:2].upper()
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        full = f"{self.first_name} {self.last_name}".strip()
        return full or self.username


class NotificationPreference(models.Model):
    """Per-user toggles for the kinds of alerts the platform can send."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_prefs")
    notify_on_trade_fill = models.BooleanField(default=True)
    notify_on_strategy_signal = models.BooleanField(default=True)
    notify_on_backtest_complete = models.BooleanField(default=False)
    notify_on_marketplace_activity = models.BooleanField(default=True)

    def __str__(self):
        return f"Notification prefs for {self.user.username}"
