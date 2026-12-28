// Shared by every page: data loading, number formats, header, search and footer.

/** Build an element. Text always goes in as text, never as HTML. */
export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value == null || value === false) continue;
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (key === 'style') node.style.cssText = value;
    else node.setAttribute(key === 'className' ? 'class' : key, value === true ? '' : value);
  }
  node.append(...children.flat().filter((c) => c != null && c !== false));
  return node;
}

export async function load(path) {
  const response = await fetch(`data/${path}`);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response.json();
}

const MINUS = '\u2212';
const sign = (value, text) => (value < 0 ? MINUS : '') + text;
export const NONE = '\u2013';

export function money(value, digits = 1) {
  const size = Math.abs(value);
  for (const [limit, unit] of [[1e12, 'T'], [1e9, 'B'], [1e6, 'M'], [1e3, 'K']]) {
    if (size >= limit) return sign(value, `$${(size / limit).toFixed(size / limit >= 1000 ? 0 : digits === 1 && unit === 'T' ? 2 : digits)}${unit}`);
  }
  return sign(value, `$${size.toFixed(0)}`);
}
export const percent = (value, digits = 1) => sign(value, `${Math.abs(value).toFixed(digits)}%`);
/** For chart axes: decimals only where a tick needs them, so $1.5B is not shown as $2B. */
export const tick = (value, unit) => (unit === 'USD' ? money(value) : unit === 'percent' ? percent(value) : show(value, unit)).replace(/\.0+(?=[KMBT%]$)/, '');

/** Format a value by the unit the pipeline gives it. */
export function show(value, unit, exact = false) {
  if (value == null) return NONE;
  if (unit === 'percent') return percent(value, exact ? 2 : 1);
  if (unit === 'times') return sign(value, `${Math.abs(value).toFixed(1)}\u00d7`);
  if (unit === 'USD/shares') return sign(value, `$${Math.abs(value).toFixed(2)}`);
  if (unit === 'shares') {
    return exact ? Math.round(value).toLocaleString('en-US') : value >= 1e9 ? `${(value / 1e9).toFixed(2)}B` : `${(value / 1e6).toFixed(1)}M`;
  }
  return exact ? sign(value, `$${Math.abs(value).toLocaleString('en-US', { maximumFractionDigits: 0 })}`) : money(value);
}

const DATE = { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' };
export const day = (iso) => new Date(`${iso}T00:00Z`).toLocaleDateString('en-US', DATE);
export const month = (iso) => new Date(`${iso.slice(0, 7)}-01T00:00Z`)
  .toLocaleDateString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' });

export const companyUrl = (ticker) => `company.html?ticker=${encodeURIComponent(ticker)}`;

/** A table in the ledger style. Rows are [label, ...cells]. `words` counts leading text columns. */
export function sheet(caption, head, rows, words = 1) {
  return h('div', { className: 'sheet', tabindex: 0, role: 'region', 'aria-label': caption },
    h('table', {},
      h('thead', {}, h('tr', {}, head.map((cell, i) => h('th', { scope: 'col', className: i < words ? 'text' : null }, cell)))),
      h('tbody', {}, rows.map(([label, ...cells]) => h('tr', {}, h('th', { scope: 'row' }, label),
        cells.map((cell, i) => h('td', { className: i + 1 < words ? 'text' : cell === NONE ? 'empty' : null }, cell)))))));
}

let companies;
/** Every company, largest revenue first. `also` lists its other share classes, such as GOOG. */
export const allCompanies = () => (companies ??= load('search.json')
  .then((rows) => rows.map(([ticker, name, ...also]) => ({ ticker, name, also }))));

/** Search box with suggestions. Matches ticker first, then any word in the name. Ties go to the larger company. */
export function searchBox({ id, label, placeholder, onPick }) {
  let options = [], active = 0;
  const list = h('ul', { id: `${id}-list`, role: 'listbox', 'aria-label': 'Matching companies', hidden: true });
  const input = h('input', {
    id, type: 'search', role: 'combobox', 'aria-label': label, placeholder, autocomplete: 'off',
    'aria-expanded': 'false', 'aria-controls': `${id}-list`, 'aria-autocomplete': 'list', spellcheck: 'false',
  });
  const close = () => { list.hidden = true; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); };
  const pick = (company) => { input.value = ''; close(); onPick(company); };
  const mark = () => {
    [...list.children].forEach((item, i) => item.setAttribute('aria-selected', String(i === active)));
    if (options.length) {
      input.setAttribute('aria-activedescendant', `${id}-${active}`);
      list.children[active].scrollIntoView({ block: 'nearest' });
    }
  };
  const update = async () => {
    const text = input.value.trim().toUpperCase();
    if (!text) { options = []; return close(); }
    const plain = (s) => s.toUpperCase().replace(/[.\-\s]/g, '');
    const found = (await allCompanies()).map((c) => {
      const tickers = [c.ticker, ...c.also].map(plain), query = plain(text);
      const rank = query && tickers.includes(query) ? 0 : query && tickers[0].startsWith(query) ? 1
        : c.name.toUpperCase().split(/\W+/).some((word) => word.startsWith(text)) ? 2
          : c.name.toUpperCase().includes(text) ? 3 : 9;
      return [rank, c];
    }).filter(([rank]) => rank < 9).sort((a, b) => a[0] - b[0]);
    options = found.map(([, c]) => c).slice(0, 8);
    active = 0;
    list.replaceChildren(...(options.length
      ? options.map((c, i) => h('li', { id: `${id}-${i}`, role: 'option', onmousedown: (e) => { e.preventDefault(); pick(c); } },
        h('b', {}, c.ticker), c.name))
      : [h('li', { className: 'none' }, 'No match. This site covers US-listed companies that file annual reports on Form 10-K, above a minimum size.')]));
    list.hidden = false;
    input.setAttribute('aria-expanded', 'true');
    mark();
  };
  input.addEventListener('input', update);
  input.addEventListener('focus', update);
  input.addEventListener('blur', close);
  input.addEventListener('keydown', async (event) => {
    if (event.key === 'Enter') { await update(); if (options[active]) pick(options[active]); }
    else if (event.key === 'Escape') close();
    else if ((event.key === 'ArrowDown' || event.key === 'ArrowUp') && options.length) {
      event.preventDefault();
      active = (active + (event.key === 'ArrowDown' ? 1 : -1) + options.length) % options.length;
      mark();
    }
  });
  return h('div', { className: 'search' }, input, list);
}

const goTo = (company) => { location.href = companyUrl(company.ticker); };
export const companySearch = (id) => searchBox({ id, label: 'Find a company', placeholder: 'Company name or ticker', onPick: goTo });

function header() {
  const here = location.pathname.split('/').pop() || 'index.html';
  const link = (href, text) => h('a', { href, 'aria-current': here === href ? 'page' : null }, text);
  document.getElementById('site-header').append(
    h('a', { className: 'brand', href: 'index.html' }, 'As Filed'),
    h('nav', { 'aria-label': 'Main' }, link('index.html', 'Home'), link('compare.html', 'Compare'), link('economy.html', 'Economy')),
    here === 'index.html' ? '' : h('div', { id: 'header-search' }, companySearch('find')));
}

async function footer() {
  const a = (href, text) => h('a', { href }, text);
  const target = document.getElementById('site-footer');
  target.append(
    h('p', {}, 'Company figures: ', a('https://www.sec.gov/search-filings', 'US Securities and Exchange Commission'),
      ' filings. Treasury yields: ', a('https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve', 'US Department of the Treasury'),
      '. National debt: ', a('https://fiscaldata.treasury.gov/datasets/debt-to-the-penny/', 'Fiscal Data, US Treasury'),
      '. Consumer prices: ', a('https://www.bls.gov/cpi/', 'US Bureau of Labor Statistics'),
      '. Price charts: ', a('https://www.tradingview.com/', 'TradingView'), '.'),
    h('p', {}, 'BLS.gov cannot vouch for the data or analyses derived from these data after the data have been retrieved from BLS.gov.'),
    h('p', {}, 'This site is independent. None of these organisations endorses it. Ratios, fourth quarters and inflation rates are calculated here from the published figures. Check the filing before relying on a number. Nothing here is investment advice.'));
  try {
    const { built } = await load('build.json');
    target.append(h('p', {}, `Data last updated ${day(built.slice(0, 10))}.`));
    const age = (Date.now() - new Date(built)) / 864e5;
    if (age > 4) {
      document.getElementById('main').prepend(h('p', { className: 'notice', role: 'status' },
        `These figures were last updated ${Math.floor(age)} days ago. Newer filings may be missing.`));
    }
  } catch { /* the date is a courtesy; the page works without it */ }
}

/** Run a page, and explain rather than go blank if its data is unavailable. */
export async function page(run) {
  header();
  footer();
  try {
    await run();
  } catch (error) {
    console.error(error);
    document.getElementById('main').append(
      h('p', { className: 'notice', role: 'alert' }, 'Some figures did not load. Reload the page to try again.'));
  }
}
