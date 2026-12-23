// Helpers de DOM. Todo texto se inserta como nodo de texto (nunca se asigna HTML con datos).

const SVG_NS = 'http://www.w3.org/2000/svg';

function aplicarProps(nodo, props, esSvg) {
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'on') {
      for (const [ev, fn] of Object.entries(v)) nodo.addEventListener(ev, fn);
    } else if (k === 'class') {
      nodo.setAttribute('class', Array.isArray(v) ? v.filter(Boolean).join(' ') : v);
    } else if (k === 'text') {
      nodo.textContent = String(v);
    } else if (k === 'dataset') {
      Object.assign(nodo.dataset, v);
    } else if (!esSvg && (k === 'value' || k === 'checked' || k === 'selected' || k === 'disabled' || k === 'hidden' || k === 'required')) {
      nodo[k] = v;
    } else if (k === 'style' && typeof v === 'object') {
      Object.assign(nodo.style, v);
    } else if (/^on/i.test(k) || k === 'srcdoc') {
      continue; // nunca manejadores ni HTML como texto
    } else if (ATRIBUTOS_URL.has(k.toLowerCase())) {
      if (urlSegura(v)) nodo.setAttribute(k, String(v));
    } else {
      nodo.setAttribute(k, v === true ? '' : String(v));
    }
  }
}

const ATRIBUTOS_URL = new Set(['href', 'src', 'action', 'formaction', 'xlink:href']);

/** Solo http(s), mailto, tel, rutas relativas y anclas (#). Bloquea javascript:, data:, etc. */
export function urlSegura(v) {
  const s = String(v).trim();
  if (s.startsWith('#') || s.startsWith('/') || s.startsWith('./') || s.startsWith('../')) return true;
  const m = /^([a-z][a-z0-9+.-]*):/i.exec(s);
  if (!m) return !/[:\\]/.test(s.split(/[?#]/)[0]);
  return ['http', 'https', 'mailto', 'tel'].includes(m[1].toLowerCase());
}

function agregarHijos(nodo, hijos) {
  for (const h of hijos.flat(Infinity)) {
    if (h === null || h === undefined || h === false) continue;
    nodo.append(h instanceof Node ? h : document.createTextNode(String(h)));
  }
}

/** Crea un elemento HTML. Los hijos de texto se insertan escapados (nodos de texto). */
export function el(tag, props = {}, ...hijos) {
  const nodo = document.createElement(tag);
  aplicarProps(nodo, props, false);
  agregarHijos(nodo, hijos);
  return nodo;
}

/** Crea un elemento SVG. */
export function svg(tag, props = {}, ...hijos) {
  const nodo = document.createElementNS(SVG_NS, tag);
  aplicarProps(nodo, props, true);
  agregarHijos(nodo, hijos);
  return nodo;
}

export function vaciar(nodo) {
  while (nodo.firstChild) nodo.removeChild(nodo.firstChild);
  return nodo;
}

export function montar(nodo, ...hijos) {
  vaciar(nodo);
  agregarHijos(nodo, hijos);
  return nodo;
}

// ---------- Formatos (convenciones de CLAUDE.md) ----------
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const MESES_LARGOS = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
const DIAS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado'];

export const mesCorto = (m) => MESES[m - 1];
export const mesLargo = (m) => MESES_LARGOS[m - 1];

/** Convierte 'AAAA-MM-DD' o Date a Date local sin corrimiento de zona. */
export function aFecha(f) {
  if (!f) return null;
  if (f instanceof Date) return f;
  const s = String(f);
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) {
    const [a, m, d] = s.split('-').map(Number);
    return new Date(a, m - 1, d);
  }
  return new Date(s);
}

/** "16 dic" (o "16 dic 2025" si es de otro año). */
export function fecha(f, conAnio = false) {
  const d = aFecha(f);
  if (!d || isNaN(d)) return '—';
  const base = `${d.getDate()} ${MESES[d.getMonth()]}`;
  return conAnio || d.getFullYear() !== new Date().getFullYear() ? `${base} ${d.getFullYear()}` : base;
}

export function fechaLarga(f = new Date()) {
  const d = aFecha(f);
  return `${DIAS[d.getDay()]} ${d.getDate()} ${MESES[d.getMonth()]}`;
}

/** 'AAAA-MM-DD' de hoy en hora local. */
export function hoyISO() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export function diasDesde(f) {
  const d = aFecha(f);
  if (!d) return null;
  const hoy = new Date(); hoy.setHours(0, 0, 0, 0);
  const x = new Date(d); x.setHours(0, 0, 0, 0);
  return Math.round((hoy - x) / 86400000);
}

export function diasTexto(n) {
  if (n === null || n === undefined) return '—';
  if (n <= 0) return 'hoy';
  return n === 1 ? '1 día' : `${n} días`;
}

const fmtEntero = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });
const fmt1 = new Intl.NumberFormat('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 });

/** Piezas: 7,240. */
export function num(n, decimales = 0) {
  if (n === null || n === undefined || n === '' || isNaN(n)) return '—';
  return decimales === 1 ? fmt1.format(Number(n)) : fmtEntero.format(Number(n));
}

/** Montos: $1,234 (negativos −$1,234). */
export function dinero(n) {
  if (n === null || n === undefined || isNaN(n)) return '—';
  const v = Math.round(Number(n));
  return (v < 0 ? '−$' : '$') + fmtEntero.format(Math.abs(v));
}

export function pct(n, decimales = 1) {
  if (n === null || n === undefined || isNaN(n)) return '—';
  return `${decimales === 0 ? fmtEntero.format(Number(n)) : fmt1.format(Number(n))}%`;
}

// ---------- Componentes ----------
export function chip(texto, color = 'gris') {
  return el('span', { class: `chip chip-${color}` }, texto);
}

export function vacio(texto = 'Sin datos') {
  return el('div', { class: 'vacio', role: 'status' }, texto);
}

export function cargando(texto = 'Cargando…') {
  return el('div', { class: 'cargando', role: 'status', 'aria-live': 'polite' }, texto);
}

export function mensajeError(texto) {
  return el('div', { class: 'error', role: 'alert' }, texto);
}

export function mensajeExito(texto) {
  return el('div', { class: 'exito', role: 'status' }, texto);
}

/** Traduce un error de Supabase a un texto para el usuario (sin detalles internos). */
export function textoError(err) {
  if (!err) return 'Ocurrió un error.';
  const m = String(err.message || err);
  // Las funciones SQL lanzan mensajes en español con el prefijo "CRM:"; esos se muestran tal cual.
  const i = m.indexOf('CRM:');
  if (i >= 0) return m.slice(i + 4).trim();
  if (/JWT|session|token/i.test(m)) return 'Tu sesión expiró. Vuelve a entrar.';
  if (/permission|row-level|policy/i.test(m)) return 'No tienes permiso para esta acción.';
  if (/Failed to fetch|NetworkError/i.test(m)) return 'Sin conexión. Revisa tu red e intenta de nuevo.';
  return 'Ocurrió un error. Intenta de nuevo.';
}

export function kpi(etiqueta, valor, nota, claseNota = '') {
  return el('div', { class: 'kpi' },
    el('span', { class: 'kpi-et' }, etiqueta),
    el('span', { class: 'kpi-v' }, valor),
    nota ? el('span', { class: `kpi-n ${claseNota}` }, nota) : null);
}

export function barraProgreso(valor, total, roja = false, fina = false) {
  const p = total > 0 ? Math.max(0, Math.min(100, (valor / total) * 100)) : 0;
  return el('div', {
    class: ['barra-prog', roja && 'roja', fina && 'fina'], role: 'progressbar',
    'aria-valuemin': 0, 'aria-valuemax': total, 'aria-valuenow': valor,
  }, el('div', { style: { width: `${p}%` } }));
}

/** Select con opciones [{valor, texto}] o strings. */
export function selector(props, opciones, valorActual) {
  const s = el('select', props);
  for (const o of opciones) {
    const op = typeof o === 'string' ? { valor: o, texto: o } : o;
    s.append(el('option', { value: op.valor, selected: String(op.valor) === String(valorActual ?? '') }, op.texto));
  }
  return s;
}

/** Tabla simple: columnas [{titulo, der, ancho}], filas = arrays de celdas (nodos o texto). */
export function tabla(columnas, filas, { minAncho, pie, compacta } = {}) {
  const t = el('table', { class: ['t', compacta && 'compacta'], style: minAncho ? { minWidth: `${minAncho}px` } : null },
    el('thead', {}, el('tr', {}, columnas.map((c) =>
      el('th', { scope: 'col', class: c.der ? 'der' : null, style: c.ancho ? { width: c.ancho } : null }, c.titulo)))),
    el('tbody', {}, filas));
  if (pie) t.append(el('tfoot', {}, pie));
  return t;
}

export function debounce(fn, ms = 300) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

export const ROL_TEXTO = {
  admin: 'Administrador',
  direccion: 'Dirección',
  comercial: 'Gerente Comercial',
  puente: 'Ejecutivo Centralizado TYCMORS',
  negociacion: 'Responsable de negociación',
  edn: 'EDN',
  coord_ca: 'Coordinador del Centro de Atención',
};

export const SUBSEG_CORTO = {
  'MACRO TRANSPORTISTAS': 'Macro',
  'GRANDES TRANSPORTISTAS': 'Grande',
  'MEDIANOS TRANSPORTISTAS': 'Mediano',
  'CUENTAS MEDIANAS O REGIONALES': 'Cuenta mediana o regional',
  'PEQUEÑOS TRANSPORTISTAS': 'Pequeño',
  'HOMBRES CAMION': 'Hombre camión',
};
export const subsegCorto = (s) => (s ? SUBSEG_CORTO[s] || s : '—');

export const ROLES_MARGEN = ['admin', 'direccion', 'comercial', 'puente'];

/** Envuelve un manejador async de clic: deshabilita el botón mientras corre (evita doble envío). */
export function unaVez(fn) {
  return async (ev) => {
    const b = ev?.currentTarget;
    if (b?.disabled) return;
    if (b) b.disabled = true;
    try { await fn(ev); } finally { if (b && b.isConnected) b.disabled = false; }
  };
}
