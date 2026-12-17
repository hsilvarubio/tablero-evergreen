// Clientes y prospectos (C01-E4, mockup Clientes.dc.html): lista, ficha y solicitud de corrección.
import { sb } from '../supabase.js';
const NEG_TXT = { en_negociacion: 'En negociación', cotizacion_enviada: 'Cotización enviada', ganada: 'Ganada', perdida: 'Perdida' };
import {
  el, montar, chip, vacio, num, dinero, pct, fecha, mensajeError, mensajeExito, textoError, cargando, selector, debounce,
  subsegCorto, tabla, diasDesde, ROLES_MARGEN,
} from '../ui.js';

const ETAPA_N = { por_tomar: 0, presentacion: 1, inteligencia: 2, propuesta: 3, conexion_ca: 4, incorporado: 5 };
const ETAPA_TXT = { por_tomar: 'Por tomar', presentacion: '1. Presentación', inteligencia: '2. Inteligencia', propuesta: '3. Propuesta', conexion_ca: '4. Conexión CA', incorporado: '5. Incorporado' };
const CREDITO_TXT = { no_aplica_contado: 'No aplica (contado)', documentos_solicitados: 'Documentos solicitados', documentos_completos: 'Documentos completos', en_revision: 'En revisión', autorizado: 'Autorizado', rechazado: 'Rechazado' };
const TIPO_TXT = { presencial: 'Presencial', whatsapp: 'WhatsApp', llamada: 'Llamada', reunion_linea: 'Reunión en línea' };

/** Chip de situación (E4 §2). */
export function situacion(f) {
  if (f.expediente_id && f.estado === 'activo') return chip(`En incorporación · ${f.etapa === 'por_tomar' ? 'por tomar' : `etapa ${ETAPA_N[f.etapa]}`}`, 'azul');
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

const estadoLista = { texto: '', plaza: '', subsegmento: '', zona: '', tipo: 'todos', pagina: 0 };

export async function renderLista(cont, { perfil }) {
  const { data: fil, error } = await sb.rpc('filtros_clientes');
  if (error) throw error;
  const f = estadoLista;
  const esEdn = perfil.rol === 'edn';
  const buscar = el('input', { type: 'search', 'aria-label': 'Buscar', placeholder: 'Buscar por nombre, No. CRM, RFC o contacto', value: f.texto, style: { flex: '1 1 280px' } });
  const resultados = el('div', { class: 'col' });
  const cambiar = (k) => (e) => { f[k] = e.target.value; f.pagina = 0; pintar(); };
  const filtros = el('div', { class: 'filtros' }, buscar,
    selector({ 'aria-label': 'Plaza', class: 'auto', on: { change: cambiar('plaza') } }, [{ valor: '', texto: 'Plaza: todas' }, ...(fil.plazas || [])], f.plaza),
    selector({ 'aria-label': 'Subsegmento', class: 'auto', on: { change: cambiar('subsegmento') } },
      [{ valor: '', texto: 'Subsegmento: todos' }, ...(fil.subsegmentos || []).map((s) => ({ valor: s.subsegmento, texto: s.corto }))], f.subsegmento),
    esEdn ? null : selector({ 'aria-label': 'EDN', class: 'auto', on: { change: cambiar('zona') } },
      [{ valor: '', texto: 'EDN: todos' }, ...(fil.zonas || []).map((z) => ({ valor: z.zona, texto: `${z.edn || 'sin EDN'} · ${z.zona}` }))], f.zona),
    selector({ 'aria-label': 'Tipo', class: 'auto', on: { change: cambiar('tipo') } },
      [{ valor: 'todos', texto: 'Tipo: clientes y prospectos' }, { valor: 'clientes', texto: 'Solo clientes' }, { valor: 'prospectos', texto: 'Solo prospectos' }], f.tipo));
  buscar.addEventListener('input', debounce(() => { f.texto = buscar.value; f.pagina = 0; pintar(); }, 400));

  montar(cont,
    el('div', { class: 'encabezado' },
      el('div', {}, el('h1', {}, 'Clientes y prospectos'),
        el('div', { class: 'sub' }, 'Clientes TYCMORS del CRM (solo lectura) y prospectos de la lista objetivo')),
      ['edn', 'puente', 'admin'].includes(perfil.rol) ? el('a', { class: 'btn btn-primario', href: '#/interaccion' }, '+ Nuevo prospecto') : null),
    filtros, resultados);

  async function pintar() {
    montar(resultados, cargando());
    const { data, error: e } = await sb.rpc('buscar_clientes', {
      p_texto: f.texto || null, p_plaza: f.plaza || null, p_subsegmento: f.subsegmento || null,
      p_zona: f.zona || null, p_tipo: f.tipo, p_pagina: f.pagina,
    });
    if (e) { montar(resultados, mensajeError(textoError(e))); return; }
    if (data.zona_sin_asignar) { montar(resultados, el('div', { class: 'aviso ambar' }, el('b', {}, 'Tu zona aún no está asignada. '), 'Cuando el administrador la asigne verás aquí los clientes de tu zona. Para registrar una interacción usa el buscador de Interacción.')); return; }
    if (!data.filas.length) { montar(resultados, vacio('Sin resultados.')); return; }
    const filas = data.filas.map((x) => {
      const destino = x.id_crm ? `#/clientes/${encodeURIComponent(x.id_crm)}` : `#/clientes/p-${x.prospecto_id}`;
      return el('tr', { class: 'clic', on: { click: () => { location.hash = destino; } } },
        el('td', {}, x.id_crm || '—'),
        el('th', { scope: 'row' }, el('a', { href: destino }, x.nombre)),
        el('td', {}, subsegCorto(x.subsegmento)), el('td', {}, x.plaza || '—'), el('td', {}, x.edn || '—'),
        el('td', { class: 'der' }, num(x.unidades)),
        el('td', {}, el('div', { class: 'fila', style: { gap: '4px' } }, situacion(x), x.con_saldo_vencido ? chip('Con saldo vencido', 'rojo') : null)));
    });
    montar(resultados,
      el('div', { class: 'tabla-caja' }, tabla([
        { titulo: 'No. CRM', ancho: '10%' }, { titulo: 'Cliente', ancho: '28%' }, { titulo: 'Subsegmento', ancho: '12%' },
        { titulo: 'Plaza', ancho: '11%' }, { titulo: 'EDN', ancho: '12%' }, { titulo: 'Unid.', der: true, ancho: '7%' }, { titulo: 'Situación', ancho: '20%' }],
      filas, { minAncho: 760 })),
      el('div', { class: 'paginador' },
        el('span', {}, `Página ${f.pagina + 1}`),
        el('button', { class: 'btn btn-chico', type: 'button', disabled: f.pagina === 0, on: { click: () => { f.pagina--; pintar(); } } }, 'Anterior'),
        el('button', { class: 'btn btn-chico', type: 'button', disabled: !data.hay_mas, on: { click: () => { f.pagina++; pintar(); } } }, 'Siguiente')));
  }
  await pintar();
}

export async function renderFicha(cont, { perfil, params }) {
  const esProspecto = params.id.startsWith('p-');
  const { data: d, error } = await sb.rpc('ficha_cliente', esProspecto
    ? { p_id_crm: null, p_prospecto: params.id.slice(2) } : { p_id_crm: params.id, p_prospecto: null });
  if (error) throw error;
  if (!d) { montar(cont, el('a', { href: '#/clientes' }, '← Clientes'), vacio('No encontramos este cliente.')); return; }
  const margen = ROLES_MARGEN.includes(perfil.rol);
  const c12 = d.compra_12m;
  const q = new URLSearchParams(d.id_crm ? { id_crm: d.id_crm } : { prospecto: d.prospecto_id });
  const puedeInteraccion = ['edn', 'puente', 'admin'].includes(perfil.rol);
  const dato = (et, v) => el('div', {}, el('div', { class: 'peq' }, et), el('b', {}, v ?? '—'));
  const correccion = el('div');

  montar(cont,
    el('a', { href: '#/clientes' }, '← Clientes'),
    el('div', { class: 'dos-col' },
      el('div', { class: 'principal' },
        el('section', { class: 'tarjeta' },
          el('div', {},
            el('div', { class: 'peq', style: { fontWeight: 600 } }, d.id_crm ? `No. CRM ${d.id_crm} · Cliente` : `Prospecto${d.en_top ? ' · lista objetivo' : ''}`),
            el('h1', { style: { fontSize: '22px', margin: '2px 0 6px' } }, d.nombre),
            el('div', { class: 'fila', style: { gap: '6px' } },
              chip(`${subsegCorto(d.subsegmento)}${d.unidades ? ` · ${num(d.unidades)} unidades` : ''}`),
              chip([d.ciudad, d.sucursal ? `Suc. ${d.sucursal}` : null].filter(Boolean).join(' · ') || 'Sin plaza'),
              d.zona ? chip(`Zona ${d.zona}`) : chip('Sin zona'),
              d.con_saldo_vencido ? chip('Con saldo vencido', 'rojo') : null)),
          el('div', { class: 'rejilla-2', style: { fontSize: '13px' } },
            dato('EDN asignado', d.edn),
            dato('Crédito', d.expediente?.credito ? CREDITO_TXT[d.expediente.credito] : null),
            dato('Expediente', d.expediente ? null : 'Sin expediente'),
            dato('Negociación', d.negociacion ? `${NEG_TXT[d.negociacion.estatus] || d.negociacion.estatus} · ${num(d.negociacion.volumen_llantas)} llantas` : 'Sin negociación'),
            d.status ? dato('Status CRM', d.status) : null,
            d.giro ? dato('Giro', d.giro) : null),
          d.expediente ? el('a', { href: `#/expediente/${d.expediente.id}` },
            `Ver expediente: ${ETAPA_TXT[d.expediente.etapa]}${d.expediente.estado !== 'activo' ? ` (${d.expediente.estado})` : ''}`) : null),
        d.id_crm ? el('section', { class: 'tarjeta' },
          el('h2', {}, 'Compra de los últimos 12 meses'),
          c12 ? el('div', { class: 'kpis' },
            el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Llantas de camión'), el('span', { class: 'kpi-v' }, num(c12.piezas))),
            el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Venta (todas las líneas)'), el('span', { class: 'kpi-v' }, dinero(c12.venta))),
            el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Meses con compra'), el('span', { class: 'kpi-v' }, num(c12.meses_con_compra)),
              el('span', { class: 'kpi-n' }, c12.ultima ? `última: ${fecha(c12.ultima, true)}` : 'sin compras')),
            margen && 'margen_pct' in c12 ? el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Margen bruto'), el('span', { class: 'kpi-v' }, pct(c12.margen_pct)), el('span', { class: 'kpi-n' }, 'costo de facturación')) : null,
            margen && 'saldo_total' in d ? el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Saldo total'), el('span', { class: 'kpi-v' }, dinero(d.saldo_total)),
              el('span', { class: ['kpi-n', d.saldo_vencido > 0 && 'rojo'] }, `vencido ${dinero(d.saldo_vencido)}`)) : null)
            : vacio('Sin datos de compra')) : null,
        el('section', { class: 'tarjeta' }, el('h2', {}, 'Últimas interacciones'),
          d.interacciones.length ? el('div', { class: 'col', style: { gap: '6px', fontSize: '13px' } }, d.interacciones.map((i) => el('div', {},
            el('b', {}, fecha(i.fecha)), ` · ${TIPO_TXT[i.tipo]} · ${i.usuario || ''}${i.contacto ? ` · con ${i.contacto}` : ''}${i.primer_contacto ? ' · primer contacto' : ''}`)))
            : el('p', { class: 'sub' }, 'Sin interacciones registradas.'))),
      el('aside', { class: 'lateral' },
        el('section', { class: 'tarjeta' }, el('h2', {}, 'Contactos'),
          d.contactos.length ? d.contactos.map((k) => el('div', { style: { fontSize: '13px' } },
            el('b', {}, k.nombre || 'Contacto sin nombre'), k.puesto ? ` · ${k.puesto}` : '', el('br'),
            el('span', { class: 'sub' }, [k.celular, k.telefono, k.email].filter(Boolean).join(' · ') || 'sin datos de contacto')))
            : el('p', { class: 'sub' }, d.tipo === 'prospecto' ? [d.telefono, d.correo, d.web].filter(Boolean).join(' · ') || 'Sin contactos.' : 'Sin contactos en el CRM.')),
        el('div', { class: 'fila' },
          puedeInteraccion ? el('a', { class: 'btn', href: `#/interaccion?${q}` }, 'Registrar interacción') : null,
          d.id_crm ? el('button', { class: 'btn', type: 'button', on: { click: () => formularioCorreccion(correccion, d) } }, 'Solicitar corrección de datos') : null),
        correccion,
        d.id_crm ? el('p', { class: 'peq' }, 'Los datos del CRM no se editan aquí: la solicitud llega al administrador, se corrige en el ERP y se actualiza en la siguiente carga.') : null)));
}

// Lista cerrada de campos (D-19).
const CAMPOS = [
  ['subsegmento', 'Subsegmento', 'subsegmento'], ['segmento', 'Segmento', 'segmento'], ['sucursal', 'Sucursal', 'sucursal'],
  ['parque_vehicular', 'Parque vehicular', 'parque_vehicular'], ['camiones', 'Camiones', 'camiones'], ['status', 'Status', 'status'],
  ['rfc', 'RFC', 'rfc'], ['agrupador', 'Agrupador', 'agrupador'], ['direccion', 'Dirección', 'direccion'], ['asesor_edn', 'Asesor / EDN', 'asesor'],
  ['contacto_nombre', 'Contacto · nombre'], ['contacto_puesto', 'Contacto · puesto'], ['contacto_celular', 'Contacto · celular'],
  ['contacto_telefono', 'Contacto · teléfono'], ['contacto_email', 'Contacto · correo'], ['contacto_nuevo', 'Contacto nuevo'],
];

function formularioCorreccion(caja, d) {
  const campo = el('select', { id: 'corr-campo' }, CAMPOS.map(([v, t]) => el('option', { value: v }, t)));
  const actual = el('input', { id: 'corr-actual', readonly: true });
  const propuesto = el('input', { id: 'corr-propuesto', required: true });
  const comentario = el('textarea', { id: 'corr-coment', rows: 2 });
  const msg = el('div', { 'aria-live': 'assertive' });
  const llenar = () => {
    const def = CAMPOS.find((c) => c[0] === campo.value);
    actual.value = def[2] ? (d[def[2]] ?? '') : '';
  };
  campo.addEventListener('change', llenar);
  llenar();
  const enviar = el('button', { class: 'btn btn-primario', type: 'button', on: { click: async () => {
    if (!propuesto.value.trim()) { montar(msg, mensajeError('Escribe el valor propuesto.')); return; }
    enviar.disabled = true;
    const { data: u } = await sb.auth.getUser();
    const { error } = await sb.from('solicitudes_correccion').insert({
      id_crm: d.id_crm, campo: campo.value, valor_actual: actual.value || null, valor_propuesto: propuesto.value.trim(),
      comentario: comentario.value.trim() || null, solicitante_id: u.user.id,
    });
    if (error) { montar(msg, mensajeError(textoError(error))); enviar.disabled = false; return; }
    montar(caja, mensajeExito('Solicitud enviada al administrador.'));
  } } }, 'Enviar solicitud');
  montar(caja, el('section', { class: 'tarjeta' }, el('h2', {}, 'Solicitar corrección'),
    el('label', { for: 'corr-campo' }, 'Campo', campo),
    el('label', { for: 'corr-actual' }, 'Valor actual', actual),
    el('label', { for: 'corr-propuesto' }, 'Valor propuesto', propuesto),
    el('label', { for: 'corr-coment' }, 'Comentario', comentario), msg, enviar));
}
