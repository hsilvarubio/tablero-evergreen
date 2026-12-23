// Clientes y prospectos (C01-E4, mockup Clientes.dc.html): lista y ficha con edición (C03-E8).
import { sb } from '../supabase.js';
const NEG_TXT = { en_negociacion: 'En negociación', cotizacion_enviada: 'Cotización enviada', ganada: 'Ganada', perdida: 'Perdida' };
import {
  el, montar, chip, vacio, num, dinero, pct, fecha, mensajeError, mensajeExito, textoError, cargando, selector, debounce,
  subsegCorto, diasDesde, ROLES_MARGEN,
} from '../ui.js';

import { ETAPA_TXT } from './incorporacion.js';  // D-56: lenguaje de Comercial
import { tarjetaDatosCrm, tarjetaContactos, leerInactivas, sinEdn } from './edicion.js';
import { controlVista, lista } from '../lista.js';
const CREDITO_TXT = { no_aplica_contado: 'No aplica (contado)', documentos_solicitados: 'Documentos solicitados', documentos_completos: 'Documentos completos', documentacion_entregada_cartera: 'Documentación entregada a Cartera', en_revision: 'En revisión', autorizado: 'Autorizado', rechazado: 'Rechazado' };
const TIPO_TXT = { presencial: 'Presencial', whatsapp: 'WhatsApp', llamada: 'Llamada', reunion_linea: 'Reunión en línea' };

/** Chip de situación (E4 §2). */
export const chipNoViene = (f) => (f.no_viene_crm ? chip(`No viene en el CRM del ${fecha(f.no_viene_crm, true)}`, 'ambar') : null);

export function situacion(f) {
  if (f.expediente_id && f.estado === 'activo') return chip(`En incorporación · ${ETAPA_TXT[f.etapa]}`, 'azul');
  if (f.neg_llantas) return chip(`En negociación · ${num(f.neg_llantas)} llantas`, 'azul');
  if (f.tipo === 'prospecto') return f.n_interacciones ? chip('Prospecto · en seguimiento', 'ambar') : chip('Prospecto · sin interacción', 'gris');
  if (f.caida_pct !== null && f.caida_pct !== undefined && f.caida_pct < 60) return chip(`Caída: ${f.caida_pct}% vs año anterior`, 'rojo');
  if (f.ultima_compra) {
    const meses = Math.floor(diasDesde(f.ultima_compra) / 30);
    if (meses >= 2) return chip(`Sin compra hace ${meses} meses`, 'rojo');
    return chip('Activo · compra mensual', 'verde');
  }
  return chip('Sin compra registrada', 'gris');
}

const estadoLista = { texto: '', plaza: '', subsegmento: '', zona: '', tipo: 'todos', pagina: 0, caida: false };

export async function renderLista(cont, { perfil }) {
  const { data: fil, error } = await sb.rpc('filtros_clientes');
  if (error) throw error;
  const f = estadoLista;
  const esEdn = perfil.rol === 'edn';
  const buscar = el('input', { type: 'search', 'aria-label': 'Buscar', placeholder: 'Buscar por nombre, No. CRM, RFC o contacto', value: f.texto, style: { flex: '1 1 280px' } });
  const resultados = el('div', { class: 'col' });
  const control = controlVista('clientes', 'Cómo ver los clientes');
  cont.classList.add('ancho-total');
  const cambiar = (k) => (e) => { f[k] = e.target.value; f.pagina = 0; pintar(); };
  const filtros = el('div', { class: 'filtros' }, buscar,
    selector({ 'aria-label': 'Plaza', class: 'auto', on: { change: cambiar('plaza') } }, [{ valor: '', texto: 'Plaza: todas' }, ...(fil.plazas || [])], f.plaza),
    selector({ 'aria-label': 'Subsegmento', class: 'auto', on: { change: cambiar('subsegmento') } },
      [{ valor: '', texto: 'Subsegmento: todos' }, ...(fil.subsegmentos || []).map((s) => ({ valor: s.subsegmento, texto: s.corto }))], f.subsegmento),
    esEdn ? null : selector({ 'aria-label': 'EDN', class: 'auto', on: { change: cambiar('zona') } },
      [{ valor: '', texto: 'EDN: todos' }, ...(fil.zonas || []).map((z) => ({ valor: z.zona, texto: `${z.edn || 'sin EDN'} · ${z.zona}` }))], f.zona),
    selector({ 'aria-label': 'Tipo', class: 'auto', on: { change: cambiar('tipo') } },
      [{ valor: 'todos', texto: 'Tipo: clientes y prospectos' }, { valor: 'clientes', texto: 'Solo clientes' }, { valor: 'prospectos', texto: 'Solo prospectos' }], f.tipo),
    // D-58: caída estadística (últimos 3 meses < 60% del mismo periodo del año anterior).
    el('button', { type: 'button', class: 'btn btn-chico', id: 'filtro-caida', 'aria-pressed': String(f.caida),
      title: 'Compra de los últimos 3 meses menor al 60% del mismo periodo del año anterior',
      on: { click: (e) => { f.caida = !f.caida; f.pagina = 0; e.currentTarget.setAttribute('aria-pressed', String(f.caida)); pintar(); } } }, 'Caída'));
  buscar.addEventListener('input', debounce(() => { f.texto = buscar.value; f.pagina = 0; pintar(); }, 400));

  montar(cont,
    el('div', { class: 'encabezado' },
      el('div', {}, el('h1', {}, 'Clientes y prospectos'),
        el('div', { class: 'sub' }, 'Clientes TYCMORS del CRM y prospectos de la lista objetivo')),
      el('div', { class: 'fila' },
        ['admin', 'direccion', 'comercial', 'puente'].includes(perfil.rol) ? el('a', { class: 'btn', href: '#/sin-edn' }, 'Clientes sin EDN asignado') : null,
        ['edn', 'puente', 'admin'].includes(perfil.rol) ? el('a', { class: 'btn btn-primario', href: '#/interaccion' }, '+ Nuevo prospecto') : null)),
    el('div', { class: 'lista-cab' }, filtros, control.nodo), resultados);

  async function pintar() {
    montar(resultados, cargando());
    const { data, error: e } = await sb.rpc('buscar_clientes', {
      p_texto: f.texto || null, p_plaza: f.plaza || null, p_subsegmento: f.subsegmento || null,
      p_zona: f.zona || null, p_tipo: f.tipo, p_pagina: f.pagina, p_caida: f.caida,
    });
    if (e) { montar(resultados, mensajeError(textoError(e))); return; }
    if (data.zona_sin_asignar) { montar(resultados, el('div', { class: 'aviso ambar' }, el('b', {}, 'Tu zona aún no está asignada. '), 'Cuando el administrador la asigne verás aquí los clientes de tu zona. Para registrar una interacción usa el buscador de Interacción.')); return; }
    if (!data.filas.length) { montar(resultados, vacio('Sin resultados.')); return; }
    const destino = (x) => (x.id_crm ? `#/clientes/${encodeURIComponent(x.id_crm)}` : `#/clientes/p-${x.prospecto_id}`);
    const dato = (v, texto = num) => (v !== null && v !== undefined ? texto(v) : null);
    montar(resultados,
      lista({ control, filas: data.filas, minAncho: 900,
        atributos: (x) => ({ class: 'clic', on: { click: () => { location.hash = destino(x); } } }),
        columnas: [
          { titulo: 'No. CRM', en: 'sub', celda: (x) => x.id_crm || '—', tarjeta: (x) => (x.id_crm ? `No. CRM ${x.id_crm}` : null) },
          { titulo: 'Cliente', en: 'nombre', celda: (x) => el('a', { href: destino(x) }, x.nombre) },
          { titulo: 'Subsegmento', en: 'sub', celda: (x) => subsegCorto(x.subsegmento) },
          { titulo: 'Plaza', en: 'sub', celda: (x) => x.plaza || '—' },
          { titulo: 'EDN', en: 'sub', celda: (x) => x.edn || '—' },
          { titulo: 'Parque', en: 'cifra', der: true, celda: (x) => num(x.unidades) },
          { titulo: 'Potencial llantas/mes', corto: 'Potencial/mes', en: 'cifra', der: true, celda: (x) => dato(x.potencial) || 'sin datos' },
          { titulo: 'Participación %', corto: 'Participación', en: 'cifra', der: true, celda: (x) => dato(x.participacion, (v) => `${num(Math.round(100 * v))}%`) || '—' },
          { titulo: 'Situación', en: 'estado', celda: (x) => el('div', { class: 'fila', style: { gap: '4px' } }, situacion(x), chipNoViene(x),
            x.credito_express ? chip('Crédito Express', 'ambar') : null, x.con_saldo_vencido ? chip('Con saldo vencido', 'rojo') : null) },
        ] }),
      el('div', { class: 'paginador' },
        el('span', {}, `Página ${f.pagina + 1}`),
        el('button', { class: 'btn btn-chico', type: 'button', disabled: f.pagina === 0, on: { click: () => { f.pagina--; pintar(); } } }, 'Anterior'),
        el('button', { class: 'btn btn-chico', type: 'button', disabled: !data.hay_mas, on: { click: () => { f.pagina++; pintar(); } } }, 'Siguiente')));
  }
  await pintar();
}

export async function renderFicha(cont, { perfil, params }) {
  const esProspecto = params.id.startsWith('p-');
  const { data: d, error } = await sb.rpc('ficha_cliente_v2', esProspecto
    ? { p_id_crm: null, p_prospecto: params.id.slice(2) } : { p_id_crm: params.id, p_prospecto: null });
  if (error) throw error;
  if (!d) { montar(cont, el('a', { href: '#/clientes' }, '← Clientes'), vacio('No encontramos este cliente.')); return; }
  if (d.abreviacion && !d.edn_abreviacion) d.inactivas = await leerInactivas();
  const margen = ROLES_MARGEN.includes(perfil.rol);
  const c12 = d.compra_12m;
  const q = new URLSearchParams(d.id_crm ? { id_crm: d.id_crm } : { prospecto: d.prospecto_id });
  const puedeInteraccion = ['edn', 'puente', 'admin'].includes(perfil.rol);
  const dato = (et, v) => el('div', {}, el('div', { class: 'peq' }, et), el('b', {}, v ?? '—'));
  const recargar = () => renderFicha(cont, { perfil, params });

  montar(cont,
    el('a', { href: '#/clientes', class: 'liga-tactil' }, '← Clientes'),
    el('div', { class: 'dos-col' },
      el('div', { class: 'principal' },
        el('section', { class: 'tarjeta' },
          el('div', {},
            el('div', { class: 'peq', style: { fontWeight: 600 } }, d.id_crm ? `No. CRM ${d.id_crm} · Cliente` : `Prospecto${d.en_top ? ' · lista objetivo' : ''}`),
            el('h1', { style: { fontSize: '22px', margin: '2px 0 6px' } }, d.nombre),
            el('div', { class: 'fila', style: { gap: '6px' } },
              chip(`${subsegCorto(d.subsegmento)}${d.unidades ? ` · ${num(d.unidades)} unidades de parque` : ''}`),
              chip([d.ciudad, d.sucursal ? `Suc. ${d.sucursal}` : null].filter(Boolean).join(' · ') || 'Sin plaza'),
              d.zona ? chip(`Zona ${d.zona}`) : chip('Sin zona'),
              d.con_saldo_vencido ? chip('Con saldo vencido', 'rojo') : null, chipNoViene(d))),
          el('div', { class: 'rejilla-2', style: { fontSize: '13px' } },
            d.id_crm ? dato('EDN asignado (Abreviacion)', d.abreviacion ? `${d.edn_abreviacion || sinEdn(d.abreviacion, d.inactivas)} (${d.abreviacion})` : 'Sin Abreviacion')
              : dato('EDN de la zona', d.edn),
            dato('Crédito', d.expediente?.credito ? CREDITO_TXT[d.expediente.credito] : null),
            dato('Expediente', d.expediente ? null : 'Sin expediente'),
            dato('Negociación', d.negociacion ? `${NEG_TXT[d.negociacion.estatus] || d.negociacion.estatus} · ${num(d.negociacion.volumen_llantas)} llantas` : 'Sin negociación'),
            d.status ? dato('Status CRM', d.status) : null,
            d.giro ? dato('Giro', d.giro) : null),
          d.expediente ? el('a', { href: `#/expediente/${d.expediente.id}` },
            `Ver expediente: ${d.expediente.estado === 'perdido' ? 'Cte. Sin Interés' : ETAPA_TXT[d.expediente.etapa]}${d.expediente.estado === 'pausado' ? ' (pausado)' : ''}`) : null),
        d.id_crm ? tarjetaDatosCrm(d, recargar) : null,
        d.id_crm ? el('section', { class: 'tarjeta' },
          el('h2', {}, 'Compra de los últimos 12 meses'),
          c12 ? el('div', { class: 'kpis' },
            el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Llantas de camión'), el('span', { class: 'kpi-v' }, num(c12.piezas))),
            el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Venta (todas las líneas)'), el('span', { class: 'kpi-v' }, dinero(c12.venta))),
            el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Meses con compra'), el('span', { class: 'kpi-v' }, num(c12.meses_con_compra)),
              el('span', { class: 'kpi-n' }, c12.ultima ? `última: ${fecha(c12.ultima, true)}` : 'sin compras')),
            margen && 'margen_pct' in c12 ? el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Margen bruto'), el('span', { class: 'kpi-v' }, pct(c12.margen_pct)), el('span', { class: 'kpi-n' }, 'costo de facturación')) : null,
            margen && 'saldo_total' in d ? el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Saldo total'), el('span', { class: 'kpi-v' }, dinero(d.saldo_total)),
              el('span', { class: ['kpi-n', d.con_saldo_vencido && 'rojo'] }, `vencido ${dinero(d.saldo_vencido)}`)) : null)
            : vacio('Sin datos de compra')) : null,
        el('section', { class: 'tarjeta' },
          el('h2', {}, 'Potencial'),
          el('div', { class: 'kpis' },
            el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Potencial llantas/mes'),
              el('span', { class: 'kpi-v' }, d.potencial !== null && d.potencial !== undefined ? num(d.potencial) : 'sin datos'),
              el('span', { class: 'kpi-n' }, 'parque vehicular × 10 llantas al año ÷ 12')),
            d.id_crm ? el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Participación'),
              el('span', { class: 'kpi-v' }, d.participacion !== null && d.participacion !== undefined ? `${num(Math.round(100 * d.participacion))}%` : 'sin datos'),
              el('span', { class: 'kpi-n' }, 'compra promedio de 3 meses ÷ potencial')) : null,
            d.caida_3m !== null && d.caida_3m !== undefined ? el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Últimos 3 meses vs año anterior'),
              el('span', { class: ['kpi-v', d.caida_3m < 60 && 'rojo'] }, `${num(d.caida_3m)}%`),
              el('span', { class: 'kpi-n' }, d.caida_3m < 60 ? 'Caída' : 'sin caída')) : null)),
        d.credito_express ? creditoExpress(d) : null,
        el('section', { class: 'tarjeta' }, el('h2', {}, 'Últimas interacciones'),
          d.interacciones.length ? el('div', { class: 'col', style: { gap: '6px', fontSize: '13px' } }, d.interacciones.map((i) => el('div', {},
            el('b', {}, fecha(i.fecha)), ` · ${TIPO_TXT[i.tipo]} · ${i.usuario || ''}${i.contacto ? ` · con ${i.contacto}` : ''}${i.primer_contacto ? ' · primer contacto' : ''}`)))
            : el('p', { class: 'sub' }, 'Sin interacciones registradas.'))),
      el('aside', { class: 'lateral' },
        d.id_crm ? tarjetaContactos(d, recargar) : el('section', { class: 'tarjeta' }, el('h2', {}, 'Contactos'),
          el('p', { class: 'sub' }, [d.telefono, d.correo, d.web].filter(Boolean).join(' · ') || 'Sin contactos.')),
        el('div', { class: 'fila' },
          puedeInteraccion ? el('a', { class: 'btn', href: `#/interaccion?${q}` }, 'Registrar interacción') : null))));
}

// D-57: Crédito Express pendiente. Solo la bandera y la fecha de la lista; los saldos no viajan al EDN.
function creditoExpress(d) {
  const msg = el('div', { 'aria-live': 'assertive' });
  const com = el('input', { id: 'ce-com', placeholder: 'Comentario (opcional)' });
  return el('section', { class: 'tarjeta', id: 'credito-express' },
    el('h2', {}, 'Crédito Express'),
    el('div', { class: 'aviso ambar' }, el('b', {}, 'Documentación pendiente. '),
      `Está en la lista de Crédito Express del ${fecha(d.credito_express.fecha_lista)}: recaba la documentación y entrégala a Cartera.`),
    d.puede_entregar_ce ? el('div', { class: 'col', style: { gap: '8px' } },
      el('label', { for: 'ce-com' }, 'Comentario', com),
      el('button', { type: 'button', class: 'btn', on: { click: async (e) => {
        e.currentTarget.disabled = true;
        const { error } = await sb.rpc('entregar_credito_express', { p_idcliente: d.cuenta, p_comentario: com.value || null });
        if (error) { montar(msg, mensajeError(textoError(error))); e.target.disabled = false; return; }
        montar(e.target.closest('.col'), mensajeExito('Registrado: documentación entregada a Cartera.'));
      } } }, 'Documentación entregada a Cartera'), msg) : null);
}
