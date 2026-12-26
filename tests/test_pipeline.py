import copy
import datetime as dt
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from pipeline import economy, symbols, validate
from pipeline.facts import Company, find_splits, fiscal_years, merge, quarters
from pipeline.http import Client, FetchError, sec_client
from pipeline.metrics import GENERAL, HELPERS, kind_for_sic

METRICS = {m.id: m for m in GENERAL}


def entry(start, end, val, filed, form="10-K", accn=None, fy=None):
    row = {"end": end, "val": val, "filed": filed, "form": form, "accn": accn or f"{form}-{filed}", "fy": fy}
    return {**row, "start": start} if start else row


def facts(unit="USD", **tags):
    return {"facts": {"us-gaap": {tag: {"units": {unit: rows}} for tag, rows in tags.items()}}}


def company(raw, **kwargs):
    return Company(raw, GENERAL + HELPERS, **kwargs)


Y17, Y18 = ("2016-09-25", "2017-09-30"), ("2017-10-01", "2018-09-29")


class Deduplication(unittest.TestCase):
    def value(self, raw, metric="revenue", period=Y18):
        found = company(raw).value(metric, *period)
        return found and (found.value, found.tag)

    def test_latest_filing_wins(self):
        raw = facts(Revenues=[entry(*Y18, 100, "2018-11-05"), entry(*Y18, 98, "2019-10-31"),
                              entry(*Y18, 100, "2018-12-05")])
        self.assertEqual(self.value(raw), (98, "Revenues"))

    def test_revenue_continues_across_tag_changes(self):
        """Apple: SalesRevenueNet, then Revenues, then the ASC 606 tag."""
        new = "RevenueFromContractWithCustomerExcludingAssessedTax"
        raw = facts(SalesRevenueNet=[entry(*Y17, 229, "2017-11-03")],
                    Revenues=[entry(*Y17, 229, "2018-11-05"), entry(*Y18, 265, "2018-11-05")],
                    **{new: [entry(*Y18, 266, "2019-10-31")]})
        self.assertEqual(self.value(raw, period=Y17), (229, "Revenues"))
        self.assertEqual(self.value(raw, period=Y18), (266, new))

    def test_total_beats_part_within_one_filing(self):
        raw = facts(RevenueFromContractWithCustomerExcludingAssessedTax=[entry(*Y18, 80, "2018-11-05")],
                    Revenues=[entry(*Y18, 100, "2018-11-05")])
        self.assertEqual(self.value(raw), (100, "Revenues"))

    def test_near_equivalent_never_replaces_the_exact_item(self):
        """Walmart: a newer filing repeats only equity including minority interests."""
        end = "2018-09-29"
        raw = facts(StockholdersEquity=[entry(None, end, 91, "2018-11-05")],
                    StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest=[
                        entry(None, end, 97, "2020-11-05")])
        self.assertEqual(company(raw).value("equity", None, end).value, 91)

    def test_proxy_statements_are_ignored(self):
        raw = facts(NetIncomeLoss=[entry(*Y18, 59531, "2018-11-05"), entry(*Y18, 60000, "2024-01-10", "DEF 14A")])
        self.assertEqual(self.value(raw, "netIncome"), (59531, "NetIncomeLoss"))

    def test_predecessor_history_is_joined(self):
        old, new = facts(Revenues=[entry(*Y17, 1, "2017-11-03")]), facts(Revenues=[entry(*Y18, 2, "2018-11-03")])
        both = company(merge([new, old]))
        self.assertEqual([both.value("revenue", *p).value for p in (Y17, Y18)], [1, 2])


class Splits(unittest.TestCase):
    Y = [(f"{y}-01-01", f"{y}-12-31") for y in range(2018, 2023)]

    def eps(self, old, new):
        """A filing per year, each repeating three years; the last one is after a split."""
        rows = [entry(*self.Y[y], old[y], f"{2019 + f}-02-01") for f in range(4) for y in range(max(0, f - 2), f + 1)]
        return rows + [entry(*self.Y[y], new[y], "2023-02-01") for y in (2, 3, 4)]

    def test_split_found_from_eps_alone_and_applied_to_old_years(self):
        """Alphabet tags no company-wide share count before 2022."""
        old = [43.70, 49.16, 58.61, 112.20]
        raw = facts("USD/shares", EarningsPerShareDiluted=self.eps(old, [None, None, 2.93, 5.61, 4.56]))
        c = company(raw)
        self.assertEqual([s.ratio for s in c.splits], [20.0])
        self.assertAlmostEqual(c.value("epsDiluted", *self.Y[0]).value, 2.185)
        self.assertEqual(c.value("epsDiluted", *self.Y[0]).derived, "split-adjusted")
        self.assertEqual(c.value("epsDiluted", *self.Y[3]).value, 5.61)

    def test_ordinary_restatement_is_not_a_split(self):
        raw = facts("USD/shares", EarningsPerShareDiluted=self.eps([4, 4, 4, 4], [None, None, 3.6, 3.7, 5]))
        self.assertEqual(company(raw).splits, [])

    def test_one_odd_value_is_not_a_split(self):
        raw = facts("shares", WeightedAverageNumberOfDilutedSharesOutstanding=[
            entry(*Y18, 100, "2018-11-05"), entry(*Y18, 200, "2019-11-05")])
        self.assertEqual(find_splits(raw, METRICS["dilutedShares"], METRICS["epsDiluted"]), [])


class FiscalCalendar(unittest.TestCase):
    def labels(self, year_end, *years):
        raw = facts(NetIncomeLoss=[entry(s, e, 1, f, fy=fy) for s, e, f, fy in years])
        return [y.label for y in fiscal_years(raw, METRICS["netIncome"], year_end)]

    def test_company_naming_is_kept(self):
        walmart = ("2025-02-01", "2026-01-31", "2026-03-13", 2026)
        home_depot = ("2025-02-03", "2026-02-01", "2026-03-18", 2025)
        self.assertEqual(self.labels("0131", walmart), [2026])
        self.assertEqual(self.labels("0131", home_depot), [2025])

    def test_year_ending_in_first_days_of_january(self):
        """Johnson & Johnson's 2022 ended on 1 January 2023."""
        self.assertEqual(self.labels("0103", ("2021-01-04", "2022-01-02", "2022-02-17", 2021),
                                     ("2022-01-03", "2023-01-01", "2023-02-16", 2022),
                                     ("2023-01-02", "2023-12-31", "2024-02-16", 2023)), [2021, 2022, 2023])

    def test_trailing_year_in_a_quarterly_report_is_not_a_fiscal_year(self):
        raw = facts(NetIncomeLoss=[entry("2024-01-01", "2024-12-31", 1, "2025-02-01", fy=2024),
                                   entry("2024-07-01", "2025-06-30", 1, "2025-08-01", "10-Q")])
        self.assertEqual(len(fiscal_years(raw, METRICS["netIncome"], "1231")), 1)


class Quarters(unittest.TestCase):
    def rows(self, nine_months=75, restated=None):
        rows = [entry("2024-01-01", "2024-03-31", 20, "2024-05-01", "10-Q"),
                entry("2024-01-01", "2024-09-30", nine_months, "2024-11-01", "10-Q"),
                entry("2024-07-01", "2024-09-30", 30, "2024-11-01", "10-Q"),
                entry("2024-01-01", "2024-12-31", 100, "2025-02-01", fy=2024)]
        return rows + ([entry("2024-01-01", "2024-12-31", restated, "2026-02-01")] if restated else [])

    def fourth(self, raw, metric="netIncome"):
        years = fiscal_years(raw, METRICS["netIncome"], "1231")
        label, start, end, year_start = quarters(raw, METRICS["netIncome"], years)[-1]
        return label, company(raw).quarter(metric, start, end, year_start)

    def test_fourth_quarter_is_derived(self):
        label, fact = self.fourth(facts(NetIncomeLoss=self.rows()))
        self.assertEqual((label, fact.value, fact.derived), ("Q4 FY2024", 25, "year-to-date difference"))

    def test_not_derived_when_only_the_year_was_restated(self):
        self.assertIsNone(self.fourth(facts(NetIncomeLoss=self.rows(restated=80)))[1])

    def test_eps_is_never_derived(self):
        raw = facts(NetIncomeLoss=self.rows())
        raw["facts"]["us-gaap"]["EarningsPerShareDiluted"] = {"units": {"USD/shares": self.rows()}}
        self.assertIsNone(self.fourth(raw, "epsDiluted")[1])


class Symbols(unittest.TestCase):
    def test_translation(self):
        for given, want in {("AAPL", "Nasdaq"): "NASDAQ:AAPL", ("BRK-B", "NYSE"): "NYSE:BRK.B",
                            ("NEE-PN", "NYSE"): None, ("ABC", None): None, ("ABC", "Elsewhere"): None}.items():
            self.assertEqual(symbols.tradingview(*given), want)

    def test_industry_codes(self):
        self.assertEqual([kind_for_sic(s) for s in ("6021", "6331", "3571", "")],
                         ["bank", "insurer", "general", "general"])


class Http(unittest.TestCase):
    def client(self, replies, **kwargs):
        self.slept, now = [], [0.0]

        def sleep(seconds):
            self.slept.append(seconds)
            now[0] += seconds

        def opener(request, timeout):
            reply = replies.pop(0)
            if isinstance(reply, int):
                raise urllib.error.HTTPError(request.full_url, reply, "", {}, io.BytesIO())
            response = mock.MagicMock(headers={})
            response.__enter__.return_value.read.return_value = reply
            response.__enter__.return_value.headers = {}
            return response

        return Client("test", sleep=sleep, clock=lambda: now[0], opener=opener, **kwargs)

    def test_requests_are_spaced_out(self):
        client = self.client([b"", b"", b""], per_second=5)
        for _ in range(3):
            client.get("https://example.test")
        self.assertEqual(len(self.slept), 2)
        self.assertAlmostEqual(sum(self.slept), 0.4)

    def test_busy_server_is_retried_but_a_refusal_is_not(self):
        self.assertEqual(self.client([503, 429, b"ok"]).get("https://example.test"), b"ok")
        with self.assertRaisesRegex(FetchError, "403"):
            self.client([403, b"ok"]).get("https://example.test")

    def test_sec_needs_a_contact(self):
        with mock.patch.dict(os.environ, {"SEC_CONTACT_EMAIL": ""}), self.assertRaises(FetchError):
            sec_client()


class Inflation(unittest.TestCase):
    def test_unpublished_month_stays_blank(self):
        def series(name):
            rows = [{"year": str(y), "period": f"M{m:02d}", "value": str(100 + (y - 2024) * 3), "footnotes": [{}]}
                    for y in (2024, 2025, 2026) for m in range(1, 13)]
            rows[21].update(value="-", footnotes=[{"text": "Data unavailable"}])     # October 2025
            return {"seriesID": name, "data": rows}
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "cpi.json").write_text(json.dumps({"retrieved": "2027-01-15", "Results": {
                "series": [series(s) for s in economy.CPI_SERIES.values()]}}))
            result = economy.inflation(Path(folder))
        by_month = dict(zip(result["history"]["dates"], result["history"]["all"]))
        self.assertEqual((by_month["2025-09"], by_month["2025-10"], by_month["2026-10"]), (3.0, None, None))
        self.assertEqual(result["missing"], {"2025-10": "Data unavailable"})
        self.assertEqual(result["latest"]["month"], "2026-12")


class Validation(unittest.TestCase):
    TODAY = dt.date(2026, 3, 1)

    def setUp(self):
        count = 5
        point = lambda v: [{"v": v} for _ in range(count)]
        self.good = {
            "ticker": "TEST", "kind": "general", "chart": {"tradingview": "NYSE:TEST"}, "absent": [],
            "annual": {"periods": [{"label": f"FY{y}", "end": f"{y}-12-31"} for y in range(2021, 2026)],
                       "values": {"revenue": point(100), "netIncome": point(10), "epsDiluted": point(1),
                                  "dilutedShares": point(10), "assets": point(50), "liabilities": point(30),
                                  "equity": point(20), "operatingCashFlow": point(12)}},
            "quarterly": {"periods": [{"end": "2025-12-31"}]},
            "_checks": {"sheetMismatch": [None] * count, "incomeToCommon": [10] * count, "tagBreaks": {}}}

    def errors(self, change=None):
        broken = copy.deepcopy(self.good)
        if change:
            change(broken)
        return validate.check_company(broken, self.TODAY)[0]

    def test_good_company_passes(self):
        self.assertEqual(self.errors(), [])

    def test_problems_are_caught(self):
        def values(c):
            return c["annual"]["values"]
        cases = {
            "no revenue": lambda c: values(c)["revenue"].__setitem__(4, None),
            "threefold": lambda c: values(c)["revenue"].__setitem__(4, {"v": 1000}),
            "do not match": lambda c: c["_checks"]["sheetMismatch"].__setitem__(4, (50, 60)),
            "year is missing": lambda c: c["annual"]["periods"][4].update(end="2026-12-31"),
            "newest quarter": lambda c: c["quarterly"]["periods"][0].update(end="2025-03-31"),
            "a split may be missing": lambda c: (values(c)["epsDiluted"].__setitem__(4, {"v": .5}),
                                                 values(c)["dilutedShares"].__setitem__(4, None)),
            "EPS x shares": lambda c: values(c)["dilutedShares"].__setitem__(4, {"v": 10000}),
        }
        for message, change in cases.items():
            with self.subTest(message):
                self.assertTrue(any(message in e for e in self.errors(change)), self.errors(change))


if __name__ == "__main__":
    unittest.main()
