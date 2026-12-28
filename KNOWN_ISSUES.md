# Known issues

What can be wrong, missing or misleading in this site's figures, and why. Counts are from the builds of December 27 and 28, 2026.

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
8. [Interest rate, credit strength and cost of capital](#8-interest-rate-credit-strength-and-cost-of-capital)
9. [Every assumption in one place](#9-every-assumption-in-one-place)
10. [Known individual companies](#10-known-individual-companies)
11. [Economic data and price charts](#11-economic-data-and-price-charts)
12. [The nightly build and hosting](#12-the-nightly-build-and-hosting)
13. [Errors already fixed](#13-errors-already-fixed)

## 1. The most important ones

- **Most companies have only been checked by software.** Ten were checked in full by hand, and samples of others in part. Some errors
  almost certainly remain, most likely at very small companies and in older years.
- **The history is not "as known at the time".** The newest filing wins, so restated years show restated figures. Debt, net debt
  and invested capital are the exception: they come from the first filing for each date.
- **Only companies listed today are covered.** Companies that failed, were bought or left the market are missing. Any study
  of past returns with this data has survivorship bias.
- **Debt, net debt and return on capital are calculated here, not reported.** They depend on the choices in sections 6 and 7,
  and other sources will give different figures.
- **Credit strength and cost of capital are estimates.** They rest on assumptions, set out in sections 8 and 9. Neither is a fact
  about the company, a credit rating or investment advice.
- **The cost of capital has two estimates because neither can be trusted alone.** The usual one, from share prices, is probably too high for companies in volatile
  industries and too low for those in calm ones. The other, from the company's own finances, is this site's own. See section 8.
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
| Ratios of return and debt recalculated from their published parts | All 73,890 yearly values agreed | Shows that the sums are right, not the inputs |
| Share value, goodwill, interest, depreciation and write-downs of 18 companies against sec.gov | All 18 share values match, and so do all but seven of the other figures | Newest year only. The seven were not found on the pages searched: goodwill at Costco and Target, interest at Alphabet, PENN and Pfizer, and write-downs at Pfizer and Amazon. |
| Interest rate on debt against the average rate that 108 companies state themselves | Within 1 point for 78, within 2 points for 93. The middle gap is 0.6 points. | Theirs is the rate on one day, this one covers a year. The other companies state none. |
| Industry of each company against Damodaran's own list | This site's first matching, by SEC code, agreed for 1,614 of 2,568 (63%), so his list is now used instead | About 150 companies that he does not list |
| Starting risk (beta) of 2,341 companies, weighted by the value of their shares | It averages 1.07. It should be a little over 1, because the whole market is 1 and the banks and insurers left out are usually below it. | Shows no large bias overall. It says nothing about any one company, and the ten largest average 1.16. |
| Nvidia's cost of capital against other published estimates | 11.2% from share prices and 9.6% from its finances. Others found ranged from about 10% to 17%, mostly because they use a beta between 1.1 and 2.25. | Their dates were unclear, and none of them is known to be right |
| Whether one risk per industry fits its companies | Poorly. Industry explains only about a third of how much profits swing from company to company. | It says little about beta itself: across 63 industries, swings in profit and beta are only loosely linked (correlations of 0.2 to 0.4) |
| Second estimate of the cost of shares, 2,341 companies weighted by value | It averages 9.59%, against 9.64% for the whole market | It was set up to do so. This is not evidence that it is right. |
| Estimated credit strength | Its rank correlation with the ratings of about 100 large companies is roughly 0.7. It was 0.64 before swings in profit were counted. | Nearly all of those ratings were recalled, not looked up, and the same ones were used to choose the weight. Do not rely on one level more or less. |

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
| Return on invested capital blank | 891 | Capital is negative or under 5% of assets (292), debt is blank (273), there is no figure for the year before (195), operating profit is not tagged (72), or cash is unclear (59). |
| Share count jumps | 841 | The share count implied by EPS moved by more than 30% in a year. Usually new shares or a buyback, but a stock split may have been missed. |
| Interest rate on debt blank | 604 | The company has debt, but its interest is missing, or the two do not fit together. See section 8. |
| Debt and return on capital not calculated | 600 | Left out on purpose. See section 6. |
| Liabilities blank | 576 | Not tagged, and cannot be worked out. Mostly the oldest year or the years before a listing. |
| Assets blank | 541 | The same. |
| Line item changes meaning | 452 | Two tags for one line gave different figures for the same year, so years before and after the switch may not be comparable. |
| Revenue changed more than threefold | 420 | Often real for a young company or after a merger. It can also mean that revenue was measured differently. |
| Revenue blank | 409 | The newest year is blank for 178. Most of those have no sales yet. A further 28 are lenders, which show net interest income instead. |
| Contradictory figures left blank | 335 | Two figures in SEC's data disagreed: dividends per share (167), earnings per share and share counts (162), revenue (16), or balance sheet totals (4). |
| Short history | 309 | Fewer than five full fiscal years. |
| Debt blank | 273 | See section 6. |
| Credit strength not estimated | 213 | The company has debt, but profit, depreciation or sales are missing, or its interest does not fit its debt. |
| Earnings per share do not match net income | 149 | EPS times shares is 5% to 25% away from net income. Often preferred dividends or two share classes, sometimes an error in the filing. |
| Revenue is zero or negative | 142 | Shown as filed. |
| Units corrected | 132 | Shares or EPS were filed in the wrong units. Corrected only where EPS times shares then equals net income, or the count fits the 10-K cover. |
| No usable share value | 105 | The 10-K cover gives none in SEC's data, or one that looks wrong. The cost of capital needs one typed in. |
| Share count drops sharply | 68 | Usually a merger, a new share structure, or a reverse split that older filings were never adjusted for. Per-share figures either side may not be comparable. |
| Report missing from SEC's data feed | 68 | A filed 10-K or 10-Q is not in the feed, so its figures are missing here. |
| Large finance leases outside debt | 46 | They come to over a quarter of the debt and are not in it, so the return on capital looks higher than it should. |
| Equity blank | 39 | Not tagged in a usable way. |
| Sign corrected | 23 | EPS or net income was filed with the wrong sign. Income before tax shows which. |
| Quarters do not add up to the year | 21 | Usually because the year was restated later to leave out a business that was sold. |
| Months missing between years | 14 | The company changed its year end, or a merger or bankruptcy split a year in two. |
| Gap between fiscal years | 14 | The same, as seen by the automatic check. |
| Newest period is not a full year | 11 | The newest months are not on the page's yearly table. The page says which. |
| Revenue worked out | 10 | No total was tagged, so revenue is profit plus costs from the same statement. Banks, where this is normal, are not listed. |
| Special case | 9 | A note written by hand for that company. |
| No price chart | 9 | See section 11. |
| Copied by hand from the filing | 5 | SEC's feed lacks the figures. |
| Dates corrected | 1 | L3Harris gave its full-year revenue the dates of the last quarter. |

## 6. Debt and net debt

**How it works.** Debt is added up from one balance sheet at a time and compared with any total in the same filing. If they disagree and
nothing settles it, debt is blank.

- **Not calculated for financial companies.** Debt is their raw material, so the figure would mean little. This covers banks, insurers,
  lenders, brokers, exchanges, asset managers and funds. It also covers companies with no industry code, and those that owe policyholders
  more than 10% of their assets, such as GE with its old insurance business. Health insurers such as UnitedHealth and Cigna are included.
- **Not calculated for Caterpillar and Deere.** SEC's data has $36.2 billion of Caterpillar's $43.3 billion.
- **Blank for 273 companies' newest year.** The largest include Ford, Paramount Skydance, Paccar, Sandisk, PulteGroup, Emcor, Textron, Ulta,
  Shopify, NVR, Digital Realty and Realty Income. Some of these owe nothing, but their filings do not make that clear enough.
- **Leases count only where the company includes them in its debt.** Caesars owes $13.1 billion and Penn Entertainment $2.1 billion on
  finance leases that are not counted. The pages of 46 companies carry a note about this. Operating leases are not counted. Companies are not fully comparable for this reason.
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
| Return on invested capital | 67% | 85% |
| Three-year average return | 57% | 77% |
| Return without goodwill (blank if there is none) | 48% | 70% |
| Reinvestment | 64% | 76% |
| Interest rate on debt (blank if there is none) | 50% | 66% |
| Debt / EBITDA (blank if there is none) | 55% | 81% |
| Estimated credit strength | 82% | 90% |
| Cost of capital without typing in a share value | 86% | 93% |

What to keep in mind:

- **“Profit reinvested” jumps from year to year.** It is one year's rise in invested capital as a share of operating profit after tax, not of net income, so that it fits the return
  on capital. One purchase can take it far above 100%, and debt repaid or cash that builds up can take it below zero. The five-year figure says more. It is
  blank if profit is under 1% of invested capital.
- **There is no single agreed definition.** Others leave out goodwill, add leases, or use capital at the start of the year.
- **Goodwill counts as capital** in the main figure. A big purchase lowers the return at once, and the growth in capital includes purchases, not only
  building and equipment. The figure without goodwill shows the business itself, but it hides the price paid for it. Other intangible assets that
  came with a purchase, such as brands, stay in both. It is blank if a filing leaves goodwill unclear.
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
- **For 133 companies operating profit is not tagged,** so income before tax plus net interest is used. That can include investment gains.
  Companies that stopped reporting it, such as Sherwin-Williams, SLB and PPG, use this for every year, so their years compare.
- **Quarterly returns** use the last four quarters and the tax rate of the year.
- **Return on added capital swings wildly** when little was added or profit in the first or last year was unusual. It is blank if capital grew by
  less than 10%.
- **Investments take time to pay off.** The page also shows the return if profit follows capital by one or two years. Nobody can tell from filings
  what the right delay is, or which profit came from which investment.
- **Too few years.** At most ten fiscal years are shown, which is short for judging whether high returns last.

## 8. Interest rate, credit strength and cost of capital

**Interest rate on debt** is the year's interest divided by average debt, including quarter ends where they are known.

- **It is the rate on past borrowing.** A company that borrowed cheaply in 2020 shows a low rate, whatever a new loan would cost it now.
- **Interest added to the cost of buildings and equipment counts,** but only if it is tagged. Costco's rate is probably too low for this reason.
  Microsoft's is blank, because the interest left after its leases is far below what it paid in cash.
- **Interest on finance leases is taken off** if it is tagged. If not, large leases are added to the debt instead.
- **Fees and discounts are part of it.** They push up the rate at companies with small or new loans. Convertible bonds often pay close to nothing.
- **It is blank above 15%.** That usually means that some debt was missed, though a few companies really pay that much.

**Estimated credit strength** scores four things from 1 to 5: debt and finance leases divided by EBITDA (32%), interest cover over three years (28%), revenue (20%) and how
steady profit has been (20%). EBITDA here is operating profit before depreciation and write-downs.

- **Steadiness is the worst fall in yearly operating profit** from an earlier high, over up to eleven years. Write-downs are added back. Rating agencies also mark down companies whose cash flow
  swings. Without it, Micron and Nvidia had the same score, although S&P rates them four steps apart (BBB+ in August 2026 and AA- in December 2026).
- **One bad year is enough to look unsteady,** even one like 2020, and so is a one-off charge that is not a write-down, such as 3M's legal settlements, which
  make its credit look “weak” and its shares too costly here. A company that has changed since
  is still judged by it.
- **It needs six years.** Younger companies are scored on the other three.
- **It is not a credit rating.** Agencies also judge the industry, management, plans, loan terms and when debt falls due. The cut-offs and weights are this site's.
- **It looks back.** A company that borrowed for a purchase after its year end, or whose market has turned, will look better than it is.
- **Utilities, pipelines and landlords are allowed 1.5 times as much debt,** because their income is steadier. No other industry gets special treatment.
- **Without interest cover it uses the other two.** Apple's is one of these.
- **EBITDA can be a little low.** Some companies, Home Depot among them, list the amortisation of purchased intangibles apart from depreciation.
- **It is not given if the figures contradict each other,** as at CarMax, which borrows to lend to its customers.

**Cost of capital** is worked out in the browser from numbers the reader can change. The page shows two estimates. Both price loans from the company's finances: the weaker
its estimated credit, the higher the rate. They differ in how they price shares.

- **From share prices:** the Treasury yield plus beta times an extra return. Beta says how much shares in its industry have moved with the market. This is the usual method.
- **From its finances:** the rate on new debt plus an extra return for owners, which is larger if profit has been unsteady. Share prices only set the mix of debt and shares.

The two are more than 2 points apart for 576 of 2,341 companies. For 66 of the 1,769 with a return on capital, they disagree on whether it is above the cost.

About the estimate from share prices:

- **The cost of shares cannot be observed.** The starting point is the 10-year Treasury yield plus 4.6 points for a company of average risk. The 4.6 is Damodaran's
  estimate for December 1, 2026 (he gives 4.62). By other methods he gets from 3.6 to 6.1, and the valuation firm Kroll recommends 5.0.
- **Beta says nothing about a company's finances.** It comes from share prices, not from profit, cash or debt. It is the usual method: in a well-known survey of finance
  chiefs in 2001, about 73% said they always or almost always used it. Many investors reject it.
- **Costs built on beta are too high for risky shares and too low for calm ones,** compared with what such shares have really returned. Eugene Fama and Kenneth French
  [found this](https://doi.org/10.1257/0895330042162430) in US returns from 1928 to 2003 and concluded that the method should not be relied on for this purpose. The result here is moved a third of
  the way to 1, which removes only part of the problem. So 11.2% for Nvidia may well be too high, and 6.7% for Duke Energy too low.
- **The risk (beta) is an industry's, not the company's own.** It starts from averages by Aswath Damodaran of NYU Stern, as of January 2026. They come
  from past share prices, which this site does not store. The company's own debt is then allowed for, and the result moved a third of the way to 1.
- **Every company in an industry starts from the same beta,** however different they are. Nvidia and Micron are both “Semiconductor”, but Micron's profit turned into a loss in FY2023 and Nvidia's
  worst fall was 58%. A company's own beta would not solve this. It is noisier, and one source gives Nvidia's as higher than Micron's (2.24 and 1.92 in May 2026).
- **Even an industry's figure is rough.** Fama and French [found](https://ideas.repec.org/a/eee/jfinec/v43y1997i2p153-193.html) that estimates of an industry's cost of shares typically have a standard error of about 3 points a year,
  and that those for single companies are worse still. The range shown is narrower than that.
- **A company belongs to one industry only,** the one Damodaran puts it in on his own list from January 2026. Some of his choices are surprising. Uber
  is with transport companies and Thermo Fisher with health care technology.
- **204 companies are matched by this site instead,** by SEC code and a few hand corrections, and their pages say so. About 150 are not on his list, mostly
  newer companies and partnerships. The rest are in groups that do not suit this use. Visa, PayPal and S&P Global, for example, are with mortgage lenders on his list,
  and are counted here as business or information services.
- **Some averages fit badly.** Building supply shops average 1.32 before debt, from 14 companies that include Wayfair and RH, which may be too high for Home
  Depot and Lowe's. Power companies average 0.31, which is probably too low for those that sell at market prices, such as Constellation and Vistra.
- **Groups of fewer than five companies are not used.** Exxon and Chevron are therefore counted with oil producers, and railroads with truckers.
- **The starting risk is held between two limits.** It is never above 2, which affects 135 companies with a great deal of debt for their share value. Some of
  those, such as GM, owe it through a lending arm. Nor is it so low that shares would cost
  less than new debt, which raises 30. For very weak companies only 3.7 points of the margin on their loans count towards this, because the rest pays for loans that go bad.
- **Leases count as debt in the industry averages, but not here.** This makes shops, restaurants and airlines look slightly less risky than they should.

About the estimate from its finances:

- **It rests on a known method, but the numbers are this site's.** “Bond yield plus risk premium” is a textbook way to price shares. The extra return is not observed anywhere.
- **The extra for owners starts at 3.9 points,** chosen so that the average company, weighted by value, costs the same as the whole market. So it inherits the 4.6 points used above.
- **It moves by up to 1 point either way with steadiness.** In the Fama and French figures above, the calmest and riskiest tenth of shares returned about 2.6 points apart, so 2 in
  all seemed a fair size. That profit swings should be paid for in this way is an assumption.
- **It pays little attention to debt beyond the credit estimate.** Shares in a company with much debt are riskier than this shows, as at GM.
- **For very weak companies only 3.7 points of the loan margin count for owners,** because the rest pays for loans that go bad.
- **A company without debt is given the rate a first loan might cost,** from its size, its steadiness and whether it makes money.

About both:

- **The rate on new debt** starts at the Treasury yield plus 0.7, 1, 1.5, 3.7 or 8.9 points, from very strong to very weak. These are Damodaran's bond spreads for January
  2026, averaged over the ratings each level is taken to stand for: AAA to A-, A- to BBB, BBB to BB, B, and CCC. Spreads move, and that matching is this site's own.
- **The ranges** move the risk by 0.2 and the extra return by 0.75 points in the first estimate, and the extra for owners by 1 point in the second. They are not confidence intervals.
- **The share value is the one on the 10-K cover.** It is from the middle of that fiscal year, so it can be well over a year old, and it leaves out insiders' shares.
  Walmart's $392 billion leaves out the Walton family's. Too low a value gives debt too much weight and usually makes the cost look too low.
- **Values that cannot be right are left out,** such as Onto Innovation's, which its filings state as $4.8 trillion. Smaller slips may remain.
- **Preferred shares, minority owners and leases are left out** of the mix.
- **A higher Treasury yield raises every company's cost.** It is 5.04% now and was 4.15% a year ago, which alone adds almost a point.
- **The parts have different dates.** The yield is from last week, the extra return from December, betas and bond spreads from January 2026, debt from the last balance sheet, and the
  share value from up to a year or more before.
- **The cost is today's, the return is last year's.** One year's return says little, so look at the three-year average as well.

## 9. Every assumption in one place

A figure can be right in every input and still mislead because of one of these. "Judgement" means that this site chose it and no source settles it.

| Where | What is assumed | Based on | What it can do |
|---|---|---|---|
| **Return on capital** | Capital is equity plus debt less all cash and current securities | Common, but not agreed | Companies that need cash to run look better |
|  | Capital is the average of the opening and closing balance sheets | Common | Misses swings within the year |
|  | Tax is the year's own rate, or 21% if missing, negative or above 40% | Judgement | One-off tax items move the return |
|  | Untagged operating profit is income before tax plus net interest | Judgement | Can include investment gains |
|  | No return if capital is under 5% of assets | Judgement | Some very good businesses are blank |
|  | Research and brands built in-house are not capital | Accounting rules | Technology and drug companies look better |
| **Reinvestment** | Five years, or as few as three | Judgement | A different span can tell a different story |
|  | All growth in profit comes from the capital added | Simplification | Price rises and better margins count as a return on new capital |
|  | Investments pay off at once, or after one or two years | Unknown | The right delay differs by business |
|  | No return on added capital if capital grew by under 10% | Judgement | Companies that need little capital are blank |
| **Debt** | The filing's parts and total must agree within 5% | Judgement | Otherwise blank |
|  | A missing debt figure is zero if nothing in the filing points to borrowing | Judgement | A small debt could be missed |
|  | Leases are left out unless the company counts them as debt | Judgement | Shops, restaurants and airlines look less indebted |
| **Interest rate** | The average of the debts at quarter ends stands for the whole year | Simplification | Wrong if debt moved a lot between them |
|  | Not shown above 15%, or if it covers under half of the interest paid in cash | Judgement | A few real rates are hidden |
| **Credit strength** | Weights of 32% debt / EBITDA, 28% interest cover, 20% revenue and 20% steadiness | Judgement | Other weights move companies by a level |
|  | Cut-offs for debt / EBITDA: 1.25, 2.25, 3.5 and 5 | Judgement | As above |
|  | Cut-offs for interest cover: 12, 6, 3 and 1.5 times | Judgement | As above |
|  | Cut-offs for the worst fall in profit: 20%, 40%, 70% and 110% | Judgement | One bad year can cost a level |
|  | Cut-offs for revenue: $30 billion, $7 billion, $1.5 billion and $300 million | Judgement | Small, safe companies score lower |
|  | Utilities, pipelines and landlords may owe 1.5 times as much | Judgement | No other industry is treated differently |
|  | At most “weak” if profit does not cover the interest | Judgement | Young companies with plenty of cash look weak |
| **Cost of shares, from prices** | The safe return is the 10-year Treasury yield | Common | Some use 20 years, which is usually higher |
|  | Shares return 4.6 points more than that | Damodaran, December 1, 2026 | One point more adds about a point to the cost |
|  | A company is as risky as the average of its industry | Common | A giant is treated like the small companies in its group |
|  | Risk rises with debt by Hamada's formula, at 25% tax | Damodaran's method | Overstates the risk at companies with very high debt |
|  | Risk is moved a third of the way to 1 | Common | Probably too little. See section 8 |
|  | Risk is never above 2 | Judgement | Too low for some companies near failure |
|  | No extra for small companies, foreign business or shares that are hard to sell | Judgement | Their cost may be too low |
| **Cost of shares, from finances** | Owners want 3.9 points more than lenders in the average company | Set to match the whole market | One point more adds about a point to the cost |
|  | Steady profit lowers that by up to 1 point, unsteady profit raises it by up to 1 | Judgement, sized on past returns | Punishes a single bad year |
|  | Only 3.7 points of a loan margin count for owners | Judgement | Very weak companies may cost more |
| **Cost of loans** | Margins by credit level | Damodaran's bond spreads, matched by this site | Real loans depend on their length and security |
|  | Interest saves tax at 21%, or nothing if the company pays no tax | US federal rate | State tax would lower the cost a little. Companies with losses may save nothing |
| **Mix of the two** | Shares are worth what the 10-K cover says the public holds | The filing | Old, and leaves out insiders' shares |
|  | Debt is worth what the balance sheet says | Common | Old low-rate debt is worth less than that |
|  | Today's mix will last | Simplification | Companies change their debt |
| **The ranges** | Risk 0.2 and extra return 0.75 points either side, or 1 point on the extra for owners | Judgement | Real doubt may be wider |

Smaller rules that only decide when a figure is corrected or left blank are in sections 4 to 6 and in the code, mostly `capital.py`, `facts.py` and `validate.py`.

## 10. Known individual companies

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

## 11. Economic data and price charts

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

## 12. The nightly build and hosting

- **The schedule can run hours late.** It is set for 4:37 a.m. New York time. The first scheduled run, then set for 3:23 a.m., started at 10:29 a.m.
- **A figure can be a day or more old.** SEC rebuilds its files once a night, and some reports take longer to appear.
- **If a build fails, the last good version stays up** and an issue opens here. After four days the site says that its figures are out of date.
  The failure alert has not been needed yet, so it has not been seen working.
- **A few wrong companies do not stop a build.** It stops only for a problem with the ten checked companies or the economic data, if fewer than
  3,000 companies can be published, or if over 5% are held back.
- **GitHub turns off schedules after 60 days without activity** in a public repository. A reminder issue opens after 45.
- **Everything depends on free services** and their terms: SEC, BLS, Treasury, TradingView and GitHub. Each run downloads about 3 GB from SEC. GitHub Pages
  allows about 1 GB per site (this one is 115 MB) and 100 GB of traffic a month.
- **home.treasury.gov has no explicit reuse statement** that could be found. US government works are generally not under copyright.
- **Upkeep by hand:** the copied figures in `pipeline/from_filings.json`, the special cases in `pipeline/config.py`, the industry averages, company list, bond spreads and extra
  return on shares (each January), and these lists.

## 13. Errors already fixed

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
| Subordinated debt left out | Dillard's debt showed as $322 million instead of $522 million, and Comtech's as $118 million instead of $214 million |
| Interest before instead of after capitalised interest | Cummins: $360 million instead of $329 million |
| Loan margins that were guesses | The margins behind the cost of new debt were this site's own, and too high for most companies. They now follow published bond spreads. |
| Companies in the wrong industry | See section 2 |
| Credit strength that ignored swings in profit | Micron scored “very strong”, the same as Nvidia |
| Results that changed between identical builds | Aehr's fourth quarter of FY2024 came and went |

Found something else? Open an issue with the ticker, the year and a link to the filing.
