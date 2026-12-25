// Tablero (C01-E8, D-16): pantalla de entrada; cada rol ve su versión.
import { sb } from '../supabase.js';
import {
  el, svg, montar, num, pct, fecha, fechaLarga, mesLargo, mesCorto, kpi, barraProgreso, chip, vacio,
  mensajeError, textoError, cargando, selector, tabla, subsegCorto,
} from '../ui.js';
import { salir } from '../app.js';
import { listaTareas } from './agenda.js';
import { controlVista } from '../lista.js';
import { ligaCuentas } from './cuentas_nuevas.js';

export async function render(cont, ctx) {
  if (ctx.perfil.rol === 'edn') return inicioEdn(cont, ctx);
  return tableroGeneral(cont, ctx);
}

// ------------------------------------------------------------------ EDN (celular, C02-E3)
async function inicioEdn(cont, { perfil }) {
  const [t, ag] = await Promise.all([sb.rpc('tablero_edn'), sb.rpc('agenda_edn')]);
  if (t.error) throw t.error;
  if (ag.error) throw ag.error;
  const d = t.data;
  const hoy = new Date();
  const nombre = perfil.nombre.split(' ')[0];
  const tareas = ag.data.filas || [];
  const sc = ag.data.semana_campo;
  const mes = mesLargo(d.mes);
  const caja = el('div', { class: 'col', style: { gap: '8px' } });
  const control = controlVista('agenda', 'Cómo ver tus pendientes');
  cont.classList.add('ancho-total');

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
      sc ? avisoCampo(sc) : null,
      el('section', { class: 'tarjeta movil-t', 'aria-labelledby': 'avance-t' },
        el('div', { class: 'fila entre' },
          el('h2', { id: 'avance-t' }, `Mi avance de ${mes}`),
          el('span', { class: 'peq' }, d.datos_al ? `ventas al ${fecha(d.datos_al)} · ${d.cerrado_en ? `mes cerrado el ${fecha(d.cerrado_en)}` : `día hábil ${d.dia_habil} de ${d.dias_habiles}`}` : 'sin ventas cargadas')),
        lineaMeta('Cuentas nuevas', d.cuentas_nuevas, d.meta_cuentas, d.cierre_cuentas, d),
        lineaMeta('Piezas de mis cuentas nuevas', d.piezas_nuevas, d.meta_piezas, d.cierre_piezas, d),
        el('div', { class: 'fila entre', style: { fontSize: '13px', paddingTop: '4px' } },
          el('span', {}, `Avance del año ${d.anio}`), el('b', {}, `${num(d.cuentas_anio)} de ${d.cuota_anio} cuentas`)),
        barraProgreso(d.cuentas_anio, d.cuota_anio, true),
        // D-69: cuáles son y por qué (solo las suyas; el servidor lo limita).
        ligaCuentas('Ver mis cuentas nuevas y por qué cuentan o no', { anio: d.anio, mes: d.mes, lista: 'todas' })),
      el('div', { class: 'rejilla-3' },
        mini('1er contacto sem.', d.primeros_contactos_semana),
        mini('Interacciones sem.', d.interacciones_semana),
        mini('Ganadas (1ª compra) mes', d.ganadas_mes)),
      sc ? null : el('button', { type: 'button', class: 'btn btn-bloque', id: 'btn-campo', on: { click: () => formCampo(caja) } }, 'Semana de campo'),
      caja,
      el('div', { class: 'lista-cab', style: { paddingTop: '4px' } }, el('h2', {}, 'Hoy te toca'),
        el('span', { class: 'peq' }, sc ? `solo ${sc.plaza}` : 'por prioridad'), control.nodo),
      tareas.length ? el('div', { id: 'hoy-te-toca' }, listaTareas(tareas.slice(0, 20), control))
        : vacio(sc ? 'No hay pendientes en esta plaza.' : 'No tienes pendientes. Registra una interacción para empezar.')));
}

/** Avance contra meta con % y cierre estimado (D-48). Sin meta cargada lo dice. */
function lineaMeta(et, v, meta, cierre, d) {
  const tieneMeta = meta !== null && meta !== undefined;
  const p = tieneMeta && meta > 0 ? Math.round((100 * v) / meta) : null;
  return el('div', { class: 'col', style: { gap: '4px' } },
    el('div', { class: 'fila entre', style: { fontSize: '13px' } }, el('span', {}, et),
      el('b', {}, tieneMeta ? `${num(v)} de ${num(meta)}${p !== null ? ` · ${p}%` : ''}` : `${num(v)} · sin meta`)),
    tieneMeta ? barraRitmo(v, meta, d.dias_habiles ? (d.dia_habil || 0) / d.dias_habiles : 0) : null,
    d.cerrado_en ? null : el('div', { class: 'peq' }, cierre !== null && cierre !== undefined ? `Cierre estimado: ${num(cierre)}` : 'Cierre estimado: sin datos'));
}

function avisoCampo(sc) {
  const msg = el('div', { 'aria-live': 'assertive' });
  return el('div', { class: 'aviso', role: 'status', id: 'aviso-campo' },
    el('b', {}, `Semana de campo en ${sc.plaza} `),
    `hasta ${fecha(sc.hasta)} · ${num(sc.pospuestos)} pendientes de otras plazas pospuestos.`,
    sc.otra_zona ? el('div', { class: 'peq' }, 'Plaza de otra zona: las cuentas siguen con su EDN; tú puedes registrar interacciones.') : null,
    el('div', { style: { marginTop: '8px' } },
      el('button', { type: 'button', class: 'btn', on: { click: async (e) => {
        e.target.disabled = true;
        const { error } = await sb.rpc('terminar_semana_campo');
        if (error) { montar(msg, mensajeError(textoError(error))); e.target.disabled = false; return; }
        location.reload();
      } } }, 'Terminar')),
    msg);
}

async function formCampo(caja) {
  if (caja.childElementCount) { montar(caja); return; }
  montar(caja, cargando());
  const { data, error } = await sb.rpc('filtros_clientes');
  if (error) { montar(caja, mensajeError(textoError(error))); return; }
  const plazas = data?.plazas || [];
  const hoyIso = isoLocal(new Date());
  const plaza = el('input', { id: 'campo-plaza', list: 'campo-plazas', autocomplete: 'off', placeholder: 'Escribe la plaza…' });
  const lista = el('datalist', { id: 'campo-plazas' }, plazas.map((x) => el('option', { value: x })));
  const desde = el('input', { id: 'campo-desde', type: 'date', value: hoyIso, min: hoyIso });
  const hasta = el('input', { id: 'campo-hasta', type: 'date', min: hoyIso });
  const topeHasta = () => {
    if (!desde.value) return;
    const [a, m, d] = desde.value.split('-').map(Number);
    hasta.min = desde.value;
    hasta.max = isoLocal(new Date(a, m - 1, d + 6));  // máximo 7 días (D-51)
  };
  desde.addEventListener('change', topeHasta);
  topeHasta();
  const msg = el('div', { 'aria-live': 'assertive' });
  const ir = el('button', { type: 'button', class: 'btn btn-primario btn-bloque', on: { click: async () => {
    montar(msg);
    if (!plazas.includes(plaza.value)) { montar(msg, mensajeError('Elige una plaza de la lista.')); return; }
    if (!desde.value || !hasta.value) { montar(msg, mensajeError('Indica las fechas.')); return; }
    ir.disabled = true;
    const r = await sb.rpc('iniciar_semana_campo', { p_plaza: plaza.value, p_desde: desde.value, p_hasta: hasta.value });
    if (r.error) { montar(msg, mensajeError(textoError(r.error))); ir.disabled = false; return; }
    location.reload();
  } } }, 'Iniciar semana de campo');
  montar(caja, el('section', { class: 'tarjeta movil-t', 'aria-label': 'Semana de campo' },
    el('label', { for: 'campo-plaza' }, 'Plaza', plaza), lista,
    el('div', { class: 'rejilla-2' }, el('label', { for: 'campo-desde' }, 'Desde', desde), el('label', { for: 'campo-hasta' }, 'Hasta (máx. 7 días)', hasta)),
    msg, ir));
}

/** El mes de la última venta cargada va incompleto si los datos no llegan a su último día. */
function esParcial(datosAl, m) {
  if (!datosAl) return false;
  const [a, mm, d] = datosAl.slice(0, 10).split('-').map(Number);
  return a === m.anio && mm === m.mes && d < new Date(a, mm, 0).getDate();
}

function isoLocal(f) {
  return `${f.getFullYear()}-${String(f.getMonth() + 1).padStart(2, '0')}-${String(f.getDate()).padStart(2, '0')}`;
}

function mini(et, v) {
  return el('div', { class: 'mini' }, el('div', { class: 'kpi-et' }, et), el('div', { class: 'kpi-v' }, num(v)));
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
    el('div', { class: 'sub' }, 'Meta: de 7,000 llantas/mes en diciembre 2026 a 9,000 desde julio 2027, preservando margen % · facturación ERP'));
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
    montar(zona, mod, contenido(data));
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

const signo = (v, dec = 0) => `${v >= 0 ? '+' : '−'}${num(Math.abs(v), dec)}`;
const NOMBRE_FUENTE = {
  F1: 'F1 · Más venta en cuentas base',
  F2: 'F2 · Cuentas nuevas TYCMOR',
  F3: 'F3 · Plazas nuevas (Oriente y Guadalajara)',
};

/** Barra de avance con la marca del ritmo esperado (días hábiles transcurridos ÷ del mes). */
function barraRitmo(valor, meta, ritmo) {
  const p = meta > 0 ? Math.max(0, Math.min(100, (valor / meta) * 100)) : 0;
  const r = Math.max(0, Math.min(100, ritmo * 100));
  return el('div', { class: 'barra-ritmo' },
    el('div', { class: 'barra-prog', role: 'progressbar', 'aria-valuemin': 0, 'aria-valuemax': meta, 'aria-valuenow': valor,
      'aria-label': `Avance ${num(p)}% de la meta; ritmo esperado ${num(r)}%` }, el('div', { style: { width: `${p}%` } })),
    el('span', { class: 'marca-ritmo', style: { left: `${r}%` }, title: `Ritmo esperado: ${num(r)}%`, 'aria-hidden': 'true' }));
}

function comparaClientes(act, ly, ant, d) {
  const ly0 = `${mesCorto(d.mes)} ${d.anio - 1}`;
  const ant0 = `${mesCorto(d.ant_mes)} ${d.ant_anio}`;
  const a = ly === null || ly === undefined ? `sin dato de ${ly0}` : `${signo(act - ly)} vs ${ly0}`;
  const b = ant === null || ant === undefined ? `sin dato de ${ant0}` : `${signo(act - ant)} vs ${ant0}`;
  // D-78: a mitad de mes se compara contra los mismos días hábiles de cada mes.
  const dias = d.comparacion_dias ? ` (a\u00a0${d.comparacion_dias}\u00a0${d.comparacion_dias === 1 ? 'día\u00a0hábil' : 'días\u00a0hábiles'})` : '';
  return `${a} · ${b}${dias}`;
}

function kpiMargen(k, d) {
  if (k.margen_pct === null || k.margen_pct === undefined) return kpi('Margen bruto', '—', 'costo de facturación');
  const dif = k.margen_pct - d.margen_objetivo;
  return kpi('Margen bruto', pct(k.margen_pct),
    `objetivo ${pct(d.margen_objetivo)} · ${signo(dif, 1)} pts · costo de facturación`, dif >= 0 ? 'verde' : 'ambar');
}

// D-38: nivel 1 "Llanta Camión total" (contra la meta) y nivel 2 "Proyecto Pilar 1" (3 fuentes).
function contenido(d) {
  return el('div', { class: 'col', style: { gap: '24px' } },
    el('div', { class: 'aviso', role: 'note', id: 'datos-al' },
      el('b', {}, `Ventas registradas al ${fecha(d.datos_al, true)}`),
      d.cerrado_en ? [` · ${mesLargo(d.mes)} ${d.anio} · `, el('b', { id: 'mes-cerrado' }, `Mes cerrado el ${fecha(d.cerrado_en, true)}`)]
        : ` · Día hábil ${d.dia_habil} de ${d.dias_habiles} de ${mesLargo(d.mes)} ${d.anio}`),
    nivelTotal(d),
    nivelPilar(d),
    tablaEdn(d.edn, d));
}

function nivelTotal(d) {
  const t = d.total || {};
  const k = t.kpi || {};
  const a = t.anterior || {};
  const ly = t.anio_anterior;
  const meta = t.meta_aplica ? t.meta_mes : null;
  const ritmo = d.dias_habiles ? d.dia_habil / d.dias_habiles : 0;
  const lpc = k.clientes ? k.llantas / k.clientes : null;
  const cliAnt = a.clientes_mes ?? a.clientes;  // llantas por cliente: mes anterior completo
  const lpcAnt = cliAnt ? a.llantas / cliAnt : null;
  return el('section', { class: 'col', style: { gap: '16px' }, 'aria-labelledby': 'tot-t' },
    el('div', {}, el('h2', { id: 'tot-t', class: 'seccion' }, 'Llanta Camión total'),
      el('div', { class: 'sub' }, 'Todos los segmentos (TYCMORS, cuentas nacionales, mayoreo…) contra la meta del mes.')),
    el('div', { class: 'kpis' },
      el('div', { class: 'kpi kpi-meta' },
        el('span', { class: 'kpi-et' }, 'Llantas vendidas'),
        el('span', { class: 'kpi-v' }, num(k.llantas), ' ', meta ? el('small', {}, `/ ${num(meta)}`) : null),
        meta ? [
          barraRitmo(k.llantas, meta, ritmo),
          el('span', { class: 'kpi-n' }, `${pct(100 * k.llantas / meta, 0)} de la meta${d.cerrado_en ? '' : ` · ritmo esperado ${pct(100 * ritmo, 0)}`}`),
          d.cerrado_en ? null : el('span', { class: ['kpi-n', k.cierre >= meta ? 'verde' : 'rojo'] },
            `Cierre estimado ${num(k.cierre)} (${pct(100 * k.cierre / meta, 0)} de la meta)`),
        ] : el('span', { class: 'kpi-n' }, t.meta_mes && !t.meta_aplica ? 'la meta es nacional: quita el filtro de lugar para compararla'
          : `sin meta para ${mesCorto(d.mes)} ${d.anio}`)),
      kpi('Clientes con venta', num(k.clientes), comparaClientes(k.clientes, ly?.clientes, a.hay_dato ? a.clientes : null, d)),
      kpi('Llantas por cliente', lpc === null ? '—' : num(lpc, 1), lpcAnt === null ? null : `${num(lpcAnt, 1)} en ${mesCorto(d.ant_mes)} ${d.ant_anio}`),
      d.margen_visible ? kpiMargen(k, d) : null),
    el('div', { class: 'dos-col' },
      el('section', { class: 'tarjeta principal grafica', 'aria-labelledby': 'g-t' },
        el('div', { class: 'fila entre' }, el('h2', { id: 'g-t' }, `Llantas por mes contra la curva ${d.anio >= 2027 ? d.anio : 2027}`),
          el('div', { class: 'leyenda' }, el('span', {}, el('i'), 'Real'), el('span', {}, el('i', { class: 'meta' }), 'Meta'))),
        grafica(t.serie, true)),
      d.desglose_visible && t.segmentos ? tablaSegmentos(t.segmentos, d, k) : null));
}

function nivelPilar(d) {
  const p = d.pilar || {};
  const k = p.kpi || {};
  const fuentes = p.fuentes || [];
  const f = Object.fromEntries(fuentes.map((x) => [x.fuente, x]));
  const sinMeta = fuentes.some((x) => x.meta === null || x.meta === undefined);
  return el('section', { class: 'col', style: { gap: '16px' }, 'aria-labelledby': 'pil-t' },
    el('div', {}, el('h2', { id: 'pil-t', class: 'seccion' }, 'Proyecto Pilar 1 · De dónde salen las 3,500 llantas'),
      el('div', { class: 'sub' }, 'Las 3 fuentes dividen la venta de Llanta Camión sin traslapes; lo demás cuenta en el total sin meta propia.')),
    el('section', { class: 'tarjeta gris', 'aria-label': 'Las 3 fuentes' },
      sinMeta ? el('div', { class: 'col', style: { gap: '6px', fontSize: '13px' } },
        el('div', {}, el('b', {}, 'Metas nacionales: '), 'quita el filtro de lugar para ver la meta de cada fuente.'))
        : el('div', { class: 'col', style: { gap: '6px', fontSize: '13px' } },
          el('div', {}, el('b', {}, NOMBRE_FUENTE.F1), ` · meta ${num(f.F1?.meta)} = base ${num(f.F1?.base)} + incremento ${num(f.F1?.incremento)}`),
          el('div', {}, el('b', {}, NOMBRE_FUENTE.F2), ` · meta ${num(f.F2?.meta)} piezas`,
            f.F2?.meta_clientes !== null && f.F2?.meta_clientes !== undefined ? ` y ${num(f.F2.meta_clientes)} cuentas nuevas` : ''),
          el('div', {}, el('b', {}, NOMBRE_FUENTE.F3), ` · meta ${num(f.F3?.meta)} = base ${num(f.F3?.base)} + incremento ${num(f.F3?.incremento)}`)),
      p.base_provisional ? el('div', { class: 'peq ambar', style: { fontWeight: 600 } },
        `Base provisional (meses disponibles: ${(p.base_meses || '').split(',').filter(Boolean).map((m) => { const [a, mm] = m.split('-').map(Number); return `${mesCorto(mm)} ${a}`; }).join(', ') || 'ninguno'})`) : null),
    el('div', { class: 'fuentes' }, fuentes.map((x) => tarjetaFuente(x, d))),
    otrosFuentes(p.otros, d),
    el('div', { class: 'dos-col' },
      el('div', { class: 'principal' }, tablaSubsegmentos({ ...d, subsegmentos: p.subsegmentos, kpi: k })),
      el('div', { class: 'lateral' }, embudo(p.embudo || {}), mezclaTarjeta(p.mezcla))));
}

/** D-82: lo que no es F1, F2 ni F3; las cuentas nuevas de F2 sin crédito a un EDN van etiquetadas, con su lista. */
function otrosFuentes(o, d) {
  if (!o) return null;
  const s = o.sin_edn || {};
  const texto = `${num(s.cuentas)} ${s.cuentas === 1 ? 'cuenta' : 'cuentas'} · ${num(s.piezas)} piezas`;
  // La lista es de toda la empresa: solo se liga sin filtro de lugar y a los roles que la pueden abrir.
  const ligable = d.desglose_visible && d.total?.meta_aplica;
  return el('section', { class: 'tarjeta gris', id: 'otros-fuentes', 'aria-label': 'Otros' },
    el('div', { class: 'col', style: { gap: '6px', fontSize: '13px' } },
      el('div', {}, el('b', {}, 'Otros: '), `${num(o.piezas)} piezas · cuentan en el total, sin meta propia`),
      o.aplica ? el('div', {}, el('b', {}, 'Cuentas nuevas sin EDN: '),
        ligable ? ligaCuentas(texto, { anio: d.anio, mes: d.mes, fuente: 'F2', lista: 'sin_edn' }, `Cuentas nuevas sin EDN: ${texto}. Ver cuáles son y por qué`) : texto,
        el('div', { class: 'peq' }, `Compraron por primera vez o regresaron, pero no le cuentan a un EDN. Desde ${mesCorto(Number(o.desde.slice(5, 7)))} ${o.desde.slice(0, 4)}, F2 solo suma cuentas con crédito a un EDN.`)) : null));
}

function tarjetaFuente(x, d) {
  const id = `fu-${x.fuente}`;
  const cuerpo = el('div');
  const panel = el('div', { id: `${id}-g`, role: 'tabpanel', 'aria-labelledby': `${id}-mes` }, cuerpo);
  let vista = 'mes';
  const tabs = ['mes', 'anio'].map((v) => el('button', {
    type: 'button', class: 'pestana', role: 'tab', id: `${id}-${v}`, 'aria-selected': String(v === vista), 'aria-controls': `${id}-g`,
    on: { click: () => { vista = v; tabs.forEach((b, i) => b.setAttribute('aria-selected', String(['mes', 'anio'][i] === v))); pintarG(); } },
  }, v === 'mes' ? 'Mes' : 'Año'));
  function pintarG() {
    montar(cuerpo, vista === 'mes' ? graficaMes(x, d) : graficaAnio(x, d));
    panel.setAttribute('aria-labelledby', `${id}-${vista}`);
  }
  pintarG();
  const meta = x.meta;
  const linea = (et, v) => el('div', { class: 'fila entre linea-fuente' }, el('span', { class: 'sub' }, et), el('b', {}, v));
  return el('section', { class: 'tarjeta', 'aria-labelledby': `${id}-t` },
    el('div', { class: 'fila entre cabeza-fuente' }, el('h2', { id: `${id}-t` }, NOMBRE_FUENTE[x.fuente]),
      el('div', { role: 'tablist', class: 'pestanas', 'aria-label': `Vista de ${x.fuente}` }, tabs)),
    panel,
    el('div', { class: 'col', style: { gap: '4px', fontSize: '13px' } },
      linea('Piezas real / meta', `${num(x.piezas)} / ${meta === null || meta === undefined ? '—' : num(meta)}${meta ? ` · ${pct(100 * x.piezas / meta, 0)}` : ''}`),
      d.cerrado_en ? null : linea('Cierre estimado', meta ? `${num(x.cierre)} · ${pct(100 * x.cierre / meta, 0)} de la meta` : num(x.cierre)),
      x.fuente === 'F2'
        ? linea('Cuentas nuevas', ligaCuentas(x.meta_clientes === null || x.meta_clientes === undefined ? num(x.cuentas_nuevas) : `${num(x.cuentas_nuevas)} / ${num(x.meta_clientes)}`,
            { anio: d.anio, mes: d.mes, fuente: 'F2' }, `Ver las ${num(x.cuentas_nuevas)} cuentas nuevas de F2`))
        : linea('Clientes con venta', `${num(x.clientes)} · ${comparaClientes(x.clientes, x.clientes_ly, x.clientes_ant, d)}`),
      // D-63/D-65: nuevas + recuperables de F2 y F3 (F3 sin meta de número de cuentas).
      x.fuente === 'F3' && x.cuentas_nuevas !== null && x.cuentas_nuevas !== undefined
        ? linea('Cuentas nuevas', ligaCuentas(num(x.cuentas_nuevas), { anio: d.anio, mes: d.mes, fuente: 'F3' }, `Ver las ${num(x.cuentas_nuevas)} cuentas nuevas de F3`)) : null,
      x.cuentas_nuevas ? el('div', { class: 'peq', style: { textAlign: 'right' } },
        `${num(x.cuentas_nuevas - (x.cuentas_recuperables || 0))} nuevas · ${num(x.cuentas_recuperables || 0)} recuperables`) : null));
}

const G = { W: 380, H: 190, x0: 40, x1: 370, y0: 160, y1: 14 };

function ejeY(tope, y) {
  const lineas = [0, tope / 2, tope];
  return [
    svg('g', { stroke: '#EEF1F5', 'stroke-width': 1 }, lineas.map((v) => svg('line', { x1: G.x0, x2: G.x1, y1: y(v) + 0.5, y2: y(v) + 0.5, stroke: v === 0 ? '#C9D0DB' : null }))),
    svg('g', { 'font-family': 'Inter', 'font-size': 10, fill: '#5B6676', 'text-anchor': 'end' }, lineas.map((v) => svg('text', { x: G.x0 - 5, y: y(v) + 4 }, num(v)))),
  ];
}

/** Mes: piezas acumuladas por día hábil contra la meta prorrateada. */
function graficaMes(x, d) {
  const dias = x.dias || [];
  const habiles = dias.filter((z) => z.habil);
  const nH = habiles.length || 1;
  let acum = 0, n = 0;
  const puntos = [];
  for (const z of dias) {
    acum += Number(z.piezas || 0);
    if (z.habil) n++;
    if (z.fecha <= d.datos_al) puntos.push({ n, acum, fecha: z.fecha });
  }
  const meta = x.meta || 0;
  const tope = Math.max(10, meta, acum) * 1.05;
  const xp = (i) => G.x0 + ((G.x1 - G.x0) * i) / nH;
  const y = (v) => G.y0 - (v / tope) * (G.y0 - G.y1);
  const real = puntos.filter((pt, i, arr) => i === arr.length - 1 || arr[i + 1].n !== pt.n).map((pt) => `${xp(pt.n)},${y(pt.acum)}`);
  const ult = puntos.at(-1);
  return svg('svg', { viewBox: `0 0 ${G.W} ${G.H}`, role: 'img',
    'aria-label': `${x.fuente}, piezas acumuladas del mes: ${num(ult?.acum || 0)} al día hábil ${ult?.n || 0} de ${nH}${meta ? `; meta del mes ${num(meta)}` : ''}.` },
    ejeY(tope, y),
    meta ? svg('line', { x1: xp(0), y1: y(0), x2: xp(nH), y2: y(meta), stroke: '#C8102E', 'stroke-width': 2, 'stroke-dasharray': '6 4' }) : null,
    real.length ? svg('polyline', { fill: 'none', stroke: '#1F5FAF', 'stroke-width': 2.5, points: [`${xp(0)},${y(0)}`, ...real].join(' ') }) : null,
    svg('g', { 'font-family': 'Inter', 'font-size': 10, fill: '#5B6676', 'text-anchor': 'middle' },
      // El último día se alinea a la derecha para que "día 25" no se corte en el borde.
      [1, Math.round(nH / 2), nH].map((i, k) => svg('text', { x: xp(i), y: G.y0 + 16, 'text-anchor': k === 2 ? 'end' : null }, `día ${i}`))));
}

/** Año: piezas por mes contra la meta de cada mes. */
function graficaAnio(x, d) {
  // Desde D-82, un mes ya cargado sin cuentas con crédito a un EDN es un 0 real, no un mes sin datos.
  const cargado = (m) => (d.pilar?.fuentes || []).some((f) => (f.meses || []).some((k) => k.anio === m.anio && k.mes === m.mes && k.piezas !== null));
  const f2Edn = (d.pilar?.otros?.desde || '9999').slice(0, 7);
  const meses = (x.meses || []).map((m) => (x.fuente === 'F2' && m.piezas === null && cargado(m)
    && `${m.anio}-${String(m.mes).padStart(2, '0')}` >= f2Edn ? { ...m, piezas: 0 } : m));
  const tope = Math.max(10, ...meses.map((m) => Number(m.piezas || 0)), ...meses.map((m) => Number(m.meta || 0))) * 1.05;
  const paso = (G.x1 - G.x0) / Math.max(meses.length, 1);
  const y = (v) => G.y0 - (v / tope) * (G.y0 - G.y1);
  const desc = meses.filter((m) => m.piezas !== null).map((m) => `${mesCorto(m.mes)} ${m.anio}: ${num(m.piezas)}${m.meta ? ` de ${num(m.meta)}` : ''}`).join(', ');
  return svg('svg', { viewBox: `0 0 ${G.W} ${G.H}`, role: 'img', 'aria-label': `${x.fuente}, piezas por mes: ${desc || 'sin ventas'}. Meta en marca roja.` },
    ejeY(tope, y),
    meses.map((m, i) => [
      m.piezas !== null && Number(m.piezas) > 0 ? svg('rect', { x: G.x0 + paso * i + paso * 0.2, y: y(m.piezas), width: paso * 0.6, height: Math.max(0, G.y0 - y(m.piezas)), rx: 2, fill: '#1F5FAF' },
        svg('title', {}, `${mesLargo(m.mes)} ${m.anio}: ${num(m.piezas)}`)) : null,
      // Cero o neto negativo (más devoluciones que ventas): sin barra, pero con su número.
      m.piezas !== null && Number(m.piezas) <= 0 ? svg('text', { x: G.x0 + paso * i + paso / 2, y: G.y0 - 5, 'text-anchor': 'middle', 'font-family': 'Inter', 'font-size': 9, fill: '#5B6676' }, num(m.piezas)) : null,
      m.piezas === null ? svg('text', { transform: `translate(${G.x0 + paso * i + paso / 2 + 3} ${G.y0 - 6}) rotate(-90)`, 'font-family': 'Inter', 'font-size': 9, fill: '#5B6676' }, 'sin datos') : null,
      m.meta ? svg('line', { x1: G.x0 + paso * i + paso * 0.1, x2: G.x0 + paso * (i + 0.9), y1: y(m.meta), y2: y(m.meta), stroke: '#C8102E', 'stroke-width': 2.5 }) : null,
    ]),
    svg('g', { 'font-family': 'Inter', 'font-size': 9, fill: '#5B6676', 'text-anchor': 'middle' },
      meses.map((m, i) => svg('text', { x: G.x0 + paso * i + paso / 2, y: G.y0 + 14 }, mesCorto(m.mes)))));
}

function claseMargen(m, obj) {
  if (m === null || m === undefined) return null;
  return m >= obj ? 'verde' : 'ambar';
}

/** Encabezado en renglones fijos: cada parte no se parte. */
function enLineas(...partes) {
  return partes.map((p, i) => [i ? ' ' : null, el('span', { style: { whiteSpace: 'nowrap' } }, p)]);
}

function tablaSegmentos(filas, d, k) {
  const cols = [{ titulo: 'Segmento' }, { titulo: 'Clientes', der: true }, { titulo: 'Llantas', der: true },
    d.margen_visible ? { titulo: enLineas('Margen %', `(obj. ${num(d.margen_objetivo)})`), der: true } : null, { titulo: `vs ${mesCorto(d.ant_mes)}`, der: true }].filter(Boolean);
  const cuerpo = filas.map((s) => {
    const v = variacion(s.llantas, s.llantas_ant);
    return el('tr', {},
      el('th', { scope: 'row' }, s.segmento),
      el('td', { class: 'der' }, num(s.clientes)), el('td', { class: 'der' }, num(s.llantas)),
      d.margen_visible ? el('td', { class: ['der', claseMargen(s.margen_pct, d.margen_objetivo)] }, pct(s.margen_pct)) : null,
      el('td', { class: ['der', v > 0 && 'verde', v < 0 && 'rojo'] }, v === null ? '—' : `${signo(v)}%`));
  });
  const pie = el('tr', {}, el('th', { scope: 'row' }, 'Total'), el('td', { class: 'der' }, num(k.clientes)),
    el('td', { class: 'der' }, num(k.llantas)), d.margen_visible ? el('td', { class: ['der', claseMargen(k.margen_pct, d.margen_objetivo)] }, pct(k.margen_pct)) : null, el('td'));
  return el('section', { class: 'tarjeta lateral', 'aria-labelledby': 'seg-t' },
    el('h2', { id: 'seg-t' }, `Por segmento · ${mesLargo(d.mes)}`),
    el('div', { style: { overflowX: 'auto' } }, tabla(cols, cuerpo, { pie, compacta: true })),
    d.margen_visible ? el('div', { class: 'peq' }, `Verde: cumple el margen objetivo de ${pct(d.margen_objetivo)}; ámbar: debajo.`) : null);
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
  return el('section', { class: 'tarjeta', 'aria-labelledby': 'emb-t' },
    el('h2', { id: 'emb-t' }, 'Embudo de cuentas nuevas'),
    el('div', { class: 'peq' }, 'Solo cuentas que no son base (F2 y nuevas de F3). Desde dic 2026, las ganadas de F2 necesitan crédito a un EDN.'),
    el('div', { class: 'col', style: { fontSize: '13px', gap: '10px' } },
      fila('Prospectos con interacción', e.con_interaccion, 500),
      fila('Llegaron a propuesta', e.propuesta, 400),
      fila('Cuentas ganadas (1ª compra)', e.ganadas, 180, true),
      fila('Incorporadas (2+ meses)', e.incorporadas)));
}

function mezclaTarjeta(m) {
  if (!m) return null;
  const tot = (m.hankook || 0) + (m.goodyear || 0) + (m.economica || 0);
  const fila = (et, v) => el('div', { class: 'fila entre' }, el('span', {}, et),
    el('b', {}, `${num(v)} · ${tot ? pct(100 * v / tot, 0) : '—'}`));
  return el('section', { class: 'tarjeta', 'aria-labelledby': 'mez-t' },
    el('h2', { id: 'mez-t' }, 'Mezcla de marca · Proyecto Pilar 1'),
    el('div', { class: 'peq' }, 'Por la marca de la venta (familia).'),
    tot ? el('div', { class: 'col', style: { fontSize: '13px', gap: '6px' } },
      fila('Hankook', m.hankook || 0), fila('Goodyear', m.goodyear || 0), fila('Económicas', m.economica || 0)) : vacio('Sin datos'));
}

function tablaSubsegmentos(d) {
  const filas = d.subsegmentos || [];
  const tot = filas.reduce((t, s) => ({
    clientes: t.clientes + s.clientes, llantas: t.llantas + s.llantas, ant: t.ant + (s.llantas_ant || 0),
    hk: t.hk + (s.hankook || 0), gy: t.gy + (s.goodyear || 0), ec: t.ec + (s.economica || 0),
    meta: t.meta + (s.meta || 0), cierre: t.cierre + (s.cierre || 0),
  }), { clientes: 0, llantas: 0, ant: 0, hk: 0, gy: 0, ec: 0, meta: 0, cierre: 0 });
  const mezcla = (s) => {
    const base = (s.hankook || 0) + (s.goodyear || 0) + (s.economica || 0);
    if (!base) return 'sin datos';
    return `${Math.round(100 * (s.hankook || 0) / base)} / ${Math.round(100 * (s.goodyear || 0) / base)} / ${Math.round(100 * (s.economica || 0) / base)}`;
  };
  const varCelda = (act, ant) => {
    const v = variacion(act, ant);
    return el('td', { class: ['der', v > 0 && 'verde', v < 0 && 'rojo'] }, v === null ? '—' : `${signo(v)}%`);
  };
  const cumpl = (real, meta) => el('td', { class: ['der', meta && real >= meta && 'verde'] }, meta ? pct(100 * real / meta, 0) : '—');
  const cols = [{ titulo: 'Subsegmento', ancho: '18%' }, { titulo: 'Clientes', der: true }, { titulo: 'Llantas', der: true },
    { titulo: 'Meta', der: true }, { titulo: '% cumpl.', der: true }, { titulo: d.cerrado_en ? 'Cierre' : 'Cierre est.', der: true },
    { titulo: 'Llantas/cliente', der: true }, d.margen_visible ? { titulo: enLineas('Margen %', `(obj. ${num(d.margen_objetivo)})`), der: true } : null,
    { titulo: enLineas('Mezcla', 'HK / GY / Econ. %'), der: true }, { titulo: `vs ${mesCorto(d.ant_mes)}`, der: true }].filter(Boolean);
  const cuerpo = filas.map((s) => el('tr', {},
    el('th', { scope: 'row' }, s.corto || subsegCorto(s.subsegmento)),
    el('td', { class: 'der' }, num(s.clientes)), el('td', { class: 'der' }, num(s.llantas)),
    el('td', { class: 'der' }, s.meta ? num(s.meta) : '—'), cumpl(s.llantas, s.meta), el('td', { class: 'der' }, num(s.cierre)),
    el('td', { class: 'der' }, s.clientes ? num(s.llantas / s.clientes, 1) : '—'),
    d.margen_visible ? el('td', { class: ['der', claseMargen(s.margen_pct, d.margen_objetivo)] }, pct(s.margen_pct)) : null,
    el('td', { class: 'der' }, mezcla(s)), varCelda(s.llantas, s.llantas_ant)));
  const pie = el('tr', {}, el('th', { scope: 'row' }, 'Total Proyecto Pilar 1'),
    el('td', { class: 'der' }, num(tot.clientes)), el('td', { class: 'der' }, num(tot.llantas)),
    el('td', { class: 'der' }, tot.meta ? num(tot.meta) : '—'), cumpl(tot.llantas, tot.meta), el('td', { class: 'der' }, num(tot.cierre)),
    el('td', { class: 'der' }, tot.clientes ? num(tot.llantas / tot.clientes, 1) : '—'),
    d.margen_visible ? el('td', { class: ['der', claseMargen(d.kpi?.margen_pct, d.margen_objetivo)] }, pct(d.kpi?.margen_pct)) : null,
    el('td', { class: 'der' }, mezcla({ hankook: tot.hk, goodyear: tot.gy, economica: tot.ec })), varCelda(tot.llantas, tot.ant));
  return el('section', { class: 'tarjeta', 'aria-labelledby': 'sub-t' },
    el('h2', { id: 'sub-t' }, `Por subsegmento · ${mesLargo(d.mes)} ${d.anio}`),
    el('div', { style: { overflowX: 'auto' } }, tabla(cols, cuerpo, { minAncho: 740, pie, compacta: true })),
    d.margen_visible ? el('div', { class: 'peq' }, 'Margen = utilidad bruta con el costo de facturación (costo del inventario al facturar), no costo de reposición (D-23).') : null);
}

function tablaEdn(filas, d) {
  if (!filas?.length) return null;
  const cumpl = (r, m) => el('td', { class: ['der', m && r >= m && 'verde'] }, m ? pct(100 * r / m, 0) : '—');
  const cols = [{ titulo: 'EDN', ancho: '20%' }, { titulo: 'Cuentas nuevas', der: true }, { titulo: 'Meta', der: true }, { titulo: '% cumpl.', der: true },
    { titulo: 'Piezas ctas. nuevas', der: true }, { titulo: 'Meta', der: true }, { titulo: '% cumpl.', der: true }, { titulo: d.cerrado_en ? 'Cierre' : 'Cierre est.', der: true },
    { titulo: `Interacciones ${d.anio}`, der: true }, { titulo: 'Primeros contactos', der: true }];
  return el('section', { class: 'tarjeta', 'aria-labelledby': 'edn-t' },
    el('h2', { id: 'edn-t' }, `Desempeño por EDN · ${mesLargo(d.mes)} ${d.anio}`),
    el('div', { class: 'peq' }, 'Cuentas nuevas y recuperables (F2 y F3) que le cuentan a cada EDN: cliente asignado a él por Abreviacion y con su interacción antes de la compra (D-66). Toca un número para ver cuáles son y por qué.'),
    el('div', { style: { overflowX: 'auto' } }, tabla(cols, filas.map((e) => {
      const m = e.mes || {};
      return el('tr', {},
        el('th', { scope: 'row' }, `${e.nombre} · ${e.zona || 'sin zona'}`),
        el('td', { class: 'der' }, ligaCuentas(num(m.cuentas_nuevas), { anio: d.anio, mes: d.mes, edn: e.id, credito: 'true' },
          `${num(m.cuentas_nuevas)} cuentas nuevas de ${e.nombre}: ver cuáles son`)),
        el('td', { class: 'der' }, num(m.meta_cuentas)), cumpl(m.cuentas_nuevas, m.meta_cuentas),
        el('td', { class: 'der' }, ligaCuentas(num(m.piezas), { anio: d.anio, mes: d.mes, edn: e.id, lista: 'todas' },
          `${num(m.piezas)} piezas de ${e.nombre}: ver cuentas`)), el('td', { class: 'der' }, num(m.meta_piezas)), cumpl(m.piezas, m.meta_piezas),
        el('td', { class: 'der' }, num(m.cierre)),
        el('td', { class: 'der' }, num(e.interacciones)), el('td', { class: 'der' }, num(e.primeros_contactos)));
    }), { minAncho: 900 })));
}
