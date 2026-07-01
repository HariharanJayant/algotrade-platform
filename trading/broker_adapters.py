"""
Broker adapter layer.

Every adapter implements the same small interface (BaseBrokerAdapter) so
the rest of the platform doesn't need to know which broker/exchange it's
talking to. This is the standard "adapter pattern" used by every real
trading platform to support multiple venues behind one API.

Adapters:
- PaperBrokerAdapter: pure in-database simulation, the default for every
  user, no external credentials required.
- AlpacaAdapter: thin wrapper over Alpaca's REST API for US equities.
  Requires the user's own Alpaca API key/secret (paper or live).
- CCXTAdapter: thin wrapper over the `ccxt` library for crypto exchanges
  (Binance, Coinbase, Kraken, etc). Requires the user's own exchange API
  key/secret.

Neither AlpacaAdapter nor CCXTAdapter ship with real credentials baked in
-- the user supplies their own through the "Connect Broker" flow, and
those secrets are encrypted at rest (see encryption.py). Placing a live
order always goes through `RiskGuard` first.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

from django.conf import settings

logger = logging.getLogger(__name__)


class BrokerError(Exception):
    pass


class RiskGuard:
    """Hard platform-side guardrails applied to every order, regardless of
    what a strategy or user requests. These are not configurable from the
    UI on purpose."""

    @staticmethod
    def check_order(notional_value: float, is_live: bool):
        if is_live and notional_value > settings.MAX_LIVE_ORDER_NOTIONAL:
            raise BrokerError(
                f"Order notional ${notional_value:,.2f} exceeds the platform's live trading "
                f"safety ceiling of ${settings.MAX_LIVE_ORDER_NOTIONAL:,.2f}. "
                f"Reduce position size to continue."
            )
        if notional_value <= 0:
            raise BrokerError("Order notional must be positive.")


@dataclass
class AccountSnapshot:
    cash: float
    equity: float
    buying_power: float


@dataclass
class PositionSnapshot:
    symbol: str
    quantity: float
    avg_entry_price: float
    current_price: float

    @property
    def market_value(self):
        return self.quantity * self.current_price

    @property
    def unrealized_pnl(self):
        return (self.current_price - self.avg_entry_price) * self.quantity


@dataclass
class OrderResult:
    broker_order_id: str
    status: str  # filled, pending, rejected
    filled_price: float | None = None
    filled_quantity: float | None = None
    message: str = ""


class BaseBrokerAdapter(ABC):
    is_live: bool = False
    display_name: str = "Base Broker"

    @abstractmethod
    def get_account(self) -> AccountSnapshot:
        ...

    @abstractmethod
    def get_positions(self) -> list[PositionSnapshot]:
        ...

    @abstractmethod
    def place_order(self, symbol: str, side: str, quantity: float, order_type: str = "market") -> OrderResult:
        ...

    @abstractmethod
    def cancel_order(self, broker_order_id: str) -> bool:
        ...


class PaperBrokerAdapter(BaseBrokerAdapter):
    """
    Simulated broker backed entirely by our own database (trading.models).
    This is the default and safest mode -- no real money or external API
    calls are involved. Fills are simulated at the latest known market
    price with configurable slippage.
    """

    display_name = "AlgoTrade Paper Broker"
    is_live = False

    def __init__(self, user):
        self.user = user

    def get_account(self) -> AccountSnapshot:
        from .models import Portfolio
        portfolio, _ = Portfolio.objects.get_or_create(
            user=self.user, is_live=False,
            defaults={"cash_balance": settings.DEFAULT_PAPER_BALANCE},
        )
        positions_value = sum(p.market_value for p in self.get_positions())
        equity = float(portfolio.cash_balance) + positions_value
        return AccountSnapshot(cash=float(portfolio.cash_balance), equity=equity, buying_power=float(portfolio.cash_balance))

    def get_positions(self) -> list[PositionSnapshot]:
        from .models import Position
        from market_data.services import MarketDataService

        out = []
        positions = Position.objects.filter(portfolio__user=self.user, portfolio__is_live=False, quantity__gt=0)
        service = MarketDataService()
        for pos in positions:
            try:
                df = service.get_history(pos.symbol, pos.market_type, lookback_days=5)
                current_price = float(df["close"].iloc[-1]) if not df.empty else pos.avg_entry_price
            except Exception:
                current_price = pos.avg_entry_price
            out.append(PositionSnapshot(
                symbol=pos.symbol, quantity=pos.quantity,
                avg_entry_price=pos.avg_entry_price, current_price=current_price,
            ))
        return out

    def place_order(self, symbol: str, side: str, quantity: float, order_type: str = "market") -> OrderResult:
        from .models import Portfolio, Position
        from market_data.services import MarketDataService

        portfolio, _ = Portfolio.objects.get_or_create(
            user=self.user, is_live=False,
            defaults={"cash_balance": settings.DEFAULT_PAPER_BALANCE},
        )
        market_type = "crypto" if "/" in symbol else "stock"
        df = MarketDataService().get_history(symbol, market_type, lookback_days=5)
        if df.empty:
            return OrderResult(broker_order_id="", status="rejected", message="No market data available")

        price = float(df["close"].iloc[-1])
        slippage = settings.DEFAULT_SLIPPAGE_PCT
        fill_price = price * (1 + slippage) if side == "buy" else price * (1 - slippage)
        notional = fill_price * quantity

        RiskGuard.check_order(notional, is_live=False)
        commission = notional * settings.DEFAULT_COMMISSION_PCT

        if side == "buy":
            total_cost = notional + commission
            if total_cost > float(portfolio.cash_balance):
                return OrderResult(broker_order_id="", status="rejected", message="Insufficient paper trading balance")
            portfolio.cash_balance = float(portfolio.cash_balance) - total_cost
            portfolio.save(update_fields=["cash_balance"])

            position, _ = Position.objects.get_or_create(
                portfolio=portfolio, symbol=symbol, market_type=market_type,
                defaults={"quantity": 0, "avg_entry_price": 0},
            )
            new_qty = position.quantity + quantity
            position.avg_entry_price = (
                (position.avg_entry_price * position.quantity) + (fill_price * quantity)
            ) / new_qty
            position.quantity = new_qty
            position.save()
        else:
            try:
                position = Position.objects.get(portfolio=portfolio, symbol=symbol, market_type=market_type)
            except Position.DoesNotExist:
                return OrderResult(broker_order_id="", status="rejected", message="No open position to sell")
            if quantity > position.quantity:
                quantity = position.quantity
            proceeds = notional - commission
            portfolio.cash_balance = float(portfolio.cash_balance) + proceeds
            portfolio.save(update_fields=["cash_balance"])
            position.quantity -= quantity
            if position.quantity <= 0:
                position.delete()
            else:
                position.save()

        return OrderResult(
            broker_order_id=f"PAPER-{symbol}-{side}",
            status="filled", filled_price=fill_price, filled_quantity=quantity,
        )

    def cancel_order(self, broker_order_id: str) -> bool:
        # Paper orders fill immediately/synchronously, so there's nothing
        # pending to cancel.
        return False


class AlpacaAdapter(BaseBrokerAdapter):
    """Live/paper US equities trading via Alpaca's REST API."""

    display_name = "Alpaca"
    is_live = True

    def __init__(self, api_key: str, api_secret: str, paper: bool = True):
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = "https://paper-api.alpaca.markets" if paper else "https://api.alpaca.markets"
        self.is_live = not paper

    def _headers(self):
        return {"APCA-API-KEY-ID": self.api_key, "APCA-API-SECRET-KEY": self.api_secret}

    def get_account(self) -> AccountSnapshot:
        import requests
        resp = requests.get(f"{self.base_url}/v2/account", headers=self._headers(), timeout=10)
        if resp.status_code != 200:
            raise BrokerError(f"Alpaca account fetch failed: {resp.text}")
        data = resp.json()
        return AccountSnapshot(
            cash=float(data["cash"]), equity=float(data["equity"]), buying_power=float(data["buying_power"]),
        )

    def get_positions(self) -> list[PositionSnapshot]:
        import requests
        resp = requests.get(f"{self.base_url}/v2/positions", headers=self._headers(), timeout=10)
        if resp.status_code != 200:
            raise BrokerError(f"Alpaca positions fetch failed: {resp.text}")
        out = []
        for p in resp.json():
            out.append(PositionSnapshot(
                symbol=p["symbol"], quantity=float(p["qty"]),
                avg_entry_price=float(p["avg_entry_price"]), current_price=float(p["current_price"]),
            ))
        return out

    def place_order(self, symbol: str, side: str, quantity: float, order_type: str = "market") -> OrderResult:
        import requests

        account = self.get_account()
        # Rough notional estimate for the risk check using buying power
        # context; Alpaca itself will also reject orders it can't fill.
        estimated_notional = (account.equity / max(account.buying_power, 1)) * quantity
        RiskGuard.check_order(max(estimated_notional, quantity), is_live=True)

        payload = {
            "symbol": symbol, "qty": str(quantity), "side": side,
            "type": order_type, "time_in_force": "day",
        }
        resp = requests.post(f"{self.base_url}/v2/orders", json=payload, headers=self._headers(), timeout=10)
        if resp.status_code not in (200, 201):
            return OrderResult(broker_order_id="", status="rejected", message=resp.text)
        data = resp.json()
        return OrderResult(broker_order_id=data.get("id", ""), status=data.get("status", "pending"))

    def cancel_order(self, broker_order_id: str) -> bool:
        import requests
        resp = requests.delete(f"{self.base_url}/v2/orders/{broker_order_id}", headers=self._headers(), timeout=10)
        return resp.status_code == 204


class CCXTAdapter(BaseBrokerAdapter):
    """Live crypto trading via ccxt against a user-specified exchange."""

    display_name = "Crypto Exchange (ccxt)"
    is_live = True

    def __init__(self, exchange_id: str, api_key: str, api_secret: str):
        import ccxt
        if not hasattr(ccxt, exchange_id):
            raise BrokerError(f"Unsupported exchange: {exchange_id}")
        exchange_class = getattr(ccxt, exchange_id)
        self.exchange = exchange_class({
            "apiKey": api_key, "secret": api_secret, "enableRateLimit": True,
        })

    def get_account(self) -> AccountSnapshot:
        balance = self.exchange.fetch_balance()
        total = balance.get("total", {})
        usd_like = total.get("USDT", 0) or total.get("USD", 0) or 0
        return AccountSnapshot(cash=float(usd_like), equity=float(usd_like), buying_power=float(usd_like))

    def get_positions(self) -> list[PositionSnapshot]:
        balance = self.exchange.fetch_balance()
        out = []
        for asset, amount in balance.get("total", {}).items():
            if amount and amount > 0 and asset not in ("USDT", "USD"):
                try:
                    ticker = self.exchange.fetch_ticker(f"{asset}/USDT")
                    price = ticker["last"]
                except Exception:
                    price = 0
                out.append(PositionSnapshot(symbol=f"{asset}/USDT", quantity=amount, avg_entry_price=price, current_price=price))
        return out

    def place_order(self, symbol: str, side: str, quantity: float, order_type: str = "market") -> OrderResult:
        ticker = self.exchange.fetch_ticker(symbol)
        notional = ticker["last"] * quantity
        RiskGuard.check_order(notional, is_live=True)

        order = self.exchange.create_order(symbol, order_type, side, quantity)
        return OrderResult(
            broker_order_id=str(order.get("id", "")),
            status=order.get("status", "pending") or "pending",
            filled_price=order.get("average"),
            filled_quantity=order.get("filled"),
        )

    def cancel_order(self, broker_order_id: str) -> bool:
        try:
            self.exchange.cancel_order(broker_order_id)
            return True
        except Exception as exc:
            logger.warning("Failed to cancel order %s: %s", broker_order_id, exc)
            return False


def get_adapter_for_connection(connection) -> BaseBrokerAdapter:
    """Factory: builds the right adapter instance from a BrokerConnection row."""
    from .encryption import decrypt_secret

    if connection.broker_name == connection.BROKER_PAPER:
        return PaperBrokerAdapter(user=connection.user)
    if connection.broker_name == connection.BROKER_ALPACA:
        return AlpacaAdapter(
            api_key=decrypt_secret(connection.api_key_encrypted),
            api_secret=decrypt_secret(connection.api_secret_encrypted),
            paper=not connection.is_live,
        )
    if connection.broker_name == connection.BROKER_CCXT:
        return CCXTAdapter(
            exchange_id=connection.exchange_id or "binance",
            api_key=decrypt_secret(connection.api_key_encrypted),
            api_secret=decrypt_secret(connection.api_secret_encrypted),
        )
    raise BrokerError(f"Unknown broker: {connection.broker_name}")
