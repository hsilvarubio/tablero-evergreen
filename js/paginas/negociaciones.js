// Operaciones en negociación (C01-E7, mockup Negociaciones.dc.html, D-08).
import { sb } from '../supabase.js';
import { el, montar, chip, num, fecha, diasDesde, mesLargo, kpi, mensajeError, textoError, vacio, selector, tabla, debounce } from '../ui.js';

const ESTATUS = [['en_negociacion', 'En negociación'], ['cotizacion_enviada', 'Cotización enviada'], ['ganada', 'Ganada'], ['perdida', 'Perdida']];
const EST_TXT = Object.fromEntries(ESTATUS);
const EST_COLOR = { en_negociacion: 'ambar', cotizacion_enviada: 'azul', ganada: 'verde', perdida: 'rojo' };
const ABIERTAS = ['en_negociacion', 'cotizacion_enviada'];
const COLS = 'id, cliente_texto, id_crm, prospecto_id, volumen_llantas, responsable_id, contacto, guia, estatus, notas, ultimo_movimiento, creado_por, creado_en';
const f = { filtro: 'abiertas', texto: '' };

export async function render(cont, { perfil }) {
  const [neg, resp] = await Promise.all([
    sb.from('negociaciones').select(COLS).order('ultimo_movimiento', { ascending: false }),
    sb.from('perfiles').select('id, nombre, rol').in('rol', ['puente', 'negociacion']).eq('activo', true).order('nombre')]);
  if (neg.error) throw neg.error;
  if (resp.error) throw resp.error;
  const datos = neg.data;
  const nombres = Object.fromEntries(resp.data.map((p) => [p.id, p.nombre]));
  const editaTodo = ['puente', 'comercial', 'admin'].includes(perfil.rol);
  const puedeEditar = (n) => editaTodo || (perfil.rol === 'negociacion' && n.responsable_id === perfil.id);
  const puedeCrear = editaTodo || perfil.rol === 'negociacion';
  const hoy = new Date();
  const abiertas = datos.filter((n) => ABIERTAS.includes(n.estatus));
  const ganadasMes = datos.filter((n) => n.estatus === 'ganada' && new Date(n.ultimo_movimiento).getMonth() === hoy.getMonth()
    && new Date(n.ultimo_movimiento).getFullYear() === hoy.getFullYear());
  const sinMov = abiertas.filter((n) => diasDesde(n.ultimo_movimiento) >= 5);
  const tablaCaja = el('div', { class: 'tabla-caja' });

  montar(cont,
    el('div', {}, el('h1', {}, 'Operaciones en negociación'),
      el('div', { class: 'sub' }, 'Operaciones grandes que trae Héctor Real con ejecutivos, de clientes de la lista objetivo o de fuera. Volumen en llantas de camión.')),
    el('div', { class: 'kpis' },
      kpi('Operaciones abiertas', num(abiertas.length), 'cotización enviada o en negociación'),
      kpi('Llantas en negociación', num(abiertas.reduce((s, n) => s + n.volumen_llantas, 0)), 'potencial de corto plazo'),
      el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, 'Sin movimiento 5+ días'),
        el('span', { class: ['kpi-v', sinMov.length && 'rojo'] }, num(sinMov.length)), el('span', { class: 'kpi-n' }, 'aparece en la agenda')),
      kpi(`Ganadas en ${mesLargo(hoy.getMonth() + 1)}`, num(ganadasMes.length), `${num(ganadasMes.reduce((s, n) => s + n.volumen_llantas, 0))} llantas`)),
    puedeCrear ? formularioAlta(perfil, resp.data, () => render(cont, { perfil })) : null,
    el('div', { class: 'filtros' },
      el('input', { type: 'search', 'aria-label': 'Buscar operación', placeholder: 'Buscar cliente, contacto o guía', value: f.texto, style: { flex: '1 1 260px' },
        on: { input: debounce((e) => { f.texto = e.target.value; pintar(); }, 250) } }),
      selector({ 'aria-label': 'Filtro', class: 'auto', on: { change: (e) => { f.filtro = e.target.value; pintar(); } } },
        [{ valor: 'abiertas', texto: 'Abiertas' }, { valor: 'ganada', texto: 'Ganadas' }, { valor: 'perdida', texto: 'Perdidas' }, { valor: 'todas', texto: 'Todas' }], f.filtro)),
    tablaCaja);

  function pintar() {
    const t = f.texto.trim().toLowerCase();
    const filas = datos.filter((n) => (f.filtro === 'todas' || (f.filtro === 'abiertas' ? ABIERTAS.includes(n.estatus) : n.estatus === f.filtro))
      && (!t || [n.cliente_texto, n.contacto, n.guia, n.notas].some((x) => (x || '').toLowerCase().includes(t))));
    if (!filas.length) { montar(tablaCaja, vacio('Sin operaciones.')); return; }
    montar(tablaCaja, tabla([{ titulo: 'Cliente', ancho: '22%' }, { titulo: 'Llantas', der: true, ancho: '8%' }, { titulo: 'Responsable', ancho: '11%' },
      { titulo: 'Contacto', ancho: '13%' }, { titulo: 'Estatus', ancho: '14%' }, { titulo: 'Últ. movimiento', ancho: '11%' }, { titulo: 'Notas', ancho: '21%' }],
    filas.map((n) => fila(n)), { minAncho: 900 }));
  }

  function fila(n) {
    const dias = diasDesde(n.ultimo_movimiento);
    const editable = puedeEditar(n);
    const est = editable ? selector({ 'aria-label': `Estatus de ${n.cliente_texto}`, class: 'auto' }, ESTATUS.map(([v, t]) => ({ valor: v, texto: t })), n.estatus) : chip(EST_TXT[n.estatus], EST_COLOR[n.estatus]);
    const notas = editable ? el('input', { 'aria-label': `Notas de ${n.cliente_texto}`, value: n.notas || '' }) : (n.notas || '');
    const msg = el('div');
    const guardar = editable ? el('button', { class: 'btn btn-chico', type: 'button', on: { click: async () => {
      const { error } = await sb.from('negociaciones').update({ estatus: est.value, notas: notas.value.trim() || null }).eq('id', n.id);
      if (error) { montar(msg, mensajeError(textoError(error))); return; }
      render(cont, { perfil });
    } } }, 'Guardar') : null;
    return el('tr', {},
      el('th', { scope: 'row' }, n.cliente_texto, !n.id_crm && !n.prospecto_id ? el('div', { class: 'peq', style: { fontWeight: 400 } }, 'fuera de la lista objetivo') : null),
      el('td', { class: 'der' }, num(n.volumen_llantas)), el('td', {}, nombres[n.responsable_id] || '—'), el('td', {}, n.contacto || '—'),
      el('td', {}, est), el('td', { class: ABIERTAS.includes(n.estatus) && dias >= 5 ? 'rojo' : null, style: { fontWeight: ABIERTAS.includes(n.estatus) && dias >= 5 ? 600 : null } },
        `${fecha(n.ultimo_movimiento)}${ABIERTAS.includes(n.estatus) && dias >= 5 ? ` · ${dias} días` : ''}`),
      el('td', {}, el('div', { class: 'fila', style: { flexWrap: 'nowrap' } }, notas, guardar), msg));
  }
  pintar();
}

function formularioAlta(perfil, responsables, alTerminar) {
  const elegido = { id_crm: null, prospecto_id: null };
  const cliente = el('input', { id: 'n-cliente', placeholder: 'Escribe o elige de la lista', autocomplete: 'off', list: 'n-clientes-lista' });
  const lista = el('datalist', { id: 'n-clientes-lista' });
  let opciones = [];
  cliente.addEventListener('input', debounce(async () => {
    elegido.id_crm = null; elegido.prospecto_id = null;
    const t = cliente.value.trim();
    const o = opciones.find((x) => x.nombre === t);
    if (o) { elegido.id_crm = o.id_crm || null; elegido.prospecto_id = o.prospecto_id || null; return; }
    if (t.length < 3) return;
    const { data } = await sb.rpc('buscar_empresas', { p_texto: t });
    if (t !== cliente.value.trim()) return;  // respuesta vieja
    opciones = data || [];
    montar(lista, opciones.map((x) => el('option', { value: x.nombre }, `${x.tipo === 'cliente' ? 'Cliente' : 'Prospecto'} · ${x.ciudad || ''}`)));
  }, 300));
  const vol = el('input', { id: 'n-vol', type: 'number', min: 0, placeholder: '0' });
  const resp = selector({ id: 'n-resp' }, responsables.filter((r) => perfil.rol !== 'negociacion' || r.id === perfil.id)
    .map((r) => ({ valor: r.id, texto: r.nombre })), perfil.rol === 'puente' || perfil.rol === 'negociacion' ? perfil.id : '');
  const contacto = el('input', { id: 'n-contacto', placeholder: 'Nombre y puesto' });
  const guia = el('input', { id: 'n-guia' });
  const estatus = selector({ id: 'n-estatus' }, ESTATUS.map(([v, t]) => ({ valor: v, texto: t })));
  const notas = el('input', { id: 'n-notas', placeholder: 'Opcional' });
  const msg = el('div', { 'aria-live': 'assertive' });
  const btn = el('button', { class: 'btn btn-primario', type: 'button', style: { alignSelf: 'flex-start' }, on: { click: async () => {
    if (!cliente.value.trim()) { montar(msg, mensajeError('Escribe el cliente.')); return; }
    if (!vol.value) { montar(msg, mensajeError('Escribe el volumen en llantas.')); return; }
    btn.disabled = true;
    const { data: u } = await sb.auth.getUser();
    const { error } = await sb.from('negociaciones').insert({
      cliente_texto: cliente.value.trim(), id_crm: elegido.id_crm, prospecto_id: elegido.prospecto_id, volumen_llantas: Number(vol.value),
      responsable_id: resp.value || null, contacto: contacto.value.trim() || null, guia: guia.value.trim() || null, estatus: estatus.value,
      notas: notas.value.trim() || null, creado_por: u.user.id,
    });
    if (error) { montar(msg, mensajeError(textoError(error))); btn.disabled = false; return; }
    alTerminar();
  } } }, 'Registrar');
  return el('section', { class: 'tarjeta' }, el('h2', {}, 'Registrar operación'),
    el('div', { class: 'kpis' },
      el('label', { for: 'n-cliente' }, 'Cliente', cliente, lista), el('label', { for: 'n-vol' }, 'Volumen (llantas de camión)', vol),
      el('label', { for: 'n-resp' }, 'Responsable del seguimiento', resp), el('label', { for: 'n-contacto' }, 'Contacto del cliente', contacto),
      el('label', { for: 'n-guia' }, 'No. de guía de la cotización', guia), el('label', { for: 'n-estatus' }, 'Estatus', estatus),
      el('label', { for: 'n-notas', style: { gridColumn: 'span 2' } }, 'Notas', notas)),
    msg, btn);
}
