// Registrar interacción (C01-E5, mockup Visita.dc.html). Celular primero, una sola página (D-17).
import { sb } from '../supabase.js';
import { el, montar, mensajeError, mensajeExito, textoError, debounce, subsegCorto, hoyISO, cargando } from '../ui.js';

const TIPOS = [['presencial', 'Presencial'], ['whatsapp', 'WhatsApp'], ['llamada', 'Llamada'], ['reunion_linea', 'Reunión en línea']];
// D-52: solo tres resultados.
const RESULTADOS = [
  ['con_interlocutor_interesado', 'Interesado'],
  ['pide_propuesta', 'Pide propuesta'],
  ['sin_interes_por_ahora', 'Sin interés por ahora'],
];
// D-56: tipo de visita del formato de Comercial.
const TIPOS_VISITA = ['Prospecto', 'Seg. Prospecto', 'Plan Mirage', 'Recuperación > Macro y Gde', 'Apoyo Recuperación Contacto', 'Regionales'];
// D-52: siguiente paso de catálogo.
const PASOS = ['Enviar propuesta', 'Presentación con Héctor Real', 'Apoyo de cierre con Héctor Real', 'Llamada tripartita'];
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

// Cierra con punto sin duplicarlo ("Ilse R.").
const conPunto = (t) => (t.endsWith('.') ? t : `${t}.`);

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
        estado.ctx = { es_cliente: false, subsegmento: sub.value, unidades: null, ultimo: null, expediente: null, nombre: nombre.value.trim(), contactos: [] };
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

  // ---------------- paso 2: formulario (v2, D-52/D-53/D-54/D-56)
  function pintarFormulario() {
    const ctx = estado.ctx;
    const contactos = ctx.contactos || [];
    const tipoBtns = TIPOS.map(([v, t]) => el('button', {
      type: 'button', class: 'seg', 'aria-pressed': String(estado.tipo === v), dataset: { v },
      on: { click: () => { estado.tipo = v; tipoBtns.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.v === v))); } },
    }, t));
    const tipoVisita = el('select', { id: 'tipo-visita' }, el('option', { value: '' }, 'Elige…'), TIPOS_VISITA.map((t) => el('option', { value: t }, t)));
    const resultado = el('select', { id: 'resultado' }, RESULTADOS.map(([v, t]) => el('option', { value: v }, t)));
    const cNombre = el('input', { id: 'c-nombre', placeholder: 'Nombre', autocomplete: 'off' });
    const cPuesto = el('input', { id: 'c-puesto', placeholder: 'Puesto', autocomplete: 'off' });
    const cMedio = el('input', { id: 'c-medio', placeholder: 'Celular o correo', autocomplete: 'off' });
    const nuevoCont = el('div', { class: 'col', style: { gap: '8px' } },
      el('label', { for: 'c-nombre' }, 'Nombre', cNombre),
      el('div', { class: 'rejilla-2' }, el('label', { for: 'c-puesto' }, 'Puesto', cPuesto), el('label', { for: 'c-medio' }, 'Celular o correo', cMedio)));
    const elegir = el('select', { id: 'c-elegir' },
      contactos.length ? el('option', { value: '' }, 'Elige un contacto guardado…') : null,
      contactos.map((c, i) => el('option', { value: String(i) }, [c.nombre, c.puesto].filter(Boolean).join(' · '))),
      el('option', { value: 'nuevo' }, 'Nuevo contacto'));
    if (!contactos.length) elegir.value = 'nuevo';
    function alElegir() {
      const v = elegir.value;
      if (v === 'nuevo') {
        nuevoCont.hidden = false;
        cNombre.value = ''; cPuesto.value = ''; cMedio.value = '';
      } else if (v === '') {
        nuevoCont.hidden = true;
      } else {
        const c = contactos[Number(v)];
        cNombre.value = c.nombre || ''; cPuesto.value = c.puesto || ''; cMedio.value = c.medio || '';
        nuevoCont.hidden = false;  // visible para completar el puesto si falta
      }
    }
    elegir.addEventListener('change', alElegir);
    alElegir();

    const faltanUnid = ctx.unidades === null || ctx.unidades === undefined;
    const faltanSub = !ctx.subsegmento;
    const unidades = el('input', { id: 'unidades', type: 'number', inputmode: 'numeric', min: 0 });
    const sub = el('select', { id: 'subsegmento' }, el('option', { value: '' }, 'Elige…'),
      subs.map((x) => el('option', { value: x.subsegmento, selected: x.subsegmento === ctx.subsegmento }, x.corto)));
    const sigPaso = el('select', { id: 'sig-paso' }, el('option', { value: '' }, 'Sin siguiente paso'), PASOS.map((t) => el('option', { value: t }, t)));
    const sigFecha = el('input', { id: 'sig-fecha', type: 'date', min: hoyISO() });
    const trip = ctx.tripartita || {};
    const avisoTrip = el('div', { class: 'aviso', role: 'note', hidden: true },
      el('b', {}, 'Llamada tripartita: '),
      conPunto(`participan ${[trip.edn || 'el EDN', trip.comercial || 'Armando', trip.puente || 'Héctor Real', trip.ejecutiva || 'la ejecutiva de negociación'].join(', ')}`));
    sigPaso.addEventListener('change', () => { avisoTrip.hidden = sigPaso.value !== 'Llamada tripartita'; revisarExp(); });
    const acuerdos = el('textarea', { id: 'acuerdos', rows: 2 });
    const monto = el('input', { id: 'monto', type: 'number', inputmode: 'numeric', min: 0, placeholder: '$' });
    const nota = el('input', { id: 'nota' });
    const msg = el('div', { 'aria-live': 'assertive' });
    const expAbierto = ctx.expediente && ctx.expediente.estado !== 'perdido';
    const estadoExp = el('div', { class: 'aviso', role: 'status', id: 'estado-exp' });

    function subActual() { return sub.value || ctx.subsegmento || estado.empresa.subsegmento || ''; }
    // D-54: lo que falta para que el expediente se abra solo (la base vuelve a validar al guardar).
    function revisarExp() {
      if (expAbierto) { montar(estadoExp, el('b', {}, 'Ya está con Héctor Real. '), 'Esta interacción queda en el historial del expediente.'); return; }
      const s = subActual();
      if (s && NO_META.includes(s)) { montar(estadoExp, el('b', {}, 'No abre expediente: '), 'canalízalo a la sucursal (D-15).'); estadoExp.classList.add('ambar'); return; }
      estadoExp.classList.remove('ambar');
      const f = [];
      if (!cNombre.value.trim()) f.push('el nombre del contacto');
      if (!cPuesto.value.trim()) f.push('el puesto del contacto');
      if (faltanUnid && !unidades.value) f.push('las unidades');
      if (!s) f.push('el subsegmento');
      if (!sigPaso.value) f.push('el siguiente paso');
      montar(estadoExp, f.length ? [el('b', {}, 'Para abrir expediente falta: '), `${f.join(', ')}.`]
        : [el('b', {}, 'Se abrirá el expediente '), '(Prospecto Nuevo) al guardar. Cuenta como primer contacto; la cuenta sigue siendo tuya.']);
    }
    [cNombre, cPuesto, unidades].forEach((x) => x.addEventListener('input', revisarExp));
    [sub, elegir].forEach((x) => x.addEventListener('change', revisarExp));

    const guardar = el('button', { class: 'btn btn-primario btn-bloque', type: 'button', on: { click: enviar } }, 'Guardar');
    montar(pie, msg, guardar);
    montar(cuerpo,
      el('div', { class: 'tarjeta movil-t', style: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' } },
        el('div', {}, el('div', { style: { fontWeight: 700, fontSize: '15px' } }, estado.empresa.nombre),
          el('div', { class: 'peq' }, [ctx.es_cliente ? 'Cliente CRM' : (ctx.en_top ? 'Prospecto · lista objetivo' : 'Prospecto'), ctx.ciudad].filter(Boolean).join(' · '))),
        el('button', { type: 'button', class: 'enlace-btn', style: { minHeight: '44px' }, on: { click: () => { estado.empresa = null; pintarBuscador(); } } }, 'Cambiar')),
      ctx.otra_zona ? el('div', { class: 'aviso ambar', role: 'note' },
        `Esta empresa es de la zona ${ctx.zona}`, ctx.edn ? ` · la cuenta es de ${ctx.edn}` : '', '.') : null,
      el('div', { class: 'aviso' }, el('b', {}, 'Objetivo de hoy: '), pre.objetivo || OBJETIVO_BASE),
      el('div', { class: 'col', style: { gap: '6px' } }, el('div', { class: 'sec', id: 'tipo-et' }, 'Medio'),
        el('div', { class: 'segmentado', role: 'group', 'aria-labelledby': 'tipo-et' }, tipoBtns)),
      el('div', { class: 'rejilla-2' },
        el('label', { for: 'tipo-visita' }, 'Tipo de visita', tipoVisita),
        el('label', { for: 'resultado' }, '¿Cómo te fue?', resultado)),
      el('div', { class: 'col', style: { gap: '8px' } }, el('label', { for: 'c-elegir' }, 'Con quién hablaste', elegir), nuevoCont),
      (faltanUnid || faltanSub) ? el('div', { class: 'col', style: { gap: '8px' } },
        el('div', { class: 'sec' }, 'Datos básicos ', el('span', { class: 'peq' }, '· solo si faltan')),
        el('div', { class: 'rejilla-2' },
          faltanUnid ? el('label', { for: 'unidades' }, 'Unidades', unidades) : null,
          faltanSub ? el('label', { for: 'subsegmento' }, 'Subsegmento', sub) : null)) : null,
      el('div', { class: 'rejilla-2' }, el('label', { for: 'sig-paso' }, 'Siguiente paso', sigPaso), el('label', { for: 'sig-fecha' }, '¿Cuándo?', sigFecha)),
      avisoTrip,
      el('label', { for: 'acuerdos' }, 'Acuerdos / Compromisos', acuerdos),
      el('div', { class: 'rejilla-2' },
        el('label', { for: 'monto' }, 'Monto potencial de compra al mes ($) · opcional', monto),
        el('label', { for: 'nota' }, 'Nota (opcional)', nota)),
      estadoExp);
    revisarExp();

    async function enviar() {
      montar(msg);
      if (!tipoVisita.value) { montar(msg, mensajeError('Elige el tipo de visita.')); return; }
      if (elegir.value === '') { montar(msg, mensajeError('Elige con quién hablaste o captura un contacto nuevo.')); return; }
      if (sigPaso.value && !sigFecha.value) { montar(msg, mensajeError('Indica cuándo es el siguiente paso.')); return; }
      const p = {
        // Fecha local: el servidor usa UTC y después de las 18:00 (centro de México) ya sería el día siguiente.
        fecha: hoyISO(),
        tipo: estado.tipo, tipo_visita: tipoVisita.value, resultado: resultado.value,
        contacto_nombre: cNombre.value, contacto_puesto: cPuesto.value, contacto_medio: cMedio.value,
        siguiente_paso: sigPaso.value || null, siguiente_fecha: sigFecha.value || null, nota: nota.value,
        acuerdos: acuerdos.value, monto_potencial: monto.value || null,
        unidades: faltanUnid ? unidades.value : null, subsegmento: faltanSub ? (sub.value || null) : null,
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
      const avisos = [];
      if (data.primer_contacto) avisos.push(mensajeExito(data.reabierto
        ? 'Listo: el expediente se reabrió como Prospecto Nuevo. Héctor Real ya lo tiene en su lista.'
        : 'Listo: se abrió el expediente (Prospecto Nuevo). Héctor Real ya lo tiene en su lista.'));
      else avisos.push(mensajeExito('Interacción registrada.'));
      if (data.motivo_expediente) avisos.push(el('div', { class: 'aviso ambar' }, data.motivo_expediente));
      else if (data.faltan_expediente?.length) avisos.push(el('div', { class: 'aviso ambar', id: 'faltan-exp' }, el('b', {}, 'Aún no se abre expediente. Falta: '), `${data.faltan_expediente.join(', ')}.`));
      if (data.tripartita_id) avisos.push(el('div', { class: 'aviso' }, el('b', {}, 'Llamada tripartita agendada'), data.ejecutiva ? conPunto(` con ${data.ejecutiva}`) : '.'));
      montar(cuerpo, avisos,
        el('a', { class: 'btn btn-bloque', href: '#/tablero' }, 'Volver al inicio'),
        el('button', { type: 'button', class: 'btn btn-bloque', on: { click: () => { estado.empresa = null; pintarBuscador(); } } }, 'Registrar otra'));
      montar(pie);
    }
  }
}
