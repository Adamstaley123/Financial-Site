"""Turn cache/ into dist/: the site files plus one JSON file per company."""
from __future__ import annotations

import datetime as dt
import json
import shutil
from pathlib import Path

from . import config, economy, symbols
from .facts import Company, Fact, fiscal_years, merge, quarters
from .fetch import ticker_table
from .metrics import HELPERS, kind_for_sic, metrics_for

QUARTERLY = {"revenue", "operatingIncome", "netIncome", "epsDiluted", "operatingCashFlow",
             "netInterestIncome", "noninterestIncome", "creditProvision"}
REPORT_FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A"}
NOTICE_FORMS = {"8-K", "DEF 14A"}


def filing_url(cik: int, accession: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{accession}-index.htm"


def _point(fact: Fact | None) -> dict | None:
    if fact is None:
        return None
    point = {"v": fact.value, "tag": fact.tag, "filing": fact.filing}
    if fact.derived:
        point["derived"] = fact.derived
    return point


def _calculated(value: float | None, how: str) -> dict | None:
    return None if value is None else {"v": value, "derived": how}


def _liabilities(company: Company, year) -> dict | None:
    """Many companies never tag total liabilities, so subtract equity from the balance sheet total."""
    total = company.annual("_liabilitiesAndEquity", year)
    if not total:
        return None
    equity = company.alongside("_totalEquity", year.end, total.filing)
    if not equity:
        return None
    redeemable = company.alongside("_redeemable", year.end, total.filing)
    value = total.value - equity.value - (redeemable.value if redeemable else 0)
    return {"v": value, "derived": "liabilities and equity minus equity", "filing": total.filing}


def _ratio(top: dict | None, bottom: dict | None) -> float | None:
    if not top or not bottom or bottom["v"] <= 0:
        return None
    return round(top["v"] / bottom["v"] * 100, 2)


def _sheet_mismatch(company: Company, year) -> tuple[float, float] | None:
    """Assets and liabilities-plus-equity must agree within any filing that gives both."""
    assets = company.annual("assets", year)
    for fact in company.history["_liabilitiesAndEquity"].get((None, year.end), []):
        other = company.alongside("assets", year.end, fact.filing)
        if assets and other and abs(other.value / fact.value - 1) > 0.005:
            return other.value, fact.value
    return None


def _all_filings(submissions: list[dict]) -> list[dict]:
    """Filings of the registrant and its predecessors, newest first, without repeats."""
    found = {}
    for registrant in submissions:
        recent = registrant["filings"]["recent"]
        for form, filed, period, accession in zip(recent["form"], recent["filingDate"],
                                                  recent["reportDate"], recent["accessionNumber"]):
            found.setdefault(accession, {"form": form, "filed": filed, "period": period or None,
                                         "url": filing_url(int(registrant["cik"]), accession)})
    return sorted(found.values(), key=lambda f: f["filed"], reverse=True)


def build_company(entry: dict, listing: dict, registrants: list[dict], fact_files: list[dict]) -> dict:
    submissions = registrants[0]
    raw = merge(fact_files)
    kind = kind_for_sic(submissions["sic"])
    metrics = metrics_for(kind)
    by_id = {m.id: m for m in metrics}
    company = Company(raw, metrics + HELPERS, config.TAG_OVERRIDES.get(entry["ticker"]),
                      frozenset(config.OMIT.get(entry["ticker"], ())))
    every_year = fiscal_years(raw, by_id["netIncome"], submissions["fiscalYearEnd"])
    years = every_year[-config.ANNUAL_YEARS:]
    all_quarters = quarters(raw, by_id["netIncome"], every_year)[-config.QUARTERS:]

    annual = {m.id: [_point(company.annual(m.id, y)) for y in years] for m in metrics}
    for i, year in enumerate(years):
        if annual["liabilities"][i] is None:
            annual["liabilities"][i] = _liabilities(company, year)

    if "capex" in annual:
        annual["freeCashFlow"] = [
            _calculated(cash["v"] - spend["v"], "operating cash flow minus capital expenditure")
            if cash and spend else None
            for cash, spend in zip(annual["operatingCashFlow"], annual["capex"])]
    annual["netMargin"] = [_calculated(_ratio(a, b), "net income / revenue")
                           for a, b in zip(annual["netIncome"], annual["revenue"])]
    if "operatingIncome" in annual:
        annual["operatingMargin"] = [_calculated(_ratio(a, b), "operating income / revenue")
                                     for a, b in zip(annual["operatingIncome"], annual["revenue"])]
    returns = []
    for i, year in enumerate(years):
        position = every_year.index(year)
        before = company.annual("equity", every_year[position - 1]) if position else None
        now, income = annual["equity"][i], annual["netIncome"][i]
        average = (now["v"] + before.value) / 2 if now and before else None
        # With negative equity (heavy buybacks) the ratio is meaningless.
        usable = average and now["v"] > 0 and before.value > 0 and income
        returns.append(_calculated(round(income["v"] / average * 100, 2), "net income / average equity")
                       if usable else None)
    annual["returnOnEquity"] = returns

    quarterly = {m.id: [_point(company.quarter(m.id, start, end, fy)) for _, start, end, fy in all_quarters]
                 for m in metrics if m.id in QUARTERLY}

    cik = listing["cik"]
    filings = _all_filings(registrants)
    newest = max([y.end for y in every_year[-1:]] + [end for _, _, end, _ in all_quarters], default="")
    # SEC's facts feed sometimes lacks a report that is already filed. Say so on the page.
    absent = [f for f in filings if f["form"] in {"10-K", "10-Q"} and f["period"] and f["period"] > newest]
    owner = {e["accn"]: int(file["cik"]) for file in fact_files for tags in file["facts"].values()
             for body in tags.values() for entries in body["units"].values() for e in entries}
    used = {p["filing"] for group in (annual, quarterly) for points in group.values()
            for p in points if p and "filing" in p}
    details = {e["accn"]: (e["form"], e["filed"]) for tags in raw["facts"].values()
               for body in tags.values() for entries in body["units"].values() for e in entries
               if e["accn"] in used}
    restated = []
    for metric in ("revenue", "netIncome"):
        for year in years:
            change = company.restated(metric, year)
            if change:
                restated.append({"metric": metric, "period": f"FY{year.label}", "from": change[0].value,
                                 "to": change[1].value, "filed": change[1].filed})
    breaks = {m.id: company.tag_breaks(m.id, years) for m in metrics}
    labels = {m.id: {"label": m.label, "unit": m.unit} for m in metrics}
    labels.update({"freeCashFlow": {"label": "Free cash flow", "unit": "USD"},
                   "netMargin": {"label": "Net margin", "unit": "percent"},
                   "operatingMargin": {"label": "Operating margin", "unit": "percent"},
                   "returnOnEquity": {"label": "Return on equity", "unit": "percent"}})
    checks = {
        "sheetMismatch": [_sheet_mismatch(company, y) for y in years],
        "incomeToCommon": [getattr(company.annual("_incomeToCommon", y), "value", None) for y in years],
        "tagBreaks": {k: v for k, v in breaks.items() if v},
    }
    return {
        "ticker": entry["ticker"], "name": entry["name"], "registrant": submissions["name"], "cik": cik, "kind": kind,
        "sector": entry["sector"], "industry": submissions["sicDescription"],
        "exchange": listing["exchange"], "fiscalYearEnd": submissions["fiscalYearEnd"],
        "chart": {"tradingview": symbols.tradingview(entry["ticker"], listing["exchange"])},
        "metrics": {k: labels[k] for k in annual},
        "annual": {"periods": [{"label": f"FY{y.label}", "start": y.start, "end": y.end} for y in years],
                   "values": annual},
        "quarterly": {"periods": [{"label": l, "start": s, "end": e} for l, s, e, _ in all_quarters],
                      "values": quarterly},
        "splits": [{"ratio": s.ratio, "after": s.after, "by": s.by} for s in company.splits],
        "notes": config.NOTES.get(entry["ticker"], []), "restated": restated, "absent": absent,
        "sources": {accn: {"form": form, "filed": filed, "url": filing_url(owner[accn], accn)}
                    for accn, (form, filed) in sorted(details.items())},
        "filings": [f for f in filings if f["form"] in REPORT_FORMS][:8],
        "notices": [f for f in filings if f["form"] in NOTICE_FORMS][:6],
        "_checks": checks,
    }


def _summary(company: dict) -> dict:
    """The row for a company on the home page and in search."""
    latest = {m: (company["annual"]["values"][m] or [None])[-1] for m in ("revenue", "netIncome", "netMargin")}
    return {**{k: company[k] for k in ("ticker", "name", "sector", "exchange")},
            "year": company["annual"]["periods"][-1] if company["annual"]["periods"] else None,
            **{m: point and point["v"] for m, point in latest.items()}}


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False))


def build() -> dict:
    """Write dist/ and return everything validation needs."""
    if config.DIST.exists():
        shutil.rmtree(config.DIST)
    shutil.copytree(config.SITE, config.DIST)
    sec = config.CACHE / "sec"
    table = ticker_table(json.loads((sec / "company_tickers_exchange.json").read_text()))
    companies = []
    for entry in config.COMPANIES:
        listing = table[entry["ticker"]]
        names = [f"CIK{cik:010d}.json" for cik in [listing["cik"], *entry.get("former_ciks", [])]]
        companies.append(build_company(entry, listing,
                                       [json.loads((sec / "submissions" / n).read_text()) for n in names],
                                       [json.loads((sec / "companyfacts" / n).read_text()) for n in names]))
    econ = economy.build(config.CACHE / "economy")
    data = config.DIST / "data"
    for company in companies:
        public = {k: v for k, v in company.items() if not k.startswith("_")}
        _write(data / "companies" / f"{company['ticker']}.json", public)
    _write(data / "companies.json", [_summary(c) for c in companies])
    _write(data / "economy.json", econ)
    _write(data / "build.json", {"built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                 "companies": len(companies)})
    return {"companies": companies, "economy": econ}
