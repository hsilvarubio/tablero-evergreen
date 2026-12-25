// Gráficas del chat (C05-E5): barras, línea y cascada. Mismos trazos y colores que las del Tablero.
import { el, svg, num, dinero, pct } from './ui.js';

const COLORES = ['#1F5FAF', '#7A8699', '#C8102E', '#0F1B2D'];
const VERDE = '#17603A', ROJO = '#C8102E', TEXTO = '#5B6676';
// El dibujo se hace del ancho de la pantalla en vez de encogerse: así la letra conserva su tamaño.
const medidas = () => { const W = Math.min(760, Math.max(330, innerWidth - 60)); return { W, H: 280, x0: W > 400 ? 64 : 50, x1: W - 6, y0: 228, y1: 22 }; };

/** Valor según su formato: dinero, entero, decimal, porcentaje o texto. */
export function valorFmt(v, formato) {
  if (v === null || v === undefined || v === '') return '—';
  if (typeof v !== 'number') return String(v);
  if (formato === 'dinero') return dinero(v);
  if (formato === 'porcentaje') return pct(v);
  if (formato === 'decimal') return num(v, 1);
  return num(v);
}

/** Número corto para ejes y etiquetas: $1.2 M, 350 k. */
function corto(v, formato) {
  const a = Math.abs(v), s = v < 0 ? '−' : '', p = formato === 'dinero' ? '$' : '';
  if (formato === 'porcentaje') return pct(v, a < 10 && v % 1 ? 1 : 0);
  if (a >= 1e6) return `${s}${p}${num(a / 1e6, 1)} M`;
  if (a >= 1e4) return `${s}${p}${num(a / 1e3)} k`;
  return `${s}${p}${a < 10 && a % 1 ? num(a, 1) : num(a)}`;
}

/** Marcas redondas del eje que cubren [min, max] e incluyen el cero. */
function marcas(min, max) {
  const lo = Math.min(0, min), hi = Math.max(0, max), bruto = ((hi - lo) || 1) / 4;
  const pot = 10 ** Math.floor(Math.log10(bruto));
  const paso = [1, 2, 2.5, 5, 10].map((k) => k * pot).find((k) => k >= bruto);
  const v = [];
  for (let i = Math.floor(lo / paso); i <= Math.ceil(hi / paso); i++) v.push(i * paso);
  return v;
}

const recortar = (t, n) => (t.length > n ? `${t.slice(0, n - 1)}…` : t);

/** Etiqueta del eje en uno o dos renglones de hasta n letras. */
function renglones(t, n) {
  if (t.length <= n) return [t];
  const p = t.split(' ');
  let uno = p.shift();
  while (p.length && `${uno} ${p[0]}`.length <= n) uno += ` ${p.shift()}`;
  return p.length ? [recortar(uno, n), recortar(p.join(' '), n)] : [recortar(uno, n)];
}

export function graficaChat(g) {
  const G = medidas(), n = g.etiquetas.length;
  const paso = (G.x1 - G.x0) / n;
  const cx = (i) => G.x0 + paso * (i + 0.5);
  const cascada = g.tipo === 'cascada';

  // Cascada: el primero y el último son totales; los de en medio, cambios que se acumulan.
  let acum = 0;
  const tramos = !cascada ? [] : g.series[0].valores.map((v, i) => {
    const total = i === 0 || i === n - 1;
    const de = total ? 0 : acum;
    acum = total ? (v || 0) : acum + (v || 0);
    return { de, a: acum, v: v || 0, total };
  });
  const valores = cascada ? tramos.flatMap((t) => [t.de, t.a]) : g.series.flatMap((s) => s.valores.filter((v) => v !== null));
  const eje = marcas(Math.min(...valores, 0), Math.max(...valores, 0));
  const lo = eje[0], hi = eje.at(-1);
  const y = (v) => G.y0 - ((v - lo) / ((hi - lo) || 1)) * (G.y0 - G.y1);
  const rect = (x, w, a, b, color, titulo) => svg('rect', { x, width: w, y: Math.min(y(a), y(b)), height: Math.max(1, Math.abs(y(a) - y(b))), rx: 2, fill: color }, svg('title', {}, titulo));
  const rotulo = (x, v, t) => svg('text', { x, y: y(v) - 5 }, t);

  let cuerpo;
  if (cascada) {
    const w = paso * 0.62;
    cuerpo = tramos.map((t, i) => [
      rect(cx(i) - w / 2, w, t.de, t.a, t.total ? COLORES[0] : t.v >= 0 ? VERDE : ROJO, `${g.etiquetas[i]}: ${valorFmt(t.v, g.formato)}`),
      i < n - 1 ? svg('line', { x1: cx(i) + w / 2, x2: cx(i + 1) - w / 2, y1: y(t.a), y2: y(t.a), stroke: '#7A8699', 'stroke-dasharray': '3 3' }) : null,
      !t.total && paso < 44 ? null : rotulo(cx(i), Math.max(t.de, t.a), `${!t.total && t.v > 0 ? '+' : ''}${corto(t.v, g.formato)}`)]);
  } else if (g.tipo === 'linea') {
    cuerpo = g.series.map((s, k) => {
      const pts = s.valores.map((v, i) => (v === null ? null : [cx(i), y(v), v, i])).filter(Boolean);
      return [svg('polyline', { points: pts.map((p) => `${p[0]},${p[1]}`).join(' '), fill: 'none', stroke: COLORES[k % 4], 'stroke-width': 2.5 }),
        pts.map((p) => svg('circle', { cx: p[0], cy: p[1], r: 3.5, fill: COLORES[k % 4] }, svg('title', {}, `${s.nombre}, ${g.etiquetas[p[3]]}: ${valorFmt(p[2], g.formato)}`)))];
    });
  } else {
    const w = (paso * 0.7) / g.series.length;
    cuerpo = g.series.map((s, k) => s.valores.map((v, i) => (v === null ? null : [
      rect(cx(i) - paso * 0.35 + w * k, Math.max(1, w - 2), 0, v, COLORES[k % 4], `${s.nombre}, ${g.etiquetas[i]}: ${valorFmt(v, g.formato)}`),
      g.series.length === 1 && paso >= 44 ? rotulo(cx(i), Math.max(v, 0), corto(v, g.formato)) : null])));
  }

  const cada = Math.ceil(n / (G.W / 54)), largo = Math.max(4, Math.floor((paso * cada) / 7.4));  // 7.4 = ancho medio de una mayúscula
  const rotuloEje = (lineas, i, t) => {
    const medio = Math.max(...lineas.map((r) => r.length)) * 4.2;  // sin esto, la última etiqueta se sale del dibujo
    return svg('text', {}, lineas.map((r, k) => svg('tspan', { x: Math.min(cx(i), G.W - medio), y: G.y0 + 20 + 14 * k }, r)), svg('title', {}, t));
  };
  const resumen = g.series.map((s) => `${s.nombre}: ${s.valores.map((v, i) => `${g.etiquetas[i]} ${valorFmt(v, g.formato)}`).join(', ')}`).join('. ');
  return el('figure', { class: 'grafica chat-grafica' },
    el('figcaption', { class: 'fila entre' }, el('b', {}, g.titulo),
      g.series.length > 1 ? el('div', { class: 'leyenda' }, g.series.map((s, k) => el('span', {}, el('i', { style: { background: COLORES[k % 4] } }), s.nombre))) : null),
    svg('svg', { viewBox: `0 0 ${G.W} ${G.H}`, role: 'img', 'aria-label': `${g.titulo}. ${resumen}` },
      svg('g', { stroke: '#EEF1F5' }, eje.map((v) => svg('line', { x1: G.x0, x2: G.x1, y1: y(v), y2: y(v), stroke: v === 0 ? '#C9D0DB' : null }))),
      svg('g', { 'font-family': 'Inter', 'font-size': 11, fill: TEXTO, 'text-anchor': 'end' }, eje.map((v) => svg('text', { x: G.x0 - 6, y: y(v) + 4 }, corto(v, g.formato)))),
      svg('g', { 'font-family': 'Inter', 'font-size': 11, 'font-weight': 600, fill: '#0F1B2D', 'text-anchor': 'middle' }, cuerpo),
      svg('g', { 'font-family': 'Inter', 'font-size': 11, fill: TEXTO, 'text-anchor': 'middle' },
        g.etiquetas.map((t, i) => (i % cada ? null : rotuloEje(renglones(String(t), largo), i, t))))));
}
