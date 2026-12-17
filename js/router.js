// Rutas con # y control de acceso por rol (la base aplica el mismo control con RLS).
import { el, montar, mensajeError, cargando, textoError } from './ui.js';

const rutas = [];

/** Registra una ruta. patron: '#/clientes/:id'. roles: lista de roles permitidos. */
export function ruta(patron, roles, render) {
  const partes = patron.replace(/^#\//, '').split('/');
  rutas.push({ patron, partes, roles, render });
}

export function resolver(hash) {
  const limpio = (hash || '').replace(/^#\/?/, '');
  const [camino, qs] = limpio.split('?');
  const segs = camino.split('/').filter(Boolean);
  for (const r of rutas) {
    if (r.partes.length !== segs.length) continue;
    const params = {};
    let ok = true;
    r.partes.forEach((p, i) => {
      if (p.startsWith(':')) {
        try { params[p.slice(1)] = decodeURIComponent(segs[i]); } catch { ok = false; }  // hash malformado
      }
      else if (p !== segs[i]) ok = false;
    });
    if (ok) return { ruta: r, params, query: new URLSearchParams(qs || '') };
  }
  return null;
}

export function puedeEntrar(rutaObj, rol) {
  return rutaObj.roles.includes(rol);
}

export function ir(hash) {
  if (location.hash === hash) window.dispatchEvent(new HashChangeEvent('hashchange'));
  else location.hash = hash;
}

/**
 * Pinta la ruta actual dentro de `contenedor`.
 * `marco(rutaActual)` devuelve el nodo donde se monta la página (barra + menú ya puestos).
 */
export async function pintar(perfil, marco) {
  const r = resolver(location.hash);
  if (!r) { location.hash = '#/tablero'; return; }
  const destino = marco(r.ruta.patron);
  if (!puedeEntrar(r.ruta, perfil.rol)) {
    montar(destino, el('div', { class: 'vacio', role: 'alert' },
      el('h1', {}, 'No tienes acceso'),
      el('p', {}, 'Esta sección no está disponible para tu rol.'),
      el('a', { href: '#/tablero' }, 'Ir al tablero')));
    return;
  }
  montar(destino, cargando());
  try {
    await r.ruta.render(destino, { perfil, params: r.params, query: r.query });
  } catch (e) {
    console.error(e);
    montar(destino, mensajeError(textoError(e)));
  }
}
