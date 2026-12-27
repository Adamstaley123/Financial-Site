import { companySearch, companyUrl, day, h, load, money, month, NONE, page, percent, sheet } from './common.js';
import { mountPriceChart } from './price-chart.js';

page(async () => {
  document.getElementById('search').append(companySearch('home-search'));
  // TradingView lists NYSE Arca funds under AMEX.
  mountPriceChart(document.getElementById('spy'), { tradingview: ['AMEX:SPY'] });

  const [economy, table] = await Promise.all([load('economy.json'), load('companies.json')]);
  const { yields, inflation, debt } = economy;
  const row = (name, value, note) => h('div', {}, h('dt', {}, name), h('dd', { className: 'value' }, value), h('dd', { className: 'note' }, note));
  const rate = (maturity) => [percent(yields.latest.curve[maturity], 2),
    `${percent(yields.yearAgo.curve[maturity], 2)} a year earlier. US Treasury, ${day(yields.latest.date)}`];
  document.getElementById('economy').append(
    row('10-year Treasury yield', ...rate('10Y')),
    row('2-year Treasury yield', ...rate('2Y')),
    row('Inflation, past 12 months', percent(inflation.latest.all), `Calculated from BLS consumer prices, ${month(inflation.latest.month)}`),
    row('Inflation without food and energy', percent(inflation.latest.core), `Calculated from BLS consumer prices, ${month(inflation.latest.month)}`),
    row('National debt', money(debt.latest.total, 2), `${money(debt.yearAgo.total, 2)} a year earlier. Fiscal Data, ${day(debt.latest.date)}`));

  const companies = table.rows.map((values) => Object.fromEntries(table.columns.map((name, i) => [name, values[i]])));
  const PAGE = 50;
  const sectors = [...new Set(companies.map((c) => c.sector))].sort();
  const target = document.getElementById('companies');
  const list = h('div'), count = h('p', { className: 'sub', role: 'status' });
  let shown = PAGE;
  const select = h('select', { onchange: () => { shown = PAGE; draw(); } },
    h('option', { value: '' }, 'All sectors'), sectors.map((name) => h('option', { value: name }, name)));
  const more = h('button', { type: 'button', className: 'plain', onclick: () => { shown += PAGE; draw(); } }, 'Show 50 more');
  function draw() {
    const chosen = companies.filter((c) => !select.value || c.sector === select.value);
    const visible = chosen.slice(0, shown);
    count.textContent = `${visible.length.toLocaleString('en-US')} of ${chosen.length.toLocaleString('en-US')} companies, largest revenue first.`;
    list.replaceChildren(sheet('Companies', ['Company', 'Ticker', 'Sector', 'Year ended', 'Revenue', 'Net income', 'Net margin'],
      visible.map((c) => [h('a', { href: companyUrl(c.ticker) }, c.name), c.ticker, c.sector, day(c.yearEnd),
        c.revenue == null ? NONE : money(c.revenue), c.netIncome == null ? NONE : money(c.netIncome),
        c.netMargin == null ? NONE : percent(c.netMargin)]), 3));
    more.hidden = visible.length === chosen.length;
  }
  target.append(h('div', { className: 'controls' }, h('label', {}, 'Sector', select)), count, list, more);
  draw();
});
