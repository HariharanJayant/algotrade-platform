from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator

from strategies.models import Strategy


class StrategyListing(models.Model):
    strategy = models.OneToOneField(Strategy, on_delete=models.CASCADE, related_name="listing")
    headline = models.CharField(max_length=160)
    summary = models.TextField()
    price = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    is_free = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.headline

    @property
    def subscriber_count(self):
        return self.subscriptions.filter(active=True).count()

    @property
    def average_rating(self):
        agg = self.reviews.aggregate(models.Avg("rating"))
        return round(agg["rating__avg"], 2) if agg["rating__avg"] else None


class Subscription(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscriptions")
    listing = models.ForeignKey(StrategyListing, on_delete=models.CASCADE, related_name="subscriptions")
    subscribed_at = models.DateTimeField(auto_now_add=True)
    active = models.BooleanField(default=True)

    class Meta:
        unique_together = ["user", "listing"]

    def __str__(self):
        return f"{self.user.username} -> {self.listing.headline}"


class Review(models.Model):
    listing = models.ForeignKey(StrategyListing, on_delete=models.CASCADE, related_name="reviews")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="strategy_reviews")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ["listing", "user"]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} rated {self.listing.headline}: {self.rating}/5"
