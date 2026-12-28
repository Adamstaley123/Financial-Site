"""Turn cache/ into dist/: the site files plus one JSON file per company."""
from __future__ import annotations

import datetime as dt
import json
import multiprocessing
import shutil
from collections import Counter
from pathlib import Path

from . import capital, config, credit, economy, industries, repairs, symbols, universe, validate
from .facts import Company, Fact, Gap, Year, cover_shares, date, fiscal_years, follows, merge, published_years, quarters
from .fetch import known_exchanges
from .metrics import HELPERS, NET_INTEREST, kind_for_sic, metrics_for
from .store import Store

QUARTERLY = {"revenue", "operatingIncome", "netIncome", "epsDiluted", "operatingCashFlow",
             "netInterestIncome", "noninterestIncome", "creditProvision"}
REPORT_FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A"}
NOTICE_FORMS = {"8-K", "DEF 14A"}


def filing_url(cik: int, accession: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{accession}-index.htm"


def _point(fact: Fact | None) -> dict | None:
    if fact is None:
        return None
    point = {"v": fact.value, **({"tag": fact.tag} if fact.tag else {}), "filing": fact.filing}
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


def _bank_revenue(tagged: dict | None, interest: dict | None, other: dict | None) -> dict | None:
    """Banks use the revenue tags for anything from total interest income to card fees alone.

    So trust the tag only where it matches the two parts that make up a bank's net revenue.
    """
    if not interest or not other:
        return tagged if tagged and tagged.get("tag") == "RevenuesNetOfInterestExpense" else None
    total = interest["v"] + other["v"]
    if tagged and total and abs(tagged["v"] / total - 1) <= 0.01:
        return tagged
    return {"v": total, "derived": "net interest income plus noninterest income", "filing": interest["filing"]}


def _sheet_mismatch(company: Company, year) -> tuple[float, float] | None:
    """Assets and liabilities-plus-equity must agree within any filing that gives both."""
    assets = company.annual("assets", year)
    for fact in company.history["_liabilitiesAndEquity"].get((None, year.end), []):
        other = company.alongside("assets", year.end, fact.filing)
        if assets and other and abs(other.value - fact.value) > 0.005 * abs(fact.value):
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


def _shell_accounts(raw: dict, year: Year) -> bool:
    """Whether the newest annual report is that of the blank-check shell the company merged with."""
    gaap = raw["facts"].get("us-gaap", {})
    latest = lambda *tags: max(((e["filed"], e["val"]) for tag in tags for e in gaap.get(tag, {}).get("units", {}).get("USD", [])
                                if e["end"] == year.end and e["form"] in ("10-K", "10-K/A")), default=("", 0))[1]
    trust = latest("AssetsHeldInTrustNoncurrent", "AssetsHeldInTrustCurrent", "AssetsHeldInTrust")
    return trust > 0.5 * latest("Assets", "LiabilitiesAndStockholdersEquity") > 0


def _kind(sic: str | None, raw: dict, year_end: str | None) -> str:
    gaap = raw["facts"].get("us-gaap", {})
    # Crypto miners share a code with lenders and tag what they pay suppliers up front as "Deposits".
    kind = kind_for_sic(sic, "Deposits" in gaap and not NET_INTEREST.isdisjoint(gaap))
    # Others use this tag too, for the interest on their own cash.
    if kind != "general" or NET_INTEREST.isdisjoint(gaap) or not 6000 <= int(sic or 0) <= 6799:
        return kind
    by_id = {m.id: m for m in metrics_for("lender")}
    company = Company(raw, tuple(by_id.values()))
    latest = fiscal_years(raw, by_id["netIncome"], year_end)[-1:]
    lends = any(company.annual("netInterestIncome", y) and not company.annual("revenue", y) for y in latest)
    return "lender" if lends else "general"


def _income_to_common(company: Company, year) -> float | None:
    """The version of net income that EPS was worked out from: whichever fits EPS x shares best."""
    found = [f.value for m in ("_incomeToCommon", "netIncome", "_profitLoss") if (f := company.annual(m, year))]
    eps, shares = company.annual("epsDiluted", year), company.annual("dilutedShares", year)
    if not found or not eps or not shares:
        return found[0] if found else None
    return min(found, key=lambda income: abs(income - eps.value * shares.value))


def _shares_on_cover(company: Company, year, covers: dict[str, float]) -> float | None:
    """The cover count from the filing our share count came from, adjusted for the same splits."""
    adjusted = company.annual("dilutedShares", year)
    if not adjusted or not covers.get(adjusted.filing):
        return None
    as_filed = company.history["dilutedShares"][year.start, year.end][0].value
    return covers[adjusted.filing] * (adjusted.value / as_filed if as_filed else 1)


def _absent(filings: list[dict], raw: dict, years: list, quarter_ends: list[str]) -> list[dict]:
    """Reports SEC has published but left out of its facts feed, so far as they leave a hole in our figures."""
    present = {e["accn"] for tags in raw["facts"].values() for body in tags.values()
               for entries in body["units"].values() for e in entries}
    after = {"10-K": max((y.end for y in years), default=""), "10-Q": max(quarter_ends, default="")}
    return [f for f in filings if f["form"] in after and f["period"] and f["period"] > after[f["form"]]
            and f["url"].split("/")[-1].removesuffix("-index.htm") not in present][:4]


def _opening_equity(company: Company, every_year: list[Year], position: int) -> float | None:
    before = every_year[position - 1] if position else None
    if before and follows(before, every_year[position]):
        fact = company.annual("equity", before)
    else:
        fact = company.value("equity", None, (date(every_year[position].start) - dt.timedelta(days=1)).isoformat()) if before else None
    return fact.value if fact else None


def _gap_notes(name: str, years: list[Year], gaps: dict[str, Gap]) -> tuple[list[str], str | None]:
    """What to tell the reader about gaps between years, and about one after the newest year."""
    day = lambda text: f"{date(text):%B} {date(text).day}, {date(text).year}"
    notes, notice = [], None
    for year in years:
        if not (gap := gaps.get(year.end)):
            continue
        parts = " and ".join(f"{day(a)} to {day(b)}" for a, b in gap.parts)
        if gap.whole_year:
            text = (f"{name} reported {parts} separately, usually because of a merger or bankruptcy. The two sides are not on the "
                    "same accounting basis, so they are not added up here.")
        else:
            text = f"{name} changed its year end, so {day(gap.start)} to {day(gap.end)} belongs to no full fiscal year and is not shown."
        if year is years[-1]:
            notice = f"The newest full fiscal year is FY{year.label}. {text} The filings below have those figures."
        else:
            notes.append(text)
    return notes, notice


def build_company(entry: dict, registrants: list[dict], fact_files: list[dict], cover: str | None = None) -> dict:
    submissions = registrants[0]
    raw = merge(fact_files)
    repairs.add_by_hand(raw, entry["ticker"], registrants)
    kind = _kind(submissions.get("sic"), raw, submissions.get("fiscalYearEnd"))
    metrics = metrics_for(kind)
    by_id = {m.id: m for m in metrics}
    found_years = fiscal_years(raw, by_id["netIncome"], submissions.get("fiscalYearEnd"))
    if kind in ("general", "insurer"):
        repairs.redate_totals(raw, by_id["revenue"], found_years)
    company = Company(raw, metrics + HELPERS, config.TAG_OVERRIDES.get(entry["ticker"]),
                      frozenset(config.OMIT.get(entry["ticker"], ())))
    every_year, gaps = published_years(raw, by_id["netIncome"], found_years)
    years = every_year[-config.ANNUAL_YEARS:]
    more_quarters = quarters(raw, by_id["netIncome"], every_year, gaps)[-config.QUARTERS - 4:]      # four extra, for sums over a year
    all_quarters = more_quarters[-config.QUARTERS:]

    annual = {m.id: [_point(company.annual(m.id, y)) for y in years] for m in metrics}
    for i, year in enumerate(years):
        tagged, worked_out = annual["liabilities"][i], _liabilities(company, year)
        # Some companies put only one kind of liability in the tag for the total.
        if tagged is None or worked_out and tagged["v"] < 0.5 * worked_out["v"]:
            annual["liabilities"][i] = worked_out

    if kind == "general" and not any(annual["revenue"][-3:]):
        # Landlords often tag rent and nothing else. Mortgage lenders own little property, so their rent is small.
        rents = [(company.annual("_rent", y), company.annual("assets", y)) for y in years]
        annual["revenue"] = [_point(rent) if rent and assets and rent.value > 0.05 * assets.value else None
                             for rent, assets in rents]

    if kind in ("general", "insurer") and not all(annual["revenue"]) and entry["ticker"] not in config.OMIT:
        tagged = {(y.start, y.end): p["v"] for y, p in zip(years, annual["revenue"]) if p and p["v"]}
        proven = repairs.proven_revenue(raw, tagged, years)
        annual["revenue"] = [p or _point(proven.get(y.end)) for y, p in zip(years, annual["revenue"])]

    if kind == "bank" and any(annual["netInterestIncome"]) and any(annual["noninterestIncome"]):
        annual["revenue"] = [_bank_revenue(*parts) for parts in zip(
            annual["revenue"], annual["netInterestIncome"], annual["noninterestIncome"])]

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
        before = _opening_equity(company, every_year, position)
        now, income = annual["equity"][i], annual["netIncome"][i]
        average = (now["v"] + before) / 2 if now and before else None
        # With negative equity (heavy buybacks) the ratio is meaningless.
        usable = average and now["v"] > 0 and before > 0 and income
        returns.append(_calculated(round(income["v"] / average * 100, 2), "net income / average equity")
                       if usable else None)
    annual["returnOnEquity"] = returns

    quarterly = {m.id: [_point(company.quarter(m.id, start, end, fy)) for _, start, end, fy in all_quarters]
                 for m in metrics if m.id in QUARTERLY}
    if kind == "bank" and any(quarterly["netInterestIncome"]) and any(quarterly["noninterestIncome"]):
        quarterly["revenue"] = [_bank_revenue(*parts) for parts in zip(
            quarterly["revenue"], quarterly["netInterestIncome"], quarterly["noninterestIncome"])]

    reinvested, financing, leases = None, None, []
    books = capital.Books(raw, config.NOT_ON_SHEET.get(entry["ticker"], ())) if kind == "general" and years and entry["ticker"] not in config.PARTIAL_DEBT \
        and not capital.is_financial(submissions.get("sic")) else None
    if books and not books.insures(submissions.get("sic")):
        by_end = lambda metric: {y.end: p["v"] for y, p in zip(years, annual[metric]) if p}
        rows, reinvested, burden = capital.measure(books, every_year, len(years), by_end("operatingIncome"), by_end("netIncome"), follows)
        annual.update(rows)
        sales = annual["revenue"][-1]
        strength = None if burden["doubtful"] else credit.strength(burden["debt"], burden["cover"], burden["leverage"], sales and sales["v"], submissions.get("sic"),
                                                                       burden["worstFall"], burden["earns"])
        financing = {"strength": strength, "worstFall": burden["worstFall"], "steadiness": credit.steadiness(burden["worstFall"]),
                     "publicFloat": credit.public_float(raw, years[-1].start, years[-1].end, (annual["assets"][-1] or {"v": None})["v"]),
                     "paysTax": books.tax_rate(years[-1].start, years[-1].end, by_end("netIncome").get(years[-1].end)) > 0,
                     "industry": industries.industry(entry["cik"], entry["ticker"], submissions.get("sic"))}
        if burden["debt"] and burden["leases"] > 0.25 * burden["debt"]:
            financing["leasesApart"] = True
            leases.append(f"It also owes {_money(burden['leases'])} on finance leases, which its balance sheet keeps apart from debt. Debt, return on "
                          "capital and cost of capital leave those leases out, which makes the return look higher. Debt / EBITDA and the credit estimate count them.")
        if any(annual["operatingIncome"][-3:]):
            def tax_rate(end: str) -> float:
                year = next((y for y in years if y.start <= end <= y.end), years[-1])
                return books.tax_rate(year.start, year.end, by_end("netIncome").get(year.end))
            earned = [getattr(company.quarter("operatingIncome", start, end, fy), "value", None) for _, start, end, fy in more_quarters]
        else:
            tax_rate, earned = None, [None] * len(more_quarters)
        quarterly.update(capital.measure_quarters(books, more_quarters, len(all_quarters), earned, tax_rate))

    cik = entry["cik"]
    filings = _all_filings(registrants)
    absent = _absent(filings, raw, every_year, [end for _, _, end, _ in all_quarters])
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
                   "returnOnEquity": {"label": "Return on equity", "unit": "percent"},
                   **{k: {"label": label, "unit": unit} for k, (label, unit) in capital.LABELS.items()}})
    covers = cover_shares(raw)
    name = entry.get("name") or universe.display_name(entry["filed_name"], entry["ticker"])
    gap_notes, notice = _gap_notes(name, years, gaps)
    after_gap = [i > 0 and not follows(years[i - 1], y) for i, y in enumerate(years)]
    amount = lambda metric, year: getattr(company.annual(metric, year), "value", None)
    checks = {
        "shell": kind == "general" and 0 < len(years) <= 3 and not any(annual["revenue"]) and _shell_accounts(raw, years[-1]),
        "coverShares": [_shares_on_cover(company, y, covers) for y in years],
        "commonDividends": [amount("_commonDividends", y) for y in years],
        "allDividends": [amount("_allDividends", y) for y in years],
        "sheetMismatch": [_sheet_mismatch(company, y) for y in years],
        "incomeToCommon": [_income_to_common(company, y) for y in years],
        "pretax": [amount("_pretax", y) for y in years],
        "partialRevenue": kind in ("general", "insurer") and [company.partial_revenue(y) for y in years],
        "tagBreaks": {k: v for k, v in breaks.items() if v},
    }
    return {
        "ticker": entry["ticker"], "also": entry["also"], "registrant": submissions["name"], "cik": cik, "kind": kind,
        "name": name, **({"notice": notice} if notice else {}),
        "sector": entry.get("sector") or universe.sector(submissions.get("sic"), raw),
        "industry": submissions.get("sicDescription") or "",
        "exchange": entry["exchange"], "fiscalYearEnd": submissions.get("fiscalYearEnd"),
        "chart": {"tradingview": symbols.tradingview(entry["ticker"], entry["exchange"], cover)},
        "metrics": {k: labels[k] for k in annual},
        "annual": {"periods": [{"label": f"FY{y.label}", "start": y.start, "end": y.end, **({"afterGap": True} if gap else {})}
                               for y, gap in zip(years, after_gap)],
                   "values": annual},
        "quarterly": {"periods": [{"label": l, "start": s, "end": e} for l, s, e, _ in all_quarters],
                      "values": quarterly},
        **({"reinvested": reinvested} if reinvested else {}), **({"financing": financing} if financing else {}),
        "splits": [{"ratio": s.ratio, "after": s.after, "by": s.by} for s in company.splits],
        "notes": [*config.NOTES.get(entry["ticker"], []), *gap_notes, *leases], "restated": restated, "absent": absent,
        "sources": {accn: {"form": form, "filed": filed, "url": filing_url(owner[accn], accn)}
                    for accn, (form, filed) in sorted(details.items())},
        "filings": [f for f in filings if f["form"] in REPORT_FORMS][:8],
        "notices": [f for f in filings if f["form"] in NOTICE_FORMS][:6],
        "_checks": checks,
    }


def _money(value: float) -> str:
    return f"${value / 1e9:.1f} billion" if value >= 1e9 else f"${value / 1e6:.0f} million"


COLUMNS = ("ticker", "name", "sector", "yearEnd", "revenue", "netIncome", "netMargin")


def _summary(company: dict) -> dict:
    """The row for a company in the home page table."""
    latest = {m: (company["annual"]["values"][m] or [None])[-1] for m in ("revenue", "netIncome", "netMargin")}
    return {**{k: company[k] for k in ("ticker", "name", "sector", "also")},
            "yearEnd": company["annual"]["periods"][-1]["end"], **{m: point and point["v"] for m, point in latest.items()}}


def _compact(data) -> str:
    return json.dumps(data, separators=(",", ":"), allow_nan=False)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


_worker: dict = {}


def _start_worker(folder: Path) -> None:
    _worker.update(store=Store(folder), covers=known_exchanges(), today=dt.date.today())


def process(entry: dict) -> dict:
    """Build and check one company. Whatever goes wrong here concerns this company only."""
    store, today = _worker["store"], _worker["today"]
    checked = "former_ciks" in entry or "name" in entry      # one of the ten in config.COMPANIES
    name = entry.get("name") or universe.display_name(entry["filed_name"], entry["ticker"])
    result = {"ticker": entry["ticker"], "name": name, "checked": checked, "errors": [], "warnings": []}
    try:
        ciks = [entry["cik"], *entry.get("former_ciks", [])]
        registrants, facts = [store.read("submissions", c) for c in ciks], [store.read("companyfacts", c) for c in ciks]
        reason = None if checked and all(registrants) and all(facts) else universe.outside(facts[0], registrants[0], today)
        if reason:
            return {**result, "status": "outside", "reason": reason}
        company = build_company(entry, registrants, facts, _worker["covers"].get(entry["ticker"]))
        if checked:
            result["errors"], result["warnings"] = validate.check_company(company, today)
        else:
            if reason := validate.hold_reason(company, today):
                return {**result, "status": "held", "reason": reason}
            validate.blank_doubtful(company)
            errors, warnings = validate.check_company(company, today)
            reminder = repairs.out_of_date(entry["ticker"], registrants)
            result["warnings"] = [*([reminder] if reminder else []), *errors, *warnings]
        public = _compact({k: v for k, v in company.items() if not k.startswith("_")})
        return {**result, "status": "published", "json": public, "summary": _summary(company), "kind": company["kind"]}
    except Exception as error:      # noqa: BLE001  an odd filing must not stop the other companies
        return {**result, "status": "held", "reason": f"could not be read ({type(error).__name__}: {error})"}


def build() -> dict:
    """Write dist/ and return everything validation needs."""
    if config.DIST.exists():
        shutil.rmtree(config.DIST)
    shutil.copytree(config.SITE, config.DIST)
    sec, data = config.CACHE / "sec", config.DIST / "data"
    entries = universe.listed(json.loads((sec / "company_tickers_exchange.json").read_text()))
    results = []
    with multiprocessing.Pool(initializer=_start_worker, initargs=(sec,)) as pool:
        for result in pool.imap_unordered(process, entries, chunksize=16):
            if result["status"] == "published":
                _write(data / "companies" / f"{result['ticker']}.json", result.pop("json"))
            results.append(result)
    results.sort(key=lambda r: r["ticker"])
    rows = sorted((r["summary"] for r in results if r["status"] == "published"), key=lambda s: -(s["revenue"] or 0))
    _write(data / "companies.json", _compact({"columns": COLUMNS, "rows": [[row[c] for c in COLUMNS] for row in rows]}))
    # Every page needs this one for search, so it holds as little as possible.
    _write(data / "search.json", _compact([[r["ticker"], r["name"], *r["also"]] for r in rows]))
    econ = economy.build(config.CACHE / "economy")
    _write(data / "economy.json", _compact(econ))
    curve = econ["yields"]["latest"]
    _write(data / "build.json", _compact({"built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                          "companies": len(rows), "treasury10": {"date": curve["date"], "rate": curve["curve"]["10Y"]}}))
    return {"companies": results, "economy": econ, "bulk": Store(sec).bulk}


def report(results: list[dict]) -> str:
    """What was published, what was not, and why. Saved to cache/report.txt."""
    groups = {s: [r for r in results if r["status"] == s] for s in ("published", "held", "outside")}
    lines = [f"{len(groups['published'])} companies published, {len(groups['held'])} held back, "
             f"{len(groups['outside'])} listed companies not covered"]
    for status in ("outside", "held"):
        reasons = Counter(r["reason"].split(" (")[0] if status == "outside" else r["reason"].split(":")[0] for r in groups[status])
        lines += [f"  {status}: {count} {reason}" for reason, count in reasons.most_common()]
    lines += ["", *(f"held {r['ticker']}: {r['reason']}" for r in groups["held"]),
              *(f"warning {w}" for r in groups["published"] for w in r["warnings"])]
    return "\n".join(lines) + "\n"
