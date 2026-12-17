// Kanban de incorporación (C01-E6 §1, mockup Incorporacion.dc.html).
import { sb } from '../supabase.js';
import { el, montar, chip, num, barraProgreso, diasTexto, subsegCorto, mensajeError, textoError, cargando, selector, hoyISO } from '../ui.js';

export const COLUMNAS = [
  ['por_tomar', 'Por tomar'], ['presentacion', '1. Presentación'], ['inteligencia', '2. Inteligencia'],
  ['propuesta', '3. Propuesta'], ['conexion_ca', '4. Conexión CA'], ['incorporado', '5. Incorporado'],
];
export const ETAPA_TXT = Object.fromEntries(COLUMNAS);
const CREDITO_TXT = { no_aplica_contado: 'no aplica (contado)', documentos_solicitados: 'documentos solicitados', documentos_completos: 'documentos completos', en_revision: 'en revisión', autorizado: 'autorizado', rechazado: 'rechazado' };
const PRES_TXT = { por_agendar: 'Por agendar', agendada: 'Agendada', realizada: 'Realizada', reagendar: 'Reagendar' };
const PROP_TXT = { cotizacion_enviada: 'Cotización enviada', en_negociacion: 'En negociación', ganada: 'Ganada', perdida: 'Perdida' };

const f = { estado: 'activo', zona: '', edn: '', subsegmento: '' };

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
    selector({ 'aria-label': 'Estado', class: 'auto', on: { change: cambiar('estado') } }, [{ valor: 'activo', texto: 'Estado: Activos' }, { valor: 'pausado', texto: 'Pausados' }, { valor: 'perdido', texto: 'Perdidos' }], f.estado));
  const kpis = el('div', { class: 'kpis' });
  const tablero = el('div', { class: 'kanban-caja' });
  montar(cont,
    el('div', { class: 'encabezado' },
      el('div', {}, el('h1', {}, 'Incorporación de clientes'),
        el('div', { class: 'sub' }, 'El EDN abre la puerta; Héctor Real lleva al cliente hasta la venta consistente')),
      filtros),
    kpis, tablero,
    el('div', { class: 'peq' }, 'Las tarjetas dicen qué falta para avanzar. Pausados y perdidos salen del tablero; se consultan con el filtro de estado.'));

  async function pintar() {
    montar(tablero, cargando());
    const [{ data, error }, emb] = await Promise.all([
      sb.rpc('kanban_expedientes', { p_estado: f.estado }),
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
    montar(tablero, el('div', { class: 'kanban' }, COLUMNAS.map(([etapa, titulo]) => {
      const col = filas.filter((t) => t.etapa === etapa);
      return el('section', { class: ['columna', etapa === 'por_tomar' && 'por-tomar'], 'aria-label': titulo },
        el('h2', { class: 'columna-cab' }, titulo, el('span', {}, String(col.length))),
        col.map((t) => el('a', { class: 'ficha', href: `#/expediente/${t.id}` },
          el('b', {}, t.nombre), `${subsegCorto(t.subsegmento)} · ${t.edn || 'sin EDN'}`, el('br'), estadoTarjeta(t),
          t.credito && ['propuesta', 'conexion_ca'].includes(t.etapa) ? [el('br'), el('span', { class: 'sub' }, `Crédito: ${CREDITO_TXT[t.credito]}`)] : null,
          t.estado !== 'activo' && t.motivo_estado ? [el('br'), el('span', { class: 'sub' }, t.motivo_estado)] : null)));
    })));
  }
  await pintar();
}
