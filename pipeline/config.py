"""What the site covers, and the few facts SEC data cannot tell us."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache"
DIST = ROOT / "dist"
SITE = ROOT / "site"

# Tickers in SEC spelling. Everything else about a company comes from EDGAR.
# "name" replaces SEC's filing name (often "NEXTERA ENERGY INC"). "sector" is our own grouping;
# SEC only publishes SIC industry codes.
COMPANIES = [
    {"ticker": "AAPL", "name": "Apple", "sector": "Technology"},
    {"ticker": "GOOGL", "name": "Alphabet", "sector": "Communication services"},
    {"ticker": "JPM", "name": "JPMorgan Chase", "sector": "Banking"},
    {"ticker": "BRK-B", "name": "Berkshire Hathaway", "sector": "Insurance and conglomerates"},
    {"ticker": "JNJ", "name": "Johnson & Johnson", "sector": "Health care"},
    # A 2026 reorganisation gave Exxon Mobil a new registrant; its history is under the old CIK.
    {"ticker": "XOM", "name": "Exxon Mobil", "sector": "Energy", "former_ciks": [34088]},
    {"ticker": "WMT", "name": "Walmart", "sector": "Consumer staples"},
    {"ticker": "HD", "name": "Home Depot", "sector": "Consumer discretionary"},
    {"ticker": "CAT", "name": "Caterpillar", "sector": "Industrials"},
    {"ticker": "NEE", "name": "NextEra Energy", "sector": "Utilities"},
]

# SEC exchange name -> TradingView exchange prefix.
TRADINGVIEW_EXCHANGES = {"Nasdaq": "NASDAQ", "NYSE": "NYSE", "CBOE": "CBOE", "OTC": "OTC"}

# SEC ticker -> full TradingView symbol, for any case the rules get wrong.
TRADINGVIEW_OVERRIDES: dict[str, str] = {}

# SEC ticker -> {metric id: tiers of tags}, for a company that uses a tag in its own way.
TAG_OVERRIDES: dict[str, dict[str, tuple[tuple[str, ...], ...]]] = {
    # J&J puts only acquired in-process R&D in the plain tag.
    "JNJ": {"research": (("ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",),)},
    # Exxon tags R&D rounded to the nearest $100 million, unlike the figure in its 10-K.
    "XOM": {"research": ()},
}

# Values left blank because the filing used the tag for something else: (metric id, period end).
OMIT = {
    # Until its 2018 10-K, Exxon's "Revenues" left out other income. Later years include it,
    # and 2016 was never restated to match.
    "XOM": {("revenue", "2016-12-31")},
}

# Shown on the company page: what a reader needs to know before comparing these figures.
NOTES = {
    "BRK-B": ["Berkshire reports earnings per share and cash by share class or business. SEC's bulk data "
              "leaves such split figures out, so they are blank here. The 10-K has them.",
              "Net income includes unrealised gains and losses on Berkshire's shareholdings, which swing widely."],
    "CAT": ["Capital expenditure leaves out equipment Caterpillar buys to lease to customers "
            "($1.5 billion in FY2025), so free cash flow is higher than if it were counted."],
    "GOOGL": ["Net income includes gains and losses on Alphabet's stakes in other companies. They were unusually "
              "large in 2026: $99 billion in the second quarter alone. Operating income leaves them out."],
    "JPM": ["For a bank, revenue is net of the interest it pays. Operating income and free cash flow "
            "do not apply."],
    "NEE": ["NextEra reports its capital spending under its own tags rather than a standard one, "
            "so capital expenditure and free cash flow are blank here."],
    "XOM": ["Revenue is Exxon's \"total revenues and other income\". FY2016 is blank because it was "
            "only reported without the other income."],
}

ANNUAL_YEARS = 10
QUARTERS = 12
