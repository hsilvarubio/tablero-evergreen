// Administración (mockup Admin.dc.html): usuarios, cargas y cierre de mes (D-86).
// El alta de usuarios en esta beta es solo por scripts/crear_usuarios.py (CLAUDE.md).
import { sb } from '../supabase.js';
import { el, montar, chip, num, fecha, mensajeError, textoError, vacio, tabla, ROL_TEXTO } from '../ui.js';
import { seccionCargas } from './cargas.js';
import { seccionCierres } from './cierres.js';

export async function render(cont) {
  const [usr, car] = await Promise.all([
    sb.from('perfiles').select('id, nombre, correo, rol, zona, activo, debe_cambiar_password').order('rol').order('nombre'),
    sb.from('cargas').select('tabla, archivo, renglones, fecha, entorno').order('fecha', { ascending: false }).limit(60)]);
  for (const r of [usr, car]) if (r.error) throw r.error;

  // Última carga por tabla.
  const ultima = new Map();
  for (const c of car.data) if (!ultima.has(c.tabla)) ultima.set(c.tabla, c);

  montar(cont,
    el('div', { class: 'encabezado' }, el('h1', {}, 'Administración'),
      el('a', { class: 'btn btn-chico', href: '#/sin-edn' }, 'Clientes sin EDN asignado')),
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
        el('section', { class: 'tarjeta', id: 'cierres' }, el('h2', {}, 'Cierre de mes'),
          el('p', { class: 'peq' }, 'Al cerrar un mes, sus piezas por fuente y sus cuentas nuevas por EDN ya no cambian.'),
          seccionCierres()))));
}
