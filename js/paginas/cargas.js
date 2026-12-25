// Cargas de datos desde Admin (C02-E6, T-22). El archivo se lee y limpia en el navegador con las mismas reglas que
// scripts/cargar_datos.py; a la base solo viajan renglones limpios, en lotes, por funciones que exigen rol admin.
// Nada de llave service_role en la página.
import { sb } from '../supabase.js';
import { el, montar, num, fecha, mensajeError, mensajeExito, textoError, cargando, tabla, mesCorto, hoyISO } from '../ui.js';

const LOTE = 1000;

// ------------------------------------------------------------------ limpieza (espejo de cargar_datos.py)
export function normCol(c) {
  return String(c ?? '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim()
    .replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
}

// Lo que pandas lee como celda vacía (read_excel del script): así las dos vías limpian igual.
const VACIOS_PANDAS = new Set(['#N/A', '#N/A N/A', '#NA', '-1.#IND', '-1.#QNAN', '-NaN', '-nan', '1.#IND', '1.#QNAN', '<NA>', 'N/A', 'NA', 'NULL', 'NaN', 'None', 'n/a', 'nan', 'null']);

export function texto(v) {
  if (v === null || v === undefined) return null;
  if (typeof v === 'number' && Number.isNaN(v)) return null;
  if (VACIOS_PANDAS.has(v)) return null;
  const s = String(v).replace(/_x000D_/g, '\r').replace(/\s*[\r\n]+\s*/g, ' ').trim();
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

/** Clientes del CRM: mismas reglas que Carga.clientes() del script. Devuelve {filas, repetidos}. */
export function filasClientes(registros) {
  const vistos = new Set();
  const filas = [];
  let repetidos = 0;
  for (const f of registros) {
    if (Object.values(f).some((v) => (texto(v) || '').toLowerCase().startsWith('total general'))) continue;
    const id = clave(f.id);
    if (!id) continue;
    if (vistos.has(id)) { repetidos += 1; continue; }
    vistos.add(id);
    filas.push({ id_crm: id, cuenta: clave(f.cuenta), cliente: texto(f.cliente) || '(sin nombre)', rfc: texto(f.rfc),
      agrupador: texto(f.agrupador), segmento: texto(f.segmento), subsegmento: texto(f.subsegmento), sucursal: texto(f.sucursal),
      asesor: texto(f.asesor), abreviacion: texto(f.abreviacion), status: texto(f.status), direccion: texto(f.direccion),
      colonia: texto(f.colonia), cp: clave(f.cp), poblacion: texto(f.poblacion),
      parque_vehicular: numero(f.suma_de_parque_vehicular), camiones: numero(f.suma_de_camiones),
      potencial_mensual: numero(f.suma_de_potimpmensual), venta_ult_mes: numero(f.suma_de_vtaultmes),
      venta_u365: numero(valor(f, 'suma_de_vtau365', 'suma_de_venta_u365')), saldo_vigente: numero(f.suma_de_saldovig),
      saldo_vencido: numero(f.suma_de_saldo_venc), saldo_total: numero(f.suma_de_saldotot) });
  }
  return { filas, repetidos };
}

/** Columnas sin las que la carga borraría datos: si falta una, no es el archivo del CRM. */
const COLUMNAS_CRM = ['id', 'cuenta', 'cliente', 'segmento', 'subsegmento', 'sucursal', 'abreviacion', 'suma_de_parque_vehicular',
  'suma_de_camiones', 'suma_de_saldovig', 'suma_de_saldo_venc', 'suma_de_saldotot'];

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
    el('option', { value: 'credito_express' }, 'Crédito Express (lista de Cartera)'),
    el('option', { value: 'clientes' }, 'Clientes (CRM)'));
  const fechaCrm = el('input', { id: 'carga-fecha', type: 'date', value: hoyISO(), max: hoyISO() });
  const cajaFecha = el('label', { for: 'carga-fecha', hidden: true }, 'Fecha del archivo del CRM', fechaCrm);
  tipo.addEventListener('change', () => { cajaFecha.hidden = tipo.value !== 'clientes'; });
  const archivo = el('input', { id: 'carga-archivo', type: 'file', accept: '.xlsx,.xls,.csv' });
  const leer = el('button', { type: 'button', class: 'btn btn-primario', on: { click: () => preparar() } }, 'Leer archivo');
  const salida = el('div', { 'aria-live': 'polite' });
  montar(caja,
    el('div', { class: 'peq' }, 'El archivo se lee en tu navegador; antes de escribir verás un resumen. Ventas reemplaza los meses que trae; Crédito Express reemplaza la lista completa; Clientes actualiza y agrega, sin borrar a nadie.'),
    el('label', { for: 'carga-tipo' }, 'Qué vas a cargar', tipo),
    cajaFecha,
    el('label', { for: 'carga-archivo' }, 'Archivo', archivo),
    el('div', {}, leer), salida,
    congelar());

  async function preparar() {
    const f = archivo.files?.[0];
    if (!f) { montar(salida, mensajeError('Elige un archivo.')); return; }
    leer.disabled = true;
    const queCarga = tipo.value;  // el selector puede cambiar mientras se sube
    try {
      montar(salida, cargando());
      let filas;
      let fechaLista = null;
      let descartadas = 0;
      if (queCarga === 'ventas') {
        const regs = await leerRegistros(f);
        filas = [];
        for (const r of regs) { const x = filaVentas(r); if (x) filas.push(x); else descartadas += 1; }
      } else if (queCarga === 'clientes') {
        fechaLista = fechaCrm.value;
        if (!fechaLista) throw new Error('CRM: Escribe la fecha del archivo del CRM.');
        const regs = await leerRegistros(f);
        const faltan = COLUMNAS_CRM.filter((k) => !(k in (regs[0] || {})));
        if (faltan.length) throw new Error(`CRM: Al archivo le faltan columnas del CRM: ${faltan.join(', ')}. No se cargó nada.`);
        const r = filasClientes(regs);
        filas = r.filas;
        descartadas = r.repetidos;
      } else {
        fechaLista = fechaDeNombre(f.name);
        if (!fechaLista) throw new Error('CRM: No encuentro la fecha de la lista en el nombre del archivo (se espera _DDMMAAAA).');
        filas = filasCredito(await leerRegistros(f, 2));
      }
      if (!filas.length) throw new Error('CRM: El archivo no trae renglones válidos.');
      const ini = await sb.rpc('carga_iniciar', { p_tipo: queCarga, p_archivo: f.name, p_fecha_lista: fechaLista });
      if (ini.error) throw ini.error;
      const id = ini.data;
      const avance = el('div', { class: 'peq' });
      montar(salida, avance);
      for (let i = 0; i < filas.length; i += LOTE) {
        avance.textContent = `Subiendo ${num(Math.min(i + LOTE, filas.length))} de ${num(filas.length)} renglones…`;
        const r = await sb.rpc('carga_lote', { p_carga: id, p_filas: filas.slice(i, i + LOTE) });
        if (r.error) throw r.error;
      }
      avance.textContent = 'Comparando con lo cargado…';
      const res = await sb.rpc(queCarga === 'clientes' ? 'carga_resumen_clientes' : 'carga_resumen', { p_carga: id });
      if (res.error) throw res.error;
      if (res.data.tipo === 'clientes') { mostrarResumenClientes(id, res.data, descartadas); return; }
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
    // D-86: un mes cerrado se puede recargar, pero solo si el admin lo confirma.
    const cerrados = (r.meses || []).filter((m) => m.cerrado);
    const acepta = el('input', { id: 'carga-cerrado', type: 'checkbox', style: { width: 'auto' }, on: { change: () => { confirmar.disabled = !acepta.checked; } } });
    confirmar.disabled = cerrados.length > 0;
    montar(salida, el('section', { class: 'tarjeta gris', id: 'resumen-carga' },
      el('h3', {}, `Resumen de ${r.archivo}`),
      cerrados.length ? el('div', { class: 'aviso ambar' },
        `${cerrados.map((m) => `${mesCorto(m.mes)} ${m.anio}`).join(', ')}: el mes está cerrado. Se guardan las ventas, pero la foto no cambia hasta reabrirlo.`,
        el('label', { for: 'carga-cerrado', style: { flexDirection: 'row', alignItems: 'center', gap: '8px', minHeight: '44px' } }, acepta, 'Cargar de todos modos')) : null,
      el('div', { class: 'peq' }, `${num(r.renglones)} renglones${descartadas ? ` · ${num(descartadas)} descartados (sin cliente o fecha, Total, Filtros)` : ''} · clientes sin ficha en el CRM: ${num(r.clientes_sin_ficha)}`),
      r.tipo === 'ventas' ? tabla(
        [{ titulo: 'Mes' }, { titulo: 'Renglones', der: true }, { titulo: 'Al', der: true }, { titulo: 'Llanta Camión', der: true }, { titulo: 'Pilar 1', der: true }],
        r.meses.map((m) => el('tr', {}, el('th', { scope: 'row' }, `${mesCorto(m.mes)} ${m.anio}`, el('span', { class: 'peq', style: { display: 'block', fontWeight: '400' } }, m.ya_cargado ? 'reemplaza lo cargado' : 'nuevo')), el('td', { class: 'der' }, num(m.renglones)),
          el('td', { class: 'der' }, fecha(m.al)), el('td', { class: 'der' }, num(m.piezas_lc)), el('td', { class: 'der' }, num(m.piezas_pilar)))))
        : el('div', { class: 'peq' }, `Lista del ${r.fecha_lista}`),
      el('div', { class: 'fila' }, confirmar, cancelar)));
  }

  function mostrarResumenClientes(id, r, repetidos) {
    const confirmar = el('button', { type: 'button', class: 'btn btn-primario', on: { click: () => confirmarClientes(id, r, confirmar) } }, 'Confirmar carga');
    const cancelar = el('button', { type: 'button', class: 'btn', on: { click: async () => { await sb.rpc('carga_cancelar', { p_carga: id }); montar(salida, el('p', { class: 'sub' }, 'Carga cancelada.')); } } }, 'Cancelar');
    const dato = (t, n) => el('tr', {}, el('th', { scope: 'row' }, t), el('td', { class: 'der' }, num(n)));
    const pocos = r.ya_no_vienen > 0.05 * r.vigentes;
    // Un archivo parcial marcaría como ausentes a clientes vigentes: hay que decir que está completo.
    const completo = el('input', { id: 'crm-completo', type: 'checkbox', style: { width: 'auto' }, on: { change: () => { confirmar.disabled = !completo.checked; } } });
    confirmar.disabled = pocos;
    montar(salida, el('section', { class: 'tarjeta gris', id: 'resumen-carga' },
      el('h3', {}, `Resumen de ${r.archivo}`),
      el('div', { class: 'peq' }, `CRM del ${fecha(r.fecha_lista, true)}${repetidos ? ` · ${num(repetidos)} No. CRM repetidos ignorados` : ''}`),
      pocos ? el('div', { class: 'aviso ambar' }, `Más del 5% de los clientes vigentes (${num(r.ya_no_vienen)}) no viene en este archivo. Revisa que esté completo antes de confirmar.`,
        el('label', { for: 'crm-completo', style: { flexDirection: 'row', alignItems: 'center', gap: '8px', minHeight: '44px' } }, completo, 'El archivo está completo')) : null,
      tabla([{ titulo: 'Clientes' }, { titulo: 'Cuántos', der: true }], [
        dato('En el archivo', r.en_archivo), dato('Nuevos', r.nuevos), dato('Ya no vienen (no se borran, se marcan)', r.ya_no_vienen),
        r.regresan ? dato('Vuelven a venir', r.regresan) : null,
        dato('Cambian de segmento', r.cambios.segmento), dato('Cambian de subsegmento', r.cambios.subsegmento),
        dato('Cambian de sucursal', r.cambios.sucursal), dato('Cambian de Abreviacion', r.cambios.abreviacion),
        dato('Cambian de parque vehicular', r.cambios.parque_vehicular), dato('Cuentas base afectadas', r.base_afectadas)].filter(Boolean)),
      el('div', { class: 'fila' }, confirmar, cancelar)));
  }

  async function confirmarClientes(id, r, boton) {
    boton.disabled = true;
    const avance = el('div', { class: 'peq' });
    montar(salida, avance);
    const rpc = async (fn, args = {}) => {
      const x = await sb.rpc(fn, { p_carga: id, ...args });
      if (x.error) throw x.error;
      return x.data;
    };
    try {
      let faltan = r.en_archivo;
      while (faltan > 0) {
        avance.textContent = `Guardando clientes: faltan ${num(faltan)}…`;
        faltan = await rpc('carga_confirmar_clientes');
      }
      avance.textContent = 'Marcando los que ya no vienen…';
      const con = await rpc('carga_conciliar_clientes');
      faltan = con.por_recalcular;
      while (faltan > 0) {
        avance.textContent = `Recalculando zona y potencial de lo que cambió: faltan ${num(faltan)}…`;
        faltan = await rpc('carga_recalcular_clientes');
      }
      avance.textContent = 'Cerrando la carga…';
      const c = await rpc('carga_cerrar_clientes');
      montar(salida, mensajeExito(`CRM cargado: ${num(c.renglones)} clientes · ${num(con.ausentes_marcados)} marcados porque ya no vienen.`),
        el('button', { type: 'button', class: 'btn', on: { click: recargar } }, 'Actualizar la lista de cargas'));
    } catch (e) {
      console.error(e);
      montar(salida, mensajeError(`${textoError(e)} · Lo guardado se queda. Vuelve a subir el mismo archivo para terminar.`));
    }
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
        const x = await sb.rpc('carga_confirmar_mes', { p_carga: id, p_anio: m.anio, p_mes: m.mes, ...(m.cerrado ? { p_aceptar_cerrado: true } : {}) });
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
          el('th', { scope: 'row' }, `${mesCorto(f.mes)} ${f.anio}${f.cerrado ? ' (cerrado)' : ''}`), el('td', { class: 'der' }, num(f.total)), el('td', { class: 'der' }, num(f.pilar)),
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
  montar(caja, el('details', {}, el('summary', { style: { padding: '12px 0' } }, 'Congelar cuentas base'),
    el('p', { class: 'peq' }, 'Recalcula qué clientes son base (compra en los 12 meses previos al corte). Úsalo cuando ya estén cargados esos 12 meses.'),
    el('label', { for: 'congelar-conf' }, 'Confirmación', conf), boton, msg));
  return caja;
}
