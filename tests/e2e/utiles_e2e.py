"""Utilerías e2e compartidas (sin fixtures)."""
from __future__ import annotations

import os

BASE_URL = "http://localhost:8080"


def _rest(adm, metodo, ruta, **kw):
    r = adm.s.request(metodo, f"{adm.rest}/{ruta}", **kw)
    assert r.status_code < 300, f"{metodo} {ruta}: {r.status_code} {r.text[:300]}"
    return r


def limpiar(adm):
    """Borra todos los datos sintéticos PRUEBA_ (no toca datos reales)."""
    h = {"Prefer": "return=minimal"}
    pruebas = adm.s.get(f"{adm.rest}/perfiles", params={"select": "id", "correo": "like.prueba_*@pruebas.llyasa.com"}).json()
    ids = ",".join(p["id"] for p in pruebas)
    _rest(adm, "DELETE", "cuentas?nombre=like.PRUEBA\\_*", headers=h)
    _rest(adm, "DELETE", "negociaciones?cliente_texto=like.PRUEBA\\_*", headers=h)
    _rest(adm, "DELETE", "solicitudes_correccion?id_crm=like.PRUEBA\\_*", headers=h)
    _rest(adm, "DELETE", "prospectos?empresa=like.PRUEBA\\_*", headers=h)
    _rest(adm, "DELETE", "ventas?idcliente=like.PRUEBA\\_*", headers=h)
    _rest(adm, "DELETE", "clientes?id_crm=like.PRUEBA\\_*", headers=h)
    _rest(adm, "DELETE", "regiones?sucursal=like.PRUEBA\\_*", headers=h)
    _rest(adm, "DELETE", "sucursales?sucursal=like.PRUEBA\\_*", headers=h)
    if ids:
        _rest(adm, "DELETE", f"interacciones?usuario_id=in.({ids})", headers=h)
        _rest(adm, "DELETE", f"semanas_campo?usuario_id=in.({ids})", headers=h)


def entrar(page, base_url, correo, esperar_app=True):
    page.goto(base_url + "/")
    page.fill("#correo", correo)
    page.fill("#password", os.environ["PRUEBAS_PASSWORD"])
    page.click("button[type=submit]")
    if esperar_app:
        page.wait_for_selector("nav[aria-label='Menú principal']", timeout=15000)


