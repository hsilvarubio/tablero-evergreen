"""C-04 en el navegador: cuentas nuevas sin EDN (E1)."""
import pytest

from utiles_e2e import BASE_URL, entrar, filas_crm_script, sembrar_listas, subir_crm


def test_e1_otros_muestra_las_cuentas_sin_edn_y_su_lista(pagina, usuarios):
    entrar(pagina, BASE_URL, usuarios["direccion"])
    caja = pagina.locator("#otros-fuentes")
    caja.wait_for(timeout=20000)
    assert "Cuentas nuevas sin EDN" in caja.inner_text()
    caja.locator("a").first.click()
    pagina.get_by_role("tab", name="Sin EDN").or_(pagina.get_by_role("button", name="Sin EDN")).first.wait_for(timeout=20000)
    assert "sin" in pagina.locator("main").inner_text().lower()
    assert not pagina.errores


# ---------------------------------------------------------------- E3: listas según el dispositivo (D-84)
RUTAS = ["#/clientes", "#/agenda", "#/incorporacion", "#/negociaciones", "#/cuentas-nuevas?fuente=F2&lista=todas", "#/sin-edn"]


@pytest.fixture(scope="module")
def listas(adm, usuarios):
    sembrar_listas(adm, usuarios)


def _abrir(pg, ruta):
    """Abre la ruta y espera a que haya renglones o tarjetas de verdad."""
    pg.goto(f"{BASE_URL}/{ruta}")
    pg.locator(".vista-lista").first.wait_for(timeout=20000)
    pg.wait_for_function("""() => !document.querySelector('.cargando') &&
      document.querySelector('.lista tbody tr, .tarjeta-lista, .kanban .ficha, a.tarea')""", timeout=30000)


def _sobra(pg):
    """Píxeles de desplazamiento horizontal: página y cajas de tabla."""
    return pg.evaluate("""() => Math.max(document.documentElement.scrollWidth - innerWidth,
      ...[...document.querySelectorAll('.tabla-caja')].map((t) => t.scrollWidth - t.clientWidth), 0)""")


def _pagina_sobra(pg):
    return pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")


def test_e3_a_1440_tablas_completas_sin_barra_horizontal(pagina, usuarios, listas):
    entrar(pagina, BASE_URL, usuarios["admin"])
    for ruta in RUTAS:
        _abrir(pagina, ruta)
        assert _sobra(pagina) <= 1, ruta
        assert pagina.locator(".vista-lista [data-vista=tabla]").first.get_attribute("aria-pressed") == "true", ruta
        assert pagina.locator(".tarjeta-lista").count() == 0, ruta
    assert not pagina.errores


def test_e3_a_390_tarjetas_sin_desplazamiento(movil, usuarios, listas):
    entrar(movil, BASE_URL, usuarios["admin"])
    for ruta in RUTAS:
        _abrir(movil, ruta)
        assert _pagina_sobra(movil) <= 1 and movil.evaluate("document.documentElement.scrollWidth") <= 391, ruta
        assert movil.locator(".lista table").count() == 0, ruta
        chicos = movil.evaluate("""() => [...document.querySelectorAll('.tarjeta-lista a, .tarjeta-lista button, .tarjeta-lista input, .tarjeta-lista select, .vista-lista button')]
          .filter((b) => b.getBoundingClientRect().height < 43.5).map((b) => b.textContent.slice(0, 20))""")
        assert not chicos, (ruta, len(chicos))
    _abrir(movil, "#/clientes")
    movil.locator(".tarjeta-lista").first.wait_for()
    assert not movil.errores


def test_e3_la_eleccion_se_conserva_y_no_afecta_otras_listas(pagina, usuarios):
    entrar(pagina, BASE_URL, usuarios["direccion"])
    _abrir(pagina, "#/clientes")
    pagina.locator("[data-vista=tarjetas]").click()
    pagina.locator(".tarjeta-lista").first.wait_for()
    pagina.reload()
    pagina.locator(".tarjeta-lista").first.wait_for(timeout=20000)
    _abrir(pagina, "#/sin-edn")
    assert pagina.locator("[data-vista=tabla]").get_attribute("aria-pressed") == "true"


def test_e3_sin_localstorage_usa_la_vista_automatica(navegador, servidor, usuarios):
    ctx = navegador.new_context(viewport={"width": 1440, "height": 900}, locale="es-MX")
    ctx.add_init_script("""const g = Storage.prototype.getItem, s = Storage.prototype.setItem;
      Storage.prototype.getItem = function (k) { if (k.startsWith('vista:')) throw new Error('bloqueado'); return g.call(this, k); };
      Storage.prototype.setItem = function (k, v) { if (k.startsWith('vista:')) throw new Error('lleno'); return s.call(this, k, v); };""")
    pg = ctx.new_page()
    fallas = []
    pg.on("pageerror", lambda e: fallas.append(str(e)))
    entrar(pg, BASE_URL, usuarios["direccion"])
    _abrir(pg, "#/clientes")
    pg.locator("[data-vista=tarjetas]").click()
    pg.locator(".tarjeta-lista").first.wait_for()
    assert not fallas
    ctx.close()


def test_e3_hoy_te_toca_del_edn(navegador, servidor, usuarios, listas):
    for ancho, sel in ((1440, "#hoy-te-toca table"), (390, "#hoy-te-toca a.tarea")):
        ctx = navegador.new_context(viewport={"width": ancho, "height": 844}, locale="es-MX")
        pg = ctx.new_page()
        fallas = []
        pg.on("pageerror", lambda e: fallas.append(str(e)))
        entrar(pg, BASE_URL, usuarios["edn"])
        pg.locator(sel).first.wait_for(timeout=20000)
        assert _pagina_sobra(pg) <= 1 and not fallas
        ctx.close()


def test_e3_lo_escrito_sobrevive_al_cambio_de_vista_y_de_ancho(navegador, servidor, usuarios, listas):
    ctx = navegador.new_context(viewport={"width": 390, "height": 844}, locale="es-MX")
    pg = ctx.new_page()
    # EDN: nota de una tripartita en "Hoy te toca"; la ejecutiva se ve en las dos vistas.
    entrar(pg, BASE_URL, usuarios["edn"])
    trip = pg.locator("#hoy-te-toca [data-tripartita]").first
    trip.wait_for(timeout=20000)
    trip.locator("input").fill("PRUEBA nota a medias")
    pg.set_viewport_size({"width": 1440, "height": 900})
    pg.locator("#hoy-te-toca table").wait_for()
    assert pg.locator("#hoy-te-toca [data-tripartita] input").first.input_value() == "PRUEBA nota a medias"
    assert "Llamada con" in pg.locator("#hoy-te-toca [data-tripartita]").first.inner_text()
    ctx.close()
    # Negociaciones: la nota sin guardar.
    ctx = navegador.new_context(viewport={"width": 1440, "height": 900}, locale="es-MX")
    pg = ctx.new_page()
    entrar(pg, BASE_URL, usuarios["admin"])
    _abrir(pg, "#/negociaciones")
    pg.locator("input[aria-label='Notas de PRUEBA_L2 Cotizacion']").fill("PRUEBA sin guardar")
    pg.locator("[data-vista=tarjetas]").click()
    assert pg.locator(".tarjeta-lista input[aria-label='Notas de PRUEBA_L2 Cotizacion']").input_value() == "PRUEBA sin guardar"
    ctx.close()


# ---------------------------------------------------------------- E2: cargar el CRM desde Admin
def test_e2_lee_el_crm_igual_que_el_script_y_pide_confirmar_si_es_parcial(pagina, usuarios, tmp_path):
    """Solo hasta el resumen: confirmar un archivo sintético marcaría como ausentes a los clientes de dev."""
    import openpyxl

    enc = ["ID", "Cuenta", "Cliente", "RFC", "Agrupador", "Segmento", "SubSegmento", "Sucursal", "Asesor", "Abreviacion", "Status",
           "Direccion", "Colonia", "CP", "Poblacion", "Suma de Parque Vehicular", "Suma de Camiones", "Suma de PotImpMensual",
           "Suma de VtaUltMes", "Suma de VtaU365", "Suma de SaldoVig", "Suma de Saldo Venc", "Suma de SaldoTot"]
    base = ["PRUEBA_C9001", " PRUEBA_Uno_x000D_\nSA ", "N/A", None, "TYCMORS", "GRANDES TRANSPORTISTAS", "PRUEBA_SUC1", None, "NULL", "Activo",
            "Calle 1", "Centro", 83000, "PRUEBA Ciudad 1", 25, 3, 1000.5, 0, 12, 1, 2, 3]
    filas = [[9001, *base], ["9001", *base], [None, *base], ["PRUEBA_9002", *base[:12], "01234", *base[13:]],
             ["Total general", *[None] * 22]]
    ruta = tmp_path / "PRUEBA_CRM.xlsx"
    wb = openpyxl.Workbook()
    for f in [enc, *filas]:
        wb.active.append(f)
    wb.save(ruta)
    entrar(pagina, BASE_URL, usuarios["admin"])
    web = subir_crm(pagina, ruta)
    assert len(web) == 2 and web == filas_crm_script(ruta)
    assert "Más del 5%" in pagina.inner_text("#resumen-carga")
    conf = pagina.get_by_role("button", name="Confirmar carga")
    assert conf.is_disabled()
    pagina.check("#crm-completo")
    assert conf.is_enabled()
    pagina.get_by_role("button", name="Cancelar").click()
    pagina.wait_for_selector("text=Carga cancelada")
    assert not pagina.errores


# ---------------------------------------------------------------- E5: pendientes visuales
@pytest.mark.parametrize("ancho", [1440, 390])
def test_e5_tablero(navegador, servidor, usuarios, ancho):
    ctx = navegador.new_context(viewport={"width": ancho, "height": 900}, locale="es-MX")
    pg = ctx.new_page()
    entrar(pg, BASE_URL, usuarios["direccion"])
    pg.locator("#otros-fuentes").wait_for(timeout=30000)
    sobra = "(id) => { const c = document.querySelector(`section[aria-labelledby=${id}] table`).parentElement; return c.scrollWidth - c.clientWidth; }"
    assert pg.evaluate(sobra, "seg-t") <= 1
    if ancho > 1000:
        assert pg.evaluate(sobra, "sub-t") <= 1
    else:
        bajos = pg.evaluate("""() => [...document.querySelectorAll('.menu a, .btn-salir, select, .liga-cuentas')]
          .filter((n) => n.offsetParent && n.getBoundingClientRect().height < 43.5).map((n) => n.className || n.tagName)""")
        assert not bajos, bajos
    # F2 en vista Año: 'sin datos' solo antes de D-82; desde dic 2026 un mes cargado siempre trae número.
    r = pg.evaluate("""async () => { const { sb } = await import('./js/supabase.js');
      return (await sb.rpc('tablero_resumen')).data; }""")
    f2 = next(f for f in r["pilar"]["fuentes"] if f["fuente"] == "F2")
    cargados = {(m["anio"], m["mes"]) for f in r["pilar"]["fuentes"] for m in f["meses"] if m["piezas"] is not None}
    vacios = [m for m in f2["meses"] if m["piezas"] is None
              and not ((m["anio"], m["mes"]) >= (2026, 12) and (m["anio"], m["mes"]) in cargados)]
    pg.locator("#fu-F2-anio").click()
    textos = pg.locator("#fu-F2-g svg text").all_text_contents()
    assert textos.count("sin datos") == len(vacios)
    ctx.close()
