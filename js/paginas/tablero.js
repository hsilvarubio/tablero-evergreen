// Tablero (C01-E8, D-16): pantalla de entrada; cada rol ve su versión.
import { sb } from '../supabase.js';
import {
  el, svg, montar, num, pct, fecha, fechaLarga, mesLargo, mesCorto, kpi, barraProgreso, chip, vacio,
  mensajeError, textoError, cargando, selector, tabla, subsegCorto,
} from '../ui.js';
import { salir } from '../app.js';
import { tareaEdn } from './agenda.js';

export async function render(cont, ctx) {
  if (ctx.perfil.rol === 'edn') return inicioEdn(cont, ctx);
  return tableroGeneral(cont, ctx);
}

// ------------------------------------------------------------------ EDN (celular)
/** El mes de la última venta cargada va incompleto si los datos no llegan a su último día. */
function esParcial(datosAl, m) {
  if (!datosAl) return false;
  const [a, mm, d] = datosAl.slice(0, 10).split('-').map(Number);
  return a === m.anio && mm === m.mes && d < new Date(a, mm, 0).getDate();
}

async function inicioEdn(cont, { perfil }) {
  const [t, ag] = await Promise.all([sb.rpc('tablero_edn'), sb.rpc('agenda_edn')]);
  if (t.error) throw t.error;
  if (ag.error) throw ag.error;
  const d = t.data;
  const hoy = new Date();
  const faltan = Math.max(0, d.cuota_mes - d.ganadas_mes);
  const habiles = diasHabilesRestantes(hoy);
  const nombre = perfil.nombre.split(' ')[0];
  const tareas = ag.data.filas || [];

  montar(cont,
    el('header', { class: 'movil-cab' },
      el('div', { class: 'movil-cab-fila' },
        el('div', { class: 'eyebrow' }, 'LLYASA · PLAN DE CHOQUE'),
        el('button', { type: 'button', class: 'btn-salir', on: { click: salir } }, 'Salir')),
      el('h1', {}, `Hola, ${nombre}`),
      el('div', { class: 'sub' }, `EDN ${d.zona_nombre || 'sin zona asignada'} · ${fechaLarga(hoy)}`)),
    el('div', { class: 'movil-cuerpo' },
      ag.data.zona_sin_asignar ? el('div', { class: 'aviso ambar' }, el('b', {}, 'Tu zona aún no está asignada. '),
        'Por ahora ves solo lo que tú registraste.') : null,
      el('section', { class: 'tarjeta movil-t', 'aria-labelledby': 'avance-t' },
        el('div', { class: 'fila entre' },
          el('h2', { id: 'avance-t' }, `Mi avance de ${mesLargo(hoy.getMonth() + 1)}`),
          el('span', { class: 'peq' }, `año: ${num(d.ganadas_anio)} de ${d.cuota_anio}`)),
        el('div', { class: 'fila entre', style: { fontSize: '13px' } }, el('span', {}, 'Cuentas nuevas (1ª compra)'),
          el('b', {}, `${num(d.ganadas_mes)} de ${d.cuota_mes}`)),
        barraProgreso(d.ganadas_mes, d.cuota_mes, true),
        faltan > 0 ? el('div', { class: 'peq ambar', style: { fontWeight: 600 } },
          `Te faltan ${faltan} en ${habiles} días hábiles` + (d.en_conexion?.length ? `: ${d.en_conexion[0]} ya está en Conexión CA.` : '.'))
          : el('div', { class: 'peq verde', style: { fontWeight: 600 } }, 'Cumpliste la cuota del mes.')),
      el('div', { class: 'rejilla-3' },
        mini('1er contacto sem.', d.primeros_contactos_semana),
        mini('Interacciones sem.', d.interacciones_semana),
        mini('Llantas ctas. nuevas', d.llantas_nuevas_mes)),
      el('div', { class: 'fila entre', style: { paddingTop: '4px' } }, el('h2', {}, 'Hoy te toca'), el('span', { class: 'peq' }, 'por prioridad')),
      tareas.length ? el('div', { class: 'col', style: { gap: '8px' } }, tareas.slice(0, 15).map((f, i) => tareaEdn(f, i + 1)))
        : vacio('No tienes pendientes. Registra una interacción para empezar.')));
}

function mini(et, v) {
  return el('div', { class: 'mini' }, el('div', { class: 'kpi-et' }, et), el('div', { class: 'kpi-v' }, num(v)));
}

function diasHabilesRestantes(hoy) {
  const fin = new Date(hoy.getFullYear(), hoy.getMonth() + 1, 0);
  let n = 0;
  for (let d = new Date(hoy); d <= fin; d.setDate(d.getDate() + 1)) if (d.getDay() !== 0 && d.getDay() !== 6) n++;
  return n;
}

// ------------------------------------------------------------------ Dirección, Comercial, Puente, Admin, Negociación, CA
const estadoFiltros = {};

async function tableroGeneral(cont, { perfil }) {
  const [per, fil] = await Promise.all([sb.rpc('periodo_datos'), sb.rpc('filtros_clientes')]);
  if (per.error) throw per.error;
  if (fil.error) throw fil.error;
  const periodo = per.data;
  const f = estadoFiltros;
  if (!f.periodo && periodo?.anio) f.periodo = `${periodo.anio}-${periodo.mes}`;

  const zonaEdn = (fil.data.zonas || []).map((z) => ({ valor: z.zona, texto: `EDN: ${z.edn || 'sin EDN'} · ${z.zona}` }));
  const filtros = el('div', { class: 'filtros' },
    selector({ 'aria-label': 'Periodo', class: 'auto', on: { change: (e) => { f.periodo = e.target.value; pintar(); } } },
      (periodo?.meses || []).map((m) => ({ valor: `${m.anio}-${m.mes}`, texto: `${mesCorto(m.mes)[0].toUpperCase()}${mesCorto(m.mes).slice(1)} ${m.anio}${esParcial(periodo.datos_al, m) ? ' (parcial)' : ''}` })), f.periodo),
    selector({ 'aria-label': 'Plaza', class: 'auto', on: { change: (e) => { f.plaza = e.target.value; pintar(); } } },
      [{ valor: '', texto: 'Plaza: todas' }, ...(fil.data.plazas || [])], f.plaza),
    selector({ 'aria-label': 'EDN', class: 'auto', on: { change: (e) => { f.zona = e.target.value; pintar(); } } },
      [{ valor: '', texto: 'EDN: todos' }, ...zonaEdn], f.zona),
    selector({ 'aria-label': 'Subsegmento (solo Proyecto Pilar 1)', class: 'auto', on: { change: (e) => { f.subsegmento = e.target.value; pintar(); } } },
      [{ valor: '', texto: 'Subsegmento (Pilar 1): todos' }, ...(fil.data.subsegmentos || []).slice(0, 4).map((s) => ({ valor: s.subsegmento, texto: s.corto }))], f.subsegmento));

  const titulo = el('div', {},
    el('h1', {}, 'Pilar 1 · Llanta de camión'),
    el('div', { class: 'sub' }, 'Meta: 9,000 llantas/mes desde julio 2027 preservando margen % · ',
      periodo?.datos_al ? `Datos al ${fecha(periodo.datos_al, true)} (facturación ERP)` : 'Sin ventas cargadas'));
  const zona = el('div', { class: 'col', style: { gap: '16px' } });
  montar(cont, el('div', { class: 'encabezado' }, titulo, filtros), zona);

  async function pintar() {
    montar(zona, cargando());
    const [anio, mes] = (f.periodo || '').split('-').map(Number);
    const modulo = perfil.rol === 'negociacion' ? kpisNegociacion() : perfil.rol === 'coord_ca' ? kpisCa() : Promise.resolve(null);
    const [{ data, error }, mod] = await Promise.all([
      sb.rpc('tablero_resumen', { p: { anio, mes, plaza: f.plaza || null, zona: f.zona || null, subsegmento: f.subsegmento || null } }),
      modulo]);
    if (error) { montar(zona, mensajeError(textoError(error))); return; }
    if (data.sin_datos) { montar(zona, vacio('Sin datos: aún no hay ventas cargadas.')); return; }
    montar(zona, mod, contenido(data, perfil));
  }
  await pintar();
}

async function kpisNegociacion() {
  const { data, error } = await sb.from('negociaciones').select('estatus, volumen_llantas, ultimo_movimiento');
  if (error) return mensajeError(textoError(error));
  const ab = data.filter((n) => ['cotizacion_enviada', 'en_negociacion'].includes(n.estatus));
  return el('div', { class: 'kpis' },
    kpi('Negociaciones abiertas', num(ab.length), 'cotización enviada o en negociación'),
    kpi('Llantas en negociación', num(ab.reduce((s, n) => s + (n.volumen_llantas || 0), 0)), 'potencial de corto plazo'));
}

async function kpisCa() {
  const { data, error } = await sb.from('expedientes').select('id').eq('etapa', 'conexion_ca').eq('ca_validacion', 'pendiente');
  if (error) return mensajeError(textoError(error));
  return el('div', { class: 'kpis' },
    el('a', { href: '#/entregas', class: 'kpi', style: { textDecoration: 'none', color: 'inherit' } },
      el('span', { class: 'kpi-et' }, 'Entregas por validar'), el('span', { class: 'kpi-v' }, num(data.length)),
      el('span', { class: 'kpi-n' }, 'ir a la bandeja')));
}

function variacion(act, ant) {
  if (!ant) return null;
  return ((act - ant) / ant) * 100;
}

function deltaClientes(k, a, nombreAnt) {
  return a.clientes !== undefined ? `${k.clientes - a.clientes >= 0 ? '+' : '−'}${num(Math.abs(k.clientes - a.clientes))} vs ${nombreAnt}` : null;
}

function kpiMargen(k, a, nombreAnt) {
  return kpi('Margen bruto', pct(k.margen_pct),
    a.margen_pct !== undefined && a.margen_pct !== null && k.margen_pct !== null
      ? `${k.margen_pct - a.margen_pct >= 0 ? '+' : '−'}${num(Math.abs(k.margen_pct - a.margen_pct), 1)} pts vs ${nombreAnt} · costo de facturación`
      : 'costo de facturación', a.margen_pct !== undefined && k.margen_pct < a.margen_pct ? 'rojo' : '');
}

// D-38: nivel 1 "Llanta Camión total" (contra la meta) y nivel 2 "Proyecto Pilar 1" (sin meta de 9,000).
function contenido(d, perfil) {
  const nombreAnt = `${mesCorto(d.ant_mes)} ${d.ant_anio}`;
  return el('div', { class: 'col', style: { gap: '24px' } },
    nivelTotal(d, nombreAnt),
    nivelPilar(d, nombreAnt),
    tablaEdn(d.edn, d.anio));
}

function nivelTotal(d, nombreAnt) {
  const t = d.total || {};
  const k = t.kpi || {};
  const a = t.anterior || {};
  const meta = t.meta_mes;
  const vMeta = meta ? ((k.llantas - meta) / meta) * 100 : null;
  return el('section', { class: 'col', style: { gap: '16px' }, 'aria-labelledby': 'tot-t' },
    el('div', {}, el('h2', { id: 'tot-t', class: 'seccion' }, 'Llanta Camión total'),
      el('div', { class: 'sub' }, 'Todos los segmentos (TYCMORS, cuentas nacionales, mayoreo…) contra la meta de 9,000 llantas/mes.')),
    el('div', { class: 'kpis' },
      kpi('Llantas vendidas', num(k.llantas),
        meta ? `meta ${num(meta)} · ${vMeta >= 0 ? '+' : '−'}${num(Math.abs(vMeta), 1)}%` : `sin meta para ${mesCorto(d.mes)} ${d.anio}`,
        meta ? (vMeta >= 0 ? 'verde' : 'rojo') : ''),
      kpi('Clientes con venta', num(k.clientes), deltaClientes(k, a, nombreAnt)),
      kpi(`Llantas en ${nombreAnt}`, num(a.llantas), (() => { const v = variacion(k.llantas, a.llantas); return v === null ? null : `${v >= 0 ? '+' : '−'}${num(Math.abs(v))}% este mes`; })()),
      d.margen_visible ? kpiMargen(k, a, nombreAnt) : null),
    el('div', { class: 'dos-col' },
      el('section', { class: 'tarjeta principal grafica', 'aria-labelledby': 'g-t' },
        el('div', { class: 'fila entre' }, el('h2', { id: 'g-t' }, `Llantas por mes contra la curva ${d.anio >= 2027 ? d.anio : 2027}`),
          el('div', { class: 'leyenda' }, el('span', {}, el('i'), 'Real'), el('span', {}, el('i', { class: 'meta' }), 'Meta'))),
        grafica(t.serie, true)),
      d.desglose_visible && t.segmentos ? tablaSegmentos(t.segmentos, d, k) : null));
}

function nivelPilar(d, nombreAnt) {
  const p = d.pilar || {};
  const k = p.kpi || {};
  const a = p.anterior || {};
  const lpc = k.clientes ? k.llantas / k.clientes : null;
  const lpcAnt = a.clientes ? a.llantas / a.clientes : null;
  return el('section', { class: 'col', style: { gap: '16px' }, 'aria-labelledby': 'pil-t' },
    el('div', {}, el('h2', { id: 'pil-t', class: 'seccion' }, 'Proyecto Pilar 1 · TYCMORS'),
      el('div', { class: 'sub' }, 'Macro, Grandes, Medianos y Cuentas medianas o regionales. Se sigue por su tendencia; no se compara contra la meta de 9,000.')),
    el('div', { class: 'kpis' },
      kpi('Llantas vendidas', num(k.llantas), (() => { const v = variacion(k.llantas, a.llantas); return v === null ? null : `${v >= 0 ? '+' : '−'}${num(Math.abs(v))}% vs ${nombreAnt}`; })()),
      kpi('Clientes con venta', num(k.clientes), deltaClientes(k, a, nombreAnt)),
      kpi('Llantas por cliente', lpc === null ? '—' : num(lpc, 1), lpcAnt === null ? null : `${num(lpcAnt, 1)} en ${nombreAnt}`),
      d.margen_visible ? kpiMargen(k, a, nombreAnt) : null,
      el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Cuentas nuevas ganadas'),
        el('span', { class: 'kpi-v' }, num(p.ganadas_acum), ' ', el('small', {}, `/ ${num(p.meta_ganadas_acum)}`)),
        el('span', { class: 'kpi-n' }, `meta acumulada a ${mesLargo(d.mes)}`))),
    el('div', { class: 'dos-col' },
      el('section', { class: 'tarjeta principal grafica', 'aria-labelledby': 'gp-t' },
        el('div', { class: 'fila entre' }, el('h2', { id: 'gp-t' }, 'Tendencia mensual del Proyecto Pilar 1'),
          el('div', { class: 'leyenda' }, el('span', {}, el('i'), 'Real'))),
        grafica(p.serie, false)),
      embudo(p.embudo || {})),
    tablaSubsegmentos({ ...d, subsegmentos: p.subsegmentos, kpi: k }));
}

function tablaSegmentos(filas, d, k) {
  const cols = [{ titulo: 'Segmento', ancho: '34%' }, { titulo: 'Clientes', der: true }, { titulo: 'Llantas', der: true },
    d.margen_visible ? { titulo: 'Margen %', der: true } : null, { titulo: `vs ${mesCorto(d.ant_mes)}`, der: true }].filter(Boolean);
  const cuerpo = filas.map((s) => {
    const v = variacion(s.llantas, s.llantas_ant);
    return el('tr', {},
      el('th', { scope: 'row' }, s.segmento),
      el('td', { class: 'der' }, num(s.clientes)), el('td', { class: 'der' }, num(s.llantas)),
      d.margen_visible ? el('td', { class: 'der' }, pct(s.margen_pct)) : null,
      el('td', { class: ['der', v > 0 && 'verde', v < 0 && 'rojo'] }, v === null ? '—' : `${v >= 0 ? '+' : '−'}${num(Math.abs(v))}%`));
  });
  const pie = el('tr', {}, el('th', { scope: 'row' }, 'Total'), el('td', { class: 'der' }, num(k.clientes)),
    el('td', { class: 'der' }, num(k.llantas)), d.margen_visible ? el('td', { class: 'der' }, pct(k.margen_pct)) : null, el('td'));
  return el('section', { class: 'tarjeta lateral', 'aria-labelledby': 'seg-t' },
    el('h2', { id: 'seg-t' }, `Por segmento · ${mesLargo(d.mes)}`),
    tabla(cols, cuerpo, { pie }));
}

function grafica(serie, conMeta) {
  const datos = (serie || []).filter((s) => s.llantas !== null || (conMeta && s.meta));
  if (!datos.length) return vacio('Sin datos');
  const W = 760, H = 250, x0 = 50, x1 = 740, y0 = 220, y1 = 30;
  const max = Math.max(conMeta ? 9000 : 0, ...datos.map((s) => s.llantas || 0), ...datos.map((s) => s.meta || 0));
  const escala = max > 3000 ? 3000 : 1000;
  const tope = Math.max(escala, Math.ceil(max / escala) * escala);
  const paso = (x1 - x0) / datos.length;
  const y = (v) => y0 - (v / tope) * (y0 - y1);
  const desc = datos.filter((s) => s.llantas !== null).map((s) => `${mesLargo(s.mes)} ${s.anio}: ${num(s.llantas)}`).join(', ');
  const lineas = [];
  for (let v = 0; v <= tope; v += tope / 3) lineas.push(v);
  const metas = !conMeta ? [] : datos.map((s, i) => (s.meta ? `${x0 + paso * i + paso / 2},${y(s.meta)}` : null)).filter(Boolean);
  return svg('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': `Llantas por mes: ${desc || 'sin ventas'}.${conMeta ? ' Meta en línea punteada.' : ''}` },
    svg('g', { stroke: '#EEF1F5', 'stroke-width': 1 }, lineas.map((v) => svg('line', { x1: x0, x2: x1, y1: y(v) + 0.5, y2: y(v) + 0.5, stroke: v === 0 ? '#C9D0DB' : null }))),
    svg('g', { 'font-family': 'Inter', 'font-size': 11, fill: '#5B6676', 'text-anchor': 'end' }, lineas.map((v) => svg('text', { x: 44, y: y(v) + 4 }, num(v)))),
    svg('g', { fill: '#1F5FAF' }, datos.map((s, i) => (s.llantas !== null
      ? svg('rect', { x: x0 + paso * i + paso * 0.2, y: y(s.llantas), width: paso * 0.6, height: Math.max(0, y0 - y(s.llantas)), rx: 2,
          opacity: s.fuente === 'mensual' ? 0.55 : 1 }, svg('title', {}, `${mesLargo(s.mes)} ${s.anio}: ${num(s.llantas)} llantas`))
      : null))),
    metas.length > 1 ? svg('polyline', { fill: 'none', stroke: '#C8102E', 'stroke-width': 2, 'stroke-dasharray': '6 4', points: metas.join(' ') }) : null,
    svg('g', { 'font-family': 'Inter', 'font-size': 10, fill: '#5B6676', 'text-anchor': 'middle' },
      datos.map((s, i) => svg('text', { x: x0 + paso * i + paso / 2, y: 238 }, mesCorto(s.mes))),
      datos.map((s, i) => (s.mes === 1 || i === 0 ? svg('text', { x: x0 + paso * i + paso / 2, y: 250, 'font-weight': 600 }, String(s.anio)) : null))));
}

function embudo(e) {
  const fila = (et, v, meta, roja) => el('div', {},
    el('div', { class: 'fila entre' }, el('span', {}, et), el('b', {}, meta ? `${num(v)} / ${num(meta)}` : num(v))),
    meta ? barraProgreso(v, meta, roja) : null);
  return el('section', { class: 'tarjeta lateral', 'aria-labelledby': 'emb-t' },
    el('h2', { id: 'emb-t' }, 'Embudo de cuentas nuevas'),
    el('div', { class: 'col', style: { fontSize: '13px', gap: '10px' } },
      fila('Prospectos con interacción', e.con_interaccion, 500),
      fila('Llegaron a propuesta', e.propuesta, 400),
      fila('Cuentas ganadas (1ª compra)', e.ganadas, 180, true),
      fila('Incorporadas (2+ meses)', e.incorporadas)));
}

function tablaSubsegmentos(d) {
  const filas = d.subsegmentos || [];
  const tot = filas.reduce((t, s) => ({
    clientes: t.clientes + s.clientes, llantas: t.llantas + s.llantas, ant: t.ant + (s.llantas_ant || 0),
    hk: t.hk + (s.hankook || 0), gy: t.gy + (s.goodyear || 0), ec: t.ec + (s.economica || 0),
  }), { clientes: 0, llantas: 0, ant: 0, hk: 0, gy: 0, ec: 0 });
  const mezcla = (s) => {
    const base = (s.hankook || 0) + (s.goodyear || 0) + (s.economica || 0);
    if (!base) return 'sin datos';
    return `${Math.round(100 * (s.hankook || 0) / base)} / ${Math.round(100 * (s.goodyear || 0) / base)} / ${Math.round(100 * (s.economica || 0) / base)}`;
  };
  const varCelda = (act, ant) => {
    const v = variacion(act, ant);
    return el('td', { class: ['der', v > 0 && 'verde', v < 0 && 'rojo'] }, v === null ? '—' : `${v >= 0 ? '+' : '−'}${num(Math.abs(v))}%`);
  };
  const cols = [{ titulo: 'Subsegmento', ancho: '20%' }, { titulo: 'Clientes con venta', der: true }, { titulo: 'Llantas', der: true },
    { titulo: 'Llantas/cliente', der: true }, d.margen_visible ? { titulo: 'Margen %', der: true } : null,
    { titulo: 'Mezcla HK / GY / Econ. %', der: true }, { titulo: `Llantas vs ${mesCorto(d.ant_mes)}`, der: true }].filter(Boolean);
  const cuerpo = filas.map((s) => el('tr', {},
    el('th', { scope: 'row' }, s.corto || subsegCorto(s.subsegmento)),
    el('td', { class: 'der' }, num(s.clientes)), el('td', { class: 'der' }, num(s.llantas)),
    el('td', { class: 'der' }, s.clientes ? num(s.llantas / s.clientes, 1) : '—'),
    d.margen_visible ? el('td', { class: 'der' }, pct(s.margen_pct)) : null,
    el('td', { class: 'der' }, mezcla(s)), varCelda(s.llantas, s.llantas_ant)));
  const pie = el('tr', {}, el('th', { scope: 'row' }, 'Total Proyecto Pilar 1'),
    el('td', { class: 'der' }, num(tot.clientes)), el('td', { class: 'der' }, num(tot.llantas)),
    el('td', { class: 'der' }, tot.clientes ? num(tot.llantas / tot.clientes, 1) : '—'),
    d.margen_visible ? el('td', { class: 'der' }, pct(d.kpi?.margen_pct)) : null,
    el('td', { class: 'der' }, mezcla({ hankook: tot.hk, goodyear: tot.gy, economica: tot.ec })), varCelda(tot.llantas, tot.ant));
  return el('section', { class: 'tarjeta', 'aria-labelledby': 'sub-t' },
    el('h2', { id: 'sub-t' }, `Por subsegmento · ${mesLargo(d.mes)} ${d.anio}`),
    el('div', { style: { overflowX: 'auto' } }, tabla(cols, cuerpo, { minAncho: 760, pie })),
    d.margen_visible ? el('div', { class: 'peq' }, 'Margen = utilidad bruta con el costo de facturación (costo del inventario al facturar), no costo de reposición (D-23).') : null);
}

function tablaEdn(filas, anio) {
  if (!filas?.length) return null;
  const cols = [{ titulo: 'EDN', ancho: '24%' }, { titulo: 'Interacciones', der: true }, { titulo: 'Primeros contactos', der: true },
    { titulo: 'Cuentas ganadas', der: true }, { titulo: 'Cuota a la fecha', der: true }, { titulo: 'Llantas cuentas nuevas', der: true }];
  return el('section', { class: 'tarjeta', 'aria-labelledby': 'edn-t' },
    el('h2', { id: 'edn-t' }, `Desempeño por EDN · acumulado ${anio}`),
    el('div', { style: { overflowX: 'auto' } }, tabla(cols, filas.map((e) => el('tr', {},
      el('th', { scope: 'row' }, `${e.nombre} · ${e.zona || 'sin zona'}`),
      el('td', { class: 'der' }, num(e.interacciones)), el('td', { class: 'der' }, num(e.primeros_contactos)),
      el('td', { class: 'der' }, num(e.ganadas)), el('td', { class: 'der' }, num(e.cuota)),
      el('td', { class: 'der' }, num(e.llantas_nuevas)))), { minAncho: 760 })));
}

