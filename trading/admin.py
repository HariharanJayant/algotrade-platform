from django.contrib import admin
from .models import Portfolio, Position, Order, BrokerConnection


@admin.register(Portfolio)
class PortfolioAdmin(admin.ModelAdmin):
    list_display = ["user", "is_live", "cash_balance"]
    list_filter = ["is_live"]


@admin.register(Position)
class PositionAdmin(admin.ModelAdmin):
    list_display = ["portfolio", "symbol", "quantity", "avg_entry_price"]


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["user", "symbol", "side", "quantity", "status", "is_automated", "created_at"]
    list_filter = ["side", "status", "is_automated"]
    search_fields = ["symbol", "user__username"]


@admin.register(BrokerConnection)
class BrokerConnectionAdmin(admin.ModelAdmin):
    list_display = ["user", "broker_name", "exchange_id", "is_live", "is_active"]
    list_filter = ["broker_name", "is_live", "is_active"]
