# Known issues

What can be wrong, missing or misleading in this site's figures, and why. Counts are from the build of December 27, 2026.

Two lists go with this page:

- [known-issues/companies.csv](known-issues/companies.csv): every published company with a known gap or oddity, and the years affected.
- [known-issues/not-covered.csv](known-issues/not-covered.csv): every listed company that is not on the site, and the reason.

`python3 -m pipeline.issues` rewrites both from the last build. The nightly run does not, so they age.

**Contents**

1. [The most important ones](#1-the-most-important-ones)
2. [How far the figures have been checked](#2-how-far-the-figures-have-been-checked)
3. [Companies that are left out](#3-companies-that-are-left-out)
4. [Problems in SEC's data](#4-problems-in-secs-data)
5. [What each issue in companies.csv means](#5-what-each-issue-in-companiescsv-means)
6. [Debt and net debt](#6-debt-and-net-debt)
7. [Return on capital and reinvestment](#7-return-on-capital-and-reinvestment)
8. [Known individual companies](#8-known-individual-companies)
9. [Economic data and price charts](#9-economic-data-and-price-charts)
10. [The nightly build and hosting](#10-the-nightly-build-and-hosting)
11. [Errors already fixed](#11-errors-already-fixed)

## 1. The most important ones

- **Most companies have only been checked by software.** Ten were checked in full by hand, and samples of others in part. Some errors
  almost certainly remain, most likely at very small companies and in older years.
- **The history is not "as known at the time".** The newest filing wins, so restated years show restated figures. Debt, net debt
  and invested capital are the exception: they come from the first filing for each date.
- **Only companies listed today are covered.** Companies that failed, were bought or left the market are missing. Any study
  of past returns with this data has survivorship bias.
- **Debt, net debt and return on capital are calculated here, not reported.** They depend on the choices in sections 6 and 7,
  and other sources will give different figures.
- **A blank does not mean zero.** It means that the figure is missing from SEC's data or could not be trusted.
- **Five companies' missing figures, and one figure of Nvidia's, were copied by hand** and need copying again after every 10-K.

## 2. How far the figures have been checked

| Check | Result | What it does not cover |
|---|---|---|
| Ten companies against their 10-Ks: Apple, Alphabet, JPMorgan, Berkshire, J&J, Exxon, Walmart, Home Depot, Caterpillar, NextEra | 259 of 259 figures match | Only the newest three years, and not debt or return on capital |
| 40 varied companies, newest year, against statements on sec.gov | 408 of 435 figures match | The other 27 were not found on the main statements and were not checked further. They are mostly dividends, research spending and share counts. |
| Figures copied by hand for Tanger, Cinemark, Meritage, APA and Trinity Capital | 134 of 134 match | |
| 18 companies added or changed in the second round | 108 of 110 match | One dividend was an error in the filing and is now blank. The other, Paramount's $0.20, was not on the statements checked. |
| Debt and cash of 124 companies against their balance sheets | Most mismatches found were fixed. In the second batch of 60, debt was within 5% for 58 before those fixes. | Newest year only. Aveanna is still 11% too low. |
| Operating profit, income before tax, tax, interest and equity of 40 companies | All match except Cummins' interest, since fixed | Newest year only. Interest for 10 of them was looked up in the notes, and for Adient and BlackBerry the match was with interest paid. |
| Return on capital recalculated from its published parts | All 14,991 yearly values agreed | Shows that the sums are right, not the inputs |

The two samples of balance sheets were also used to improve the rules, so the error rate at other companies may be higher.
Older years and quarterly figures were not compared with filings, except in passing.

Automatic checks run on every build. They look for balance sheets that do not balance, earnings per share that do not fit net income,
missed stock splits, missing years, out-of-date figures and more. The ten companies above must pass all of them or nothing is published.
For the rest, a failed check blanks the figure or only adds a line to the build report.

## 3. Companies that are left out

3,319 companies are published. 2,691 other listings are not.

| Reason | Companies | Why |
|---|---|---|
| File no 10-K | 1,505 | Foreign companies that file a 20-F or 40-F, and most funds. Their reports are laid out differently. |
| Too small | 581 | Public float under $50 million on all of their last three 10-Ks |
| Blank-check shells | 293 | They hold cash until they merge and have no business to show |
| No figures in SEC's bulk data | 141 | Mostly closed-end funds and trusts |
| Commodity or crypto trusts | 114 | They hold an asset and run no business |
| No 10-K in the last 16 months | 27 | Late, stopped reporting, or changed to foreign forms |
| Do not report in US dollars | 5 | Canopy Growth, Canadian Pacific Kansas City, Enbridge, Imperial Oil, NexMetals |
| **Held back:** no full fiscal year | 13 | Newly listed. They appear once SEC's data has a full year. |
| **Held back:** newest 10-K is the shell's | 12 | They merged with a blank-check shell, and the only figures are the shell's. They appear after their own first 10-K. |

Things to know about this:

- **This is not an index.** It should include nearly all of the usual US large- and small-cap indexes, but that has not been verified,
  because the index providers' member lists may not be used here.
- **The $50 million floor uses the float that companies state themselves.** Some state it in the wrong units. The best of the last three
  years is used, so a few companies are in that should not be, and possibly the reverse. New listings are judged by their equity instead.
- **Over-the-counter stocks are not covered.**
- **One page per company.** Other share classes lead to the same page. Subsidiaries with their own listing can appear separately.
- **Shells are recognised by industry code and name**, so one may slip through, or a real business with an odd name may be left out.
- **Sectors come from SEC's industry codes,** which are old and chosen by the companies. Some look wrong: GE is under electrical equipment.

## 4. Problems in SEC's data

Everything about companies comes from SEC's "company facts" feed: the figures that companies tag in their 10-Ks and 10-Qs.
It has gaps that no amount of care here can fill.

- **Figures split by segment, share class or subsidiary are left out of the feed.** That is why Berkshire has no earnings per share here.
- **Companies' private tags are left out,** such as NextEra's capital spending.
- **Reports that cover two registrants can be missing altogether,** as with Tanger.
- **Whole reports arrive late or never.** 68 companies have at least one filed report that is not in the feed. For seven of them it is the
  newest 10-K: Ameresco, Clorox, Friedman, Mesabi Trust, Seneca Foods, Spire and Star Group. Their pages say so.
- **Companies tag things wrongly.** They get units wrong by 1,000 times, flip signs, give a full year's figure the dates of one quarter, or
  put one small line in the tag for total revenue. The known patterns are corrected or blanked. Unknown ones are not.
- **Companies change tags.** The site switches tags with them, but the new tag may mean something slightly different.
- **Fourth quarters are not reported.** They are the year less nine months. If one was restated without the other, the quarter can be wrong.
  It is blank where that is detected. Fourth-quarter earnings per share are never worked out this way, so they are usually blank.
- **Stock splits are detected, not reported.** Older per-share figures are adjusted when later filings show the change. OptimizeRx's 1-for-3
  split is known to be missed. Tonix, Benitec, Deep Fission, Hagerty and other very small or restructured companies are doubtful.
- **Comparisons are by each company's own fiscal year,** so the same label can cover months up to almost a year apart.

## 5. What each issue in companies.csv means

A company can have several. Many are harmless, so read them as "look closer", not "wrong".

| Issue | Companies | What it means |
|---|---|---|
| Return on invested capital blank | 904 | Capital is negative or under 5% of assets (292), debt is blank (274), there is no figure for the year before (195), operating profit is not tagged (84), or cash is unclear (59). |
| Share count jumps | 841 | The share count implied by EPS moved by more than 30% in a year. Usually new shares or a buyback, but a stock split may have been missed. |
| Debt and return on capital not calculated | 600 | Left out on purpose. See section 6. |
| Liabilities blank | 576 | Not tagged, and cannot be worked out. Mostly the oldest year or the years before a listing. |
| Assets blank | 541 | The same. |
| Line item changes meaning | 452 | Two tags for one line gave different figures for the same year, so years before and after the switch may not be comparable. |
| Revenue changed more than threefold | 420 | Often real for a young company or after a merger. It can also mean that revenue was measured differently. |
| Revenue blank | 409 | The newest year is blank for 178. Most of those have no sales yet. A further 28 are lenders, which show net interest income instead. |
| Contradictory figures left blank | 335 | Two figures in SEC's data disagreed: dividends per share (167), earnings per share and share counts (162), revenue (16), or balance sheet totals (4). |
| Short history | 309 | Fewer than five full fiscal years. |
| Debt blank | 274 | See section 6. |
| Earnings per share do not match net income | 149 | EPS times shares is 5% to 25% away from net income. Often preferred dividends or two share classes, sometimes an error in the filing. |
| Revenue is zero or negative | 142 | Shown as filed. |
| Units corrected | 132 | Shares or EPS were filed in the wrong units. Corrected only where EPS times shares then equals net income, or the count fits the 10-K cover. |
| Share count drops sharply | 68 | Usually a merger, a new share structure, or a reverse split that older filings were never adjusted for. Per-share figures either side may not be comparable. |
| Report missing from SEC's data feed | 68 | A filed 10-K or 10-Q is not in the feed, so its figures are missing here. |
| Equity blank | 39 | Not tagged in a usable way. |
| Sign corrected | 23 | EPS or net income was filed with the wrong sign. Income before tax shows which. |
| Quarters do not add up to the year | 21 | Usually because the year was restated later to leave out a business that was sold. |
| Months missing between years | 14 | The company changed its year end, or a merger or bankruptcy split a year in two. |
| Gap between fiscal years | 14 | The same, as seen by the automatic check. |
| Newest period is not a full year | 11 | The newest months are not on the page's yearly table. The page says which. |
| Revenue worked out | 10 | No total was tagged, so revenue is profit plus costs from the same statement. Banks, where this is normal, are not listed. |
| Special case | 9 | A note written by hand for that company. |
| No price chart | 9 | See section 9. |
| Copied by hand from the filing | 5 | SEC's feed lacks the figures. |
| Dates corrected | 1 | L3Harris gave its full-year revenue the dates of the last quarter. |

## 6. Debt and net debt

**How it works.** Debt is added up from one balance sheet at a time and compared with any total in the same filing. If they disagree and
nothing settles it, debt is blank.

- **Not calculated for financial companies.** Debt is their raw material, so the figure would mean little. This covers banks, insurers,
  lenders, brokers, exchanges, asset managers and funds. It also covers companies with no industry code, and those that owe policyholders
  more than 10% of their assets, such as GE with its old insurance business. Health insurers such as UnitedHealth and Cigna are included.
- **Not calculated for Caterpillar and Deere.** SEC's data has $36.2 billion of Caterpillar's $43.3 billion.
- **Blank for 274 companies' newest year.** The largest include Ford, Paramount Skydance, Paccar, Sandisk, PulteGroup, Emcor, Textron, Ulta,
  Shopify, NVR, Digital Realty and Realty Income. Some of these owe nothing, but their filings do not make that clear enough.
- **Leases count only where the company includes them in its debt.** Penn Entertainment owes $2.1 billion on finance leases that are
  not counted. Operating leases are not counted. Companies are not fully comparable for this reason.
- **Floor-plan loans** that car, boat and equipment dealers use to stock vehicles are not counted.
- **Other borrowing under unusual names can be missed.** Aveanna's $165 million of securitization obligations is one known case.
- **Some totals are the amount to be repaid,** before issue costs, so they are slightly above the balance sheet.
- **Net debt deducts only cash and securities listed as current.** Long-term securities are not deducted. Apple had $80 billion of them.
- **Net debt is blank for 59 companies because they hold securities under a tag that does not say whether they are current.** They include
  Amgen, AutoZone, Dow, eBay, KLA, Kraft Heinz and Northrop Grumman. The rule is cautious: some may hold no current securities at all.
- **Zero debt is shown only if the filing shows no sign of borrowing.** Eight such companies were checked and had none.
- **Interest expense** is the income statement's figure where there is one. If only a figure before capitalised interest is tagged, that is used.
  Many companies, Apple included, do not report interest on its own, so interest cover is blank for about half.

## 7. Return on capital and reinvestment

**How it works.** Return on invested capital is operating profit after tax, divided by the average of opening and closing invested capital.
Invested capital is equity plus debt, less cash and current securities. Reinvestment is the growth in invested capital over five years
(or as few as three) as a share of profit after tax.

Coverage of the newest year, leaving out financial companies:

| | All sizes | Revenue of $1 billion or more |
|---|---|---|
| Debt | 90% | 95% |
| Net debt | 88% | 93% |
| Interest cover | 54% | 68% |
| Return on invested capital | 67% | 84% |
| Reinvestment | 64% | 76% |

What to keep in mind:

- **Cost of capital is not shown.** It needs share prices, which this site does not store. A return on capital says nothing here about whether
  it beats the cost.
- **Goodwill counts as capital.** A big purchase lowers the return at once, and the growth in capital includes purchases, not only
  building and equipment.
- **Research, software and brands built in-house do not count as capital,** because accounting rules expense them. Returns at technology and drug
  companies look higher than they are.
- **Write-offs shrink capital,** which raises later returns and makes reinvestment look smaller. For Teva it is negative.
- **One-off gains and charges are not removed** from operating profit. Stock pay is treated as the cost it is.
- **Very high returns often mean very little capital,** not a wonderful business. Buybacks do not change capital themselves, but customers paying
  up front does. Returns are blank where capital is under 5% of assets.
- **All cash is deducted,** including what the business needs to run.
- **Stakes in other companies and long-term securities stay in capital,** although their income is not in operating profit. That
  understates returns at Alphabet and Apple, for example.
- **The tax rate is the one in that year's accounts,** or 21% if it is missing, negative or above 40%, and 0% for businesses that pay no company tax. One-off tax items move it.
- **For 121 companies operating profit is not tagged,** so income before tax plus net interest is used. That can include investment gains.
- **Quarterly returns** use the last four quarters and the tax rate of the year.
- **Return on added capital swings wildly** when little was added or profit in the first or last year was unusual. It is blank if capital grew by
  less than 10%.
- **Too few years.** At most ten fiscal years are shown, which is short for judging whether high returns last.

## 8. Known individual companies

| Company | Issue |
|---|---|
| Berkshire Hathaway | Earnings per share and cash are blank. Net income swings with unrealised gains on its shareholdings. |
| Exxon Mobil | It changed registrant in 2026, so two histories are joined. FY2016 revenue is blank because it was measured differently. Research spending is left out because it is tagged rounded to $100 million. |
| NextEra Energy | Its last two 10-Qs are not in SEC's feed. Capital spending and free cash flow are blank. |
| Alphabet | Net income includes very large gains on stakes in other companies: $99 billion in the second quarter of 2026. |
| Caterpillar | Free cash flow leaves out equipment bought to lease to customers: $1.5 billion in FY2025. |
| Nvidia | Current marketable securities are missing from SEC's feed. $52.0 billion was copied by hand for FY2026. Net debt is blank for the quarters since. |
| Tanger, Cinemark, Meritage, APA, Trinity Capital | Some figures are copied by hand. Quarterly revenue is blank for Meritage and APA. |
| Wolfspeed, Bally's, WW, Paramount Skydance (listed by SEC as Skydance), Strive, BNB Standard, XBP Global | A merger or bankruptcy split the newest year in two, on different accounting bases. The page stops at the last full year. |
| Ferguson, Starz, Lifecore, AnaptysBio | They changed their year end, so some months belong to no full year and are not shown. |
| Tiptree, AllianceBernstein, Natural Resource Partners, Asure, Nelnet, Horizon Technology Finance, Stellus Capital, Nuveen Churchill, FVCBankcorp, United Bancorp | Newest-year revenue is blank although they have revenue. |
| LyondellBasell | Its filing tags $2.0 billion of securities that are not a line on the balance sheet. They are left out of net debt. |
| Simpson Manufacturing, Aspen Aerogels, Lakeland, Hawaiian Electric | Debt is blank because their tag for total debt covers only part of it, or may do. |
| Asana, Duluth | Net debt is blank because the tag for their securities does not say whether they are current. |

## 9. Economic data and price charts

- **There is no inflation figure for October 2025.** BLS did not publish one because of the government shutdown. The chart has a gap.
- **Inflation rates are calculated here** from the BLS price index.
- **National debt and Treasury yields** are shown as published. Nothing here corrects them if the source is wrong.
- **Prices are never stored.** The charts are TradingView's, load in the visitor's browser and can be delayed.
  If TradingView changes or withdraws its free widgets, the charts disappear.
- **P/E, market value and other price ratios are left out on purpose,** because the site has no right to store the prices.
- **Nine companies on the new Texas exchange have no chart:** Energy Transfer, Sunoco, Dillard's, Cullen/Frost, International Bancshares, Origin,
  CECO Environmental, USA Compression and Texas Capital. TradingView's name for that exchange is not known here.
- **A chart can be missing or on the wrong exchange.** SEC calls NYSE American "NYSE". The site guesses from the 10-K cover, and has a
  button to try the other one. In a sample of 22, LiveWire's did not load.

## 10. The nightly build and hosting

- **The schedule can run hours late.** It is set for 4:37 a.m. New York time. The first scheduled run, then set for 3:23 a.m., started at 10:29 a.m.
- **A figure can be a day or more old.** SEC rebuilds its files once a night, and some reports take longer to appear.
- **If a build fails, the last good version stays up** and an issue opens here. After four days the site says that its figures are out of date.
  The failure alert has not been needed yet, so it has not been seen working.
- **A few wrong companies do not stop a build.** It stops only for a problem with the ten checked companies or the economic data, if fewer than
  3,000 companies can be published, or if over 5% are held back.
- **GitHub turns off schedules after 60 days without activity** in a public repository. A reminder issue opens after 45.
- **Everything depends on free services** and their terms: SEC, BLS, Treasury, TradingView and GitHub. Each run downloads about 3 GB from SEC. GitHub Pages
  allows about 1 GB per site (this one is 106 MB) and 100 GB of traffic a month.
- **home.treasury.gov has no explicit reuse statement** that could be found. US government works are generally not under copyright.
- **Upkeep by hand:** the copied figures in `pipeline/from_filings.json`, the special cases in `pipeline/config.py`, and these lists.

## 11. Errors already fixed

Listed because similar ones may still be hiding elsewhere.

| Error | Example |
|---|---|
| Part of revenue shown as the total | Flowserve showed $0 instead of $4.7 billion |
| Shares or earnings per share in the wrong units | 137 companies, often by 1,000 times |
| Splits missed, or counted more than once | Alphabet's 20-for-1, Copart |
| Dividends for one to three quarters shown as the year's | Now blank |
| The full year shown as the fourth quarter | 17 figures at 11 companies. Tractor Supply's fourth-quarter profit showed as $1.1 billion instead of $227 million. L3Harris and AZZ had the same problem. |
| A shell's figures shown as the business's | Infleqtion, Boxabl, Graf Global and Vesicor, now held back |
| Repeated quarter labels | 12 companies, including FedEx |
| Current debt left out or counted twice | Kimco, Cummins, Parker-Hannifin, Preformed Line Products |
| Interest before instead of after capitalised interest | Cummins: $360 million instead of $329 million |
| Results that changed between identical builds | Aehr's fourth quarter of FY2024 came and went |

Found something else? Open an issue with the ticker, the year and a link to the filing.
