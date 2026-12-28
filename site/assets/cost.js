// What a company's capital costs, worked out in the browser from assumptions the reader can change.
import { day, h, money, percent } from './common.js';

const TAX = 0.21;                 // interest lowers a US company's tax bill at this rate
const PREMIUM = 4.6;              // Aswath Damodaran's estimate for the US on December 1, 2026 was 4.62. Update it with the industry averages
// Points above the Treasury yield that a new loan might cost, by estimated credit strength. These are Damodaran's January 2026 bond spreads,
// averaged over the ratings that each level is taken to stand for: CCC, B, BBB to BB, A- to BBB, and AAA to A-.
const SPREAD = { 1: 8.9, 2: 3.7, 3: 1.5, 4: 1, 5: 0.7 };
const UNLEVERED_AT = 0.25, MOST = 2;  // the tax rate the industry averages use to take debt out, and the highest starting risk
const WIDER = { beta: 0.2, premium: 0.75, extra: 1 };
// The second estimate: owners want more than lenders do. EXTRA is set so that the average company, by value, comes out like the whole market.
// How steady profit has been moves it. In US history the calmest and the riskiest tenth of shares returned about 2.6 points apart, so 2 in all.
const EXTRA = 3.9, STEP = { 1: 1, 2: 0.5, 3: 0, 4: -0.5, 5: -1 };

/** All rates in percent. `equity` and `debt` in dollars. */
export function costOfCapital({ treasury, premium, beta, borrowing, equity, debt, paysTax }) {
  const shares = treasury + beta * premium, loans = borrowing * (paysTax ? 1 - TAX : 1);
  const weight = debt / (debt + equity);
  return { shares, loans, weight, total: shares * (1 - weight) + loans * weight };
}

export function range(inputs) {
  const at = (way) => costOfCapital({ ...inputs, beta: Math.max(0, inputs.beta + way * WIDER.beta), premium: Math.max(0, inputs.premium + way * WIDER.premium) }).total;
  return [at(-1), at(1)];
}

/** The rate to start from for new debt: the Treasury yield plus a margin for risk, or failing that what the company pays now. */
export function startingRate(treasury, level, paid) {
  if (SPREAD[level]) return treasury + SPREAD[level];
  return paid ?? treasury + SPREAD[3];
}

/** The risk of a company's shares next to the market, starting from the average for its industry's businesses.
 * Debt raises it. It is then moved a third of the way to 1, a common adjustment, because averages of past prices overstate how far
 * companies differ. Shares are never taken to be safer than the company's own new debt, or more than twice as risky as the market. For the
 * weakest companies only part of the loan margin counts towards that, because the rest covers loans that will not be repaid. */
export function startingBeta({ industry, debt, equity, margin }) {
  if (!industry) return 1;
  const ratio = equity > 0 ? debt / equity : industry.debtToEquity / 100;
  const withDebt = industry.beta * (1 + (1 - UNLEVERED_AT) * ratio);
  const risk = Math.min(MOST, Math.max(debt > 0 ? Math.min(margin, SPREAD[2]) / PREMIUM : 0, 1 / 3 + withDebt * 2 / 3));
  return Math.round(risk * 20) / 20;      // to the nearest 0.05, as it is no more exact than that
}

/** What owners want on top of the rate on new debt, from how steady profit has been. */
export function startingExtra(steadiness) {
  return EXTRA + (STEP[steadiness] ?? 0);
}

/** The cost of capital from the company's own finances: the rate on new debt plus an extra return for owners. Share prices play no part, except
 * in the mix. Of a weak company's loan margin only part counts for owners, because the rest covers loans that will not be repaid. */
export function costFromFinances({ treasury, borrowing, extra, equity, debt, paysTax }) {
  const shares = treasury + Math.min(borrowing - treasury, SPREAD[2]) + extra, loans = borrowing * (paysTax ? 1 - TAX : 1);
  const weight = debt / (debt + equity);
  return { shares, loans, weight, total: shares * (1 - weight) + loans * weight };
}

function steadyNote(financing) {
  const worst = financing.worstFall, step = STEP[financing.steadiness];
  if (!worst) return `Starts at ${EXTRA} points. There are too few years to tell how steady its profit is`;
  const why = worst.fall == null ? `it made no yearly profit in ${worst.years} years` : worst.fall === 0 ? 'profit never fell'
    : worst.fall > 100 ? `profit turned into a loss in ${worst.to}` : `the worst fall in profit was ${percent(worst.fall, 0)}, in ${worst.to}`;
  return `${EXTRA} points for the average company, ${step ? `${Math.abs(step)} ${step > 0 ? 'more' : 'less'}` : 'and the same'} here because ${why}`;
}

export function costSection(company, treasury) {
  const { values, periods } = company.annual, now = (id) => values[id]?.at(-1)?.v;
  const debt = now('totalDebt'), financing = company.financing;
  if (!financing || debt == null) return '';
  const float = financing.publicFloat, earned = now('returnOnCapital'), year = periods.at(-1).label;
  const level = debt > 0 ? financing.strength?.level : financing.strength?.firstLoan;
  const round = (value, digits) => (value == null ? '' : String(+value.toFixed(digits)));
  const start = {
    treasury: round(treasury?.rate, 2), premium: String(PREMIUM), extra: String(startingExtra(financing.steadiness)),
    borrowing: treasury ? round(startingRate(treasury.rate, level, now('rateOnDebt')), 1) : '',
    equity: float ? round(float.value / 1e9, float.value < 1e9 ? 3 : 1) : '',
  };
  const industry = financing.industry, margin = start.borrowing === '' ? 0 : start.borrowing - start.treasury;
  const usual = (equity) => startingBeta({ industry, debt, equity, margin }).toFixed(2);
  start.beta = usual(float?.value);
  let ownBeta = false;      // until the reader types a risk, it follows the value of the shares
  const field = (id, label, step, unit, note, most) => {
    const input = h('input', { type: 'number', id: `cost-${id}`, step, min: 0, max: most, value: start[id], inputmode: 'decimal', 'aria-describedby': `cost-${id}-note`, oninput: () => { if (id === 'beta') ownBeta = true; update(); } });
    return [input, h('div', { className: 'field' }, h('label', { for: `cost-${id}` }, label), h('span', { className: 'entry' }, input, unit), h('p', { id: `cost-${id}-note` }, note))];
  };
  const fields = {
    treasury: field('treasury', 'Safe return', 0.01, '%', treasury ? `10-year Treasury yield on ${day(treasury.date)}` : 'The 10-year Treasury yield', 30),
    borrowing: field('borrowing', 'Interest on new debt', 0.1, '%', SPREAD[level]
      ? debt > 0 ? `Treasury yield plus ${SPREAD[level]} ${SPREAD[level] === 1 ? 'point' : 'points'}, a typical margin for \u201c${financing.strength.label.toLowerCase()}\u201d credit`
        : `It has no debt. A first loan might cost the Treasury yield plus ${SPREAD[level]} ${SPREAD[level] === 1 ? 'point' : 'points'}`
      : now('rateOnDebt') != null ? 'What the company pays on the debt it has' : `Treasury yield plus ${SPREAD[3]} points, an assumption`, 50),
    equity: field('equity', 'Value of the shares', 'any', '$ billion', float
      ? `Held by the public${float.at ? ` on ${day(float.at)}` : ''}, from the 10-K cover. Leaves out insiders\u2019 shares`
      : 'The 10-K has no usable value. Enter one to see the result', 1e5),
    premium: field('premium', 'Extra return expected from shares', 0.1, 'points', 'Aswath Damodaran\u2019s estimate for December 2026. Common choices run from 4 to 6', 30),
    beta: field('beta', 'Risk next to the market', 0.05, '\u00d7', industry
      ? `Often called beta. 1 is average. This is one figure for all ${industry.companies} US companies in \u201c${industry.name}\u201d, however different they are${debt > 0 ? ', adjusted for this company\u2019s debt' : ''}${Number(start.beta) === MOST ? `. Its debt would push this higher, but it is held at ${MOST}` : ''}`
      : 'An assumption, often called beta. 1 is average, and a steady business is lower', 5),
    extra: field('extra', 'Extra return for owners over lenders', 0.1, 'points', steadyNote(financing), 30),
  };
  const nodes = (...ids) => ids.map((id) => fields[id][1]);
  const row = (label, value, note = '') => h('div', {}, h('dt', {}, label), h('dd', { className: 'value' }, value), h('dd', { className: 'note' }, note));
  const summary = h('p', { role: 'status', className: 'verdict' }), results = h('div');
  const tenth = (value) => Math.round(value * 10) / 10;
  function update() {
    if (!ownBeta) fields.beta[0].value = usual(fields.equity[0].value * 1e9);
    const read = Object.fromEntries(Object.entries(fields).map(([id, [input]]) => [id, input.value === '' || input.validity.rangeUnderflow || input.validity.rangeOverflow ? NaN : Number(input.value)]));
    const inputs = { ...read, equity: read.equity * 1e9, debt, paysTax: financing.paysTax };
    if (Object.values(inputs).some(Number.isNaN) || !(inputs.equity > 0)) {
      summary.textContent = 'Fill in every box with a number above zero to see the cost of capital.';
      results.replaceChildren();
      return;
    }
    const market = costOfCapital(inputs), own = costFromFinances(inputs);
    const ranges = [range(inputs), [-1, 1].map((way) => costFromFinances({ ...inputs, extra: Math.max(0, inputs.extra + way * WIDER.extra) }).total)];
    const low = Math.min(...ranges.map(([a]) => a)), high = Math.max(...ranges.map(([, b]) => b));
    const verdict = earned == null ? '' : earned > high ? ` It earned ${percent(earned)} in ${year}, above both ranges.`
      : earned < low ? ` It earned ${percent(earned)} in ${year}, below both ranges.` : ` It earned ${percent(earned)} in ${year}. That is too close to say which is higher.`;
    const [a, b] = [market, own].map((cost) => percent(cost.total));
    summary.textContent = `The company\u2019s capital costs about ${a === b ? `${a} a year by both estimates` : `${a} a year judged by its industry\u2019s share prices, and ${b} judged by its own finances`}.`
      + `${verdict}${verdict && financing.leasesApart ? ' Its large finance leases are left out of both, which flatters the result.' : ''}`;
    const line = (label, show) => h('tr', {}, h('th', { scope: 'row' }, label), [market, own].map((cost, i) => h('td', {}, show(cost, i))));
    results.replaceChildren(
      h('table', { className: 'estimates', 'aria-label': 'Two estimates of the cost of capital' },
        h('thead', {}, h('tr', {}, h('td'), h('th', { scope: 'col' }, 'From share prices'), h('th', { scope: 'col' }, 'From its finances'))),
        h('tbody', {}, line('Cost of capital', (cost) => percent(cost.total)), line('Likely range', (_, i) => `${percent(ranges[i][0])} to ${percent(ranges[i][1])}`),
          line('Cost of shares', (cost) => percent(cost.shares)),
          ...(earned == null ? [] : [line('Return on capital less its cost', (cost) => `${percent(tenth(earned) - tenth(cost.total))}`.replace('%', ' points'))]))),
      h('dl', { className: 'figures' }, ...(debt > 0 ? [row('Cost of debt after tax', percent(market.loans), financing.paysTax ? 'The same in both. Interest is deducted at the 21% US rate' : 'The same in both. No saving, because the company itself pays no income tax'),
        row('Debt in the mix', percent(market.weight * 100, 0), `${money(debt)} of debt beside the value of the shares`)] : [row('Debt in the mix', 'None', 'All of its capital comes from owners')])),
      h('p', { className: 'sub' }, `The ranges move risk by ${WIDER.beta} and the extra return by ${WIDER.premium} points in the first, and the owners\u2019 extra by ${WIDER.extra} point in the second. If the two estimates are far apart, trust neither too much.`));
  }
  const reset = h('button', { type: 'button', className: 'link', onclick: () => { for (const [id, [input]] of Object.entries(fields)) input.value = start[id]; ownBeta = false; update(); } }, 'Reset the numbers');
  update();
  return h('section', { 'aria-labelledby': 'cost' }, h('h2', { id: 'cost' }, 'Cost of capital'),
    h('p', { className: 'sub' }, 'What owners and lenders could expect to earn elsewhere for the same risk. A business adds value when it earns more than this. No filing states it, so here are two estimates. Change the assumptions to your own.'),
    h('div', { className: 'pair' }, h('div', { className: 'fields' },
      h('h3', {}, 'Used in both'), nodes('treasury', 'borrowing', 'equity'),
      h('h3', {}, 'From share prices'), nodes('premium', 'beta'),
      industry ? h('p', { className: 'sub' }, 'Industry risk: ', h('a', { href: 'https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/Betas.html' }, 'Aswath Damodaran, NYU Stern'),
        `, ${new Date(`${industry.at}-01T00:00`).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })}.${industry.chosenHere ? ' This site chose the industry for this company.' : ''}`) : '',
      h('h3', {}, 'From its finances'), nodes('extra'), reset),
      h('div', {}, summary, results)));
}
