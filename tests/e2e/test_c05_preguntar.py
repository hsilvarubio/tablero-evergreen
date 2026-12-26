"""C05-E5: corre supabase/functions/preguntar/index.ts tal cual, en Chromium, con Claude y Supabase simulados.

No necesita base, red, Deno ni llaves: comprueba el bucle de herramientas, los límites (D-92), el acceso, CORS y que
nada secreto salga en respuestas ni en consola.
"""
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parents[2]
FUNCION = (RAIZ / "supabase" / "functions" / "preguntar" / "index.ts").read_text(encoding="utf-8")
BASE = "https://funcion.prueba"

ANTHROPIC = """
class APIError extends Error { constructor(s, m) { super(m); this.status = s; this.name = 'APIError'; } }
export default class Anthropic {
  constructor(o) { this.messages = { create: async (p, o2) => {
    globalThis.S.peticiones.push(structuredClone(p));
    const paso = globalThis.S.guion.length > 1 ? globalThis.S.guion.shift() : globalThis.S.guion[0];
    if (paso.lanza) throw new Anthropic[paso.lanza](paso.status, 'detalle con LLAVE-SECRETA');
    if (paso.reloj) globalThis.S.reloj += paso.reloj;
    return { stop_reason: 'tool_use', usage: { input_tokens: 1000, output_tokens: 100, cache_creation_input_tokens: 10, cache_read_input_tokens: 2000 }, ...paso };
  } }; }
}
for (const n of ['AuthenticationError', 'PermissionDeniedError', 'RateLimitError', 'BadRequestError', 'NotFoundError'])
  Anthropic[n] = class extends APIError { constructor(s, m) { super(s, m); this.name = n; } };
Anthropic.APIError = APIError;
"""
SUPABASE = """
export function createClient(url, llave) {
  globalThis.S.llave = llave;
  return {
    auth: { getUser: async (t) => (t === 'bueno' ? { data: { user: { id: 'u1' } } } : { data: {}, error: { message: 'mal' } }) },
    rpc: (n, a) => {
      globalThis.S.rpcs.push([n, a]);
      const r = n === 'chat_iniciar' ? { data: globalThis.S.contexto } : n === 'chat_terminar' ? { data: 'conv-1' } : globalThis.S.consulta(a);
      const p = Promise.resolve(r); p.abortSignal = () => p; return p;
    } };
}
"""
ARRANQUE = """
globalThis.S = { peticiones: [], rpcs: [], guion: [], reloj: 0,
  contexto: { codigo: 200, bitacora: 7, modelo: 'claude-sonnet-5-5', esfuerzo: 'medium', precios: '{"entrada":2,"salida":10,"cache_escritura":2.5,"cache_lectura":0.1}',
    max_consultas: 8, instrucciones: 'INSTR', hoy: '2026-12-24', datos_al: '2026-12-21', glosario: [{ termino: 'Venta', definicion: 'd', como_se_calcula: 'c', columnas: '' }],
    vistas: [{ vista: 'ventas', columnas: 'venta numeric' }], historial: [] },
  consulta: () => ({ data: { columnas: ['a'], renglones: [[1]], truncado: false, ms: 5 } }) };
const ahora = Date.now.bind(Date); Date.now = () => ahora() + globalThis.S.reloj;
globalThis.Deno = { env: { get: (k) => globalThis.ENV[k] }, serve: (f) => { globalThis.S.atender = f; } };
"""
ENV = {"SUPABASE_URL": "https://pjitaqtizaoajezcagwy.supabase.co", "SUPABASE_SERVICE_ROLE_KEY": "SERVICIO-SECRETO", "ANTHROPIC_API_KEY": "LLAVE-SECRETA"}

BUENA = {"conclusion": "Vendimos 10.", "cifras": [{"etiqueta": "Venta", "valor": 10, "formato": "dinero", "nota": ""}], "tabla": None, "grafica": None,
         "como_lo_calcule": "Suma.", "sin_datos": False, "sugerencias": ["a", "b", "c", "d"]}


def consulta(i=0, sql="select 1"):
    return {"type": "tool_use", "id": f"c{i}", "name": "consultar", "input": {"sql": sql}}


def respuesta(**kw):
    return {"type": "tool_use", "id": "r", "name": "responder", "input": {**BUENA, **kw}}


@pytest.fixture(scope="module")
def navegador():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def fn(navegador):
    """Devuelve llamar(guion, …) → (status, cuerpo, cabeceras, S, consola)."""
    pag = navegador.new_page()
    consola = []
    pag.on("console", lambda m: consola.append(m.text))
    js = FUNCION.replace("npm:@anthropic-ai/sdk@1.25.0", "/anthropic.js").replace("npm:@supabase/supabase-js@2.120.1", "/supabase.js")
    assert "npm:" not in js
    archivos = {"/": ("text/html", "<!doctype html>"), "/index.js": ("text/javascript", js),
                "/anthropic.js": ("text/javascript", ANTHROPIC), "/supabase.js": ("text/javascript", SUPABASE)}

    def servir(ruta):
        t, c = archivos.get(ruta.request.url.replace(BASE, "").split("?")[0], ("text/plain", ""))
        ruta.fulfill(content_type=t + "; charset=utf-8", body=c)
    pag.route("**/*", servir)
    pag.goto(BASE + "/")

    def llamar(guion=None, token="bueno", cuerpo=None, contexto=None, env=None, origen="http://localhost:8080", metodo="POST", falla_consulta=None):
        pag.evaluate("([a, e]) => { globalThis.ENV = e; (0, eval)(a); }", [ARRANQUE, {**ENV, **(env or {})}])
        pag.evaluate("""async ([g, c, f]) => { S.guion = g; Object.assign(S.contexto, c); if (f) S.consulta = () => ({ error: { message: f } });
                        await import('/index.js?' + Math.random()); }""", [guion or [], contexto or {}, falla_consulta])
        r = pag.evaluate("""async ([t, b, o, m]) => {
            // El navegador no deja fijar Origin en un Request: se pasa un objeto con la misma forma.
            const h = new Map([['Origin', o], ['Authorization', t ? 'Bearer ' + t : null]]);
            const r = await S.atender({ method: m, headers: { get: (k) => h.get(k) ?? null }, json: async () => b });
            const x = await r.text();
            return { status: r.status, cuerpo: x ? JSON.parse(x) : null, cab: Object.fromEntries(r.headers), S: { peticiones: S.peticiones, rpcs: S.rpcs, llave: S.llave } };
        }""", [token, cuerpo if cuerpo is not None else {"pregunta": "¿Cuánto?"}, origen, metodo])
        assert "SECRET" not in str(r["cuerpo"]) + str(r["cab"]) + " ".join(consola), "salió una llave"
        return r
    yield llamar
    pag.close()


def terminar(r):
    return [a for n, a in r["S"]["rpcs"] if n == "chat_terminar"]


def test_consulta_y_responde(fn):
    r = fn([{"content": [consulta(0), consulta(1)]}, {"content": [respuesta()]}])
    assert r["status"] == 200 and r["cuerpo"]["conversacion_id"] == "conv-1"
    a = r["cuerpo"]["respuesta"]
    assert a["datos_al"] == "2026-12-21" and len(a["sugerencias"]) == 3
    p1, p2 = r["S"]["peticiones"]
    assert p1["system"] == p2["system"] and p1["system"][0]["cache_control"] and "2026" not in p1["system"][0]["text"]
    assert "tool_choice" not in p1 and p1["model"] == "claude-sonnet-5-5" and all(t["strict"] for t in p1["tools"])
    res = p2["messages"][-1]["content"]
    assert [x["tool_use_id"] for x in res] == ["c0", "c1"]  # todos los resultados en un solo mensaje
    b = terminar(r)[0]
    assert b["p_bitacora"] == 7 and len(b["p"]["consultas"]) == 2 and b["p"]["tokens_entrada"] == 2000
    assert b["p"]["costo_usd"] == pytest.approx((2000 * 2 + 200 * 10 + 20 * 2.5 + 4000 * 0.1) / 1e6)


def test_sin_sesion_o_token_malo(fn):
    for t in (None, "malo"):
        r = fn([{"content": [respuesta()]}], token=t)
        assert r["status"] == 401 and not r["S"]["rpcs"] and not r["S"]["peticiones"]


@pytest.mark.parametrize("codigo", [403, 429, 503])
def test_rechazo_de_la_base_no_llama_a_claude(fn, codigo):
    r = fn([{"content": [respuesta()]}], contexto={"codigo": codigo, "mensaje": "motivo claro"})
    assert r["status"] == codigo and r["cuerpo"]["error"] == "motivo claro"
    assert not r["S"]["peticiones"] and not terminar(r)


def test_el_perfil_sale_del_token(fn):
    r = fn([{"content": [respuesta()]}], cuerpo={"pregunta": "x", "p_perfil": "otro", "conversacion_id": "' or 1=1"})
    assert r["S"]["rpcs"][0] == ["chat_iniciar", {"p_perfil": "u1", "p_conversacion": None, "p_pregunta": "x"}]


def test_maximo_de_consultas(fn):
    r = fn([{"content": [consulta(i) for i in range(5)]}, {"content": [consulta(i) for i in range(5)]}, {"content": [respuesta()]}])
    assert len([1 for n, _ in r["S"]["rpcs"] if n == "chat_consultar"]) == 8
    ult = r["S"]["peticiones"][-1]["messages"][-1]["content"]
    assert [x.get("is_error", False) for x in ult] == [False] * 3 + [True] * 2


def test_sin_tiempo_ya_no_consulta_y_a_los_60_s_corta(fn):
    r = fn([{"content": [consulta()], "reloj": 39_000}, {"content": [respuesta()]}])
    assert r["status"] == 200 and not [1 for n, _ in r["S"]["rpcs"] if n == "chat_consultar"]
    r = fn([{"content": [consulta()], "reloj": 60_000}, {"content": [respuesta()]}])
    assert r["status"] == 504 and "60 segundos" in r["cuerpo"]["error"] and terminar(r)[0]["p"]["error"]


def test_error_de_consulta_regresa_al_modelo(fn):
    r = fn([{"content": [consulta()]}, {"content": [respuesta()]}], falla_consulta="column x does not exist")
    x = r["S"]["peticiones"][1]["messages"][-1]["content"][0]
    assert x["is_error"] and "does not exist" in x["content"] and terminar(r)[0]["p"]["consultas"][0]["error"]


def test_respuesta_mal_formada_se_corrige(fn):
    mala = respuesta(tabla={"titulo": "t", "columnas": [{"titulo": "a", "formato": "texto"}], "renglones": [["x", 1]]})
    r = fn([{"content": [mala]}, {"content": [respuesta()]}])
    assert r["status"] == 200 and r["S"]["peticiones"][1]["messages"][-1]["content"][0]["is_error"]
    assert fn([{"content": [mala]}])["status"] == 502  # si insiste, se rinde


VACIA = {"titulo": "t", "columnas": [{"titulo": "a", "formato": "texto"}], "renglones": []}


def test_tabla_sin_renglones_se_pide_una_vez(fn):
    llena = {**VACIA, "renglones": [["x"]]}
    r = fn([{"content": [respuesta(tabla=VACIA)]}, {"content": [respuesta(tabla=llena)]}])
    assert r["status"] == 200 and r["cuerpo"]["respuesta"]["tabla"] == llena
    ida, aviso = r["S"]["peticiones"][1]["messages"][-2:]
    assert "sin renglones" in aviso["content"][0]["content"] and ida["content"][0]["input"]["tabla"] == VACIA  # el historial no se toca


@pytest.mark.parametrize("despues,peticiones", [
    ({"content": [respuesta(tabla=VACIA)]}, 2), ({"lanza": "RateLimitError", "status": 429}, 2), ({"stop_reason": "max_tokens", "content": []}, 2),
    ({"stop_reason": "end_turn", "content": [{"type": "text", "text": "hola"}]}, 3)])
def test_si_no_llega_la_tabla_se_entrega_lo_que_ya_servia(fn, despues, peticiones):
    r = fn([{"content": [respuesta(tabla=VACIA)]}, despues])
    x = terminar(r)
    assert r["status"] == 200 and r["cuerpo"]["respuesta"]["tabla"] is None and r["cuerpo"]["respuesta"]["cifras"] == BUENA["cifras"]
    assert len(r["S"]["peticiones"]) == peticiones and len(x) == 1 and not x[0]["p"].get("error")


@pytest.mark.parametrize("reloj", [39_000, 60_000])
def test_tabla_sin_renglones_y_sin_tiempo_no_se_vuelve_a_pedir(fn, reloj):
    r = fn([{"content": [respuesta(tabla=VACIA)], "reloj": reloj}])
    assert r["status"] == 200 and r["cuerpo"]["respuesta"]["tabla"] is None and len(r["S"]["peticiones"]) == 1


def test_texto_suelto_se_pide_con_formato(fn):
    r = fn([{"stop_reason": "end_turn", "content": [{"type": "text", "text": "hola"}]}, {"content": [respuesta()]}])
    assert r["status"] == 200 and len(r["S"]["peticiones"]) == 2


@pytest.mark.parametrize("paro", ["refusal", "max_tokens"])
def test_no_corre_herramientas_si_se_corto(fn, paro):
    r = fn([{"stop_reason": paro, "content": [consulta()]}])
    assert r["status"] in (422, 502) and not [1 for n, _ in r["S"]["rpcs"] if n == "chat_consultar"]


@pytest.mark.parametrize("clase,status", [("AuthenticationError", 401), ("RateLimitError", 429), ("BadRequestError", 400), ("APIError", 529)])
def test_fallas_de_ia_en_lenguaje_claro(fn, clase, status):
    r = fn([{"lanza": clase, "status": status}])
    assert r["status"] in (502, 503) and ("administrador" in r["cuerpo"]["error"] or "minutos" in r["cuerpo"]["error"])
    assert terminar(r)[0]["p"]["error"] == f"{clase} {status}"


def test_cors(fn):
    acao = "access-control-allow-origin"
    dev, prod = "http://localhost:8080", "https://hsilvarubio.github.io"
    env_prod = {"SUPABASE_URL": "https://evxxneqabbykdvcgqled.supabase.co"}
    assert fn(metodo="OPTIONS")["cab"][acao] == dev
    assert acao not in fn(metodo="OPTIONS", origen="https://otro.example")["cab"]
    assert acao not in fn(metodo="OPTIONS", env=env_prod)["cab"]
    assert fn(metodo="OPTIONS", origen=prod, env=env_prod)["cab"][acao] == prod
    assert fn(metodo="GET")["status"] == 405


def test_historial_va_como_mensajes(fn):
    h = [{"pregunta": "antes", "respuesta": {**BUENA, "bitacora": 3}, "consultas": ["select 2"]}]
    m = fn([{"content": [respuesta()]}], contexto={"historial": h})["S"]["peticiones"][0]["messages"]
    assert [x["role"] for x in m] == ["user", "assistant", "user"] and "select 2" in m[1]["content"]
