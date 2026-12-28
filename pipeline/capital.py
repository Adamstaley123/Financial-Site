"""Debt, net debt and invested capital, read from one balance sheet at a time.

Companies split their borrowings over dozens of tags, and one filing may give the total, its parts, or
both. Here everything comes from a single filing, so the parts belong together. Where a filing gives debt in
two ways that disagree, and nothing settles which is right, there is no figure.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from .facts import FORMS, date

# Long-term debt less the part due within a year, as one line.
LONG = ("LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations")
# The same by kind of borrowing. Tags in one group are names for the same thing.
LONG_KINDS = (("ConvertibleDebtNoncurrent", "ConvertibleLongTermNotesPayable"), ("SeniorLongTermNotes",), ("LongTermLineOfCredit",),
              ("SecuredLongTermDebt",), ("UnsecuredLongTermDebt",), ("LongTermNotesPayable", "LongTermNotesAndLoans"),
              ("LongTermLoansPayable", "LongTermLoansFromBank"), ("OtherLongTermDebtNoncurrent",),
              ("JuniorSubordinatedDebentureOwedToUnconsolidatedSubsidiaryTrustNoncurrent", "JuniorSubordinatedLongTermNotes", "SubordinatedLongTermDebt"))
DUE = ("LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent")
DUE_KINDS = (("ConvertibleDebtCurrent", "ConvertibleNotesPayableCurrent"), ("SeniorNotesCurrent",), ("LinesOfCreditCurrent",),
             ("SecuredDebtCurrent",), ("UnsecuredDebtCurrent",), ("NotesPayableCurrent", "NotesAndLoansPayableCurrent"),
             ("LoansPayableCurrent",), ("OtherLongTermDebtCurrent",))
SHORT = ("ShortTermBorrowings", "ShortTermBankLoansAndNotesPayable", "CommercialPaper", "OtherShortTermBorrowings")
TOTAL = ("DebtLongtermAndShorttermCombinedAmount", "DebtAndCapitalLeaseObligations",
         "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities", "LongTermDebt", "DebtInstrumentCarryingAmount")
LONG_TERM_ONLY = ("LongTermDebt", "DebtInstrumentCarryingAmount")
# Used only if a filing has nothing better.
KINDS = (("SeniorNotes",), ("NotesPayable", "NotesAndLoansPayable", "LoansPayable", "LoansPayableToBank"), ("LineOfCredit",), ("SecuredDebt",),
         ("UnsecuredDebt",), ("ConvertibleNotesPayable", "ConvertibleDebt"), ("OtherBorrowings",))
NEXT_YEAR = "LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths"

CASH = ("CashAndCashEquivalentsAtCarryingValue", "Cash", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents")
CASH_AND_SECURITIES = "CashCashEquivalentsAndShortTermInvestments"
SECURITIES = ("MarketableSecuritiesCurrent", "ShortTermInvestments", "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
              "DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent", "DebtSecuritiesCurrent", "HeldToMaturitySecuritiesCurrent")

EQUITY = ("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "PartnersCapitalIncludingPortionAttributableToNoncontrollingInterest")
OWNERS = ("StockholdersEquity", "PartnersCapital", "MembersEquity")
REDEEMABLE = ("RedeemableNoncontrollingInterestEquityCarryingAmount", "TemporaryEquityCarryingAmountIncludingPortionAttributableToNoncontrollingInterests",
              "TemporaryEquityCarryingAmountAttributableToParent")

INTEREST = ("InterestExpense", "InterestExpenseNonoperating", "InterestAndDebtExpense", "InterestExpenseDebt", "InterestExpenseOperating")
INTEREST_PAID = ("InterestPaidNet", "InterestPaid")
PRETAX = ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
          "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
          "IncomeLossIncludingPortionAttributableToNoncontrollingInterest")
TAX = "IncomeTaxExpenseBenefit"
# Signs that a company borrows, though its balance sheet shows no debt under a tag we know.
BORROWS = re.compile(r"^(Repayments|ProceedsFrom).*(Debt|Notes|Loan|LinesOfCredit|Borrowing)|MaturitiesRepaymentsOfPrincipal")
NOT_BORROWING = re.compile(r"Securities|HeldForSale|HeldForInvestment|Receivable")

INTEREST_EARNED = ("InvestmentIncomeInterest", "InterestIncomeOther", "InvestmentIncomeInterestAndDividend")
OTHER_CURRENT = (("ReceivablesNetCurrent", "AccountsReceivableNetCurrent", "AccountsAndOtherReceivablesNetCurrent"), ("InventoryNet",))
SET_ASIDE = ("DecommissioningTrustAssetsAmount", "DecommissioningFundInvestments", "AssetsHeldInTrustNoncurrent", "LongTermInvestments", "MarketableSecuritiesNoncurrent",
             "AvailableForSaleSecuritiesDebtSecuritiesNoncurrent", "LiabilityForFuturePolicyBenefits", "LiabilityForClaimsAndClaimsAdjustmentExpense",
             "RegulatoryAssetsNoncurrent", "RegulatoryLiabilityNoncurrent", "RealEstateInvestmentPropertyNet")
NOT_CURRENT = ("LongTermInvestments", "MarketableSecuritiesNoncurrent", "AvailableForSaleSecuritiesDebtSecuritiesNoncurrent")
# All debt securities a company holds, wherever they are on its balance sheet.
HOLDINGS = ("AvailableForSaleSecuritiesDebtSecurities", "DebtSecuritiesAvailableForSaleExcludingAccruedInterest", "MarketableSecurities")

POLICIES = ("LiabilityForFuturePolicyBenefits", "PolicyholderContractDeposits", "PolicyholderAccountBalance", "SeparateAccountsLiability")
CLAIMS = "LiabilityForClaimsAndClaimsAdjustmentExpense"

DEPRECIATION = ("DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet", "DepreciationAndAmortization")
LEASE_INTEREST = ("FinanceLeaseInterestExpense", "InterestExpenseLesseeAssetsUnderCapitalLease")
CAPITALISED = ("InterestCostsCapitalized", "InterestCostsCapitalizedAdjustment", "InterestCostsIncurredCapitalized", "InterestPaidCapitalized")
WRITE_DOWNS = (("GoodwillAndIntangibleAssetImpairment",), ("AssetImpairmentCharges",), ("ImpairmentOfLongLivedAssetsHeldForUse",),
               ("GoodwillImpairmentLoss", "ImpairmentOfIntangibleAssetsIndefinitelivedExcludingGoodwill", "ImpairmentOfIntangibleAssetsFinitelived"))
FEWEST_YEARS = 6      # shorter histories may simply have missed the bad years
HARDLY_ANY = 0.01     # profit below this share of invested capital is too little to measure reinvestment against
TOO_HIGH = 15      # percent. A rate above this means that the interest and the debt do not belong together.

US_TAX = 0.21
CLOSE = 0.05


@dataclass(frozen=True)
class Sum:
    value: float
    parts: tuple[tuple[str, float], ...]
    filing: str

    def __add__(self, other: Sum) -> Sum:
        return Sum(self.value + other.value, self.parts + other.parts, self.filing)


def is_financial(sic: str | None) -> bool:
    """Lenders, brokers, funds and shells: debt is their raw material, so none of this means anything for them."""
    code = int(sic or 0)
    return code == 0 or 6000 <= code <= 6399 or code in (6726, 6770)


def _near(a: float, b: float, within: float = CLOSE) -> bool:
    return abs(a - b) <= within * max(abs(a), abs(b))


def _yearly(value: float, start: str, end: str) -> float:
    return value * 365 / ((date(end) - date(start)).days + 1)


def _assets(x: dict) -> float:
    return x.get("Assets") or x.get("LiabilitiesAndStockholdersEquity") or 0


class Books:
    """The balance sheets and the few income figures behind return on capital."""

    def __init__(self, raw: dict, ignore: tuple[str, ...] = ()):
        self._filings: dict[str, tuple[str, str]] = {}
        self._at: dict[tuple, dict[str, float]] = defaultdict(dict)      # (filing, start, end) -> tag -> value
        for tag, body in raw["facts"].get("us-gaap", {}).items():
            for e in body.get("units", {}).get("USD", []) if tag not in ignore else ():
                if e["form"] in FORMS:
                    self._at[e["accn"], e.get("start"), e["end"]][tag] = e["val"]
                    self._filings[e["accn"]] = (e["filed"], e["form"])
        self._dates: dict[str, list[str]] = defaultdict(list)
        self._periods: dict[tuple[str, str], list[str]] = defaultdict(list)
        for filing, start, end in sorted(self._at, key=lambda k: self._filings.get(k[0], ("",))):
            if start is None:
                self._dates[end].append(filing)
            else:
                self._periods[start, end].append(filing)
        self._sheets = sorted(end for end in self._dates if self._sheet(end))

    def _sheet(self, end: str) -> tuple[str, dict[str, float]] | None:
        """The balance sheet as first filed. Later filings repeat it, but with fewer of its lines."""
        full = [f for f in self._dates.get(end, []) if {"Assets", "LiabilitiesAndStockholdersEquity"} & self._at[f, None, end].keys()
                and any(t in self._at[f, None, end] for t in EQUITY + OWNERS)]
        if not full:
            return None
        filing = min(full, key=lambda f: (self._filings[f], f))
        return filing, self._at[filing, None, end]

    def insures(self, sic: str | None = None) -> bool:
        """Whether customers' policies are a large part of what it owes, whatever industry it files under.

        Claims alone prove little: ABM and others set money aside for their own staff's accidents.
        """
        x = self._sheet(self._sheets[-1])[1] if self._sheets else {}
        tags = (*POLICIES, CLAIMS) if 6000 <= int(sic or 0) <= 6499 else POLICIES
        return max((x.get(t, 0) for t in tags), default=0) > 0.1 * _assets(x)

    def _flows(self, tags: tuple[str, ...], start: str, end: str) -> list[tuple[str, float, str]]:
        """(tag, value, filing) from the newest filing that has any of the tags for the period."""
        for filing in reversed(self._periods.get((start, end), [])):
            found = [(t, self._at[filing, start, end][t], filing) for t in tags if t in self._at[filing, start, end]]
            if found:
                return found
        return []

    def equity(self, end: str) -> Sum | None:
        """Everything the owners put in, including outside owners of subsidiaries."""
        if not (sheet := self._sheet(end)):
            return None
        filing, x = sheet
        whole, owners = next((t for t in EQUITY if t in x), None), next((t for t in OWNERS if t in x), None)
        other = next((t for t in REDEEMABLE if x.get(t)), None)
        ways = [[(whole, x[whole])]] if whole else []
        ways += [[(t, x[t]) for t in (owners, "MinorityInterest") if t in x]] if owners else []
        total, liabilities = x.get("LiabilitiesAndStockholdersEquity"), x.get("Liabilities")
        if len(ways) == 2 and total and liabilities:
            # Agilent puts one small part of its equity in the tag for the whole.
            left = total - liabilities - (x[other] if other else 0)
            ways.sort(key=lambda way: round(abs(sum(v for _, v in way) - left) / total, 2))
        parts = ways[0]
        parts += [(other, x[other])] if other else []
        return Sum(sum(v for _, v in parts), tuple(parts), filing)

    def cash(self, end: str) -> Sum | None:
        """Cash plus the securities listed among current assets."""
        if not (sheet := self._sheet(end)):
            return None
        filing, x = sheet
        tag = next((t for t in CASH if t in x), None)
        if tag is None:
            return Sum(x[CASH_AND_SECURITIES], ((CASH_AND_SECURITIES, x[CASH_AND_SECURITIES]),), filing) if CASH_AND_SECURITIES in x else None
        parts, subtotal = [(tag, x[tag])], x.get(CASH_AND_SECURITIES, 0)
        room = x.get("AssetsCurrent", float("inf")) * 1.005 - sum(max((x.get(t, 0) for t in group), default=0) for group in OTHER_CURRENT)
        best = max((t for t in SECURITIES if x.get(t, 0) > 0), key=lambda t: x[t], default=None)
        # TG Therapeutics' total counts long-term securities too.
        if best and any(x.get(t, 0) > 0 for t in NOT_CURRENT):
            subtotal = 0
        if subtotal > x[tag] + (x[best] if best else 0):
            parts = [(CASH_AND_SECURITIES, subtotal)]
            # Coca-Cola lists marketable securities below that subtotal.
            best = next((t for t in ("MarketableSecuritiesCurrent", "MarketableSecurities") if x.get(t) and not _near(x[t], subtotal - x[tag])), None)
        elif not best and max(x.get(t, 0) for t in HOLDINGS) > 0.1 * x[tag] and self._could_be_sold(end):
            return None      # it holds securities, under a tag that does not say whether they are current
        # Securities so short-term that they already count as cash would not fit among the current assets twice.
        fits = lambda t: sum(v for _, v in parts) + x[t] <= room
        if best and not fits(best) and parts[0][0] == tag:
            best = max((t for t in SECURITIES if x.get(t, 0) > 0 and fits(t)), key=lambda t: x[t], default=None)
        if best and fits(best):
            parts.append((best, x[best]))
        return Sum(sum(v for _, v in parts), tuple(parts), filing)

    def _could_be_sold(self, end: str) -> bool:
        """Utilities hold securities in trust to close down reactors, and others hold them for customers or insurance.

        Those are long-term or tagged as such. So it matters only if there is no sign of either.
        """
        return not any(self._sheet(end)[1].get(t) for t in SET_ASIDE)

    def _borrows_soon(self, end: str) -> bool:
        after = [e for e in self._sheets if e > end and (date(e) - date(end)).days < 500]
        return any(v > 0 and (t in LONG + TOTAL or BORROWS.search(t)) for e in after for t, v in self._sheet(e)[1].items())

    def debt(self, start: str, end: str) -> Sum | None:
        """Borrowings at `end`. `start` is that of the fiscal year, whose interest is the check."""
        if not (sheet := self._sheet(end)):
            return None
        filing, x = sheet
        make = lambda *tags: Sum(sum(x[t] for t in tags), tuple((t, x[t]) for t in tags), filing)
        largest = lambda tags: max((t for t in tags if t in x), key=lambda t: x[t], default=None)
        kinds = lambda groups: [t for g in groups if (t := largest(g)) and x[t]]

        long = largest(LONG)
        due, short, both = largest(DUE), next((t for t in SHORT if x.get(t)), None), "DebtCurrent" if "DebtCurrent" in x else None
        due_tags = [due] if due else kinds(DUE_KINDS)
        current = make(*due_tags, *([short] if short and short not in due_tags else []))
        if both and x[both] >= current.value * (1 - CLOSE) or both and _near(x[both], x.get(due, 0) if due else 0):
            current = make(both)
        elif both and due and x[due] < x[both]:
            current = make(both)
        totals = [t for t in TOTAL if x.get(t, 0) > 0]

        if long and x[long]:
            lines = make(long)
            by_kind = kinds(LONG_KINDS)
            extra = [t for t in by_kind if x[t] > x[long] * 1.01]      # too large to be inside that line
            if not current.parts and x.get(NEXT_YEAR, 0) > 0.02 * x[long] and not any(_near(x[long], x[t]) for t in totals):
                current = make(NEXT_YEAR)
            found = lines + current
            # PLP's short-term total repeats the part due within a year, beside a tag for the bank loans alone.
            rest = next((t for t in SHORT if due and short in dict(found.parts) and t != short and x.get(t) and _near(x[due] + x[t], x[short], 0.005)), None)
            if rest:
                found, short = lines + make(due, rest), rest
            # Some file the short-term loans under the part due within a year as well.
            if due and short and short in dict(current.parts):
                without = lines + make(due)
                wholes = [x[t] + x[short] for t in totals if t in LONG_TERM_ONLY] + [x[t] for t in totals if t == "DebtLongtermAndShorttermCombinedAmount"]
                fits = lambda debt: any(_near(debt.value, whole, 0.02) for whole in wholes)
                if x[due] == x[short] or fits(without) and not fits(found):
                    found = without
            if extra and not any(_near(found.value, x[t]) for t in totals):
                return None
            others = {t for g in (*LONG_KINDS, *DUE_KINDS, *KINDS, SHORT) for t in g if x.get(t)} - dict(found.parts).keys()
            # The "carrying amount" is often what must be repaid, a little more than the balance sheet shows.
            above = [t for t in totals if x[t] > found.value * (1.15 if t == "DebtInstrumentCarryingAmount" else 1 + CLOSE)]
            missed = next((o for t in totals for o in sorted(others) if x[t] > 1.005 * found.value and _near(x[t], found.value + x[o], 0.001)
                           and not any(_near(x[o], v, 0.001) for _, v in found.parts)), None)
            if missed:
                return self._checked(found + make(missed), x, start, end)
            if not above:
                return self._checked(found, x, start, end)
            best = max(above, key=lambda t: x[t])
            gap = x[best] - found.value
            explained = any(_near(gap, x[t], 0.02) for t in others)
            if not explained and any(_near(found.value, x[t]) for t in totals):
                return self._checked(found, x, start, end)
            if explained or sum(_near(x[best], x[t]) for t in totals) > 1 or not current.parts:
                return self._checked(make(best), x, start, end)
            # Both lines are there. A larger "total" is often every payment still to come, interest included.
            payments = sum(v for t, v in x.items() if t.startswith("LongTermDebtMaturitiesRepaymentsOfPrincipal"))
            certain = gap <= 0.1 * found.value or due and _near(x[best], payments, 0.02)
            return self._checked(found, x, start, end) if certain else None

        found = make(*kinds(LONG_KINDS)) + current
        if totals:
            # The first is the broadest. Long-term debt leaves out short-term loans, unless another total says otherwise.
            best = max(totals, key=lambda t: x[t])
            total = make(best)
            # Kimco's "long-term debt" is its notes alone, with the mortgages beside it.
            if x.get("SecuredDebt") and any(_near(x.get(t, 0), x[best], 0.001) for t in ("NotesPayable", "SeniorNotes", "UnsecuredDebt")) and len(totals) == 1:
                total += make("SecuredDebt")
            # Aspen Aerogels uses this tag for the part due after a year, most others for all of it. It takes a second figure to tell.
            if best == "LongTermDebt" and due and x[due] > CLOSE * x[best]:
                payments = sum(v for t, v in x.items() if t.startswith("LongTermDebtMaturitiesRepaymentsOfPrincipal"))
                later = x["Liabilities"] - x["LiabilitiesCurrent"] if "Liabilities" in x and "LiabilitiesCurrent" in x else float("inf")
                if not (_near(payments, x[best], 0.02) or x[best] > later or any(_near(x[best], x[t], 0.02) for t in totals if t != best)
                        or any(_near(x[best] - x[due], v, 0.01) for t, v in x.items() if t != best and any(w in t for w in ("Debt", "Notes", "Loans", "Credit")))):
                    return None
            if any(x.get(t, 0) > x[best] * (1 + CLOSE) for g in KINDS for t in g):
                return None      # Simpson's bank loans alone are larger than this "total"
            if best in LONG_TERM_ONLY and short and not any(_near(x[best], x[t]) for t in totals if t != best):
                total += make(short)
            return self._checked(total if total.value >= found.value * (1 - CLOSE) else found, x, start, end)
        if found.value and not kinds(LONG_KINDS):
            # Only the part due soon is tagged. The rest may be missing, unless the interest fits what we have.
            flows = self._at.get((filing, start, end), {})
            cost = max((flows[t] for t in INTEREST + INTEREST_PAID if t in flows), default=None)
            fits = cost is not None and _yearly(cost, start, end) <= 0.12 * found.value
            return self._checked(found, x, start, end) if fits or self._hardly_borrows(filing, x, start, end) else None
        if not found.value:
            found = make(*kinds(KINDS))
            if len(found.parts) > 1:
                return None      # these also get used for limits and for details, so adding them up is a guess
        if found.value:
            return self._checked(found, x, start, end)
        return Sum(0, (), filing) if self._hardly_borrows(filing, x, start, end) else None

    def _hardly_borrows(self, filing: str, x: dict, start: str, end: str) -> bool:
        """Whether debt is untagged because there is next to none, rather than because SEC's data lacks it."""
        flows = self._at.get((filing, start, end), {})
        costs = [abs(flows[t]) for t in INTEREST + INTEREST_PAID if t in flows]
        if _yearly(max(costs, default=0), start, end) > 0.002 * _assets(x) or not flows:
            return False
        signs = any(v and BORROWS.search(t) and not NOT_BORROWING.search(t) and not t.startswith("Repayments") for t, v in {**flows, **x}.items())
        return not signs and (bool(costs) or not self._borrows_soon(end))

    def _checked(self, debt: Sum, x: dict, start: str, end: str) -> Sum | None:
        """Debt cannot exceed all liabilities, nor can the interest on it be absurd."""
        if debt.value < 0 or x.get("Liabilities") and debt.value > x["Liabilities"] * 1.01:
            return None
        interest = self.interest(start, end)
        if interest and _yearly(interest.value, start, end) > max(0.25 * debt.value, 0.002 * _assets(x)):
            return None
        return debt

    def interest(self, start: str, end: str) -> Sum | None:
        """Interest expense, unless the cash paid shows that the tag covers only some of it."""
        found = self._flows(INTEREST, start, end)
        if not found:
            return None
        tag, value, filing = max(found, key=lambda f: f[1])
        # Cummins' larger figure includes interest added to the cost of what it builds. Its income statement leaves that out.
        if tag == "InterestExpenseDebt" and found[0][0] == "InterestExpense" and found[0][1] >= 0.75 * value:
            tag, value, filing = found[0]
        paid = next((v for _, v, _ in self._flows(INTEREST_PAID, start, end)), 0)
        return Sum(value, ((tag, value),), filing) if value >= 0 and value >= 0.25 * paid else None

    def pretax(self, start: str, end: str) -> float | None:
        return next((v for _, v, _ in self._flows(PRETAX, start, end)), None)

    def tax_rate(self, start: str, end: str, net_income: float | None) -> float:
        """What the company was charged that year, or the US rate where that is freakish or unknown."""
        pretax, tax = self.pretax(start, end), next((v for _, v, _ in self._flows((TAX,), start, end)), None)
        if pretax and pretax > 0:
            if tax is None and net_income and _near(net_income, pretax, 0.01):
                return 0.0      # a partnership or a landlord, which pays none itself
            if tax is not None and 0 <= tax <= 0.4 * pretax:
                return tax / pretax
        return US_TAX

    def interest_earned(self, start: str, end: str) -> float:
        return max((v for _, v, _ in self._flows(INTEREST_EARNED, start, end)), default=0)

    def goodwill(self, end: str) -> float | None:
        """What was paid for other companies above the value of what they owned. None if a filing leaves it unclear."""
        if not (sheet := self._sheet(end)):
            return None
        if "Goodwill" in sheet[1]:
            return sheet[1]["Goodwill"]
        near = [self._sheet(e)[1].get("Goodwill") for e in self._sheets if abs((date(e) - date(end)).days) < 380]
        return None if any(near) else 0.0

    def depreciation(self, start: str, end: str) -> float | None:
        """Depreciation and amortisation for the year, from the total if it is one."""
        one = lambda *tags: next((v for _, v, _ in self._flows(tags, start, end)), None)
        total = max((v for _, v, _ in self._flows(DEPRECIATION, start, end)), default=None)
        wear = one("Depreciation")
        apart = None if wear is None else wear + (one("AmortizationOfIntangibleAssets") or 0)
        if total is None or wear and total < 0.98 * wear:
            return apart
        return total

    def written_down(self, start: str, end: str) -> float:
        """One-off cuts to the value of assets. They lower profit, but no cash leaves."""
        found = {tag: v for group in WRITE_DOWNS for tag in group for _, v, _ in self._flows((tag,), start, end)[:1]}
        return max(0, *(sum(found.get(tag, 0) for tag in group) for group in WRITE_DOWNS))

    def leases(self, end: str, debt: Sum | None) -> float:
        """Finance leases that the company does not count in its debt. Caesars' largest one is only in the part due after a year."""
        if not (sheet := self._sheet(end)) or not debt or any("CapitalLease" in tag for tag, _ in debt.parts):
            return 0.0
        return max(sheet[1].get("FinanceLeaseLiability", 0), sheet[1].get("FinanceLeaseLiabilityCurrent", 0) + sheet[1].get("FinanceLeaseLiabilityNoncurrent", 0))

    def rate(self, start: str, end: str, opening: str, first: Sum | None, last: Sum | None) -> dict | None:
        """A year's interest as a share of average debt, in percent. `first` is the debt at `opening`, the year end before, and `last` at `end`."""
        cost = self.interest(start, end)
        if not cost or not cost.value or not first or not last or not first.value or not last.value:
            return None
        one = lambda tags: next((v for _, v, _ in self._flows(tags, start, end) if v > 0), 0)
        parts, interest = [["Interest expense", cost.value]], cost.value
        # 3M's total includes interest on legal settlements. A figure for debt alone is better, if it is not just one loan's.
        alone = one(("InterestExpenseDebt",)) if not one(("InterestExpenseShortTermBorrowings",)) else 0
        only_debt = 0.4 * interest <= alone < interest
        if only_debt:
            parts, interest = [["Interest expense on debt", alone]], alone
        # Interest on a building or a rig still being built goes into its cost, but it is paid all the same.
        incurred = one(("InterestCostsIncurred",))
        added = incurred - interest if incurred >= interest else 0 if cost.parts[0][0] == "InterestExpenseDebt" else one(CAPITALISED)
        if added > 0.005 * interest:
            interest += added
            parts.append(["Interest added to the cost of assets", added])
        between = [self.debt(start, e) for e in self._sheets if max(opening, start) < e < end]
        debts = [d.value for d in (first, *between, last) if d]
        average, extra, lease = sum(debts) / len(debts), 0, 0
        if not any("CapitalLease" in tag for tag, _ in last.parts):
            if only_debt:
                pass
            elif lease := one(LEASE_INTEREST):
                if lease < interest:
                    interest -= lease
                    parts.append(["Interest on finance leases", -lease])
            else:
                extra = (self.leases(opening, first) + self.leases(end, last)) / 2
        # Microsoft adds interest to the cost of its data centres without tagging how much. The cash paid gives it away.
        paid = one(INTEREST_PAID)
        if lease and interest < 0.5 * (paid - lease if paid > lease else paid):
            return None
        parts.append(["Average debt", average])
        if extra > 0.05 * average:
            average += extra
            parts.append(["Average finance leases", extra])
        value = round(interest / average * 100, 2)
        if lease and value < 1:
            return None      # next to nothing is left once the leases are taken off, so some interest is missing
        return {"v": value, "derived": "interest / debt", "parts": parts} if value > 0 else None

    def invested(self, start: str, end: str) -> tuple[Sum | None, Sum | None, Sum | None]:
        """(debt, net debt, invested capital) at `end`."""
        debt, cash, equity = self.debt(start, end), self.cash(end), self.equity(end)
        if not debt or not cash:
            return debt, None, None
        net = Sum(debt.value - cash.value, (("Total debt", debt.value), *((tag, -v) for tag, v in cash.parts)), debt.filing)
        if not equity:
            return debt, net, None
        return debt, net, Sum(equity.value + net.value, (*equity.parts, ("Net debt", net.value)), debt.filing)

    def useful(self, capital: Sum | None, end: str) -> bool:
        """With hardly any capital left after cash, a return on it says nothing."""
        return bool(capital) and capital.value > 0.05 * _assets(self._sheet(end)[1])


@dataclass(frozen=True)
class Profit:
    """A year's operating profit after tax."""
    before: float
    rate: float
    how: str

    @property
    def after(self) -> float:
        return self.before * (1 - self.rate) if self.before > 0 else self.before


def _point(found: Sum | None, how: str) -> dict | None:
    if found is None:
        return None
    if len(found.parts) == 1:
        return {"v": found.value, "tag": found.parts[0][0], "filing": found.filing}
    return {"v": found.value, "derived": how if found.parts else "no debt", "parts": [list(p) for p in found.parts], "filing": found.filing}


def _return(profit: Profit | None, before: Sum | None, after: Sum | None, how: str) -> dict | None:
    if not profit or not before or not after:
        return None
    average = (before.value + after.value) / 2
    return {"v": round(profit.after / average * 100, 2), "derived": how,
            "parts": [[profit.how, profit.before], *([["Tax rate", round(profit.rate * 100, 1), "percent"]] if profit.before > 0 else []), ["Average invested capital", average]]}


def _spells(years: list, joined) -> list[int]:
    """For each year, how many years up to it follow on from one another."""
    runs = []
    for i, year in enumerate(years):
        runs.append(runs[-1] + 1 if i and joined(years[i - 1], year) else 1)
    return runs


LABELS = {
    "totalDebt": ("Total debt", "USD"), "netDebt": ("Net debt", "USD"), "interestExpense": ("Interest expense", "USD"),
    "interestCover": ("Interest cover", "times"), "investedCapital": ("Invested capital", "USD"),
    "returnOnCapital": ("Return on invested capital", "percent"), "returnOnCapital3": ("Return on invested capital, 3-year average", "percent"),
    "returnBeforeGoodwill": ("Return on invested capital, without goodwill", "percent"),
    "reinvested": ("Profit reinvested", "percent"), "rateOnDebt": ("Interest rate on debt", "percent"), "debtToEbitda": ("Debt / EBITDA", "times"),
}
OPERATING, WORKED_OUT = "Operating income", "Income before tax plus net interest"


def measure(books: Books, every_year: list, shown: int, operating: dict[str, float], net_income: dict[str, float], joined) -> tuple[dict, dict | None, dict]:
    """The yearly rows for the last `shown` years, how much was reinvested over the last five, and the newest year's debt burden.

    `operating` and `net_income` are by year end. `joined` says whether one year follows on from another.
    """
    years = every_year[-shown - 1:]      # the first year needs the balance sheet before it
    # One definition of profit throughout, or a change of definition would look like a change in the business.
    tagged = sum(y.end in operating for y in years[-5:]) >= min(3, len(years[-5:]))
    # Sherwin-Williams and SLB no longer report operating income, so all their years use the other definition.
    newest = years[-1]
    if tagged and newest.end not in operating and books.pretax(newest.start, newest.end) is not None and books.interest(newest.start, newest.end):
        tagged = False
    profits, sheets, costs = [], [], []
    for year in years:
        debt, net, invested = books.invested(year.start, year.end)
        cost = books.interest(year.start, year.end)
        before, pretax = operating.get(year.end) if tagged else None, books.pretax(year.start, year.end)
        if not tagged and pretax is not None and (cost or debt and not debt.value):
            before = pretax + (cost.value if cost else 0) - books.interest_earned(year.start, year.end)
        profits.append(None if before is None else Profit(before, books.tax_rate(year.start, year.end, net_income.get(year.end)),
                                                          OPERATING if tagged else WORKED_OUT))
        sheets.append((debt, net, invested))
        costs.append(cost)

    usable = [s[2] if books.useful(s[2], y.end) else None for s, y in zip(sheets, years)]
    runs = _spells(years, joined)
    rows: dict[str, list] = {k: [] for k in LABELS}
    cuts: list[float] = []
    for i, year in enumerate(years):
        debt, net, invested = sheets[i]
        cost, profit = costs[i], profits[i]
        rows["totalDebt"].append(_point(debt, "debt added up"))
        rows["netDebt"].append(_point(net, "debt minus cash"))
        rows["interestExpense"].append(_point(cost, ""))
        covered = profit and cost and cost.value > 0 and debt and debt.value > 0
        rows["interestCover"].append({"v": round(profit.before / cost.value, 1), "derived": "profit / interest",
                                      "parts": [[profit.how, profit.before], ["Interest expense", cost.value]]} if covered else None)
        rows["investedCapital"].append(_point(invested, "equity plus net debt"))
        rows["returnOnCapital"].append(_return(profit, usable[i - 1], usable[i], "return on capital") if runs[i] > 1 else None)
        rows["returnOnCapital3"].append(_three_years(profits, usable, i) if runs[i] > 3 else None)
        rows["returnBeforeGoodwill"].append(_without_goodwill(books, profit, years, usable, i) if runs[i] > 1 else None)
        rows["reinvested"].append(_put_back(profit, sheets[i - 1][2], invested) if runs[i] > 1 else None)
        rate = books.rate(year.start, year.end, years[i - 1].end, sheets[i - 1][0], debt) if runs[i] > 1 else None
        rows["rateOnDebt"].append(rate if rate and rate["v"] <= TOO_HIGH else None)
        worn = books.depreciation(year.start, year.end)
        cut = books.written_down(year.start, year.end)
        ebitda = profit.before + worn + cut if profit and worn is not None else None
        cuts.append(cut)
        owes = debt and debt.value > 0 and ebitda
        leases = books.leases(year.end, debt)
        leases = leases if owes and leases > CLOSE * debt.value else 0
        rows["debtToEbitda"].append({"v": round((debt.value + leases) / ebitda, 1), "derived": "debt / EBITDA", "parts": [["Total debt", debt.value],
                                     *([["Finance leases", leases]] if leases else []), [profit.how, profit.before],
                                     ["Depreciation and amortisation", worn], *([["Write-downs of assets", cut]] if cut else [])]} if owes and ebitda > 0 else None)
    burden = {"debt": debt.value if debt else None, "leverage": None if not owes else (debt.value + leases) / ebitda if ebitda > 0 else -1.0,
              "leases": books.leases(years[-1].end, debt), "doubtful": bool(rate) and rate["v"] > TOO_HIGH}
    recent = [(p.before + cut, c.value) for p, c, cut in list(zip(profits, costs, cuts))[-min(3, runs[-1]):] if p and c and c.value > 0]
    burden["cover"] = sum(p for p, _ in recent) / sum(c for _, c in recent) if recent and profits[-1] and costs[-1] and costs[-1].value > 0 else None
    burden["earns"] = profits[-1].before + cuts[-1] > 0 if profits[-1] else None
    burden["worstFall"] = _worst_fall([(y, p.before + cut if p else None) for y, p, cut in list(zip(years, profits, cuts))[-runs[-1]:]])
    return {k: v[-shown:] for k, v in rows.items()}, _reinvested(years, runs[-1], profits, [s[2] for s in sheets]), burden


def _put_back(profit: Profit | None, before: Sum | None, after: Sum | None) -> dict | None:
    """The year's rise in invested capital as a share of its profit after tax. The yearly version of `_reinvested`."""
    if not profit or not before or not after or profit.after <= HARDLY_ANY * max(abs(before.value), abs(after.value)):
        return None      # as a share of next to nothing, anything looks huge
    return {"v": round((after.value - before.value) / profit.after * 100, 1), "derived": "capital added / profit",
            "parts": [["Invested capital at the end of the year", after.value], ["Invested capital a year earlier", before.value],
                      ["Capital added", after.value - before.value], ["Operating profit after tax", profit.after]]}


def _worst_fall(profits: list) -> dict | None:
    """The deepest fall in yearly profit from an earlier high, in percent. Over 100 means that it turned into a loss."""
    known = [(year, profit) for year, profit in profits if profit is not None]
    if len(known) < FEWEST_YEARS:
        return None
    worst, high = {"fall": 0.0, "years": len(known)}, known[0]
    for year, profit in known[1:]:
        if profit > high[1]:
            high = (year, profit)
        elif high[1] > 0 and (fall := (high[1] - profit) / high[1] * 100) > worst["fall"]:
            worst = {"fall": round(fall, 1), "years": len(known), "from": f"FY{high[0].label}", "to": f"FY{year.label}"}
    return worst if high[1] > 0 else {"fall": None, "years": len(known)}      # it never made a profit, so there is nothing to fall from


def _three_years(profits: list, capital: list, i: int) -> dict | None:
    """Three years' profit over three years' capital, which one odd year moves less."""
    if None in profits[i - 2:i + 1] or None in capital[i - 3:i + 1]:
        return None
    earned = sum(p.after for p in profits[i - 2:i + 1])
    used = sum((capital[j - 1].value + capital[j].value) / 2 for j in (i - 2, i - 1, i))
    return {"v": round(earned / used * 100, 2), "derived": "return on capital, three years",
            "parts": [["Operating profit after tax, yearly average", earned / 3], ["Average invested capital", used / 3]]}


def _without_goodwill(books: Books, profit: Profit | None, years: list, capital: list, i: int) -> dict | None:
    """What the business earns on its own assets, whatever was paid to buy them. Blank for a company without goodwill."""
    if not profit or not capital[i - 1] or not capital[i]:
        return None
    paid = [books.goodwill(years[j].end) for j in (i - 1, i)]
    if None in paid or not any(paid):
        return None
    left = [Sum(capital[j].value - g, (), "") for j, g in zip((i - 1, i), paid)]
    if not all(books.useful(c, years[j].end) for j, c in zip((i - 1, i), left)):
        return None
    average, goodwill = sum(c.value for c in left) / 2, sum(paid) / 2
    return {"v": round(profit.after / average * 100, 2), "derived": "return on capital without goodwill",
            "parts": [["Operating profit after tax", profit.after], ["Average invested capital", average + goodwill], ["Less average goodwill", -goodwill]]}


def _reinvested(years: list, run: int, profits: list, capital: list) -> dict | None:
    """What became of the last five years' profit: how much stayed in the business, and what it earned."""
    span = min(5, run - 1)
    if span < 3 or None in profits[-span - 1:] or not capital[-1] or not capital[-span - 1]:
        return None
    earned = sum(p.after for p in profits[-span:])
    first, last = capital[-span - 1].value, capital[-1].value
    added, more = last - first, profits[-1].after - profits[-span - 1].after
    # Dividing by next to nothing would give a wild figure.
    meaningful = first > 0 and added > 0.1 * first

    def delayed(by: int) -> float | None:
        """The same rise in profit, over the capital added in the five years that ended `by` years sooner."""
        if span < 5 or run - 1 < span + by or not (a := capital[-span - 1 - by]) or not (b := capital[-1 - by]):
            return None
        if a.value <= 0 or b.value - a.value <= 0.1 * a.value or abs(more) > b.value - a.value:
            return None
        return round(more / (b.value - a.value) * 100, 1)
    return {"from": f"FY{years[-span - 1].label}", "to": f"FY{years[-1].label}", "years": span, "profit": round(earned), "added": round(added),
            "moreProfit": round(more), "share": round(added / earned * 100, 1) if earned > 0 else None,
            "returnOnAdded": round(more / added * 100, 1) if meaningful else None, "afterOneYear": delayed(1), "afterTwoYears": delayed(2)}


def measure_quarters(books: Books, quarters: list, shown: int, operating: list, tax_rate) -> dict:
    """Debt at the end of each quarter, and return on capital over the four quarters up to it."""
    sheets = [books.invested(fy, end) for _, _, end, fy in quarters]
    rows: dict[str, list] = {"totalDebt": [], "netDebt": [], "returnOnCapital": []}
    for i, (_, _, end, _) in enumerate(quarters):
        debt, net, invested = sheets[i]
        rows["totalDebt"].append(_point(debt, "debt added up"))
        rows["netDebt"].append(_point(net, "debt minus cash"))
        point, last = None, operating[max(i - 3, 0):i + 1]
        if i >= 4 and None not in last and 355 <= (date(end) - date(quarters[i - 4][2])).days <= 375:
            before = sheets[i - 4][2]
            if books.useful(before, quarters[i - 4][2]) and books.useful(invested, end):
                point = _return(Profit(sum(last), tax_rate(end), "Operating income, last four quarters"), before, invested, "return on capital, four quarters")
        rows["returnOnCapital"].append(point)
    return {k: v[-shown:] for k, v in rows.items()}
