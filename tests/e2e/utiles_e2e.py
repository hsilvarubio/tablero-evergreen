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


def sembrar_listas(adm, usuarios) -> None:
    """Renglones PRUEBA_ para las listas de Agenda, Incorporación y Negociaciones (los borra limpiar())."""
    from datetime import date, datetime, timedelta, timezone

    h, rep = {"Prefer": "return=minimal"}, {"Prefer": "return=representation"}
    uid = {r: _rest(adm, "GET", "perfiles", params={"select": "id", "correo": f"eq.{usuarios[r]}"}).json()[0]["id"]
           for r in ("edn", "puente")}
    hace = lambda d: (datetime.now(timezone.utc) - timedelta(days=d)).isoformat()  # noqa: E731
    ejecutiva = _rest(adm, "GET", "ejecutivas_negociacion?select=clave&limit=1").json()[0]["clave"]
    casos = [("PRUEBA_L1 Transportes con un nombre bastante largo del Norte", {"etapa": "presentacion"}),
             ("PRUEBA_L2 Cotizacion", {"etapa": "propuesta", "prop_estatus": "cotizacion_enviada", "prop_estatus_en": hace(10),
                                       "fecha_etapa": hace(10), "proxima_accion": "Llamar a compras",
                                       "proxima_fecha": date.today().isoformat()}),
             ("PRUEBA_L3 Pausado", {"etapa": "presentacion", "estado": "pausado", "motivo_estado": "PRUEBA espera de presupuesto"})]
    for nombre, exp in casos:
        p = _rest(adm, "POST", "prospectos", headers=rep, json={"empresa": nombre, "ciudad": "PRUEBA Ciudad 1", "origen": "evergreen",
                  "tipo": "Prospecto", "subsegmento_estimado": "GRANDES TRANSPORTISTAS", "unidades": 50, "zona": "PRUEBA_Z1"}).json()[0]
        k = _rest(adm, "POST", "cuentas", headers=rep, json={"prospecto_id": p["id"], "nombre": nombre, "zona": "PRUEBA_Z1",
                  "subsegmento": "GRANDES TRANSPORTISTAS", "edn_id": uid["edn"], "ciudad": "PRUEBA Ciudad 1"}).json()[0]
        _rest(adm, "POST", "expedientes", headers=h, json={"cuenta_id": k["id"], "edn_id": uid["edn"], "responsable_id": uid["puente"],
              "primer_contacto_en": (date.today() - timedelta(days=20)).isoformat(), **exp})
        _rest(adm, "POST", "tripartitas", headers=h, json={"cuenta_id": k["id"], "fecha": (date.today() - timedelta(days=1)).isoformat(),
              "edn_id": uid["edn"], "ejecutiva": ejecutiva})
        _rest(adm, "POST", "negociaciones", headers=h, json={"cuenta_id": k["id"], "cliente_texto": nombre, "volumen_llantas": 40,
              "responsable_id": uid["puente"], "contacto": "PRUEBA Lic. Compras", "estatus": "en_negociacion",
              "ultimo_movimiento": hace(9), "notas": "PRUEBA nota"})


def entrar(page, base_url, correo, esperar_app=True):
    page.goto(base_url + "/")
    page.fill("#correo", correo)
    page.fill("#password", os.environ["PRUEBAS_PASSWORD"])
    page.click("button[type=submit]")
    if esperar_app:
        page.wait_for_selector("nav[aria-label='Menú principal']", timeout=15000)




def subir_crm(page, ruta) -> list[dict]:
    """Lee un archivo del CRM en Admin hasta el resumen y regresa los renglones que la página mandó a la base."""
    import json

    filas: list[dict] = []
    page.on("request", lambda r: filas.extend(json.loads(r.post_data)["p_filas"]) if "/rpc/carga_lote" in r.url and r.method == "POST" else None)
    page.goto(BASE_URL + "/#/admin")
    page.wait_for_selector("#cargas")
    page.select_option("#carga-tipo", "clientes")
    page.set_input_files("#carga-archivo", str(ruta))
    page.get_by_role("button", name="Leer archivo").click()
    page.wait_for_selector("#resumen-carga, #cargas .error", timeout=240000)
    assert page.locator("#cargas .error").count() == 0, page.inner_text("#cargas .error")
    return filas


def filas_crm_script(ruta) -> list[dict]:
    """Lo que escribiría scripts/cargar_datos.py con el mismo archivo (sin conectarse a nada)."""
    from pathlib import Path

    from cargar_datos import Carga, SinBase

    return Carga(SinBase(), "seco").clientes(Path(ruta))
