from django.conf import settings
from django.db import models


class Strategy(models.Model):
    TYPE_SMA_CROSSOVER = "sma_crossover"
    TYPE_RSI_MEAN_REVERSION = "rsi_mean_reversion"
    TYPE_MACD_TREND = "macd_trend"
    TYPE_BOLLINGER_BREAKOUT = "bollinger_breakout"
    TYPE_CUSTOM_RULES = "custom_rules"
    TYPE_CHOICES = [
        (TYPE_SMA_CROSSOVER, "SMA Crossover"),
        (TYPE_RSI_MEAN_REVERSION, "RSI Mean Reversion"),
        (TYPE_MACD_TREND, "MACD Trend Following"),
        (TYPE_BOLLINGER_BREAKOUT, "Bollinger Band Breakout"),
        (TYPE_CUSTOM_RULES, "Custom Rule Set"),
    ]

    MARKET_STOCK = "stock"
    MARKET_CRYPTO = "crypto"
    MARKET_CHOICES = [
        (MARKET_STOCK, "Stock"),
        (MARKET_CRYPTO, "Crypto"),
    ]

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="strategies")
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    market_type = models.CharField(max_length=10, choices=MARKET_CHOICES, default=MARKET_STOCK)
    strategy_type = models.CharField(max_length=30, choices=TYPE_CHOICES, default=TYPE_SMA_CROSSOVER)

    # Free-form parameters specific to the strategy_type, e.g.
    # {"fast_window": 20, "slow_window": 50} for sma_crossover, or
    # {"rules": [...]} for custom_rules. Validated in engine.py.
    parameters = models.JSONField(default=dict, blank=True)

    default_symbol = models.CharField(max_length=20, blank=True, default="")

    is_public = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, help_text="Active strategies can run in paper/live trading.")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name_plural = "strategies"

    def __str__(self):
        return f"{self.name} ({self.get_strategy_type_display()})"

    def clone_for(self, user, new_name=None):
        return Strategy.objects.create(
            owner=user,
            name=new_name or f"{self.name} (copy)",
            description=self.description,
            market_type=self.market_type,
            strategy_type=self.strategy_type,
            parameters=self.parameters,
            default_symbol=self.default_symbol,
            is_public=False,
        )
