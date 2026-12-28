"""Settings, and the few facts SEC data cannot tell us."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache"
DIST = ROOT / "dist"
SITE = ROOT / "site"

# Companies need a public float of at least this much on one of their last three 10-Ks.
MIN_FLOAT = 50e6
LISTED_ON = {"Nasdaq", "NYSE", "CBOE", "TXSE"}
# A full build with fewer companies, or more than this share held back, is not published.
MIN_COMPANIES = 3000
MAX_HELD_SHARE = 0.05
FIRST_YEARS = 1      # fewest full fiscal years worth showing

# Every other company is found by universe.py. These ten had their figures checked by hand
# against their 10-Ks, so any doubt about one of them stops the whole build.
# "name" and "sector" replace what we would work out from SEC's data.
COMPANIES = [
    {"ticker": "AAPL", "name": "Apple", "sector": "Technology"},
    {"ticker": "GOOGL", "name": "Alphabet", "sector": "Communication services"},
    {"ticker": "JPM", "name": "JPMorgan Chase", "sector": "Banking"},
    {"ticker": "BRK-B", "name": "Berkshire Hathaway", "sector": "Insurance"},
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
    # Kayne Anderson BDC puts its net expenses in the tag for operating income.
    "KBDC": {"operatingIncome": ()},
    # Its income statement calls this line "Total net revenue".
    "BXMT": {"revenue": (("NoninterestIncome",),)},
    # Its income statement calls this line "Total non-interest income".
    "BANR": {"noninterestIncome": (("OperatingIncomeLoss",),)},
}

# Values left blank because the filing used the tag for something else: (metric id, period end).
OMIT = {
    # Until its 2018 10-K, Exxon's "Revenues" left out other income. Later years include it,
    # and 2016 was never restated to match.
    "XOM": {("revenue", "2016-12-31")},
    # These use the tag for one small line, with no total beside it to give that away.
    "TIPT": {("revenue", f"{year}-12-31") for year in (2023, 2024, 2025)},
    "ATLC": {("revenue", f"{year}-12-31") for year in (2017, 2018)},
}

# Lenders in part: SEC's data leaves out some of the borrowings of their finance arms, so debt would be too low.
PARTIAL_DEBT = {"CAT", "DE"}

# Tags a company uses for something that is not a line of its own on the balance sheet.
NOT_ON_SHEET = {
    # Part of cash and cash equivalents, so counting it would deduct $2.0 billion twice.
    "LYB": ("MarketableSecuritiesCurrent",),
}

# Shown on the company page: what a reader needs to know before comparing these figures.
NOTES = {
    "BRK-B": ["Berkshire reports earnings per share and cash by share class or business. SEC's bulk data "
              "leaves such split figures out, so they are blank here. The 10-K has them.",
              "Net income includes unrealised gains and losses on Berkshire's shareholdings, which swing widely."],
    "AAPL": ["Net debt counts only cash and securities listed as current. Apple also holds long-term securities "
             "($80 billion at the end of FY2026), so its net debt would be negative if they were counted."],
    "CAT": ["Debt and return on invested capital are blank because SEC's data leaves out part of what "
            "Caterpillar's finance arm has borrowed.",
            "Capital expenditure leaves out equipment Caterpillar buys to lease to customers "
            "($1.5 billion in FY2025), so free cash flow is higher than if it were counted."],
    "GOOGL": ["Net income includes gains and losses on Alphabet's stakes in other companies. They were unusually "
              "large in 2026: $99 billion in the second quarter alone. Operating income leaves them out."],
    "JPM": ["For a bank, revenue is net of the interest it pays. Operating income and free cash flow "
            "do not apply."],
    "MTH": ["Revenue is Meritage's homebuilding and financial services revenue added together, because its income "
            "statement gives no single total. Quarterly revenue is blank for the same reason."],
    "NEE": ["NextEra reports its capital spending under its own tags rather than a standard one, "
            "so capital expenditure and free cash flow are blank here."],
    "NVDA": ["SEC's data leaves out Nvidia's marketable securities from FY2026 on. The year-end figure ($52.0 billion) was copied "
             "by hand from the 10-K to work out net debt and return on capital. Quarters since then are blank."],
    "XOM": ["Revenue is Exxon's \"total revenues and other income\". FY2016 is blank because it was "
            "only reported without the other income."],
}

# Which exchange each NYSE-group ticker names on its 10-K cover. SEC's ticker file calls NYSE American
# "NYSE", but chart suppliers do not. Copied from cache/sec/exchanges.json so nightly runs only look up new ones.
EXCHANGES = Path(__file__).with_name("exchanges.json")

ANNUAL_YEARS = 10
QUARTERS = 12
