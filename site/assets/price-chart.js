// The only file that knows which company supplies price charts.
//
// To switch supplier: add an entry to PROVIDERS, change ACTIVE, and have the pipeline write
// that supplier's symbols into each company's "chart" object (pipeline/symbols.py), best guess first.
// Prices are drawn by the supplier in the reader's browser. We never read or store them.

const PROVIDERS = {
  tradingview: {
    name: 'TradingView',
    script: 'https://widgets.tradingview-widget.com/w/en/tv-advanced-chart.js',
    link: (symbol) => `https://www.tradingview.com/symbols/${symbol.replace(':', '-')}/`,
    async mount(box, symbol, dark) {
      await import(this.script);
      // Their small charts have no price axis. This one does.
      const chart = document.createElement('tv-advanced-chart');
      for (const [name, value] of Object.entries({ symbol, interval: '1D', timezone: 'America/New_York', 'time-frame': '12M', 'chart-type': 'area', theme: dark ? 'dark' : 'light',
        'hide-top-toolbar': '', 'hide-volume': '', 'show-date-ranges': '', 'hide-snapshot-button': '' })) chart.setAttribute(name, value);
      // The widget draws its own TradingView logo and link. Their terms require both to stay.
      box.replaceChildren(chart);
    },
  },
};
const ACTIVE = 'tradingview';

/** Draw a price chart in `box`. `symbols` maps provider id to that provider's symbols, best guess first. */
export async function mountPriceChart(box, symbols) {
  const provider = PROVIDERS[ACTIVE];
  const [first, second] = symbols?.[ACTIVE] ?? [];
  let symbol = first;
  if (!symbol) {
    box.classList.remove('price-chart');
    box.textContent = 'No price chart is available for this company.';
    return;
  }
  const scheme = matchMedia('(prefers-color-scheme: dark)');
  const draw = () => provider.mount(box, symbol, scheme.matches);
  try {
    await draw();
    scheme.addEventListener('change', draw);
    if (second) {
      // The widget cannot tell the page that a symbol is wrong, so the reader has to.
      const swap = document.createElement('button');
      swap.type = 'button';
      swap.className = 'link';
      swap.textContent = 'Chart missing? Try the other New York exchange';
      swap.addEventListener('click', () => { symbol = symbol === first ? second : first; draw(); });
      box.after(swap);
    }
  } catch {
    const link = document.createElement('a');
    link.href = provider.link(symbol);
    link.textContent = `Open the chart on ${provider.name}`;
    box.classList.remove('price-chart');
    box.replaceChildren('The price chart did not load. It may be blocked by your browser or network. ', link);
  }
}
