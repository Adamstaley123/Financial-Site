"""Checks on each company, and on the build as a whole before it may replace the live site.

The ten companies in config.COMPANIES are held to every check: any failure stops the build.
For the rest, a company we cannot trust is held back, a figure we cannot trust is left blank,
and anything merely unusual is a warning. Only a widespread problem stops the build.
"""
from __future__ import annotations

import datetime as dt
import os
import re

from . import config, industries
from .metrics import REQUIRED

NEVER_NEGATIVE = ("capex", "assets", "cash", "deposits", "research", "dilutedShares", "dividendPerShare")
AVERAGED = ("returnOnCapital", "returnOnCapital3", "returnBeforeGoodwill", "reinvested", "rateOnDebt")      # also use the balance sheet before
FORBIDDEN_KEYS = re.compile(r'"(price|close|marketCap|market_cap|pe|peRatio|priceEarnings)"\s*:', re.I)


def _age(day: str, today: dt.date) -> int:
    return (today - dt.date.fromisoformat(day)).days


def _eps_gap(eps: float, shares: float, income: float) -> float:
    """How far EPS x shares is from net income, beyond what rounding EPS to a cent explains."""
    return abs(eps * shares - income) - 0.005 * shares


def hold_reason(company: dict, today: dt.date) -> str | None:
    """Why a company should not be shown at all."""
    periods, values = company["annual"]["periods"], company["annual"]["values"]
    if len(periods) < config.FIRST_YEARS:
        return f"too few fiscal years: {len(periods)}"
    if company["_checks"].get("shell"):
        return "newest 10-K is from the shell it merged with"
    # Older figures are still worth showing if SEC's feed merely lacks the latest 10-K. The page says so.
    # The same goes for a newest year that was reported in parts.
    awaited = "notice" in company or any(f["form"] == "10-K" for f in company["absent"])
    if _age(periods[-1]["end"], today) > (850 if awaited else 480):
        return f"figures out of date: newest fiscal year ended {periods[-1]['end']}"
    if len({p["label"] for p in periods}) != len(periods):
        return "two fiscal years share a label"
    for metric in ("netIncome", "assets"):
        if values[metric][-1] is None:
            return f"missing from the newest year: {metric}"
    return None


def _correct_eps(eps: dict, shares: dict, income: dict, target: float, pretax: float | None, cover: float | None) -> None:
    """Undo slips in units or sign, but only where EPS x shares then equals net income."""
    def fits(e: float, s: float, i: float) -> bool:
        return _eps_gap(e, s, i) <= 0.03 * abs(i)

    e, s = eps["v"], shares["v"]
    plausible = lambda count: count < 2e10 and (not cover or 1 / 20 < count / cover < 20)
    for factor in (1e3, 1e6):
        if plausible(s * factor) and fits(e, s * factor, target):
            shares.update(v=s * factor, derived="units corrected")
            return
        if abs(e) >= 100 and fits(e / factor, s, target):
            eps.update(v=round(e / factor, 4), derived="units corrected")
            return
        if plausible(s / factor) and fits(e, s / factor, target):
            shares.update(v=s / factor, derived="units corrected")
            return
    if abs(e) >= 3 and fits(e / 100, s, target):      # in cents
        eps.update(v=round(e / 100, 4), derived="units corrected")
    elif fits(-e, s, target) and pretax and abs(target) > 0.01 * s:
        # One of the two has the wrong sign. Income before tax shows which.
        if (pretax < 0) == (target < 0):
            eps.update(v=-e, derived="sign corrected")
        elif income["v"] == target:
            income.update(v=-target, derived="sign corrected")


def _dividend_doubtful(per_share: float, shares: float, common: float | None, total: float | None, around: list[float]) -> bool:
    """Compare with the dividends actually paid. The usual slip is one to three quarters' dividends given as the year's."""
    paid = common or total
    if not paid or paid < 1e6:
        return False
    share = per_share * shares / paid
    # The total may include preferred dividends, so falling well short of it proves little.
    dip = len(around) == 2 and per_share < 0.85 * min(around)
    return share > 2.5 or 0.2 < share < 0.3 or bool(common) and share < 0.4 or dip and share < 0.85


def _spike(points: list, i: int) -> bool:
    """A single year hundreds of times larger than the years around it."""
    around = [p["v"] for p in (points[i - 1] if i else None, points[i + 1] if i + 1 < len(points) else None) if p]
    return bool(around) and min(around) > 0 and points[i]["v"] > 200 * max(around)


def _check_quarters(company: dict) -> None:
    """Quarters should add up to their year."""
    periods, values = company["quarterly"]["periods"], company["quarterly"]["values"]
    for i, year in enumerate(company["annual"]["periods"]):
        inside = [j for j, q in enumerate(periods) if year["start"] <= q["start"] and q["end"] <= year["end"]]
        whole, points = company["annual"]["values"]["revenue"][i], [values["revenue"][j] for j in inside]
        if len(inside) != 4 or None in points or not whole or whole["v"] <= 0:
            continue
        total = sum(p["v"] for p in points)
        for j, point in zip(inside, points):
            if point["v"] > 0.8 * whole["v"] and total - point["v"] > 0.4 * whole["v"]:
                values["revenue"][j] = None      # the whole year's figure with a quarter's dates
                break
        else:
            if abs(total - whole["v"]) > 0.05 * whole["v"]:
                company["notes"].append(f"The four quarters of {year['label']} do not add up to that year's revenue. The usual "
                                        "reason is that the year was later restated to leave out a business that was sold.")


def blank_doubtful(company: dict) -> None:
    """Correct obvious slips, remove figures that contradict each other, and say so on the page."""
    periods, values, checks = company["annual"]["periods"], company["annual"]["values"], company["_checks"]
    removed = {}

    def blank(i: int, *metrics: str) -> None:
        for metric in metrics:
            if metric in values and i < len(periods):
                values[metric][i] = None

    for metric in ("research", "cash", "capex"):
        points = values.get(metric, [])
        for i in [i for i, p in enumerate(points) if p and _spike(points, i)]:
            blank(i, metric, "freeCashFlow" if metric == "capex" else metric)
    _check_quarters(company)
    for i, period in enumerate(periods):
        for metric in NEVER_NEGATIVE:
            if (point := (values.get(metric) or [None] * len(periods))[i]) and point["v"] < 0:
                blank(i, metric, "freeCashFlow" if metric == "capex" else metric)
        if checks["partialRevenue"] and checks["partialRevenue"][i]:
            blank(i, "revenue", "netMargin", "operatingMargin")
            removed.setdefault("Revenue", []).append(period["label"])
        eps, shares, income = values["epsDiluted"][i], values["dilutedShares"][i], checks["incomeToCommon"][i]
        if shares and shares["v"] == 0:
            blank(i, "dilutedShares")
            shares = None
        if eps and shares and income and _eps_gap(eps["v"], shares["v"], income) > 0.25 * abs(income):
            before = values["netIncome"][i]["v"] if values["netIncome"][i] else None
            _correct_eps(eps, shares, values["netIncome"][i] or {"v": None}, income, checks["pretax"][i], checks["coverShares"][i])
            if before is not None and values["netIncome"][i]["v"] != before:
                income = checks["incomeToCommon"][i] = -income
                blank(i, "netMargin", "returnOnEquity")
        # Usually a share count or EPS tagged a thousand times too big or too small.
        if eps and shares and income and _eps_gap(eps["v"], shares["v"], income) > 0.25 * abs(income):
            blank(i, "epsDiluted", "dilutedShares")
            removed.setdefault("Earnings per share and share count", []).append(period["label"])
        if checks["sheetMismatch"][i]:
            blank(i, "assets", "liabilities", "equity", "returnOnEquity", "totalDebt", "netDebt", "investedCapital", *AVERAGED, "debtToEbitda")
            blank(i + 1, "returnOnEquity", *AVERAGED)      # it averages in this year's equity
            for later in (i + 2, i + 3):
                blank(later, "returnOnCapital3")
            if i == len(periods) - 1 and company.get("financing"):
                company["financing"]["strength"] = None
            checks["sheetMismatch"][i] = None
            removed.setdefault("Assets, liabilities and equity", []).append(period["label"])
        eps, shares, cover = values["epsDiluted"][i], values["dilutedShares"][i], checks["coverShares"][i]
        if shares and cover and not eps and not 1 / 20 < shares["v"] / cover < 20:
            for factor in (1e3, 1e-3, 1e6, 1e-6):
                if 0.5 < shares["v"] * factor / cover < 2:
                    shares.update(v=shares["v"] * factor, derived="cover units corrected")
                    break
            else:
                blank(i, "dilutedShares")
                shares = None
        dividend = values["dividendPerShare"][i]
        around = [p["v"] for p in values["dividendPerShare"][max(i - 1, 0):i + 2] if p and p is not dividend]
        if dividend and dividend["v"] > 0 and not shares and checks["allDividends"][i] == 0:
            blank(i, "dividendPerShare")      # nothing was paid, and we cannot tell what else it might be
        elif dividend and shares and _dividend_doubtful(dividend["v"], shares["v"], checks["commonDividends"][i],
                                                      checks["allDividends"][i], around):
            blank(i, "dividendPerShare")
            removed.setdefault("Dividends per share", []).append(period["label"])
    for i in range(1, len(periods)):
        now, before = values["dilutedShares"][i], values["dilutedShares"][i - 1]
        if now and before and now["v"] < 0.55 * before["v"]:
            company["notes"].append(f"The share count drops sharply in {periods[i]['label']}. The usual reasons are a merger, a change of share "
                                    "structure or a reverse split that older filings were never adjusted for. Per-share figures "
                                    "before and after may not be comparable.")
    for what, labels in removed.items():
        company["notes"].append(f"{what} for {', '.join(labels)} are blank because the figures in SEC's data "
                                "do not agree with each other. Check the filing.")


def check_company(company: dict, today: dt.date) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    name = company["ticker"]
    periods, values = company["annual"]["periods"], company["annual"]["values"]
    if len(periods) < 5:
        errors.append(f"{name}: only {len(periods)} fiscal years found")

    def number(metric, i):
        point = values.get(metric, [None] * len(periods))[i]
        return point["v"] if point else None

    ends = [dt.date.fromisoformat(p["end"]) for p in periods]
    for a, b, label in zip(ends, ends[1:], (p["label"] for p in periods[1:])):
        if not 350 <= (b - a).days <= 380:
            errors.append(f"{name}: a fiscal year is missing before {label}")
    if len({p["label"] for p in periods}) != len(periods):
        errors.append(f"{name}: two fiscal years share a label")
    # A 10-K is due 60 to 90 days after year end, so the newest year is at most ~15 months old.
    if _age(periods[-1]["end"], today) > 480:
        errors.append(f"{name}: newest fiscal year ended {periods[-1]['end']}")
    quarters = company["quarterly"]["periods"]
    if company["absent"]:
        warnings.append(f"{name}: SEC's facts feed lacks {len(company['absent'])} filed report(s)")
    elif not quarters or _age(quarters[-1]["end"], today) > 240:
        errors.append(f"{name}: newest quarter ended {quarters[-1]['end'] if quarters else 'never'}")

    for metric in REQUIRED[company["kind"]]:
        for i in range(len(periods)):
            if number(metric, i) is None:
                recent = i >= len(periods) - 3
                (errors if recent else warnings).append(f"{name}: no {metric} for {periods[i]['label']}")
    if not company["chart"]["tradingview"]:
        warnings.append(f"{name}: no chart symbol")

    for i, period in enumerate(periods):
        label = f"{name} {period['label']}"
        mismatch = company["_checks"]["sheetMismatch"][i]
        if mismatch:
            errors.append(f"{label}: assets {mismatch[0]:,.0f} do not match liabilities and equity {mismatch[1]:,.0f}")
        revenue = number("revenue", i)
        if revenue is not None and revenue <= 0:
            errors.append(f"{label}: revenue is {revenue:,.0f}")
        if i and revenue and number("revenue", i - 1) and not 0.33 < revenue / number("revenue", i - 1) < 3:
            errors.append(f"{label}: revenue changed more than threefold")
        eps, shares = number("epsDiluted", i), number("dilutedShares", i)
        income = company["_checks"]["incomeToCommon"][i]
        if eps and shares and income and _eps_gap(eps, shares, income) > 0.05 * abs(income):
            errors.append(f"{label}: EPS x shares is {eps * shares:,.0f}, net income is {income:,.0f}")
        # Net income / EPS implies a share count. A sudden jump means a split was missed.
        if i and eps and income and abs(eps) >= 0.3:
            eps_before, income_before = number("epsDiluted", i - 1), company["_checks"]["incomeToCommon"][i - 1]
            if eps_before and income_before and abs(eps_before) >= 0.3:
                jump = (income / eps) / (income_before / eps_before)
                if not 0.7 < jump < 1.43:
                    errors.append(f"{label}: implied share count changed {jump:.2f}x, so a split may be missing")
    for metric, problems in company["_checks"]["tagBreaks"].items():
        warnings += [f"{name} {metric}: {p}" for p in problems]
    return errors, warnings


def check_economy(econ: dict, today: dt.date) -> list[str]:
    errors = []
    curve = econ["yields"]["latest"]
    if _age(curve["date"], today) > 7:
        errors.append(f"Treasury yields stop at {curve['date']}")
    for maturity in ("3M", "2Y", "10Y", "30Y"):
        rate = curve["curve"][maturity]
        if rate is None or not -2 < rate < 25:
            errors.append(f"{maturity} Treasury yield is {rate}")
    debt = econ["debt"]["latest"]
    if _age(debt["date"], today) > 10:
        errors.append(f"National debt stops at {debt['date']}")
    if abs(debt["public"] + debt["intragovernmental"] - debt["total"]) > 1:
        errors.append("National debt parts do not add up to the total")
    if not 0.9 < debt["total"] / econ["debt"]["yearAgo"]["total"] < 1.25:
        errors.append("National debt moved implausibly in a year")
    cpi = econ["inflation"]["latest"]
    # CPI for a month arrives mid next month; allow one release to be a few weeks late.
    if _age(cpi["month"] + "-01", today) > 100:
        errors.append(f"CPI stops at {cpi['month']}")
    if cpi["all"] is None or not -5 < cpi["all"] < 25:
        errors.append(f"CPI annual change is {cpi['all']}")
    return errors


def check_files() -> list[str]:
    errors = []
    for page in ("index.html", "company.html", "compare.html", "economy.html"):
        if not (config.DIST / page).exists():
            errors.append(f"{page} is missing")
    email = os.environ.get("SEC_CONTACT_EMAIL", "").strip()
    for path in config.DIST.rglob("*"):
        if path.suffix not in {".json", ".html", ".js", ".css"}:
            continue
        text = path.read_text()
        if email and email in text:
            errors.append(f"{path.name} contains the SEC contact address")
        if path.suffix == ".json" and FORBIDDEN_KEYS.search(text):
            errors.append(f"{path.name} contains a price or valuation field")
    return errors


def check_coverage(results: list[dict], bulk: bool) -> list[str]:
    errors = []
    published = [r for r in results if r["status"] == "published"]
    held = [r for r in results if r["status"] == "held"]
    here = {r["ticker"] for r in published}
    for company in config.COMPANIES:
        if company["ticker"] not in here:
            reason = next((r["reason"] for r in results if r["ticker"] == company["ticker"]), "not in SEC's ticker list")
            errors.append(f"{company['ticker']}: not published: {reason}")
    if bulk:      # with only a few files in cache/, a small build is expected
        if len(published) < config.MIN_COMPANIES:
            errors.append(f"only {len(published)} companies could be published; expected at least {config.MIN_COMPANIES}")
        if len(held) > config.MAX_HELD_SHARE * (len(held) + len(published)):
            errors.append(f"{len(held)} companies were held back, more than {config.MAX_HELD_SHARE:.0%}")
    return errors


def validate(result: dict, today: dt.date | None = None) -> tuple[list[str], list[str]]:
    """(errors that stop the build, warnings about the ten checked companies)"""
    today = today or dt.date.today()
    errors = check_files() + check_economy(result["economy"], today) + check_coverage(result["companies"], result["bulk"])
    warnings = []
    for company in result["companies"]:
        if company["checked"]:
            errors += company["errors"]
            warnings += company["warnings"]
    if industries.out_of_date(today):
        warnings.append(f"the industry averages of {industries.AS_OF} are over a year old. industries.py says where to get new ones")
    return errors, warnings
