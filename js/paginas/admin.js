// Administración (mockup Admin.dc.html): usuarios, cargas y solicitudes de corrección (C01-E4 §5).
// El alta de usuarios en esta beta es solo por scripts/crear_usuarios.py (CLAUDE.md).
import { sb } from '../supabase.js';
import { el, montar, chip, num, fecha, mensajeError, textoError, vacio, tabla, ROL_TEXTO } from '../ui.js';
import { seccionCargas } from './cargas.js';

const CAMPO_TXT = {
  subsegmento: 'subsegmento', segmento: 'segmento', sucursal: 'sucursal', parque_vehicular: 'parque vehicular', camiones: 'camiones',
  status: 'status', rfc: 'RFC', agrupador: 'agrupador', direccion: 'dirección', asesor_edn: 'asesor / EDN', contacto_nombre: 'nombre del contacto',
  contacto_puesto: 'puesto del contacto', contacto_celular: 'celular del contacto', contacto_telefono: 'teléfono del contacto',
  contacto_email: 'correo del contacto', contacto_nuevo: 'contacto nuevo',
};

export async function render(cont) {
  const [usr, car, sol] = await Promise.all([
    sb.from('perfiles').select('id, nombre, correo, rol, zona, activo, debe_cambiar_password').order('rol').order('nombre'),
    sb.from('cargas').select('tabla, archivo, renglones, fecha, entorno').order('fecha', { ascending: false }).limit(60),
    sb.from('solicitudes_correccion').select('id, id_crm, campo, valor_actual, valor_propuesto, comentario, solicitante_id, estado, creado_en, atendido_en')
      .order('creado_en', { ascending: false }).limit(100)]);
  for (const r of [usr, car, sol]) if (r.error) throw r.error;
  const nombres = Object.fromEntries(usr.data.map((u) => [u.id, u.nombre]));
  const pendientes = sol.data.filter((s) => s.estado === 'pendiente');
  const clientes = await nombresClientes(pendientes.map((s) => s.id_crm));

  // Última carga por tabla.
  const ultima = new Map();
  for (const c of car.data) if (!ultima.has(c.tabla)) ultima.set(c.tabla, c);

  montar(cont,
    el('h1', {}, 'Administración'),
    el('div', { class: 'dos-col' },
      el('section', { class: 'tarjeta principal' },
        el('h2', {}, 'Usuarios y roles'),
        el('div', { class: 'peq' }, 'Solo el administrador da de alta usuarios @llyasa.com con contraseña temporal (scripts/crear_usuarios.py); cada quien la cambia en su primer ingreso. No hay registro público.'),
        el('div', { style: { overflowX: 'auto' } }, tabla([{ titulo: 'Nombre', ancho: '22%' }, { titulo: 'Correo', ancho: '26%' }, { titulo: 'Rol', ancho: '22%' },
          { titulo: 'Zona', ancho: '12%' }, { titulo: 'Estado', ancho: '18%' }],
        usr.data.map((u) => el('tr', {}, el('th', { scope: 'row' }, u.nombre), el('td', {}, u.correo), el('td', {}, ROL_TEXTO[u.rol]),
          el('td', {}, u.rol === 'edn' ? (u.zona || 'sin zona') : 'Todas'),
          el('td', {}, !u.activo ? chip('Inactivo', 'rojo') : u.debe_cambiar_password ? chip('Debe cambiar contraseña', 'ambar') : chip('Activo', 'verde')))),
        { minAncho: 720 }))),
      el('div', { class: 'lateral' },
        el('section', { class: 'tarjeta', id: 'cargas' }, el('h2', {}, 'Cargas de datos'),
          seccionCargas(() => render(cont)),
          el('h3', {}, 'Últimas cargas'),
          ultima.size ? [...ultima.values()].map((c) => el('div', { class: 'renglon' },
            el('span', {}, el('b', {}, c.tabla), el('br'), el('span', { class: 'sub' }, `${fecha(c.fecha)} · ${num(c.renglones)} renglones`))))
            : vacio('Sin cargas registradas')),
        el('section', { class: 'tarjeta', 'aria-labelledby': 'sol-t' },
          el('h2', { id: 'sol-t' }, 'Solicitudes de corrección ', chip(String(pendientes.length), pendientes.length ? 'rojo' : 'gris')),
          pendientes.length ? pendientes.map((s) => solicitud(s, clientes, nombres, () => render(cont))) : el('p', { class: 'sub' }, 'Sin solicitudes pendientes.'),
          sol.data.length > pendientes.length ? el('details', {}, el('summary', {}, 'Atendidas recientemente'),
            sol.data.filter((s) => s.estado !== 'pendiente').slice(0, 20).map((s) => el('div', { class: 'renglon' },
              el('span', {}, `No. CRM ${s.id_crm} · ${CAMPO_TXT[s.campo]} → ${s.valor_propuesto}`),
              chip(s.estado === 'corregido' ? 'Corregido' : 'Rechazado', s.estado === 'corregido' ? 'verde' : 'gris')))) : null))));
}

async function nombresClientes(ids) {
  const unicos = [...new Set(ids)].filter(Boolean);
  if (!unicos.length) return {};
  const { data } = await sb.from('clientes').select('id_crm, cliente').in('id_crm', unicos.slice(0, 100));
  return Object.fromEntries((data || []).map((c) => [c.id_crm, c.cliente]));
}

function solicitud(s, clientes, nombres, recargar) {
  const msg = el('div');
  const accion = (estado, texto, clase) => el('button', { class: `btn btn-chico ${clase || ''}`, type: 'button', on: { click: async () => {
    const { error } = await sb.rpc('atender_solicitud', { p_id: s.id, p_estado: estado });
    if (error) { montar(msg, mensajeError(textoError(error))); return; }
    recargar();
  } } }, texto);
  return el('div', { class: 'renglon', dataset: { solicitud: s.id } },
    el('span', {}, el('b', {}, clientes[s.id_crm] || `No. CRM ${s.id_crm}`), ` · ${CAMPO_TXT[s.campo]}: `,
      s.valor_actual ? `${s.valor_actual} → ` : '', el('b', {}, s.valor_propuesto), el('br'),
      el('span', { class: 'sub' }, `${nombres[s.solicitante_id] || ''} · ${fecha(s.creado_en)}${s.comentario ? ` · ${s.comentario}` : ''}`), msg),
    el('span', { class: 'fila' }, accion('corregido', 'Marcar corregido'), accion('rechazado', 'Rechazar')));
}
