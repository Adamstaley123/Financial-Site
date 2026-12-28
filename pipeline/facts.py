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
QUARTERLY_FORMS = {"10-Q", "10-Q/A"}
ANNUAL_DAYS = range(350, 381)     # 52 or 53 weeks, or the first year after a January merger
QUARTER_DAYS = range(80, 101)
# Small companies do reverse splits of almost any size, such as 1-for-12 or 1-for-35.
SPLIT_RATIOS = (1.25, 1.5, *range(2, 41), 45, 50, 60, 70, 75, 80, 90, 100, 125, 150, 200, 250, 300, 375, 400, 500, 600, 750)
BASIC_SHARES = "WeightedAverageNumberOfSharesOutstandingBasic"      # steadier than diluted, which a loss changes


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
    return [Fact(e.get("start"), e["end"], e["val"], tag, e["accn"], e["form"], e["filed"], e.get("fy"), e.get("how"))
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
            if bool(fact.start) == metric.instant:
                continue
            if fact.form in QUARTERLY_FORMS and fact.days in ANNUAL_DAYS:
                continue      # 10-Qs sometimes give a quarter's figure the dates of the whole year
            periods[fact.period].append(fact)
    for facts in periods.values():
        # Best tier, then newest filing, then first listed tag, then most precise value.
        facts.sort(key=lambda f: (rank[f.tag], -_precision(f.value)))
        facts.sort(key=lambda f: (f.filed, f.filing), reverse=True)
        facts.sort(key=lambda f: tier[f.tag])
    return dict(periods)


# Pairs of lines that add up to total revenue.
REVENUE_SUMS = (("GrossProfit", "CostOfRevenue"), ("GrossProfit", "CostOfGoodsAndServicesSold"),
                ("OperatingIncomeLoss", "CostsAndExpenses"), ("OperatingIncomeLoss", "OperatingExpenses"))


def implied_revenue(raw: dict) -> dict[tuple, list[tuple[str, float]]]:
    """What revenue must be for the rest of the income statement to add up, per (filing, period)."""
    values = {tag: {(f.filing, f.period): f.value for f in rows(raw, tag, "USD")}
              for tag in {tag for pair in REVENUE_SUMS for tag in pair}}
    implied = defaultdict(list)
    for a, b in REVENUE_SUMS:
        for key in values[a].keys() & values[b].keys():
            implied[key].append((a, values[a][key] + values[b][key]))
    return implied


def total_first(facts: list[Fact], implied: list[tuple[str, float]]) -> list[Fact]:
    """Put total revenue first when a filing's "Revenues" turns out to be only a part of it."""
    first = facts[0]
    rivals = [f for f in facts[1:] if f.filing == first.filing and f.tag != first.tag]
    matches = lambda f: any(total and abs(f.value / total - 1) < 0.005 for _, total in implied)
    if not rivals or matches(first):
        return facts
    # Within 2%, the first is usually net sales plus sundry income, which is also a fair total.
    better = next((f for f in rivals if matches(f) and abs(first.value - f.value) > 0.02 * abs(f.value)), None)
    if not better and first.tag == "Revenues":
        # Beyond 500 times larger, it is the rival that has the wrong units.
        better = next((f for f in rivals if f.value > 2 * first.value
                       and (first.value <= 0 or f.value < 500 * first.value)), None)
    return [better, *(f for f in facts if f is not better)] if better else facts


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
        if abs(raw / ratio - 1) < 0.01 and (ratio <= 50 or not forward):      # nobody splits 100-for-1
            return float(ratio) if forward else 1 / ratio
    return None


def _eps_confirms(pairs: list[tuple[float, float]], ratio: float) -> bool:
    """Whether any (old, new) EPS moved by this ratio, as far as rounding to a cent lets us tell."""
    return any(abs(old) >= 0.1 and new and abs(old - new * ratio) <= 0.005 * ratio + 0.005 + 0.01 * abs(old)
               and abs(old - new) > 0.05 * abs(old) for old, new in pairs)


def _without_combinations(splits: list[Split]) -> list[Split]:
    """Two splits close together also show up as one with the combined ratio. Keep the two."""
    kept = list(splits)
    for both in splits:
        parts = [s for s in kept if s is not both and s.after < both.by and s.by > both.after]
        pair = next(((a, b) for i, a in enumerate(parts) for b in parts[i + 1:]
                     if abs(a.ratio * b.ratio / both.ratio - 1) < 1e-6 and 1 not in (a.ratio, b.ratio)), None)
        if pair:      # a filing on the combined basis has had both splits, so neither came later
            kept = [replace(s, by=min(s.by, both.by)) if s in pair else s for s in kept if s is not both]
    return kept


def _one_per_event(splits: list[Split], counts: dict[Split, int]) -> list[Split]:
    """After a merger each quarter can be restated by a slightly different ratio. Keep the best attested one."""
    kept: list[Split] = []
    for split in sorted(splits, key=lambda s: -counts[s]):
        same = [k for k in kept if (k.ratio < 1) == (split.ratio < 1) and 1 / 3.5 < k.ratio / split.ratio < 3.5
                and split.after < k.by and k.after < split.by]
        if same:
            kept[kept.index(same[0])] = replace(same[0], by=min(same[0].by, split.by))
        else:
            kept.append(split)
    return sorted(kept, key=lambda s: (s.by, s.after))


def find_splits(raw: dict, shares: Metric, eps: Metric) -> list[Split]:
    """Later filings restate old share counts and EPS after a split; the jump reveals the ratio.

    One split shows up in many periods, each giving a window (last old filing, first
    restated filing]. Overlapping windows with the same ratio are the same split. EPS is
    needed too: companies with several share classes often tag no company-wide share count.
    """
    seen: list[tuple[Split, bool]] = []      # and whether only the basic share count shows it
    eps_pairs: list[tuple[float, float]] = []
    for metric, tag in [(m, t) for m in (shares, eps) for t in m.tags] + [(shares, BASIC_SHARES)]:
        history = defaultdict(list)
        for fact in rows(raw, tag, metric.unit):
            history[fact.period].append(fact)
        for facts in history.values():
            facts.sort(key=lambda f: (f.filed, f.filing))
            for old, new in zip(facts, facts[1:]):
                if metric is eps and new.filed > old.filed:
                    eps_pairs.append((old.value, new.value))
                if metric is eps and min(old.value, new.value) < 0.5:
                    continue      # too few digits to tell a ratio from rounding
                pair = (old.value, new.value) if metric is eps else (new.value, old.value)
                ratio = _clean_ratio(*pair)
                if ratio and new.filed > old.filed:
                    seen.append((Split(ratio, old.filed, new.filed), tag == BASIC_SHARES))
    merged: list[Split] = []
    counts: list[int] = []
    basic_only: list[bool] = []
    for window, basic in sorted(seen, key=lambda pair: (pair[0].by, pair[0].after)):
        for i, known in enumerate(merged):
            after, by = max(known.after, window.after), min(known.by, window.by)
            if abs(known.ratio - window.ratio) < 1e-9 and after < by:
                merged[i] = Split(known.ratio, after, by)
                counts[i] += 1
                basic_only[i] &= basic
                break
        else:
            merged.append(window)
            counts.append(1)
            basic_only.append(basic)
    # A single odd restatement is more likely a filing error than a split.
    likely = [split for split, count, basic in zip(merged, counts, basic_only) if count >= (3 if basic else 2)]
    strength = dict(zip(merged, counts))
    # Large forward splits are rare. A 1-for-20 along with a change of units, from thousands, looks like 50-for-1.
    likely = [s for s in likely if s.ratio < 5 or _eps_confirms(eps_pairs, s.ratio)]
    separate = _without_combinations(likely)
    return _one_per_event(separate, {s: strength.get(s, 2) for s in separate})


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


def _usual_year_end(facts: list[Fact]) -> str | None:
    ends = Counter(f.end[5:].replace("-", "") for f in facts)
    return ends.most_common(1)[0][0] if ends else None


def fiscal_years(raw: dict, net_income: Metric, year_end: str | None) -> list[Year]:
    """Fiscal years, oldest first, labelled the way the company labels them."""
    spans: dict[str, Counter] = defaultdict(Counter)
    own_label: dict[str, int] = {}
    latest_end: dict[str, str] = defaultdict(str)
    annual = [f for tag in net_income.tags for f in rows(raw, tag, "USD")
              if f.form in ANNUAL_FORMS and f.start and f.days in ANNUAL_DAYS]
    declared = [f for f in annual if year_end and _near_year_end(f.end, year_end)]
    # Where the current run of such years starts. Red Cat ended its years in December, then April, then December.
    first = "9999"
    for start, end in sorted({f.period for f in declared}, reverse=True, key=lambda p: p[1]):
        if first != "9999" and (date(first) - date(end)).days > 30:
            break
        first = min(first, start)
    earlier = [f for f in annual if f.end < first and f.form == "10-K" and f not in declared]
    newest = max((f.end for f in earlier), default="")
    # From the last few years only: a company may have changed its year end more than once.
    if usual := _usual_year_end([f for f in earlier if (date(newest) - date(f.end)).days < 800]):     # none declared, or changed
        declared += [f for f in earlier if _near_year_end(f.end, usual)]
    annual = declared
    for fact in annual:
        spans[fact.end][fact.start] += 1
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
    # Filers sometimes date the same year end a day or two apart. Keep the date used most, unless it
    # makes a short year: Medline also reports the 350 days up to its share sale.
    def weight(end: str) -> tuple[bool, int]:
        start = spans[end].most_common(1)[0][0]
        return (date(end) - date(start)).days >= 355, sum(spans[end].values())

    ends: list[str] = []
    for end in sorted(spans):
        if ends and (date(end) - date(ends[-1])).days < 20:
            if weight(end) > weight(ends[-1]):
                ends[-1] = end
        else:
            ends.append(end)
    return [Year(spans[end].most_common(1)[0][0], end, base(end) + offset) for end in ends]


def follows(before: Year, after: Year) -> bool:
    return 350 <= (date(after.end) - date(before.end)).days <= 380


@dataclass(frozen=True)
class Gap:
    """A stretch between fiscal years that the company reported in shorter periods."""
    parts: tuple[tuple[str, str], ...]

    @property
    def start(self) -> str:
        return self.parts[0][0]

    @property
    def end(self) -> str:
        return self.parts[-1][1]

    @property
    def whole_year(self) -> bool:
        """A year split in two by a merger or bankruptcy, rather than a change of year end."""
        return (date(self.end) - date(self.start)).days >= 350


def _short_periods(raw: dict, net_income: Metric) -> set[tuple[str, str]]:
    return {f.period for tag in net_income.tags for f in rows(raw, tag, "USD")
            if f.form not in QUARTERLY_FORMS and f.start and f.days < ANNUAL_DAYS.start}


def _chain(periods: set[tuple[str, str]], after: str, until: str | None = None) -> tuple | None:
    """At most three periods that run on from one another, up to `until` or as far as they go."""
    best = None
    routes = [((), after)]
    for _ in range(3):
        # Filings can give one start a day or two apart. The true one is the day after.
        off = lambda p, end: abs((date(p[0]) - date(end)).days - 1)
        routes = [((*parts, p), p[1]) for parts, end in routes for p in sorted(periods, key=lambda p: (off(p, end), p))
                  if off(p, end) <= 2 and p[1] > end]
        for parts, end in routes:
            if until and abs((date(until) - date(end)).days) <= 3:
                return parts
            if not until and (best is None or end > best[-1][1]):
                best = parts
    return best


def published_years(raw: dict, net_income: Metric, years: list[Year], enough: int = 3) -> tuple[list[Year], dict[str, Gap]]:
    """The years to show, and the gaps between them by the end of the year before each.

    Years before a gap are dropped, unless too few are left. Then they stay if the company reported
    the time between in shorter periods, so that the page can say what is missing.
    """
    start, gaps, short = len(years) - 1, {}, _short_periods(raw, net_income)
    while start > 0:
        before, after = years[start - 1], years[start]
        if not follows(before, after):
            parts = _chain(short, before.end, after.start) if len(years) - start < enough else None
            if not parts or len({y.label for y in years[start - 1:]}) < len(years) - start + 1:
                break
            gaps[before.end] = Gap(parts)
        start -= 1
    if years and (parts := _chain(short, years[-1].end)):
        gaps[years[-1].end] = Gap(parts)
    return years[max(start, 0):], gaps


# --- values per period ----------------------------------------------------------------

def _first_filed(facts: list[Fact]) -> Fact:
    return min((f for f in facts if f.tag == facts[0].tag), key=lambda f: (f.filed, f.filing))


def cover_shares(raw: dict) -> dict[str, float]:
    """Shares outstanding on each filing's cover, adding up the share classes."""
    counts: dict[str, set] = defaultdict(set)
    for entries in raw["facts"].get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).values():
        for e in entries:
            counts[e["accn"]].add(e["val"])
    return {filing: sum(values) for filing, values in counts.items()}


class Company:
    """Answers "what was this metric in this period?" for one companyfacts file."""

    def __init__(self, raw: dict, metrics: tuple[Metric, ...], overrides: dict | None = None,
                 omit: frozenset = frozenset()):
        self._omit = omit
        metrics = tuple(replace(m, tiers=(overrides or {}).get(m.id, m.tiers)) for m in metrics)
        self._metrics = {m.id: m for m in metrics}
        self.splits = find_splits(raw, self._metrics["dilutedShares"], self._metrics["epsDiluted"])
        self.history = {m.id: by_period(raw, m) for m in metrics}
        self._implied = implied_revenue(raw)
        for period, facts in self.history["revenue"].items():
            self.history["revenue"][period] = total_first(facts, self._implied.get((facts[0].filing, period), []))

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

    def partial_revenue(self, year: Year) -> bool:
        """Whether the revenue figure is plainly only part of the total, with no better one to use."""
        facts = self.history["revenue"].get((year.start, year.end))
        if not facts:
            return False
        value = facts[0].value
        implied = self._implied.get((facts[0].filing, facts[0].period), [])
        gross = [total for tag, total in implied if tag == "GrossProfit"]
        if gross and 0 <= value < 0.7 * min(gross) or value == 0 and any(total > 1e7 for _, total in implied):
            return True
        if value != _first_filed(facts).value:
            return False      # restated, usually because a business was sold
        so_far = [f.value for (start, _), found in self.history["revenue"].items() if start == year.start
                  for f in found if 250 <= f.days <= 290]
        return bool(so_far) and 0 <= value < 0.1 * sorted(so_far)[len(so_far) // 2]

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
        whole = self.history[metric_id].get((year_start, end), []) if start != year_start else []
        # Some 10-Ks give the year's figure the dates of its last quarter.
        misdated = direct and direct.value and any(f.value == direct.value and f.days in ANNUAL_DAYS for f in whole)
        if direct and not misdated or not metric.additive:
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


def quarters(raw: dict, net_income: Metric, years: list[Year], gaps: dict[str, Gap] | None = None) -> list[tuple[str, str, str, str]]:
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
        for end in sorted(cumulative[year.start]):
            gap = (date(year.end) - date(end)).days
            if gap in QUARTER_DAYS:
                found[year.end] = (date(end) + dt.timedelta(days=1)).isoformat()
    starts = [(y.start, y.label) for y in years]
    starts.append(((date(years[-1].end) + dt.timedelta(days=1)).isoformat(), years[-1].label + 1))
    for year in years:
        if gap := (gaps or {}).get(year.end):
            starts = [s for s in starts if not gap.start <= s[0] <= gap.end]
            starts.append((gap.start, year.label + 1 if gap.whole_year else None))
            if year is years[-1]:
                begins = date(gap.end) + dt.timedelta(days=1)
                offset = year.label - (date(year.end) - dt.timedelta(days=10)).year
                starts.append((begins.isoformat(), (begins + dt.timedelta(days=354)).year + offset))
    starts.sort(key=lambda s: s[0])
    result: dict[str, tuple[int, tuple]] = {}
    for end in sorted(found):
        inside = [(s, label) for s, label in starts if s <= end]
        if not inside:
            continue
        year_start, label = inside[-1]
        if label is None:
            continue      # between two fiscal years
        days = (date(end) - date(year_start)).days
        number = round(days / 91.3)
        if 1 <= number <= 4:
            # After a change of year end, filings also give old quarters on the new calendar. Keep those that fit the year.
            label, off = f"Q{number} FY{label}", abs(days - number * 91.3)
            if label not in result or off < result[label][0]:
                result[label] = off, (label, found[end], end, year_start)
    return sorted((quarter for _, quarter in result.values()), key=lambda q: q[2])
