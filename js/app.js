// Arranque de la app: sesión → perfil → (cambio de contraseña) → marco por rol → ruta.
import { entorno } from './config.js';
import { el, montar, mensajeError, cargando, ROL_TEXTO } from './ui.js';
import { ruta, pintar } from './router.js';
import { sesionActual, cargarPerfil, cerrarSesion, alCambiarSesion } from './auth.js';
import { pantallaLogin, pantallaCambioPassword } from './paginas/login.js';
import * as tablero from './paginas/tablero.js';
import * as agenda from './paginas/agenda.js';
import * as clientes from './paginas/clientes.js';
import * as interaccion from './paginas/interaccion.js';
import * as incorporacion from './paginas/incorporacion.js';
import * as expediente from './paginas/expediente.js';
import * as entregas from './paginas/entregas.js';
import * as negociaciones from './paginas/negociaciones.js';
import * as admin from './paginas/admin.js';
import * as cuentasNuevas from './paginas/cuentas_nuevas.js';
import * as chat from './paginas/chat.js';

const app = document.getElementById('app');

const TODOS = ['admin', 'direccion', 'comercial', 'puente', 'negociacion', 'edn', 'coord_ca'];
ruta('#/tablero', TODOS, tablero.render);
ruta('#/agenda', ['puente', 'admin', 'comercial', 'negociacion'], agenda.render);
ruta('#/clientes', TODOS, clientes.renderLista);
ruta('#/clientes/:id', TODOS, clientes.renderFicha);
ruta('#/interaccion', ['edn', 'puente', 'admin'], interaccion.render);
ruta('#/incorporacion', ['admin', 'direccion', 'comercial', 'puente', 'coord_ca'], incorporacion.render);
ruta('#/expediente/:id', ['admin', 'direccion', 'comercial', 'puente', 'coord_ca', 'edn'], expediente.render);
ruta('#/entregas', ['coord_ca', 'admin'], entregas.render);
ruta('#/negociaciones', ['admin', 'direccion', 'comercial', 'puente', 'negociacion'], negociaciones.render);
ruta('#/admin', ['admin'], admin.render);
ruta('#/cuentas-nuevas', ['admin', 'direccion', 'comercial', 'puente', 'edn'], cuentasNuevas.render);  // D-69
ruta('#/sin-edn', ['admin', 'direccion', 'comercial', 'puente'], cuentasNuevas.renderSinEdn);  // D-67
ruta('#/chat', TODOS, chat.render);  // D-88: quién entra lo decide la lista blanca, no el rol

// Menú por rol (C01-E3 §4).
const MENU = {
  admin: [['#/tablero', 'Tablero'], ['#/agenda', 'Agenda'], ['#/clientes', 'Clientes'], ['#/incorporacion', 'Incorporación'], ['#/negociaciones', 'Negociaciones'], ['#/entregas', 'Entregas por validar'], ['#/admin', 'Admin']],
  puente: [['#/tablero', 'Tablero'], ['#/agenda', 'Agenda'], ['#/clientes', 'Clientes'], ['#/incorporacion', 'Incorporación'], ['#/negociaciones', 'Negociaciones']],
  comercial: [['#/tablero', 'Tablero'], ['#/agenda', 'Agenda'], ['#/clientes', 'Clientes'], ['#/incorporacion', 'Incorporación'], ['#/negociaciones', 'Negociaciones']],
  direccion: [['#/tablero', 'Tablero'], ['#/clientes', 'Clientes'], ['#/incorporacion', 'Incorporación'], ['#/negociaciones', 'Negociaciones']],
  negociacion: [['#/tablero', 'Tablero'], ['#/agenda', 'Agenda'], ['#/clientes', 'Clientes'], ['#/negociaciones', 'Negociaciones']],
  coord_ca: [['#/tablero', 'Tablero'], ['#/entregas', 'Entregas por validar'], ['#/clientes', 'Clientes'], ['#/incorporacion', 'Incorporación']],
  edn: [['#/tablero', 'Inicio'], ['#/interaccion', 'Interacción'], ['#/clientes', 'Clientes']],
};

// Íconos de la barra inferior (trazos fijos, sin datos).
const ICONOS = {
  '#/tablero': 'M5 20V10M12 20V4M19 20v-7',
  '#/interaccion': 'M12 8v8M8 12h8',
  '#/clientes': 'M20 20l-4.5-4.5',
};

function icono(hash) {
  const ns = 'http://www.w3.org/2000/svg';
  const s = document.createElementNS(ns, 'svg');
  for (const [k, v] of Object.entries({ width: 20, height: 20, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 2, 'aria-hidden': 'true' })) s.setAttribute(k, v);
  if (hash === '#/interaccion' || hash === '#/clientes') {
    const c = document.createElementNS(ns, 'circle');
    c.setAttribute('cx', hash === '#/clientes' ? 11 : 12); c.setAttribute('cy', hash === '#/clientes' ? 11 : 12); c.setAttribute('r', hash === '#/clientes' ? 6 : 9);
    s.append(c);
  }
  const p = document.createElementNS(ns, 'path'); p.setAttribute('d', ICONOS[hash]); s.append(p);
  return s;
}

function seccionDe(patron) {
  if (patron.startsWith('#/expediente')) return '#/incorporacion';
  if (patron.startsWith('#/clientes')) return '#/clientes';
  return patron;
}

let perfilActual = null;
let conChat = false;

function marcoDesktop(perfil) {
  return (patron) => {
    const actual = seccionDe(patron);
    const main = el('main', { class: 'contenido', id: 'principal' });
    montar(app,
      el('header', { class: 'barra' },
        el('div', { class: 'barra-in' },
          el('div', { class: 'marca' }, 'LLYASA ', el('span', {}, '· Plan de Choque')),
          el('nav', { class: 'menu', 'aria-label': 'Menú principal' },
            [...MENU[perfil.rol], ...(conChat ? [['#/chat', 'Pregúntale al negocio']] : [])].map(([h, t]) => el('a', { href: h, 'aria-current': h === actual ? 'page' : null }, t))),
          el('div', { class: 'usuario' },
            el('span', {}, `${perfil.nombre} · ${ROL_TEXTO[perfil.rol]}`),
            el('button', { class: 'btn-salir', type: 'button', on: { click: salir } }, 'Salir')))),
      main);
    return main;
  };
}

function marcoMovil(perfil) {
  return (patron) => {
    const actual = seccionDe(patron);
    const main = el('main', { class: 'movil', id: 'principal' });
    montar(app, main,
      el('nav', { class: 'nav-inferior', 'aria-label': 'Menú principal' },
        MENU.edn.map(([h, t]) => el('a', { href: h, 'aria-current': h === actual ? 'page' : null }, icono(h), t))));
    return main;
  };
}

export async function salir() {
  await cerrarSesion();
  perfilActual = null;
  location.hash = '';
  arrancar();
}

async function entrarApp() {
  if (!location.hash || location.hash === '#' || location.hash === '#/') location.hash = '#/tablero';
  const marco = perfilActual.rol === 'edn' ? marcoMovil(perfilActual) : marcoDesktop(perfilActual);
  await pintar(perfilActual, marco);
}

async function arrancar() {
  if (!entorno) {
    montar(app, el('div', { class: 'login-fondo' }, el('div', { class: 'login-caja' },
      mensajeError('Este sitio no tiene un entorno configurado.'))));
    return;
  }
  montar(app, cargando());
  const sesion = await sesionActual();
  if (!sesion) {
    pantallaLogin(app, async () => arrancar());
    return;
  }
  try {
    perfilActual = await cargarPerfil();
  } catch (e) {
    pantallaLogin(app, async () => arrancar(), e.message);
    return;
  }
  if (!perfilActual) { pantallaLogin(app, async () => arrancar()); return; }
  if (perfilActual.debe_cambiar_password) {
    pantallaCambioPassword(app, perfilActual, async () => arrancar(), salir);
    return;
  }
  conChat = perfilActual.rol !== 'edn' && await chat.tieneChat();
  await entrarApp();
}

window.addEventListener('hashchange', () => {
  if (perfilActual && !perfilActual.debe_cambiar_password) entrarApp();
});

if (entorno) alCambiarSesion((evento) => {
  // Sesión expirada o cerrada en otra pestaña: regresar al login.
  if (evento === 'SIGNED_OUT' && perfilActual) {
    perfilActual = null;
    pantallaLogin(app, async () => arrancar(), 'Tu sesión terminó. Vuelve a entrar.');
  }
});

export function perfil() { return perfilActual; }

arrancar();
