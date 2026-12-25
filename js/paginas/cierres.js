// Cierre de mes desde Admin (C05-E3, D-86). La base valida que sea admin, que el mes haya terminado y que tenga ventas.
import { sb } from '../supabase.js';
import { el, montar, chip, num, fecha, mesLargo, mensajeError, mensajeExito, textoError, cargando, tabla } from '../ui.js';

const clave = (c) => `${c.anio}-${String(c.mes).padStart(2, '0')}`;
const nombre = (c) => `${mesLargo(c.mes)} ${c.anio}`;

export function seccionCierres() {
  const lista = el('div', { class: 'col', style: { gap: '8px' } });
  const panel = el('div', { id: 'cierre-panel' });
  const msg = el('div', { 'aria-live': 'polite' });

  async function pintar() {
    montar(lista, cargando());
    const { data, error } = await sb.rpc('cierres_lista');
    if (error) { montar(lista, mensajeError(textoError(error))); return; }
    montar(lista, (data || []).map(renglon));
  }

  function renglon(c) {
    const cerrado = c.estado === 'cerrado';
    return el('div', { class: 'renglon', dataset: { cierre: clave(c) } },
      el('div', {}, el('b', {}, nombre(c)), ' ', chip(cerrado ? 'Cerrado' : 'Abierto', cerrado ? 'verde' : 'gris'),
        el('div', { class: 'sub' }, cerrado ? `Cerrado el ${fecha(c.cerrado_en, true)}${c.cerrado_por ? ` por ${c.cerrado_por}` : ''}`
          : c.reabierto_en ? `Reabierto el ${fecha(c.reabierto_en, true)}${c.reabierto_por ? ` por ${c.reabierto_por}` : ''}: ${c.motivo}`
            : c.impide || 'Listo para cerrar'),
        c.ventas_distintas ? el('div', { class: 'aviso ambar' }, 'Se cargaron ventas distintas después de cerrar. El tablero sigue mostrando la foto; para usarlas, reabre el mes.') : null),
      cerrado ? el('button', { type: 'button', class: 'btn btn-chico', 'aria-label': `Reabrir ${nombre(c)}`, on: { click: () => reabrir(c) } }, 'Reabrir mes')
        : el('button', { type: 'button', class: 'btn btn-chico', disabled: Boolean(c.impide), 'aria-label': `Cerrar ${nombre(c)}`, on: { click: () => cerrar(c) } }, 'Cerrar mes'));
  }

  const botones = (principal) => el('div', { class: 'fila' }, principal,
    el('button', { type: 'button', class: 'btn', on: { click: () => montar(panel) } }, 'Cancelar'));

  async function cerrar(c) {
    montar(msg);
    montar(panel, cargando('Calculando el mes…'));
    const { data: r, error } = await sb.rpc('cierre_previo', { p_anio: c.anio, p_mes: c.mes });
    if (error) { montar(panel, mensajeError(textoError(error))); return; }
    const frase = `CERRAR ${clave(c)}`;
    const conf = el('input', { id: 'cierre-conf', autocomplete: 'off', placeholder: frase });
    const aviso = el('div', { 'aria-live': 'assertive' });
    const dato = (t, v) => el('tr', {}, el('th', { scope: 'row' }, t), el('td', { class: 'der' }, v));
    const cuentas = (n, p) => `${num(n)} · ${num(p)} pzas`;
    const boton = el('button', { type: 'button', class: 'btn btn-primario', on: { click: async () => {
      if (conf.value.trim() !== frase) { montar(aviso, mensajeError(`Escribe ${frase} para confirmar.`)); return; }
      boton.disabled = true;
      const x = await sb.rpc('cerrar_mes', { p_anio: c.anio, p_mes: c.mes });
      if (x.error) { montar(aviso, mensajeError(textoError(x.error))); boton.disabled = false; return; }
      montar(panel);
      montar(msg, mensajeExito(`${nombre(c)} quedó cerrado con ${num(x.data.total)} piezas.`));
      pintar();
    } } }, 'Cerrar mes');
    montar(panel, el('section', { class: 'tarjeta gris', 'aria-labelledby': 'cierre-t' },
      el('h3', { id: 'cierre-t', tabindex: -1 }, `Cerrar ${nombre(c)}`),
      el('p', { class: 'peq' }, `Ventas registradas al ${fecha(r.datos_al, true)}. Estos números quedan fijos: los cambios de Abreviacion, bajas de EDN o interacciones nuevas ya no los mueven.`),
      r.datos_al < r.ultimo_dia_habil ? el('div', { class: 'aviso ambar' }, `Faltan ventas: el último día hábil del mes fue el ${fecha(r.ultimo_dia_habil, true)}. Carga el mes completo antes de cerrar.`) : null,
      tabla([{ titulo: 'Llanta Camión' }, { titulo: 'Piezas', der: true }], [
        dato('F1 · Cuentas base', num(r.F1)), dato('F2 · Cuentas nuevas', num(r.F2)), dato('F3 · Plazas nuevas', num(r.F3)),
        dato('Otros', num(r.OTROS)), dato('Total', num(r.total)), dato('Clientes con venta', num(r.clientes)),
        dato('Cuentas nuevas con EDN', cuentas(r.nuevas_con_edn, r.piezas_con_edn)),
        dato('Cuentas nuevas sin EDN', cuentas(r.nuevas_sin_edn, r.piezas_sin_edn))]),
      el('label', { for: 'cierre-conf' }, `Escribe ${frase} para confirmar`, conf), aviso, botones(boton)));
    document.getElementById('cierre-t')?.focus();
  }

  function reabrir(c) {
    montar(msg);
    const motivo = el('textarea', { id: 'cierre-motivo', rows: 2, maxlength: 500 });
    const aviso = el('div', { 'aria-live': 'assertive' });
    const boton = el('button', { type: 'button', class: 'btn btn-primario', on: { click: async () => {
      if (!motivo.value.trim()) { montar(aviso, mensajeError('Escribe el motivo para reabrir el mes.')); return; }
      boton.disabled = true;
      const { error } = await sb.rpc('reabrir_mes', { p_anio: c.anio, p_mes: c.mes, p_motivo: motivo.value.trim() });
      if (error) { montar(aviso, mensajeError(textoError(error))); boton.disabled = false; return; }
      montar(panel);
      montar(msg, mensajeExito(`${nombre(c)} quedó abierto. Sus números vuelven a calcularse con lo que hay hoy.`));
      pintar();
    } } }, 'Reabrir mes');
    montar(panel, el('section', { class: 'tarjeta gris', 'aria-labelledby': 'cierre-t' },
      el('h3', { id: 'cierre-t' }, `Reabrir ${nombre(c)}`),
      el('p', { class: 'peq' }, 'Se borra la foto del cierre y los números del mes pueden cambiar. Queda registrado quién lo reabrió y por qué.'),
      el('label', { for: 'cierre-motivo' }, 'Motivo', motivo), aviso, botones(boton)));
    motivo.focus();
  }

  pintar();
  return el('div', { class: 'col', style: { gap: '10px' } }, msg, panel, lista);
}
