"""Which companies the site covers, and what to call them.

The aim is every US-listed operating company above a size floor. Size comes from the public
float each company states on its 10-K cover, so no index provider's member list is needed.
"""
from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict

from . import config
from .metrics import REVENUE

ANNUAL = {"10-K", "10-K/A", "10-KT"}
# Shells hold cash until they merge; commodity and crypto trusts hold an asset. Neither runs a business.
NOT_OPERATING = {"6770": "blank-check shell", "6221": "commodity or crypto trust"}


def listed(table: dict) -> list[dict]:
    """One entry per company on a US exchange, from SEC's ticker file.

    SEC lists a company's main share class first, then other classes, preferreds and warrants.
    """
    rows = [dict(zip(table["fields"], row)) for row in table["data"]]
    known = {c["ticker"]: c for c in config.COMPANIES}
    groups: dict[int, list[dict]] = defaultdict(list)
    for row in rows:
        if row["exchange"] in config.LISTED_ON and re.fullmatch(r"[A-Z]+(-[A-Z])?", row["ticker"]):
            groups[row["cik"]].append(row)
    result = []
    for cik, group in groups.items():
        main = next((r for r in group if r["ticker"] in known), group[0])
        result.append({"ticker": main["ticker"], "cik": cik, "exchange": main["exchange"], "filed_name": main["name"],
                       "also": [r["ticker"] for r in group if r is not main],
                       **{k: v for k, v in known.get(main["ticker"], {}).items() if k != "ticker"}})
    return result


def _cover_and_equity(raw: dict) -> tuple[list[float], float]:
    entries = raw["facts"].get("dei", {}).get("EntityPublicFloat", {}).get("units", {}).get("USD", [])
    by_filing = {e["accn"]: (e["filed"], e["val"]) for e in entries if e["form"] in ANNUAL and e["val"]}
    floats = [value for _, value in sorted(by_filing.values())[-3:]]
    gaap = raw["facts"].get("us-gaap", {})
    equity = [e for tag in ("StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest")
              for e in gaap.get(tag, {}).get("units", {}).get("USD", [])]
    return floats, max(equity, key=lambda e: e["end"])["val"] if equity else 0


def outside(raw: dict | None, submissions: dict | None, today: dt.date) -> str | None:
    """Why a listed company is not covered, or None if it is."""
    if not raw or not submissions:
        return "no figures in SEC's bulk data"
    if reason := NOT_OPERATING.get(submissions.get("sic") or ""):
        return reason
    recent = submissions["filings"]["recent"]
    reports = [filed for form, filed in zip(recent["form"], recent["filingDate"]) if form in ANNUAL]
    if not reports:
        return "files no 10-K (foreign company or fund)"
    if (today - dt.date.fromisoformat(max(reports))).days > 480:
        return "no 10-K in the last 16 months"
    gaap = raw["facts"].get("us-gaap", {})
    if re.search(r"\b(ETF|bitcoin (fund|trust)|ethereum (fund|trust))\b", submissions["name"], re.I):
        return NOT_OPERATING["6221"]
    if re.search(r"\bacquisition (corp|co|company|holdings)\b", submissions["name"], re.I) and not any(t in gaap for t in REVENUE):
        return NOT_OPERATING["6770"]      # some shells carry another industry's code
    if units := gaap.get("Assets", {}).get("units", {}):
        if "USD" not in units:
            return f"does not report in US dollars ({', '.join(units)})"
    floats, equity = _cover_and_equity(raw)
    # The best of three years, because some filers state the float in thousands by mistake.
    # A company new to the market has no float to state yet, so its equity stands in.
    if (max(floats) if floats else equity) < config.MIN_FLOAT:
        return "too small"
    return None


# --- names ----------------------------------------------------------------------------

SMALL = {"of", "and", "the", "for", "in", "at", "de"}
FIXED = {"inc": "Inc", "corp": "Corp", "co": "Co", "ltd": "Ltd", "plc": "plc", "com": "com", "llc": "LLC", "lp": "LP", "nv": "NV",
         "sa": "SA", "usa": "USA", "us": "US", "ii": "II", "iii": "III", "iv": "IV", "reit": "REIT", "ag": "AG"}
COMMON = {"one", "two", "sun", "red", "sky", "new", "old", "big", "air", "sea", "bio", "gas", "oil", "car", "art", "pro"}


def display_name(name: str, ticker: str) -> str:
    """'ABERCROMBIE & FITCH CO /DE/' -> 'Abercrombie & Fitch Co'. Names already in mixed case are kept."""
    name = re.sub(r"\s*[/\\]\s*([A-Za-z .]{2,}[/\\]?)?\s*$", "", name).strip() if not re.search(r"\w[/\\][A-Z][a-z]", name) else name
    name = re.sub(r"(\w)[ .]com\b", r"\1.com", name, flags=re.I)
    if sum(c.isupper() for c in name) < 0.7 * sum(c.isalpha() for c in name):      # 'ELI LILLY & Co' still counts
        # 'Main Street Capital CORP' still needs its last word put right.
        return re.sub(r"\b(INC|CORP|CO|LTD)\.?$", lambda m: FIXED[m[1].lower()], name)

    def word(match: re.Match) -> str:
        text, low = match[0], match[0].lower()
        if low in FIXED:
            return FIXED[low]
        if len(text) <= 2 and "&" in (name[match.end():match.end() + 1], name[max(match.start() - 1, 0):match.start()]):
            return text      # AT&T
        if low in SMALL and match.start() > 0:
            return low
        initials = len(text) <= 3 and low not in COMMON and ticker.startswith(text)
        if initials or (2 <= len(text) <= 4 and not re.search("[AEIOUY]", text)):
            return text
        if low.startswith("mc") and len(low) > 4:
            return "Mc" + text[2] + low[3:]
        return text[0] + low[1:]

    return re.sub(r"[A-Za-z][A-Za-z']*", word, name)


# --- sectors --------------------------------------------------------------------------

# Our own grouping of SIC industry codes. The first range that fits wins, so exceptions come first.
SECTORS = (
    ("Consumer staples", ((100, 999), (2000, 2199), (2840, 2844), (5140, 5159), (5180, 5182), (5331, 5331),
                          (5399, 5499), (5912, 5912))),
    ("Health care", ((2833, 2836), (3826, 3826), (3841, 3851), (5047, 5047), (5122, 5122), (6324, 6324),
                     (8000, 8099), (8731, 8731))),
    ("Energy", ((1200, 1399), (2900, 2949), (4600, 4699), (4922, 4923), (5170, 5172))),
    ("Technology", ((3559, 3559), (3570, 3579), (3660, 3679), (3820, 3829), (3861, 3861), (5045, 5045), (7370, 7379))),
    ("Communication services", ((2700, 2799), (4800, 4899), (7310, 7319), (7800, 7899))),
    ("Consumer discretionary", ((1520, 1531), (2200, 2399), (2451, 2452), (2500, 2599), (3021, 3021), (3100, 3199),
                                (3630, 3639), (3650, 3652), (3700, 3716), (3751, 3751), (3790, 3799), (3873, 3999), (5200, 5999),
                                (7000, 7299), (7500, 7699), (7900, 7999), (8200, 8299), (8350, 8351))),
    ("Materials", ((1000, 1099), (1400, 1499), (2400, 2499), (2600, 2699), (2800, 2899), (2950, 3099),
                   (3200, 3399), (3411, 3411))),
    ("Utilities", ((4900, 4949), (4991, 4991))),
    ("Banking", ((6020, 6036),)),
    ("Insurance", ((6300, 6411),)),
    ("Real estate", ((6500, 6599), (6798, 6798))),
    ("Financial services", ((6000, 6799),)),
    ("Industrials", ((1500, 1799), (3400, 3599), (3600, 3699), (3717, 3819), (4000, 4799), (4950, 4990), (5000, 5199),
                     (7320, 7399), (8100, 8199), (8700, 8799))),
)


def sector(sic: str | None, raw: dict | None = None) -> str:
    code = int(sic or 0)
    if not code and raw and {"GrossInvestmentIncomeOperating", "NetInvestmentIncome", "InvestmentIncomeNet"} & raw["facts"].get("us-gaap", {}).keys():
        return "Financial services"      # business development companies have no industry code
    return next((name for name, ranges in SECTORS if any(a <= code <= b for a, b in ranges)), "Other")
