// Edge Function `preguntar` (C05-E5, D-88 a D-96): la página manda {pregunta, conversacion_id}; responde {conversacion_id, respuesta}.
// Lo que cambia seguido (instrucciones, glosario, modelo, límites) vive en la base, no aquí. La despliega el Orquestador.
// Sin anotaciones de tipo a propósito: así tests/e2e/test_c05_preguntar.py corre este mismo archivo en el navegador, sin Deno.
import Anthropic from 'npm:@anthropic-ai/sdk@1.25.0';
import { createClient } from 'npm:@supabase/supabase-js@2.120.1';

const REF_DEV = 'pjitaqtizaoajezcagwy';
const ORIGEN_PROD = 'https://hsilvarubio.github.io';
const ORIGENES_DEV = ['http://localhost:8080', 'http://127.0.0.1:8080'];
const TOTAL_MS = 60_000;          // D-92: tiempo máximo por pregunta
const ULTIMA_CONSULTA_MS = 38_000; // después de esto ya no se consulta: se responde con lo que haya
const MAX_CARACTERES = 60_000;    // tope de cada resultado que lee el modelo

const FORMATOS = ['dinero', 'entero', 'decimal', 'porcentaje', 'texto'];
const objeto = (properties) => ({ type: 'object', properties, required: Object.keys(properties), additionalProperties: false });
const lista = (items) => ({ type: 'array', items });
const texto = { type: 'string' };
const oNulo = (esquema) => ({ anyOf: [esquema, { type: 'null' }] });

const HERRAMIENTAS = [
  {
    name: 'consultar',
    description: 'Ejecuta UNA consulta SELECT o WITH de PostgreSQL sobre las vistas descritas y devuelve columnas y renglones. '
      + 'Solo lectura, máximo 15 segundos y 2,000 renglones: agrega y filtra en SQL. Sin punto y coma ni comentarios. Da un alias distinto a cada columna.',
    strict: true,
    input_schema: objeto({ sql: { type: 'string', description: 'La consulta SQL completa' } }),
  },
  {
    name: 'responder',
    description: 'Entrega la respuesta final a la persona. Es la única forma de contestar; se llama una vez, sola, cuando ya tienes las cifras.',
    strict: true,
    input_schema: objeto({
      conclusion: { type: 'string', description: 'La respuesta en 1 a 3 frases' },
      cifras: lista(objeto({ etiqueta: texto, valor: { type: 'number', description: 'Valor completo; los porcentajes de 0 a 100' }, formato: { type: 'string', enum: FORMATOS.slice(0, 4) }, nota: { type: 'string', description: 'Contexto breve o cadena vacía' } })),
      tabla: oNulo(objeto({
        titulo: texto,
        columnas: lista(objeto({ titulo: texto, formato: { type: 'string', enum: FORMATOS } })),
        renglones: { type: 'array', description: 'Un arreglo por renglón, con tantas celdas como columnas', items: lista({ type: ['string', 'number', 'null'] }) },
      })),
      grafica: oNulo(objeto({
        tipo: { type: 'string', enum: ['barras', 'linea', 'cascada'] }, titulo: texto, formato: { type: 'string', enum: FORMATOS.slice(0, 4) },
        etiquetas: lista(texto),
        series: { type: 'array', description: 'Cada serie trae un valor por etiqueta. Cascada: una sola serie; el primer valor es el inicio, el último el final y los de en medio son los cambios', items: objeto({ nombre: texto, valores: lista({ type: ['number', 'null'] }) }) },
      })),
      como_lo_calcule: { type: 'string', description: 'Periodo, filtros y definición, en lenguaje de negocio' },
      sin_datos: { type: 'boolean', description: 'true si lo que pidieron no está cargado' },
      sugerencias: { type: 'array', description: '2 o 3 preguntas para seguir', items: texto },
    }),
  },
];

/** Error con un mensaje que sí puede ver la persona. */
class Aviso extends Error {
  constructor(codigo, mensaje, detalle) { super(mensaje); this.codigo = codigo; this.detalle = detalle || mensaje; }
}

const env = (k) => Deno.env.get(k) || '';

function llaveServicio() {
  try { const k = JSON.parse(env('SUPABASE_SECRET_KEYS')).default; if (k) return k; } catch { /* proyecto con la llave anterior */ }
  return env('SUPABASE_SERVICE_ROLE_KEY');
}

function cabeceras(origen) {
  const permitidos = env('SUPABASE_URL').includes(REF_DEV) ? ORIGENES_DEV : [ORIGEN_PROD];
  const h = { 'Content-Type': 'application/json; charset=utf-8', Vary: 'Origin' };
  if (permitidos.includes(origen)) {
    h['Access-Control-Allow-Origin'] = origen;
    h['Access-Control-Allow-Headers'] = 'authorization, apikey, content-type, x-client-info';
    h['Access-Control-Allow-Methods'] = 'POST, OPTIONS';
  }
  return h;
}

/** Revisa lo que el esquema no puede: que tabla y gráfica cuadren. Devuelve el problema o null. */
function problema(r) {
  if (!r || typeof r.conclusion !== 'string' || !r.conclusion.trim()) return 'Falta conclusion.';
  if (typeof r.como_lo_calcule !== 'string' || !r.como_lo_calcule.trim()) return 'Falta como_lo_calcule.';
  if (!Array.isArray(r.cifras) || !Array.isArray(r.sugerencias)) return 'cifras y sugerencias deben ser listas.';
  if (r.tabla && r.tabla.renglones.some((x) => x.length !== r.tabla.columnas.length)) return `Cada renglón de la tabla debe tener ${r.tabla.columnas.length} celdas, una por columna.`;
  const g = r.grafica;
  if (g && (!g.etiquetas.length || !g.series.length || g.series.some((s) => s.valores.length !== g.etiquetas.length))) return 'Cada serie de la gráfica debe tener un valor por etiqueta.';
  if (g && g.tipo === 'cascada' && (g.series.length !== 1 || g.etiquetas.length < 3)) return 'La cascada lleva una sola serie: inicio, cambios y final.';
  return null;
}

/** Parte fija del prompt: idéntica entre preguntas para que la caché sirva. Lo que cambia (fechas, historial) va en los mensajes. */
function sistema(c) {
  const vistas = c.vistas.map((v) => `- ${v.vista}(${v.columnas})`).join('\n');
  const glosario = c.glosario.map((g) => `- ${g.termino}: ${g.definicion} Cálculo: ${g.como_se_calcula}${g.columnas ? ` [${g.columnas}]` : ''}`).join('\n');
  return `${c.instrucciones}\n\n# Vistas disponibles (PostgreSQL, esquema analitica)\n${vistas}\n\n# Glosario\n${glosario}`;
}

function mensajesIniciales(c, pregunta) {
  const m = [];
  for (const t of c.historial) {
    const { bitacora: _b, ...respuesta } = t.respuesta || {};
    m.push({ role: 'user', content: t.pregunta });
    m.push({ role: 'assistant', content: `Respuesta entregada: ${JSON.stringify(respuesta)}\nConsultas usadas: ${JSON.stringify(t.consultas || [])}` });
  }
  m.push({ role: 'user', content: `Hoy es ${c.hoy}. La última fecha de venta cargada es ${c.datos_al}.\n\nPregunta: ${pregunta}` });
  return m;
}

/** Bucle de herramientas. Llena `reg` (consultas y tokens) sobre la marcha, para que la bitácora quede completa aunque falle. */
async function preguntarClaude(ia, bd, c, pregunta, reg, inicio) {
  const mensajes = mensajesIniciales(c, pregunta);
  const system = [{ type: 'text', text: sistema(c), cache_control: { type: 'ephemeral' } }];
  let avisos = 0;

  async function consultar(sql) {
    if (reg.consultas.length >= c.max_consultas) return { error: `Ya usaste las ${c.max_consultas} consultas permitidas. Llama a responder con lo que tienes y di qué faltó.` };
    if (Date.now() - inicio > ULTIMA_CONSULTA_MS) return { error: 'Se acabó el tiempo para consultar. Llama a responder con lo que tienes y di qué faltó.' };
    const q = { sql: String(sql || ''), renglones: null, truncado: false, ms: null, error: null };
    reg.consultas.push(q);
    const t = Date.now();
    const { data, error } = await bd.rpc('chat_consultar', { p_sql: q.sql }).abortSignal(AbortSignal.timeout(16_000));
    q.ms = Date.now() - t;
    if (error) {
      q.error = String(error.message || error).slice(0, 500);
      return { error: /abort|timeout|canceling/i.test(q.error) ? 'La consulta tardó más de 15 segundos. Agrega más, acota las fechas o divídela.' : q.error };
    }
    q.renglones = data.renglones.length;
    q.truncado = data.truncado;
    let filas = data.renglones;
    while (filas.length > 1 && JSON.stringify(filas).length > MAX_CARACTERES) { filas = filas.slice(0, Math.floor(filas.length / 2)); q.truncado = true; }
    if (JSON.stringify(filas).length > MAX_CARACTERES) return { error: (q.error = 'El resultado es demasiado grande. Pide menos columnas o menos texto.') };
    return { columnas: data.columnas, renglones: filas, truncado: q.truncado };
  }

  while (true) {
    const queda = TOTAL_MS - (Date.now() - inicio);
    if (queda < 1_000) throw new Aviso(504, 'La pregunta tardó más de 60 segundos. Hazla más concreta: un mes, una zona o una línea de negocio.');
    let r;
    try {
      r = await ia.messages.create({
        model: c.modelo, max_tokens: 16_000, system, tools: HERRAMIENTAS, messages: mensajes,
        cache_control: { type: 'ephemeral' }, output_config: { effort: c.esfuerzo || 'medium' },
      }, { signal: AbortSignal.timeout(queda), maxRetries: 1 });
    } catch (e) {
      if (Date.now() - inicio >= TOTAL_MS - 1_000) throw new Aviso(504, 'La pregunta tardó más de 60 segundos. Hazla más concreta: un mes, una zona o una línea de negocio.');
      throw e;
    }
    reg.entrada += r.usage.input_tokens || 0;
    reg.salida += r.usage.output_tokens || 0;
    reg.cacheEscritura += r.usage.cache_creation_input_tokens || 0;
    reg.cacheLectura += r.usage.cache_read_input_tokens || 0;

    if (r.stop_reason === 'refusal') throw new Aviso(422, 'El asistente no puede contestar esa pregunta. Intenta plantearla de otra forma.', 'refusal');
    if (r.stop_reason === 'tool_use') {
      mensajes.push({ role: 'assistant', content: r.content });
      const usos = r.content.filter((b) => b.type === 'tool_use');
      const final = usos.find((b) => b.name === 'responder');
      const vacia = final?.input.tabla?.renglones?.length === 0;
      const entrega = vacia ? { ...final.input, tabla: null } : final?.input;
      let falla = final ? problema(entrega) : null;
      if (final && !falla) {
        if (!vacia) return entrega;
        // Tabla sin renglones: se le pide una vez. La respuesta sin tabla queda de respaldo por si insiste, falla o se acaba el tiempo.
        const yaPedida = reg.respaldo;
        reg.respaldo = entrega;
        if (yaPedida || Date.now() - inicio > ULTIMA_CONSULTA_MS) throw new Aviso(502, FALLA, 'tabla sin renglones');
        falla = 'La tabla llegó sin renglones. Vuelve a llamar a responder con todos sus renglones, o con tabla en null.';
      }
      if (falla && ++avisos > 2) throw new Aviso(502, 'El asistente no logró armar la respuesta. Vuelve a intentarlo.', `respuesta inválida: ${falla}`);
      const content = await Promise.all(usos.map(async (b) => {
        const res = b.name === 'consultar' ? await consultar(b.input.sql)
          : { error: b === final ? falla : 'Llama a responder una sola vez.' };
        return { type: 'tool_result', tool_use_id: b.id, content: JSON.stringify(res), ...(res.error ? { is_error: true } : {}) };
      }));
      mensajes.push({ role: 'user', content });
      continue;
    }
    // Contestó con texto suelto: se le pide el formato (no se puede forzar la herramienta en este modelo).
    if (r.stop_reason === 'end_turn' && ++avisos <= 2) {
      if (r.content.length) mensajes.push({ role: 'assistant', content: r.content });
      mensajes.push({ role: 'user', content: 'Entrega esa respuesta llamando a la herramienta responder.' });
      continue;
    }
    throw new Aviso(502, 'El asistente no logró armar la respuesta. Vuelve a intentarlo.', `stop_reason ${r.stop_reason}`);
  }
}

const FALLA = 'Falló el servidor del chat. Intenta de nuevo; si sigue, avisa al administrador.';

/** Traduce fallas del servicio de IA a algo útil. El detalle técnico va solo a la bitácora, sin encabezados ni llaves. */
function aAviso(e) {
  if (e instanceof Aviso) return e;
  const det = `${e?.name || 'Error'} ${e?.status || ''}`.trim();
  if (e instanceof Anthropic.AuthenticationError || e instanceof Anthropic.PermissionDeniedError) return new Aviso(502, 'La llave del chat no es válida o no tiene permiso. Avisa al administrador.', det);
  if (e instanceof Anthropic.RateLimitError) return new Aviso(503, 'El servicio de IA está saturado o llegó a su tope de gasto. Intenta en unos minutos; si sigue, avisa al administrador.', det);
  if (e instanceof Anthropic.BadRequestError || e instanceof Anthropic.NotFoundError) return new Aviso(502, 'El servicio de IA rechazó la solicitud: puede ser el saldo o el modelo configurado. Avisa al administrador.', det);
  if (e instanceof Anthropic.APIError) return new Aviso(503, 'El servicio de IA no está disponible en este momento. Intenta en unos minutos.', det);
  return new Aviso(500, FALLA, det);
}

export async function atender(req) {
  const h = cabeceras(req.headers.get('Origin') || '');
  const responder = (codigo, cuerpo) => new Response(JSON.stringify(cuerpo), { status: codigo, headers: h });
  if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: h });
  if (req.method !== 'POST') return responder(405, { error: 'Método no permitido.' });

  const inicio = Date.now();
  let bd, ctx = null;
  const reg = { consultas: [], entrada: 0, salida: 0, cacheEscritura: 0, cacheLectura: 0, respaldo: null };
  const cerrar = (extra) => {
    let p = {};
    try { p = JSON.parse(ctx.precios); } catch { /* sin precios: el costo queda en 0 */ }
    const costo = (reg.entrada * (p.entrada || 0) + reg.salida * (p.salida || 0) + reg.cacheEscritura * (p.cache_escritura || 0) + reg.cacheLectura * (p.cache_lectura || 0)) / 1e6;
    return bd.rpc('chat_terminar', { p_bitacora: ctx.bitacora, p: {
      consultas: reg.consultas, modelo: ctx.modelo, tokens_entrada: reg.entrada, tokens_salida: reg.salida,
      tokens_cache_escritura: reg.cacheEscritura, tokens_cache_lectura: reg.cacheLectura, costo_usd: costo, duracion_ms: Date.now() - inicio, ...extra } });
  };

  try {
    // 1. Quién es: el token se valida contra Auth; nunca se confía en lo que diga el cuerpo.
    const token = (req.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
    if (!token) throw new Aviso(401, 'Tu sesión expiró. Vuelve a entrar.');
    bd = createClient(env('SUPABASE_URL'), llaveServicio(), { auth: { persistSession: false, autoRefreshToken: false } });
    const { data: u, error: eu } = await bd.auth.getUser(token);
    if (eu || !u?.user?.id) throw new Aviso(401, 'Tu sesión expiró. Vuelve a entrar.');

    // 2. Lista blanca, interruptor, límite diario y contexto.
    const cuerpo = await req.json().catch(() => ({}));
    const pregunta = typeof cuerpo?.pregunta === 'string' ? cuerpo.pregunta.trim() : '';
    const conv = typeof cuerpo?.conversacion_id === 'string' && /^[0-9a-f-]{36}$/i.test(cuerpo.conversacion_id) ? cuerpo.conversacion_id : null;
    const { data: c, error: ec } = await bd.rpc('chat_iniciar', { p_perfil: u.user.id, p_conversacion: conv, p_pregunta: pregunta });
    if (ec) throw new Aviso(500, FALLA, 'chat_iniciar');
    if (c.codigo !== 200) throw new Aviso(c.codigo, c.mensaje);
    ctx = c;

    // 3. Claude con herramientas.
    if (!env('ANTHROPIC_API_KEY')) throw new Aviso(503, 'Falta configurar la llave del chat. Avisa al administrador.');
    const ia = new Anthropic({ apiKey: env('ANTHROPIC_API_KEY') });
    const r = await preguntarClaude(ia, bd, ctx, pregunta, reg, inicio).catch((e) => {
      if (!reg.respaldo) throw e;
      console.warn('preguntar', 'se entregó sin tabla', aAviso(e).detalle);  // sin pregunta ni cifras
      return reg.respaldo;
    });
    const respuesta = { ...r, sugerencias: r.sugerencias.slice(0, 3), datos_al: ctx.datos_al };  // la fecha la pone el servidor

    // 4. Guardar.
    const { data: conversacion, error: et } = await cerrar({ respuesta });
    if (et) throw new Aviso(500, FALLA, 'chat_terminar');
    return responder(200, { conversacion_id: conversacion, respuesta });
  } catch (e) {
    const a = aAviso(e);
    if (ctx) { try { await cerrar({ error: a.detalle }); } catch { /* la bitácora queda en_curso */ } }
    if (a.codigo >= 500) console.error('preguntar', a.codigo, a.detalle);  // sin pregunta, token ni llaves
    return responder(a.codigo, { error: a.message });
  }
}

Deno.serve(atender);
