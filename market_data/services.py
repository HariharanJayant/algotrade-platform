"""
Market data retrieval and caching.

Stocks are fetched through yfinance (Yahoo Finance), crypto through ccxt
(public, unauthenticated REST endpoints -- no API key needed for OHLCV
data). Results are cached in the database via OHLCVRecord so repeated
backtests/dashboard loads don't re-hit external APIs every time.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone as dt_timezone

import pandas as pd
from django.conf import settings as dj_settings
from django.utils import timezone

from .models import Symbol, OHLCVRecord

logger = logging.getLogger(__name__)


class MarketDataError(Exception):
    """Raised when price data cannot be retrieved for a symbol."""


class MarketDataService:
    """Single entry point used by the rest of the app to get OHLCV data."""

    def get_history(
        self,
        ticker: str,
        market_type: str,
        interval: str = OHLCVRecord.INTERVAL_1D,
        lookback_days: int = 365,
        force_refresh: bool = False,
    ) -> pd.DataFrame:
        """
        Returns a DataFrame indexed by timestamp with columns:
        open, high, low, close, volume
        """
        symbol, _ = Symbol.objects.get_or_create(
            ticker=ticker.upper(), market_type=market_type,
            defaults={"name": ticker.upper()},
        )

        if not force_refresh and self._has_fresh_cache(symbol, interval):
            return self._read_cache(symbol, interval, lookback_days)

        try:
            if market_type == Symbol.MARKET_STOCK:
                df = self._fetch_stock(ticker, interval, lookback_days)
            else:
                df = self._fetch_crypto(ticker, interval, lookback_days)
        except Exception as exc:  # external API failure -- fall back to cache if any
            logger.warning("Live fetch failed for %s (%s): %s", ticker, market_type, exc)
            cached = self._read_cache(symbol, interval, lookback_days)
            if not cached.empty:
                return cached
            raise MarketDataError(f"Could not retrieve data for {ticker}: {exc}") from exc

        self._write_cache(symbol, interval, df)
        return df

    # -- internal -----------------------------------------------------

    def _has_fresh_cache(self, symbol: Symbol, interval: str) -> bool:
        latest = OHLCVRecord.objects.filter(symbol=symbol, interval=interval).order_by("-fetched_at").first()
        if latest is None:
            return False
        return timezone.now() - latest.fetched_at < dj_settings.MARKET_DATA_CACHE_TTL

    def _read_cache(self, symbol: Symbol, interval: str, lookback_days: int) -> pd.DataFrame:
        cutoff = timezone.now() - timedelta(days=lookback_days)
        qs = OHLCVRecord.objects.filter(
            symbol=symbol, interval=interval, timestamp__gte=cutoff
        ).order_by("timestamp").values("timestamp", "open", "high", "low", "close", "volume")
        if not qs:
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        df = pd.DataFrame.from_records(qs)
        df = df.set_index("timestamp")
        return df

    def _write_cache(self, symbol: Symbol, interval: str, df: pd.DataFrame):
        objs = []
        for ts, row in df.iterrows():
            objs.append(OHLCVRecord(
                symbol=symbol, interval=interval, timestamp=ts,
                open=row["open"], high=row["high"], low=row["low"],
                close=row["close"], volume=row.get("volume", 0) or 0,
            ))
        # bulk upsert: delete the overlapping range then re-insert, simplest
        # for an sqlite-backed demo project.
        if objs:
            OHLCVRecord.objects.filter(
                symbol=symbol, interval=interval,
                timestamp__in=[o.timestamp for o in objs],
            ).delete()
            OHLCVRecord.objects.bulk_create(objs, ignore_conflicts=True)

    def _fetch_stock(self, ticker: str, interval: str, lookback_days: int) -> pd.DataFrame:
        import yfinance as yf

        yf_interval_map = {
            OHLCVRecord.INTERVAL_1M: "1m",
            OHLCVRecord.INTERVAL_5M: "5m",
            OHLCVRecord.INTERVAL_15M: "15m",
            OHLCVRecord.INTERVAL_1H: "60m",
            OHLCVRecord.INTERVAL_1D: "1d",
        }
        period_days = min(lookback_days, 729 if interval != OHLCVRecord.INTERVAL_1D else 36500)
        data = yf.download(
            ticker,
            period=f"{period_days}d",
            interval=yf_interval_map.get(interval, "1d"),
            progress=False,
            auto_adjust=True,
        )
        if data is None or data.empty:
            raise MarketDataError(f"No data returned for ticker {ticker}")

        data = data.rename(columns={
            "Open": "open", "High": "high", "Low": "low", "Close": "close", "Volume": "volume",
        })
        data.index.name = "timestamp"
        return data[["open", "high", "low", "close", "volume"]]

    def _fetch_crypto(self, ticker: str, interval: str, lookback_days: int) -> pd.DataFrame:
        import ccxt

        ccxt_interval_map = {
            OHLCVRecord.INTERVAL_1M: "1m",
            OHLCVRecord.INTERVAL_5M: "5m",
            OHLCVRecord.INTERVAL_15M: "15m",
            OHLCVRecord.INTERVAL_1H: "1h",
            OHLCVRecord.INTERVAL_1D: "1d",
        }
        exchange = ccxt.binance({"enableRateLimit": True})
        symbol = ticker.upper()
        if "/" not in symbol:
            symbol = f"{symbol}/USDT"

        since = exchange.parse8601(
            (datetime.now(dt_timezone.utc) - timedelta(days=lookback_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        timeframe = ccxt_interval_map.get(interval, "1d")
        ohlcv = exchange.fetch_ohlcv(symbol, timeframe=timeframe, since=since, limit=1500)
        if not ohlcv:
            raise MarketDataError(f"No data returned for crypto pair {symbol}")

        df = pd.DataFrame(ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        df = df.set_index("timestamp")
        return df

    def search_symbols(self, query: str, market_type: str | None = None, limit: int = 10):
        qs = Symbol.objects.filter(ticker__icontains=query.upper())
        if market_type:
            qs = qs.filter(market_type=market_type)
        return qs[:limit]
