"""Translate SEC tickers and exchange names into TradingView symbols."""
from __future__ import annotations

import re

from . import config


def tradingview(ticker: str, exchange: str | None) -> str | None:
    """SEC writes BRK-B on NYSE; TradingView writes NYSE:BRK.B.

    Returns None when we are not sure, so the page shows no chart instead of a wrong one.
    """
    if ticker in config.TRADINGVIEW_OVERRIDES:
        return config.TRADINGVIEW_OVERRIDES[ticker]
    prefix = config.TRADINGVIEW_EXCHANGES.get(exchange or "")
    if not prefix:
        return None
    if re.fullmatch(r"[A-Z]+", ticker):
        return f"{prefix}:{ticker}"
    share_class = re.fullmatch(r"([A-Z]+)-([A-Z])", ticker)
    if share_class:
        return f"{prefix}:{share_class[1]}.{share_class[2]}"
    return None      # preferreds, warrants and units follow other rules
