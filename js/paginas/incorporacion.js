// Kanban de incorporación (C01-E6 §1, mockup Incorporacion.dc.html).
import { sb } from '../supabase.js';
import { el, montar, chip, num, barraProgreso, diasTexto, subsegCorto, mensajeError, textoError, cargando, vacio, selector, hoyISO, fecha } from '../ui.js';
import { controlVista, lista } from '../lista.js';

// D-56: estatus del formato de Comercial, en este orden (la etapa interna no cambia).
export const COLUMNAS = [
  ['nuevo', 'Prospecto Nuevo'], ['seguimiento', 'En Seguimiento'], ['cotizacion', 'Cotización Enviada'],
  ['negociacion', 'En Negociación'], ['ok_venta', 'OK Venta'], ['ok_cav', 'OK Entregado CAV'],
  ['incorporado', 'Incorporado'], ['sin_interes', 'Cte. Sin Interés'],
];
export const ESTATUS_TXT = Object.fromEntries(COLUMNAS);
// Etapas internas de Héctor Real, nombradas en el lenguaje de Comercial.
export const ETAPA_TXT = { por_tomar: 'Prospecto Nuevo', presentacion: 'En Seguimiento · presentación', inteligencia: 'En Seguimiento · inteligencia',
  propuesta: 'Cotización / negociación', conexion_ca: 'OK Venta · conexión CAV', incorporado: 'Incorporado' };
const CREDITO_TXT = { no_aplica_contado: 'no aplica (contado)', documentos_solicitados: 'documentos solicitados', documentos_completos: 'documentos completos', documentacion_entregada_cartera: 'documentación entregada a Cartera', en_revision: 'en revisión', autorizado: 'autorizado', rechazado: 'rechazado' };
const PRES_TXT = { por_agendar: 'Por agendar', agendada: 'Agendada', realizada: 'Realizada', reagendar: 'Reagendar' };
const PROP_TXT = { cotizacion_enviada: 'Cotización enviada', en_negociacion: 'En negociación', ganada: 'Ganada', perdida: 'Perdida' };

const f = { estado: '', zona: '', edn: '', subsegmento: '' };

function estadoTarjeta(t) {
  const dias = t.dias_etapa;
  switch (t.etapa) {
    case 'por_tomar': return chip(dias >= 3 ? `esperando ${dias} días` : diasTexto(dias), dias >= 3 ? 'rojo' : 'gris');
    case 'presentacion':
      if (t.pres_resultado === 'agendada' && t.pres_fecha) {
        const hoy = hoyISO();  // fecha local, no UTC
        if (t.pres_fecha < hoy) return chip('Falta resultado', 'ambar');
        return chip(`Agendada · ${t.pres_fecha === hoy ? 'hoy' : t.pres_fecha.slice(8, 10) + '/' + t.pres_fecha.slice(5, 7)}`, 'azul');
      }
      return chip(PRES_TXT[t.pres_resultado] || 'Por agendar', t.pres_resultado === 'realizada' ? 'verde' : 'gris');
    case 'inteligencia':
      return t.faltan?.length ? el('span', { class: 'rojo' }, `Falta: ${t.faltan.join(', ')}`) : chip('Completa · lista para avanzar', 'verde');
    case 'propuesta':
      return chip(`${PROP_TXT[t.prop_estatus] || 'Sin estatus'}${t.prop_estatus === 'en_negociacion' ? ` · ${diasTexto(dias)}` : ''}`,
        t.prop_estatus === 'ganada' ? 'verde' : t.prop_estatus === 'en_negociacion' ? 'ambar' : 'azul');
    case 'conexion_ca':
      if (t.ca_validacion === 'pendiente') return chip('Esperando validación de Israel', 'ambar');
      if (t.ca_validacion === 'regresada') return chip('Regresada por el CA', 'rojo');
      if (t.ca_validacion === 'aceptada') return chip(t.meses_con_compra ? `Aceptada · ${t.meses_con_compra} mes con compra` : 'Aceptada · esperando compra', 'verde');
      return chip('Preparando entrega', 'gris');
    case 'incorporado':
      return chip(`Validado · ${t.meses_con_compra} meses con compra`, 'verde');
    default: return null;
  }
}

export async function render(cont) {
  const [{ data: fil, error: e1 }, { data: edns, error: e2 }] = await Promise.all([
    sb.rpc('filtros_clientes'),
    sb.from('perfiles').select('id, nombre').eq('rol', 'edn').eq('activo', true).order('nombre')]);
  if (e1) throw e1;
  if (e2) throw e2;
  const cambiar = (k) => (e) => { f[k] = e.target.value; pintar(); };
  const filtros = el('div', { class: 'filtros' },
    selector({ 'aria-label': 'Zona', class: 'auto', on: { change: cambiar('zona') } }, [{ valor: '', texto: 'Zona: todas' }, ...(fil.zonas || []).map((z) => ({ valor: z.zona, texto: `${z.zona} · ${z.nombre}` }))], f.zona),
    selector({ 'aria-label': 'EDN', class: 'auto', on: { change: cambiar('edn') } }, [{ valor: '', texto: 'EDN: todos' }, ...edns.map((x) => ({ valor: x.id, texto: x.nombre }))], f.edn),
    selector({ 'aria-label': 'Subsegmento', class: 'auto', on: { change: cambiar('subsegmento') } }, [{ valor: '', texto: 'Subsegmento: todos' }, ...(fil.subsegmentos || []).map((s) => ({ valor: s.subsegmento, texto: s.corto }))], f.subsegmento),
    selector({ 'aria-label': 'Estado', class: 'auto', on: { change: cambiar('estado') } }, [{ valor: '', texto: 'Estado: Todos' }, { valor: 'activo', texto: 'Solo activos' }, { valor: 'pausado', texto: 'Pausados' }, { valor: 'perdido', texto: 'Cte. Sin Interés' }], f.estado));
  const kpis = el('div', { class: 'kpis' });
  const tablero = el('div');
  const control = controlVista('incorporacion', 'Cómo ver la incorporación');
  cont.classList.add('ancho-total');
  montar(cont,
    el('div', { class: 'encabezado' },
      el('div', {}, el('h1', {}, 'Incorporación de clientes'),
        el('div', { class: 'sub' }, 'El EDN abre la puerta; Héctor Real lleva al cliente hasta la venta consistente')),
      filtros),
    kpis, el('div', { class: 'lista-cab' }, el('h2', {}, 'Expedientes'), control.nodo), tablero,
    el('div', { class: 'peq' }, 'Las tarjetas dicen qué falta para avanzar. Los pausados se quedan en su columna marcados como Pausado.'));

  async function pintar() {
    montar(tablero, cargando());
    const [{ data, error }, emb] = await Promise.all([
      sb.rpc('kanban_expedientes', { p_estado: f.estado || null }),
      sb.rpc('embudo', { p_zona: f.zona || null, p_edn: f.edn || null })]);
    if (error) { montar(tablero, mensajeError(textoError(error))); return; }
    if (!emb.error) {
      const e = emb.data;
      const k = (et, v, meta, roja) => el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, et),
        el('span', { class: 'kpi-v' }, num(v), ' ', el('small', {}, `/ ${meta}`)), barraProgreso(v, meta, roja, true));
      const etapaLenta = e.etapa_lenta ? `más lenta: ${ETAPA_TXT[e.etapa_lenta.etapa]} (${e.etapa_lenta.dias} días)` : 'sin expedientes activos';
      montar(kpis, k('Prospectos con interacción', e.con_interaccion, 500), k('Llegaron a propuesta', e.propuesta, 400),
        k('Cuentas ganadas (1ª compra)', e.ganadas, 180, true),
        el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Días promedio en etapa'),
          el('span', { class: 'kpi-v' }, e.dias_promedio === null ? '—' : num(e.dias_promedio, 1)), el('span', { class: 'kpi-n' }, etapaLenta)));
    }
    const filas = data.filter((t) => (!f.zona || t.zona === f.zona) && (!f.edn || t.edn_id === f.edn) && (!f.subsegmento || t.subsegmento === f.subsegmento));
    if (!filas.length) { montar(tablero, vacio('Sin expedientes con estos filtros.')); return; }
    const orden = Object.fromEntries(COLUMNAS.map(([e], i) => [e, i]));
    montar(tablero, lista({ control, tarjetas: kanban, filas: [...filas].sort((a, b) => orden[a.estatus] - orden[b.estatus]), minAncho: 1000, columnas: [
      { titulo: 'Cliente', en: 'nombre', celda: (t) => el('a', { href: `#/expediente/${t.id}` }, t.nombre) },
      { titulo: 'Estatus', en: 'estado', celda: (t) => ESTATUS_TXT[t.estatus] },
      { titulo: 'Subsegmento', en: 'sub', celda: (t) => subsegCorto(t.subsegmento) },
      { titulo: 'Zona', en: 'sub', celda: (t) => t.zona || '—' },
      { titulo: 'EDN', en: 'sub', celda: (t) => t.edn || 'sin EDN' },
      { titulo: 'Días en la etapa', en: 'cifra', der: true, celda: (t) => num(t.dias_etapa) },
      { titulo: 'Situación', en: 'estado', celda: situacionTarjeta },
      { titulo: 'Próxima acción', en: 'sub', celda: (t) => (t.proxima_accion ? `${t.proxima_accion}${t.proxima_fecha ? ` · ${fecha(t.proxima_fecha)}` : ''}` : '—') }] }));
  }
  await pintar();
}

/** Qué falta o por qué está detenido: lo mismo que dice la tarjeta del kanban. */
function situacionTarjeta(t) {
  return el('div', { class: 'fila', style: { gap: '4px' } },
    t.estado === 'pausado' ? chip('Pausado', 'rojo') : null,
    t.estado === 'perdido' ? null : estadoTarjeta(t),
    t.credito && ['propuesta', 'conexion_ca'].includes(t.etapa) ? el('span', { class: 'sub' }, `Crédito: ${CREDITO_TXT[t.credito]}`) : null,
    t.estado !== 'activo' && t.motivo_estado ? el('span', { class: 'sub' }, t.motivo_estado) : null);
}

/** Vista "Tarjetas": columnas por estatus en pantalla ancha; en celular, una debajo de otra y sin las vacías. */
function kanban(filas) {
  return el('div', { class: 'kanban-caja' }, el('div', { class: 'kanban' }, COLUMNAS.map(([estatus, titulo]) => {
    const col = filas.filter((t) => t.estatus === estatus);
    return el('section', { class: ['columna', estatus === 'nuevo' && 'por-tomar', !col.length && 'sin-fichas'], 'aria-label': titulo, dataset: { estatus } },
      el('h2', { class: 'columna-cab' }, titulo, el('span', {}, String(col.length))),
      col.map((t) => el('a', { class: 'ficha', href: `#/expediente/${t.id}` },
        el('b', {}, t.nombre), el('div', {}, `${subsegCorto(t.subsegmento)} · ${t.edn || 'sin EDN'}`), situacionTarjeta(t),
        t.proxima_accion ? el('div', { class: 'sub' }, `Próxima acción: ${t.proxima_accion}${t.proxima_fecha ? ` · ${fecha(t.proxima_fecha)}` : ''}`) : null)));
  })));
}
