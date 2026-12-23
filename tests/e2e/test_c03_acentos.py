"""C03-E1 · Acentos y ñ (D-79): ninguna pantalla muestra doble codificación.

Recorre Tablero, Agenda, Clientes, ficha, Registrar interacción (con "Objetivo de hoy"), Incorporación,
Negociaciones y Admin con el rol que le toca a cada una, espera a que carguen y revisa el texto visible.
Los caracteres buscados se escriben SOLO como escapes (\\u00c3, \\u00c2).
"""
from __future__ import annotations

import re
from urllib.parse import urlencode

import pytest

from utiles_e2e import BASE_URL, _rest, entrar

PATRON = re.compile("[\u00c3\u00c2].", re.S)
OBJETIVO = "Entender por qu\u00e9 baj\u00f3 su compra y recuperar el volumen"


def _texto_cargado(pg, selector: str) -> str:
    """Espera la pantalla (selector + sin indicador de carga) y regresa el texto visible."""
    pg.wait_for_selector(selector, timeout=30000)
    pg.wait_for_load_state("networkidle")
    # Sin wait_for_function: la CSP de la app (sin 'unsafe-eval') lo bloquea.
    for _ in range(300):
        if pg.locator(".cargando").count() == 0:
            break
        pg.wait_for_timeout(100)
    else:
        raise AssertionError(f"La pantalla no terminó de cargar ({selector})")
    return pg.evaluate("document.body.innerText")


def _sin_doble_codificacion(pg, pantalla: str, texto: str) -> None:
    m = PATRON.search(texto)
    assert not m, f"{pantalla}: '{texto[max(0, m.start() - 30):m.end() + 30]}'".encode("unicode_escape").decode()
    assert not pg.errores, f"{pantalla}: {pg.errores}"


def _ir(pg, ruta: str, selector: str, pantalla: str) -> str:
    pg.goto(BASE_URL + ruta)
    texto = _texto_cargado(pg, selector)
    _sin_doble_codificacion(pg, pantalla, texto)
    return texto


def test_patron_detectaria_el_error():
    danado = OBJETIVO.encode("utf-8").decode("cp1252")
    assert PATRON.search(danado) and not PATRON.search(OBJETIVO)


def test_edn_celular_sin_doble_codificacion(movil, usuarios, adm):
    entrar(movil, BASE_URL, usuarios["edn"])
    texto = _texto_cargado(movil, "text=Hoy te toca")
    _sin_doble_codificacion(movil, "Tablero/Agenda EDN", texto)
    assert "Hoy te toca" in texto

    _ir(movil, "/#/clientes", "#buscar, table, .tarjeta, .vacio, input", "Clientes (EDN)")
    t = _ir(movil, "/#/clientes/PRUEBA_1001", "text=PRUEBA_Transportes Uno", "Ficha (EDN)")
    assert "PRUEBA_Transportes Uno" in t

    # Objetivo de hoy: desde un renglón de la agenda que traiga objetivo, si lo hay.
    movil.goto(BASE_URL + "/#/tablero")
    _texto_cargado(movil, "text=Hoy te toca")
    renglones = movil.locator("a.tarea[href*='objetivo=']")
    if renglones.count():
        renglones.first.click()
        t = _texto_cargado(movil, "text=Objetivo de hoy:")
        _sin_doble_codificacion(movil, "Interacción desde agenda", t)

    # Siempre: con ?objetivo= en la URL (el caso visto en producción: "qué bajó").
    pid = _rest(adm, "GET", "prospectos?select=id&empresa=eq.PRUEBA_Carga Pesada Norte").json()[0]["id"]
    q = urlencode({"prospecto": pid, "objetivo": OBJETIVO})
    t = _ir(movil, f"/#/interaccion?{q}", "text=Objetivo de hoy:", "Registrar interacción")
    assert OBJETIVO in t
    assert "Registrar interacci\u00f3n" in t


def test_direccion_escritorio_sin_doble_codificacion(pagina, usuarios):
    entrar(pagina, BASE_URL, usuarios["direccion"])
    t = _texto_cargado(pagina, "text=Llanta Cami\u00f3n total")
    _sin_doble_codificacion(pagina, "Tablero (direcci\u00f3n)", t)
    assert "Proyecto Pilar 1 \u00b7 De d\u00f3nde salen" in t
    assert "A\u00f1o" in t or "a\u00f1o" in t

    _ir(pagina, "/#/clientes", "table", "Clientes")
    _ir(pagina, "/#/clientes/PRUEBA_1001", "text=PRUEBA_Transportes Uno", "Ficha")
    t = _ir(pagina, "/#/incorporacion", ".lista, .vacio", "Incorporaci\u00f3n")
    assert "Incorporaci\u00f3n de clientes" in t
    t = _ir(pagina, "/#/negociaciones", "h1", "Negociaciones")
    assert "Operaciones en negociaci\u00f3n" in t


def test_puente_agenda_e_interaccion_sin_doble_codificacion(pagina, usuarios, adm):
    entrar(pagina, BASE_URL, usuarios["puente"])
    _ir(pagina, "/#/agenda", "text=Agenda de hoy", "Agenda (puente)")
    pagina.select_option("#quien", "equipo")
    pagina.wait_for_selector(".grupo, .vacio", timeout=30000)
    _sin_doble_codificacion(pagina, "Agenda del equipo", _texto_cargado(pagina, ".grupo, .vacio"))

    pid = _rest(adm, "GET", "prospectos?select=id&empresa=eq.PRUEBA_Carga Pesada Norte").json()[0]["id"]
    q = urlencode({"prospecto": pid, "objetivo": OBJETIVO})
    t = _ir(pagina, f"/#/interaccion?{q}", "text=Objetivo de hoy:", "Registrar interacci\u00f3n (puente)")
    assert OBJETIVO in t


def test_admin_sin_doble_codificacion(pagina, usuarios):
    entrar(pagina, BASE_URL, usuarios["admin"])
    _sin_doble_codificacion(pagina, "Tablero (admin)", _texto_cargado(pagina, "h1"))
    t = _ir(pagina, "/#/admin", "#cargas", "Admin")
    assert "Administraci\u00f3n" in t
    _ir(pagina, "/#/agenda", "text=Agenda de hoy", "Agenda (admin)")


@pytest.mark.parametrize("rol", ["comercial", "negociacion", "coord_ca"])
def test_otros_roles_tablero_sin_doble_codificacion(pagina, usuarios, rol):
    entrar(pagina, BASE_URL, usuarios[rol])
    _sin_doble_codificacion(pagina, f"Tablero ({rol})", _texto_cargado(pagina, "h1"))
