from django.conf import settings
from django.db import models

from strategies.models import Strategy


class BacktestResult(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="backtests")
    strategy = models.ForeignKey(Strategy, on_delete=models.CASCADE, related_name="backtest_results")

    symbol = models.CharField(max_length=20)
    interval = models.CharField(max_length=5, default="1d")
    lookback_days = models.PositiveIntegerField(default=365)

    initial_capital = models.DecimalField(max_digits=14, decimal_places=2)
    commission_pct = models.FloatField(default=0.001)
    slippage_pct = models.FloatField(default=0.0005)
    position_size_pct = models.FloatField(default=0.95)
    stop_loss_pct = models.FloatField(null=True, blank=True)
    take_profit_pct = models.FloatField(null=True, blank=True)

    metrics = models.JSONField(default=dict)
    equity_curve = models.JSONField(default=list)
    trades = models.JSONField(default=list)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Backtest of {self.strategy.name} on {self.symbol} ({self.created_at:%Y-%m-%d})"

    @property
    def total_return_pct(self):
        return self.metrics.get("total_return_pct")

    @property
    def sharpe_ratio(self):
        return self.metrics.get("sharpe_ratio")
