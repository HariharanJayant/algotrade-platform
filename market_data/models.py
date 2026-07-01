from django.db import models


class Symbol(models.Model):
    MARKET_STOCK = "stock"
    MARKET_CRYPTO = "crypto"
    MARKET_CHOICES = [
        (MARKET_STOCK, "Stock"),
        (MARKET_CRYPTO, "Crypto"),
    ]

    ticker = models.CharField(max_length=20, db_index=True)
    market_type = models.CharField(max_length=10, choices=MARKET_CHOICES)
    name = models.CharField(max_length=120, blank=True, default="")
    exchange = models.CharField(max_length=40, blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ["ticker", "market_type"]
        ordering = ["ticker"]

    def __str__(self):
        return f"{self.ticker} ({self.get_market_type_display()})"


class OHLCVRecord(models.Model):
    """Cached price bars so we don't re-fetch from external APIs constantly."""

    INTERVAL_1M = "1m"
    INTERVAL_5M = "5m"
    INTERVAL_15M = "15m"
    INTERVAL_1H = "1h"
    INTERVAL_1D = "1d"
    INTERVAL_CHOICES = [
        (INTERVAL_1M, "1 Minute"),
        (INTERVAL_5M, "5 Minutes"),
        (INTERVAL_15M, "15 Minutes"),
        (INTERVAL_1H, "1 Hour"),
        (INTERVAL_1D, "1 Day"),
    ]

    symbol = models.ForeignKey(Symbol, on_delete=models.CASCADE, related_name="bars")
    interval = models.CharField(max_length=5, choices=INTERVAL_CHOICES, default=INTERVAL_1D)
    timestamp = models.DateTimeField(db_index=True)
    open = models.FloatField()
    high = models.FloatField()
    low = models.FloatField()
    close = models.FloatField()
    volume = models.FloatField(default=0)

    fetched_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ["symbol", "interval", "timestamp"]
        ordering = ["timestamp"]
        indexes = [
            models.Index(fields=["symbol", "interval", "timestamp"]),
        ]

    def __str__(self):
        return f"{self.symbol.ticker} {self.interval} @ {self.timestamp}"


class WatchlistItem(models.Model):
    from django.conf import settings as dj_settings

    user = models.ForeignKey(dj_settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="watchlist")
    symbol = models.ForeignKey(Symbol, on_delete=models.CASCADE, related_name="watchers")
    added_at = models.DateTimeField(auto_now_add=True)
    notes = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        unique_together = ["user", "symbol"]
        ordering = ["-added_at"]

    def __str__(self):
        return f"{self.user.username} watches {self.symbol.ticker}"
