// "Pregúntale al negocio" (C05-E5, D-88 a D-93). La función `preguntar` valida sesión, lista blanca y límite; aquí solo se pinta.
import { sb } from '../supabase.js';
import { el, montar, tabla, fecha, vacio, cargando, mensajeError, textoError } from '../ui.js';
import { graficaChat, valorFmt } from '../graficas.js';

const EJEMPLOS = ['¿Cómo vamos este mes contra el año pasado?', '¿Qué clientes importantes dejaron de comprar en los últimos 3 meses?',
  '¿Al ritmo actual, cómo cerramos el mes en llanta de camión?'];

/** ¿Se muestra la pestaña? La base vuelve a validar en cada llamada. */
export async function tieneChat() {
  const { data, error } = await sb.rpc('chat_acceso');
  return !error && data === true;
}

/** Mensaje claro de una falla al llamar la función. */
async function errorDeFuncion(error) {
  try {
    const cuerpo = await error.context.json();
    if (cuerpo?.error) return cuerpo.error;
  } catch { /* no llegó a responder la función */ }
  if (!navigator.onLine) return 'Sin conexión. Revisa tu red e intenta de nuevo.';
  return 'El chat no respondió: puede ser tu conexión o que el servicio esté apagado. Intenta de nuevo; si sigue, avisa al administrador.';
}

const celdaTexto = (v, col) => valorFmt(v, col.formato);
// Al pegar en Excel, un texto que empieza así se volvería fórmula.
const sinFormula = (t, v) => (typeof v === 'string' ? t.replace(/\s+/g, ' ').replace(/^(?=[=+\-@])/, "'") : t);

function comoTexto(r) {
  const t = r.tabla;
  return [r.conclusion, r.cifras.map((c) => `${c.etiqueta}: ${valorFmt(c.valor, c.formato)}${c.nota ? ` (${c.nota})` : ''}`).join('\n'),
    t ? [t.titulo, t.columnas.map((c) => c.titulo).join('\t'), ...t.renglones.map((f) => f.map((v, i) => sinFormula(celdaTexto(v, t.columnas[i]), v)).join('\t'))].join('\n') : '',
    `Cómo lo calculé: ${r.como_lo_calcule}`, `Datos al ${fecha(r.datos_al, true)}`].filter(Boolean).join('\n\n');
}

async function descargar(t) {
  const XLSX = await import('../../vendor/xlsx-0.20.3.js');
  const hoja = XLSX.utils.aoa_to_sheet([t.columnas.map((c) => c.titulo), ...t.renglones]);
  const libro = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(libro, hoja, 'Respuesta');
  XLSX.writeFile(libro, `${t.titulo.normalize('NFD').replace(/[^\w ]+/g, '').trim().slice(0, 60) || 'respuesta'}.xlsx`);
}

function respuestaNodo(r, alSugerir) {
  const t = r.tabla;
  const aviso = el('span', { class: 'peq', role: 'status' });
  const der = (c) => c.formato !== 'texto';
  return el('article', { class: 'tarjeta chat-resp' },
    el('p', { class: 'chat-conclusion' }, r.conclusion),
    r.cifras.length ? el('div', { class: 'kpis' }, r.cifras.map((c) => el('div', { class: 'kpi' }, el('span', { class: 'kpi-et' }, c.etiqueta),
      el('span', { class: 'kpi-v' }, valorFmt(c.valor, c.formato)), c.nota ? el('span', { class: 'kpi-n' }, c.nota) : null))) : null,
    r.grafica ? graficaChat(r.grafica) : null,
    t ? el('section', { class: 'chat-tabla', 'aria-label': t.titulo }, el('div', { class: 'fila entre' }, el('b', {}, t.titulo),
      el('button', { type: 'button', class: 'btn btn-chico', on: { click: () => descargar(t).catch(() => montar(aviso, 'No se pudo crear el archivo.')) } }, 'Descargar a Excel')),
    el('div', { class: 'tabla-caja' }, tabla(t.columnas.map((c) => ({ titulo: c.titulo, der: der(c) })),
      t.renglones.map((f) => el('tr', {}, f.map((v, i) => el('td', { class: der(t.columnas[i]) ? 'der' : null }, celdaTexto(v, t.columnas[i])))))))) : null,
    el('details', {}, el('summary', {}, 'Cómo lo calculé'), el('p', { class: 'chat-como' }, r.como_lo_calcule)),
    el('div', { class: 'fila entre' }, el('span', { class: 'peq' }, `Datos al ${fecha(r.datos_al, true)}`),
      el('span', { class: 'fila' }, aviso, el('button', { type: 'button', class: 'btn btn-chico', on: { click: async () => {
        try { await navigator.clipboard.writeText(comoTexto(r)); montar(aviso, 'Copiada'); } catch { montar(aviso, 'No se pudo copiar'); }
      } } }, 'Copiar respuesta'))),
    r.sugerencias.length ? el('div', { class: 'chat-sug', role: 'group', 'aria-label': 'Preguntas sugeridas' },
      r.sugerencias.map((s) => el('button', { type: 'button', class: 'btn btn-chico', on: { click: () => alSugerir(s) } }, s))) : null);
}

export async function render(cont) {
  let actual = null, ocupado = false;
  const historial = el('div', { class: 'chat-lista' });
  const lateral = el('aside', { class: 'chat-lateral', id: 'chat-historial', 'aria-label': 'Conversaciones' });
  const hilo = el('div', { class: 'chat-hilo', id: 'chat-hilo', 'aria-live': 'polite' });
  const caja = el('textarea', { id: 'chat-pregunta', rows: 2, maxlength: 2000, placeholder: 'Escribe tu pregunta…' });
  const enviar = el('button', { type: 'submit', class: 'btn btn-primario' }, 'Preguntar');
  const abrir = el('button', { type: 'button', class: 'btn btn-chico chat-abrir', 'aria-expanded': 'false', 'aria-controls': 'chat-historial', on: { click: () => mostrarLateral(!lateral.classList.contains('abierto')) } }, 'Conversaciones');

  function mostrarLateral(v) { lateral.classList.toggle('abierto', v); abrir.setAttribute('aria-expanded', String(v)); }
  const burbuja = (t) => el('div', { class: 'chat-preg' }, t);
  const bienvenida = () => el('div', { class: 'tarjeta gris' }, el('p', {}, 'Pregunta sobre ventas, margen, clientes, marcas, sucursales o el Plan de Choque. Cada respuesta dice cómo se calculó.'),
    el('div', { class: 'chat-sug' }, EJEMPLOS.map((s) => el('button', { type: 'button', class: 'btn btn-chico', on: { click: () => preguntar(s) } }, s))));

  async function pintarLista() {
    const { data, error } = await sb.rpc('chat_lista');
    if (error) { montar(historial, mensajeError(textoError(error))); return; }
    montar(historial, data.length ? data.map((c) => el('div', { class: 'chat-item' },
      el('button', { type: 'button', class: 'chat-conv', 'aria-current': c.id === actual ? 'true' : null, on: { click: () => abrirConv(c.id) } }, c.titulo, el('span', { class: 'peq' }, fecha(c.actualizada))),
      el('button', { type: 'button', class: 'enlace-btn', 'aria-label': `Renombrar ${c.titulo}`, on: { click: (e) => renombrar(c, e.currentTarget.parentNode) } }, 'Renombrar')))
      : vacio('Aún no tienes conversaciones.'));
  }

  function renombrar(c, fila) {
    const campo = el('input', { 'aria-label': 'Nombre de la conversación', value: c.titulo, maxlength: 120 });
    const msg = el('div');
    const f = el('form', { class: 'chat-renombrar', on: { submit: async (e) => {
      e.preventDefault();
      const { error } = await sb.rpc('chat_renombrar', { p_id: c.id, p_titulo: campo.value });
      if (error) montar(msg, mensajeError(textoError(error))); else pintarLista();
    } } }, campo, el('div', { class: 'fila' }, el('button', { type: 'submit', class: 'btn btn-chico' }, 'Guardar'),
      el('button', { type: 'button', class: 'btn btn-chico', on: { click: pintarLista } }, 'Cancelar')), msg);
    montar(fila, f);
    campo.focus();
  }

  async function abrirConv(id) {
    if (ocupado) return;
    actual = id;
    mostrarLateral(false);
    pintarLista();
    if (!id) { montar(hilo, bienvenida()); caja.focus(); return; }
    montar(hilo, cargando());
    const { data, error } = await sb.rpc('chat_leer', { p_id: id });
    if (actual !== id) return;
    montar(hilo, error ? mensajeError(textoError(error)) : data.map((m) => (m.rol === 'usuario' ? burbuja(m.contenido.texto) : respuestaNodo(m.contenido, preguntar))));
    hilo.lastElementChild?.scrollIntoView({ block: 'start' });
  }

  async function preguntar(texto) {
    const q = texto.trim();
    if (!q || ocupado) return;
    ocupado = true;
    enviar.disabled = true;
    if (!actual) montar(hilo);
    const espera = cargando('Consultando…');
    const mia = burbuja(q);
    hilo.append(mia, espera);
    mia.scrollIntoView({ block: 'start' });
    const { data, error } = await sb.functions.invoke('preguntar', { body: { pregunta: q, conversacion_id: actual } });
    if (error) {
      espera.replaceWith(mensajeError(await errorDeFuncion(error)));
      if (!caja.value) caja.value = q;  // para reintentar sin volver a escribir
    } else {
      actual = data.conversacion_id;
      espera.replaceWith(respuestaNodo(data.respuesta, preguntar));
      pintarLista();
    }
    ocupado = false;
    enviar.disabled = false;
  }

  const forma = el('form', { class: 'chat-forma', on: { submit: (e) => { e.preventDefault(); const q = caja.value; if (!q.trim() || ocupado) return; caja.value = ''; preguntar(q); } } },
    el('label', { for: 'chat-pregunta' }, 'Tu pregunta', caja), enviar);
  caja.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); forma.requestSubmit(); } });

  if (!(await tieneChat())) { montar(cont, vacio('No tienes acceso a esta sección.')); return; }
  montar(lateral, el('button', { type: 'button', class: 'btn btn-bloque', on: { click: () => abrirConv(null) } }, 'Nueva conversación'), historial);
  montar(cont,
    el('div', { class: 'encabezado' }, el('div', {}, el('h1', {}, 'Pregúntale al negocio'),
      el('div', { class: 'sub' }, 'Respuestas con los datos cargados en el CRM. Revisa "Cómo lo calculé" antes de decidir.')), abrir),
    el('div', { class: 'chat' }, lateral, el('div', { class: 'chat-principal' }, hilo, forma)));
  montar(hilo, bienvenida());
  await pintarLista();
}
