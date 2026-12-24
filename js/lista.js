// Lista única según el dispositivo (C04-E3, D-84): tabla en pantallas anchas, tarjetas en celular, y un botón
// "Tabla / Tarjetas" que recuerda la elección en este navegador. Todo texto entra por el() (nodos de texto).
import { el, montar, tabla } from './ui.js';

const ANGOSTA = window.matchMedia('(max-width: 700px)');
const VISTAS = [['tabla', 'Tabla'], ['tarjetas', 'Tarjetas']];

// Solo es una preferencia de pantalla: si localStorage falla o está bloqueado, se usa la vista automática.
function leer(clave) {
  try {
    const v = localStorage.getItem(`vista:${clave}`);
    return VISTAS.some(([x]) => x === v) ? v : null;
  } catch { return null; }
}
function guardar(clave, v) {
  try { localStorage.setItem(`vista:${clave}`, v); } catch { /* sin almacenamiento: vale hasta recargar */ }
}

/** Botón "Tabla / Tarjetas" de una lista. Varias listas de la misma pantalla pueden compartirlo. */
export function controlVista(clave, etiqueta = 'Cómo ver la lista') {
  let elegida = leer(clave);
  const oyentes = new Set();
  const actual = () => elegida || (ANGOSTA.matches ? 'tarjetas' : 'tabla');
  const botones = VISTAS.map(([v, t]) => el('button', { type: 'button', class: 'pestana', dataset: { vista: v },
    on: { click: () => { elegida = v; guardar(clave, v); avisar(); } } }, t));
  const nodo = el('div', { class: 'pestanas vista-lista', role: 'group', 'aria-label': etiqueta }, botones);
  let pintada = null;
  function avisar() {
    if (actual() === pintada) return;  // nada cambia: no se repinta ni se pierde el foco
    pintada = actual();
    botones.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.vista === actual())));
    oyentes.forEach((fn) => fn());
  }
  ANGOSTA.addEventListener('change', function alCambiarAncho() {
    if (nodo.isConnected) avisar();
    else ANGOSTA.removeEventListener('change', alCambiarAncho);  // ya se salió de la pantalla
  });
  avisar();
  return { nodo, actual, alCambiar: (fn) => { oyentes.add(fn); return () => oyentes.delete(fn); } };
}

/**
 * Lista que se pinta como tabla o como tarjetas.
 * columnas: [{ titulo, der, ancho, en, corto, celda(x, ctx), tarjeta(x) }]. `tarjeta` = texto de un 'sub' si cambia en la tarjeta; `en` = lugar en la tarjeta:
 *   'nombre' (arriba), 'sub' (renglón de contexto), 'cifra' (etiqueta y valor), 'estado' (chips), 'accion', 'no' (solo tabla).
 * preparar(x): datos o controles compartidos por las celdas de un renglón (se crean una vez y sobreviven al cambio de vista).
 * atributos(x): props del renglón (dataset, class, on). tarjetas(filas, ctx): sustituye las tarjetas (kanban, "Hoy te toca").
 */
export function lista({ control, columnas, filas, preparar, atributos, tarjetas, minAncho = 760 }) {
  const caja = el('div', { class: 'lista' });
  const ctx = filas.map((x) => (preparar ? preparar(x) : null));
  const pintar = () => montar(caja, control.actual() === 'tabla' ? enTabla() : (tarjetas ? tarjetas(filas, ctx) : enTarjetas()));

  function enTabla() {
    return el('div', { class: 'tabla-caja' }, tabla(columnas, filas.map((x, i) => el('tr', atributos?.(x) || {},
      columnas.map((c) => el(c.en === 'nombre' ? 'th' : 'td', { scope: c.en === 'nombre' ? 'row' : null, class: c.der ? 'der' : null }, c.celda(x, ctx[i]))))),
    { minAncho }));
  }
  function enTarjetas() {
    const de = (en) => columnas.filter((c) => c.en === en);
    return el('ul', { class: 'lista-tarjetas' }, filas.map((x, i) => {
      const val = (c) => c.celda(x, ctx[i]);
      const lleno = (v) => v !== null && v !== undefined && v !== '' && v !== '—' && !(Array.isArray(v) && !v.some(Boolean));
      const sub = de('sub').map((c) => (c.tarjeta ? c.tarjeta(x) : val(c))).filter(lleno);
      const estado = de('estado').map(val).filter(lleno);
      const accion = de('accion').map(val).filter(lleno);
      const { on, ...props } = atributos?.(x) || {};  // en tarjeta se toca la liga o el botón, no todo el recuadro
      return el('li', { ...props, class: 'tarjeta-lista' },
        el('div', { class: 'tl-nombre' }, de('nombre').map(val)),
        sub.length ? el('div', { class: 'sub' }, sub.map((v, k) => [k ? ' · ' : null, v])) : null,
        de('cifra').length ? el('dl', { class: 'tl-cifras' }, de('cifra').map((c) => el('div', {}, el('dt', {}, c.corto || c.titulo), el('dd', {}, val(c))))) : null,
        estado.length ? el('div', { class: 'tl-estado' }, estado) : null,
        accion.length ? el('div', { class: 'tl-accion' }, accion) : null);
    }));
  }
  const quitar = control.alCambiar(() => {
    if (!caja.isConnected) { quitar(); return; }  // se cambió por otra con otros datos: montar la lista en cuanto se crea
    pintar();
  });
  pintar();
  return caja;
}
