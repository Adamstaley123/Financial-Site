import { allCompanies, companySearch, companyUrl, day, h, load, money, month, NONE, page, percent, sheet } from './common.js';
import { mountPriceChart } from './price-chart.js';

page(async () => {
  document.getElementById('search').append(companySearch('home-search'));
  // TradingView lists NYSE Arca funds under AMEX.
  mountPriceChart(document.getElementById('spy'), { tradingview: 'AMEX:SPY' });

  const [economy, companies] = await Promise.all([load('economy.json'), allCompanies()]);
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

  document.getElementById('companies').append(sheet('Companies', ['Company', 'Ticker', 'Sector', 'Year ended', 'Revenue', 'Net income', 'Net margin'],
    companies.map((c) => [h('a', { href: companyUrl(c.ticker) }, c.name), c.ticker, c.sector, c.year ? day(c.year.end) : NONE,
      c.revenue == null ? NONE : money(c.revenue), c.netIncome == null ? NONE : money(c.netIncome),
      c.netMargin == null ? NONE : percent(c.netMargin)]), 3));
});
