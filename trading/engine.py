"""
Automated paper/live trading engine.

For every active Strategy attached to a user, this engine:
  1. Pulls the latest price history for the strategy's default_symbol
  2. Runs the strategy engine to get the latest signal
  3. Translates BUY/SELL signals into orders through the appropriate
     broker adapter, respecting position sizing and RiskGuard limits

This is designed to be invoked on a schedule (cron / Celery beat / the
included `run_paper_trading` management command) -- it does not run a
background thread inside the web process.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.db import transaction

from market_data.services import MarketDataService, MarketDataError
from strategies.engine import StrategyEngine, SIGNAL_BUY, SIGNAL_SELL
from strategies.models import Strategy

from .broker_adapters import PaperBrokerAdapter, BrokerError, get_adapter_for_connection
from .models import Portfolio, Position, Order, BrokerConnection

logger = logging.getLogger(__name__)


class TradingEngine:
    """Evaluates active strategies and executes resulting signals as orders."""

    def __init__(self, position_size_pct: float = 0.20):
        # Fraction of available cash committed to any single automated
        # trade. Kept conservative and capped by settings.MAX_POSITION_SIZE_PCT.
        self.position_size_pct = min(position_size_pct, settings.MAX_POSITION_SIZE_PCT)

    def run_for_user(self, user) -> list[Order]:
        strategies = Strategy.objects.filter(owner=user, is_active=True).exclude(default_symbol="")
        placed_orders = []
        for strategy in strategies:
            try:
                order = self.run_for_strategy(strategy)
                if order:
                    placed_orders.append(order)
            except Exception as exc:
                logger.exception("Error running strategy %s for user %s: %s", strategy.id, user.id, exc)
        return placed_orders

    def run_for_strategy(self, strategy: Strategy) -> Order | None:
        symbol = strategy.default_symbol
        if not symbol:
            return None

        try:
            price_df = MarketDataService().get_history(symbol, strategy.market_type, lookback_days=250)
        except MarketDataError as exc:
            logger.warning("Could not fetch data for %s: %s", symbol, exc)
            return None

        if price_df.empty or len(price_df) < 30:
            return None

        signaled_df = StrategyEngine().generate_signals(strategy, price_df)
        latest_signal = signaled_df["signal"].iloc[-1]

        if latest_signal not in (SIGNAL_BUY, SIGNAL_SELL):
            return None

        return self._execute_signal(strategy, symbol, latest_signal)

    @transaction.atomic
    def _execute_signal(self, strategy: Strategy, symbol: str, signal: str) -> Order | None:
        user = strategy.owner
        connection = BrokerConnection.objects.filter(
            user=user, is_active=True, broker_name=BrokerConnection.BROKER_PAPER
        ).first()

        adapter = get_adapter_for_connection(connection) if connection else PaperBrokerAdapter(user=user)
        portfolio, _ = Portfolio.objects.get_or_create(
            user=user, is_live=False, defaults={"cash_balance": settings.DEFAULT_PAPER_BALANCE},
        )

        side = "buy" if signal == SIGNAL_BUY else "sell"

        if side == "buy":
            account = adapter.get_account()
            deploy_cash = account.cash * self.position_size_pct
            if deploy_cash <= 0:
                return None
            try:
                from market_data.services import MarketDataService as MDS
                df = MDS().get_history(symbol, strategy.market_type, lookback_days=5)
                price = float(df["close"].iloc[-1])
            except Exception:
                return None
            quantity = deploy_cash / price if price > 0 else 0
            if quantity <= 0:
                return None
        else:
            position = Position.objects.filter(portfolio=portfolio, symbol=symbol).first()
            if not position or position.quantity <= 0:
                return None
            quantity = position.quantity

        order = Order.objects.create(
            user=user, portfolio=portfolio, strategy=strategy,
            symbol=symbol, side=side, quantity=quantity, is_automated=True,
            status=Order.STATUS_PENDING,
        )

        try:
            result = adapter.place_order(symbol, side, quantity)
        except BrokerError as exc:
            order.status = Order.STATUS_REJECTED
            order.message = str(exc)
            order.save()
            return order

        order.broker_order_id = result.broker_order_id
        order.status = Order.STATUS_FILLED if result.status == "filled" else (
            Order.STATUS_REJECTED if result.status == "rejected" else Order.STATUS_PENDING
        )
        order.filled_price = result.filled_price
        order.filled_quantity = result.filled_quantity
        order.message = result.message
        order.save()
        return order
