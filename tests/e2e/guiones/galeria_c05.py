"""Galería C-05 (solo dev, local): python -m pytest tests/e2e/guiones/galeria_c05.py -q -s -p no:cacheprovider
E2 usa clientes PRUEBA_L_ que se borran al final. E3 simula las RPC de cierre y carga: no cierra ni carga nada.
E5 simula todo Supabase: las respuestas del chat son inventadas."""
import json
import os
import time
from datetime import date, timedelta
from pathlib import Path

import pytest

import test_c05_e3 as e3
from test_c05_chat import LLAVE, UID
from test_c05_e2 import A, B, datos  # noqa: F401  (fixture)
from utiles_e2e import BASE_URL, entrar, sql_dev

DESTINO = Path(os.environ.get("GALERIA_C05") or Path(__file__).resolve().parents[3] / "galeria" / "C-05")
ANCHOS = [1440, 390]

REVISION = """() => {
  const ve = (e) => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1 && getComputedStyle(e).visibility !== 'hidden'; };
  const id = (e) => e.tagName.toLowerCase() + (typeof e.className === 'string' && e.className ? '.' + e.className.trim().replace(/\\s+/g, '.') : '') + (e.id ? '#' + e.id : '');
  const cuenta = (l) => Object.entries(l.reduce((o, k) => ({ ...o, [k]: (o[k] || 0) + 1 }), {})).map(([k, n]) => `${k} x${n}`);
  const todos = [...document.body.querySelectorAll('*')].filter(ve);
  const rgb = (c) => { const m = c.match(/[\\d.]+/g).map(Number); return m.length < 4 ? [...m, 1] : m; };
  const lum = (c) => { const [r, g, b] = c.slice(0, 3).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const fondo = (e) => { for (let n = e; n; n = n.parentElement) { const c = rgb(getComputedStyle(n).backgroundColor); if (c[3] > 0.99) return c; } return [255, 255, 255, 1]; };
  const contraste = (e) => { const s = getComputedStyle(e); const a = lum(rgb(e.ownerSVGElement ? s.fill : s.color)), b = lum(fondo(e)); return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05); };
  const conTexto = todos.filter((e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim()) && !e.closest('title') && !e.disabled);
  const enc = [];
  for (const s of document.querySelectorAll('svg[role=img]')) {
    const t = [...s.querySelectorAll('text')].map((x) => [x.childNodes[0].data, x.getBoundingClientRect()]);
    const c = s.getBoundingClientRect();
    t.forEach(([a, r], i) => {
      if (r.left < c.left - 1 || r.right > c.right + 1 || r.top < c.top - 1) enc.push(`fuera: ${a}`);
      t.slice(i + 1).forEach(([b, q]) => { if (r.left < q.right - 1 && q.left < r.right - 1 && r.top < q.bottom - 2 && q.top < r.bottom - 2) enc.push(`${a} / ${b}`); });
    });
  }
  const t = document.body.innerText;
  return {
    pagina: document.documentElement.scrollWidth - innerWidth,
    cajas: cuenta(todos.filter((e) => ['auto', 'scroll'].includes(getComputedStyle(e).overflowX) && e.scrollWidth - e.clientWidth > 1).map((e) => `${id(e)}+${e.scrollWidth - e.clientWidth}px`)),
    cortados: cuenta(todos.filter((e) => ['hidden', 'clip'].includes(getComputedStyle(e).overflowX) && e.scrollWidth - e.clientWidth > 1).map(id)),
    chicos: innerWidth > 500 ? [] : cuenta(todos.filter((e) => e.matches('a,button,input,select,textarea,summary') && !(e.type === 'checkbox' && e.closest('label')?.offsetHeight >= 44) && e.getBoundingClientRect().height < 43.5)
      .map((e) => `${id(e)} "${(e.textContent || '').slice(0, 30)}":${Math.round(e.getBoundingClientRect().height)}px`)),
    contraste: cuenta(conTexto.filter((e) => contraste(e) < 4.5).map((e) => `${id(e)} ${contraste(e).toFixed(2)}`)),
    svgEncimados: enc,
    svgLetra: [...new Set([...document.querySelectorAll('svg[role=img] text')].map((x) => `${(11 * x.ownerSVGElement.getBoundingClientRect().width / x.ownerSVGElement.viewBox.baseVal.width).toFixed(1)}px`))],
    texto: [/[\\u00c3\\u00c2][\\u0080-\\u00bf]|\\ufffd/, /undefined|NaN|\\[object/].filter((r) => r.test(t)).map(String),
  };
}"""


@pytest.fixture(scope="module", autouse=True)
def _nada_cambia_en_cierres():
    q = "select (select count(*) from public.cierres_bitacora), (select count(*) from public.cierres_mes where estado = 'cerrado')"
    antes = sql_dev(q, filas=True)
    yield
    assert sql_dev(q, filas=True) == antes, "la galería cerró o reabrió un mes en dev"


@pytest.fixture()
def abrir(navegador, servidor):
    """Página nueva al ancho pedido; al terminar exige cero errores que no se esperaban."""
    ctxs = []

    def f(ancho):
        ctx = navegador.new_context(viewport={"width": ancho, "height": 844 if ancho < 500 else 900}, locale="es-MX",
                                    is_mobile=ancho < 500, has_touch=ancho < 500)
        pg = ctx.new_page()
        pg.fallas, pg.esperadas = [], ()
        pg.on("pageerror", lambda e: pg.fallas.append(f"página: {e}"))
        pg.on("console", lambda m: pg.fallas.append(f"consola: {m.text[:200]}") if m.type in ("error", "warning") else None)
        ctxs.append((ctx, pg))
        return pg
    yield f
    malas = [x for _, pg in ctxs for x in pg.fallas if not any(e in x for e in pg.esperadas)]
    for ctx, _ in ctxs:
        ctx.close()
    assert not malas, malas


def foto(pg, nombre, sel=None, completa=False):
    DESTINO.mkdir(parents=True, exist_ok=True)
    pg.wait_for_load_state("networkidle")
    pg.wait_for_timeout(250)
    ruta = str(DESTINO / f"{nombre}.png")
    if sel:                                     # sin el cuadro fijo del chat, que taparía el recorte
        ver = "(v) => document.querySelectorAll('.chat-forma').forEach((f) => { f.style.visibility = v; })"
        pg.evaluate(ver, "hidden")
        pg.locator(sel).first.screenshot(path=ruta)
        pg.evaluate(ver, "")
    elif completa:                              # ventana del alto de la página: las barras fijas quedan abajo y no tapan
        antes = pg.viewport_size
        pg.set_viewport_size({"width": antes["width"], "height": pg.evaluate("document.documentElement.scrollHeight")})
        pg.wait_for_timeout(200)
        pg.screenshot(path=ruta)
        pg.set_viewport_size(antes)
    else:
        pg.screenshot(path=ruta)
    print("\n" + nombre, json.dumps({k: v for k, v in pg.evaluate(REVISION).items() if v}, ensure_ascii=False))


# ---------------------------------------------------------------- E2
@pytest.mark.parametrize("ancho", ANCHOS)
def test_e2_ficha(abrir, usuarios, datos, ancho):  # noqa: F811
    for rol, idc in (("direccion", A), ("edn", B)):
        pg = abrir(ancho)
        entrar(pg, BASE_URL, usuarios[rol])
        pg.goto(f"{BASE_URL}/#/clientes/{idc}")
        pg.locator("section[aria-labelledby='datos-crm-t']").wait_for(timeout=30000)
        foto(pg, f"E2-ficha-{rol}-{ancho}", completa=True)


def test_e2_interaccion_390(abrir, usuarios, datos):  # noqa: F811
    pg = abrir(390)
    entrar(pg, BASE_URL, usuarios["edn"])
    pg.goto(f"{BASE_URL}/#/clientes")
    pg.get_by_label("Buscar").fill("PRUEBA_L_")
    pg.wait_for_timeout(1500)
    foto(pg, "E2-clientes-edn-390")
    pg.goto(f"{BASE_URL}/#/interaccion")
    pg.locator("#buscar-empresa").wait_for()
    foto(pg, "E2-interaccion-buscar-390")
    pg.fill("#buscar-empresa", "PRUEBA_L_NO_EXISTE_ZZ")
    pg.get_by_text("solicita su alta en el CRM Llyasa").wait_for()
    foto(pg, "E2-interaccion-sin-resultado-390")
    pg.goto(f"{BASE_URL}/#/interaccion?id_crm={A}")
    pg.locator("#c-elegir").wait_for()
    foto(pg, "E2-interaccion-formulario-390", completa=True)
    foto(pg, "E2-interaccion-pantalla-390")
    medir = """() => { const g = [...document.querySelectorAll('.pie-fijo button')].at(-1).getBoundingClientRect(),
      n = document.querySelector('.nav-inferior').getBoundingClientRect(); return { guardar: [g.top, g.bottom], nav: n.top, y: scrollY }; }"""
    print("arriba", pg.evaluate(medir))
    pg.evaluate("scrollTo(0, document.body.scrollHeight)")
    print("abajo", pg.evaluate(medir))
    pg.select_option("#c-elegir", label="Otra persona")
    pg.fill("#c-nombre", "PRUEBA_L Otra Persona")
    pg.fill("#c-puesto", "PRUEBA_Compras")
    pg.select_option("#tipo-visita", "Prospecto")
    pg.select_option("#sig-paso", "Presentación con Héctor Real")
    pg.fill("#sig-fecha", (date.today() + timedelta(days=2)).isoformat())
    foto(pg, "E2-interaccion-otra-persona-390", completa=True)     # no se guarda


# ---------------------------------------------------------------- E2 y E3: Admin
def _usuarios_inventados(pg):
    """La tabla de usuarios trae nombres y correos reales de empleados: en la galería van inventados."""
    roles = ["admin", "comercial", "coord_ca", "direccion", "edn", "edn", "negociacion", "puente"]
    filas = [{"id": str(i), "nombre": f"PRUEBA_{r}", "correo": f"prueba_{r}@example.com", "rol": r, "zona": "PRUEBA_Z1" if i == 4 else None,
              "activo": i != 5, "debe_cambiar_password": i == 1} for i, r in enumerate(roles)]
    pg.route("**/rest/v1/perfiles?*order=rol*", lambda r: r.fulfill(json=filas))


def _admin(pg, usuarios):
    _usuarios_inventados(pg)
    entrar(pg, BASE_URL, usuarios["admin"])
    pg.goto(f"{BASE_URL}/#/admin")
    pg.locator("[data-cierre='2026-12']").wait_for(timeout=30000)


@pytest.mark.parametrize("ancho", ANCHOS)
def test_e3_diciembre_abierto_de_verdad(abrir, usuarios, ancho):
    """Lista real de dev, solo lectura: diciembre no ha terminado."""
    pg = abrir(ancho)
    _admin(pg, usuarios)
    assert pg.get_by_role("button", name="Cerrar diciembre 2026").is_disabled()
    foto(pg, f"E2-admin-{ancho}", completa=True)
    foto(pg, f"E3-abierto-{ancho}", "#cierres")


@pytest.mark.parametrize("ancho", ANCHOS)
def test_e3_cerrar_y_reabrir(abrir, usuarios, ancho):
    pg = abrir(ancho)
    b = e3.Base(pg)
    _admin(pg, usuarios)
    pg.get_by_role("button", name="Cerrar diciembre 2026").click()
    pg.locator("#cierre-conf").fill("CERRAR 2026-12")
    foto(pg, f"E3-confirmar-{ancho}", "#cierres")
    if ancho > 500:
        pg.locator("#cierre-t").scroll_into_view_if_needed()
        foto(pg, f"E3-confirmar-pantalla-{ancho}")
        b.previo["datos_al"] = "2026-12-21"
        pg.locator("#cierre-panel").get_by_role("button", name="Cancelar").click()
        pg.get_by_role("button", name="Cerrar diciembre 2026").click()
        pg.fill("#cierre-conf", "cerrar")
        pg.locator("#cierre-panel").get_by_role("button", name="Cerrar mes", exact=True).click()
        foto(pg, f"E3-confirmar-avisos-{ancho}", "#cierres")
        pg.fill("#cierre-conf", "CERRAR 2026-12")
    pg.locator("#cierre-panel").get_by_role("button", name="Cerrar mes", exact=True).click()
    pg.get_by_text("Cerrado el 5 ene 2027 por PRUEBA_admin").wait_for()
    foto(pg, f"E3-cerrado-{ancho}", "#cierres")
    b.dic["ventas_distintas"] = True
    pg.reload()
    pg.get_by_role("button", name="Reabrir diciembre 2026").click()
    pg.fill("#cierre-motivo", "PRUEBA: faltaban las ventas del 31 de diciembre")
    foto(pg, f"E3-reabrir-{ancho}", "#cierres")
    b.dic["ventas_distintas"] = False
    pg.locator("#cierre-panel").get_by_role("button", name="Reabrir mes", exact=True).click()
    pg.get_by_text("Reabierto el 6 ene 2027 por PRUEBA_admin").wait_for()
    foto(pg, f"E3-reabierto-{ancho}", "#cierres")


@pytest.mark.parametrize("ancho", ANCHOS)
def test_e3_cargas_sobre_mes_cerrado(abrir, usuarios, ancho, tmp_path):
    meses = [{"anio": 2026, "mes": 12, "renglones": 2, "al": "2026-12-02", "piezas_lc": 6, "piezas_pilar": 6, "ya_cargado": True, "cerrado": True},
             {"anio": 2027, "mes": 1, "renglones": 2, "al": "2027-01-02", "piezas_lc": 6, "piezas_pilar": 6, "ya_cargado": False, "cerrado": False}]
    pg = abrir(ancho)
    e3.Base(pg, carga_iniciar="00000000-0000-0000-0000-000000000001", carga_lote=4, carga_cancelar=None,
            carga_resumen={"tipo": "ventas", "archivo": "PRUEBA_VENTAS.xlsx", "renglones": 4, "clientes": 2, "clientes_sin_ficha": 2, "meses": meses})
    _admin(pg, usuarios)
    pg.select_option("#carga-tipo", "ventas")
    pg.set_input_files("#carga-archivo", str(e3.ventas_xlsx(tmp_path / "PRUEBA_VENTAS.xlsx", e3._filas(2026, 12) + e3._filas(2027, 1))))
    pg.get_by_role("button", name="Leer archivo").click()
    pg.locator("#resumen-carga").wait_for(timeout=60000)
    foto(pg, f"E3-carga-sin-marcar-{ancho}", "#resumen-carga")
    pg.check("#carga-cerrado")
    foto(pg, f"E3-carga-marcada-{ancho}", "#resumen-carga")


# ---------------------------------------------------------------- E3: Tablero
CONSERVA = ("anio", "dia", "objetivo", "orden", "lugar")
EXACTAS = ("mes", "ant_mes", "meta_mes")


def _inventar(v, llave="", n=None):
    """Cambia cifras y nombres de la respuesta real por inventados, sin tocar la forma."""
    n = n if n is not None else [0]
    if isinstance(v, dict):
        return {k: _inventar(x, k, n) for k, x in v.items()}
    if isinstance(v, list):
        return [_inventar(x, llave, n) for x in v]
    if isinstance(v, (int, float)) and not isinstance(v, bool) and llave not in EXACTAS and not any(c in llave for c in CONSERVA):
        n[0] += 1
        return n[0] * 37 % 900 + 20 if isinstance(v, int) else round(5 + n[0] * 3.7 % 15, 1)
    if isinstance(v, str) and any(c in llave for c in ("nombre", "cliente", "edn", "cuenta")):
        n[0] += 1
        return f"PRUEBA_{n[0]}"
    return v


@pytest.mark.parametrize("ancho", ANCHOS)
def test_e3_tablero_cerrado(abrir, usuarios, ancho):
    def con_cierre(route):
        r = route.fetch()
        d = _inventar(r.json())
        d.update(anio=2026, mes=12, cerrado_en="2027-01-05", datos_al="2026-12-31", dia_habil=d["dias_habiles"])
        route.fulfill(response=r, json=d)
    pg = abrir(ancho)
    pg.route("**/rest/v1/rpc/tablero_resumen", con_cierre)

    def periodo(route):
        x = route.fetch()
        route.fulfill(response=x, json={**x.json(), "datos_al": "2026-12-31"})
    pg.route("**/rest/v1/rpc/periodo_datos", periodo)
    entrar(pg, BASE_URL, usuarios["direccion"])
    pg.locator("#mes-cerrado").wait_for(timeout=30000)
    foto(pg, f"E3-tablero-cerrado-{ancho}")


# ---------------------------------------------------------------- E5: chat inventado
def _resp(**k):
    return {
        "conclusion": "PRUEBA (dato inventado): la venta de diciembre va 8% arriba del año pasado en los mismos días. El volumen explica casi todo; el precio resta.",
        "sin_datos": False, "datos_al": "2026-12-21",
        "cifras": [{"etiqueta": "Venta del mes", "valor": 1234567, "formato": "dinero", "nota": "1 al 21 dic"},
                   {"etiqueta": "Contra 2025", "valor": 8.3, "formato": "porcentaje", "nota": "mismos días"},
                   {"etiqueta": "Margen", "valor": 24.5, "formato": "porcentaje", "nota": ""}],
        "tabla": {"titulo": "PRUEBA: venta por sucursal", "columnas": [{"titulo": "Sucursal", "formato": "texto"}, {"titulo": "Piezas", "formato": "entero"},
                  {"titulo": "Venta 2025", "formato": "dinero"}, {"titulo": "Venta 2026", "formato": "dinero"}, {"titulo": "Margen", "formato": "porcentaje"}],
                  "renglones": [["PRUEBA_SUC1 Norte", 210, 620000, 700000, 25.1], ["PRUEBA_SUC2 Oriente", 120, 320000, 334567, 23.4],
                                ["PRUEBA_SUC3 Sur", 64, 200000, 200000, None]]},
        "grafica": {"tipo": "cascada", "titulo": "PRUEBA: qué movió la venta", "formato": "dinero", "etiquetas": ["Dic 2025", "Volumen", "Precio", "Mezcla", "Dic 2026"],
                    "series": [{"nombre": "Venta", "valores": [1140000, 150000, -90000, 34567, 1234567]}]},
        "como_lo_calcule": "PRUEBA: sumé la venta neta del 1 al 21 de diciembre de cada año.\nVolumen, precio y mezcla se separan por producto.\nNo incluye pedidos sin facturar.",
        "sugerencias": ["¿Y en noviembre?", "¿Qué clientes explican la caída de precio?", "¿Cómo va por zona?"], **k}


LARGA = _resp(
    conclusion="PRUEBA (dato inventado): dos marcas concentran la baja.",
    cifras=[{"etiqueta": f"PRUEBA cifra {i} con nombre largo", "valor": 123456789, "formato": "dinero", "nota": "nota inventada algo más larga"} for i in range(5)],
    grafica={"tipo": "barras", "titulo": "PRUEBA: piezas por marca, 2025 contra 2026", "formato": "entero",
             "etiquetas": [f"PRUEBA_MARCA {c}" for c in "ABCDEFGHIJ"],
             "series": [{"nombre": "2025", "valores": [900 - 70 * i for i in range(10)]}, {"nombre": "2026", "valores": [850 - 60 * i for i in range(10)]}]},
    tabla={"titulo": "PRUEBA: detalle con muchas columnas", "columnas": [{"titulo": "Cliente", "formato": "texto"}] + [{"titulo": f"Mes {i}", "formato": "dinero"} for i in range(1, 10)],
           "renglones": [[f"PRUEBA_Cliente inventado con nombre largo {r}", *[1234567 + 1000 * r * c for c in range(9)]] for r in range(12)]})


def _chat(pg, acceso=True, funcion=None, resp=None, demora=0):
    conv = [{"id": f"c{i}", "titulo": t, "actualizada": f"2026-12-{20 - i}T18:00:00Z"} for i, t in enumerate(
        ["PRUEBA ventas de diciembre contra 2025", "PRUEBA clientes que dejaron de comprar en los últimos tres meses por sucursal", "PRUEBA cierre estimado", "PRUEBA margen por marca"])]

    def api(ruta):
        r = ruta.request
        cab = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "*"}
        if r.method == "OPTIONS":
            return ruta.fulfill(status=204, headers=cab)
        n = r.url.split("?")[0].rsplit("/", 1)[1]
        estado, c = 200, []
        if n == "preguntar":
            if demora:
                pg.pendiente = lambda: ruta.fulfill(status=200, headers=cab, json={"conversacion_id": "c0", "respuesta": resp or _resp()})
                return None
            estado, c = funcion or (200, {"conversacion_id": "c0", "respuesta": resp or _resp()})
        elif n == "perfiles":
            c = {"id": UID, "nombre": "PRUEBA_direccion", "correo": "prueba@example.com", "rol": "direccion", "zona": None, "activo": True, "debe_cambiar_password": False}
        elif n == "user":
            c = {"id": UID, "email": "prueba@example.com"}
        elif n == "chat_acceso":
            c = acceso
        elif n == "chat_lista":
            c = conv
        elif n == "chat_renombrar":
            a = json.loads(r.post_data)
            next(x for x in conv if x["id"] == a["p_id"])["titulo"] = a["p_titulo"]
            c = None
        elif n == "chat_leer":
            c = [{"rol": "usuario", "contenido": {"texto": "PRUEBA ¿Cómo vamos este mes contra el año pasado?"}}, {"rol": "asistente", "contenido": _resp()},
                 {"rol": "usuario", "contenido": {"texto": "PRUEBA ¿Y por marca?"}}, {"rol": "asistente", "contenido": LARGA}]
        ruta.fulfill(status=estado, headers=cab, content_type="application/json", body=json.dumps(c))
    pg.route("https://*.supabase.co/**", api)
    ses = {"access_token": "a.b.c", "refresh_token": "x", "token_type": "bearer", "expires_in": 9999, "expires_at": int(time.time()) + 9999,
           "user": {"id": UID, "email": "prueba@example.com"}}
    pg.add_init_script(f"sessionStorage.setItem({json.dumps(LLAVE)}, {json.dumps(json.dumps(ses))})")
    pg.goto(f"{BASE_URL}/#/chat")
    (pg.get_by_label("Tu pregunta") if acceso else pg.get_by_text("No tienes acceso a esta sección.")).wait_for()


def _preguntar(pg, q="PRUEBA ¿Cómo vamos este mes contra el año pasado?"):
    pg.get_by_label("Tu pregunta").fill(q)
    pg.get_by_role("button", name="Preguntar", exact=True).click()


@pytest.mark.parametrize("ancho", ANCHOS)
def test_e5_chat(abrir, ancho):
    pg = abrir(ancho)
    _chat(pg)
    foto(pg, f"E5-vacio-{ancho}")
    _preguntar(pg)
    pg.locator(".chat-resp").wait_for()
    foto(pg, f"E5-respuesta-{ancho}")
    foto(pg, f"E5-respuesta-completa-{ancho}", ".chat-resp")
    foto(pg, f"E5-cascada-{ancho}", ".chat-grafica")
    pg.get_by_text("Cómo lo calculé", exact=True).click()
    pg.get_by_text("Cómo lo calculé", exact=True).scroll_into_view_if_needed()
    foto(pg, f"E5-como-lo-calcule-{ancho}")
    print("abajo:", pg.evaluate("""() => { scrollTo(0, document.body.scrollHeight); const f = document.querySelector('.chat-forma').getBoundingClientRect(),
      n = document.querySelector('nav')?.getBoundingClientRect(); return { forma: [f.top, f.bottom], nav: n && [n.top, n.bottom], alto: innerHeight }; }"""))
    foto(pg, f"E5-final-del-hilo-{ancho}")


@pytest.mark.parametrize("ancho", ANCHOS)
def test_e5_historial_y_renombrar(abrir, ancho):
    pg = abrir(ancho)
    _chat(pg)
    if ancho < 500:
        pg.get_by_role("button", name="Conversaciones").click()
    foto(pg, f"E5-historial-{ancho}")
    pg.get_by_role("button", name="Renombrar PRUEBA cierre estimado").click()
    pg.get_by_label("Nombre de la conversación").fill("PRUEBA cierre de diciembre")
    foto(pg, f"E5-renombrar-{ancho}")
    pg.get_by_role("button", name="Guardar").click()
    pg.locator(".chat-conv", has_text="PRUEBA cierre de diciembre").click()
    pg.locator(".chat-resp").nth(1).wait_for()
    foto(pg, f"E5-conversacion-abierta-{ancho}")
    foto(pg, f"E5-conversacion-completa-{ancho}", "#chat-hilo")


@pytest.mark.parametrize("ancho", ANCHOS)
def test_e5_limite_y_espera(abrir, ancho):
    pg = abrir(ancho)
    pg.esperadas = ("429",)
    _chat(pg, funcion=(429, {"error": "Llegaste a tu límite de 40 preguntas de hoy. Mañana puedes seguir."}))
    _preguntar(pg)
    pg.locator(".chat-hilo .error").wait_for()
    foto(pg, f"E5-limite-diario-{ancho}")
    pg = abrir(ancho)
    _chat(pg, demora=1)
    _preguntar(pg)
    pg.get_by_text("Consultando…").wait_for()
    pg.wait_for_timeout(300)
    pg.screenshot(path=str(DESTINO / f"E5-consultando-{ancho}.png"))
    pg.pendiente()
    pg.locator(".chat-resp").wait_for()


@pytest.mark.parametrize("ancho", ANCHOS)
def test_e5_sin_acceso(abrir, ancho):
    pg = abrir(ancho)
    _chat(pg, acceso=False)
    assert pg.get_by_role("link", name="Pregúntale al negocio").count() == 0
    foto(pg, f"E5-sin-acceso-{ancho}")
