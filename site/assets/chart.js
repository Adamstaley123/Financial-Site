// Small SVG charts for our own data: lines over time (or any number line) and bars.
import { h } from './common.js';

const NS = 'http://www.w3.org/2000/svg';
const s = (tag, attributes = {}, ...children) => {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  node.append(...children);
  return node;
};

function ticks(low, high, count = 5) {
  const raw = (high - low) / count || 1;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((m) => m >= raw);
  const result = [];
  for (let v = Math.floor(low / step) * step; v < high + step * 0.999; v += step) result.push(+v.toPrecision(12));
  return result;
}

/** Redraw on resize. `draw(width)` returns { svg, tip handlers already attached }. */
function responsive(box, draw) {
  let last = 0;
  new ResizeObserver(([entry]) => {
    const width = Math.round(entry.contentRect.width);
    if (width && width !== last) { last = width; draw(width); }
  }).observe(box);
}

function placeTip(tip, x, width) {
  tip.hidden = false;
  const room = tip.offsetWidth + 14;
  tip.style.left = `${x + room < width ? x + 14 : Math.max(0, x - room)}px`;
  tip.style.top = '4px';
}

/**
 * series: [{ name, color, points: [[x, y | null], ...] }], where a null y leaves a gap.
 * xTicks(width) returns [[x, text], ...]. `within` lets the tooltip show each line's closest
 * point up to that distance away, with its own date, for lines that do not share x values.
 */
export function lineChart({ label, series, format, tickFormat = format, xLabel, xTicks, height = 300, zero = false, dots = false, within = 0 }) {
  const box = h('div', { className: 'chart', tabindex: 0, role: 'group', 'aria-label': `${label}. Use the left and right arrow keys to read values.` });
  const tip = h('div', { className: 'tip', hidden: true, role: 'status' });
  const xs = [...new Set(series.flatMap((line) => line.points.map(([x]) => x)))].sort((a, b) => a - b);
  const values = series.flatMap((line) => line.points.map(([, y]) => y)).filter((y) => y != null);
  const scale = ticks(Math.min(...values, ...(zero ? [0] : [])), Math.max(...values, ...(zero ? [0] : [])));
  const [low, high] = [scale[0], scale.at(-1)];
  const [x0, x1] = [xs[0], xs.at(-1)];
  const maps = series.map((line) => new Map(line.points));

  responsive(box, (width) => {
    const left = 58, right = 14, top = 10, bottom = 26;
    const X = (x) => left + (x1 === x0 ? 0.5 : (x - x0) / (x1 - x0)) * (width - left - right);
    const Y = (y) => top + (1 - (y - low) / (high - low)) * (height - top - bottom);
    const svg = s('svg', { viewBox: `0 0 ${width} ${height}`, height, 'aria-hidden': 'true' });
    for (const tick of scale) {
      svg.append(s('line', { x1: left, x2: width - right, y1: Y(tick), y2: Y(tick), class: tick === 0 && low < 0 ? 'axis' : 'grid' }),
        s('text', { x: left - 8, y: Y(tick) + 4, 'text-anchor': 'end' }, tickFormat(tick)));
    }
    for (const [x, text] of xTicks(width)) {
      const at = X(x);
      svg.append(s('text', { x: at, y: height - 6, 'text-anchor': at > width - 40 ? 'end' : at < left + 10 ? 'start' : 'middle' }, text));
    }
    for (const line of series) {
      let path = '', pen = false;
      for (const [x, y] of line.points) {
        if (y == null) { pen = false; continue; }
        path += `${pen ? 'L' : 'M'}${X(x).toFixed(1)} ${Y(y).toFixed(1)}`;
        pen = true;
      }
      const stroke = `stroke:${line.color}`;
      svg.append(s('path', { d: path, fill: 'none', style: stroke, 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
      const known = line.points.filter(([, y]) => y != null);
      for (const [x, y] of dots ? known : known.slice(-1)) {
        svg.append(s('circle', { cx: X(x), cy: Y(y), r: 4, style: `fill:${line.color};stroke:var(--page)`, 'stroke-width': 2 }));
      }
    }
    const cross = s('line', { y1: top, y2: height - bottom, class: 'cross', visibility: 'hidden' });
    svg.append(cross);
    let at = xs.length - 1;
    const reveal = (index) => {
      at = Math.max(0, Math.min(xs.length - 1, index));
      const x = X(xs[at]);
      cross.setAttribute('x1', x); cross.setAttribute('x2', x); cross.setAttribute('visibility', 'visible');
      tip.replaceChildren(within ? '' : h('div', { className: 'when' }, xLabel(xs[at])), ...series.flatMap((line, i) => {
        const own = within ? line.points.map(([p]) => p).reduce((a, b) => (Math.abs(b - xs[at]) < Math.abs(a - xs[at]) ? b : a)) : xs[at];
        if (!maps[i].has(own) || Math.abs(own - xs[at]) > within) return [];
        const y = maps[i].get(own);
        return h('div', {}, h('span', { className: 'key', style: `background:${line.color}` }),
          h('b', {}, y == null ? 'Not available' : format(y)), line.name, within ? h('span', { className: 'when' }, xLabel(own)) : null);
      }));
      placeTip(tip, x, width);
    };
    const hide = () => { tip.hidden = true; cross.setAttribute('visibility', 'hidden'); };
    svg.addEventListener('pointermove', (event) => {
      const wanted = x0 + ((event.clientX - svg.getBoundingClientRect().left - left) / (width - left - right)) * (x1 - x0);
      let a = 0, b = xs.length - 1;
      while (b - a > 1) { const m = (a + b) >> 1; if (xs[m] < wanted) a = m; else b = m; }
      reveal(wanted - xs[a] < xs[b] - wanted ? a : b);
    });
    svg.addEventListener('pointerleave', hide);
    box.onfocus = () => { if (box.matches(':focus-visible')) reveal(at); };
    box.onblur = hide;
    box.onkeydown = (event) => {
      const move = { ArrowLeft: -1, ArrowRight: 1, Home: -Infinity, End: Infinity }[event.key];
      if (move) { event.preventDefault(); reveal(at + move); }
    };
    box.replaceChildren(svg, tip);
  });

  if (series.length < 2) return box;
  return h('div', {}, h('div', { className: 'legend' }, series.map((line) =>
    h('span', {}, h('span', { className: 'key', style: `background:${line.color}` }), line.name))), box);
}

/** One series of bars. bars: [{ label, value | null, note }] */
export function barChart({ label, bars, format, tickFormat = format, height = 280 }) {
  const box = h('div', { className: 'chart', tabindex: 0, role: 'group', 'aria-label': `${label}. Use the left and right arrow keys to read values.` });
  const tip = h('div', { className: 'tip', hidden: true, role: 'status' });
  const known = bars.map((bar) => bar.value).filter((v) => v != null);
  if (!known.length) return h('p', { className: 'sub' }, 'The company does not report this item.');
  const scale = ticks(Math.min(0, ...known), Math.max(0, ...known));
  const [low, high] = [scale[0], scale.at(-1)];

  responsive(box, (width) => {
    const left = 58, right = 4, top = 22, bottom = 26;
    const slot = (width - left - right) / bars.length;
    const thick = Math.min(24, slot * 0.62);
    const Y = (y) => top + (1 - (y - low) / (high - low)) * (height - top - bottom);
    const svg = s('svg', { viewBox: `0 0 ${width} ${height}`, height, 'aria-hidden': 'true' });
    for (const tick of scale) {
      svg.append(s('line', { x1: left, x2: width - right, y1: Y(tick), y2: Y(tick), class: tick === 0 ? 'axis' : 'grid' }),
        s('text', { x: left - 8, y: Y(tick) + 4, 'text-anchor': 'end' }, tickFormat(tick)));
    }
    const every = Math.ceil(64 / slot);
    const marks = bars.map((bar, i) => {
      const middle = left + slot * (i + 0.5);
      if ((bars.length - 1 - i) % every === 0) {
        svg.append(s('text', { x: middle, y: height - 6, 'text-anchor': 'middle' }, bar.label));
      }
      if (bar.value == null) return null;
      const base = Y(0), end = Y(bar.value), up = bar.value >= 0;
      const r = Math.min(4, Math.abs(base - end), thick / 2), d = up ? 1 : -1, x = middle - thick / 2;
      const mark = s('path', {
        d: `M${x} ${base}V${end + r * d}Q${x} ${end} ${x + r} ${end}H${x + thick - r}Q${x + thick} ${end} ${x + thick} ${end + r * d}V${base}Z`,
        style: 'fill:var(--single)',
      });
      svg.append(mark);
      if (i === bars.length - 1) {
        svg.append(s('text', { x: middle, y: up ? end - 7 : end + 15, 'text-anchor': 'middle', class: 'direct' }, format(bar.value)));
      }
      return mark;
    });
    let at = bars.length - 1;
    const hide = () => { tip.hidden = true; marks.forEach((mark) => mark?.setAttribute('opacity', 1)); };
    const reveal = (index) => {
      at = Math.max(0, Math.min(bars.length - 1, index));
      const bar = bars[at];
      marks.forEach((mark, i) => mark?.setAttribute('opacity', i === at ? 1 : 0.45));
      tip.replaceChildren(h('div', { className: 'when' }, bar.note ?? bar.label),
        h('div', {}, h('b', {}, bar.value == null ? 'Not available' : format(bar.value))));
      placeTip(tip, left + slot * (at + 0.5), width);
    };
    svg.addEventListener('pointermove', (event) => {
      reveal(Math.floor((event.clientX - svg.getBoundingClientRect().left - left) / slot));
    });
    svg.addEventListener('pointerleave', hide);
    box.onfocus = () => { if (box.matches(':focus-visible')) reveal(at); };
    box.onblur = hide;
    box.onkeydown = (event) => {
      const move = { ArrowLeft: -1, ArrowRight: 1, Home: -Infinity, End: Infinity }[event.key];
      if (move) { event.preventDefault(); reveal(at + move); }
    };
    box.replaceChildren(svg, tip);
  });
  return box;
}

/** Tick marks at the start of years, thinned to fit. */
export const yearTicks = (from, to) => (width) => {
  const first = new Date(from).getUTCFullYear() + 1, last = new Date(to).getUTCFullYear();
  const step = Math.ceil((last - first + 1) / Math.max(2, Math.floor(width / 70))) || 1;
  const result = [];
  for (let year = last; year >= first; year -= step) result.push([Date.UTC(year, 0, 1), String(year)]);
  return result;
};
