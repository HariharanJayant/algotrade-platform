"""
Strategy engine: turns a Strategy's configuration into buy/sell/hold
signals over a price history DataFrame.

Design notes
------------
Built-in strategy types (SMA crossover, RSI mean reversion, MACD trend,
Bollinger breakout) are implemented directly in Python -- fast, predictable,
and easy to audit.

The "custom_rules" strategy type lets a user compose their own conditions
(e.g. "rsi_14 < 30 AND close > sma_50") without giving them the ability to
execute arbitrary Python. We deliberately do NOT use eval()/exec() against
user input -- that would let a user run arbitrary code inside the web
server process. Instead, `RuleEvaluator` implements a small, whitelisted
expression parser that only understands indicator column names, numeric
literals, comparison operators, and AND/OR/NOT.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from market_data.indicators import annotate_all

SIGNAL_BUY = "BUY"
SIGNAL_SELL = "SELL"
SIGNAL_HOLD = "HOLD"

# Columns a custom rule is allowed to reference. Anything else is rejected
# at parse time.
ALLOWED_FIELDS = {
    "open", "high", "low", "close", "volume",
    "sma_20", "sma_50", "sma_200", "ema_12", "ema_26",
    "rsi_14", "macd", "macd_signal", "macd_hist",
    "bb_mid", "bb_upper", "bb_lower", "bb_percent_b",
    "atr_14", "adx_14", "stoch_k", "stoch_d", "obv", "roc_10",
}

_TOKEN_RE = re.compile(r"""
    \s*(?:
        (?P<AND>AND\b) |
        (?P<OR>OR\b) |
        (?P<NOT>NOT\b) |
        (?P<LPAREN>\() |
        (?P<RPAREN>\)) |
        (?P<OP>>=|<=|==|!=|>|<) |
        (?P<NUMBER>-?\d+(\.\d+)?) |
        (?P<FIELD>[a-zA-Z_][a-zA-Z0-9_]*)
    )
""", re.VERBOSE | re.IGNORECASE)


class RuleSyntaxError(ValueError):
    pass


@dataclass
class _Token:
    kind: str
    value: str


def _tokenize(expr: str) -> list[_Token]:
    tokens = []
    pos = 0
    while pos < len(expr):
        m = _TOKEN_RE.match(expr, pos)
        if not m or m.end() == pos:
            if expr[pos:].strip() == "":
                break
            raise RuleSyntaxError(f"Unrecognized syntax near: {expr[pos:pos+20]!r}")
        kind = m.lastgroup
        value = m.group(kind)
        if kind not in ("AND", "OR", "NOT"):
            pass
        tokens.append(_Token(kind=kind.upper(), value=value))
        pos = m.end()
    return tokens


class RuleEvaluator:
    """
    Recursive-descent parser/evaluator for boolean rule expressions over a
    pandas DataFrame of annotated price + indicator columns.

    Grammar:
        expr   := term (OR term)*
        term   := factor (AND factor)*
        factor := NOT factor | LPAREN expr RPAREN | comparison
        comparison := FIELD OP (FIELD | NUMBER)
    """

    def __init__(self, expression: str):
        self.expression = expression
        self.tokens = _tokenize(expression)
        self.pos = 0
        self._validate_fields()

    def _validate_fields(self):
        for tok in self.tokens:
            if tok.kind == "FIELD" and tok.value.lower() not in ALLOWED_FIELDS:
                raise RuleSyntaxError(f"Unknown/disallowed field: {tok.value}")

    def _peek(self) -> Optional[_Token]:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _advance(self) -> _Token:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def evaluate(self, df: pd.DataFrame) -> pd.Series:
        self.pos = 0
        result = self._parse_expr(df)
        if self.pos != len(self.tokens):
            raise RuleSyntaxError("Unexpected trailing tokens in rule expression")
        return result

    def _parse_expr(self, df) -> pd.Series:
        left = self._parse_term(df)
        while self._peek() and self._peek().kind == "OR":
            self._advance()
            right = self._parse_term(df)
            left = left | right
        return left

    def _parse_term(self, df) -> pd.Series:
        left = self._parse_factor(df)
        while self._peek() and self._peek().kind == "AND":
            self._advance()
            right = self._parse_factor(df)
            left = left & right
        return left

    def _parse_factor(self, df) -> pd.Series:
        tok = self._peek()
        if tok is None:
            raise RuleSyntaxError("Unexpected end of expression")
        if tok.kind == "NOT":
            self._advance()
            return ~self._parse_factor(df)
        if tok.kind == "LPAREN":
            self._advance()
            inner = self._parse_expr(df)
            closing = self._peek()
            if not closing or closing.kind != "RPAREN":
                raise RuleSyntaxError("Missing closing parenthesis")
            self._advance()
            return inner
        return self._parse_comparison(df)

    def _parse_comparison(self, df) -> pd.Series:
        field_tok = self._advance()
        if field_tok.kind != "FIELD":
            raise RuleSyntaxError(f"Expected field, got {field_tok.value!r}")
        op_tok = self._advance()
        if op_tok.kind != "OP":
            raise RuleSyntaxError(f"Expected comparison operator, got {op_tok.value!r}")
        rhs_tok = self._advance()

        left_series = df[field_tok.value.lower()]
        if rhs_tok.kind == "NUMBER":
            right = float(rhs_tok.value)
        elif rhs_tok.kind == "FIELD":
            right = df[rhs_tok.value.lower()]
        else:
            raise RuleSyntaxError(f"Expected number or field, got {rhs_tok.value!r}")

        ops = {
            ">": lambda a, b: a > b,
            "<": lambda a, b: a < b,
            ">=": lambda a, b: a >= b,
            "<=": lambda a, b: a <= b,
            "==": lambda a, b: a == b,
            "!=": lambda a, b: a != b,
        }
        return ops[op_tok.value](left_series, right)


class StrategyEngine:
    """Generates a `signal` column (BUY/SELL/HOLD) for a price DataFrame."""

    def generate_signals(self, strategy, price_df: pd.DataFrame) -> pd.DataFrame:
        df = annotate_all(price_df)
        params = strategy.parameters or {}

        dispatch = {
            strategy.TYPE_SMA_CROSSOVER: self._sma_crossover,
            strategy.TYPE_RSI_MEAN_REVERSION: self._rsi_mean_reversion,
            strategy.TYPE_MACD_TREND: self._macd_trend,
            strategy.TYPE_BOLLINGER_BREAKOUT: self._bollinger_breakout,
            strategy.TYPE_CUSTOM_RULES: self._custom_rules,
        }
        handler = dispatch.get(strategy.strategy_type)
        if handler is None:
            raise ValueError(f"Unsupported strategy type: {strategy.strategy_type}")

        df["signal"] = handler(df, params)
        df["signal"] = df["signal"].fillna(SIGNAL_HOLD)
        return df

    # -- built-in strategies -------------------------------------------

    def _sma_crossover(self, df, params) -> pd.Series:
        fast = params.get("fast_window", 20)
        slow = params.get("slow_window", 50)
        fast_col = f"sma_{fast}" if f"sma_{fast}" in df.columns else None
        from market_data.indicators import sma
        fast_series = df[fast_col] if fast_col else sma(df["close"], fast)
        slow_col = f"sma_{slow}" if f"sma_{slow}" in df.columns else None
        slow_series = df[slow_col] if slow_col else sma(df["close"], slow)

        signal = pd.Series(SIGNAL_HOLD, index=df.index)
        cross_up = (fast_series.shift(1) <= slow_series.shift(1)) & (fast_series > slow_series)
        cross_down = (fast_series.shift(1) >= slow_series.shift(1)) & (fast_series < slow_series)
        signal[cross_up] = SIGNAL_BUY
        signal[cross_down] = SIGNAL_SELL
        return signal

    def _rsi_mean_reversion(self, df, params) -> pd.Series:
        oversold = params.get("oversold", 30)
        overbought = params.get("overbought", 70)
        signal = pd.Series(SIGNAL_HOLD, index=df.index)
        signal[df["rsi_14"] < oversold] = SIGNAL_BUY
        signal[df["rsi_14"] > overbought] = SIGNAL_SELL
        return signal

    def _macd_trend(self, df, params) -> pd.Series:
        signal = pd.Series(SIGNAL_HOLD, index=df.index)
        cross_up = (df["macd"].shift(1) <= df["macd_signal"].shift(1)) & (df["macd"] > df["macd_signal"])
        cross_down = (df["macd"].shift(1) >= df["macd_signal"].shift(1)) & (df["macd"] < df["macd_signal"])
        signal[cross_up] = SIGNAL_BUY
        signal[cross_down] = SIGNAL_SELL
        return signal

    def _bollinger_breakout(self, df, params) -> pd.Series:
        signal = pd.Series(SIGNAL_HOLD, index=df.index)
        signal[df["close"] > df["bb_upper"]] = SIGNAL_BUY
        signal[df["close"] < df["bb_lower"]] = SIGNAL_SELL
        return signal

    def _custom_rules(self, df, params) -> pd.Series:
        buy_expr = params.get("buy_rule", "")
        sell_expr = params.get("sell_rule", "")
        signal = pd.Series(SIGNAL_HOLD, index=df.index)

        if buy_expr:
            buy_mask = RuleEvaluator(buy_expr).evaluate(df)
            signal[buy_mask.fillna(False)] = SIGNAL_BUY
        if sell_expr:
            sell_mask = RuleEvaluator(sell_expr).evaluate(df)
            signal[sell_mask.fillna(False)] = SIGNAL_SELL
        return signal

    def validate_parameters(self, strategy_type: str, parameters: dict) -> list[str]:
        """Returns a list of human-readable validation errors (empty if valid)."""
        errors = []
        if strategy_type == "custom_rules":
            buy_rule = parameters.get("buy_rule", "")
            sell_rule = parameters.get("sell_rule", "")
            if not buy_rule and not sell_rule:
                errors.append("Provide at least one of buy_rule or sell_rule.")
            for label, expr in [("buy_rule", buy_rule), ("sell_rule", sell_rule)]:
                if expr:
                    try:
                        RuleEvaluator(expr)
                    except RuleSyntaxError as exc:
                        errors.append(f"{label}: {exc}")
        elif strategy_type == "sma_crossover":
            fast = parameters.get("fast_window", 20)
            slow = parameters.get("slow_window", 50)
            if fast >= slow:
                errors.append("fast_window must be smaller than slow_window.")
        return errors
