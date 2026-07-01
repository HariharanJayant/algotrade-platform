from django.conf import settings
from django.db import models

from .encryption import encrypt_secret, decrypt_secret


class Portfolio(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="portfolios")
    is_live = models.BooleanField(default=False)
    cash_balance = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ["user", "is_live"]

    def __str__(self):
        kind = "Live" if self.is_live else "Paper"
        return f"{kind} portfolio for {self.user.username}"

    @property
    def positions_value(self):
        return sum(p.market_value_estimate for p in self.positions.all())

    @property
    def total_equity_estimate(self):
        return float(self.cash_balance) + self.positions_value


class Position(models.Model):
    portfolio = models.ForeignKey(Portfolio, on_delete=models.CASCADE, related_name="positions")
    symbol = models.CharField(max_length=20)
    market_type = models.CharField(max_length=10, default="stock")
    quantity = models.FloatField(default=0)
    avg_entry_price = models.FloatField(default=0)
    opened_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ["portfolio", "symbol", "market_type"]

    def __str__(self):
        return f"{self.symbol} x{self.quantity} @ {self.avg_entry_price}"

    @property
    def market_value_estimate(self):
        # Cheap estimate using entry price; views/services refresh this
        # with live prices where needed (see broker_adapters.get_positions).
        return self.quantity * self.avg_entry_price


class Order(models.Model):
    SIDE_BUY = "buy"
    SIDE_SELL = "sell"
    SIDE_CHOICES = [(SIDE_BUY, "Buy"), (SIDE_SELL, "Sell")]

    STATUS_PENDING = "pending"
    STATUS_FILLED = "filled"
    STATUS_REJECTED = "rejected"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_FILLED, "Filled"),
        (STATUS_REJECTED, "Rejected"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="orders")
    portfolio = models.ForeignKey(Portfolio, on_delete=models.CASCADE, related_name="orders")
    strategy = models.ForeignKey("strategies.Strategy", null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")

    symbol = models.CharField(max_length=20)
    side = models.CharField(max_length=4, choices=SIDE_CHOICES)
    quantity = models.FloatField()
    order_type = models.CharField(max_length=10, default="market")

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_PENDING)
    broker_order_id = models.CharField(max_length=120, blank=True, default="")
    filled_price = models.FloatField(null=True, blank=True)
    filled_quantity = models.FloatField(null=True, blank=True)
    message = models.CharField(max_length=255, blank=True, default="")

    is_automated = models.BooleanField(default=False, help_text="True if placed by a strategy rather than manually.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.side.upper()} {self.quantity} {self.symbol} ({self.status})"


class BrokerConnection(models.Model):
    BROKER_PAPER = "paper"
    BROKER_ALPACA = "alpaca"
    BROKER_CCXT = "ccxt"
    BROKER_CHOICES = [
        (BROKER_PAPER, "Paper Trading (simulated)"),
        (BROKER_ALPACA, "Alpaca (stocks)"),
        (BROKER_CCXT, "Crypto Exchange via ccxt"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="broker_connections")
    broker_name = models.CharField(max_length=10, choices=BROKER_CHOICES, default=BROKER_PAPER)
    exchange_id = models.CharField(max_length=40, blank=True, default="",
                                    help_text="ccxt exchange id, e.g. 'binance', 'coinbase', 'kraken'")
    is_live = models.BooleanField(default=False, help_text="If false, trades a paper/sandbox account at the broker.")

    api_key_encrypted = models.TextField(blank=True, default="")
    api_secret_encrypted = models.TextField(blank=True, default="")

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ["user", "broker_name", "is_live"]

    def __str__(self):
        return f"{self.get_broker_name_display()} ({'live' if self.is_live else 'paper'}) for {self.user.username}"

    def set_api_key(self, raw_key: str):
        self.api_key_encrypted = encrypt_secret(raw_key)

    def set_api_secret(self, raw_secret: str):
        self.api_secret_encrypted = encrypt_secret(raw_secret)

    def get_api_key(self) -> str:
        return decrypt_secret(self.api_key_encrypted)

    def get_api_secret(self) -> str:
        return decrypt_secret(self.api_secret_encrypted)
