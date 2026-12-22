"""Fixtures e2e: usuarios PRUEBA_ por rol (Auth real de dev) y datos sintéticos PRUEBA_ que se borran al final."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "scripts"))

PREFIJO = "PRUEBA_"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from utiles_e2e import _rest, limpiar  # noqa: E402


def _admin():
    from crear_usuarios import Admin

    url, llave = os.environ.get("SUPABASE_URL_DEV"), os.environ.get("SUPABASE_SERVICE_KEY_DEV")
    if not url or not llave:
        pytest.skip("Sin credenciales de dev")
    return Admin(url, llave)


@pytest.fixture(scope="session")
def adm():
    a = _admin()
    r = a.s.get(f"{a.rest}/perfiles", params={"select": "id", "limit": 1})
    if r.status_code != 200:
        pytest.skip("El esquema del CRM aún no está aplicado en dev")
    return a


@pytest.fixture(scope="session")
def usuarios(adm):
    """{rol: correo} de los usuarios PRUEBA_ (contraseña en PRUEBAS_PASSWORD, fijada en esta corrida)."""
    from crear_usuarios import usuarios_prueba

    correos = usuarios_prueba(adm)
    limpiar(adm)
    h = {"Prefer": "return=minimal,resolution=merge-duplicates"}
    # Zona PRUEBA_Z1 con una sucursal, un cliente TYCMORS con saldo y un prospecto del Top.
    _rest(adm, "POST", "sucursales?on_conflict=sucursal", headers=h,
          json=[{"sucursal": "PRUEBA_SUC1", "ciudad": "PRUEBA Ciudad 1", "en_proyecto": True, "zona": "PRUEBA_Z1"},
                {"sucursal": "PRUEBA_SUC2", "ciudad": "PRUEBA Ciudad 2", "en_proyecto": True, "zona": "PRUEBA_Z2"}])
    _rest(adm, "POST", "regiones?on_conflict=sucursal", headers=h,
          json=[{"sucursal": "PRUEBA_SUC1", "region": "LLYASA", "zona": "PRUEBA ZONA", "plaza": "PRUEBA PLAZA 1"},
                {"sucursal": "PRUEBA_SUC2", "region": "LLYASA", "zona": "PRUEBA ZONA", "plaza": "PRUEBA PLAZA 2"}])
    _rest(adm, "POST", "clientes", headers={"Prefer": "return=minimal"}, json=[
        {"id_crm": "PRUEBA_1001", "cuenta": "PRUEBA_C1001", "cliente": "PRUEBA_Transportes Uno", "segmento": "TYCMORS",
         "subsegmento": "GRANDES TRANSPORTISTAS", "sucursal": "PRUEBA_SUC1", "camiones": 85,
         "saldo_vigente": 1000, "saldo_vencido": 500, "saldo_total": 1500},
        {"id_crm": "PRUEBA_2001", "cuenta": "PRUEBA_C2001", "cliente": "PRUEBA_Fletes Dos", "segmento": "TYCMORS",
         "subsegmento": "MEDIANOS TRANSPORTISTAS", "sucursal": "PRUEBA_SUC2", "camiones": 30,
         "saldo_vigente": 0, "saldo_vencido": 0, "saldo_total": 0}])
    _rest(adm, "POST", "prospectos", headers={"Prefer": "return=minimal"}, json=[
        {"empresa": "PRUEBA_Carga Pesada Norte", "ciudad": "PRUEBA Ciudad 1", "subsegmento_estimado": "MACRO TRANSPORTISTAS",
         "en_top": True, "lugar_top": 1, "tipo": "Prospecto", "origen": "evergreen", "unidades": 120}])
    _rest(adm, "POST", "rpc/recalcular_zonas", json={})
    yield correos
    limpiar(adm)


@pytest.fixture(scope="session")
def navegador():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture()
def pagina(navegador, servidor):
    ctx = navegador.new_context(viewport={"width": 1440, "height": 900}, locale="es-MX")
    pg = ctx.new_page()
    pg.errores = []
    pg.on("pageerror", lambda e: pg.errores.append(str(e)))
    yield pg
    ctx.close()


@pytest.fixture()
def movil(navegador, servidor):
    ctx = navegador.new_context(viewport={"width": 390, "height": 844}, locale="es-MX", is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.errores = []
    pg.on("pageerror", lambda e: pg.errores.append(str(e)))
    yield pg
    ctx.close()
