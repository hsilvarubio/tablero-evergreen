// Agenda calculada (C01-E8, mockups Main y AgendaHR). Sin depender de fechas capturadas.
import { sb } from '../supabase.js';
import { el, montar, chip, vacio, num, mesLargo, fechaLarga, mensajeError, textoError, cargando, selector, tabla, subsegCorto } from '../ui.js';

/** Renglón de "Hoy te toca" del EDN: lleva a la interacción con el objetivo precargado. */
export function tareaEdn(f, n) {
  const q = new URLSearchParams();
  if (f.id_crm) q.set('id_crm', f.id_crm);
  if (f.prospecto_id) q.set('prospecto', f.prospecto_id);
  if (f.objetivo) q.set('objetivo', f.objetivo);
  const urgente = f.prioridad <= 2;
  return el('a', { class: 'tarea', href: `#/interaccion?${q.toString()}` },
    el('div', { class: 'n-circ', 'aria-hidden': 'true' }, String(n)),
    el('div', { class: 'col', style: { gap: '3px', flex: 1 } },
      el('div', { class: ['tarea-tit', urgente && 'urgente'] }, f.texto),
      el('div', { style: { fontWeight: 600, fontSize: '14px' } }, f.nombre),
      (f.chip || f.con_saldo_vencido) ? el('div', { class: 'fila', style: { gap: '4px' } },
        f.chip ? chip(f.chip, f.color || 'gris') : null,
        f.con_saldo_vencido ? chip('con saldo vencido', 'rojo') : null) : null));
}

const GRUPOS = [
  [1, 'Tomar clientes con primer contacto'],
  [2, 'Presentaciones de hoy y mañana'],
  [3, 'Agendar presentaciones con el EDN'],
  [4, 'Conectar propuestas ganadas con el Centro de Atención'],
  [5, 'Propuestas: cerrar y dar seguimiento'],
  [6, 'Completar inteligencia'],
  [8, 'Aceptados por el CA sin compra en 45 días'],
];

let quien = 'yo';

export async function render(cont) {
  const { data: edns, error } = await sb.from('perfiles').select('id, nombre, zona').eq('rol', 'edn').eq('activo', true).order('nombre');
  if (error) throw error;
  const sel = selector({ id: 'quien', class: 'auto', on: { change: (e) => { quien = e.target.value; pintar(); } } },
    [{ valor: 'yo', texto: 'Héctor Real' }, { valor: 'equipo', texto: 'Todo el equipo' },
      ...edns.map((e) => ({ valor: e.id, texto: `${e.nombre}${e.zona ? ` · ${e.zona}` : ''}` }))], quien);
  const zona = el('div', { class: 'dos-col' });
  montar(cont,
    el('div', { class: 'encabezado' },
      el('div', {}, el('h1', {}, 'Agenda de hoy'),
        el('div', { class: 'sub' }, `${fechaLarga()} · armada por prioridad, sin depender de fechas capturadas`)),
      el('label', { for: 'quien', style: { flexDirection: 'row', alignItems: 'center', gap: '8px' } }, 'Quién', sel)),
    zona);

  async function pintar() {
    montar(zona, cargando());
    try {
      const hoy = new Date();
      const avance = sb.rpc('desempeno_edn', { p_anio: hoy.getFullYear(), p_mes: hoy.getMonth() + 1 });
      let principal;
      if (quien === 'yo') principal = await agendaPuente();
      else if (quien === 'equipo') principal = await agendaEquipo();
      else principal = await agendaDeEdn(quien);
      const av = await avance;
      montar(zona, el('div', { class: 'principal' }, principal),
        el('aside', { class: 'lateral' }, tablaAvance(av.data || [], hoy)));
    } catch (e) {
      montar(zona, mensajeError(textoError(e)));
    }
  }
  await pintar();
}

async function agendaPuente() {
  const { data, error } = await sb.rpc('agenda_puente');
  if (error) throw error;
  const grupos = GRUPOS.map(([p, titulo]) => {
    const filas = data.filas.filter((f) => f.prioridad === p);
    if (!filas.length) return null;
    return el('section', { class: 'grupo' },
      el('h2', { class: 'grupo-cab' }, el('span', { class: 'n-circ', 'aria-hidden': 'true' }, String(p)), titulo,
        chip(String(filas.length), p === 1 ? 'rojo' : 'gris')),
      filas.map((f) => el('div', { class: 'renglon' },
        el('span', {}, el('b', {}, f.nombre), ` · ${f.corto || subsegCorto(f.subsegmento)}${f.edn ? ` · ${f.edn}` : ''}`),
        el('span', { class: 'fila', style: { gap: '10px' } },
          el('span', { class: f.prioridad === 1 && f.orden >= 3 ? 'rojo' : 'sub' }, f.detalle),
          el('a', { href: `#/expediente/${f.expediente_id}` }, f.accion)))));
  }).filter(Boolean);
  const negs = data.negociaciones || [];
  return el('div', { class: 'col', style: { gap: '10px' } },
    grupos.length ? grupos : vacio('Sin pendientes de expedientes.'),
    el('section', { class: 'grupo' },
      el('h2', { class: 'grupo-cab' }, el('span', { class: 'n-circ', 'aria-hidden': 'true' }, '7'), 'Negociaciones con 5+ días sin movimiento',
        chip(String(negs.length), negs.length ? 'rojo' : 'gris')),
      negs.map((n) => el('div', { class: 'renglon' },
        el('span', {}, el('b', {}, n.cliente), ` · ${num(n.volumen)} llantas${n.responsable ? ` · ${n.responsable}` : ''}`),
        el('span', { class: 'fila', style: { gap: '10px' } }, el('span', { class: 'rojo' }, `${n.dias} días sin movimiento`),
          el('a', { href: '#/negociaciones' }, 'Abrir'))))));
}

async function agendaDeEdn(id) {
  const { data, error } = await sb.rpc('agenda_edn', { p_usuario: id });
  if (error) throw error;
  return el('div', { class: 'col', style: { gap: '8px', maxWidth: '640px' } },
    data.zona_sin_asignar ? el('div', { class: 'aviso ambar' }, el('b', {}, 'Zona aún no asignada: '), 'solo se ve lo que el EDN registró.') : null,
    data.filas.length ? data.filas.slice(0, 20).map((f, i) => tareaEdn(f, i + 1)) : vacio('Sin pendientes.'));
}

async function agendaEquipo() {
  const { data, error } = await sb.rpc('agenda_equipo');
  if (error) throw error;
  if (!data.length) return vacio('No hay EDN activos.');
  return el('div', { class: 'col', style: { gap: '10px' } }, data.map((e) => el('section', { class: 'grupo' },
    el('h2', { class: 'grupo-cab' }, `${e.nombre}${e.zona ? ` · ${e.zona}` : ' · sin zona'}`),
    e.filas.length ? e.filas.map((f, i) => tareaEdn(f, i + 1)) : el('p', { class: 'sub' }, 'Sin pendientes.'))));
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
