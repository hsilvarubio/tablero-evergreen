// Registrar interacción (C01-E5, mockup Visita.dc.html). Celular primero, una sola página (D-17).
import { sb } from '../supabase.js';
import { el, montar, mensajeError, mensajeExito, textoError, debounce, subsegCorto, hoyISO, cargando } from '../ui.js';

const TIPOS = [['presencial', 'Presencial'], ['whatsapp', 'WhatsApp'], ['llamada', 'Llamada'], ['reunion_linea', 'Reunión en línea']];
const RESULTADOS = [
  ['con_interlocutor_interesado', 'Tengo interlocutor y le interesa'],
  ['sin_contacto', 'Sin contacto'],
  ['sin_interes_por_ahora', 'Contacto sin interés por ahora'],
  ['pide_propuesta', 'Pide propuesta'],
  ['no_le_interesa', 'No le interesa'],
];
const OBJETIVO_BASE = 'Conseguir a quien decide la compra y los datos básicos.';
// D-15: se llena desde el catálogo (subsegmentos.abre_expediente = false).
let NO_META = ['PEQUEÑOS TRANSPORTISTAS', 'HOMBRES CAMION'];

let subsegmentos = null;
async function cargarSubsegmentos() {
  if (!subsegmentos) {
    const { data, error } = await sb.from('subsegmentos').select('subsegmento, corto, abre_expediente, orden').order('orden');
    if (error) throw error;
    subsegmentos = data;
  }
  return subsegmentos;
}

function cabecera(titulo) {
  return el('div', { class: 'cab-simple' },
    el('a', { href: '#/tablero', 'aria-label': 'Regresar al inicio' }, '←'),
    el('h1', {}, titulo));
}

export async function render(cont, { perfil, query }) {
  const subs = await cargarSubsegmentos();
  NO_META = subs.filter((s) => !s.abre_expediente).map((s) => s.subsegmento);
  const pre = {
    id_crm: query.get('id_crm'), prospecto_id: query.get('prospecto'), objetivo: query.get('objetivo'),
  };
  const estado = { empresa: null, ctx: null, tipo: 'presencial' };
  const cuerpo = el('div', { class: 'movil-cuerpo' });
  const pie = el('div', { class: 'pie-fijo' });
  const esMovil = perfil.rol === 'edn';
  montar(cont, cabecera('Registrar interacción'), cuerpo, pie);
  if (!esMovil) cont.classList.add('movil');

  if (pre.id_crm || pre.prospecto_id) {
    montar(cuerpo, cargando());
    try {
      const { data, error } = await sb.rpc('contexto_interaccion', { p_id_crm: pre.id_crm, p_prospecto: pre.prospecto_id });
      if (error) throw error;
      estado.empresa = { tipo: data.es_cliente ? 'cliente' : 'prospecto', id_crm: data.id_crm, prospecto_id: data.prospecto_id, nombre: data.nombre };
      estado.ctx = data;
      pintarFormulario();
    } catch (e) {
      montar(cuerpo, mensajeError(textoError(e)));
    }
  } else {
    pintarBuscador();
  }

  // ---------------- paso 1: elegir empresa
  function pintarBuscador() {
    montar(pie);
    const lista = el('div', { class: 'col', 'aria-live': 'polite' });
    const buscar = el('input', { id: 'buscar-empresa', type: 'search', placeholder: 'Nombre de la empresa o No. CRM', autocomplete: 'off' });
    const nueva = formularioNueva();
    const buscarAhora = debounce(async () => {
      const t = buscar.value.trim();
      if (t.length < 2) { montar(lista); return; }
      montar(lista, cargando('Buscando…'));
      const { data, error } = await sb.rpc('buscar_empresas', { p_texto: t });
      if (t !== buscar.value.trim()) return;  // llegó tarde: ya se escribió otra cosa
      if (error) { montar(lista, mensajeError(textoError(error))); return; }
      if (!data.length) { montar(lista, el('p', { class: 'sub' }, 'No encontramos esa empresa. Puedes darla de alta abajo.')); return; }
      montar(lista, data.map((x) => el('button', {
        type: 'button', class: 'tarea', style: { textAlign: 'left', width: '100%', cursor: 'pointer' },
        on: { click: () => elegir(x) },
      }, el('div', { class: 'col', style: { gap: '2px' } },
        el('b', {}, x.nombre),
        el('span', { class: 'peq' }, [x.tipo === 'cliente' ? 'Cliente CRM' : (x.en_top ? 'Prospecto · lista objetivo' : 'Prospecto'),
          x.ciudad, subsegCorto(x.subsegmento)].filter(Boolean).join(' · '))))));
    }, 350);
    buscar.addEventListener('input', buscarAhora);
    montar(cuerpo,
      el('label', { for: 'buscar-empresa' }, '¿Con qué empresa fue?', buscar),
      lista,
      el('details', {}, el('summary', { class: 'sec', style: { cursor: 'pointer', minHeight: '44px', display: 'flex', alignItems: 'center' } }, 'Nueva empresa'), nueva));
    buscar.focus();
  }

  function formularioNueva() {
    const nombre = el('input', { id: 'nueva-nombre', required: true });
    const ciudad = el('input', { id: 'nueva-ciudad' });
    const sub = el('select', { id: 'nueva-sub' }, el('option', { value: '' }, 'Elige…'),
      subs.map((s) => el('option', { value: s.subsegmento }, s.corto)));
    const msg = el('div');
    return el('div', { class: 'col', style: { paddingTop: '8px' } },
      el('label', { for: 'nueva-nombre' }, 'Nombre', nombre),
      el('div', { class: 'rejilla-2' }, el('label', { for: 'nueva-ciudad' }, 'Ciudad', ciudad), el('label', { for: 'nueva-sub' }, 'Subsegmento', sub)),
      msg,
      el('button', { type: 'button', class: 'btn', on: { click: () => {
        if (!nombre.value.trim() || !sub.value) { montar(msg, mensajeError('Escribe el nombre y elige el subsegmento.')); return; }
        estado.empresa = { tipo: 'nueva', nombre: nombre.value.trim(), ciudad: ciudad.value.trim(), subsegmento: sub.value };
        estado.ctx = { es_cliente: false, subsegmento: sub.value, unidades: null, ultimo: null, expediente: null, nombre: nombre.value.trim() };
        pintarFormulario();
      } } }, 'Usar esta empresa'));
  }

  async function elegir(x) {
    montar(cuerpo, cargando());
    const { data, error } = await sb.rpc('contexto_interaccion', { p_id_crm: x.id_crm || null, p_prospecto: x.prospecto_id || null });
    if (error) { montar(cuerpo, mensajeError(textoError(error))); return; }
    estado.empresa = { tipo: x.tipo, id_crm: data.id_crm, prospecto_id: data.prospecto_id, nombre: data.nombre };
    estado.ctx = data;
    pintarFormulario();
  }

  // ---------------- paso 2: formulario
  function pintarFormulario() {
    const ctx = estado.ctx;
    const ult = ctx.ultimo || {};
    const tipoBtns = TIPOS.map(([v, t]) => el('button', {
      type: 'button', class: 'seg', 'aria-pressed': String(estado.tipo === v), dataset: { v },
      on: { click: (ev) => { estado.tipo = v; tipoBtns.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.v === v))); } },
    }, t));
    const resultado = el('select', { id: 'resultado' }, RESULTADOS.map(([v, t]) => el('option', { value: v }, t)));
    const cNombre = el('input', { id: 'c-nombre', 'aria-label': 'Nombre', placeholder: 'Nombre', value: ult.contacto_nombre || '', autocomplete: 'off' });
    const cPuesto = el('input', { id: 'c-puesto', 'aria-label': 'Puesto', placeholder: 'Puesto', value: ult.contacto_puesto || '', autocomplete: 'off' });
    const cMedio = el('input', { id: 'c-medio', 'aria-label': 'Celular o correo', placeholder: 'Celular o correo', value: ult.contacto_medio || '', autocomplete: 'off' });
    const faltanUnid = ctx.unidades === null || ctx.unidades === undefined;
    const faltanSub = !ctx.subsegmento;
    const unidades = el('input', { id: 'unidades', type: 'number', inputmode: 'numeric', min: 0 });
    const sub = el('select', { id: 'subsegmento' }, el('option', { value: '' }, 'Elige…'),
      subs.map((s) => el('option', { value: s.subsegmento, selected: s.subsegmento === ctx.subsegmento }, s.corto)));
    const sigPaso = el('input', { id: 'sig-paso', placeholder: 'Ej. Presentación con H. Real' });
    const sigFecha = el('input', { id: 'sig-fecha', type: 'date', min: hoyISO() });
    const nota = el('input', { id: 'nota' });
    const pasar = el('input', { id: 'pasar', type: 'checkbox' });
    const textoPasar = el('span', {}, el('b', {}, 'Ya tengo interlocutor: pasar a Héctor Real'), el('br'),
      'Cuenta como primer contacto, tu meta principal. La cuenta sigue siendo tuya.');
    const casilla = el('label', { class: 'casilla', for: 'pasar' }, pasar, textoPasar);
    const msg = el('div', { 'aria-live': 'assertive' });
    const expAbierto = ctx.expediente && ctx.expediente.estado !== 'perdido';

    function subActual() { return sub.value || ctx.subsegmento || estado.empresa.subsegmento || ''; }
    function revisarD15() {
      const s = subActual();
      const bloqueado = !ctx.es_cliente && NO_META.includes(s);
      if (expAbierto) {
        pasar.disabled = true; pasar.checked = false; casilla.classList.add('deshabilitada');
        montar(textoPasar, el('b', {}, 'Ya está con Héctor Real'), el('br'), 'El expediente ya existe; esta interacción queda en su historial.');
      } else if (bloqueado) {
        pasar.disabled = true; pasar.checked = false; casilla.classList.add('deshabilitada');
        montar(textoPasar, el('b', {}, 'No cuenta para la meta: canalízalo a la sucursal'));
      } else {
        pasar.disabled = false; casilla.classList.remove('deshabilitada');
        montar(textoPasar, el('b', {}, 'Ya tengo interlocutor: pasar a Héctor Real'), el('br'),
          'Cuenta como primer contacto, tu meta principal. La cuenta sigue siendo tuya.');
      }
    }
    sub.addEventListener('change', revisarD15);

    const guardar = el('button', { class: 'btn btn-primario btn-bloque', type: 'button', on: { click: enviar } }, 'Guardar');
    montar(pie, msg, guardar);
    montar(cuerpo,
      el('div', { class: 'tarjeta movil-t', style: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' } },
        el('div', {}, el('div', { style: { fontWeight: 700, fontSize: '15px' } }, estado.empresa.nombre),
          el('div', { class: 'peq' }, [ctx.es_cliente ? 'Cliente CRM' : (ctx.en_top ? 'Prospecto · lista objetivo' : 'Prospecto'), ctx.ciudad].filter(Boolean).join(' · '))),
        el('button', { type: 'button', class: 'enlace-btn', style: { minHeight: '44px' }, on: { click: () => { estado.empresa = null; pintarBuscador(); } } }, 'Cambiar')),
      // D-33: puede registrar con una empresa de otra zona; la cuenta sigue siendo del EDN de esa zona (D-13).
      ctx.otra_zona ? el('div', { class: 'aviso ambar', role: 'note' },
        `Esta empresa es de la zona ${ctx.zona}`, ctx.edn ? ` · la cuenta es de ${ctx.edn}` : '', '.') : null,
      el('div', { class: 'aviso' }, el('b', {}, 'Objetivo de hoy: '), pre.objetivo || OBJETIVO_BASE),
      el('div', { class: 'col', style: { gap: '6px' } }, el('div', { class: 'sec', id: 'tipo-et' }, 'Tipo'),
        el('div', { class: 'segmentado', role: 'group', 'aria-labelledby': 'tipo-et' }, tipoBtns)),
      el('label', { for: 'resultado' }, '¿Cómo te fue?', resultado),
      el('div', { class: 'col', style: { gap: '8px' } }, el('div', { class: 'sec' }, 'Con quién hablaste'), cNombre,
        el('div', { class: 'rejilla-2' }, cPuesto, cMedio)),
      (faltanUnid || faltanSub) ? el('div', { class: 'col', style: { gap: '8px' } },
        el('div', { class: 'sec' }, 'Datos básicos ', el('span', { class: 'peq' }, '· solo si faltan')),
        el('div', { class: 'rejilla-2' },
          faltanUnid ? el('label', { for: 'unidades' }, 'Unidades', unidades) : null,
          faltanSub ? el('label', { for: 'subsegmento' }, 'Subsegmento', sub) : null)) : null,
      el('div', { class: 'rejilla-2' }, el('label', { for: 'sig-paso' }, 'Siguiente paso', sigPaso), el('label', { for: 'sig-fecha' }, '¿Cuándo?', sigFecha)),
      el('label', { for: 'nota' }, 'Nota (opcional)', nota),
      casilla);
    revisarD15();

    async function enviar() {
      montar(msg);
      const pasarHR = pasar.checked && !pasar.disabled;
      if (pasarHR) {
        const faltan = [];
        if (!cNombre.value.trim()) faltan.push('nombre');
        if (!cPuesto.value.trim()) faltan.push('puesto');
        if (!cMedio.value.trim()) faltan.push('celular o correo');
        if (faltanUnid && !unidades.value) faltan.push('unidades');
        if (!subActual()) faltan.push('subsegmento');
        if (faltan.length) { montar(msg, mensajeError(`Para pasar a Héctor Real faltan: ${faltan.join(', ')}.`)); return; }
      }
      const p = {
        tipo: estado.tipo, resultado: resultado.value, contacto_nombre: cNombre.value, contacto_puesto: cPuesto.value,
        contacto_medio: cMedio.value, siguiente_paso: sigPaso.value, siguiente_fecha: sigFecha.value || null, nota: nota.value,
        unidades: faltanUnid ? unidades.value : null, subsegmento: faltanSub ? (sub.value || null) : null, pasar_a_hr: pasarHR,
      };
      if (estado.empresa.tipo === 'nueva') {
        p.nueva = { nombre: estado.empresa.nombre, ciudad: estado.empresa.ciudad, subsegmento: estado.empresa.subsegmento };
        p.subsegmento = estado.empresa.subsegmento;
      } else if (estado.empresa.id_crm) p.id_crm = estado.empresa.id_crm;
      else p.prospecto_id = estado.empresa.prospecto_id;
      guardar.disabled = true; guardar.textContent = 'Guardando…';
      const { data, error } = await sb.rpc('registrar_interaccion', { p });
      if (error) {
        montar(msg, mensajeError(textoError(error)));
        guardar.disabled = false; guardar.textContent = 'Guardar';
        return;
      }
      montar(cuerpo, mensajeExito(data.primer_contacto
        ? 'Listo: primer contacto registrado. Héctor Real ya lo tiene en su lista.'
        : 'Interacción registrada.'),
        el('a', { class: 'btn btn-bloque', href: '#/tablero' }, 'Volver al inicio'),
        el('button', { type: 'button', class: 'btn btn-bloque', on: { click: () => { estado.empresa = null; pintarBuscador(); } } }, 'Registrar otra'));
      montar(pie);
    }
  }
}
