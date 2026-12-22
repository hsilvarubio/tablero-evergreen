// Expediente de incorporación (C01-E6 §2–4, mockup Expediente.dc.html).
import { sb } from '../supabase.js';
import {
  el, montar, chip, num, dinero, fecha, diasDesde, diasTexto, subsegCorto, mensajeError, mensajeExito, textoError, selector, vacio, unaVez,
} from '../ui.js';
import { ESTATUS_TXT } from './incorporacion.js';

const TIPOS = [['presencial', 'Presencial'], ['whatsapp', 'WhatsApp'], ['llamada', 'Llamada'], ['reunion_linea', 'Reunión en línea']];
const TIPO_TXT = Object.fromEntries(TIPOS);
const PRES = [['por_agendar', 'Por agendar'], ['agendada', 'Agendada'], ['realizada', 'Realizada'], ['reagendar', 'Reagendar']];
const PROP = [['cotizacion_enviada', 'Cotización enviada'], ['en_negociacion', 'En negociación'], ['ganada', 'Ganada'], ['perdida', 'Perdida']];
const CREDITO = [['no_aplica_contado', 'No aplica (contado)'], ['documentos_solicitados', 'Documentos solicitados'], ['documentos_completos', 'Documentos completos'],
  ['documentacion_entregada_cartera', 'Documentación entregada a Cartera'], ['en_revision', 'En revisión'], ['autorizado', 'Autorizado'], ['rechazado', 'Rechazado']];
const CREDITO_TXT = Object.fromEntries(CREDITO);
const ESTADO_TXT = { activo: 'Activo', pausado: 'Pausado', perdido: 'Cte. Sin Interés' };
const ETAPAS = ['presentacion', 'inteligencia', 'propuesta', 'conexion_ca', 'incorporado'];

// Campos por etapa: [clave, etiqueta, tipo, obligatorio, opciones]
const CAMPOS = {
  presentacion: [['pres_medio', 'Medio', 'select', true, TIPOS], ['pres_fecha', 'Fecha', 'date', true], ['pres_resultado', 'Resultado', 'select', true, PRES]],
  inteligencia: [['int_decide_nombre', 'Quién decide · nombre', 'text', true], ['int_decide_puesto', 'Quién decide · puesto', 'text', true],
    ['int_decide_contacto', 'Contacto de quien decide', 'text', false], ['int_consumo_mes', 'Consumo (llantas/mes)', 'number', true],
    ['int_compra_a', '¿A quién le compran hoy?', 'text', true], ['int_condiciones', 'Condiciones actuales', 'text', false]],
  propuesta: [['prop_volumen_mes', 'Volumen (llantas/mes)', 'number', true], ['prop_precio_condiciones', 'Precio y condiciones', 'text', true],
    ['prop_credito_monto', 'Crédito solicitado ($)', 'number', false], ['prop_credito_dias', 'Días de crédito', 'number', false],
    ['prop_guia', 'No. de guía de la cotización', 'text', false], ['prop_estatus', 'Estatus', 'select', true, PROP]],
  conexion_ca: [['ca_ejecutivo', 'Ejecutivo del CA', 'text', true], ['ca_id_crm', 'No. de cliente CRM', 'text', true],
    ['ca_quien_pide', 'Quién pide (nombre y celular)', 'text', true], ['ca_quien_paga', 'Quién paga (nombre y celular)', 'text', true]],
};
const TITULO = { por_tomar: 'Prospecto Nuevo', presentacion: '1. Presentación', inteligencia: '2. Inteligencia', propuesta: '3. Propuesta',
  conexion_ca: '4. Conexión con el Centro de Atención', incorporado: '5. Incorporado' };

const COLS_EXP = 'id, cuenta_id, edn_id, responsable_id, etapa, estado, motivo_estado, fecha_etapa, primer_contacto_en, pres_medio, pres_fecha, pres_resultado, '
  + 'int_decide_nombre, int_decide_puesto, int_decide_contacto, int_consumo_mes, int_compra_a, int_condiciones, prop_volumen_mes, prop_precio_condiciones, '
  + 'prop_credito_monto, prop_credito_dias, prop_guia, prop_estatus, ca_ejecutivo, ca_id_crm, ca_quien_pide, ca_quien_paga, ca_entregado_en, ca_validacion, '
  + 'ca_validado_por, ca_validado_en, ca_motivo_regreso, primera_compra, meses_con_compra, incorporado_en, creado_en, '
  + 'num_bases, estados, monto_potencial_mes, acuerdos, proxima_accion, proxima_fecha, '
  + 'cuentas(id, nombre, subsegmento, unidades, ciudad, id_crm, prospecto_id)';

const recortar = (t, n) => (t.length <= n ? t : `${t.slice(0, t.lastIndexOf(' ', n - 1) > 0 ? t.lastIndexOf(' ', n - 1) : n - 1).replace(/[,\s]+$/, '')}…`);

export async function render(cont, ctx) {
  const id = ctx.params.id;
  const { data: e, error } = await sb.from('expedientes').select(COLS_EXP).eq('id', id).maybeSingle();
  if (error) throw error;
  if (!e) { montar(cont, el('a', { href: '#/incorporacion' }, '← Incorporación'), vacio('No encontramos este expediente o no tienes acceso.')); return; }
  const [ev, ints, cred, pers, comp, est] = await Promise.all([
    sb.from('expediente_eventos').select('evento, de, a, fecha, detalle, usuario_id').eq('expediente_id', id).order('fecha'),
    sb.from('interacciones').select('id, fecha, tipo, resultado, contacto_nombre, contacto_puesto, contacto_medio, nota, marca_primer_contacto, usuario_id')
      .eq('cuenta_id', e.cuenta_id).order('fecha', { ascending: false }).limit(15),
    sb.from('credito_bitacora').select('estatus, comentario, fecha, usuario_id').eq('expediente_id', id).order('fecha', { ascending: false }),
    sb.from('perfiles').select('id, nombre'),
    sb.from('expediente_competencia').select('*').eq('expediente_id', id).order('creado_en'),
    sb.rpc('estatus_comercial', { p_etapa: e.etapa, p_estado: e.estado, p_prop: e.prop_estatus, p_ca: e.ca_validacion })]);
  for (const r of [ev, ints, cred, pers, comp, est]) if (r.error) throw r.error;
  const nombres = Object.fromEntries(pers.data.map((p) => [p.id, p.nombre]));
  const puedeEditar = ['puente', 'admin'].includes(ctx.perfil.rol);
  const recargar = () => render(cont, ctx);
  const k = e.cuentas;
  const pc = ints.data.filter((i) => i.marca_primer_contacto).at(-1) || ints.data.at(-1);

  // Fecha de entrada a cada etapa (de los eventos).
  const entrada = {};
  for (const x of ev.data) if (x.evento === 'etapa' && x.a) entrada[x.a] = x.fecha;
  const idx = ETAPAS.indexOf(e.etapa);

  const estadoSel = puedeEditar ? selectorEstado(e, recargar) : chip(`${ESTADO_TXT[e.estado]}${e.estado !== 'activo' && e.motivo_estado ? `: ${e.motivo_estado}` : ''}`, e.estado === 'activo' ? 'verde' : 'rojo');

  montar(cont,
    el('a', { href: ctx.perfil.rol === 'edn' ? '#/tablero' : '#/incorporacion' }, ctx.perfil.rol === 'edn' ? '← Inicio' : '← Incorporación'),
    el('div', { class: 'encabezado', style: { alignItems: 'flex-start' } },
      el('div', { class: 'col', style: { gap: '6px' } },
        el('h1', { style: { fontSize: '28px' } }, k.nombre),
        el('div', { class: 'fila', style: { gap: '6px' } },
          chip(`${subsegCorto(k.subsegmento)}${k.unidades ? ` · ${num(k.unidades)} unidades` : ''}`),
          k.ciudad ? chip(k.ciudad) : null,
          chip(`Cuenta de ${nombres[e.edn_id] || 'sin EDN'}`),
          chip(ESTATUS_TXT[est.data] || '—', e.estado === 'perdido' ? 'rojo' : 'azul'),
          e.estado === 'pausado' ? chip('Pausado', 'rojo') : null,
          chip(`Entregado a Héctor R.: ${fecha(e.creado_en)}`),
          k.id_crm ? el('a', { href: `#/clientes/${encodeURIComponent(k.id_crm)}`, class: 'peq' }, `No. CRM ${k.id_crm}`) : null)),
      estadoSel),
    e.estado !== 'activo' && e.motivo_estado ? el('div', { class: 'aviso ambar' }, el('b', {}, 'Motivo: '), e.motivo_estado) : null,
    el('div', { class: 'etapas' }, ETAPAS.map((et, i) => {
      const clase = e.etapa === 'por_tomar' ? 'pendiente' : i < idx ? 'hecha' : i === idx ? 'actual' : 'pendiente';
      const f0 = entrada[et];
      const f1 = entrada[ETAPAS[i + 1]];
      let sub = '';
      if (et === 'incorporado' && clase !== 'hecha' && clase !== 'actual') sub = 'automático: compra en 2+ meses';
      else if (clase === 'hecha' && f0) sub = `${fecha(f0)} · ${diasTexto(Math.max(0, diasDesde(f0) - (f1 ? diasDesde(f1) : 0)))}`;
      else if (clase === 'actual' && f0) sub = `desde ${fecha(f0)} · ${diasTexto(diasDesde(f0))}`;
      return el('div', { class: ['etapa', clase] }, el('b', {}, TITULO[et].replace('Conexión con el Centro de Atención', 'Conexión CA')), el('span', {}, sub));
    })),
    el('div', { class: 'dos-col' },
      el('div', { class: 'principal' },
        el('section', { class: 'tarjeta gris' },
          el('div', { class: 'fila entre' }, el('h2', {}, 'Lo que ya trae del EDN'), el('span', { class: 'peq' }, 'no se vuelve a capturar')),
          el('div', { class: 'rejilla-3', style: { fontSize: '13px' } },
            el('div', {}, el('div', { class: 'peq' }, 'Interlocutor'), pc?.contacto_nombre ? [el('b', {}, pc.contacto_nombre), pc.contacto_puesto ? ` · ${pc.contacto_puesto}` : '', pc.contacto_medio ? [el('br'), pc.contacto_medio] : null] : '—'),
            el('div', {}, el('div', { class: 'peq' }, 'Primer contacto'), pc ? [el('b', {}, fecha(pc.fecha)), ` · ${TIPO_TXT[pc.tipo]}`] : (e.primer_contacto_en ? fecha(e.primer_contacto_en) : '—')),
            el('div', {}, el('div', { class: 'peq' }, 'Nota del EDN'), pc?.nota || '—'))),
        datosComercial(e, puedeEditar, recargar),
        etapaActual(e, puedeEditar, recargar, nombres),
        ['inteligencia', 'propuesta', 'conexion_ca', 'incorporado'].includes(e.etapa) || comp.data.length
          ? competencia(e, comp.data, puedeEditar && e.estado !== 'perdido', recargar) : null,
        etapasAnteriores(e)),
      el('aside', { class: 'lateral' },
        bitacoraCredito(e, cred.data, nombres, puedeEditar, recargar),
        el('section', { class: 'tarjeta' }, el('h2', {}, 'Interacciones'),
          ints.data.length ? el('div', { class: 'col', style: { gap: '6px', fontSize: '13px' } }, ints.data.map((i) =>
            el('div', {}, el('b', {}, fecha(i.fecha)), ` · ${TIPO_TXT[i.tipo]} · ${nombres[i.usuario_id] || ''}${i.marca_primer_contacto ? ' · primer contacto' : ''}`)))
            : el('p', { class: 'sub' }, 'Sin interacciones.')),
        el('section', { class: 'tarjeta' }, el('h2', {}, 'Historial'),
          el('div', { class: 'col', style: { gap: '4px', fontSize: '12px' } }, ev.data.slice().reverse().slice(0, 15).map((x) =>
            el('div', {}, el('b', {}, fecha(x.fecha)), ` · ${textoEvento(x)} · ${nombres[x.usuario_id] || 'sistema'}`)))))));
}

// D-56: campos del formato de Comercial (se editan en cualquier etapa).
const CAMPOS_COM = [['num_bases', 'Número de bases en el país / estado', 'text'], ['estados', 'Estados', 'text'],
  ['monto_potencial_mes', 'Monto potencial de compra al mes ($)', 'number'], ['acuerdos', 'Acuerdos / Compromisos', 'text'],
  ['proxima_accion', 'Próxima acción', 'text'], ['proxima_fecha', 'Fecha de la próxima acción', 'date']];

function datosComercial(e, puedeEditar, recargar) {
  const editable = puedeEditar && e.estado !== 'perdido';
  const msg = el('div', { 'aria-live': 'assertive' });
  const inputs = CAMPOS_COM.map(([clave, etq, tipo]) => {
    const idc = `c-${clave}`;
    return el('label', { for: idc }, etq, el('input', { id: idc, type: tipo, value: e[clave] ?? '', disabled: !editable, dataset: { clave }, min: tipo === 'number' ? 0 : null }));
  });
  const guardar = el('button', { class: 'btn', type: 'button', on: { click: unaVez(async () => {
    const p = {};
    for (const lab of inputs) { const i = lab.querySelector('input'); p[i.dataset.clave] = i.value === '' ? null : i.value; }
    const { error } = await sb.rpc('guardar_datos_comercial', { p_id: e.id, p });
    if (error) { montar(msg, mensajeError(textoError(error))); return; }
    montar(msg, mensajeExito('Guardado.')); setTimeout(recargar, 600);
  }) } }, 'Guardar datos');
  return el('section', { class: 'tarjeta', 'aria-labelledby': 'dc-t' },
    el('h2', { id: 'dc-t' }, 'Seguimiento comercial'),
    el('div', { class: 'rejilla-2 apilable' }, inputs), msg, editable ? el('div', {}, guardar) : null);
}

// D-56: formato de competencia dentro de Inteligencia.
const CAMPOS_COMP = [['competencia', 'Competencia que lo atiende', 'text'], ['marcas', 'Marcas que le surte', 'text'], ['aplicacion', 'Aplicación', 'text'],
  ['medida', 'Medida', 'text'], ['precio', 'Precio antes de IVA', 'number'], ['promociones', 'Otras promociones', 'text'],
  ['evidencia', 'Evidencia comprobable', 'sino'], ['llamada_validacion', 'Llamada de validación al proveedor', 'sino'], ['observaciones', 'Observaciones', 'text']];
const SINO = (v) => (v === true ? 'Sí' : v === false ? 'No' : '—');

function competencia(e, filas, editable, recargar) {
  const msg = el('div', { 'aria-live': 'assertive' });
  const form = el('div');
  function abrir(r) {
    const inputs = CAMPOS_COMP.map(([clave, etq, tipo]) => {
      const idc = `comp-${clave}`;
      const v = r ? r[clave] : null;
      const input = tipo === 'sino'
        ? selector({ id: idc, dataset: { clave } }, [{ valor: '', texto: '—' }, { valor: 'true', texto: 'Sí' }, { valor: 'false', texto: 'No' }], v === null || v === undefined ? '' : String(v))
        : el('input', { id: idc, type: tipo, value: v ?? '', dataset: { clave }, min: tipo === 'number' ? 0 : null });
      return el('label', { for: idc }, etq, input);
    });
    montar(form, el('div', { class: 'rejilla-2 apilable' }, inputs),
      el('div', { class: 'fila' },
        el('button', { class: 'btn btn-primario', type: 'button', on: { click: unaVez(async () => {
          const p = {};
          for (const lab of inputs) { const i = lab.querySelector('[data-clave]'); p[i.dataset.clave] = i.value === '' ? null : i.value; }
          const { error } = await sb.rpc('guardar_competencia', { p_expediente: e.id, p, p_id: r ? r.id : null });
          if (error) { montar(msg, mensajeError(textoError(error))); return; }
          recargar();
        }) } }, 'Guardar renglón'),
        el('button', { class: 'btn', type: 'button', on: { click: () => montar(form) } }, 'Cancelar')));
  }
  const filasT = filas.map((r) => el('tr', {},
    el('th', { scope: 'row' }, r.competencia), el('td', {}, r.marcas || '—'), el('td', {}, r.aplicacion || '—'), el('td', {}, r.medida || '—'),
    el('td', { class: 'der' }, r.precio === null ? '—' : dinero(r.precio)), el('td', {}, r.promociones || '—'),
    el('td', {}, SINO(r.evidencia)), el('td', {}, SINO(r.llamada_validacion)), el('td', {}, r.observaciones || '—'),
    editable ? el('td', {}, el('div', { class: 'fila', style: { gap: '4px' } },
      el('button', { class: 'btn btn-chico', type: 'button', on: { click: () => abrir(r) } }, 'Editar'),
      el('button', { class: 'btn btn-chico', type: 'button', on: { click: unaVez(async () => {
        const { error } = await sb.rpc('borrar_competencia', { p_id: r.id });
        if (error) { montar(msg, mensajeError(textoError(error))); return; }
        recargar();
      }) } }, 'Quitar'))) : null));
  return el('section', { class: 'tarjeta', 'aria-labelledby': 'comp-t' },
    el('div', { class: 'fila entre' }, el('h2', { id: 'comp-t' }, 'Competencia'),
      editable ? el('button', { class: 'btn btn-chico', type: 'button', on: { click: () => abrir(null) } }, '+ Agregar competencia') : null),
    filas.length ? el('div', { class: 'tabla-caja' }, el('table', {},
      el('thead', {}, el('tr', {}, ['Competencia', 'Marcas', 'Aplicación', 'Medida', 'Precio antes de IVA', 'Otras promociones', 'Evidencia', 'Llamada de validación', 'Observaciones']
        .map((t) => el('th', { scope: 'col' }, t)), editable ? el('th', { scope: 'col' }, '') : null)),
      el('tbody', {}, filasT))) : el('p', { class: 'sub' }, 'Sin competencia registrada.'),
    form, msg);
}

function textoEvento(x) {
  switch (x.evento) {
    case 'creado': return x.detalle && x.detalle.startsWith('Automático') ? 'Prospecto Nuevo: expediente abierto por la interacción del EDN' : 'Primer contacto: pasa a Héctor Real';
    case 'reabierto': return 'Reactivado desde Cte. Sin Interés por nueva interacción';
    case 'etapa': return `${TITULO[x.de] || x.de} → ${TITULO[x.a] || x.a}${x.detalle ? ` (${x.detalle})` : ''}`;
    case 'estado': return `Estado: ${ESTADO_TXT[x.a] || x.a}${x.detalle ? ` (${x.detalle})` : ''}`;
    case 'entregado': return 'Entregado al Centro de Atención';
    case 'validacion': return x.a === 'aceptada' ? 'Aceptado por el Centro de Atención' : `Regresado: ${x.detalle || ''}`;
    case 'primera_compra': return `Primera compra detectada: ${fecha(x.a, true)}`;
    case 'asignado': return x.detalle || 'Asignado al EDN de la zona';
    case 'datos': return x.detalle && x.detalle.startsWith('Corrección') ? x.detalle : 'Datos guardados';
    case 'competencia': return `Competencia · ${x.detalle || ''}`;
    default: return x.evento;
  }
}

function selectorEstado(e, recargar) {
  const motivo = el('input', { 'aria-label': 'Motivo', placeholder: 'Motivo (obligatorio)', hidden: true, style: { width: '220px' } });
  const msg = el('div');
  const sel = selector({ 'aria-label': 'Estado del expediente', class: 'auto' },
    [{ valor: 'activo', texto: 'Estado: Activo' }, { valor: 'pausado', texto: 'Pausado' }, { valor: 'perdido', texto: 'Cte. Sin Interés' }], e.estado);
  const aplicar = el('button', { class: 'btn btn-chico', type: 'button', hidden: true, on: { click: unaVez(async () => {
    if (sel.value !== 'activo' && !motivo.value.trim()) { montar(msg, mensajeError('El motivo es obligatorio.')); return; }
    const { error } = await sb.rpc('cambiar_estado_expediente', { p_id: e.id, p_estado: sel.value, p_motivo: motivo.value || null });
    if (error) { montar(msg, mensajeError(textoError(error))); return; }
    recargar();
  }) } }, 'Aplicar');
  sel.addEventListener('change', () => {
    const cambia = sel.value !== e.estado;
    aplicar.hidden = !cambia;
    motivo.hidden = !cambia || sel.value === 'activo';
  });
  return el('div', { class: 'col', style: { gap: '6px', alignItems: 'flex-end' } }, el('div', { class: 'fila' }, sel, motivo, aplicar), msg);
}

function campoInput(e, [clave, etiqueta, tipo, oblig, opciones], editable) {
  const idc = `f-${clave}`;
  let input;
  if (tipo === 'select') {
    input = selector({ id: idc, disabled: !editable, dataset: { clave } }, [{ valor: '', texto: 'Elige…' }, ...opciones.map(([v, t]) => ({ valor: v, texto: t }))], e[clave] ?? '');
  } else {
    input = el('input', { id: idc, type: tipo, value: e[clave] ?? '', disabled: !editable, dataset: { clave }, min: tipo === 'number' ? 0 : null });
  }
  return el('label', { for: idc }, el('span', { class: oblig ? 'obligatorio' : null }, etiqueta), input);
}

function etapaActual(e, puedeEditar, recargar, nombres) {
  const msg = el('div', { 'aria-live': 'assertive' });
  if (e.etapa === 'por_tomar') {
    return el('section', { class: 'tarjeta' },
      el('h2', { style: { fontSize: '19px' } }, 'Prospecto Nuevo'),
      el('p', { class: 'sub' }, `El EDN pasó esta cuenta ${diasDesde(e.fecha_etapa) > 0 ? `hace ${diasTexto(diasDesde(e.fecha_etapa))}` : 'hoy'}. Al tomarla pasa a Presentación.`),
      msg,
      puedeEditar ? el('div', {}, el('button', { class: 'btn btn-primario', type: 'button', on: { click: unaVez(async (ev) => {
        ev.target.disabled = true;
        const { error } = await sb.rpc('tomar_expediente', { p_id: e.id });
        if (error) { montar(msg, mensajeError(textoError(error))); ev.target.disabled = false; return; }
        recargar();
      }) } }, 'Tomar')) : null);
  }
  if (e.etapa === 'incorporado') {
    return el('section', { class: 'tarjeta' }, el('h2', { style: { fontSize: '19px' } }, '5. Incorporado'),
      el('p', {}, `Primera compra: ${e.primera_compra ? fecha(e.primera_compra, true) : '—'} · ${num(e.meses_con_compra)} meses con compra · incorporado el ${fecha(e.incorporado_en, true)}.`));
  }
  const campos = CAMPOS[e.etapa];
  const bloqueadoCa = e.etapa === 'conexion_ca' && ['pendiente', 'aceptada'].includes(e.ca_validacion);
  const editable = puedeEditar && e.estado === 'activo' && !bloqueadoCa;
  const inputs = campos.map((c) => campoInput(e, c, editable));
  const valores = () => {
    const p = {};
    for (const lab of inputs) {
      const inp = lab.querySelector('[data-clave]');
      p[inp.dataset.clave] = inp.value === '' ? null : inp.value;
    }
    return p;
  };
  const faltan = () => campos.filter(([cl, , , ob]) => ob && !valores()[cl]).map(([, et]) => et)
    .concat(e.etapa === 'presentacion' && valores().pres_resultado !== 'realizada' ? ['Resultado = Realizada'] : [])
    .concat(e.etapa === 'propuesta' && valores().prop_estatus !== 'ganada' ? ['Estatus = Ganada'] : []);
  async function guardar() {
    const { error } = await sb.rpc('guardar_expediente', { p_id: e.id, p: valores() });
    if (error) { montar(msg, mensajeError(textoError(error))); return false; }
    return true;
  }
  const btnGuardar = el('button', { class: 'btn', type: 'button', on: { click: unaVez(async () => { if (await guardar()) { montar(msg, mensajeExito('Guardado.')); setTimeout(recargar, 600); } }) } }, 'Guardar');
  const btnAvanzar = el('button', { class: 'btn btn-primario', type: 'button', on: { click: unaVez(async () => {
    const f = faltan();
    if (f.length) { montar(msg, mensajeError(`Faltan datos para avanzar: ${[...new Set(f)].join(', ')}.`)); return; }
    if (!(await guardar())) return;
    const { error } = await sb.rpc('avanzar_expediente', { p_id: e.id });
    if (error) { montar(msg, mensajeError(textoError(error))); return; }
    recargar();
  }) } }, 'Avanzar');
  const btnEntregar = el('button', { class: 'btn btn-primario', type: 'button', on: { click: unaVez(async () => {
    const f = faltan();
    if (f.length) { montar(msg, mensajeError(`Faltan datos para entregar: ${f.join(', ')}.`)); return; }
    if (!(await guardar())) return;
    const { error } = await sb.rpc('entregar_ca', { p_id: e.id });
    if (error) { montar(msg, mensajeError(textoError(error))); return; }
    recargar();
  }) } }, 'Entregar al Centro de Atención');

  let estadoCa = null;
  let chipFalta = null;
  if (e.etapa === 'conexion_ca') {
    if (e.ca_validacion === 'pendiente') {
      estadoCa = el('div', { class: 'nota-caja' }, `Entregado al Centro de Atención el ${fecha(e.ca_entregado_en)} · `,
        el('span', { class: 'ambar', style: { fontWeight: 600 } }, 'pendiente de que Israel lo acepte'));
      chipFalta = chip('Falta: validación de Israel', 'ambar');
    } else if (e.ca_validacion === 'regresada') {
      estadoCa = el('div', { class: 'error' }, `Regresado por el Centro de Atención el ${fecha(e.ca_validado_en)}: ${e.ca_motivo_regreso || ''}. Corrige y vuelve a entregar.`);
    } else if (e.ca_validacion === 'aceptada') {
      estadoCa = el('div', { class: 'exito' }, `Aceptado por ${nombres[e.ca_validado_por] || 'el Centro de Atención'} el ${fecha(e.ca_validado_en)}. `,
        e.primera_compra ? `Primera compra: ${fecha(e.primera_compra, true)} · ${num(e.meses_con_compra)} mes(es) con compra.` : 'Esperando la primera compra en la venta cargada.');
      chipFalta = chip(e.meses_con_compra >= 2 ? 'Lista para incorporar' : 'Falta: compras en 2 meses', 'ambar');
    }
  }
  const f0 = faltan();
  if (!chipFalta && f0.length && editable) chipFalta = chip(recortar(`Falta: ${[...new Set(f0)].join(', ')}`, 80), 'ambar');

  return el('section', { class: 'tarjeta' },
    el('div', { class: 'fila entre' }, el('h2', { style: { fontSize: '19px' } }, TITULO[e.etapa]), chipFalta),
    el('div', { class: 'rejilla-2 apilable' }, inputs),
    e.etapa === 'conexion_ca' ? el('div', { class: 'peq' }, 'La primera compra no se captura: se detecta sola en la venta cargada con el No. de cliente CRM.') : null,
    estadoCa, msg,
    editable ? el('div', { class: 'fila' },
      e.etapa === 'conexion_ca' ? btnEntregar : btnAvanzar, btnGuardar) : null);
}

function etapasAnteriores(e) {
  const filas = [];
  const idx = ETAPAS.indexOf(e.etapa);
  const etq = (v, lista) => (lista.find((x) => x[0] === v) || [, v])[1];
  if (idx > 0) filas.push(['1. Presentación', [TIPO_TXT[e.pres_medio] || '—', fecha(e.pres_fecha), el('b', { class: 'verde' }, etq(e.pres_resultado, PRES))]]);
  if (idx > 1) filas.push(['2. Inteligencia', [`Decide: ${e.int_decide_nombre || '—'} (${e.int_decide_puesto || '—'})`,
    `consumo ${num(e.int_consumo_mes)} llantas/mes`, `hoy compra a ${e.int_compra_a || '—'}${e.int_condiciones ? `, ${e.int_condiciones}` : ''}`]]);
  if (idx > 2) filas.push(['3. Propuesta', [`${num(e.prop_volumen_mes)} llantas/mes`, e.prop_precio_condiciones,
    e.prop_credito_monto ? `crédito solicitado ${dinero(e.prop_credito_monto)}${e.prop_credito_dias ? ` a ${e.prop_credito_dias} días` : ''}` : null,
    e.prop_guia ? `guía ${e.prop_guia}` : null, el('b', { class: 'verde' }, etq(e.prop_estatus, PROP))]]);
  if (idx > 3) filas.push(['4. Conexión CA', [`Ejecutivo ${e.ca_ejecutivo}`, `No. CRM ${e.ca_id_crm}`, `pide: ${e.ca_quien_pide}`, `paga: ${e.ca_quien_paga}`]]);
  if (!filas.length) return null;
  return el('section', { class: 'tarjeta', style: { gap: 0 } },
    el('h2', { style: { marginBottom: '6px' } }, 'Etapas anteriores · solo lo importante'),
    filas.map(([k, partes]) => el('div', { class: 'resumen-fila' }, el('span', { class: 'k' }, k),
      el('span', {}, partes.filter(Boolean).flatMap((p, i) => (i ? [' · ', p] : [p]))))));
}

function bitacoraCredito(e, filas, nombres, puedeEditar, recargar) {
  const msg = el('div');
  const est = selector({ id: 'cred-estatus' }, CREDITO.map(([v, t]) => ({ valor: v, texto: t })));
  const com = el('input', { id: 'cred-coment', placeholder: 'Comentario (opcional)' });
  return el('section', { class: 'tarjeta' },
    el('div', { class: 'fila entre' }, el('h2', {}, 'Bitácora de crédito'), filas[0] ? chip(CREDITO_TXT[filas[0].estatus], 'azul') : null),
    el('div', { class: 'peq' }, 'Informativa: no detiene el avance.'),
    filas.length ? el('div', { class: 'col', style: { gap: '8px', fontSize: '13px' } }, filas.map((b) => el('div', { class: 'fila', style: { gap: '10px', alignItems: 'flex-start', flexWrap: 'nowrap' } },
      el('span', { class: 'sub', style: { flex: '0 0 50px' } }, fecha(b.fecha)),
      el('span', {}, el('b', {}, CREDITO_TXT[b.estatus]), b.comentario ? ` · ${b.comentario}` : '', el('span', { class: 'sub' }, ` · ${nombres[b.usuario_id] || ''}`)))))
      : el('p', { class: 'sub' }, 'Sin registros.'),
    puedeEditar ? el('div', { class: 'col', style: { borderTop: '1px solid var(--linea)', paddingTop: '12px', gap: '8px' } },
      el('label', { for: 'cred-estatus' }, 'Nuevo estatus', est), el('label', { for: 'cred-coment' }, 'Comentario', com), msg,
      el('button', { class: 'btn', type: 'button', style: { alignSelf: 'flex-start' }, on: { click: unaVez(async () => {
        const { data: u } = await sb.auth.getUser();
        const { error } = await sb.from('credito_bitacora').insert({ expediente_id: e.id, estatus: est.value, comentario: com.value.trim() || null, usuario_id: u.user.id });
        if (error) { montar(msg, mensajeError(textoError(error))); return; }
        recargar();
      }) } }, 'Agregar')) : null);
}
