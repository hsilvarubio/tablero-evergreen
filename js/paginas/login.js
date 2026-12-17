// Login (sin enlace de registro, D-05) y cambio obligatorio de contraseña temporal.
import { el, montar, mensajeError } from '../ui.js';
import { iniciarSesion, cambiarPassword } from '../auth.js';

function caja(...hijos) {
  return el('div', { class: 'login-fondo' },
    el('main', { class: 'login-caja' },
      el('div', { class: 'eyebrow' }, 'LLYASA · PLAN DE CHOQUE'),
      ...hijos));
}

export function pantallaLogin(app, alEntrar, aviso) {
  const msg = el('div', { 'aria-live': 'assertive' }, aviso ? mensajeError(aviso) : null);
  const correo = el('input', { id: 'correo', type: 'email', name: 'correo', autocomplete: 'username', required: true, inputmode: 'email' });
  const pass = el('input', { id: 'password', type: 'password', name: 'password', autocomplete: 'current-password', required: true });
  const boton = el('button', { class: 'btn btn-primario btn-bloque', type: 'submit' }, 'Entrar');
  const form = el('form', { class: 'col', novalidate: true, on: { submit: async (ev) => {
    ev.preventDefault();
    montar(msg);
    if (!correo.value.trim() || !pass.value) { montar(msg, mensajeError('Escribe tu correo y tu contraseña.')); return; }
    boton.disabled = true; boton.textContent = 'Entrando…';
    try {
      await iniciarSesion(correo.value, pass.value);
      await alEntrar();
    } catch (e) {
      montar(msg, mensajeError(e.message));
      boton.disabled = false; boton.textContent = 'Entrar';
    }
  } } },
    el('label', { for: 'correo' }, 'Correo', correo),
    el('label', { for: 'password' }, 'Contraseña', pass),
    msg, boton);
  montar(app, caja(
    el('h1', {}, 'Entrar'),
    el('p', { class: 'sub' }, 'Usa tu correo @llyasa.com. Si no tienes acceso, pídelo al administrador.'),
    form));
  correo.focus();
}

export function pantallaCambioPassword(app, perfil, alTerminar, salir) {
  const msg = el('div', { 'aria-live': 'assertive' });
  const p1 = el('input', { id: 'nueva', type: 'password', autocomplete: 'new-password', minlength: 10, required: true });
  const p2 = el('input', { id: 'confirmar', type: 'password', autocomplete: 'new-password', minlength: 10, required: true });
  const boton = el('button', { class: 'btn btn-primario btn-bloque', type: 'submit' }, 'Guardar contraseña');
  const form = el('form', { class: 'col', novalidate: true, on: { submit: async (ev) => {
    ev.preventDefault();
    montar(msg);
    if (p1.value.length < 10) { montar(msg, mensajeError('La contraseña debe tener al menos 10 caracteres.')); return; }
    if (p1.value !== p2.value) { montar(msg, mensajeError('Las contraseñas no coinciden.')); return; }
    boton.disabled = true;
    try {
      await cambiarPassword(p1.value);
      await alTerminar();
    } catch (e) {
      montar(msg, mensajeError(e.message));
      boton.disabled = false;
    }
  } } },
    el('label', { for: 'nueva' }, 'Nueva contraseña (mínimo 10 caracteres)', p1),
    el('label', { for: 'confirmar' }, 'Confirma la nueva contraseña', p2),
    msg, boton,
    el('button', { class: 'enlace-btn', type: 'button', on: { click: salir } }, 'Salir'));
  montar(app, caja(
    el('h1', {}, 'Cambia tu contraseña'),
    el('p', { class: 'sub' }, `Hola, ${perfil.nombre}. Es tu primer ingreso: cambia la contraseña temporal para continuar.`),
    form));
  p1.focus();
}
