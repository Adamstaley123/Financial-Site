"""Which XBRL tags mean which line item.

Tags come in tiers. Tags in one tier are names for the same thing at different times, so
the newest filing wins; if that filing uses several (say total revenue and the
customer-contract part of it), the one listed first wins. A later tier is a near
equivalent, used only for periods where no earlier tier has a value.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Metric:
    id: str
    label: str
    tiers: tuple[tuple[str, ...], ...]
    unit: str = "USD"
    instant: bool = False
    per_share: bool = False     # divide by the split factor
    share_count: bool = False   # multiply by the split factor
    additive: bool = True       # quarters sum to the year, so Q4 can be derived

    @property
    def tags(self) -> tuple[str, ...]:
        return tuple(tag for tier in self.tiers for tag in tier)


REVENUE = (
    "Revenues",
    "RevenuesNetOfInterestExpense",
    "RegulatedAndUnregulatedOperatingRevenue",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueNet",
)

# Total revenue under older or industry names. Investment companies call theirs total investment income.
OTHER_REVENUE = ("RegulatedOperatingRevenue", "RealEstateRevenueNet", "GrossInvestmentIncomeOperating",
                 "HealthCareOrganizationRevenueNetOfPatientServiceRevenueProvisions", "HealthCareOrganizationRevenue")

# Tags with other uses, taken as revenue only where income plus costs comes to the same figure.
UNUSUAL_REVENUE = ("InvestmentBankingRevenue", "InvestmentIncomeNet", "InvestmentIncomeNonoperating",
                   "InterestAndDividendIncomeOperating", "InvestmentIncomeInterestAndDividend")
# (income, costs, what the page says). Without a text, the sum can confirm a figure but not stand in for one,
# because operating expenses often leave out cost of sales.
COSTS = (
    ("GrossProfit", ("CostOfRevenue", "CostOfGoodsAndServicesSold"), "gross profit plus cost of sales"),
    ("OperatingIncomeLoss", ("CostsAndExpenses",), "operating income plus costs"),
    ("OperatingIncomeLoss", ("OperatingExpenses",), ""),
    ("NetInvestmentIncome", ("OperatingExpenses", "CostsAndExpenses", "InvestmentIncomeInvestmentExpense"), ""),
)

NET_INTEREST = {"InterestIncomeExpenseNet", "InterestRevenueExpenseNet"}

_revenue = Metric("revenue", "Revenue", (REVENUE, ("SalesRevenueGoodsNet",), OTHER_REVENUE))
_net_income = Metric("netIncome", "Net income", (("NetIncomeLoss",), ("NetIncomeLossAvailableToCommonStockholdersBasic",), ("ProfitLoss",)))
_eps = Metric("epsDiluted", "Diluted EPS", (("EarningsPerShareDiluted",), ("EarningsPerShareBasicAndDiluted",)),
              unit="USD/shares", per_share=True, additive=False)
_shares = Metric("dilutedShares", "Diluted shares",
                 (("WeightedAverageNumberOfDilutedSharesOutstanding",),
                  ("WeightedAverageNumberOfShareOutstandingBasicAndDiluted",)),
                 unit="shares", share_count=True, additive=False)
_dividend = Metric("dividendPerShare", "Dividends per share",
                   (("CommonStockDividendsPerShareDeclared",), ("CommonStockDividendsPerShareCashPaid",)), unit="USD/shares", per_share=True, additive=False)
# The two sides of a balance sheet are equal, so the other total serves where assets are untagged.
_assets = Metric("assets", "Total assets", (("Assets",), ("LiabilitiesAndStockholdersEquity",)), instant=True)
_liabilities = Metric("liabilities", "Total liabilities", (("Liabilities",),), instant=True)
_equity = Metric("equity", "Shareholders' equity",
                 (("StockholdersEquity",), ("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",),
                  ("PartnersCapital", "MembersEquity")), instant=True)
_cash_flow = Metric("operatingCashFlow", "Operating cash flow",
                    (("NetCashProvidedByUsedInOperatingActivities",),
                     ("NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",)))

GENERAL = (
    _revenue,
    Metric("operatingIncome", "Operating income", (("OperatingIncomeLoss",),)),
    _net_income, _eps, _shares,
    Metric("research", "Research and development",
           (("ResearchAndDevelopmentExpense",), ("ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",))),
    _cash_flow,
    Metric("capex", "Capital expenditure",
           (("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
             "PaymentsToAcquirePropertyPlantAndEquipmentAndIntangibleAssets"),)),
    _dividend,
    Metric("cash", "Cash and equivalents", (("CashAndCashEquivalentsAtCarryingValue",),), instant=True),
    _assets, _liabilities, _equity,
)

BANK = (
    _revenue,
    Metric("netInterestIncome", "Net interest income", (("InterestIncomeExpenseNet", "InterestRevenueExpenseNet"),)),
    Metric("noninterestIncome", "Noninterest income", (("NoninterestIncome",),)),
    Metric("creditProvision", "Provision for credit losses",
           (("ProvisionForLoanLeaseAndOtherLosses", "ProvisionForCreditLosses"),
            ("ProvisionForLoanAndLeaseLosses", "FinancingReceivableCreditLossExpenseReversal"))),
    _net_income, _eps, _shares, _dividend,
    Metric("deposits", "Deposits", (("Deposits",),), instant=True),
    _assets, _liabilities, _equity,
)

# Mortgage REITs and consumer lenders: like banks, but funded by borrowing instead of deposits.
LENDER = tuple(m for m in BANK if m.id != "deposits")

INSURER = tuple(m for m in GENERAL if m.id not in {"operatingIncome", "research"})

# Used in arithmetic, never published on their own.
HELPERS = (
    Metric("_liabilitiesAndEquity", "", (("LiabilitiesAndStockholdersEquity",),), instant=True),
    Metric("_totalEquity", "", (("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",),
                                ("StockholdersEquity",)), instant=True),
    Metric("_redeemable", "", (("RedeemableNoncontrollingInterestEquityCarryingAmount",
                                "TemporaryEquityCarryingAmountAttributableToParent"),), instant=True),
    Metric("_incomeToCommon", "", (("NetIncomeLossAvailableToCommonStockholdersDiluted",),
                                   ("NetIncomeLossAvailableToCommonStockholdersBasic",), ("NetIncomeLoss",))),
    Metric("_rent", "", (("OperatingLeaseLeaseIncome",),)),
    Metric("_commonDividends", "", (("PaymentsOfDividendsCommonStock",),)),
    Metric("_allDividends", "", (("PaymentsOfDividends",),)),
    Metric("_profitLoss", "", (("ProfitLoss",),)),
    Metric("_pretax", "", ((
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"),
        ("OperatingIncomeLoss",))),
)

REQUIRED = {
    "general": ("revenue", "netIncome", "assets", "liabilities", "equity", "operatingCashFlow"),
    "bank": ("revenue", "netInterestIncome", "netIncome", "deposits", "assets", "liabilities", "equity"),
    "lender": ("netInterestIncome", "netIncome", "assets", "liabilities", "equity"),
    "insurer": ("revenue", "netIncome", "assets", "liabilities", "equity", "operatingCashFlow"),
}


def kind_for_sic(sic: str | None, takes_deposits: bool = False) -> str:
    """Which set of line items fits. build.py moves companies that turn out to be lenders."""
    code = int(sic or 0)
    if 6020 <= code <= 6036 or (6000 <= code <= 6199 and takes_deposits):
        return "bank"
    if 6300 <= code <= 6399:
        return "insurer"
    return "general"


def metrics_for(kind: str) -> tuple[Metric, ...]:
    return {"bank": BANK, "insurer": INSURER, "lender": LENDER}.get(kind, GENERAL)
