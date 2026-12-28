import copy
import csv
import datetime as dt
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
import zipfile
import urllib.error
from pathlib import Path
from unittest import mock

from pipeline import build, capital, config, credit, issues, economy, fetch, industries, industry_list, repairs, symbols, universe, validate
from pipeline.facts import Company, Year, find_splits, fiscal_years, merge, published_years, quarters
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


    def years(self, *ends, year_end="1231"):
        raw = facts(NetIncomeLoss=[entry(f"{int(e[:4]) - 1}{e[4:]}", e, 1, f"{int(e[:4]) + 1}-02-20") for e in ends])
        return fiscal_years(raw, METRICS["netIncome"], year_end)

    def test_same_year_end_dated_two_ways_is_one_year(self):
        self.assertEqual(len(self.years("2023-12-30", "2023-12-31", "2024-12-31")), 2)

    def test_only_years_since_a_gap_are_kept(self):
        raw = facts(NetIncomeLoss=[])
        years = self.years("2019-12-31", "2020-12-31", "2022-12-31", "2023-12-31")
        self.assertEqual([y.label for y in published_years(raw, METRICS["netIncome"], years)[0]], [2022, 2023])

    def shown(self, year_end, *periods, form="10-KT"):
        full = lambda s, e: (dt.date.fromisoformat(e) - dt.date.fromisoformat(s)).days > 350
        raw = facts(NetIncomeLoss=[entry(s, e, 1, "2026-12-01", "10-K" if full(s, e) else form) for s, e in periods])
        years, gaps = published_years(raw, METRICS["netIncome"], fiscal_years(raw, METRICS["netIncome"], year_end))
        return raw, years, gaps

    def test_change_of_year_end_is_bridged(self):
        """Greif moved its year end from October to September, with eleven months in between."""
        _, years, gaps = self.shown("0930", ("2022-11-01", "2023-10-31"), ("2023-11-01", "2024-10-31"),
                                    ("2024-11-01", "2025-09-30"), ("2025-10-01", "2026-09-30"))
        self.assertEqual([y.end[:4] for y in years], ["2023", "2024", "2026"])
        self.assertEqual((gaps["2024-10-31"].start, gaps["2024-10-31"].end, gaps["2024-10-31"].whole_year), ("2024-11-01", "2025-09-30", False))

    def test_unexplained_gap_is_not_bridged(self):
        _, years, _ = self.shown("0930", ("2022-11-01", "2023-10-31"), ("2025-10-01", "2026-09-30"))
        self.assertEqual(len(years), 1)

    def test_newest_year_split_by_bankruptcy(self):
        """Wolfspeed: the year ended June 2026 exists only in two parts."""
        raw, years, gaps = self.shown("0629", ("2023-07-01", "2024-06-30"), ("2024-07-01", "2025-06-29"), ("2025-06-30", "2025-09-29"),
                                      ("2025-10-01", "2026-06-28"), ("2025-09-30", "2026-06-28"), form="10-K")
        self.assertEqual(years[-1].end, "2025-06-29")
        self.assertTrue(gaps["2025-06-29"].whole_year)
        notes, notice = build._gap_notes("Wolfspeed", years, gaps)
        self.assertEqual(notes, [])
        self.assertIn("June 30, 2025 to September 29, 2025 and September 30, 2025 to June 28, 2026", notice)
        raw["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"].append(entry("2026-06-29", "2026-09-27", 1, "2026-11-01", "10-Q"))
        self.assertEqual(quarters(raw, METRICS["netIncome"], years, gaps)[-1][0], "Q1 FY2027")

    def test_part_year_does_not_replace_the_full_one(self):
        """Medline also reports the 350 days up to its share sale."""
        raw = facts(NetIncomeLoss=[entry("2025-01-01", "2025-12-16", 1, f"2026-0{m}-01") for m in (2, 3)]
                    + [entry("2025-01-01", "2025-12-31", 2, "2026-02-01")])
        self.assertEqual([y.end for y in fiscal_years(raw, METRICS["netIncome"], "1231")], ["2025-12-31"])

    def test_missing_year_end_is_inferred(self):
        self.assertEqual(len(self.years("2022-06-30", "2023-06-30", year_end=None)), 2)


class Universe(unittest.TestCase):
    TODAY = dt.date(2026, 12, 1)

    def outside(self, public_floats=(9e8,), sic="3571", form="10-K", filed="2026-02-20", equity=None, name="X Inc"):
        raw = {"facts": {"dei": {"EntityPublicFloat": {"units": {"USD": [
            entry(None, f"{2020 + i}-06-30", v, f"{2021 + i}-02-20") for i, v in enumerate(public_floats)]}}},
            "us-gaap": {"StockholdersEquity": {"units": {"USD": [entry(None, "2025-12-31", equity or 1, filed)]}}}}}
        return universe.outside(raw, {"sic": sic, "name": name, "filings": {"recent": {"form": [form], "filingDate": [filed]}}}, self.TODAY)

    def test_who_is_covered(self):
        self.assertIsNone(self.outside())
        self.assertIsNone(self.outside((9e8, 9e5)))                     # one year stated in thousands
        self.assertIsNone(self.outside((), equity=3e8))                 # newly listed, no float yet
        self.assertEqual(self.outside((2e7,)), "too small")
        self.assertIn("shell", self.outside(sic="6770"))
        self.assertIn("shell", self.outside(name="Bold Acquisition Corp. IV"))     # filed under another industry's code
        self.assertIn("no 10-K (foreign", self.outside(form="20-F"))
        self.assertIn("16 months", self.outside(filed="2024-02-20"))

    def test_one_entry_per_company(self):
        table = {"fields": ["cik", "name", "ticker", "exchange"], "data": [
            [1652044, "Alphabet Inc.", "GOOG", "Nasdaq"], [1652044, "Alphabet Inc.", "GOOGL", "Nasdaq"],
            [7, "MOOG INC.", "MOG-A", "NYSE"], [7, "MOOG INC.", "MOG-B", "NYSE"], [8, "OTC CO", "OTCC", "OTC"]]}
        self.assertEqual([(c["ticker"], c["also"]) for c in universe.listed(table)], [("GOOGL", ["GOOG"]), ("MOG-A", ["MOG-B"])])

    def test_names(self):
        for given, want in {("AMAZON COM INC", "AMZN"): "Amazon.com Inc", ("Main Street Capital CORP", "MAIN"): "Main Street Capital Corp",
                            ("Core Scientific, Inc./tx", "CORZ"): "Core Scientific, Inc.", ("TRICO BANCSHARES /", "TCBK"): "Trico Bancshares",
                            ("M/I HOMES, INC.", "MHO"): "M/I Homes, Inc.", ("CULLEN/FROST BANKERS, INC.", "CFR"): "Cullen/Frost Bankers, Inc.",
                            ("ABERCROMBIE & FITCH CO /DE/", "ANF"): "Abercrombie & Fitch Co",
                            ("ATN INTERNATIONAL, INC.", "ATNI"): "ATN International, Inc.",
                            ("MCDONALD'S CORP", "MCD"): "McDonald's Corp", ("AT&T INC.", "T"): "AT&T Inc.",
                            ("eBay Inc.", "EBAY"): "eBay Inc.", ("ELI LILLY & Co", "LLY"): "Eli Lilly & Co", ("BANK OF HAWAII CORP", "BOH"): "Bank of Hawaii Corp"}.items():
            self.assertEqual(universe.display_name(*given), want)

    def test_sectors(self):
        for sic, want in {"2834": "Health care", "6798": "Real estate", "6022": "Banking", "6211": "Financial services",
                          "3711": "Consumer discretionary", "7372": "Technology", None: "Other"}.items():
            self.assertEqual(universe.sector(sic), want)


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

    def test_quarters_on_a_new_calendar_do_not_repeat_labels(self):
        """Ferguson's filings give the first quarter of 2025 both to the end of April and to the end of March."""
        raw = facts(NetIncomeLoss=[entry("2024-08-01", "2025-07-31", 100, "2025-09-26"), entry("2025-02-01", "2025-04-30", 20, "2025-06-01", "10-Q"),
                                   entry("2025-01-01", "2025-03-31", 21, "2026-05-01", "10-Q")])
        found = quarters(raw, METRICS["netIncome"], fiscal_years(raw, METRICS["netIncome"], "0731"))
        self.assertEqual([(label, end) for label, _, end, _ in found], [("Q3 FY2025", "2025-04-30")])

    def test_full_year_dated_as_the_fourth_quarter(self):
        """L3Harris gives operating income for the year with the dates of its last quarter as well."""
        raw = facts(OperatingIncomeLoss=[entry("2025-01-01", "2025-09-30", 1717, "2025-11-01", "10-Q"), entry("2025-01-01", "2025-12-31", 2110, "2026-02-01"),
                                         entry("2025-10-01", "2025-12-31", 2110, "2026-02-01")])
        self.assertEqual(company(raw).quarter("operatingIncome", "2025-10-01", "2025-12-31", "2025-01-01").value, 393)

    def test_eps_is_never_derived(self):
        raw = facts(NetIncomeLoss=self.rows())
        raw["facts"]["us-gaap"]["EarningsPerShareDiluted"] = {"units": {"USD/shares": self.rows()}}
        self.assertIsNone(self.fourth(raw, "epsDiluted")[1])


class Symbols(unittest.TestCase):
    def test_translation(self):
        for given, want in {("AAPL", "Nasdaq"): ["NASDAQ:AAPL"], ("BRK-B", "NYSE"): ["NYSE:BRK.B", "AMEX:BRK.B"],
                            ("EVI", "NYSE", "NYSEAMER"): ["AMEX:EVI", "NYSE:EVI"],
                            ("NEE-PN", "NYSE"): [], ("ABC", None): [], ("ABC", "Elsewhere"): []}.items():
            self.assertEqual(symbols.tradingview(*given), want)

    def test_exchange_is_read_from_the_cover_page(self):
        row = '<tr><td class="pl"><a href="#">{}</a></td>\n<td class="text">&#160;<span></span></td>\n<td class="text">{}<span></span>\n</td></tr>'
        page = "".join(row.format(*r) for r in [("Trading Symbol", "MOG.A"), ("Security Exchange Name", "NYSEAMER"),
                                                ("Trading Symbol", "MOG PR B"), ("Security Exchange Name", "NYSE")])
        self.assertEqual(fetch.cover_exchange(page, "MOG-A"), "NYSEAMER")
        self.assertIsNone(fetch.cover_exchange(page, "XYZ"))
        self.assertIsNone(fetch.cover_exchange("<html></html>", "XYZ"))

    def test_industry_codes(self):
        self.assertEqual([kind_for_sic(s) for s in ("6021", "6331", "3571", "")],
                         ["bank", "insurer", "general", "general"])
        # A card lender is only a bank if it takes deposits.
        self.assertEqual([kind_for_sic("6141"), kind_for_sic("6141", True)], ["general", "bank"])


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


    def test_cut_off_download_is_retried_and_never_kept(self):
        def reply(body, length):
            response = mock.MagicMock()
            response.__enter__.return_value = mock.Mock(read=io.BytesIO(body).read, headers={"Content-Length": str(length)})
            return response
        replies = [reply(b"half", 8), reply(b"complete", 8)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "big.zip")
            client = Client("test", sleep=lambda s: None, opener=lambda request, timeout: replies.pop(0))
            client.download("https://example.test", path)
            self.assertEqual(path.read_bytes(), b"complete")
            replies.append(reply(b"half", 8))
            with self.assertRaises(FetchError):
                Client("test", attempts=1, opener=lambda request, timeout: replies.pop(0)).download("https://example.test", path)
            self.assertEqual(path.read_bytes(), b"complete")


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
            "ticker": "TEST", "kind": "general", "chart": {"tradingview": ["NYSE:TEST"]}, "absent": [], "notes": [],
            "annual": {"periods": [{"label": f"FY{y}", "start": f"{y}-01-01", "end": f"{y}-12-31"} for y in range(2021, 2026)],
                       "values": {"revenue": point(100), "netIncome": point(10), "epsDiluted": point(1),
                                  "dilutedShares": point(10), "assets": point(50), "liabilities": point(30),
                                  "equity": point(20), "operatingCashFlow": point(12), "returnOnEquity": point(50),
                                  "dividendPerShare": [None] * count}},
            "quarterly": {"periods": [{"start": "2025-10-01", "end": "2025-12-31"}], "values": {"revenue": [None]}},
            "_checks": {"sheetMismatch": [None] * count, "incomeToCommon": [10] * count, "tagBreaks": {},
                        "partialRevenue": [False] * count, "pretax": [12] * count, "coverShares": [10] * count,
                        "commonDividends": [None] * count, "allDividends": [None] * count}}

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

    def test_doubtful_figures_are_blanked_not_the_company(self):
        company = copy.deepcopy(self.good)
        company["annual"]["values"]["dilutedShares"][4] = {"v": 47}
        company["_checks"]["sheetMismatch"][1] = (50, 60)
        self.assertIsNone(validate.hold_reason(company, self.TODAY))
        validate.blank_doubtful(company)
        values = company["annual"]["values"]
        self.assertEqual([p is None for p in values["epsDiluted"]], [False, False, False, False, True])
        self.assertEqual([p is None for p in values["assets"]], [False, True, False, False, False])
        self.assertEqual([p is None for p in values["returnOnEquity"]], [False, True, True, False, False])
        self.assertEqual(len(company["notes"]), 2)

    def repaired(self, change):
        company = copy.deepcopy(self.good)
        change(company["annual"]["values"], company["_checks"])
        validate.blank_doubtful(company)
        return {k: v[4] and v[4]["v"] for k, v in company["annual"]["values"].items()}, company["notes"]

    def test_slips_in_units_and_sign_are_corrected(self):
        wrong = lambda metric, v: lambda values, _: values[metric].__setitem__(4, {"v": v})
        self.assertEqual(self.repaired(wrong("dilutedShares", 10000))[0]["dilutedShares"], 10)
        self.assertEqual(self.repaired(wrong("epsDiluted", 100))[0]["epsDiluted"], 1)       # in cents
        self.assertEqual(self.repaired(wrong("epsDiluted", -1))[0]["epsDiluted"], 1)        # pre-tax income is a profit
        def loss_as_profit(values, checks):
            values["epsDiluted"][4], checks["pretax"][4] = {"v": -1}, -12
        self.assertEqual(self.repaired(loss_as_profit)[0]["netIncome"], -10)
        def no_eps(values, _):
            values["epsDiluted"][4], values["dilutedShares"][4] = None, {"v": 11000}
        self.assertEqual(self.repaired(no_eps)[0]["dilutedShares"], 11)

    def test_quarterly_dividend_given_as_annual_is_blanked(self):
        def dividend(per_share):
            def change(values, checks):
                values["dilutedShares"][4], values["epsDiluted"][4] = {"v": 1e7}, {"v": 1e-6}
                values["dividendPerShare"][4], checks["commonDividends"][4] = {"v": per_share}, 4e6
            return self.repaired(change)[0]["dividendPerShare"]
        self.assertEqual((dividend(0.4), dividend(0.1)), (0.4, None))
        self.assertTrue(validate._dividend_doubtful(3.48, 124e6, 571e6, None, [4.49, 4.72]))       # Clorox: three quarters
        self.assertFalse(validate._dividend_doubtful(3.48, 124e6, 431e6, None, [4.49, 4.72]))      # a real cut

    def test_quarters_must_fit_their_year(self):
        def quarters(*amounts):
            company = copy.deepcopy(self.good)
            ends = ("03-31", "06-30", "09-30", "12-31")
            company["quarterly"] = {"periods": [{"start": f"2025-{e[:2]}-01", "end": f"2025-{e}"} for e in ends],
                                    "values": {"revenue": [{"v": v} for v in amounts]}}
            validate._check_quarters(company)
            return [p and p["v"] for p in company["quarterly"]["values"]["revenue"]], len(company["notes"])
        self.assertEqual(quarters(25, 25, 25, 25), ([25, 25, 25, 25], 0))
        self.assertEqual(quarters(25, 25, 25, 100), ([25, 25, 25, None], 0))
        self.assertEqual(quarters(35, 35, 35, 35), ([35, 35, 35, 35], 1))

    def test_companies_we_cannot_trust_are_held(self):
        def held(change):
            company = copy.deepcopy(self.good)
            change(company["annual"])
            return validate.hold_reason(company, self.TODAY)
        self.assertIn("out of date", held(lambda a: a["periods"][4].update(end="2024-06-30")))
        self.assertIn("assets", held(lambda a: a["values"]["assets"].__setitem__(4, None)))
        self.assertIn("too few", held(lambda a: a.update(periods=[])))
        self.good["_checks"]["shell"] = True
        self.assertIn("shell", held(lambda a: None))

    def test_only_widespread_trouble_stops_the_build(self):
        ten = [{"ticker": c["ticker"], "status": "published"} for c in config.COMPANIES]
        more = [{"ticker": f"X{i}", "status": "published"} for i in range(config.MIN_COMPANIES)]
        held = [{"ticker": f"H{i}", "status": "held", "reason": "x"} for i in range(1000)]
        self.assertEqual(validate.check_coverage(ten + more + held[:5], True), [])
        self.assertEqual(len(validate.check_coverage(ten + more + held, True)), 1)
        self.assertEqual(len(validate.check_coverage(ten, True)), 1)
        self.assertIn("AAPL", validate.check_coverage(ten[1:] + more, True)[0])


class SplitTraps(unittest.TestCase):
    def splits(self, *versions, tag="WeightedAverageNumberOfDilutedSharesOutstanding", eps=()):
        """Each version is (filed, share count) for the same two periods."""
        tags = {tag: {"units": {"shares": [entry(*period, v, filed) for period in (Y17, Y18) for filed, v in versions]}}}
        tags["EarningsPerShareDiluted"] = {"units": {"USD/shares": [entry(*Y18, v, filed) for filed, v in eps]}}
        return [(s.ratio, s.by) for s in find_splits({"facts": {"us-gaap": tags}}, METRICS["dilutedShares"], METRICS["epsDiluted"])]

    def test_two_splits_are_not_also_counted_as_one(self):
        """Copart: 2-for-1 in 2022 and again in 2023."""
        rows = {"WeightedAverageNumberOfDilutedSharesOutstanding": {"units": {"shares": [
            *(entry(*p, v, f) for p in (Y17, Y18) for f, v in (("2022-09-28", 480), ("2022-11-18", 960))),
            *(entry(a, b, v, f) for a, b in (("2020-08-01", "2021-07-31"), ("2021-08-01", "2022-07-31"))
              for f, v in (("2022-09-28", 480), ("2023-09-28", 1920))),
            *(entry(a, b, v, f) for a, b in (("2022-08-01", "2022-10-31"), ("2022-11-01", "2023-01-31"))
              for f, v in (("2023-02-20", 960), ("2023-11-21", 1920)))]}}}
        found = find_splits({"facts": {"us-gaap": rows}}, METRICS["dilutedShares"], METRICS["epsDiluted"])
        self.assertEqual([(s.ratio, s.by) for s in found], [(2, "2022-11-18"), (2, "2023-09-28")])

    def test_change_of_units_is_not_a_split(self):
        versions = ("2022-03-01", 200_000), ("2024-05-07", 10_000_000)      # Agenus: thousands, then 1-for-20
        self.assertEqual(self.splits(*versions, eps=(("2022-03-01", -0.5), ("2024-05-07", -10))), [])
        self.assertEqual(self.splits(*versions, eps=(("2022-03-01", 50), ("2024-05-07", 1))), [(50, "2024-05-07")])

    def test_basic_share_count_also_reveals_a_split(self):
        rows = [entry(a, b, v, f) for a, b in (Y17, Y18, ("2018-10-01", "2019-09-30")) for f, v in (("2021-02-18", 137), ("2023-03-01", 45.67))]
        raw = facts(unit="shares", WeightedAverageNumberOfSharesOutstandingBasic=rows)
        self.assertEqual([(s.ratio, s.by) for s in find_splits(raw, METRICS["dilutedShares"], METRICS["epsDiluted"])], [(1 / 3, "2023-03-01")])

    def test_slightly_different_ratios_are_one_split(self):
        """Scilex: each quarter restated by a different ratio around the real 1-for-35."""
        rows = [entry(*Y17, v, f) for f, v in (("2024-05-10", 3500), ("2025-05-14", 100))] * 2 + [
            entry(*Y18, v, f) for f, v in (("2024-05-10", 3500), ("2025-05-14", 100))] + [
            entry(a, b, v, f) for a, b in (("2024-04-01", "2024-06-30"), ("2024-01-01", "2024-06-30"))
            for f, v in (("2024-08-10", 2800), ("2025-08-13", 100))]
        found = find_splits(facts(unit="shares", WeightedAverageNumberOfDilutedSharesOutstanding=rows), METRICS["dilutedShares"], METRICS["epsDiluted"])
        self.assertEqual([(round(1 / s.ratio), s.by) for s in found], [(35, "2025-05-14")])


class RevenueTotals(unittest.TestCase):
    CONTRACTS = "RevenueFromContractWithCustomerExcludingAssessedTax"

    def revenue(self, **tags):
        return company(facts(**{k: [entry(*Y18, v, "2018-11-05")] for k, v in tags.items()})).value("revenue", *Y18).value

    def test_part_of_revenue_is_not_taken_for_the_total(self):
        self.assertEqual(self.revenue(Revenues=0, **{self.CONTRACTS: 4000}), 4000)                 # Flowserve
        self.assertEqual(self.revenue(Revenues=133, **{self.CONTRACTS: 979}), 979)                 # Verra Mobility
        self.assertEqual(self.revenue(Revenues=100, **{self.CONTRACTS: 110}), 100)                 # hedging losses
        self.assertEqual(self.revenue(Revenues=81, **{self.CONTRACTS: 81000}), 81)                 # rival in wrong units
        self.assertEqual(self.revenue(Revenues=100, GrossProfit=40, CostOfRevenue=70, **{self.CONTRACTS: 110}), 110)

    def test_quarter_dated_as_a_year_is_ignored(self):
        raw = facts(Revenues=[entry(*Y18, 9100, "2018-11-05"), entry(*Y18, 1831, "2019-02-01", form="10-Q")])
        self.assertEqual(company(raw).value("revenue", *Y18).value, 9100)                          # Comfort Systems

    def test_partial_figure_without_a_better_one_is_flagged(self):
        year = Year(*Y18, 2018)
        def partial(value, **more):
            return company(facts(Revenues=[entry(*Y18, value, "2018-11-05")], **more)).partial_revenue(year)
        books = {"GrossProfit": [entry(*Y18, 20, "2018-11-05")], "CostOfRevenue": [entry(*Y18, 80, "2018-11-05")]}
        self.assertEqual((partial(100, **books), partial(3, **books), partial(3)), (False, True, False))


class MissingRevenue(unittest.TestCase):
    YEAR = Year("2025-01-01", "2025-12-31", 2025)

    def found(self, tagged=None, **tags):
        raw = facts(**{tag: [entry("2025-01-01", "2025-12-31", v, "2026-02-01")] for tag, v in tags.items()})
        fact = repairs.proven_revenue(raw, tagged or {}, [self.YEAR]).get("2025-12-31")
        return fact and (fact.value, fact.tag, fact.derived)

    def test_unusual_tag_needs_proof(self):
        """Moelis tags its revenue as InvestmentBankingRevenue. Trinity uses InvestmentIncomeNet for something else."""
        self.assertEqual(self.found(InvestmentBankingRevenue=1517e6, OperatingIncomeLoss=274e6, OperatingExpenses=1243e6),
                         (1517e6, "InvestmentBankingRevenue", None))
        self.assertIsNone(self.found(InvestmentIncomeNet=144e6, OperatingExpenses=147e6))

    def test_worked_out_from_the_rest_of_the_statement(self):
        self.assertEqual(self.found(GrossProfit=95e6, CostOfGoodsAndServicesSold=46e6), (141e6, None, "gross profit plus cost of sales"))
        self.assertIsNone(self.found(OperatingIncomeLoss=-50e6, CostsAndExpenses=50e6))      # no sales yet
        self.assertIsNone(self.found(OperatingIncomeLoss=69e6, CostsAndExpenses=20e6, IncomeLossFromEquityMethodInvestments=88e6))

    def test_year_dated_as_its_last_quarter(self):
        """L3Harris, FY2025."""
        for total, want in ((21865, 21865), (5648, None)):      # the second is a real fourth quarter
            raw = facts(Revenues=[entry("2025-01-01", "2025-09-30", 16217, "2025-11-01", "10-Q"),
                                  entry("2025-10-01", "2025-12-31", total, "2026-02-01")])
            repairs.redate_totals(raw, METRICS["revenue"], [self.YEAR])
            fact = company(raw).annual("revenue", self.YEAR)
            self.assertEqual(fact and fact.value, want)

    def test_hand_copied_figures(self):
        raw = facts(NetIncomeLoss=[])
        accession = next(iter(repairs.BY_HAND["MTH"]))
        filings = [{"filings": {"recent": {"accessionNumber": [accession], "filingDate": ["2026-02-13"], "form": ["10-K"], "reportDate": ["2025-12-31"]}}}]
        with mock.patch.dict(repairs.BY_HAND, {"MTH": {accession: repairs.BY_HAND["MTH"][accession]}}):
            repairs.add_by_hand(raw, "MTH", filings)
            fact = company(raw).annual("revenue", self.YEAR)
            self.assertEqual((fact.value, fact.derived, fact.filing), (5857637000, repairs.COPIED, accession))
            self.assertIsNone(repairs.out_of_date("MTH", filings))
            filings[0]["filings"]["recent"]["reportDate"] = ["2026-12-31"]
            self.assertIn("2026-12-31", repairs.out_of_date("MTH", filings))


class Capital(unittest.TestCase):
    START, END = "2025-01-01", "2025-12-31"

    def books(self, flows=None, **sheet):
        sheet = {"Assets": 1000e6, "LiabilitiesAndStockholdersEquity": 1000e6, "StockholdersEquity": 400e6, **sheet}
        tags = {t: [entry(None, self.END, v, "2026-02-01")] for t, v in sheet.items()}
        tags.update({t: [entry(self.START, self.END, v, "2026-02-01")] for t, v in (flows or {}).items()})
        return capital.Books(facts(**tags))

    def debt(self, flows=None, **sheet):
        found = self.books(flows, **sheet).debt(self.START, self.END)
        return found and round(found.value / 1e6)

    def test_lines_are_added_up(self):
        self.assertEqual(self.debt(LongTermDebtNoncurrent=68e6, LongTermDebtCurrent=10e6, CommercialPaper=2e6), 80)

    def test_short_term_loans_are_not_counted_twice(self):
        """Parker-Hannifin's part due within a year includes its commercial paper. Home Depot's does not."""
        self.assertEqual(self.debt(LongTermDebtAndCapitalLeaseObligations=67e6, LongTermDebtAndCapitalLeaseObligationsCurrent=17e6,
                                   CommercialPaper=10e6, LongTermDebt=74e6), 84)
        self.assertEqual(self.debt(LongTermDebtAndCapitalLeaseObligations=463e6, LongTermDebtAndCapitalLeaseObligationsCurrent=50e6,
                                   CommercialPaper=45e6, DebtAndCapitalLeaseObligations=513e6), 558)
        self.assertEqual(self.debt(LongTermDebtNoncurrent=33e6, LongTermDebtCurrent=5.4e6, ShortTermBorrowings=6.6e6,
                                   ShortTermBankLoansAndNotesPayable=1.2e6), 40)

    def test_a_line_the_total_reveals(self):
        """Cummins has bank loans and commercial paper. Only its total shows that both count."""
        self.assertEqual(self.debt(LongTermDebtAndCapitalLeaseObligations=679e6, LongTermDebtCurrent=9e6, ShortTermBankLoansAndNotesPayable=31e6,
                                   CommercialPaper=35e6, DebtInstrumentCarryingAmount=754e6), 754)

    def test_no_figure_where_the_ways_disagree(self):
        self.assertIsNone(self.debt(LongTermDebtNoncurrent=100e6, LongTermDebtCurrent=10e6, LongTermDebt=200e6))
        self.assertIsNone(self.debt(SeniorNotes=100e6, LineOfCredit=200e6))
        self.assertIsNone(self.debt(LongTermDebt=65e6, LongTermDebtCurrent=25e6))                              # Aspen Aerogels
        self.assertEqual(self.debt(LongTermDebt=65e6, LongTermDebtCurrent=25e6, LongTermNotesPayable=40e6), 65)
        self.assertIsNone(self.debt(LongTermDebt=300e6, LongTermDebtCurrent=15e6, LineOfCredit=355e6))         # Simpson

    def test_no_debt_or_no_data(self):
        self.assertEqual(self.debt({"InterestPaidNet": 0.1e6}), 0)
        self.assertIsNone(self.debt({"InterestPaidNet": 50e6}))                       # Paccar
        self.assertIsNone(self.debt({"ProceedsFromIssuanceOfLongTermDebt": 99e6}))    # Textron
        self.assertIsNone(self.debt({"InterestExpense": 30e6}, LongTermDebtNoncurrent=50e6))      # far too much interest

    def test_cash(self):
        cash = lambda **sheet: (found := self.books(CashAndCashEquivalentsAtCarryingValue=100e6, **sheet).cash(self.END)) and round(found.value / 1e6)
        self.assertEqual(cash(MarketableSecuritiesCurrent=50e6, MarketableSecuritiesNoncurrent=70e6), 150)
        self.assertEqual(cash(MarketableSecuritiesCurrent=50e6, AssetsCurrent=160e6, InventoryNet=40e6), 100)     # already counted as cash
        self.assertEqual(cash(CashCashEquivalentsAndShortTermInvestments=135e6, MarketableSecurities=19e6), 154)  # Coca-Cola
        self.assertEqual(cash(CashCashEquivalentsAndShortTermInvestments=200e6, ShortTermInvestments=60e6, LongTermInvestments=40e6), 160)
        self.assertEqual(cash(MarketableSecuritiesCurrent=70e6, ShortTermInvestments=55e6, AssetsCurrent=160e6), 155)
        self.assertIsNone(cash(AvailableForSaleSecuritiesDebtSecurities=300e6))      # Nvidia, before its figure was copied by hand

    def test_interest_is_the_income_statement_figure(self):
        """Cummins."""
        interest = lambda **flows: self.books(flows).interest(self.START, self.END).value / 1e6
        self.assertEqual(interest(InterestExpense=329e6, InterestExpenseDebt=360e6), 329)
        self.assertEqual(interest(InterestExpense=5e6, InterestExpenseDebt=360e6), 360)

    def test_equity_that_is_only_a_part(self):
        """Agilent."""
        whole = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
        self.assertEqual(self.books(Liabilities=600e6, **{whole: -20e6}).equity(self.END).value, 400e6)
        self.assertEqual(self.books(Liabilities=500e6, MinorityInterest=100e6, **{whole: 500e6}).equity(self.END).value, 500e6)

    def test_return_and_reinvestment(self):
        years, tags = [Year(f"{y}-01-01", f"{y}-12-31", y) for y in range(2020, 2026)], {}
        for i, y in enumerate(years):
            filed = f"{y.label + 1}-02-01"
            at = {"Assets": 1000, "StockholdersEquity": 400 + 20 * i, "LongTermDebtNoncurrent": 200, "CashAndCashEquivalentsAtCarryingValue": 100}
            over = {"IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest": 90 + 10 * i,
                    "IncomeTaxExpenseBenefit": (90 + 10 * i) / 4, "InterestExpense": 10}
            for t, v in at.items():
                tags.setdefault(t, []).append(entry(None, y.end, v * 1e6, filed, accn=str(y.label)))
            for t, v in over.items():
                tags.setdefault(t, []).append(entry(y.start, y.end, v * 1e6, filed, accn=str(y.label)))
        operating = {y.end: (100 + 10 * i) * 1e6 for i, y in enumerate(years)}
        joined = lambda a, b: b.label == a.label + 1
        rows, kept, _ = capital.measure(capital.Books(facts(**tags)), years, 6, operating, {}, joined)
        self.assertIsNone(rows["returnOnCapital"][0])
        self.assertEqual(rows["returnOnCapital"][-1]["v"], round(150 * .75 / 590 * 100, 2))      # capital went from 580 to 600
        self.assertEqual(rows["interestCover"][-1]["v"], 15.0)
        self.assertEqual((kept["added"], kept["profit"], kept["returnOnAdded"]), (100e6, 487.5e6, 37.5))
        # Without operating income it is worked out from income before tax, which comes to the same here.
        self.assertEqual(capital.measure(capital.Books(facts(**tags)), years, 6, {}, {}, joined)[0]["returnOnCapital"][-1]["v"],
                         rows["returnOnCapital"][-1]["v"])

    def test_insurers_under_another_industry_code(self):
        """GE still has old life policies. ABM only sets money aside for its own staff's accidents."""
        policies, claims = self.books(LiabilityForFuturePolicyBenefits=300e6), self.books(LiabilityForClaimsAndClaimsAdjustmentExpense=300e6)
        self.assertEqual([policies.insures("3600"), claims.insures("7340"), claims.insures("6411"), claims.insures(None)], [True, False, True, False])

    def test_a_tag_that_is_not_on_the_balance_sheet(self):
        """LyondellBasell."""
        raw = facts(**{t: [entry(None, self.END, v, "2026-02-01")] for t, v in {"Assets": 1000e6, "StockholdersEquity": 400e6,
                       "CashAndCashEquivalentsAtCarryingValue": 100e6, "MarketableSecuritiesCurrent": 60e6}.items()})
        self.assertEqual([capital.Books(raw, ignore).cash(self.END).value for ignore in ((), ("MarketableSecuritiesCurrent",))], [160e6, 100e6])

    def rate(self, flows, first=200e6, **sheet):
        books = self.books(flows, LongTermDebtNoncurrent=200e6, **sheet)
        found = books.rate(self.START, self.END, "2024-12-31", capital.Sum(first, (("LongTermDebtNoncurrent", first),), ""), books.debt(self.START, self.END))
        return found and found["v"]

    def test_interest_rate_on_debt(self):
        self.assertEqual(self.rate({"InterestExpense": 10e6}), 5.0)
        self.assertEqual(self.rate({"InterestExpense": 10e6}, first=300e6), 4.0)
        self.assertEqual(self.rate({"InterestExpense": 6e6, "InterestCostsCapitalized": 4e6}), 5.0)          # Exxon
        self.assertEqual(self.rate({"InterestExpense": 14e6, "FinanceLeaseInterestExpense": 4e6}), 5.0)      # Costco
        self.assertEqual(self.rate({"InterestExpense": 20e6}, FinanceLeaseLiabilityNoncurrent=400e6), 5.0)   # Caesars
        self.assertEqual(self.rate({"InterestExpense": 18e6, "InterestExpenseDebt": 10e6}), 5.0)             # 3M
        self.assertEqual(self.rate({"InterestExpense": 18e6, "InterestExpenseDebt": 1e6}), 9.0)              # Dole tags one loan's interest
        self.assertIsNone(self.rate({"InterestExpense": 14e6, "FinanceLeaseInterestExpense": 13.5e6}))
        self.assertIsNone(self.rate({"InterestExpense": 0}))
        self.assertIsNone(self.rate({"InterestExpense": 10e6}, first=0))

    def test_ratios_beyond_return_on_capital(self):
        """Three-year average, goodwill, a delayed payoff, and debt against earnings with leases and write-downs."""
        years, tags = [Year(f"{y}-01-01", f"{y}-12-31", y) for y in range(2018, 2026)], {}
        for i, y in enumerate(years):
            filed = f"{y.label + 1}-02-01"
            at = {"Assets": 1000, "StockholdersEquity": 400 + 20 * i, "LongTermDebtNoncurrent": 200, "CashAndCashEquivalentsAtCarryingValue": 100, "Goodwill": 100,
                  "FinanceLeaseLiability": 50}
            over = {"IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest": 100, "IncomeTaxExpenseBenefit": 25,
                    "InterestExpense": 10, "Depreciation": 30, "AmortizationOfIntangibleAssets": 5, "GoodwillImpairmentLoss": 15}
            for t, v in at.items():
                tags.setdefault(t, []).append(entry(None, y.end, v * 1e6, filed, accn=str(y.label)))
            for t, v in over.items():
                tags.setdefault(t, []).append(entry(y.start, y.end, v * 1e6, filed, accn=str(y.label)))
        operating = {y.end: (100 + 10 * i) * 1e6 for i, y in enumerate(years)}
        joined = lambda a, b: b.label == a.label + 1
        measure = lambda op: capital.measure(capital.Books(facts(**tags)), years, 8, op, {}, joined)
        rows, kept, burden = measure(operating)
        last = {k: v[-1] and v[-1]["v"] for k, v in rows.items()}
        self.assertEqual(last["returnOnCapital"], round(170 * .75 / 630 * 100, 2))
        self.assertEqual(last["returnOnCapital3"], round(160 * .75 / 610 * 100, 2))
        self.assertEqual(last["returnBeforeGoodwill"], round(170 * .75 / 530 * 100, 2))
        self.assertIsNone(rows["returnOnCapital3"][2])
        self.assertEqual(last["reinvested"], round(20 / (170 * .75) * 100, 1))
        books = lambda profit, before, after: capital._put_back(capital.Profit(profit, 0.0, ""), capital.Sum(before, (), ""), capital.Sum(after, (), ""))
        self.assertEqual(books(50, 1000, 980)["v"], -40)      # capital shrank
        self.assertIsNone(books(5, 1000, 1200))               # hardly any profit
        self.assertIsNone(books(-50, 1000, 1200))
        self.assertEqual(last["debtToEbitda"], round(250 / 220, 1))
        self.assertEqual((burden["leases"], burden["cover"]), (50e6, 17.5))
        self.assertEqual((burden["worstFall"]["fall"], burden["earns"]), (0.0, True))
        fell = capital._worst_fall([(SimpleNamespace(label=2015 + i), p) for i, p in enumerate((50, 100, 40, None, 120, -30, 90))])
        self.assertEqual((fell["fall"], fell["from"], fell["to"]), (125.0, "FY2019", "FY2020"))
        self.assertIsNone(capital._worst_fall([(years[0], 1.0)] * 5))
        self.assertIsNone(capital._worst_fall([(years[0], -1.0)] * 6)["fall"])
        # Profit rose by 37.5 over five years, on 100 of capital whichever five years one takes.
        self.assertEqual((kept["returnOnAdded"], kept["afterOneYear"], kept["afterTwoYears"]), (37.5, 37.5, 37.5))
        # Sherwin-Williams stopped reporting operating income, so every year uses income before tax plus interest.
        del operating[years[-1].end]
        self.assertEqual([r["parts"][0][1] for r in measure(operating)[0]["returnOnCapital"][1:]], [110e6] * 7)

    def test_goodwill_that_comes_and_goes(self):
        """A filing may leave goodwill out though the company has some. Zero is right only if no year shows any."""
        rows = [entry(None, f"{y}-12-31", 1000e6, f"{y + 1}-02-01", accn=str(y)) for y in (2024, 2025)]
        books = lambda **more: capital.Books(facts(Assets=rows, StockholdersEquity=rows, **more))
        self.assertEqual(books().goodwill(self.END), 0)
        self.assertIsNone(books(Goodwill=[entry(None, "2024-12-31", 9e6, "2025-02-01", accn="2024")]).goodwill(self.END))

    def test_subordinated_debentures_are_debt(self):
        """Dillard's."""
        self.assertEqual(self.debt(OtherLongTermDebtNoncurrent=226e6, JuniorSubordinatedDebentureOwedToUnconsolidatedSubsidiaryTrustNoncurrent=200e6,
                                   UnsecuredDebtCurrent=96e6), 522)

    def test_lenders_are_left_out(self):
        self.assertEqual([capital.is_financial(c) for c in ("6211", "6726", None, "6798", "3711")], [True, True, True, False, False])


class Credit(unittest.TestCase):
    def level(self, *numbers, sic="3711"):
        found = credit.strength(*numbers, sic)
        return found and found["level"]

    def test_strength(self):
        self.assertEqual(self.level(1e9, 20, 1.0, 50e9), 5)
        self.assertEqual(self.level(1e9, 0.5, 9.0, 100e6), 1)
        self.assertEqual(self.level(1e9, 0.9, 1.0, 50e9), 2)       # size does not pay the interest
        self.assertEqual(self.level(1e9, None, -1.0, 50e9), 2)     # a loss even before depreciation
        self.assertEqual(self.level(0, None, None, 1e9), 0)
        self.assertLess(self.level(1e9, 2.4, 5.5, 5e9), self.level(1e9, 2.4, 5.5, 5e9, sic="4911"))      # a utility can carry more
        # Micron and Nvidia look alike today, but one of them has turned a profit into a loss.
        rated = lambda fall: credit.strength(1e9, 90, 0.2, 50e9, "3674", {"fall": fall})["level"]
        self.assertEqual((rated(137.6), rated(57.9)), (4, 5))
        first = lambda earns, fall=10: credit.strength(0, None, None, 1e9, "3711", {"fall": fall}, earns).get("firstLoan")
        self.assertEqual((first(True), first(False), first(None)), (4, 2, None))
        self.assertEqual([credit.steadiness(w) for w in (None, {"fall": None}, {"fall": 0.0}, {"fall": 45}, {"fall": 300})], [None, 1, 5, 3, 1])
        for numbers in ((None, 5, 2, 1e9), (1e9, 5, None, 1e9), (1e9, 5, 2, None), (1e9, 6.4, 18.4, 25e9)):      # the last is CarMax
            self.assertIsNone(self.level(*numbers))

    def test_public_float(self):
        def found(*values, assets=2e9, end="2025-12-31"):
            rows = [{"end": f"{y}-06-30", "val": v, "accn": str(y), "form": "10-K", "filed": f"{y + 1}-02-01"} for y, v in zip(range(2026 - len(values), 2026), values)]
            got = credit.public_float({"facts": {"dei": {"EntityPublicFloat": {"units": {"USD": rows}}}}}, "2025-01-01", end, assets)
            return got and got["value"]
        self.assertEqual(found(5e9, 6e9), 6e9)
        self.assertIsNone(found(5e9, 6e12))              # one slip
        self.assertIsNone(found(5e12, 6e12))             # the same slip every year
        self.assertIsNone(found(6e3))
        self.assertIsNone(found(6e9, end="2026-12-31"))  # from an older report
        self.assertIsNone(credit.public_float({"facts": {}}, "2025-01-01", "2025-12-31", 1e9))

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_cost_of_capital(self):
        """The sums the company page does in the browser."""
        script = """import { costOfCapital, range, startingRate } from './site/assets/cost.js';
          const at = { treasury: 5, premium: 5, beta: 1, borrowing: 6, equity: 75e9, debt: 25e9, paysTax: true };
          console.log(JSON.stringify([costOfCapital(at).total, costOfCapital({ ...at, debt: 0 }).total, costOfCapital({ ...at, paysTax: false }).total, ...range(at),
            startingRate(5, 4, 9), startingRate(5, undefined, 9), startingRate(5, undefined, undefined)]))"""
        done = subprocess.run(["node", "--input-type=module", "-e", script], cwd=config.ROOT, capture_output=True, text=True, check=True)
        for got, want in zip(json.loads(done.stdout), (8.685, 10, 9, 7.485, 10.11, 6, 9, 6.5), strict=True):
            self.assertAlmostEqual(got, want)

    def test_cost_from_finances(self):
        script = """import { costFromFinances, startingExtra } from './site/assets/cost.js';
          const at = { treasury: 5, borrowing: 6, extra: 4, equity: 75e9, debt: 25e9, paysTax: true };
          console.log(JSON.stringify([costFromFinances(at).total, costFromFinances({ ...at, debt: 0 }).total, costFromFinances({ ...at, borrowing: 14 }).shares,
            startingExtra(5), startingExtra(1), startingExtra(null)]))"""
        done = subprocess.run(["node", "--input-type=module", "-e", script], cwd=config.ROOT, capture_output=True, text=True, check=True)
        # The third counts only 3.7 of its 9 points for owners, because the rest covers loans that go bad.
        for got, want in zip(json.loads(done.stdout), (8.685, 10, 12.7, 2.9, 4.9, 3.9), strict=True):
            self.assertAlmostEqual(got, want)

    def test_starting_risk(self):
        script = """import { startingBeta } from './site/assets/cost.js';
          const industry = { beta: 0.9, debtToEquity: 20 }, at = { industry, debt: 20e9, equity: 100e9, margin: 1 };
          console.log(JSON.stringify([startingBeta(at), startingBeta({ ...at, debt: 0 }), startingBeta({ ...at, equity: 0 }), startingBeta({ ...at, debt: 900e9 }),
            startingBeta({ ...at, industry: { beta: 0.15, debtToEquity: 80 }, margin: 4 }), startingBeta({ ...at, industry: undefined })]))"""
        done = subprocess.run(["node", "--input-type=module", "-e", script], cwd=config.ROOT, capture_output=True, text=True, check=True)
        # With debt, none, the industry's usual debt, far too much, shares no safer than new loans, and no industry known.
        self.assertEqual(json.loads(done.stdout), [1.0, 0.95, 1.0, 2.0, 0.8, 1.0])


class Industries(unittest.TestCase):
    def test_every_code_and_name_has_one_row(self):
        self.assertEqual(set(industries.BY_CODE) | set(industries.BY_TICKER) | set(industries._LISTED.values()), set(industries.TABLE))
        spans = sorted(industries._CODES)
        for (_, high, a), (low, _, b) in zip(spans, spans[1:]):
            self.assertLess(high, low, f"{a} and {b} share a code")
        named = [t for tickers in industries.BY_TICKER.values() for t in tickers.split()]
        self.assertEqual(len(named), len(set(named)))

    def test_table_agrees_with_itself(self):
        for row in csv.DictReader((config.ROOT / "pipeline" / "industry_betas.csv").open()):
            self.assertGreaterEqual(int(row["companies"]), 5)
            self.assertLessEqual(float(row["business_beta"]), 1.11 * float(row["beta"]), row["industry"])      # taking debt out lowers it

    def test_match(self):
        self.assertEqual(industries.industry(0, "ZZZZ", "3674")["name"], "Semiconductor")
        self.assertEqual(industries.industry(89800, "SHW", "5200")["name"], "Chemical (Specialty)")      # on his list, though the SEC says hardware shop
        self.assertNotIn("chosenHere", industries.industry(89800, "SHW", "5200"))
        self.assertTrue(industries.industry(1403161, "V", "7389")["chosenHere"])      # he has Visa among lenders
        self.assertLessEqual(set(industries._LISTED.values()), set(industries.TABLE))
        self.assertIsNone(industries.industry(0, "ZZZZ", None))
        self.assertFalse(industries.out_of_date(dt.date(2027, 1, 20)))
        self.assertTrue(industries.out_of_date(dt.date(2027, 2, 15)))

    def test_reading_his_list(self):
        cell = lambda column, row, i: f'<c r="{column}{row}" t="s"><v>{i}</v></c>'
        words = ["Name", "Exchange:Ticker", "Group", "Brown-Forman (NYSE:BF.B)", "NYSE:BF.B", "Beverage (Alcoholic)", "Shell (LSE:SHEL)", "LSE:SHEL", "Semiconductor Equip", "NasdaqGS:LRCX"]
        rows = [(0, 1, 2), (3, 4, 5), (6, 7, 5), (0, 9, 8)]
        space = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        book = io.BytesIO()
        with zipfile.ZipFile(book, "w") as file:
            file.writestr("xl/sharedStrings.xml", f"<sst {space}>" + "".join(f"<si><t>{w}</t></si>" for w in words) + "</sst>")
            file.writestr("xl/worksheets/sheet1.xml", f"<worksheet {space}><sheetData>" + "".join(
                f"<row>{''.join(cell(c, n, i) for c, i in zip('ABC', row))}</row>" for n, row in enumerate(rows, 1)) + "</sheetData></worksheet>")
        found = industry_list.read(book)
        self.assertEqual({t: industry for t, (_, industry) in found.items()}, {"BF-B": "Beverage (Alcoholic)", "LRCX": "Semiconductor Equipment"})


class KnownIssues(unittest.TestCase):
    def test_years_are_joined_into_spans(self):
        self.assertEqual(issues._spans(["FY2024", "FY2019", "FY2020", "FY2021"]), "FY2019-FY2021, FY2024")

    def test_one_company(self):
        point = {"v": 1}
        company = {"ticker": "X", "kind": "general", "absent": [{"form": "10-Q", "period": "2025-09-30"}], "chart": {"tradingview": []},
                   "notes": ["Dividends per share for FY2025 are blank because the figures in SEC's data do not agree with each other. Check the filing."],
                   "metrics": {"revenue": {"label": "Revenue"}, "netIncome": {"label": "Net income"}},
                   "annual": {"periods": [{"label": f"FY{y}"} for y in range(2021, 2026)],
                              "values": {"revenue": [point] * 4 + [None], "assets": [point] * 5, "liabilities": [point] * 5, "equity": [point] * 5,
                                         "totalDebt": [None] * 5, "returnOnCapital": [None] * 5}}}
        found = issues.company_issues(company, ["X FY2023: implied share count changed 2.00x, so a split may be missing"])
        self.assertEqual([(issue, years) for issue, years, _ in found],
                         [("Report missing from SEC's data feed", ""), ("No price chart", ""), ("Revenue blank", "FY2025"),
                          ("Contradictory figures left blank", "FY2025"), ("Debt blank", "FY2025"), ("Return on invested capital blank", "FY2025"),
                          ("Share count jumps", "FY2023")])


class Bank(unittest.TestCase):
    def test_revenue_tag_is_used_only_if_it_is_net_revenue(self):
        point = lambda v: {"v": v, "filing": "f"}
        self.assertEqual(build._bank_revenue(point(100.2), point(70), point(30))["v"], 100.2)
        self.assertEqual(build._bank_revenue(point(150), point(70), point(30))["v"], 100)     # gross of interest paid
        self.assertEqual(build._bank_revenue(None, point(70), point(30))["v"], 100)
        self.assertIsNone(build._bank_revenue(point(150), None, point(30)))


class BulkRun(unittest.TestCase):
    """The whole SEC path, from the two archives to checked companies, without a network."""

    def test_one_bad_company_does_not_stop_the_rest(self):
        def company(cik, income=10):
            years = range(2021, 2026)
            flow = lambda v: [entry(f"{y}-01-01", f"{y}-12-31", v, f"{y + 1}-02-20", accn=f"{cik}-{y}", fy=y) for y in years]
            stock = lambda v: [entry(None, f"{y}-12-31", v, f"{y + 1}-02-20", accn=f"{cik}-{y}", fy=y) for y in years]
            raw = facts(NetIncomeLoss=flow(income), Revenues=flow(100), Assets=stock(50), StockholdersEquity=stock(20))
            raw["facts"]["dei"] = {"EntityPublicFloat": {"units": {"USD": [entry(None, "2025-06-30", 9e8, "2026-02-20")]}}}
            return {"cik": cik, **raw}
        filings = {"form": ["10-K"], "filingDate": ["2026-02-20"], "reportDate": ["2025-12-31"], "accessionNumber": ["0-1"]}
        about = lambda cik: {"cik": str(cik), "name": "X", "sic": "3571", "sicDescription": "", "fiscalYearEnd": "1231",
                             "filings": {"recent": filings}}
        archives = {"companyfacts": {1: company(1), 2: company(2, income="ten")},
                    "submissions": {1: about(1), 2: about(2), 999: about(999)}}

        def download(url, path):
            kind = "companyfacts" if "companyfacts" in url else "submissions"
            path.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(path, "w") as archive:
                for cik, body in archives[kind].items():
                    archive.writestr(f"CIK{cik:010d}.json", json.dumps(body))
        table = {"fields": ["cik", "name", "ticker", "exchange"],
                 "data": [[1, "GOOD CO", "GOOD", "NYSE"], [2, "BAD CO", "BAD", "Nasdaq"], [3, "GONE CO", "GONE", "Nasdaq"]]}
        cover = b'<td><a href="#">Security Exchange Name</a></td> <td class="text">NYSEAMER</td>'
        client = mock.Mock(download=download, get=lambda url: cover if "R1" in url else json.dumps(table).encode())
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(config, "CACHE", Path(folder)), \
                mock.patch.object(config, "EXCHANGES", Path(folder, "none.json")), \
                mock.patch.object(fetch, "sec_client", lambda: client), mock.patch("builtins.print"), \
                mock.patch.object(build.dt, "date", mock.Mock(wraps=dt.date, today=lambda: dt.date(2026, 3, 1),
                                                              fromisoformat=dt.date.fromisoformat)):
            fetch.fetch_sec()
            sec = Path(folder, "sec")
            with zipfile.ZipFile(sec / "submissions.zip") as kept:
                self.assertEqual(len(kept.namelist()), 2)       # 999 is not listed on an exchange
            build._start_worker(sec)
            good, bad, gone = (build.process(e) for e in universe.listed(table))
        self.assertEqual([r["status"] for r in (good, bad, gone)], ["published", "held", "outside"])
        self.assertIn("could not be read", bad["reason"])
        self.assertEqual(json.loads(good["json"])["chart"]["tradingview"], ["AMEX:GOOD", "NYSE:GOOD"])
        self.assertEqual(good["summary"]["revenue"], 100)


if __name__ == "__main__":
    unittest.main()
