import { allCompanies, companySearch, day, h, load, money, NONE, page, percent, sheet, show, tick } from './common.js';
import { barChart } from './chart.js';
import { costSection } from './cost.js';
import { mountPriceChart } from './price-chart.js';

const HOW = {
  'split-adjusted': 'Adjusted by this site for a later share split.',
  'year-to-date difference': 'Calculated: the year-to-date figure less the previous one, because companies do not report this quarter on its own.',
  'liabilities and equity minus equity': 'Calculated: total liabilities and equity, less equity. The company does not report a liabilities total.',
  'operating cash flow minus capital expenditure': 'Calculated: operating cash flow less capital expenditure.',
  'net interest income plus noninterest income': 'Calculated: net interest income plus noninterest income, the usual measure of revenue for a bank.',
  'units corrected': 'The filing gives this number in the wrong units, such as thousands. This site corrected it so that earnings per share times shares equals net income.',
  'cover units corrected': 'The filing gives this number in the wrong units, such as thousands. This site corrected it to fit the share count on the filing\u2019s cover.',
  'sign corrected': 'The filing gives this number the wrong sign, a loss as a profit or the reverse. This site corrected it to agree with the rest of the income statement.',
  'copied from the filing': 'Copied by hand from the filing, because SEC\u2019s data feed leaves it out.',
  'dates corrected': 'The filing gives this full-year number the dates of the last quarter. This site corrected them.',
  'gross profit plus cost of sales': 'Calculated: gross profit plus cost of sales. SEC\u2019s data has no revenue figure for this year.',
  'operating income plus costs': 'Calculated: operating income plus total costs. SEC\u2019s data has no revenue figure for this year.',
  'net income / revenue': 'Calculated: net income divided by revenue.',
  'operating income / revenue': 'Calculated: operating income divided by revenue.',
  'net income / average equity': "Calculated: net income divided by the average of opening and closing shareholders' equity.",
  'debt added up': 'Calculated: the lines of the balance sheet for borrowings, added up. Leases are counted only where the company includes them in its debt.',
  'no debt': 'The filing shows no borrowings and next to no interest.',
  'debt minus cash': 'Calculated: total debt, less cash and the securities listed as current assets. Below zero, the company has more cash than debt.',
  'equity plus net debt': 'Calculated: everything owners and lenders have put in, less cash.',
  'profit / interest': 'Calculated: how many times over the year\u2019s operating profit would pay its interest.',
  'return on capital': 'Calculated: operating profit after tax, divided by the average of opening and closing invested capital.',
  'return on capital, three years': 'Calculated: operating profit after tax over three years, divided by the average invested capital in each of them.',
  'return on capital without goodwill': 'Calculated: operating profit after tax, divided by average invested capital less goodwill. Goodwill is what was paid for other companies above the value of what they owned.',
  'capital added / profit': 'Calculated: the year\u2019s rise in invested capital, divided by operating profit after tax, before interest. Buying other companies counts. It is over 100% if new debt or shares paid for some of it, and below zero if capital shrank.',
  'interest / debt': 'Calculated: the year\u2019s interest divided by average debt. It is the rate on money already borrowed, not on a new loan.',
  'debt / EBITDA': 'Calculated: debt, with any finance leases kept apart from it, divided by operating profit before depreciation and write-downs.',
  'return on capital, four quarters': 'Calculated: operating profit after tax over the four quarters up to this date, divided by the average of invested capital then and a year earlier.',
};

const source = h('div', { className: 'source', popover: 'auto', role: 'dialog', 'aria-label': 'Where this number comes from' });

// "LongTermDebtNoncurrent" reads better as "Long term debt noncurrent". Other names are already words.
const words = (name) => (name.includes(' ') ? name : name.replace(/(?<=[a-z])(?=[A-Z])/g, ' ').replace(/ [A-Z](?=[a-z])/g, (s) => s.toLowerCase()));

function explain(button, company, metric, period, point) {
  const filing = company.sources[point.filing];
  source.replaceChildren(
    h('strong', {}, show(point.v, metric.unit, true)),
    `${metric.label}, ${period.label}`,
    ...(point.derived ? [h('p', {}, HOW[point.derived] ?? point.derived)] : []),
    ...(point.parts ? [h('dl', { className: 'parts' }, point.parts.map(([name, value, unit = 'USD']) =>
      h('div', {}, h('dt', {}, words(name)), h('dd', {}, show(value, unit)))))] : []),
    ...(filing ? [h('p', {}, 'From the ', h('a', { href: filing.url }, `${filing.form} filed ${day(filing.filed)}`), '.')] : []),
    ...(point.tag ? [h('p', {}, 'Tagged in the filing as ', h('code', {}, point.tag), '.')] : []));
  source.showPopover();
  const at = button.getBoundingClientRect();
  const { offsetWidth: width, offsetHeight: height } = source;
  source.style.left = `${Math.max(16, Math.min(at.right - width, innerWidth - width - 16))}px`;
  source.style.top = `${at.bottom + height + 12 < innerHeight ? at.bottom + 6 : Math.max(16, at.top - height - 6)}px`;
}

function figures(company, view) {
  const { periods, values } = company[view];
  const ids = Object.keys(values).filter((id) => values[id].some(Boolean));
  const order = periods.map((_, i) => i).reverse();
  return sheet(view === 'annual' ? 'Annual figures, newest first' : 'Quarterly figures, newest first',
    ['', ...order.map((i) => [periods[i].label, h('small', {}, day(periods[i].end))])],
    ids.map((id) => [company.metrics[id].label, ...order.map((i) => {
      const point = values[id][i], metric = company.metrics[id];
      if (!point) return NONE;
      const button = h('button', { className: 'cell', type: 'button', 'aria-haspopup': 'dialog',
        onclick: () => explain(button, company, metric, periods[i], point) }, show(point.v, metric.unit));
      return button;
    })]));
}

function explorer(company) {
  let view = 'annual', metric = 'revenue';
  const chart = h('div'), table = h('div');
  const select = h('select', { onchange: () => { metric = select.value; draw(); } });
  const buttons = [['annual', 'Annual'], ['quarterly', 'Quarterly']].map(([id, text]) =>
    h('button', { type: 'button', onclick: () => { view = id; draw(); } }, text));
  function draw() {
    const { periods, values } = company[view];
    const available = Object.keys(values).filter((id) => values[id].some(Boolean));
    if (!available.includes(metric)) metric = available[0];
    select.replaceChildren(...available.map((id) => h('option', { value: id, selected: id === metric }, company.metrics[id].label)));
    buttons.forEach((b, i) => b.setAttribute('aria-pressed', String((i === 0) === (view === 'annual'))));
    const { label, unit } = company.metrics[metric];
    chart.replaceChildren(barChart({
      label: `${label}, ${view}`, format: (v) => show(v, unit),
      tickFormat: (v) => tick(v, unit),
      bars: periods.map((p, i) => ({ label: view === 'annual' ? p.label : p.label.replace(' FY20', " '"),
        value: values[metric][i]?.v ?? null, note: `${p.label}, ended ${day(p.end)}` })),
    }));
    table.replaceChildren(figures(company, view));
  }
  draw();
  return h('section', { 'aria-labelledby': 'figures' },
    h('h2', { id: 'figures' }, 'Reported figures'),
    h('p', { className: 'sub' }, 'Select a number to see the filing it came from.'),
    h('div', { className: 'controls' }, h('label', {}, 'Chart', select),
      h('div', { className: 'toggle', role: 'group', 'aria-label': 'Period' }, buttons)),
    chart, table,
    h('p', { className: 'sub' }, `A dash means the company does not report the item, or SEC's data does not include it.`));
}

function returns(company) {
  const { periods, values } = company.annual;
  if (!values.totalDebt?.some(Boolean) && !values.returnOnCapital?.some(Boolean)) return '';
  const year = periods.at(-1), now = (id) => values[id]?.at(-1)?.v;
  const row = (label, value, note = '') => h('div', {}, h('dt', {}, label), h('dd', { className: 'value' }, value), h('dd', { className: 'note' }, note));
  const roic = now('returnOnCapital'), net = now('netDebt'), debt = now('totalDebt'), cover = now('interestCover'), kept = company.reinvested;
  const past = values.returnOnCapital.slice(0, -1).flatMap((p) => (p ? [p.v] : []));
  const smooth = now('returnOnCapital3'), bare = now('returnBeforeGoodwill'), rate = now('rateOnDebt'), load = now('debtToEbitda'), strength = company.financing?.strength;
  const later = kept ? [[kept.afterOneYear, 'one year'], [kept.afterTwoYears, 'two years']].filter(([v]) => v != null).map(([v, text]) => `${percent(v, 0)} if it takes ${text} to pay off`) : [];
  const span = kept && `${kept.from} to ${kept.to}`;
  const capital = [
    roic != null ? row('Return on invested capital', percent(roic), past.length > 1 ? `Between ${percent(Math.min(...past))} and ${percent(Math.max(...past))} in the ${past.length} earlier years shown` : '')
      : row('Return on invested capital', NONE, now('investedCapital') != null && now('operatingIncome') != null && periods.length > 1
        ? 'Little or no capital is left once cash is taken off, so a return on it would mean nothing' : 'SEC\u2019s data lacks a figure this needs'),
    ...(smooth != null ? [row('Average over three years', percent(smooth), 'One unusual year moves this less')] : []),
    ...(bare != null ? [row('Without goodwill', percent(bare), 'What the business earns on its own assets, setting aside what was paid to buy other companies')] : []),
    ...(kept ? [
      ...(kept.share != null ? [kept.added > 0 ? row('Profit put back into the business', percent(kept.share, 0),
        `${span}: ${money(kept.added)} added to capital, ${kept.share > 100 ? 'more than the' : 'out of'} ${money(kept.profit)} earned after tax`)
        : row('Profit put back into the business', 'None', `${span}: capital shrank by ${money(-kept.added)}, while ${money(kept.profit)} was earned after tax`)] : []),
      row('Return on the added capital', kept.returnOnAdded != null ? percent(kept.returnOnAdded, 0) : NONE,
        kept.returnOnAdded != null ? `Yearly profit went ${kept.moreProfit < 0 ? 'down' : 'up'} ${money(Math.abs(kept.moreProfit))} on that added capital${later.length ? `. ${later.join(', ')}` : ''}`
          : `Too little capital was added from ${span} to say`),
    ] : []),
  ];
  const owed = [
    row('Total debt', debt != null ? money(debt) : NONE, debt === 0 ? 'No borrowings reported' : ''),
    row(net < 0 ? 'Net cash' : 'Net debt', net != null ? money(Math.abs(net)) : NONE, net < 0 ? 'More cash than debt' : net != null ? 'Debt less cash and short-term securities' : ''),
    row('Interest cover', cover != null ? show(cover, 'times') : NONE, cover != null ? 'Operating profit divided by interest' : debt === 0 ? 'No debt to cover' : 'The company does not report interest on its own'),
    ...(debt > 0 ? [
      row('Interest rate on its debt', rate != null ? percent(rate) : NONE, rate != null ? 'Interest over average debt. The rate on past borrowing, not on a new loan' : 'The interest or debt in the filing is missing or does not fit together'),
      row('Debt compared with yearly earnings', load != null ? show(load, 'times') : NONE, load != null ? 'Debt divided by EBITDA, which is operating profit before depreciation and write-downs'
        : strength?.leverage < 0 ? 'It made a loss even before depreciation' : 'SEC\u2019s data lacks a figure this needs'),
    ] : []),
    ...(debt > 0 ? [row('Estimated credit strength', strength ? strength.label : NONE, strength
      ? `This site\u2019s own estimate, not a credit rating. From ${strength.cover != null ? 'interest cover over three years, ' : ''}debt compared with earnings${strength.points.steadiness ? ', size and how steady profit has been' : `${strength.cover != null ? '' : ','} and size`}`
      : 'The filing\u2019s figures are too few, or do not fit together well enough')] : []),
  ];
  const worst = company.financing?.worstFall;
  if (worst) {
    owed.push(row('Worst fall in yearly profit', worst.fall == null ? 'No profit' : worst.fall > 100 ? 'Into a loss' : percent(worst.fall, 0),
      worst.fall == null ? `No yearly operating profit in the ${worst.years} years covered`
        : worst.fall === 0 ? `Operating profit rose every year of the ${worst.years} covered`
          : `Operating profit before write-downs, from its high in ${worst.from} to ${worst.to}. The worst in ${worst.years} years`));
  }
  return h('section', { 'aria-labelledby': 'returns' }, h('h2', { id: 'returns' }, 'Return on capital and debt'),
    h('p', { className: 'sub' }, `${year.label}. Calculated by this site from the filings. Capital is what owners and lenders have put in, less cash.`),
    h('div', { className: 'pair' }, h('dl', { className: 'figures' }, capital), h('dl', { className: 'figures' }, owed)),
    h('p', { className: 'sub' }, 'Buying another company adds to capital at once and to profit later, so a big purchase lowers these returns for a while. '
      + 'Buying back shares does not change them.'));
}

function notes(company) {
  const items = company.notes.map((text) => h('li', {}, text));
  for (const change of company.restated) {
    items.push(h('li', {}, `${company.metrics[change.metric].label} for ${change.period} was first reported as ${money(change.from)}. `
      + `A filing on ${day(change.filed)} changed it to ${money(change.to)}, which is the figure used here.`));
  }
  const splits = company.splits.filter((split) => split.by >= company.annual.periods[0].end);
  for (const { ratio, after, by } of splits) {
    const terms = ratio >= 1 ? `${ratio}-for-1` : `1-for-${Math.round(1 / ratio)}`;
    items.push(h('li', {}, `Per-share figures from before the ${terms} share split (between ${day(after)} and ${day(by)}) are adjusted to match later ones.`));
  }
  return items.length ? h('section', { 'aria-labelledby': 'notes' }, h('h2', { id: 'notes' }, 'Before you compare'),
    h('ul', { className: 'notes' }, items)) : '';
}

function filings(title, id, list) {
  return h('section', { 'aria-labelledby': id }, h('h2', { id }, title), h('ul', { className: 'filings' },
    list.map((f) => h('li', {}, h('a', { href: f.url }, f.form), `Filed ${day(f.filed)}${f.period ? `, for ${day(f.period)}` : ''}`))));
}

page(async () => {
  const target = document.getElementById('company');
  const wanted = (new URLSearchParams(location.search).get('ticker') ?? '').toUpperCase().replace('.', '-');
  const all = await allCompanies();
  const listed = all.find((c) => c.ticker === wanted) ?? all.find((c) => c.also.includes(wanted));
  if (!listed) {
    target.replaceChildren(h('h1', {}, wanted ? `${wanted} is not covered here` : 'Choose a company'),
      h('p', { className: 'lead' }, 'Search for a company, or pick one from the ', h('a', { href: 'index.html#all' }, 'full list'), '.'), companySearch('missing'));
    return;
  }
  const [company, build] = await Promise.all([load(`companies/${encodeURIComponent(listed.ticker)}.json`), load('build.json').catch(() => ({}))]);
  document.title = `${company.name} (${company.ticker}) | As Filed`;
  const last = company.annual.periods.length - 1, year = company.annual.periods[last];
  const fact = (id) => {
    const values = company.annual.values[id], now = values?.[last], before = year.afterGap ? null : values?.[last - 1];
    if (!now) return null;
    const { label, unit } = company.metrics[id];
    let note = '';
    if (before && unit === 'percent') note = `${percent(before.v)} the year before`;
    else if (before && before.v > 0) {
      const change = (now.v / before.v - 1) * 100;
      note = Math.abs(change) < 0.05 ? 'Unchanged from the year before' : `${change > 0 ? 'Up' : 'Down'} ${percent(Math.abs(change))} from the year before`;
    }
    return h('div', {}, h('dt', {}, label), h('dd', { className: 'value' }, show(now.v, unit)), h('dd', { className: 'note' }, note));
  };
  const chart = h('div', { className: 'price-chart' });
  target.replaceChildren(
    h('div', { className: 'stock-head' }, h('h1', {}, company.name), h('span', { className: 'ticker' }, `${company.ticker} on ${company.exchange}`)),
    h('p', { className: 'lead' }, `${company.sector}. `, h('a', { href: `compare.html?tickers=${encodeURIComponent(company.ticker)}` }, 'Compare with others')),
    ...company.absent.length ? [h('p', { className: 'notice' }, `SEC's data feed does not yet include ${company.absent.length === 1 ? 'a report' : `${company.absent.length} reports`} this company has filed: `,
      ...company.absent.flatMap((f, i) => [i ? ' and ' : '', h('a', { href: f.url }, `${f.form} for ${day(f.period)}`)]), '. Figures only found there are missing below.')] : [],
    ...company.notice ? [h('p', { className: 'notice' }, company.notice)] : [],
    h('div', { className: 'split' },
      h('section', { 'aria-labelledby': 'price' }, h('h2', { id: 'price' }, 'Share price'),
        h('p', { className: 'sub' }, 'Delayed prices, supplied by TradingView.'), chart),
      h('section', { 'aria-labelledby': 'latest' }, h('h2', { id: 'latest' }, year.label), h('p', { className: 'sub' }, `Year ended ${day(year.end)}`),
        h('dl', { className: 'figures' }, ['revenue', 'netIncome', 'epsDiluted', 'netMargin', 'freeCashFlow', 'deposits', 'returnOnEquity'].map(fact)))),
    returns(company), costSection(company, build.treasury10), explorer(company), notes(company),
    h('div', { className: 'pair' }, filings('Annual and quarterly reports', 'reports', company.filings),
      filings('Announcements and proxy statements', 'notices', company.notices)),
    source);
  mountPriceChart(chart, company.chart);
});
