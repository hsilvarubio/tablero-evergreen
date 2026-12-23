"""Utilerías e2e compartidas (sin fixtures)."""
from __future__ import annotations

import os

BASE_URL = "http://localhost:8080"


def _rest(adm, metodo, ruta, **kw):
    r = adm.s.request(metodo, f"{adm.rest}/{ruta}", **kw)
    assert r.status_code < 300, f"{metodo} {ruta}: {r.status_code} {r.text[:300]}"
    return r


def sql_dev(consulta: str, params=None, filas: bool = False):
    """SQL directo contra la base de DESARROLLO (postgres, sin RLS). Solo para sembrar y limpiar lo que la API de
    service_role no alcanza. Se niega si DB_URL_DEV no apunta al proyecto de desarrollo."""
    import sys
    from pathlib import Path

    import psycopg

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    from comun import REF_DEV, ref_de_db_url

    url = os.environ.get("DB_URL_DEV")
    if not url or ref_de_db_url(url) != REF_DEV:
        raise RuntimeError("DB_URL_DEV no apunta al proyecto de desarrollo")
    with psycopg.connect(url, autocommit=True, connect_timeout=15) as cn:
        cur = cn.execute(consulta, params)
        return cur.fetchall() if filas else cur.rowcount


def _borrar_rest_o_sql(adm, ruta: str, sql: str) -> None:
    """DELETE por la API (service_role); si la tabla no le da permiso a service_role (401/403), por SQL directo."""
    r = adm.s.request("DELETE", f"{adm.rest}/{ruta}", headers={"Prefer": "return=minimal"})
    if r.status_code in (401, 403):
        sql_dev(sql)
        return
    assert r.status_code < 300, f"DELETE {ruta}: {r.status_code} {r.text[:300]}"


def limpiar(adm):
    """Borra todos los datos sintéticos PRUEBA_ (no toca datos reales)."""
    h = {"Prefer": "return=minimal"}
    pruebas = adm.s.get(f"{adm.rest}/perfiles", params={"select": "id", "correo": "like.prueba_*@pruebas.llyasa.com"}).json()
    ids = ",".join(p["id"] for p in pruebas)
    _rest(adm, "DELETE", "cuentas?nombre=like.PRUEBA\\_*", headers=h)
    _rest(adm, "DELETE", "negociaciones?cliente_texto=like.PRUEBA\\_*", headers=h)
    _rest(adm, "DELETE", "solicitudes_correccion?id_crm=like.PRUEBA\\_*", headers=h)
    # C03-E8: bitácora de cambios (el disparador solo deja borrar PRUEBA_), contactos de la beta y Abreviaciones PRUEBA_.
    _borrar_rest_o_sql(adm, "cambios_crm?id_crm=like.PRUEBA\\_*", r"delete from public.cambios_crm where id_crm like 'PRUEBA\_%'")
    _borrar_rest_o_sql(adm, "contactos_beta?cuenta=like.PRUEBA\\_*", r"delete from public.contactos_beta where cuenta like 'PRUEBA\_%'")
    _borrar_rest_o_sql(adm, "edn_abreviacion?abreviacion=like.PRUEBA\\_*",
                       r"delete from public.edn_abreviacion where abreviacion like 'PRUEBA\_%'")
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


