# AlgoTrade Platform

A Django-based algorithmic trading platform: build strategies, backtest them
against historical stock/crypto data, trade with simulated paper money, and
optionally connect a real broker for live trading. Includes a strategy
marketplace where users can publish and subscribe to strategies.

## What's included

- **Custom user model** with paper trading balance, risk profile, notification prefs
- **Market data layer** — stocks via `yfinance`, crypto via `ccxt`, with a local cache
- **Technical indicator library** (SMA/EMA/RSI/MACD/Bollinger/ATR/ADX/Stochastic/OBV/VWAP/ROC)
- **Strategy engine** — 4 built-in strategy types (SMA crossover, RSI mean reversion,
  MACD trend, Bollinger breakout) plus a **custom rule builder** with a safe,
  whitelisted expression parser (no `eval`/`exec` on user input)
- **Backtesting engine** — event-driven simulation with commissions, slippage,
  position sizing, stop-loss/take-profit, and metrics (Sharpe, Sortino, max
  drawdown, win rate, profit factor, CAGR)
- **Paper trading** — every user gets a simulated $100k account by default
- **Live trading adapters** — Alpaca (stocks) and ccxt (crypto exchanges), behind
  a common broker interface, with encrypted credential storage and hard-coded
  risk guardrails (`RiskGuard`) that cap live order size regardless of strategy config
- **Automated trading command** (`manage.py run_paper_trading`) to evaluate all
  active strategies on a schedule and execute paper trades
- **Strategy marketplace** — publish, subscribe, review

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Visit http://127.0.0.1:8000/ and register an account (starts with $100,000
in paper trading capital).

## Configuration

Set these environment variables before deploying anywhere besides your own
machine:

- `DJANGO_SECRET_KEY` — Django's secret key
- `DJANGO_DEBUG` — set to `False` in production
- `DJANGO_ALLOWED_HOSTS` — comma-separated list of allowed hosts
- `FIELD_ENCRYPTION_KEY` — a Fernet key (`Fernet.generate_key()`) used to
  encrypt broker API secrets at rest. **Generate a real one and keep it
  secret** — the value in `settings.py` is a dev-only placeholder.

## Live trading

Live trading is opt-in and requires the user's own broker credentials
(Alpaca for stocks, or a ccxt-supported exchange for crypto), entered under
**Trading → Broker connections**. Nothing here guarantees profitable trades
— backtests reflect historical performance only, and all live orders pass
through `trading.broker_adapters.RiskGuard`, which enforces a hard notional
ceiling (`MAX_LIVE_ORDER_NOTIONAL` in settings.py) independent of whatever
a strategy requests.

## Running strategies automatically

```bash
python manage.py run_paper_trading            # all users
python manage.py run_paper_trading --user bob  # one user
```

Wire this into cron/systemd-timer/Celery-beat for scheduled execution during
market hours. It only ever touches the paper broker automatically — live
orders are never placed without a user explicitly connecting and enabling a
live broker connection first.

## Architecture

```
core/            Django project settings, root URLs
accounts/        Custom user model, registration, profile
market_data/     Symbol/OHLCV models, indicator library, yfinance/ccxt fetchers
strategies/      Strategy model, signal-generation engine, safe rule DSL
backtesting/     Event-driven backtester, metrics, results
trading/         Portfolio/Order/Position models, broker adapters, paper+live engine
marketplace/     Strategy listings, subscriptions, reviews
dashboard/       Landing page aggregating account/strategy/order summaries
templates/       Shared dark "trading terminal" UI
```

## Disclaimer

This is an educational project. Paper trading is simulated. Live trading
uses real money through your own broker account and carries real financial
risk. No strategy or backtest result here is a guarantee of future
performance.
