from django.contrib import admin
from .models import Strategy


@admin.register(Strategy)
class StrategyAdmin(admin.ModelAdmin):
    list_display = ["name", "owner", "strategy_type", "market_type", "is_public", "is_active", "updated_at"]
    list_filter = ["strategy_type", "market_type", "is_public", "is_active"]
    search_fields = ["name", "owner__username"]
