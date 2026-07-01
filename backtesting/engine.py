"""
Vectorized-ish event-driven backtester.

We iterate bar-by-bar (rather than a pure vectorized approach) because we
need to model position sizing, stop-loss/take-profit exits, commissions
and slippage realistically -- those are path-dependent and don't reduce
cleanly to a single vectorized pass. The dataset sizes involved (hundreds
to low-thousands of daily bars) make a Python loop fast enough in practice.

This produces a backtest, not a prediction. Past performance of a strategy
on historical data is not a guarantee of future results.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from strategies.engine import StrategyEngine, SIGNAL_BUY, SIGNAL_SELL


@dataclass
class Trade:
    entry_time: object
    entry_price: float
    exit_time: object = None
    exit_price: float = None
    quantity: float = 0.0
    side: str = "long"
    exit_reason: str = ""
    pnl: float = 0.0
    pnl_pct: float = 0.0

    def to_dict(self):
        return {
            "entry_time": str(self.entry_time),
            "entry_price": round(self.entry_price, 4),
            "exit_time": str(self.exit_time) if self.exit_time is not None else None,
            "exit_price": round(self.exit_price, 4) if self.exit_price is not None else None,
            "quantity": round(self.quantity, 6),
            "side": self.side,
            "exit_reason": self.exit_reason,
            "pnl": round(self.pnl, 2),
            "pnl_pct": round(self.pnl_pct, 4),
        }


@dataclass
class BacktestConfig:
    initial_capital: float = 100_000.0
    commission_pct: float = 0.001
    slippage_pct: float = 0.0005
    position_size_pct: float = 0.95   # fraction of available cash to deploy per trade
    stop_loss_pct: float | None = None    # e.g. 0.05 = exit at -5%
    take_profit_pct: float | None = None  # e.g. 0.10 = exit at +10%
    allow_short: bool = False


@dataclass
class BacktestResultData:
    trades: list = field(default_factory=list)
    equity_curve: list = field(default_factory=list)  # list of {time, equity}
    metrics: dict = field(default_factory=dict)


class Backtester:
    def __init__(self, config: BacktestConfig | None = None):
        self.config = config or BacktestConfig()

    def run(self, strategy, price_df: pd.DataFrame) -> BacktestResultData:
        engine = StrategyEngine()
        df = engine.generate_signals(strategy, price_df)
        df = df.dropna(subset=["close"])

        cfg = self.config
        cash = cfg.initial_capital
        position_qty = 0.0
        entry_price = 0.0
        entry_time = None
        trades: list[Trade] = []
        equity_curve = []

        for ts, row in df.iterrows():
            price = row["close"]
            signal = row.get("signal", "HOLD")

            # Manage open position: stop loss / take profit checks first.
            if position_qty > 0:
                change_pct = (price - entry_price) / entry_price
                hit_stop = cfg.stop_loss_pct is not None and change_pct <= -cfg.stop_loss_pct
                hit_target = cfg.take_profit_pct is not None and change_pct >= cfg.take_profit_pct

                if hit_stop or hit_target or signal == SIGNAL_SELL:
                    exit_price = price * (1 - cfg.slippage_pct)
                    proceeds = position_qty * exit_price
                    commission = proceeds * cfg.commission_pct
                    cash += proceeds - commission

                    trade = trades[-1]
                    trade.exit_time = ts
                    trade.exit_price = exit_price
                    trade.exit_reason = (
                        "stop_loss" if hit_stop else "take_profit" if hit_target else "signal"
                    )
                    trade.pnl = (exit_price - trade.entry_price) * position_qty - commission
                    trade.pnl_pct = (exit_price - trade.entry_price) / trade.entry_price

                    position_qty = 0.0
                    entry_price = 0.0
                    entry_time = None

            # Consider entering a new position.
            elif position_qty == 0 and signal == SIGNAL_BUY:
                deploy_cash = cash * cfg.position_size_pct
                fill_price = price * (1 + cfg.slippage_pct)
                if fill_price > 0 and deploy_cash > 0:
                    qty = deploy_cash / fill_price
                    commission = deploy_cash * cfg.commission_pct
                    if deploy_cash + commission <= cash:
                        cash -= (deploy_cash + commission)
                        position_qty = qty
                        entry_price = fill_price
                        entry_time = ts
                        trades.append(Trade(entry_time=ts, entry_price=fill_price, quantity=qty))

            mark_to_market = cash + position_qty * price
            equity_curve.append({"time": ts, "equity": mark_to_market})

        # Close any still-open position at the final bar's price.
        if position_qty > 0:
            last_ts = df.index[-1]
            last_price = df["close"].iloc[-1]
            exit_price = last_price * (1 - cfg.slippage_pct)
            proceeds = position_qty * exit_price
            commission = proceeds * cfg.commission_pct
            cash += proceeds - commission
            trade = trades[-1]
            trade.exit_time = last_ts
            trade.exit_price = exit_price
            trade.exit_reason = "end_of_backtest"
            trade.pnl = (exit_price - trade.entry_price) * position_qty - commission
            trade.pnl_pct = (exit_price - trade.entry_price) / trade.entry_price
            equity_curve[-1]["equity"] = cash

        metrics = self._compute_metrics(cfg.initial_capital, equity_curve, trades)

        return BacktestResultData(
            trades=[t.to_dict() for t in trades],
            equity_curve=[{"time": str(p["time"]), "equity": round(p["equity"], 2)} for p in equity_curve],
            metrics=metrics,
        )

    def _compute_metrics(self, initial_capital, equity_curve, trades) -> dict:
        if not equity_curve:
            return {}

        equity_values = np.array([p["equity"] for p in equity_curve], dtype=float)
        final_equity = equity_values[-1]
        total_return_pct = (final_equity - initial_capital) / initial_capital

        returns = np.diff(equity_values) / equity_values[:-1]
        returns = returns[np.isfinite(returns)]

        sharpe = self._sharpe_ratio(returns)
        sortino = self._sortino_ratio(returns)
        max_dd = self._max_drawdown(equity_values)

        closed_trades = [t for t in trades if t.exit_price is not None]
        wins = [t for t in closed_trades if t.pnl > 0]
        losses = [t for t in closed_trades if t.pnl <= 0]
        win_rate = (len(wins) / len(closed_trades)) if closed_trades else 0.0

        gross_profit = sum(t.pnl for t in wins)
        gross_loss = abs(sum(t.pnl for t in losses))
        profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (math.inf if gross_profit > 0 else 0.0)

        num_bars = len(equity_curve)
        years = max(num_bars / 252, 1 / 252)
        cagr = (final_equity / initial_capital) ** (1 / years) - 1 if final_equity > 0 else -1.0

        return {
            "initial_capital": round(initial_capital, 2),
            "final_capital": round(final_equity, 2),
            "total_return_pct": round(total_return_pct * 100, 2),
            "cagr_pct": round(cagr * 100, 2),
            "sharpe_ratio": round(sharpe, 3),
            "sortino_ratio": round(sortino, 3),
            "max_drawdown_pct": round(max_dd * 100, 2),
            "num_trades": len(closed_trades),
            "win_rate_pct": round(win_rate * 100, 2),
            "profit_factor": round(profit_factor, 3) if math.isfinite(profit_factor) else None,
            "avg_win": round(np.mean([t.pnl for t in wins]), 2) if wins else 0.0,
            "avg_loss": round(np.mean([t.pnl for t in losses]), 2) if losses else 0.0,
        }

    @staticmethod
    def _sharpe_ratio(returns, risk_free_rate=0.0, periods_per_year=252) -> float:
        if len(returns) < 2 or np.std(returns) == 0:
            return 0.0
        excess = returns - (risk_free_rate / periods_per_year)
        return float(np.mean(excess) / np.std(excess) * math.sqrt(periods_per_year))

    @staticmethod
    def _sortino_ratio(returns, risk_free_rate=0.0, periods_per_year=252) -> float:
        if len(returns) < 2:
            return 0.0
        downside = returns[returns < 0]
        downside_std = np.std(downside) if len(downside) > 0 else 0.0
        if downside_std == 0:
            return 0.0
        excess = np.mean(returns) - (risk_free_rate / periods_per_year)
        return float(excess / downside_std * math.sqrt(periods_per_year))

    @staticmethod
    def _max_drawdown(equity_values: np.ndarray) -> float:
        running_max = np.maximum.accumulate(equity_values)
        drawdowns = (equity_values - running_max) / running_max
        return float(drawdowns.min()) if len(drawdowns) else 0.0
