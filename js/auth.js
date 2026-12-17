// Autenticación con Supabase Auth (D-05). Mensajes en español que no revelan si el correo existe.
import { sb } from './supabase.js';

const COLUMNAS_PERFIL = 'id, nombre, correo, rol, zona, activo, debe_cambiar_password';

export async function sesionActual() {
  const { data } = await sb.auth.getSession();
  return data.session;
}

export async function iniciarSesion(correo, password) {
  const { error } = await sb.auth.signInWithPassword({ email: correo.trim().toLowerCase(), password });
  if (error) {
    if (/fetch|network/i.test(error.message)) throw new Error('Sin conexión. Revisa tu red e intenta de nuevo.');
    throw new Error('Correo o contraseña incorrectos.');
  }
}

/** Devuelve el perfil del usuario. Si no existe o está inactivo, cierra la sesión y lanza error. */
export async function cargarPerfil() {
  const { data: u } = await sb.auth.getUser();
  if (!u?.user) return null;
  const { data, error } = await sb.from('perfiles').select(COLUMNAS_PERFIL).eq('id', u.user.id).maybeSingle();
  if (error && /fetch|network/i.test(error.message)) throw new Error('Sin conexión. Revisa tu red e intenta de nuevo.');
  if (error || !data || !data.activo) {
    await sb.auth.signOut();
    throw new Error('Tu usuario no está activo. Habla con el administrador.');
  }
  return data;
}

export async function cambiarPassword(nueva) {
  if (!nueva || nueva.length < 10) throw new Error('La contraseña debe tener al menos 10 caracteres.');
  const { error } = await sb.auth.updateUser({ password: nueva });
  if (error) {
    if (/different|same/i.test(error.message)) throw new Error('La nueva contraseña debe ser distinta de la temporal.');
    if (/weak|short|length/i.test(error.message)) throw new Error('La contraseña es muy débil. Usa al menos 10 caracteres con letras y números.');
    throw new Error('No se pudo cambiar la contraseña. Intenta de nuevo.');
  }
  const { error: e2 } = await sb.rpc('marcar_password_cambiada');
  if (e2) throw new Error('No se pudo registrar el cambio. Intenta de nuevo.');
}

export async function cerrarSesion() {
  await sb.auth.signOut();
}

export function alCambiarSesion(fn) {
  sb.auth.onAuthStateChange((evento, sesion) => fn(evento, sesion));
}
