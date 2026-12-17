// Entregas por validar del Centro de Atención (C01-E6 §5, mockup BandejaCA.dc.html).
import { sb } from '../supabase.js';
import { el, montar, chip, fecha, diasDesde, diasTexto, subsegCorto, mensajeError, textoError, vacio, tabla, unaVez } from '../ui.js';

const MOTIVOS = ['Faltan datos del cliente', 'Contacto operativo no responde', 'Ejecutivo asignado no disponible', 'Otro'];
const COLS = 'id, ca_ejecutivo, ca_quien_pide, ca_quien_paga, ca_entregado_en, ca_validacion, ca_validado_en, ca_motivo_regreso, responsable_id, '
  + 'cuentas(nombre, subsegmento, ciudad)';

export async function render(cont) {
  const [pend, val, pers] = await Promise.all([
    sb.from('expedientes').select(COLS).eq('etapa', 'conexion_ca').eq('ca_validacion', 'pendiente').order('ca_entregado_en'),
    sb.from('expediente_eventos').select('expediente_id, a, fecha, expedientes(cuentas(nombre))').eq('evento', 'validacion')
      .order('fecha', { ascending: false }).limit(20),
    sb.from('perfiles').select('id, nombre')]);
  for (const r of [pend, val, pers]) if (r.error) throw r.error;
  const nombres = Object.fromEntries(pers.data.map((p) => [p.id, p.nombre]));
  const panel = el('aside', { class: 'lateral' });
  let seleccion = null;

  const filas = pend.data.map((e) => {
    const tr = el('tr', {},
      el('th', { scope: 'row' }, el('div', {}, e.cuentas.nombre),
        el('div', { class: 'peq', style: { fontWeight: 400 } }, `${subsegCorto(e.cuentas.subsegmento)} · ${e.cuentas.ciudad || '—'} · ${diasTexto(diasDesde(e.ca_entregado_en)) === 'hoy' ? 'hoy' : `hace ${diasTexto(diasDesde(e.ca_entregado_en))}`}`)),
      el('td', {}, nombres[e.responsable_id] || 'Héctor Real', el('br'), el('span', { class: 'peq' }, fecha(e.ca_entregado_en))),
      el('td', {}, e.ca_ejecutivo || el('span', { class: 'rojo' }, 'Falta ejecutivo')),
      el('td', {}, e.ca_quien_pide || el('span', { class: 'rojo' }, 'Falta quién pide'), el('br'), e.ca_quien_paga || el('span', { class: 'rojo' }, 'Falta quién paga')),
      el('td', {}, el('div', { class: 'fila', style: { gap: '6px' } },
        el('button', { class: 'btn btn-verde btn-chico', type: 'button', on: { click: unaVez(() => aceptar(e)) } }, 'Aceptar'),
        el('button', { class: 'btn btn-chico', type: 'button', on: { click: () => { seleccion = e; marcar(tr); pintarRegreso(); } } }, 'Regresar'))));
    return tr;
  });
  function marcar(tr) { filas.forEach((x) => x.classList.toggle('sel', x === tr)); }

  async function aceptar(e) {
    const { error } = await sb.rpc('aceptar_entrega', { p_id: e.id });
    if (error) { montar(panel, mensajeError(textoError(error))); return; }
    render(cont);
  }

  function pintarRegreso() {
    if (!seleccion) { montar(panel, el('section', { class: 'tarjeta' }, el('h2', {}, 'Regresar a Héctor Real'), el('p', { class: 'sub' }, 'Elige "Regresar" en una entrega para indicar el motivo.'))); return; }
    const motivo = el('select', { id: 'motivo' }, MOTIVOS.map((m) => el('option', { value: m }, m)));
    const detalle = el('textarea', { id: 'detalle', rows: 3 });
    const msg = el('div', { 'aria-live': 'assertive' });
    montar(panel, el('section', { class: 'tarjeta' },
      el('h2', {}, 'Regresar a Héctor Real'), el('div', { class: 'sub' }, seleccion.cuentas.nombre),
      el('label', { for: 'motivo' }, el('span', { class: 'obligatorio' }, 'Motivo'), motivo),
      el('label', { for: 'detalle' }, 'Detalle', detalle), msg,
      el('button', { class: 'btn btn-primario', type: 'button', style: { alignSelf: 'flex-start' }, on: { click: unaVez(async () => {
        if (motivo.value === 'Otro' && !detalle.value.trim()) { montar(msg, mensajeError('Explica el motivo en el detalle.')); return; }
        const { error } = await sb.rpc('regresar_entrega', { p_id: seleccion.id, p_motivo: motivo.value, p_detalle: detalle.value });
        if (error) { montar(msg, mensajeError(textoError(error))); return; }
        render(cont);
      }) } }, 'Regresar con motivo')));
  }
  pintarRegreso();

  // Validadas recientemente: agrupa por expediente.
  const porExp = new Map();
  for (const v of val.data) {
    const x = porExp.get(v.expediente_id) || { nombre: v.expedientes?.cuentas?.nombre, eventos: [] };
    x.eventos.push(v);
    porExp.set(v.expediente_id, x);
  }
  const chips = [...porExp.values()].slice(0, 10).map((x) => {
    const ev = x.eventos.slice().reverse();
    const txt = ev.map((v) => `${v.a === 'aceptada' ? 'aceptada' : 'regresada'} ${fecha(v.fecha)}`).join(', ');
    return chip(`${x.nombre} · ${txt}`, ev.at(-1).a === 'aceptada' && ev.length === 1 ? 'verde' : ev.at(-1).a === 'aceptada' ? 'ambar' : 'rojo');
  });

  montar(cont,
    el('div', {}, el('h1', {}, 'Entregas por validar'),
      el('div', { class: 'sub' }, 'Clientes que Héctor Real marcó como entregados al Centro de Atención. Acepta para confirmar la conexión o regrésalo con el motivo.')),
    el('div', { class: 'dos-col' },
      el('div', { class: 'principal' }, filas.length
        ? el('div', { class: 'tabla-caja' }, tabla([{ titulo: 'Cliente', ancho: '24%' }, { titulo: 'Entregó', ancho: '14%' }, { titulo: 'Ejecutivo CA', ancho: '16%' },
          { titulo: 'Quién pide / quién paga', ancho: '22%' }, { titulo: 'Acciones', ancho: '24%' }], filas, { minAncho: 760 }))
        : vacio('No hay entregas pendientes.')),
      panel),
    el('section', { class: 'tarjeta' }, el('h2', {}, 'Validadas recientemente'),
      chips.length ? el('div', { class: 'fila' }, chips) : el('p', { class: 'sub' }, 'Aún no hay validaciones.')));
}
