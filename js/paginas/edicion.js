// Edición de clientes con cambios por impactar en CRM (C03-E8, D-73, D-74). Sustituye "Solicitar corrección".
// La base valida permisos y valores (editar_cliente, guardar_contacto, baja_contacto); la pantalla solo ofrece
// lo que la ficha dice que el usuario puede editar.
import { sb } from '../supabase.js';
import { el, montar, chip, num, fecha, mensajeError, mensajeExito, textoError, selector } from '../ui.js';

const ETIQUETA = {
  parque_vehicular: 'Parque vehicular', camiones: 'Camiones', direccion: 'Dirección', cp: 'Código postal',
  poblacion: 'Población', abreviacion: 'Abreviacion (EDN asignado)', sucursal: 'Sucursal', segmento: 'Segmento',
  subsegmento: 'Subsegmento',
};
const SECCIONES = [
  { id: 'unidades', titulo: 'Parque y dirección', campos: ['parque_vehicular', 'camiones', 'direccion', 'cp', 'poblacion'] },
  { id: 'asignacion', titulo: 'Asignación', campos: ['abreviacion', 'sucursal'] },
  { id: 'clasificacion', titulo: 'Clasificación', campos: ['segmento', 'subsegmento'] },
];

let catalogos = null;
async function cargarCatalogos() {
  if (catalogos) return catalogos;
  const { data, error } = await sb.rpc('catalogos_edicion');
  if (error) throw error;
  catalogos = data || { sucursales: [], subsegmentos: [], segmentos: [], abreviaciones: [] };
  return catalogos;
}

// Catálogo con opción vacía y con el valor actual aunque no esté en el catálogo: guardar otra cosa de la sección
// nunca cambia este campo sin que el usuario lo elija.
function opciones(lista, actual) {
  const l = [{ valor: '', texto: '— sin valor —' }, ...lista];
  if (actual && !lista.includes(String(actual))) l.push(String(actual));
  return l;
}

/** Vuelve a pintar la ficha y regresa el foco a la sección editada, con aviso para el lector de pantalla. */
async function recargarEn(recargar, selector, texto) {
  await recargar();
  const destino = document.querySelector(selector);
  if (destino) {
    destino.focus();
    const aviso = document.getElementById('aviso-edicion');
    if (aviso) aviso.textContent = texto;
  }
}

const marcaPendiente = (p) => chip(p.estado === 'enviado' ? 'enviado a TI' : 'pendiente de CRM', 'ambar');

/** Abreviaciones de EDN inactivos (D-81). Si no se pueden leer, solo se pierde la distinción. */
export async function leerInactivas() {
  const { data } = await sb.rpc('abreviaciones_inactivas');
  return data || [];
}
/** Texto de una Abreviacion que no le cuenta a nadie. */
export const sinEdn = (abrev, inactivas) => ((inactivas || []).includes(String(abrev).trim().toUpperCase()) ? 'EDN inactivo' : 'sin EDN');

function valorVisible(d, campo) {
  const v = d[campo];
  if (v === null || v === undefined || v === '') return '—';
  if (campo === 'parque_vehicular' || campo === 'camiones') return num(v);
  if (campo === 'abreviacion') return `${v} · ${d.edn_abreviacion || sinEdn(v, d.inactivas)}`;
  return String(v);
}

/** Tarjeta "Datos del CRM" con edición por sección. */
export function tarjetaDatosCrm(d, recargar) {
  const pend = d.pendientes_crm || {};
  const edit = d.editable || {};
  return el('section', { class: 'tarjeta', 'aria-labelledby': 'datos-crm-t' },
    el('h2', { id: 'datos-crm-t' }, 'Datos del CRM'),
    el('p', { class: 'peq' }, 'Lo que edites se ve de inmediato aquí y queda pendiente de impactar en el CRM; el administrador lo envía a TI.'),
    el('p', { id: 'aviso-edicion', class: 'peq aviso-vivo', role: 'status', 'aria-live': 'polite' }),
    SECCIONES.map((s) => seccion(d, s, pend, edit, recargar)));
}

function seccion(d, s, pend, edit, recargar) {
  const caja = el('div', { class: 'col', style: { gap: '6px' }, dataset: { seccion: s.id } });
  const editables = s.campos.filter((c) => edit[c]);
  function vista() {
    montar(caja,
      el('div', { class: 'fila entre' }, el('h3', { style: { margin: 0 } }, s.titulo),
        editables.length ? el('button', { class: 'btn btn-chico', type: 'button', 'aria-label': `Editar ${s.titulo.toLowerCase()}`,
          on: { click: formulario } }, 'Editar') : null),
      el('div', { class: 'rejilla-2', style: { fontSize: '13px' } }, s.campos.map((c) => el('div', { dataset: { campo: c } },
        el('div', { class: 'peq' }, ETIQUETA[c]),
        el('b', {}, valorVisible(d, c)), pend[c] ? [' ', marcaPendiente(pend[c])] : null))));
  }
  async function formulario() {
    const msg = el('div', { 'aria-live': 'assertive' });
    let cat;
    try { cat = await cargarCatalogos(); } catch (e) { montar(msg, mensajeError(textoError(e))); }
    const entradas = {};
    const campos = editables.map((c) => {
      const id = `ed-${c}`;
      const actual = d[c] ?? '';
      let control;
      if (c === 'sucursal') control = selector({ id }, opciones((cat?.sucursales || []).map(String), actual), actual);
      else if (c === 'subsegmento') control = selector({ id }, opciones((cat?.subsegmentos || []).map((x) => x.subsegmento), actual), actual);
      else if (c === 'segmento') control = selector({ id }, opciones(cat?.segmentos || [], actual), actual);
      else if (c === 'parque_vehicular' || c === 'camiones') control = el('input', { id, type: 'number', min: 0, step: 1, inputmode: 'numeric', value: actual });
      else if (c === 'cp') control = el('input', { id, inputmode: 'numeric', maxlength: 5, pattern: '[0-9]{5}', value: actual });
      else if (c === 'abreviacion') {
        const lista = el('datalist', { id: 'ed-abrev-lista' }, (cat?.abreviaciones || []).map((a) => el('option', { value: a.abreviacion }, a.edn)));
        control = el('input', { id, list: 'ed-abrev-lista', autocomplete: 'off', value: actual });
        entradas[c] = control;
        return el('label', { for: id }, ETIQUETA[c], control, lista);
      } else control = el('input', { id, autocomplete: 'off', value: actual, maxlength: 200 });
      entradas[c] = control;
      return el('label', { for: id }, ETIQUETA[c], control);
    });
    const com = el('input', { id: `ed-com-${s.id}`, maxlength: 500, placeholder: 'Por qué cambia (opcional)' });
    const guardar = el('button', { class: 'btn btn-primario', type: 'button', on: { click: async () => {
      const cambios = {};
      for (const [c, inp] of Object.entries(entradas)) {
        const v = inp.value.trim();
        if (v !== String(d[c] ?? '')) cambios[c] = v === '' ? null : v;
      }
      if (!Object.keys(cambios).length) { vista(); return; }
      guardar.disabled = true;
      const { error } = await sb.rpc('editar_cliente', { p_id_crm: d.id_crm, p_campos: cambios, p_comentario: com.value.trim() || null });
      if (error) { montar(msg, mensajeError(textoError(error))); guardar.disabled = false; return; }
      recargarEn(recargar, `[data-seccion="${s.id}"] button`, 'Guardado. Queda pendiente de impactar en el CRM.');
    } } }, 'Guardar');
    montar(caja, el('h3', { style: { margin: 0 } }, `Editar · ${s.titulo}`), campos,
      el('label', { for: com.id }, 'Comentario', com), msg,
      el('div', { class: 'fila' }, guardar, el('button', { class: 'btn', type: 'button', on: { click: () => {
        vista(); caja.querySelector('button')?.focus();
      } } }, 'Cancelar')));
    campos[0]?.querySelector('input,select')?.focus();
  }
  vista();
  return caja;
}

/** Tarjeta de contactos: alta, edición y baja (D-74: los mismos que editan el cliente, más negociación). */
export function tarjetaContactos(d, recargar) {
  const puede = Boolean(d.editable?.contacto);
  const caja = el('div', { class: 'col', style: { gap: '8px' } });
  const lista = d.contactos || [];
  function pintar() {
    montar(caja,
      lista.length ? lista.map((k) => renglonContacto(d, k, puede, recargar)) : el('p', { class: 'sub' }, 'Sin contactos en el CRM.'),
      puede ? el('button', { class: 'btn btn-chico', type: 'button', on: { click: () => formularioContacto(caja, d, null, recargar, pintar) } }, 'Agregar contacto') : null);
  }
  pintar();
  return el('section', { class: 'tarjeta', 'aria-labelledby': 'cont-t' }, el('h2', { id: 'cont-t' }, 'Contactos'), caja);
}

function renglonContacto(d, k, puede, recargar) {
  const msg = el('div', { 'aria-live': 'assertive' });
  const fila = el('div', { style: { fontSize: '13px' }, dataset: { contacto: k.id } });
  const pintar = () => montar(fila,
    el('b', {}, k.nombre || 'Contacto sin nombre'), k.puesto ? ` · ${k.puesto}` : '',
    k.pendiente_crm ? [' ', chip('pendiente de CRM', 'ambar')] : (k.origen === 'beta' ? [' ', chip('nuevo en el CRM beta', 'azul')] : null),
    el('br'),
    el('span', { class: 'sub' }, [k.celular, k.telefono, k.email].filter(Boolean).join(' · ') || 'sin datos de contacto'),
    puede ? el('div', { class: 'fila', style: { marginTop: '4px' } },
      el('button', { class: 'btn btn-chico', type: 'button', 'aria-label': `Editar contacto ${k.nombre || ''}`,
        on: { click: () => formularioContacto(fila, d, k, recargar, pintar) } }, 'Editar'),
      el('button', { class: 'btn btn-chico', type: 'button', 'aria-label': `Dar de baja contacto ${k.nombre || ''}`, on: { click: async (e) => {
        if (!window.confirm(`¿Dar de baja a ${k.nombre || 'este contacto'}? Queda registrado para TI.`)) return;
        e.currentTarget.disabled = true;
        const { error } = await sb.rpc('baja_contacto', { p_id_crm: d.id_crm, p_contacto_id: k.id, p_comentario: null });
        if (error) { montar(msg, mensajeError(textoError(error))); e.target.disabled = false; return; }
        recargarEn(recargar, '#cont-t + .col > button:last-child', 'Contacto dado de baja. Queda pendiente de impactar en el CRM.');
      } } }, 'Dar de baja')) : null, msg);
  pintar();
  return fila;
}

function formularioContacto(caja, d, k, recargar, cancelar) {
  const sufijo = k ? k.id.replace(/[^a-z0-9]/gi, '') : 'nuevo';
  const campos = [['nombre', 'Nombre'], ['puesto', 'Puesto'], ['celular', 'Celular'], ['telefono', 'Teléfono'], ['email', 'Correo']];
  const entradas = Object.fromEntries(campos.map(([c]) => [c, el('input', {
    id: `ct-${c}-${sufijo}`, value: k?.[c] ?? '', autocomplete: 'off', maxlength: c === 'email' || c === 'nombre' || c === 'puesto' ? 120 : 20,
    type: c === 'email' ? 'email' : (c === 'celular' || c === 'telefono' ? 'tel' : 'text'),
    inputmode: c === 'celular' || c === 'telefono' ? 'tel' : null, required: c === 'nombre' })]));
  const com = el('input', { id: `ct-com-${sufijo}`, maxlength: 500, placeholder: 'Comentario (opcional)' });
  const msg = el('div', { 'aria-live': 'assertive' });
  const guardar = el('button', { class: 'btn btn-primario', type: 'button', on: { click: async () => {
    const datos = {};
    for (const [c] of campos) {
      const v = entradas[c].value.trim();
      if (!k || v !== String(k[c] ?? '')) datos[c] = v === '' ? null : v;
    }
    if (!k && !datos.nombre) { montar(msg, mensajeError('Escribe el nombre del contacto.')); return; }
    if (k && !Object.keys(datos).length) { cancelar(); return; }
    guardar.disabled = true;
    const { error } = await sb.rpc('guardar_contacto', { p_id_crm: d.id_crm, p_contacto_id: k ? k.id : null, p_datos: datos,
      p_comentario: com.value.trim() || null });
    if (error) { montar(msg, mensajeError(textoError(error))); guardar.disabled = false; return; }
    recargarEn(recargar, '#cont-t + .col > button:last-child', 'Contacto guardado. Queda pendiente de impactar en el CRM.');
  } } }, k ? 'Guardar contacto' : 'Agregar');
  montar(caja, el('div', { class: 'col', style: { gap: '6px' } },
    el('h3', { style: { margin: 0 } }, k ? 'Editar contacto' : 'Nuevo contacto'),
    campos.map(([c, t]) => el('label', { for: entradas[c].id }, t, entradas[c])),
    el('label', { for: com.id }, 'Comentario', com), msg,
    el('div', { class: 'fila' }, guardar, el('button', { class: 'btn', type: 'button', on: { click: cancelar } }, 'Cancelar'))));
  entradas.nombre.focus();
}

// ---------------------------------------------------------------- Admin: cambios por impactar (D-73)
const ESTADO_TXT = { pendiente: 'Pendiente', enviado: 'Enviado a TI', impactado: 'Impactado', sustituido: 'Sustituido por CRM' };
const ESTADO_COLOR = { pendiente: 'ambar', enviado: 'azul', impactado: 'verde', sustituido: 'gris' };
const CAMPO_TXT = { ...ETIQUETA, alta: 'contacto nuevo', baja: 'baja de contacto', nombre: 'nombre', puesto: 'puesto',
  telefono: 'teléfono', celular: 'celular', email: 'correo', nuevo: 'contacto nuevo', asesor: 'asesor', status: 'status', rfc: 'RFC', agrupador: 'agrupador' };

export function seccionCambiosCrm(usuarios) {
  const caja = el('div', { class: 'col', style: { gap: '8px' } });
  const f = { estado: 'pendiente', desde: '', hasta: '', usuario: '', campo: '' };
  const msg = el('div', { 'aria-live': 'polite' });
  const lista = el('div');
  let filas = [];
  const sel = new Set();
  const campoSel = selector({ id: 'cc-campo' }, [{ valor: '', texto: 'Todos' }, ...Object.entries(CAMPO_TXT).map(([v, t]) => ({ valor: v, texto: t }))], '');
  const filtros = el('div', { class: 'fila', style: { gap: '8px', alignItems: 'flex-end' } },
    el('label', { for: 'cc-estado' }, 'Estado', selector({ id: 'cc-estado', on: { change: (e) => { f.estado = e.target.value; pintar(); } } },
      [{ valor: '', texto: 'Todos' }, ...Object.entries(ESTADO_TXT).map(([v, t]) => ({ valor: v, texto: t }))], f.estado)),
    el('label', { for: 'cc-desde' }, 'Desde', el('input', { id: 'cc-desde', type: 'date', on: { change: (e) => { f.desde = e.target.value; pintar(); } } })),
    el('label', { for: 'cc-hasta' }, 'Hasta', el('input', { id: 'cc-hasta', type: 'date', on: { change: (e) => { f.hasta = e.target.value; pintar(); } } })),
    el('label', { for: 'cc-usuario' }, 'Usuario', selector({ id: 'cc-usuario', on: { change: (e) => { f.usuario = e.target.value; pintar(); } } },
      [{ valor: '', texto: 'Todos' }, ...usuarios.map((u) => ({ valor: u.id, texto: u.nombre }))], '')),
    el('label', { for: 'cc-campo' }, 'Campo', campoSel));
  campoSel.addEventListener('change', (e) => { f.campo = e.target.value; pintar(); });
  const btnExcel = el('button', { class: 'btn btn-chico', type: 'button', on: { click: () => descargarExcel(filas) } }, 'Descargar Excel');
  const btnEnviar = el('button', { class: 'btn btn-chico btn-primario', type: 'button', on: { click: async () => {
    if (!sel.size) { montar(msg, mensajeError('Selecciona los cambios que ya enviaste a TI.')); return; }
    btnEnviar.disabled = true;
    const { data, error } = await sb.rpc('marcar_cambios_enviados', { p_ids: [...sel] });
    btnEnviar.disabled = false;
    if (error) { montar(msg, mensajeError(textoError(error))); return; }
    montar(msg, mensajeExito(data === 1 ? '1 cambio marcado como enviado a TI.' : `${num(data)} cambios marcados como enviados a TI.`));
    sel.clear();
    pintar();
  } } }, 'Marcar como enviado');

  let turno = 0;
  async function pintar() {
    const mio = ++turno;
    const { data, error } = await sb.rpc('cambios_por_impactar', { p: { ...f } });
    if (mio !== turno) return;  // llegó tarde: ya hay una consulta más nueva
    if (error) { montar(lista, mensajeError(textoError(error))); return; }
    filas = data || [];
    for (const id of [...sel]) if (!filas.some((x) => x.id === id && x.estado === 'pendiente')) sel.delete(id);
    const pend = filas.filter((x) => x.estado === 'pendiente');
    const todos = el('input', { type: 'checkbox', id: 'cc-todos', 'aria-label': 'Seleccionar todos los pendientes',
      checked: pend.length > 0 && pend.every((x) => sel.has(x.id)),
      on: { change: (e) => { filas.filter((x) => x.estado === 'pendiente').forEach((x) => (e.target.checked ? sel.add(x.id) : sel.delete(x.id))); pintar(); } } });
    montar(lista, filas.length >= 2000 ? el('p', { class: 'peq' }, 'Se muestran los 2,000 más recientes: usa los filtros para ver el resto (los pendientes salen todos).') : null,
      filas.length ? el('div', { style: { overflowX: 'auto' } }, el('table', { class: 't', style: { minWidth: '900px' } },
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, todos), ['No. CRM', 'Cliente', 'Campo', 'Antes', 'Nuevo', 'Quién', 'Cuándo', 'Estado']
        .map((t) => el('th', { scope: 'col' }, t)))),
      el('tbody', {}, filas.map((x) => el('tr', { dataset: { cambio: x.id } },
        el('td', {}, x.estado === 'pendiente' ? el('input', { type: 'checkbox', checked: sel.has(x.id), 'aria-label': `Seleccionar cambio de ${x.cliente || x.id_crm}`,
          on: { change: (e) => (e.target.checked ? sel.add(x.id) : sel.delete(x.id)) } }) : null),
        el('td', {}, x.id_crm), el('td', {}, x.cliente || '—'),
        el('td', {}, x.entidad === 'contacto' ? `Contacto${x.contacto ? ` ${x.contacto}` : ''} · ${CAMPO_TXT[x.campo] || x.campo}` : (CAMPO_TXT[x.campo] || x.campo)),
        el('td', {}, x.valor_anterior ?? '—'), el('td', {}, el('b', {}, x.valor_nuevo ?? '—')),
        el('td', {}, x.quien || '—'), el('td', {}, fecha(x.creado_en)),
        el('td', {}, chip(ESTADO_TXT[x.estado], ESTADO_COLOR[x.estado]),
          x.estado === 'sustituido' && x.valor_archivo !== null ? el('div', { class: 'peq' }, `el CRM trae: ${x.valor_archivo}`) : null))))))
      : el('p', { class: 'sub' }, 'Sin cambios con estos filtros.'));
  }
  montar(caja, filtros, el('div', { class: 'fila' }, btnExcel, btnEnviar), msg, lista);
  pintar();
  return caja;
}

async function descargarExcel(filas) {
  const XLSX = await import('../../vendor/xlsx-0.20.3.js');
  const datos = filas.map((x) => ({
    'ID CRM': x.id_crm, Cuenta: x.cuenta, Cliente: x.cliente, Entidad: x.entidad === 'contacto' ? `Contacto${x.contacto ? ` ${x.contacto}` : ''}` : 'Cliente',
    Campo: CAMPO_TXT[x.campo] || x.campo, 'Valor anterior': x.valor_anterior, 'Valor nuevo': x.valor_nuevo,
    Comentario: x.comentario, 'Quién': x.quien, 'Cuándo': x.creado_en ? new Date(x.creado_en).toLocaleString('es-MX') : null,
    Estado: ESTADO_TXT[x.estado],
  }));
  const hoja = XLSX.utils.json_to_sheet(datos);
  const libro = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(libro, hoja, 'Cambios por impactar');
  XLSX.writeFile(libro, `cambios_por_impactar_${new Date().toISOString().slice(0, 10)}.xlsx`);
}
