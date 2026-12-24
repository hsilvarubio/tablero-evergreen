// Agenda calculada (C01-E8, mockups Main y AgendaHR). Sin depender de fechas capturadas.
import { sb } from '../supabase.js';
import { el, montar, chip, vacio, num, fecha, mesLargo, fechaLarga, mensajeError, textoError, cargando, selector, tabla, subsegCorto } from '../ui.js';
import { controlVista, lista } from '../lista.js';

function ligaTarea(f) {
  const q = new URLSearchParams();
  if (f.id_crm) q.set('id_crm', f.id_crm);
  if (f.prospecto_id) q.set('prospecto', f.prospecto_id);
  if (f.objetivo) q.set('objetivo', f.objetivo);
  return `#/interaccion?${q.toString()}`;
}

/** Renglón de "Hoy te toca" del EDN: lleva a la interacción con el objetivo precargado. */
function tareaEdn(f, n, accion) {
  if (f.tipo === 'tripartita') return tareaTripartita(f, n, accion);
  const urgente = f.prioridad <= 2;
  return el('a', { class: 'tarea', href: ligaTarea(f) },
    el('div', { class: 'n-circ', 'aria-hidden': 'true' }, String(n)),
    el('div', { class: 'col', style: { gap: '3px', flex: 1 } },
      el('div', { class: ['tarea-tit', urgente && 'urgente'] }, f.texto),
      el('div', { style: { fontWeight: 600, fontSize: '14px' } }, f.nombre),
      (f.chip || f.con_saldo_vencido) ? el('div', { class: 'fila', style: { gap: '4px' } },
        f.chip ? chip(f.chip, f.color || 'gris') : null,
        f.con_saldo_vencido ? chip('con saldo vencido', 'rojo') : null) : null));
}

/** "Hoy te toca" del EDN: tabla en computadora, tarjetas en celular. */
export function listaTareas(filas, control) {
  const n = new Map(filas.map((f, i) => [f, i + 1]));
  return lista({ control, filas, minAncho: 760, tarjetas: (l, acciones) => el('div', { class: 'col', style: { gap: '8px' } }, l.map((f, i) => tareaEdn(f, i + 1, acciones[i]))),
    preparar: (f) => (f.tipo === 'tripartita' ? accionTripartita({ id: f.tripartita_id, nombre: f.nombre }) : null),
    atributos: (f) => (f.tipo === 'tripartita' ? { dataset: { tripartita: f.tripartita_id } } : {}),
    columnas: [
      { titulo: '#', ancho: '4%', celda: (f) => String(n.get(f)) },
      { titulo: 'Cliente', ancho: '30%', en: 'nombre', celda: (f) => (f.tipo === 'tripartita' ? f.nombre : el('a', { href: ligaTarea(f) }, f.nombre)) },
      { titulo: 'Qué te toca', celda: (f) => [el('span', { class: f.prioridad <= 2 ? 'rojo' : null }, f.texto), f.tipo === 'tripartita' ? el('div', { class: 'peq' }, f.objetivo) : null] },
      { titulo: 'Situación', ancho: '20%', celda: (f) => el('div', { class: 'fila', style: { gap: '4px' } }, f.chip ? chip(f.chip, f.color || 'gris') : null,
        f.con_saldo_vencido ? chip('con saldo vencido', 'rojo') : null) },
      { titulo: 'Acción', ancho: '18%', celda: (f, accion) => accion || el('a', { href: ligaTarea(f) }, 'Registrar interacción') }] });
}

/** Tripartita en la agenda del EDN: se marca realizada ahí mismo (D-53). `accion`: nota y botón, los mismos en las dos vistas. */
function tareaTripartita(f, n, accion) {
  return el('div', { class: 'tarea', dataset: { tripartita: f.tripartita_id } },
    el('div', { class: 'n-circ', 'aria-hidden': 'true' }, String(n)),
    el('div', { class: 'col', style: { gap: '6px', flex: 1 } },
      el('div', { class: 'tarea-tit' }, f.texto),
      el('div', { style: { fontWeight: 600, fontSize: '14px' } }, f.nombre),
      el('div', { class: 'peq' }, f.objetivo),
      f.chip ? el('div', {}, chip(f.chip, f.color || 'azul')) : null,
      accion));
}

/** Llamadas tripartitas pendientes (D-53): las ven sus 4 participantes y cualquiera la marca realizada. */
export function seccionTripartitas(filas, control) {
  return el('section', { class: 'grupo', id: 'tripartitas' },
    el('h2', { class: 'grupo-cab' }, 'Llamadas tripartitas', chip(String(filas.length), filas.length ? 'azul' : 'gris')),
    filas.length ? lista({ control, filas, minAncho: 760, atributos: (t) => ({ dataset: { tripartita: t.id } }), preparar: accionTripartita, columnas: [
      { titulo: 'Cliente', ancho: '26%', en: 'nombre', celda: (t) => t.nombre },
      { titulo: 'Fecha', ancho: '14%', en: 'sub', celda: (t) => [fechaCorta(t.fecha), t.vencida ? [' ', chip('vencida', 'rojo')] : null] },
      { titulo: 'EDN', ancho: '14%', en: 'sub', celda: (t) => `EDN ${t.edn || '—'}` },
      { titulo: 'Ejecutiva', ancho: '14%', en: 'sub', celda: (t) => t.ejecutiva },
      { titulo: 'Nota', en: 'accion', celda: (t, nodo) => nodo }] })
      : el('p', { class: 'sub' }, 'Sin llamadas pendientes.'));
}

function accionTripartita(t) {
  const nota = el('input', { 'aria-label': `Nota de la llamada con ${t.nombre}`, placeholder: 'Nota (opcional)', style: { flex: '1 1 160px', width: 'auto' } });
  const msg = el('span', { 'aria-live': 'assertive' });
  const caja = el('div', { class: 'fila', style: { gap: '8px', flex: 1 } }, nota,
    el('button', { type: 'button', class: 'btn btn-chico', on: { click: async (e) => {
      const b = e.currentTarget; b.disabled = true;
      const { error } = await sb.rpc('marcar_tripartita', { p_id: t.id, p_nota: nota.value || null });
      if (error) { montar(msg, mensajeError(textoError(error))); b.disabled = false; return; }
      montar(caja, el('span', { class: 'verde' }, `Realizada: ${t.nombre}`));
    } } }, 'Realizada'), msg);
  return caja;
}

const AVISO_COLOR = { nuevo: 'azul', cotizacion: 'gris', sin_seguimiento: 'ambar', compromiso_vencido: 'rojo', sin_interes: 'ambar' };
/** Avisos de incorporación (D-55), con fecha y enlace al expediente. */
export function seccionAvisos(avisos, control) {
  return el('section', { class: 'grupo', id: 'avisos' },
    el('h2', { class: 'grupo-cab' }, 'Avisos', chip(String(avisos.length), avisos.length ? 'ambar' : 'gris')),
    avisos.length ? lista({ control, filas: avisos, minAncho: 700, columnas: [
      { titulo: 'Cliente', ancho: '34%', en: 'nombre', celda: (a) => el('a', { href: `#/expediente/${a.expediente_id}` }, a.nombre) },
      { titulo: 'EDN', ancho: '18%', en: 'sub', celda: (a) => a.edn || '—' },
      { titulo: 'Aviso', en: 'estado', celda: (a) => chip(a.texto, AVISO_COLOR[a.tipo] || 'gris') },
      { titulo: 'Fecha', ancho: '12%', en: 'sub', celda: (a) => fechaCorta(a.fecha) }] })
      : el('p', { class: 'sub' }, 'Sin avisos.'));
}

function fechaCorta(iso) {
  return iso ? fecha(iso) : '—';
}

const GRUPOS = [
  [1, 'Tomar clientes con primer contacto'],
  [11, 'Caída de clientes MACRO y GRANDES (mayor venta perdida primero)'],
  [12, 'MACRO y GRANDES: un solo mes con compra y 60 días sin comprar'],
  [13, 'Crédito Express: recabar documentación'],
  [2, 'Presentaciones de hoy y mañana'],
  [3, 'Agendar presentaciones con el EDN'],
  [4, 'Conectar propuestas ganadas con el Centro de Atención'],
  [5, 'Propuestas: cerrar y dar seguimiento'],
  [6, 'Completar inteligencia'],
  [8, 'Aceptados por el CA sin compra en 45 días'],
];

let quien = 'yo';

export async function render(cont, ctx) {
  if (['comercial', 'negociacion'].includes(ctx?.perfil?.rol)) return renderComercial(cont, ctx);
  const { data: edns, error } = await sb.from('perfiles').select('id, nombre, zona').eq('rol', 'edn').eq('activo', true).order('nombre');
  if (error) throw error;
  const sel = selector({ id: 'quien', class: 'auto', on: { change: (e) => { quien = e.target.value; pintar(); } } },
    [{ valor: 'yo', texto: 'Héctor Real' }, { valor: 'equipo', texto: 'Todo el equipo' },
      ...edns.map((e) => ({ valor: e.id, texto: `${e.nombre}${e.zona ? ` · ${e.zona}` : ''}` }))], quien);
  const zona = el('div', { class: 'col', style: { gap: '16px' } });
  const control = controlVista('agenda', 'Cómo ver la agenda');
  cont.classList.add('ancho-total');
  montar(cont,
    el('div', { class: 'encabezado' },
      el('div', {}, el('h1', {}, 'Agenda de hoy'),
        el('div', { class: 'sub' }, `${fechaLarga()} · armada por prioridad, sin depender de fechas capturadas`)),
      el('div', { class: 'fila' }, el('label', { for: 'quien', style: { flexDirection: 'row', alignItems: 'center', gap: '8px' } }, 'Quién', sel), control.nodo)),
    zona);

  async function pintar() {
    montar(zona, cargando());
    try {
      const hoy = new Date();
      const avance = sb.rpc('desempeno_edn', { p_anio: hoy.getFullYear(), p_mes: hoy.getMonth() + 1 });
      let principal;
      if (quien === 'yo') principal = await agendaPuente(control);
      else if (quien === 'equipo') principal = await agendaEquipo(control);
      else principal = await agendaDeEdn(quien, control);
      const cajaAvance = el('div');
      montar(zona, principal, cajaAvance);  // la lista no espera al avance
      const av = await avance;
      montar(cajaAvance, tablaAvance(av.data || [], hoy));
    } catch (e) {
      montar(zona, mensajeError(textoError(e)));
    }
  }
  await pintar();
}

const ligaPendiente = (f) => (f.expediente_id ? `#/expediente/${f.expediente_id}` : `#/clientes/${encodeURIComponent(f.id_crm)}`);

async function agendaPuente(control) {
  const { data, error } = await sb.rpc('agenda_puente');
  if (error) throw error;
  let n = 0;
  const grupos = GRUPOS.map(([p, titulo]) => {
    const filas = data.filas.filter((f) => f.prioridad === p);
    if (!filas.length) return null;
    n += 1;
    return el('section', { class: 'grupo', dataset: { prioridad: p } },
      el('h2', { class: 'grupo-cab' }, el('span', { class: 'n-circ', 'aria-hidden': 'true' }, String(n)), titulo,
        chip(String(filas.length), p === 1 ? 'rojo' : 'gris')),
      lista({ control, filas, minAncho: 760, columnas: [
        { titulo: 'Cliente', ancho: '30%', en: 'nombre', celda: (f) => el('a', { href: ligaPendiente(f) }, f.nombre) },
        { titulo: 'Subsegmento', ancho: '16%', en: 'sub', celda: (f) => f.corto || subsegCorto(f.subsegmento) },
        { titulo: 'EDN', ancho: '16%', en: 'sub', celda: (f) => f.edn || '—' },
        { titulo: 'Detalle', en: 'estado', celda: (f) => el('span', { class: f.prioridad === 1 && f.orden >= 3 ? 'rojo' : 'sub' }, f.detalle) },
        { titulo: 'Acción', ancho: '14%', en: 'accion', celda: (f) => el('a', { href: ligaPendiente(f) }, f.accion) }] }));
  }).filter(Boolean);
  const negs = data.negociaciones || [];
  return el('div', { class: 'col', style: { gap: '10px' } },
    seccionTripartitas(data.tripartitas || [], control),
    seccionAvisos(data.avisos || [], control),
    grupos.length ? grupos : vacio('Sin pendientes de expedientes.'),
    el('section', { class: 'grupo' },
      el('h2', { class: 'grupo-cab' }, 'Negociaciones con 5+ días sin movimiento',
        chip(String(negs.length), negs.length ? 'rojo' : 'gris')),
      negs.length ? lista({ control, filas: negs, minAncho: 700, columnas: [
        { titulo: 'Cliente', ancho: '30%', en: 'nombre', celda: (n) => n.cliente },
        { titulo: 'Llantas', ancho: '16%', en: 'cifra', celda: (n) => num(n.volumen) },
        { titulo: 'Responsable', ancho: '16%', en: 'sub', celda: (n) => n.responsable || '—' },
        { titulo: 'Situación', en: 'estado', celda: (n) => el('span', { class: 'rojo' }, `${n.dias} días sin movimiento`) },
        { titulo: 'Acción', ancho: '14%', en: 'accion', celda: () => el('a', { href: '#/negociaciones' }, 'Abrir') }] }) : null));
}

async function agendaDeEdn(id, control) {
  const { data, error } = await sb.rpc('agenda_edn', { p_usuario: id });
  if (error) throw error;
  return el('div', { class: 'col', style: { gap: '8px' } },
    data.zona_sin_asignar ? el('div', { class: 'aviso ambar' }, el('b', {}, 'Zona aún no asignada: '), 'solo se ve lo que el EDN registró.') : null,
    data.filas.length ? listaTareas(data.filas.slice(0, 20), control) : vacio('Sin pendientes.'));
}

async function agendaEquipo(control) {
  const { data, error } = await sb.rpc('agenda_equipo');
  if (error) throw error;
  if (!data.length) return vacio('No hay EDN activos.');
  return el('div', { class: 'col', style: { gap: '10px' } }, data.map((e) => el('section', { class: 'grupo' },
    el('h2', { class: 'grupo-cab' }, `${e.nombre}${e.zona ? ` · ${e.zona}` : ' · sin zona'}`),
    e.filas.length ? listaTareas(e.filas, control) : el('p', { class: 'sub' }, 'Sin pendientes.'))));
}

function tablaAvance(filas, hoy) {
  return el('section', { class: 'tarjeta' },
    el('h2', {}, `Avance de los EDN · ${mesLargo(hoy.getMonth() + 1)}`),
    filas.length ? el('div', { style: { overflowX: 'auto' } }, tabla(
      [{ titulo: 'EDN', ancho: '34%' }, { titulo: 'Interacc. sem.', der: true }, { titulo: '1er contacto', der: true }, { titulo: 'Cuentas / 3', der: true }],
      filas.map((e) => el('tr', {}, el('th', { scope: 'row' }, `${e.nombre.split(' ')[0]} · ${e.zona || 's/z'}`),
        el('td', { class: 'der' }, num(e.interacciones_semana)), el('td', { class: 'der' }, num(e.primeros_contactos)),
        el('td', { class: 'der' }, num(e.ganadas))))))
      : vacio('Sin EDN activos'));
}

// ------------------------------------------------------------------ Agenda de Armando y de las ejecutivas (C02-E5)
async function renderComercial(cont, { perfil }) {
  const zona = el('div', { class: 'col', style: { gap: '16px' } });
  const control = controlVista('agenda', 'Cómo ver la agenda');
  cont.classList.add('ancho-total');
  montar(cont,
    el('div', { class: 'encabezado' },
      el('div', {}, el('h1', {}, 'Agenda de hoy'),
        el('div', { class: 'sub' }, perfil.rol === 'comercial' ? 'Avisos de incorporación, llamadas tripartitas y avance de los EDN' : 'Tus llamadas tripartitas')), control.nodo),
    zona);
  montar(zona, cargando());
  const { data, error } = await sb.rpc('agenda_comercial');
  if (error) { montar(zona, mensajeError(textoError(error))); return; }
  montar(zona,
    seccionTripartitas(data.tripartitas || [], control),
    perfil.rol === 'negociacion' ? null : seccionAvisos(data.avisos || [], control),
    perfil.rol === 'negociacion' ? null : resumenEdn(data.edn || [], data.datos_al));
}

/** Resumen por EDN: cuentas nuevas y piezas del mes contra meta (D-48). */
function resumenEdn(filas, datosAl) {
  const mes = datosAl ? mesLargo(Number(datosAl.slice(5, 7))) : '';
  const vs = (v, m) => (m === null || m === undefined ? num(v) : `${num(v)} / ${num(m)}`);
  return el('section', { class: 'tarjeta', id: 'resumen-edn' },
    el('h2', {}, `Avance de los EDN · ${mes}`),
    filas.length ? el('div', { style: { overflowX: 'auto' } }, tabla(
      [{ titulo: 'EDN', ancho: '34%' }, { titulo: 'Cuentas / meta', der: true }, { titulo: 'Piezas / meta', der: true }, { titulo: 'Cierre est.', der: true }],
      filas.map((e) => el('tr', {}, el('th', { scope: 'row' }, `${e.nombre.split(' ')[0]} · ${e.zona || 's/z'}`),
        el('td', { class: 'der' }, vs(e.mes?.cuentas_nuevas, e.mes?.meta_cuentas)),
        el('td', { class: 'der' }, vs(e.mes?.piezas, e.mes?.meta_piezas)),
        el('td', { class: 'der' }, e.mes?.cierre === null || e.mes?.cierre === undefined ? 'sin datos' : num(e.mes.cierre))))))
      : vacio('Sin EDN activos'));
}
