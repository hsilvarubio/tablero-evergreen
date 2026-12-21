// Cargas de datos desde Admin (C02-E6, T-22). El archivo se lee y limpia en el navegador con las mismas reglas que
// scripts/cargar_datos.py; a la base solo viajan renglones limpios, en lotes, por funciones que exigen rol admin.
// Nada de llave service_role en la página.
import { sb } from '../supabase.js';
import { el, montar, num, fecha, mensajeError, mensajeExito, textoError, cargando, tabla, mesCorto } from '../ui.js';

const LOTE = 1000;

// ------------------------------------------------------------------ limpieza (espejo de cargar_datos.py)
export function normCol(c) {
  return String(c ?? '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim()
    .replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
}

export function texto(v) {
  if (v === null || v === undefined) return null;
  if (typeof v === 'number' && Number.isNaN(v)) return null;
  const s = String(v).replace(/\s*[\r\n]+\s*/g, ' ').trim();
  if (s === '' || ['nan', 'none', '(en blanco)', '(blank)', '(vacío)', '(vacio)', 'nat'].includes(s.toLowerCase())) return null;
  return s;
}

export function clave(v) {
  const s = texto(v);
  if (s === null) return null;
  return /^-?\d+\.0+$/.test(s) ? s.split('.')[0] : s;
}

export function numero(v) {
  if (typeof v === 'number') return Number.isFinite(v) ? v : null;
  const s = texto(v);
  if (s === null) return null;
  const neg = (s.startsWith('(') && s.endsWith(')')) || s.startsWith('-');
  const d = s.replace(/[^\d.]/g, '');
  if (d === '' || d === '.') return null;
  const n = Number(d);
  if (Number.isNaN(n)) return null;
  return neg ? -n : n;
}

function dos(n) { return String(n).padStart(2, '0'); }

export function fechaIso(v) {
  if (v instanceof Date && !Number.isNaN(v.getTime())) return `${v.getFullYear()}-${dos(v.getMonth() + 1)}-${dos(v.getDate())}`;
  const s = texto(v);
  if (s === null) return null;
  let m = s.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (m) return `${m[1]}-${m[2]}-${m[3]}`;
  m = s.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})/);
  if (m) return `${m[3]}-${dos(m[2])}-${dos(m[1])}`;
  return null;
}

function entero(v) { const n = numero(v); return n === null ? null : Math.round(n); }

/** Renglón de ventas limpio, o null si se descarta (sin idcliente o fecha, Total o Filtros). */
export function filaVentas(f) {
  const seg = texto(f.segmento);
  if (seg && /^(total|filtros)/i.test(seg)) return null;
  const idc = clave(f.idcliente);
  const fe = fechaIso(f.fecha);
  if (!idc || !fe) return null;
  return {
    fecha: fe, anio: entero(f.anio) || Number(fe.slice(0, 4)), mes: entero(f.mes) || Number(fe.slice(5, 7)),
    idcliente: idc, cliente: texto(f.cliente), segmento: seg, subsegmento: texto(f.subsegmento), agrupador: texto(f.agrupador),
    linea_negocio: texto(f.lineanegocio), familia: texto(f.familia), producto: texto(f.producto), sucursal: texto(f.sucursal),
    ejecutivo: texto(f.ejecutivo), venta: numero(f.venta), utilidad_bruta: numero(f.utilidad_bruta), unidades: numero(f.unidades),
  };
}

/** 'CRedito_Express_28112026.xlsx' -> '2026-11-28'. */
export function fechaDeNombre(nombre) {
  const m = String(nombre).match(/_(\d{2})(\d{2})(\d{4})(?:\D|$)/);
  return m ? `${m[3]}-${m[2]}-${m[1]}` : null;
}

function valor(f, ...llaves) {
  for (const k of llaves) if (k in f) return f[k];
  return null;
}

export function filasCredito(registros) {
  const vistos = new Set();
  const out = [];
  for (const f of registros) {
    const idc = clave(valor(f, 'no', 'no_', 'numero'));
    if (!idc || !/^\d+$/.test(idc) || vistos.has(idc)) continue;  // totales o vacíos
    vistos.add(idc);
    out.push({ idcliente: idc, cliente: texto(f.cliente), tipo: texto(f.tipocliente), plazo: texto(f.plazo),
      limite: numero(f.limitecredito), saldo: numero(valor(f, 'saldo', 'total')), vencido: numero(f.vencido) });
  }
  return out;
}

// ------------------------------------------------------------------ lectura del archivo (SheetJS en vendor/)
async function leerRegistros(archivo, filaEncabezado = 0) {
  const XLSX = await import('../../vendor/xlsx-0.20.3.js');
  const csv = /\.csv$/i.test(archivo.name);
  const libro = csv
    ? XLSX.read(await archivo.text(), { type: 'string', raw: true })
    : XLSX.read(await archivo.arrayBuffer(), { type: 'array', cellDates: true });
  const hoja = libro.Sheets[libro.SheetNames[0]];
  const filas = XLSX.utils.sheet_to_json(hoja, { header: 1, raw: true, defval: null, blankrows: false });
  const enc = (filas[filaEncabezado] || []).map(normCol);
  return filas.slice(filaEncabezado + 1).map((r) => Object.fromEntries(enc.map((k, i) => [k, r[i] ?? null])));
}

// ------------------------------------------------------------------ pantalla
export function seccionCargas(recargar) {
  const caja = el('div', { class: 'col', style: { gap: '10px' } });
  const tipo = el('select', { id: 'carga-tipo' },
    el('option', { value: 'ventas' }, 'Ventas (Excel o CSV del ERP)'),
    el('option', { value: 'credito_express' }, 'Crédito Express (lista de Cartera)'));
  const archivo = el('input', { id: 'carga-archivo', type: 'file', accept: '.xlsx,.xls,.csv' });
  const leer = el('button', { type: 'button', class: 'btn btn-primario', on: { click: () => preparar() } }, 'Leer archivo');
  const salida = el('div', { 'aria-live': 'polite' });
  montar(caja,
    el('div', { class: 'peq' }, 'El archivo se lee en tu navegador; antes de escribir verás un resumen. Ventas reemplaza los meses que trae; Crédito Express reemplaza la lista completa.'),
    el('label', { for: 'carga-tipo' }, 'Qué vas a cargar', tipo),
    el('label', { for: 'carga-archivo' }, 'Archivo', archivo),
    el('div', {}, leer), salida,
    congelar());

  async function preparar() {
    const f = archivo.files?.[0];
    if (!f) { montar(salida, mensajeError('Elige un archivo.')); return; }
    leer.disabled = true;
    try {
      montar(salida, cargando());
      let filas;
      let fechaLista = null;
      let descartadas = 0;
      if (tipo.value === 'ventas') {
        const regs = await leerRegistros(f);
        filas = [];
        for (const r of regs) { const x = filaVentas(r); if (x) filas.push(x); else descartadas += 1; }
      } else {
        fechaLista = fechaDeNombre(f.name);
        if (!fechaLista) throw new Error('CRM: No encuentro la fecha de la lista en el nombre del archivo (se espera _DDMMAAAA).');
        filas = filasCredito(await leerRegistros(f, 2));
      }
      if (!filas.length) throw new Error('CRM: El archivo no trae renglones válidos.');
      const ini = await sb.rpc('carga_iniciar', { p_tipo: tipo.value, p_archivo: f.name, p_fecha_lista: fechaLista });
      if (ini.error) throw ini.error;
      const id = ini.data;
      const avance = el('div', { class: 'peq' });
      montar(salida, avance);
      for (let i = 0; i < filas.length; i += LOTE) {
        avance.textContent = `Subiendo ${num(Math.min(i + LOTE, filas.length))} de ${num(filas.length)} renglones…`;
        const r = await sb.rpc('carga_lote', { p_carga: id, p_filas: filas.slice(i, i + LOTE) });
        if (r.error) throw r.error;
      }
      const res = await sb.rpc('carga_resumen', { p_carga: id });
      if (res.error) throw res.error;
      mostrarResumen(id, res.data, descartadas);
    } catch (e) {
      console.error(e);
      montar(salida, mensajeError(textoError(e)));
    } finally {
      leer.disabled = false;
    }
  }

  function mostrarResumen(id, r, descartadas) {
    const confirmar = el('button', { type: 'button', class: 'btn btn-primario', on: { click: () => confirmarCarga(id, r, confirmar) } }, 'Confirmar carga');
    const cancelar = el('button', { type: 'button', class: 'btn', on: { click: async () => { await sb.rpc('carga_cancelar', { p_carga: id }); montar(salida, el('p', { class: 'sub' }, 'Carga cancelada.')); } } }, 'Cancelar');
    montar(salida, el('section', { class: 'tarjeta gris', id: 'resumen-carga' },
      el('h3', {}, `Resumen de ${r.archivo}`),
      el('div', { class: 'peq' }, `${num(r.renglones)} renglones${descartadas ? ` · ${num(descartadas)} descartados (sin cliente o fecha, Total, Filtros)` : ''} · clientes sin ficha en el CRM: ${num(r.clientes_sin_ficha)}`),
      r.tipo === 'ventas' ? tabla(
        [{ titulo: 'Mes' }, { titulo: 'Renglones', der: true }, { titulo: 'Al', der: true }, { titulo: 'Llanta Camión', der: true }, { titulo: 'Pilar 1', der: true }, { titulo: 'Efecto' }],
        r.meses.map((m) => el('tr', {}, el('th', { scope: 'row' }, `${mesCorto(m.mes)} ${m.anio}`), el('td', { class: 'der' }, num(m.renglones)),
          el('td', { class: 'der' }, fecha(m.al)), el('td', { class: 'der' }, num(m.piezas_lc)), el('td', { class: 'der' }, num(m.piezas_pilar)),
          el('td', {}, m.ya_cargado ? 'reemplaza lo cargado' : 'nuevo'))))
        : el('div', { class: 'peq' }, `Lista del ${r.fecha_lista}`),
      el('div', { class: 'fila' }, confirmar, cancelar)));
  }

  async function confirmarCarga(id, r, boton) {
    boton.disabled = true;
    const avance = el('div', { class: 'peq' });
    montar(salida, avance);
    try {
      if (r.tipo === 'credito_express') {
        const x = await sb.rpc('carga_confirmar_credito', { p_carga: id });
        if (x.error) throw x.error;
        montar(salida, mensajeExito(`Lista de Crédito Express cargada: ${num(x.data)} clientes.`));
        setTimeout(recargar, 1500);
        return;
      }
      for (const m of r.meses) {
        avance.textContent = `Guardando ${mesCorto(m.mes)} ${m.anio}…`;
        const x = await sb.rpc('carga_confirmar_mes', { p_carga: id, p_anio: m.anio, p_mes: m.mes });
        if (x.error) throw x.error;
      }
      avance.textContent = 'Cerrando la carga…';
      const c = await sb.rpc('carga_cerrar', { p_carga: id });
      if (c.error) throw c.error;
      avance.textContent = 'Recalculando potencial y participación…';
      // Tarda ~5 s y la API corta a los 8 s: si no alcanza, la venta ya quedó guardada y solo se avisa.
      const p = await sb.rpc('recalcular_potencial');
      const tiempo = p.error && (p.error.code === '57014' || /cancel|timeout/i.test(p.error.message || ''));
      const avisoPot = !p.error ? null : el('div', { class: 'aviso ambar' }, tiempo
        ? 'La venta quedó guardada, pero no alcanzó el tiempo para recalcular potencial y participación. Se recalculan en la siguiente carga con el script.'
        : `La venta quedó guardada, pero no se recalculó potencial y participación: ${textoError(p.error)}`);
      const ctl = await sb.rpc('controles_fuentes');
      if (ctl.error) throw ctl.error;
      const meses = new Set(r.meses.map((m) => `${m.anio}-${m.mes}`));
      montar(salida, mensajeExito(`Carga guardada: ${num(c.data.renglones)} renglones.`),
        avisoPot,
        el('button', { type: 'button', class: 'btn', on: { click: recargar } }, 'Actualizar la lista de cargas'),
        el('h3', {}, 'Controles (piezas de Llanta Camión por fuente)'),
        tabla([{ titulo: 'Mes' }, { titulo: 'Total', der: true }, { titulo: 'Pilar 1', der: true }, { titulo: 'F1', der: true },
          { titulo: 'F2', der: true }, { titulo: 'F3', der: true }, { titulo: 'Otros', der: true }],
        (ctl.data || []).filter((f) => meses.has(`${f.anio}-${f.mes}`)).map((f) => el('tr', {},
          el('th', { scope: 'row' }, `${mesCorto(f.mes)} ${f.anio}`), el('td', { class: 'der' }, num(f.total)), el('td', { class: 'der' }, num(f.pilar)),
          el('td', { class: 'der' }, num(f.F1)), el('td', { class: 'der' }, num(f.F2)), el('td', { class: 'der' }, num(f.F3)), el('td', { class: 'der' }, num(f.OTROS))))));
    } catch (e) {
      montar(salida, mensajeError(`${textoError(e)} · Lo ya guardado queda por mes completo; vuelve a subir el archivo para terminar.`));
    }
  }

  return caja;
}

// D-46: congelar las cuentas base, con confirmación escrita.
function congelar() {
  const caja = el('div');
  const conf = el('input', { id: 'congelar-conf', placeholder: 'Escribe CONGELAR', autocomplete: 'off' });
  const msg = el('div', { 'aria-live': 'assertive' });
  const boton = el('button', { type: 'button', class: 'btn', on: { click: async () => {
    if (conf.value.trim() !== 'CONGELAR') { montar(msg, mensajeError('Escribe CONGELAR para confirmar.')); return; }
    boton.disabled = true;
    const { data, error } = await sb.rpc('congelar_base');
    if (error) { montar(msg, mensajeError(textoError(error))); boton.disabled = false; return; }
    montar(msg, mensajeExito(`Base congelada: ${num(data?.cuentas)} cuentas (${data?.meses || ''}). Las metas no se regeneran solas: córrelas desde el script o con generar_metas(true).`));
  } } }, 'Congelar cuentas base');
  montar(caja, el('details', {}, el('summary', {}, 'Congelar cuentas base'),
    el('p', { class: 'peq' }, 'Recalcula qué clientes son base (compra en los 12 meses previos al corte). Úsalo cuando ya estén cargados esos 12 meses.'),
    el('label', { for: 'congelar-conf' }, 'Confirmación', conf), boton, msg));
  return caja;
}
