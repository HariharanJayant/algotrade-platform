from django.contrib import admin
from .models import Symbol, OHLCVRecord, WatchlistItem


@admin.register(Symbol)
class SymbolAdmin(admin.ModelAdmin):
    list_display = ["ticker", "market_type", "name", "exchange", "is_active"]
    list_filter = ["market_type", "is_active"]
    search_fields = ["ticker", "name"]


@admin.register(OHLCVRecord)
class OHLCVRecordAdmin(admin.ModelAdmin):
    list_display = ["symbol", "interval", "timestamp", "close", "volume"]
    list_filter = ["interval"]
    date_hierarchy = "timestamp"


@admin.register(WatchlistItem)
class WatchlistItemAdmin(admin.ModelAdmin):
    list_display = ["user", "symbol", "added_at"]
