import { allCompanies, companyUrl, day, h, load, NONE, page, searchBox, sheet, show, tick } from './common.js';
import { lineChart, yearTicks } from './chart.js';

const LIMIT = 4;
const METRICS = ['revenue', 'netIncome', 'netMargin', 'operatingMargin', 'returnOnCapital', 'returnOnCapital3', 'returnBeforeGoodwill', 'reinvested', 'returnOnEquity', 'epsDiluted', 'operatingCashFlow',
  'freeCashFlow', 'capex', 'research', 'totalDebt', 'netDebt', 'interestCover', 'rateOnDebt', 'debtToEbitda', 'investedCapital', 'assets', 'liabilities', 'equity'];

page(async () => {
  const companies = await allCompanies();
  const query = new URLSearchParams(location.search);
  const known = (ticker) => companies.some((c) => c.ticker === ticker);
  // Each company keeps its colour slot until it is removed.
  const slots = Array(LIMIT).fill(null);
  const asked = [...new Set((query.get('tickers') ?? 'AAPL,GOOGL').toUpperCase().split(','))].filter(known).slice(0, LIMIT);
  asked.forEach((ticker, i) => { slots[i] = ticker; });
  let metric = METRICS.includes(query.get('metric')) ? query.get('metric') : 'revenue';

  const status = h('p', { className: 'sub', role: 'status' });
  const add = async (company) => {
    if (slots.includes(company.ticker)) status.textContent = `${company.name} is already here.`;
    else if (!slots.includes(null)) status.textContent = `You can compare ${LIMIT} at once. Remove one to add ${company.name}.`;
    else { slots[slots.indexOf(null)] = company.ticker; status.textContent = ''; await draw(); }
  };
  document.getElementById('picker').append(searchBox({ id: 'add', label: 'Add a company to compare', placeholder: 'Add a company', onPick: add }));
  const target = document.getElementById('comparison');
  target.before(status);

  async function draw() {
    const chosen = slots.flatMap((ticker, i) => (ticker ? [{ ticker, color: `var(--series-${i + 1})` }] : []));
    history.replaceState(null, '', `?${new URLSearchParams({ tickers: chosen.map((c) => c.ticker).join(','), metric })}`);
    await Promise.all(chosen.map(async (c) => { c.data = await load(`companies/${encodeURIComponent(c.ticker)}.json`); }));
    document.getElementById('chosen').replaceChildren(...chosen.map((c) => h('li', {},
      h('span', { className: 'key', style: `background:${c.color}` }), h('a', { href: companyUrl(c.ticker) }, c.data.name),
      h('button', { type: 'button', 'aria-label': `Remove ${c.data.name}`, onclick: () => { slots[slots.indexOf(c.ticker)] = null; status.textContent = ''; draw(); } }, '\u00d7'))));
    if (!chosen.length) {
      target.replaceChildren(h('p', { className: 'lead' }, 'Add a company above to start.'));
      return;
    }
    const unitOf = (id) => chosen.map((c) => c.data.metrics[id]).find(Boolean);
    const has = (id) => chosen.some((c) => c.data.annual.values[id]?.some(Boolean));
    const available = METRICS.filter(has);
    if (!available.includes(metric)) metric = available[0];
    const { label, unit } = unitOf(metric);
    const select = h('select', { onchange: () => { metric = select.value; draw(); } },
      available.map((id) => h('option', { value: id, selected: id === metric }, unitOf(id).label)));

    const lines = chosen.map((c) => ({ name: c.data.name, color: c.color, points: c.data.annual.periods.map((p, i) =>
      [Date.parse(p.end), c.data.annual.values[metric]?.[i]?.v ?? null]) })).filter((l) => l.points.some(([, y]) => y != null));
    const silent = chosen.filter((c) => !c.data.annual.values[metric]?.some(Boolean)).map((c) => c.data.name);
    const ends = lines.flatMap((l) => l.points.map(([x]) => x));
    const latest = (c, id) => {
      const point = c.data.annual.values[id]?.at(-1);
      return point ? show(point.v, c.data.metrics[id].unit) : NONE;
    };
    const cautions = [
      'Each point sits at the end of a company\u2019s own fiscal year, so years that share a label can cover different months.',
      ...chosen.flatMap((c) => c.data.notes.map((text) => `${c.data.name}: ${text}`)),
    ];
    target.replaceChildren(
      h('section', { 'aria-labelledby': 'over-time' }, h('h2', { id: 'over-time' }, 'Over time'),
        h('div', { className: 'controls' }, h('label', {}, 'Show', select)),
        lineChart({ label: `${label} by fiscal year`, series: lines, zero: true, dots: true, height: 340,
          format: (v) => show(v, unit), tickFormat: (v) => tick(v, unit), within: 183 * 864e5,
          xLabel: (x) => day(new Date(x).toISOString().slice(0, 10)), xTicks: yearTicks(Math.min(...ends), Math.max(...ends)) }),
        silent.length ? h('p', { className: 'sub' }, `Not available for ${silent.join(' and ')}.`) : '',
        h('details', {}, h('summary', {}, 'Show as a table'), sheet(`${label} by fiscal year`, ['Company', ...Array.from({ length: 10 }, (_, i) => (i ? `${i} earlier` : 'Latest year'))],
          chosen.map((c) => [c.data.name, ...c.data.annual.periods.map((p, i) => {
            const point = c.data.annual.values[metric]?.[i];
            return point ? [show(point.v, unit), h('small', { style: 'display:block;color:var(--ink-2)' }, p.label)] : NONE;
          }).reverse()])))),
      h('section', { 'aria-labelledby': 'side' }, h('h2', { id: 'side' }, 'Latest fiscal year'),
        sheet('Latest fiscal year, side by side', ['', ...chosen.map((c) => [c.data.name, h('small', {}, `Year ended ${day(c.data.annual.periods.at(-1).end)}`)])],
          available.map((id) => [unitOf(id).label, ...chosen.map((c) => latest(c, id))]))),
      h('section', { 'aria-labelledby': 'care' }, h('h2', { id: 'care' }, 'Before you compare'),
        h('ul', { className: 'notes' }, cautions.map((text) => h('li', {}, text)))));
  }
  await draw();
});
