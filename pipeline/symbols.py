"""Translate SEC tickers and exchange names into TradingView symbols."""
from __future__ import annotations

import re

from . import config


def tradingview(ticker: str, exchange: str | None, cover: str | None = None) -> list[str]:
    """SEC writes BRK-B on NYSE; TradingView writes NYSE:BRK.B.

    Best guess first. SEC says "NYSE" for NYSE American too, which TradingView calls AMEX, and some
    companies name the wrong one even on their 10-K cover, so the page lets the reader try the other.
    A ticker without an exchange is never used: it can bring up a foreign company.
    Empty when we are not sure, so the page shows no chart instead of a wrong one.
    """
    if ticker in config.TRADINGVIEW_OVERRIDES:
        return [config.TRADINGVIEW_OVERRIDES[ticker]]
    prefix = config.TRADINGVIEW_EXCHANGES.get(exchange or "")
    parts = re.fullmatch(r"([A-Z]+)(?:-([A-Z]))?", ticker)
    if not prefix or not parts:
        return []      # preferreds, warrants and units follow other rules
    symbol = ".".join(filter(None, parts.groups()))
    if prefix != "NYSE":
        return [f"{prefix}:{symbol}"]
    order = ["AMEX", "NYSE"] if cover in {"NYSEAMER", "NYSEARCA"} else ["NYSE", "AMEX"]
    return [f"{place}:{symbol}" for place in order]
