from django.contrib import admin
from .models import BacktestResult


@admin.register(BacktestResult)
class BacktestResultAdmin(admin.ModelAdmin):
    list_display = ["strategy", "user", "symbol", "interval", "created_at"]
    list_filter = ["interval"]
    search_fields = ["symbol", "strategy__name", "user__username"]
