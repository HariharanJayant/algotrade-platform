from django.contrib import admin
from .models import StrategyListing, Subscription, Review


@admin.register(StrategyListing)
class StrategyListingAdmin(admin.ModelAdmin):
    list_display = ["headline", "strategy", "price", "is_free", "is_active", "subscriber_count"]
    list_filter = ["is_free", "is_active"]


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ["user", "listing", "active", "subscribed_at"]
    list_filter = ["active"]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ["listing", "user", "rating", "created_at"]
    list_filter = ["rating"]
