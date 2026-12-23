// Ver cuáles son y por qué (C03-E3, D-69) y clientes sin EDN asignado (D-67).
// Listas de solo lectura; sin margen ni saldos (D-25). Todo texto de la base va por el()/textContent.
import { sb } from '../supabase.js';
import { el, montar, chip, num, fecha, vacio, cargando, mensajeError, textoError, tabla, selector, mesLargo, subsegCorto } from '../ui.js';

const TIPO = { nueva: 'Nueva', recuperable: 'Recuperable', no_cuenta: 'No cuenta' };
const LISTAS = [['cuentan', 'Cuentan'], ['sin_edn', 'Sin EDN'], ['no_cuentan', 'No cuentan'], ['todas', 'Todas']];
const VACIO = {
  cuentan: 'Ninguna cuenta nueva o recuperable cuenta en este mes. Revisa la lista "Sin EDN".',
  sin_edn: 'No hay cuentas nuevas sin EDN en este mes.',
  no_cuentan: 'No hay clientes que compraron y no cuentan.',
  todas: 'Ningún cliente nuevo o recuperable compró en este mes.',
};
const angosta = () => window.matchMedia('(max-width: 640px)').matches;

/** Liga a la lista de un mes. q: {anio, mes, fuente?, edn?, lista?}. */
export function ligaCuentas(texto, q, etiqueta) {
  const qs = new URLSearchParams(Object.entries(q).filter(([, v]) => v !== null && v !== undefined && v !== '')).toString();
  return el('a', { href: `#/cuentas-nuevas?${qs}`, 'aria-label': etiqueta || null }, texto);
}

export async function render(cont, { query }) {
  const f = {
    anio: query.get('anio') || '', mes: query.get('mes') || '', fuente: query.get('fuente') || '',
    edn: query.get('edn') || '', lista: query.get('lista') || 'cuentan', credito: query.get('credito') || '',
  };
  const titulo = el('h1', {}, 'Cuentas nuevas y recuperables');
  const sub = el('p', { class: 'sub' });
  const pestanas = el('div', { role: 'tablist', class: 'pestanas', 'aria-label': 'Qué clientes ver' });
  const caja = el('div', { role: 'tabpanel', id: 'cn-panel', 'aria-labelledby': 'cn-tab-activa' });
  montar(cont, el('a', { href: '#/tablero', class: 'liga-tactil' }, '← Tablero'), titulo, sub, pestanas, caja);

  let turno = 0;
  async function pintar() {
    const mio = ++turno;
    // F3 no exige crédito a un EDN (D-83): ahí la lista "Sin EDN" no existe.
    montar(pestanas, LISTAS.filter(([v]) => v !== 'sin_edn' || f.fuente !== 'F3').map(([v, t]) => el('button', {
      type: 'button', role: 'tab', class: 'pestana', 'aria-selected': f.lista === v ? 'true' : 'false',
      id: f.lista === v ? 'cn-tab-activa' : null,
      'aria-controls': 'cn-panel', on: { click: () => { f.lista = v; f.credito = ''; pintar(); } },
    }, t)));
    montar(caja, cargando());
    const { data: d, error } = await sb.rpc('cuentas_nuevas_detalle', { p: { ...f } });
    if (mio !== turno) return;  // llegó tarde: hay una consulta más nueva
    if (error) { montar(caja, mensajeError(textoError(error))); return; }
    sub.textContent = [`${mesLargo(d.mes)} ${d.anio}`, d.fuente ? (d.fuente === 'F2' ? 'F2 · Cuentas nuevas TYCMOR' : 'F3 · Plazas nuevas') : 'F2 y F3',
      d.edn ? (d.credito ? `las que le cuentan a ${d.edn}` : `asignadas a ${d.edn}`) : null].filter(Boolean).join(' · ');
    const filas = d.filas || [];
    if (!filas.length) {
      montar(caja, vacio(f.lista === 'cuentan' && f.fuente === 'F3' ? 'Ninguna cuenta nueva o recuperable cuenta en este mes.' : VACIO[f.lista] || VACIO.todas));
      return;
    }
    const nCuentaEdn = filas.filter((x) => x.cuenta_edn).length;
    const nota = d.edn ? el('p', { class: 'peq' }, 'Las piezas de Desempeño por EDN incluyen también las compras de este mes de cuentas que le contaron en meses anteriores.') : null;
    const si = filas.filter((x) => x.cuenta_empresa);
    const sin = filas.filter((x) => x.sin_edn);
    const no = filas.length - si.length - sin.length;
    const suma = (l) => num(l.reduce((s, x) => s + Number(x.piezas || 0), 0));
    const resumen = [
      si.length ? `${num(si.length)} ${si.length === 1 ? 'cuenta' : 'cuentan'} · ${num(si.filter((x) => x.tipo === 'nueva').length)} nuevas · ${num(si.filter((x) => x.tipo === 'recuperable').length)} recuperables · ${num(nCuentaEdn)} le cuentan a un EDN` : null,
      sin.length ? `${num(sin.length)} sin EDN · ${suma(sin)} piezas que suman en Otros` : null,
      no ? `${num(no)} ${no === 1 ? 'compró' : 'compraron'} en el mes y no ${no === 1 ? 'cuenta' : 'cuentan'} como cuenta nueva` : null,
    ].filter(Boolean).join(' · ');
    // El tipo (nueva/recuperable) en verde/azul solo si cuenta; si no, en gris.
    const chipTipo = (x) => chip(TIPO[x.tipo] || x.tipo, !x.cuenta_empresa && !x.sin_edn ? 'gris' : x.tipo === 'recuperable' ? 'azul' : 'verde');
    const cols = [{ titulo: 'Cliente', ancho: '18%' }, { titulo: 'Tipo' }, { titulo: 'Subsegmento' }, { titulo: 'Sucursal de la venta' },
      { titulo: 'EDN asignado' }, { titulo: 'Piezas', der: true }, { titulo: '1ª compra del mes' }, { titulo: 'Última compra previa' },
      { titulo: 'Parque', der: true }, { titulo: '¿Cuenta? ¿Para qué EDN?', ancho: '22%' }];
    const credito = (x) => (x.cuenta_empresa
      ? (x.cuenta_edn ? [chip('Le cuenta al EDN', 'verde'), ` interacción ${fecha(x.interaccion.fecha)} · ${x.interaccion.quien || ''}`] : [chip('No le cuenta a un EDN', 'gris'), ` ${x.motivo_edn || ''}`])
      : x.sin_edn ? [chip('Sin EDN: suma en Otros', 'ambar'), ` ${x.motivo_edn || ''}`]
        : [chip('No cuenta', 'gris'), ` ${x.motivo || ''}`]);
    if (angosta()) {
      // Celular (EDN, 390 px): una tarjeta por cliente.
      montar(caja, el('p', { class: 'peq', role: 'status' }, resumen), nota,
        el('ul', { class: 'col', style: { listStyle: 'none', padding: 0, gap: '8px' } }, filas.map((x) => el('li', { class: 'tarjeta', dataset: { cuenta: x.cuenta } },
          el('div', { class: 'fila entre' }, x.id_crm ? el('a', { class: 'liga-tactil', href: `#/clientes/${encodeURIComponent(x.id_crm)}` }, x.cliente) : el('b', {}, x.cliente),
            chipTipo(x)),
          el('div', { class: 'peq' }, `${subsegCorto(x.subsegmento)} · ${x.sucursal || '—'} · ${num(x.piezas)} piezas · 1ª compra ${fecha(x.primera_compra)}`),
          el('div', { class: 'peq' }, `Última compra previa: ${x.ultima_previa ? fecha(x.ultima_previa, true).replace(/^\d+ /, '') : 'ninguna desde 2025'} · parque ${x.parque === null || x.parque === undefined ? 'sin dato' : num(x.parque)}`),
          el('div', { style: { fontSize: '13px' } }, credito(x))))));
      return;
    }
    montar(caja, el('p', { class: 'peq', role: 'status' }, resumen), nota,
      el('div', { style: { overflowX: 'auto' } }, tabla(cols, filas.map((x) => el('tr', { dataset: { cuenta: x.cuenta } },
        el('th', { scope: 'row' }, x.id_crm ? el('a', { href: `#/clientes/${encodeURIComponent(x.id_crm)}` }, x.cliente) : x.cliente),
        el('td', {}, chipTipo(x)),
        el('td', {}, subsegCorto(x.subsegmento)),
        el('td', {}, x.sucursal || '—'),
        el('td', {}, x.edn_asignado || (x.abreviacion ? `${x.abreviacion} (sin EDN)` : 'Sin EDN asignado')),
        el('td', { class: 'der' }, num(x.piezas)),
        el('td', {}, fecha(x.primera_compra)),
        el('td', {}, x.ultima_previa ? fecha(x.ultima_previa, true).replace(/^\d+ /, '') : 'Ninguna desde 2025'),
        el('td', { class: 'der' }, x.parque === null || x.parque === undefined ? 'sin dato' : num(x.parque)),
        el('td', {}, credito(x)))), { minAncho: 1100 })),
      el('p', { class: 'peq' }, 'Última compra previa = último mes con piezas netas de Llanta Camión antes de este mes (ventas desde ene 2025). Recuperable = 13 meses o más sin comprar.'));
  }
  await pintar();
}

/** Clientes sin EDN asignado (D-67): Admin y Clientes. */
export async function renderSinEdn(cont) {
  const f = { zona: '', pagina: 0 };
  const { data: fil, error: errFil } = await sb.rpc('filtros_clientes');
  const zonas = (fil?.zonas || []).map((z) => (typeof z === 'string' ? { valor: z, texto: z } : { valor: z.zona, texto: z.nombre || z.zona }));
  const caja = el('div');
  const resumen = el('p', { class: 'peq', role: 'status' });
  montar(cont, el('a', { href: '#/clientes', class: 'liga-tactil' }, '← Clientes'), el('h1', {}, 'Clientes sin EDN asignado'),
    el('p', { class: 'sub' }, 'Clientes con Abreviacion vacía o que no corresponde a un EDN. Primero los que son cuenta nueva del mes, luego los que están en agenda y los que compraron Llanta Camión en los últimos 12 meses. Se llenan editando la Abreviacion en la ficha.'),
    el('div', { class: 'fila' }, el('label', { for: 'se-zona' }, 'Zona', selector({ id: 'se-zona', on: { change: (e) => { f.zona = e.target.value; f.pagina = 0; pintar(); } } },
      [{ valor: '', texto: 'Todas' }, ...zonas], ''))),
    errFil ? mensajeError('No se pudieron cargar las zonas; se muestran todas.') : null, resumen, caja);
  let turno = 0;
  async function pintar() {
    const mio = ++turno;
    montar(caja, cargando());
    const { data: d, error } = await sb.rpc('clientes_sin_edn', { p: { ...f } });
    if (mio !== turno) return;
    if (error) { montar(caja, mensajeError(textoError(error))); return; }
    const pp = d.por_prioridad || {};
    resumen.textContent = `${num(d.total)} clientes · ${num(pp[1] || 0)} cuentas nuevas del mes · ${num(pp[2] || 0)} en agenda · ${num(pp[3] || 0)} con compra en 12 meses`;
    if (!d.filas.length) { montar(caja, vacio('Todos los clientes tienen EDN asignado.')); return; }
    montar(caja, el('div', { style: { overflowX: 'auto' } }, tabla(
      [{ titulo: 'Cliente', ancho: '30%' }, { titulo: 'Por qué importa' }, { titulo: 'Zona' }, { titulo: 'Sucursal' }, { titulo: 'Subsegmento' }, { titulo: 'Abreviacion' }],
      d.filas.map((x) => el('tr', {},
        el('th', { scope: 'row' }, el('a', { href: `#/clientes/${encodeURIComponent(x.id_crm)}` }, x.cliente)),
        el('td', {}, chip(x.por_que, x.prioridad === 1 ? 'verde' : x.prioridad === 2 ? 'azul' : x.prioridad === 3 ? 'ambar' : 'gris')),
        el('td', {}, x.zona || '—'), el('td', {}, x.sucursal || '—'), el('td', {}, subsegCorto(x.subsegmento)),
        el('td', {}, x.abreviacion ? `${x.abreviacion} (sin EDN)` : 'vacía'))), { minAncho: 800 })),
      el('div', { class: 'fila' },
        el('span', {}, `Página ${d.pagina + 1}`),
        el('button', { class: 'btn btn-chico', type: 'button', disabled: d.pagina === 0, on: { click: () => { f.pagina--; pintar(); } } }, 'Anterior'),
        el('button', { class: 'btn btn-chico', type: 'button', disabled: !d.hay_mas, on: { click: () => { f.pagina++; pintar(); } } }, 'Siguiente')));
  }
  await pintar();
}
