import { day, h, load, money, month, NONE, page, percent, sheet } from './common.js';
import { lineChart, yearTicks } from './chart.js';

const YEARS = { '1M': 1 / 12, '3M': 0.25, '6M': 0.5, '1Y': 1, '2Y': 2, '3Y': 3, '5Y': 5, '7Y': 7, '10Y': 10, '20Y': 20, '30Y': 30 };
const long = (m) => (m.endsWith('M') ? `${parseInt(m, 10)} month${m === '1M' ? '' : 's'}` : `${parseInt(m, 10)} year${m === '1Y' ? '' : 's'}`);
const rate = (v) => (v == null ? NONE : percent(v, 2));
const one = (v) => (v == null ? NONE : percent(v));
const moved = (now, then) => (Math.abs(now - then) < 0.005 ? 'the same as' : now > then ? 'up from' : 'down from');
const table = (...args) => h('details', {}, h('summary', {}, 'Show as a table'), sheet(...args));
const section = (id, title, ...body) => h('section', { 'aria-labelledby': id }, h('h2', { id }, title), ...body);

page(async () => {
  const { yields, inflation, debt } = await load('economy.json');
  const { latest, yearAgo, history } = yields;
  const maturities = Object.keys(YEARS);
  // Spread maturities by square root, so the short end stays readable and long gaps still look long.
  const curve = (name, color, values) => ({ name, color, points: maturities.map((m) => [Math.sqrt(YEARS[m]), values[m]]) });
  const at = new Map(maturities.map((m) => [Math.sqrt(YEARS[m]), m]));
  const time = (dates) => dates.map((d) => Date.parse(d.length === 7 ? `${d}-01` : d));
  const yieldTimes = time(history.dates), priceTimes = time(inflation.history.dates), debtTimes = time(debt.history.dates);
  const line = (name, color, times, values) => ({ name, color, points: times.map((t, i) => [t, values[i]]) });
  const iso = (t) => new Date(t).toISOString().slice(0, 10);
  const monthEnds = history.dates.map((d, i) => i).filter((i) => history.dates[i].slice(0, 7) !== history.dates[i + 1]?.slice(0, 7)).reverse();
  const gaps = Object.entries(inflation.missing).map(([m, why]) => `${month(m)}: ${why}.`).join(' ');

  document.getElementById('economy').replaceChildren(
    section('curve', 'What the US government pays to borrow',
      h('p', {}, `The 10-year Treasury yield is ${rate(latest.curve['10Y'])}, ${moved(latest.curve['10Y'], yearAgo.curve['10Y'])} ${rate(yearAgo.curve['10Y'])} a year earlier.`),
      lineChart({ label: 'Treasury yields by length of loan', dots: true, format: rate, tickFormat: (v) => percent(v, 1),
        series: [curve(day(latest.date), 'var(--series-1)', latest.curve), curve(day(yearAgo.date), 'var(--series-2)', yearAgo.curve)],
        xLabel: (x) => long(at.get(x)), xTicks: (width) => maturities.filter((m) => (width > 560 ? !['1M', '6M'].includes(m) : ['3M', '2Y', '5Y', '10Y', '30Y'].includes(m)))
          .map((m) => [Math.sqrt(YEARS[m]), m]) }),
      table('Treasury yields by length of loan', ['Length', day(latest.date), day(yearAgo.date)], maturities.map((m) => [long(m), rate(latest.curve[m]), rate(yearAgo.curve[m])])),
      h('p', { className: 'sub' }, `Source: US Department of the Treasury, daily par yield curve rates, ${day(latest.date)}.`)),
    section('yields', 'Treasury yields since ' + history.dates[0].slice(0, 4),
      lineChart({ label: 'Treasury yields over time', format: rate, tickFormat: (v) => percent(v, 0), zero: true,
        series: [['30Y', 1], ['10Y', 2], ['2Y', 3], ['3M', 4]].map(([m, i]) => line(long(m), `var(--series-${i})`, yieldTimes, history[m])),
        xLabel: (t) => day(iso(t)), xTicks: yearTicks(yieldTimes[0], yieldTimes.at(-1)) }),
      table('Treasury yields at the end of each month', ['Date', '3 months', '2 years', '10 years', '30 years'],
        monthEnds.map((i) => [day(history.dates[i]), ...['3M', '2Y', '10Y', '30Y'].map((m) => rate(history[m][i]))])),
      h('p', { className: 'sub' }, 'Source: US Department of the Treasury, daily par yield curve rates.')),
    section('inflation', 'Inflation',
      h('p', {}, `Consumer prices ${inflation.latest.all < 0 ? 'fell' : 'rose'} ${one(Math.abs(inflation.latest.all))} in the 12 months to ${month(inflation.latest.month)}. Without food and energy, the change was ${one(inflation.latest.core)}.`),
      lineChart({ label: 'Change in consumer prices over 12 months', format: one, tickFormat: (v) => percent(v, 0), zero: true,
        series: [line('All items', 'var(--series-1)', priceTimes, inflation.history.all), line('Without food and energy', 'var(--series-2)', priceTimes, inflation.history.core)],
        xLabel: (t) => month(iso(t)), xTicks: yearTicks(priceTimes[0], priceTimes.at(-1)) }),
      gaps ? h('p', { className: 'sub' }, `Gaps in the line are months with no official figure to calculate from. ${gaps}`) : '',
      table('Change in consumer prices over 12 months', ['Month', 'All items', 'Without food and energy'],
        inflation.history.dates.map((d, i) => [month(d), one(inflation.history.all[i]), one(inflation.history.core[i])]).reverse()),
      h('p', { className: 'sub' }, `Calculated by this site from the BLS consumer price index for all urban consumers (CUUR0000SA0 and CUUR0000SA0L1E, not seasonally adjusted), retrieved ${day(inflation.retrieved)}.`)),
    section('debt', 'National debt',
      h('p', {}, `The US government owed ${money(debt.latest.total, 2)} on ${day(debt.latest.date)}, ${moved(debt.latest.total, debt.yearAgo.total)} ${money(debt.yearAgo.total, 2)} a year earlier.`),
      lineChart({ label: 'Total public debt outstanding', format: (v) => money(v, 2), tickFormat: (v) => money(v, 0), zero: true,
        series: [line('Total debt', 'var(--single)', debtTimes, debt.history.total)],
        xLabel: (t) => day(iso(t)), xTicks: yearTicks(debtTimes[0], debtTimes.at(-1)) }),
      table('Total public debt at the end of each month', ['Date', 'Total debt'], debt.history.dates.map((d, i) => [day(d), money(debt.history.total[i], 2)]).reverse()),
      h('p', { className: 'sub' }, `Of this, ${money(debt.latest.public, 2)} is held by the public and ${money(debt.latest.intragovernmental, 2)} by government accounts. Source: Fiscal Data, US Treasury, Debt to the Penny.`)));
});
