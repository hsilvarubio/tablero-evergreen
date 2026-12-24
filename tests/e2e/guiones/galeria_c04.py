"""Galería C-04 (solo dev, local): python -m pytest tests/e2e/guiones/galeria_c04.py -q -s -p no:cacheprovider
Las capturas (.png) no se versionan: pueden mostrar clientes de dev."""
import os
from pathlib import Path

import pytest

from utiles_e2e import BASE_URL, _rest, entrar, sembrar_listas, sql_dev, subir_crm

DESTINO = Path(os.environ.get("GALERIA_C04") or Path(__file__).resolve().parents[3] / "galeria" / "C-04")
RUTAS = {"clientes": "#/clientes", "agenda": "#/agenda", "incorporacion": "#/incorporacion", "negociaciones": "#/negociaciones",
         "cuentas-nuevas": "#/cuentas-nuevas?fuente=F2&lista=todas", "sin-edn": "#/sin-edn"}

# Mismo ejemplo sintético que tests/e2e/test_c04.py (E2).
_BASE = ["PRUEBA_C9001", "PRUEBA_Uno SA", "N/A", None, "TYCMORS", "GRANDES TRANSPORTISTAS", "PRUEBA_SUC1", None, "NULL", "Activo",
         "Calle 1", "Centro", 83000, "PRUEBA Ciudad 1", 25, 3, 1000.5, 0, 12, 1, 2, 3]
FILAS_CRM = [["ID", "Cuenta", "Cliente", "RFC", "Agrupador", "Segmento", "SubSegmento", "Sucursal", "Asesor", "Abreviacion", "Status",
              "Direccion", "Colonia", "CP", "Poblacion", "Suma de Parque Vehicular", "Suma de Camiones", "Suma de PotImpMensual",
              "Suma de VtaUltMes", "Suma de VtaU365", "Suma de SaldoVig", "Suma de Saldo Venc", "Suma de SaldoTot"],
             [9001, *_BASE], ["PRUEBA_9002", *_BASE], ["Total general", *[None] * 22]]


@pytest.fixture(scope="module")
def listas(adm, usuarios):
    sembrar_listas(adm, usuarios)


REVISION = """() => {
  const ve = (e) => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1 && getComputedStyle(e).visibility !== 'hidden'; };
  const id = (e) => e.tagName.toLowerCase() + (e.className && e.className.baseVal === undefined ? '.' + String(e.className).trim().replace(/\\s+/g, '.') : '');
  const cuenta = (l) => Object.entries(l.reduce((o, k) => ({ ...o, [k]: (o[k] || 0) + 1 }), {})).map(([k, n]) => `${k} x${n}`);
  const todos = [...document.body.querySelectorAll('*')].filter(ve);
  const t = document.body.innerText;
  return {
    pagina: document.documentElement.scrollWidth - innerWidth,
    cajas: cuenta(todos.filter((e) => ['auto', 'scroll'].includes(getComputedStyle(e).overflowX) && e.scrollWidth - e.clientWidth > 1)
      .map((e) => `${id(e)}+${e.scrollWidth - e.clientWidth}px`)),
    cortados: cuenta(todos.filter((e) => ['hidden', 'clip'].includes(getComputedStyle(e).overflowX) && e.scrollWidth - e.clientWidth > 1).map(id)),
    chicos: innerWidth > 500 ? [] : cuenta(todos.filter((e) => e.matches('a,button,input:not([type=checkbox]),select,summary') && e.getBoundingClientRect().height < 43.5)
      .map((e) => `${id(e)}:${Math.round(e.getBoundingClientRect().height)}px`)),
    texto: [/[\\u00c3\\u00c2][\\u0080-\\u00bf]|\\ufffd/, /undefined|NaN|\\[object/].filter((r) => r.test(t)).map(String),
  };
}"""


def _vigilar(pg) -> list:
    """Errores de página, de consola y respuestas >= 400 (solo la ruta: los parámetros pueden traer datos)."""
    fallas: list = []
    pg.on("pageerror", lambda e: fallas.append(f"página: {e}"))
    pg.on("console", lambda m: fallas.append(f"consola: {m.text[:200]}") if m.type == "error" else None)
    pg.on("response", lambda r: fallas.append(f"{r.status} {r.url.split('?')[0]}") if r.status >= 400 else None)
    return fallas


def _captura(pg, nombre, sel=None, completa=False):
    DESTINO.mkdir(parents=True, exist_ok=True)
    ruta = str(DESTINO / f"{nombre}.png")
    if sel:
        pg.locator(sel).first.screenshot(path=ruta)
    else:
        pg.screenshot(path=ruta, full_page=completa)
    print(nombre, {k: v for k, v in pg.evaluate(REVISION).items() if v})


def _abrir(navegador, correo, ancho, ruta=None):
    ctx = navegador.new_context(viewport={"width": ancho, "height": 844 if ancho < 500 else 900}, locale="es-MX",
                                is_mobile=ancho < 500, has_touch=ancho < 500)
    pg = ctx.new_page()
    fallas = _vigilar(pg)
    entrar(pg, BASE_URL, correo)
    if ruta:
        pg.goto(f"{BASE_URL}/{ruta}")
    return ctx, pg, fallas


def _cargada(pg):
    pg.wait_for_function("""() => !document.querySelector('.cargando') &&
      document.querySelector('.lista tbody tr, .tarjeta-lista, .kanban .ficha, a.tarea')""", timeout=30000)
    pg.wait_for_load_state("networkidle")


@pytest.mark.parametrize("ancho", [1440, 1024, 390])
def test_galeria_e3(navegador, servidor, usuarios, listas, ancho):
    DESTINO.mkdir(parents=True, exist_ok=True)
    ctx = navegador.new_context(viewport={"width": ancho, "height": 900}, locale="es-MX")
    pg = ctx.new_page()
    fallas = _vigilar(pg)
    entrar(pg, BASE_URL, usuarios["admin"])
    for nombre, ruta in RUTAS.items():
        for vista in ("tabla", "tarjetas"):
            pg.goto(f"{BASE_URL}/{ruta}")
            pg.locator(".vista-lista").first.wait_for(timeout=20000)
            _cargada(pg)
            pg.locator(f".vista-lista [data-vista={vista}]").first.click()
            _cargada(pg)
            _captura(pg, f"E3-{nombre}-{ancho}-{vista}")
    ctx.close()
    assert not fallas, fallas


@pytest.mark.parametrize("ancho", [1440, 390])
def test_galeria_e1_y_tablero_e5(navegador, servidor, usuarios, ancho):
    ctx, pg, fallas = _abrir(navegador, usuarios["direccion"], ancho)
    pg.locator("#otros-fuentes").wait_for(timeout=30000)
    pg.wait_for_load_state("networkidle")
    _captura(pg, f"E1-tablero-{ancho}", completa=True)
    _captura(pg, f"E1-otros-{ancho}", "#otros-fuentes")
    _captura(pg, f"E5-por-segmento-{ancho}", "section[aria-labelledby=seg-t]")
    _captura(pg, f"E5-por-subsegmento-{ancho}", "section[aria-labelledby=sub-t]")
    print(pg.evaluate("""() => ['seg-t', 'sub-t'].map((i) => [...document.querySelectorAll(`section[aria-labelledby=${i}] thead th`)].map((h) => {
      const r = document.createRange(); r.selectNodeContents(h);
      return `${h.textContent}: ${new Set([...r.getClientRects()].map((c) => Math.round(c.top))).size} lineas`; }))"""))
    pg.locator("#fu-F2-anio").click()
    _captura(pg, f"E5-f2-anio-{ancho}", "section[aria-labelledby=fu-F2-t]")
    print("F2 'sin datos':", pg.locator("#fu-F2-g svg text", has_text="sin datos").count(),
          "| barras:", pg.locator("#fu-F2-g svg rect title").evaluate_all("(t) => t.map((x) => x.textContent)"))
    pg.goto(f"{BASE_URL}/#/cuentas-nuevas?fuente=F2&lista=sin_edn")
    pg.get_by_role("tab", name="Sin EDN").wait_for(timeout=20000)
    pg.wait_for_function("() => !document.querySelector('.cargando')", timeout=30000)
    pg.wait_for_load_state("networkidle")
    _captura(pg, f"E1-lista-sin-edn-{ancho}")
    print("barra de pestañas / contenido (px):", pg.evaluate("""() => [document.querySelector('[role=tablist]').offsetWidth,
      document.querySelector('main').clientWidth]"""))
    ctx.close()
    assert not fallas, fallas


def test_galeria_e2_admin(navegador, servidor, usuarios, tmp_path):
    """Hasta el resumen y Cancelar; nunca confirma (un archivo parcial marcaría ausentes a los clientes de dev)."""
    import openpyxl

    ctx, pg, fallas = _abrir(navegador, usuarios["admin"], 1440)
    wb = openpyxl.Workbook()
    for f in FILAS_CRM:
        wb.active.append(f)
    wb.save(tmp_path / "PRUEBA_CRM.xlsx")
    subir_crm(pg, tmp_path / "PRUEBA_CRM.xlsx")
    try:
        pg.locator("#resumen-carga").scroll_into_view_if_needed()
        _captura(pg, "E2-admin-resumen-1440", completa=True)
        _captura(pg, "E2-resumen-1440", "#resumen-carga")
        pg.set_viewport_size({"width": 390, "height": 844})
        _captura(pg, "E2-resumen-390", "#resumen-carga")
        pg.set_viewport_size({"width": 1440, "height": 900})
    finally:
        pg.get_by_role("button", name="Cancelar").click()
        pg.wait_for_selector("text=Carga cancelada", timeout=30000)
    _captura(pg, "E2-cancelada-1440", "#cargas")
    ctx.close()
    assert not fallas, fallas


@pytest.mark.parametrize("ancho", [1440, 390])
def test_galeria_e3_hoy_te_toca(navegador, servidor, usuarios, listas, ancho):
    ctx, pg, fallas = _abrir(navegador, usuarios["edn"], ancho)
    pg.locator("#hoy-te-toca table" if ancho > 500 else "#hoy-te-toca a.tarea").first.wait_for(timeout=20000)
    pg.wait_for_load_state("networkidle")
    _captura(pg, f"E3-hoy-te-toca-{ancho}", completa=True)
    ctx.close()
    assert not fallas, fallas


def test_galeria_e5_interaccion_y_ficha(navegador, servidor, adm, usuarios):
    ctx, pg, fallas = _abrir(navegador, usuarios["edn"], 390, "#/interaccion?id_crm=PRUEBA_1001")
    pg.locator("#monto").wait_for(timeout=20000)
    _captura(pg, "E5-interaccion-390", completa=True)
    pg.locator("#monto").scroll_into_view_if_needed()
    _captura(pg, "E5-interaccion-monto-390")
    print("alto monto/nota:", pg.evaluate("() => ['monto', 'nota'].map((i) => Math.round(document.getElementById(i).getBoundingClientRect().top))"))
    ctx.close()
    # Tres casos: EDN activo, EDN inactivo y sin Abreviacion (PRUEBA_1001).
    sql_dev("insert into public.edn_abreviacion (abreviacion, perfil_id) select 'PRUEBA_G4', id from public.perfiles where correo = %s "
            "on conflict do nothing", (usuarios["edn"],))
    inactiva = sql_dev("select (public.abreviaciones_inactivas())[1]", filas=True)
    casos = {"sin-abreviacion": "PRUEBA_1001"}
    for nombre, filas in (("activo", [("PRUEBA_G4",)]), ("inactivo", inactiva)):
        if filas and filas[0][0]:
            casos[nombre] = f"PRUEBA_G4_{nombre}"
            _rest(adm, "POST", "clientes", headers={"Prefer": "return=minimal"}, json={
                "id_crm": casos[nombre], "cuenta": f"PRUEBA_CG4{nombre}", "cliente": f"PRUEBA_Ficha EDN {nombre}", "segmento": "TYCMORS",
                "subsegmento": "GRANDES TRANSPORTISTAS", "sucursal": "PRUEBA_SUC1", "abreviacion": filas[0][0]})
    for ancho in (1440, 390):
        ctx, pg, f2 = _abrir(navegador, usuarios["direccion"], ancho)
        for nombre, idc in casos.items():
            pg.goto(f"{BASE_URL}/#/clientes/{idc}")
            pg.get_by_text("EDN asignado (Abreviacion)").first.wait_for(timeout=20000)
            pg.wait_for_load_state("networkidle")
            _captura(pg, f"E5-ficha-{nombre}-{ancho}", completa=True)
        fallas += f2
        ctx.close()
    assert not fallas, fallas
