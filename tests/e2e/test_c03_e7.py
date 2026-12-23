"""C03-E7 · Ajustes menores en pantalla: "Con saldo vencido" desde $100 (D-71), puesto en la ficha (D-72),
"Clientes con venta" a los mismos días hábiles (D-78) y diseño de las tarjetas de fuentes del Tablero.

Clientes sintéticos PRUEBA_E7_* (y sus contactos) se crean aquí y se borran al final.
Sin wait_for_function: la CSP de la app (sin 'unsafe-eval') lo bloquea; se espera desde Python.
"""
from __future__ import annotations

import re

import pytest

from utiles_e2e import BASE_URL, _rest, entrar

H = {"Prefer": "return=minimal"}
CLIENTES = {"PRUEBA_E7_V1": 1, "PRUEBA_E7_V99": 99.99, "PRUEBA_E7_V100": 100}


def _borrar(adm):
    _rest(adm, "DELETE", "contactos_crm?sisflota_folio=like.PRUEBA\\_E7*", headers=H)
    _rest(adm, "DELETE", "clientes?id_crm=like.PRUEBA\\_E7\\_*", headers=H)


@pytest.fixture(scope="module")
def clientes_e7(adm, usuarios):
    _borrar(adm)
    _rest(adm, "POST", "clientes", headers=H, json=[
        {"id_crm": k, "cuenta": f"{k}_CTA", "cliente": f"{k} Transportes", "segmento": "TYCMORS",
         "subsegmento": "GRANDES TRANSPORTISTAS", "sucursal": "PRUEBA_SUC1", "camiones": 20, "zona": "PRUEBA_Z1",
         "saldo_vigente": 0, "saldo_vencido": v, "saldo_total": v} for k, v in CLIENTES.items()])
    _rest(adm, "POST", "contactos_crm", headers=H, json=[
        {"sisflota_folio": "PRUEBA_E7_SF", "cont_folio": "1", "cuenta": "PRUEBA_E7_V1_CTA",
         "contacto": "PRUEBA_E7 Laura Contacto", "puesto": "PRUEBA_Jefa de flota", "celular": "5500000000"}])
    yield list(CLIENTES)
    _borrar(adm)


def _cargado(pg, selector: str, espera_ms: int = 30000) -> str:
    pg.wait_for_selector(selector, timeout=espera_ms)
    pg.wait_for_load_state("networkidle")
    for _ in range(300):
        if pg.locator(".cargando").count() == 0:
            break
        pg.wait_for_timeout(100)
    else:
        raise AssertionError(f"La pantalla no terminó de cargar ({selector})")
    return pg.evaluate("document.body.innerText")


# ---------------------------------------------------------------- D-71 · ficha
def test_marca_de_la_base_coincide(adm, clientes_e7):
    filas = _rest(adm, "GET", "clientes?select=id_crm,con_saldo_vencido&id_crm=like.PRUEBA\\_E7\\_*").json()
    assert {f["id_crm"]: f["con_saldo_vencido"] for f in filas} == \
        {"PRUEBA_E7_V1": False, "PRUEBA_E7_V99": False, "PRUEBA_E7_V100": True}


@pytest.mark.parametrize("id_crm, marca", [("PRUEBA_E7_V1", False), ("PRUEBA_E7_V99", False), ("PRUEBA_E7_V100", True)])
def test_ficha_con_saldo_vencido_desde_100(pagina, usuarios, clientes_e7, id_crm, marca):
    entrar(pagina, BASE_URL, usuarios["direccion"])
    pagina.goto(f"{BASE_URL}/#/clientes/{id_crm}")
    t = _cargado(pagina, f"text={id_crm} Transportes")
    assert ("Con saldo vencido" in t) is marca, id_crm
    assert not pagina.errores, pagina.errores


def test_edn_ve_marca_sin_monto(pagina, usuarios, clientes_e7):
    entrar(pagina, BASE_URL, usuarios["edn"])
    pagina.goto(f"{BASE_URL}/#/clientes/PRUEBA_E7_V100")
    t = _cargado(pagina, "text=PRUEBA_E7_V100 Transportes")
    assert "Con saldo vencido" in t
    assert "vencido $" not in t  # D-25: el EDN no ve el monto


# ---------------------------------------------------------------- D-72 · puesto en la ficha
def test_ficha_muestra_puesto_del_contacto(pagina, usuarios, clientes_e7):
    entrar(pagina, BASE_URL, usuarios["direccion"])
    pagina.goto(f"{BASE_URL}/#/clientes/PRUEBA_E7_V1")
    t = _cargado(pagina, "text=PRUEBA_E7 Laura Contacto")
    assert "PRUEBA_E7 Laura Contacto · PRUEBA_Jefa de flota" in t


def test_interaccion_ofrece_contacto_con_puesto(pagina, usuarios, clientes_e7):
    entrar(pagina, BASE_URL, usuarios["edn"])
    pagina.goto(f"{BASE_URL}/#/interaccion?id_crm=PRUEBA_E7_V1")
    _cargado(pagina, "text=PRUEBA_E7_V1 Transportes")
    opciones = pagina.locator("option").all_inner_texts()
    assert "PRUEBA_E7 Laura Contacto · PRUEBA_Jefa de flota" in opciones, opciones
    sel = pagina.locator("select:has(option:text-is('PRUEBA_E7 Laura Contacto · PRUEBA_Jefa de flota'))")
    sel.select_option(label="PRUEBA_E7 Laura Contacto · PRUEBA_Jefa de flota")
    assert pagina.input_value("#c-puesto") == "PRUEBA_Jefa de flota"


# ---------------------------------------------------------------- Tablero: diseño y D-78
@pytest.fixture()
def tablero(pagina, usuarios):
    entrar(pagina, BASE_URL, usuarios["direccion"])
    pagina.goto(f"{BASE_URL}/#/tablero")
    texto = _cargado(pagina, ".cabeza-fuente", espera_ms=60000)
    return pagina, texto


def test_tres_tarjetas_con_selector_en_la_linea_del_titulo(tablero):
    pg, _ = tablero
    cabezas = pg.locator(".cabeza-fuente")
    assert cabezas.count() == 3
    for i in range(3):
        cab = cabezas.nth(i)
        h2 = cab.locator("h2").bounding_box()
        tl = cab.locator("[role=tablist]").bounding_box()
        nombre = cab.locator("h2").inner_text()
        # Misma línea: el tablist empieza antes de que termine el h2 (verticalmente) y está a su derecha.
        assert tl["y"] < h2["y"] + h2["height"] and h2["y"] < tl["y"] + tl["height"], (nombre, h2, tl)
        assert tl["x"] >= h2["x"] + h2["width"] - 1, (nombre, h2, tl)
        assert abs(tl["y"] - h2["y"]) < 24, (nombre, h2, tl)
    # Las tres cabezas a la misma altura del renglón de tarjetas (se ven iguales).
    ys = [cabezas.nth(i).bounding_box()["y"] for i in range(3)]
    assert max(ys) - min(ys) < 2, ys


def test_etiqueta_ultimo_dia_no_rebasa_la_grafica(tablero):
    pg, _ = tablero
    for f in ("F1", "F2", "F3"):
        sv = pg.locator(f"#fu-{f}-g svg")
        caja = sv.bounding_box()
        textos = sv.locator("text", has_text="día ")
        assert textos.count() == 3, f
        for j in range(3):
            b = textos.nth(j).bounding_box()
            assert b["x"] >= caja["x"] - 0.5 and b["x"] + b["width"] <= caja["x"] + caja["width"] + 0.5, \
                (f, textos.nth(j).inner_text(), b, caja)
        assert textos.nth(2).get_attribute("text-anchor") == "end", f


def test_etiqueta_ultimo_dia_tambien_tras_cambiar_de_vista(tablero):
    pg, _ = tablero
    pg.click("#fu-F3-anio")
    pg.click("#fu-F3-mes")
    sv = pg.locator("#fu-F3-g svg")
    caja = sv.bounding_box()
    b = sv.locator("text", has_text="día ").nth(2).bounding_box()
    assert b["x"] + b["width"] <= caja["x"] + caja["width"] + 0.5


def test_clientes_con_venta_dice_dias_habiles_en_mes_abierto(tablero, adm):
    pg, texto = tablero
    dia = pg.locator("#datos-al").inner_text()
    # Dev: ventas al 21 dic 2026 → mes abierto, día hábil 18.
    if "Día hábil" not in dia:
        pytest.skip("Sin aviso de datos")
    m = re.search(r"Día hábil (\d+) de (\d+)", dia)
    n, total = int(m.group(1)), int(m.group(2))
    if n >= total:
        pytest.skip("El mes del Tablero ya cerró")
    kpi = pg.locator(".kpi", has_text="Clientes con venta").first.inner_text().replace("\u00a0", " ")
    assert f"(a {n} días hábiles)" in kpi or (n == 1 and "(a 1 día hábil)" in kpi), kpi
    # Tarjetas F1 y F3 también (F2 muestra cuentas nuevas).
    for f in ("F1", "F3"):
        t = pg.locator(f"section[aria-labelledby='fu-{f}-t']").inner_text().replace("\u00a0", " ")
        assert "Clientes con venta" in t and "días hábiles" in t, (f, t)
    assert not pg.errores, pg.errores
