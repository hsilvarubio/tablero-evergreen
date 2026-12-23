"""Galería C-04 (solo dev, local): python -m pytest tests/e2e/guiones/galeria_c04.py -q
Las capturas (.png) no se versionan: pueden mostrar clientes de dev."""
import os
from pathlib import Path

import pytest

from utiles_e2e import BASE_URL, entrar, sembrar_listas

DESTINO = Path(os.environ.get("GALERIA_C04") or Path(__file__).resolve().parents[3] / "galeria" / "C-04")
RUTAS = {"clientes": "#/clientes", "agenda": "#/agenda", "incorporacion": "#/incorporacion", "negociaciones": "#/negociaciones",
         "cuentas-nuevas": "#/cuentas-nuevas?fuente=F2&lista=todas", "sin-edn": "#/sin-edn"}


@pytest.fixture(scope="module")
def listas(adm, usuarios):
    sembrar_listas(adm, usuarios)


def _cargada(pg):
    pg.wait_for_function("""() => !document.querySelector('.cargando') &&
      document.querySelector('.lista tbody tr, .tarjeta-lista, .kanban .ficha, a.tarea')""", timeout=30000)
    pg.wait_for_load_state("networkidle")


@pytest.mark.parametrize("ancho", [1440, 1024, 390])
def test_galeria_e3(navegador, servidor, usuarios, listas, ancho):
    DESTINO.mkdir(parents=True, exist_ok=True)
    ctx = navegador.new_context(viewport={"width": ancho, "height": 900}, locale="es-MX")
    pg = ctx.new_page()
    fallas = []
    pg.on("pageerror", lambda e: fallas.append(str(e)))
    entrar(pg, BASE_URL, usuarios["admin"])
    for nombre, ruta in RUTAS.items():
        for vista in ("tabla", "tarjetas"):
            pg.goto(f"{BASE_URL}/{ruta}")
            pg.locator(".vista-lista").first.wait_for(timeout=20000)
            _cargada(pg)
            pg.locator(f".vista-lista [data-vista={vista}]").first.click()
            _cargada(pg)
            pg.screenshot(path=str(DESTINO / f"E3-{nombre}-{ancho}-{vista}.png"))
            sobra = pg.evaluate("""() => [document.documentElement.scrollWidth - innerWidth,
              Math.max(0, ...[...document.querySelectorAll('.tabla-caja,.kanban-caja')].map((t) => t.scrollWidth - t.clientWidth))]""")
            print(ancho, nombre, vista, "sobra página/caja:", sobra)
    ctx.close()
    assert not fallas
