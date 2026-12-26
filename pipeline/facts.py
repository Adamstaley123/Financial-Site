"""Turn a raw companyfacts file into one value per metric per period.

companyfacts repeats each number in every filing that mentions it, labels rows with the
*filing's* fiscal year rather than the number's, and mixes in forms whose figures are
rounded. So: keep 10-K/10-Q rows only, key by the dates the number covers, and take the
most recent filing.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from dataclasses import dataclass, replace

from .metrics import Metric

FORMS = {"10-K", "10-K/A", "10-KT", "10-KT/A", "10-Q", "10-Q/A"}
ANNUAL_FORMS = {"10-K", "10-K/A"}
ANNUAL_DAYS = range(350, 381)     # 52 or 53 weeks
QUARTER_DAYS = range(80, 101)
SPLIT_RATIOS = (1.5, 2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 30, 40, 50)


@dataclass(frozen=True)
class Fact:
    start: str | None
    end: str
    value: float
    tag: str
    filing: str
    form: str
    filed: str
    filing_fy: int | None = None
    derived: str | None = None

    @property
    def days(self) -> int:
        return (date(self.end) - date(self.start)).days + 1 if self.start else 0

    @property
    def period(self) -> tuple[str | None, str]:
        return self.start, self.end


def date(text: str) -> dt.date:
    return dt.date.fromisoformat(text)


def rows(raw: dict, tag: str, unit: str) -> list[Fact]:
    entries = raw["facts"].get("us-gaap", {}).get(tag, {}).get("units", {}).get(unit, [])
    return [Fact(e.get("start"), e["end"], e["val"], tag, e["accn"], e["form"], e["filed"], e.get("fy"))
            for e in entries if e["form"] in FORMS and e["val"] is not None]


def _precision(value: float) -> int:
    """Significant digits, to prefer 1,234,567 over a rounded 1,200,000 in the same filing."""
    return len(f"{abs(value):.6f}".rstrip("0").replace(".", "").strip("0"))


def by_period(raw: dict, metric: Metric) -> dict[tuple, list[Fact]]:
    """Every surviving fact for each period, best first."""
    rank = {tag: i for i, tag in enumerate(metric.tags)}
    tier = {tag: i for i, tags in enumerate(metric.tiers) for tag in tags}
    periods: dict[tuple, list[Fact]] = defaultdict(list)
    for tag in metric.tags:
        for fact in rows(raw, tag, metric.unit):
            if bool(fact.start) != metric.instant:
                periods[fact.period].append(fact)
    for facts in periods.values():
        # Best tier, then newest filing, then first listed tag, then most precise value.
        facts.sort(key=lambda f: (rank[f.tag], -_precision(f.value)))
        facts.sort(key=lambda f: (f.filed, f.filing), reverse=True)
        facts.sort(key=lambda f: tier[f.tag])
    return dict(periods)


def merge(files: list[dict]) -> dict:
    """Join the companyfacts of a registrant and its predecessors."""
    merged: dict = {"facts": {}}
    for raw in files:
        for taxonomy, tags in raw["facts"].items():
            for tag, body in tags.items():
                units = merged["facts"].setdefault(taxonomy, {}).setdefault(tag, {"units": {}})["units"]
                for unit, entries in body["units"].items():
                    units.setdefault(unit, []).extend(entries)
    return merged


# --- share splits ---------------------------------------------------------------------

@dataclass(frozen=True)
class Split:
    ratio: float     # 4.0 for 4-for-1, 0.1 for 1-for-10
    after: str       # last filing still on the old basis
    by: str          # first filing on the new basis


def _clean_ratio(new: float, old: float) -> float | None:
    if new <= 0 or old <= 0:
        return None
    forward = new >= old
    raw = new / old if forward else old / new
    for ratio in SPLIT_RATIOS:
        if abs(raw / ratio - 1) < 0.01:
            return float(ratio) if forward else 1 / ratio
    return None


def find_splits(raw: dict, shares: Metric, eps: Metric) -> list[Split]:
    """Later filings restate old share counts and EPS after a split; the jump reveals the ratio.

    One split shows up in many periods, each giving a window (last old filing, first
    restated filing]. Overlapping windows with the same ratio are the same split. EPS is
    needed too: companies with several share classes often tag no company-wide share count.
    """
    seen: list[Split] = []
    for metric, tag in [(m, t) for m in (shares, eps) for t in m.tags]:
        history = defaultdict(list)
        for fact in rows(raw, tag, metric.unit):
            history[fact.period].append(fact)
        for facts in history.values():
            facts.sort(key=lambda f: (f.filed, f.filing))
            for old, new in zip(facts, facts[1:]):
                if metric is eps and min(old.value, new.value) < 0.5:
                    continue      # too few digits to tell a ratio from rounding
                pair = (old.value, new.value) if metric is eps else (new.value, old.value)
                ratio = _clean_ratio(*pair)
                if ratio and new.filed > old.filed:
                    seen.append(Split(ratio, old.filed, new.filed))
    merged: list[Split] = []
    counts: list[int] = []
    for window in sorted(seen, key=lambda s: (s.by, s.after)):
        for i, known in enumerate(merged):
            after, by = max(known.after, window.after), min(known.by, window.by)
            if abs(known.ratio - window.ratio) < 1e-9 and after < by:
                merged[i] = Split(known.ratio, after, by)
                counts[i] += 1
                break
        else:
            merged.append(window)
            counts.append(1)
    # A single odd restatement is more likely a filing error than a split.
    return [split for split, count in zip(merged, counts) if count >= 2]


def split_adjust(fact: Fact, metric: Metric, splits: list[Split]) -> Fact:
    if not (metric.per_share or metric.share_count):
        return fact
    factor = 1.0
    for split in splits:
        if fact.filed < split.by:
            factor *= split.ratio
    if factor == 1.0:
        return fact
    value = fact.value / factor if metric.per_share else fact.value * factor
    return replace(fact, value=round(value, 4), derived="split-adjusted")


# --- fiscal calendar ------------------------------------------------------------------

@dataclass(frozen=True)
class Year:
    start: str
    end: str
    label: int


def _near_year_end(end: str, mmdd: str) -> bool:
    day = date(end)
    month, dom = int(mmdd[:2]), min(int(mmdd[2:]), 28)
    return any(abs((day - dt.date(year, month, dom)).days) <= 12 for year in (day.year - 1, day.year, day.year + 1))


def fiscal_years(raw: dict, net_income: Metric, year_end: str) -> list[Year]:
    """Fiscal years, oldest first, labelled the way the company labels them."""
    spans: dict[str, str] = {}
    own_label: dict[str, int] = {}
    latest_end: dict[str, str] = defaultdict(str)
    annual = [f for tag in net_income.tags for f in rows(raw, tag, "USD")
              if f.form in ANNUAL_FORMS and f.start and f.days in ANNUAL_DAYS and _near_year_end(f.end, year_end)]
    for fact in annual:
        spans[fact.end] = fact.start
        latest_end[fact.filing] = max(latest_end[fact.filing], fact.end)
    for fact in annual:
        if fact.form == "10-K" and fact.filing_fy and fact.end == latest_end[fact.filing]:
            own_label[fact.end] = fact.filing_fy

    # Retailers disagree: the year ending January 2026 is 2026 at Walmart, 2025 at Home Depot.
    # Take each company's usual offset. The 10 days keep a 2 January year end in the old year.
    def base(end: str) -> int:
        return (date(end) - dt.timedelta(days=10)).year

    offsets = Counter(label - base(end) for end, label in own_label.items())
    offset = offsets.most_common(1)[0][0] if offsets else 0
    if offset not in (-1, 0):
        offset = 0
    return [Year(spans[end], end, base(end) + offset) for end in sorted(spans)]


# --- values per period ----------------------------------------------------------------

def _first_filed(facts: list[Fact]) -> Fact:
    return min((f for f in facts if f.tag == facts[0].tag), key=lambda f: (f.filed, f.filing))


class Company:
    """Answers "what was this metric in this period?" for one companyfacts file."""

    def __init__(self, raw: dict, metrics: tuple[Metric, ...], overrides: dict | None = None,
                 omit: frozenset = frozenset()):
        self._omit = omit
        metrics = tuple(replace(m, tiers=(overrides or {}).get(m.id, m.tiers)) for m in metrics)
        self._metrics = {m.id: m for m in metrics}
        self.splits = find_splits(raw, self._metrics["dilutedShares"], self._metrics["epsDiluted"])
        self.history = {m.id: by_period(raw, m) for m in metrics}

    def value(self, metric_id: str, start: str | None, end: str) -> Fact | None:
        facts = self.history[metric_id].get((start, end))
        if not facts:
            return None
        return split_adjust(facts[0], self._metrics[metric_id], self.splits)

    def annual(self, metric_id: str, year: Year) -> Fact | None:
        metric = self._metrics[metric_id]
        if (metric_id, year.end) in self._omit:
            return None
        return self.value(metric_id, None if metric.instant else year.start, year.end)

    def alongside(self, metric_id: str, end: str, filing: str) -> Fact | None:
        """A balance sheet item from one particular filing, for sums that must be consistent."""
        return next((f for f in self.history[metric_id].get((None, end), []) if f.filing == filing), None)

    def restated(self, metric_id: str, year: Year) -> tuple[Fact, Fact] | None:
        """(first, current) if later filings changed the figure by more than 2%."""
        facts = self.history[metric_id].get((year.start, year.end))
        if not facts:
            return None
        first = min(facts, key=lambda f: (f.filed, f.filing))
        if not first.value or abs(facts[0].value / first.value - 1) <= 0.02:
            return None
        return first, facts[0]

    def quarter(self, metric_id: str, start: str, end: str, year_start: str) -> Fact | None:
        """A quarter as reported or, failing that, the gap between two year-to-date figures.

        10-Ks do not report the fourth quarter, and cash flow is only ever year to date.
        """
        metric = self._metrics[metric_id]
        if metric.instant:
            return self.value(metric_id, None, end)
        direct = self.value(metric_id, start, end)
        if direct or not metric.additive:
            return direct
        before = (date(start) - dt.timedelta(days=1)).isoformat()
        longer = self.history[metric_id].get((year_start, end))
        shorter = self.history[metric_id].get((year_start, before))
        if not longer or not shorter or not self._same_measure(metric, longer[0].tag, shorter[0].tag):
            return None
        latest = longer[0].value - shorter[0].value
        # If the two figures were restated differently, their difference means nothing.
        original = _first_filed(longer).value - _first_filed(shorter).value
        if abs(latest - original) > 0.01 * abs(longer[0].value):
            return None
        return replace(longer[0], start=start, value=latest, derived="year-to-date difference")

    def _same_measure(self, metric: Metric, a: str, b: str) -> bool:
        """Two tags are interchangeable if this company has reported equal values under both."""
        if a == b:
            return True
        if not any(a in tier and b in tier for tier in metric.tiers):
            return False
        agree = total = 0
        for facts in self.history[metric.id].values():
            values = {(f.filing, f.tag): f.value for f in facts}
            for filing in {f.filing for f in facts}:
                one, other = values.get((filing, a)), values.get((filing, b))
                if one and other:
                    total += 1
                    agree += abs(one / other - 1) < 0.005
        return total > 0 and agree >= 0.9 * total

    def tag_breaks(self, metric_id: str, years: list[Year]) -> list[str]:
        """Years where the tag changed and the two tags disagree about the same period."""
        problems = []
        chosen = [(y, self.annual(metric_id, y)) for y in years]
        chosen = [(y, f) for y, f in chosen if f]
        for (old_year, old), (new_year, new) in zip(chosen, chosen[1:]):
            if old.tag == new.tag:
                continue
            for year in (old_year, new_year):
                facts = self.history[metric_id].get((None if old.start is None else year.start, year.end), [])
                a = next((f.value for f in facts if f.tag == old.tag), None)
                b = next((f.value for f in facts if f.tag == new.tag), None)
                if a and b and abs(a / b - 1) > 0.01:
                    problems.append(f"FY{year.label}: {old.tag}={a:,.0f} but {new.tag}={b:,.0f}")
        return problems


def quarters(raw: dict, net_income: Metric, years: list[Year]) -> list[tuple[str, str, str, str]]:
    """(label, start, end, fiscal year start) for each quarter, oldest first."""
    if not years:
        return []
    found: dict[str, str] = {}
    cumulative: dict[str, set[str]] = defaultdict(set)
    for tag in net_income.tags:
        for fact in rows(raw, tag, "USD"):
            if not fact.start:
                continue
            if fact.days in QUARTER_DAYS:
                found[fact.end] = fact.start
            cumulative[fact.start].add(fact.end)
    for year in years:   # fourth quarters: from the end of the nine months to the year end
        for end in cumulative[year.start]:
            gap = (date(year.end) - date(end)).days
            if gap in QUARTER_DAYS:
                found[year.end] = (date(end) + dt.timedelta(days=1)).isoformat()
    starts = [(y.start, y.label) for y in years]
    starts.append(((date(years[-1].end) + dt.timedelta(days=1)).isoformat(), years[-1].label + 1))
    result = []
    for end in sorted(found):
        inside = [(s, label) for s, label in starts if s <= end]
        if not inside:
            continue
        year_start, label = inside[-1]
        number = round((date(end) - date(year_start)).days / 91.3)
        if 1 <= number <= 4:
            result.append((f"Q{number} FY{label}", found[end], end, year_start))
    return result
