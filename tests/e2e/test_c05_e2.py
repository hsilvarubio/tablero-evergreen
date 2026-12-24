"""C05-E2 · CRM beta de solo lectura (D-87): por la API real y en pantalla. Sustituye a test_c03_e8.py (edición en la ficha).

Clientes sintéticos PRUEBA_L_* que se borran al final. Sin wait_for_function: la CSP de la app lo bloquea.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

import pytest
import requests

from test_d35_api import SENSIBLES, Cliente, _llave_publica, _llaves
from utiles_e2e import BASE_URL, _rest, entrar, sql_dev

H = {"Prefer": "return=minimal"}
A, B = "PRUEBA_L_A", "PRUEBA_L_B"  # A: zona del EDN de prueba, sin asignar · B: otra zona, suyo por Abreviacion
ABR, LAURA, OTRA = "PRUEBA_L_ABR", "PRUEBA_L Laura Contacto", "PRUEBA_L Otra Persona"
AVISO = "Los datos vienen del CRM Llyasa. Para corregirlos, solicítalo en el CRM."
ROLES = ["admin", "direccion", "comercial", "puente", "negociacion", "edn", "coord_ca"]
RPC = {
    "editar_cliente": {"p_id_crm": A, "p_campos": {"camiones": "1"}},
    "guardar_contacto": {"p_id_crm": A, "p_contacto_id": None, "p_datos": {"nombre": "PRUEBA_L X"}},
    "baja_contacto": {"p_id_crm": A, "p_contacto_id": "crm:PRUEBA_L_SF:1"},
    "marcar_cambios_enviados": {"p_ids": []},
    "conciliar_cambios_crm": {"p_simular": True},
    "catalogos_edicion": {},
    "puede_editar": {"p_id_crm": A, "p_campo": "camiones"},
}


def _borrar(adm):
    _rest(adm, "DELETE", "cuentas?nombre=like.PRUEBA\\_L\\_*", headers=H)
    sql_dev(r"delete from public.contactos_beta where cuenta like 'PRUEBA\_L\_%'")
    sql_dev(r"delete from public.edn_abreviacion where abreviacion like 'PRUEBA\_L\_%'")
    _rest(adm, "DELETE", "contactos_crm?sisflota_folio=like.PRUEBA\\_L\\_*", headers=H)
    _rest(adm, "DELETE", "clientes?id_crm=like.PRUEBA\\_L\\_*", headers=H)


@pytest.fixture(scope="module")
def datos(adm, usuarios):
    _borrar(adm)
    edn = _rest(adm, "GET", f"perfiles?select=id&correo=eq.{usuarios['edn']}").json()[0]["id"]
    base = {"segmento": "TYCMORS", "subsegmento": "GRANDES TRANSPORTISTAS", "camiones": 24, "parque_vehicular": 24, "cp": "83000",
            "direccion": "PRUEBA CALLE 1", "poblacion": "PRUEBA POBLACION", "saldo_vigente": 0, "saldo_vencido": 900, "saldo_total": 900}
    _rest(adm, "POST", "clientes", headers=H, json=[
        {"id_crm": A, "cuenta": f"{A}_CTA", "cliente": f"{A} Transportes", "abreviacion": None, "sucursal": "PRUEBA_SUC1", "zona": "PRUEBA_Z1", **base},
        {"id_crm": B, "cuenta": f"{B}_CTA", "cliente": f"{B} Fletes", "abreviacion": ABR, "sucursal": "PRUEBA_SUC2", "zona": "PRUEBA_Z2", **base}])
    _rest(adm, "POST", "contactos_crm", headers=H, json=[
        {"sisflota_folio": "PRUEBA_L_SF", "cont_folio": "1", "cuenta": f"{A}_CTA", "contacto": LAURA, "puesto": "PRUEBA_Jefa de flota", "celular": "5500000000"}])
    sql_dev("insert into public.edn_abreviacion (abreviacion, perfil_id) values (%s, %s)", (ABR, edn))
    sql_dev("insert into public.contactos_beta (cuenta, nombre) values (%s, 'PRUEBA_L Pedro Beta')", (f"{A}_CTA",))
    yield
    _borrar(adm)


def _foto():
    return sql_dev(r"select (select md5(string_agg(c::text, '|' order by id_crm)) from public.clientes c where id_crm like 'PRUEBA\_L\_%'), "
                   r"(select md5(string_agg(k::text, '|')) from public.contactos_crm k where cuenta like 'PRUEBA\_L\_%'), "
                   r"(select md5(string_agg(b::text, '|')) from public.contactos_beta b where cuenta like 'PRUEBA\_L\_%'), "
                   r"(select count(*) from public.prospectos where empresa like 'PRUEBA\_L\_%')", filas=True)


def _ficha(pg, correo, id_crm=A):
    entrar(pg, BASE_URL, correo)
    pg.goto(f"{BASE_URL}/#/clientes/{id_crm}")
    pg.wait_for_selector("section[aria-labelledby='datos-crm-t']", timeout=30000)
    pg.wait_for_load_state("networkidle")
    return pg.locator("main").inner_text()


# ---------------------------------------------------------------- API real (PostgREST con la sesión de cada rol)
def _denegado(r):
    return r.status_code in (401, 403) and "permission denied" in r.text.lower()


@pytest.mark.parametrize("rol", ROLES)
def test_api_no_edita_ni_da_de_alta(usuarios, datos, rol):
    api, antes = Cliente(usuarios[rol]), _foto()
    for fn, args in RPC.items():
        r = api.rpc(fn, args)
        assert _denegado(r), (fn, r.status_code, r.text[:150])
    for metodo, ruta, cuerpo in (
            ("PATCH", f"clientes?id_crm=eq.{A}", {"camiones": 1}), ("POST", "clientes", {"id_crm": "PRUEBA_L_X", "cliente": "PRUEBA_L_X"}),
            ("DELETE", f"clientes?id_crm=eq.{A}", None), ("PATCH", f"contactos_crm?cuenta=eq.{A}_CTA", {"puesto": "PRUEBA"}),
            ("POST", "contactos_beta", {"cuenta": f"{A}_CTA", "nombre": "PRUEBA_L"}),
            ("POST", "prospectos", {"empresa": "PRUEBA_L_X", "origen": "edn", "tipo": "Prospecto"})):
        r = api.s.request(metodo, f"{api.rest}/{ruta}", json=cuerpo, headers=H, timeout=30)
        assert _denegado(r), (metodo, ruta, r.status_code, r.text[:150])
    r = api.rpc("registrar_interaccion", {"p": {"tipo": "llamada", "resultado": "pide_propuesta", "nueva": {"nombre": "PRUEBA_L_X"}}})
    assert r.status_code >= 400 and ("no se dan de alta" in r.text or "No tienes permiso" in r.text), r.text[:150]
    assert _foto() == antes


def test_api_anon_sin_acceso(usuarios, datos):
    base = Cliente(usuarios["edn"]).rest
    s = requests.Session()
    s.headers.update({"apikey": _llave_publica(), "Content-Type": "application/json"})
    for fn, args in RPC.items():
        r = s.post(f"{base}/rpc/{fn}", json=args, timeout=30)
        assert r.status_code in (401, 403, 404), (fn, r.status_code)
    for t in ("clientes", "contactos_crm", "contactos_beta", "prospectos", "cambios_crm", "edn_abreviacion"):
        r = s.get(f"{base}/{t}?select=*&limit=1", timeout=30)
        assert r.status_code in (401, 403) or r.json() == [], (t, r.status_code)


def test_api_edn_ficha_por_abreviacion_sin_saldos(usuarios, datos):
    """D-25/D-74: el EDN abre su cliente de otra zona por Abreviacion y no recibe saldos."""
    r = Cliente(usuarios["edn"]).rpc("ficha_cliente_v2", {"p_id_crm": B, "p_prospecto": None})
    assert r.status_code == 200 and not set(_llaves(r.json())) & SENSIBLES


# ---------------------------------------------------------------- ficha
@pytest.mark.parametrize("rol", ROLES)
def test_ficha_sin_edicion(pagina, usuarios, datos, rol):
    t = _ficha(pagina, usuarios[rol])
    main = pagina.locator("main")
    for sec in ("datos-crm-t", "cont-t"):
        caja = pagina.locator(f"section[aria-labelledby='{sec}']")
        assert AVISO in caja.inner_text(), sec
        assert caja.locator("button, input, select, textarea, a").count() == 0, sec
    assert main.get_by_role("button", name=re.compile("editar|agregar contacto|dar de baja|corrección", re.I)).count() == 0
    assert "pendiente de CRM" not in t
    assert LAURA in t and "Pedro Beta" not in t
    assert "24" in pagina.locator("[data-campo='parque_vehicular']").inner_text()
    assert not pagina.errores, pagina.errores


def test_ficha_en_390(movil, usuarios, datos):
    t = _ficha(movil, usuarios["edn"], B)
    assert AVISO in t and "Saldo total" not in t and "vencido $" not in t
    assert "PRUEBA_edn" in movil.locator("[data-campo='abreviacion']").inner_text()
    assert "Sin contactos en el CRM." in t
    assert movil.evaluate("document.documentElement.scrollWidth") <= 390
    assert not movil.errores, movil.errores


# ---------------------------------------------------------------- Clientes y Admin
@pytest.mark.parametrize("rol", ["edn", "puente", "admin"])
def test_clientes_sin_alta_de_prospectos(pagina, usuarios, datos, rol):
    entrar(pagina, BASE_URL, usuarios[rol])
    pagina.goto(f"{BASE_URL}/#/clientes")
    pagina.locator(".vista-lista").first.wait_for(timeout=30000)
    assert pagina.get_by_text(re.compile("nuevo prospecto|nueva empresa", re.I)).count() == 0
    pagina.locator("main").get_by_role("link", name="Registrar interacción").click()
    pagina.wait_for_selector("#buscar-empresa")


def test_admin_sin_cambios_por_impactar(pagina, usuarios, datos):
    entrar(pagina, BASE_URL, usuarios["admin"])
    pagina.goto(f"{BASE_URL}/#/admin")
    pagina.wait_for_selector("#cargas", timeout=30000)
    assert pagina.locator("#cambios-crm").count() == 0
    assert "por impactar" not in pagina.locator("main").inner_text().lower()
    pagina.get_by_role("link", name="Clientes sin EDN asignado").click()
    pagina.get_by_role("heading", name="Clientes sin EDN asignado").wait_for()
    assert not pagina.errores, pagina.errores


def test_admin_solo_admin(pagina, usuarios):
    entrar(pagina, BASE_URL, usuarios["comercial"])
    pagina.goto(f"{BASE_URL}/#/admin")
    pagina.wait_for_selector("text=No tienes acceso")


# ---------------------------------------------------------------- interacción en celular
def test_interaccion_sin_alta_de_empresas(movil, usuarios, datos):
    entrar(movil, BASE_URL, usuarios["edn"])
    movil.goto(f"{BASE_URL}/#/interaccion")
    movil.fill("#buscar-empresa", "PRUEBA_L_NO_EXISTE_ZZ")
    movil.wait_for_selector("text=solicita su alta en el CRM Llyasa")
    assert movil.get_by_text(re.compile("nueva empresa|darla de alta|nuevo contacto", re.I)).count() == 0
    assert movil.locator("details, #nueva-nombre").count() == 0


def test_interaccion_con_otra_persona_en_390(movil, usuarios, datos, adm):
    antes = _foto()
    entrar(movil, BASE_URL, usuarios["edn"])
    movil.goto(f"{BASE_URL}/#/interaccion?id_crm={A}")
    movil.wait_for_selector("#c-elegir")
    opciones = movil.locator("#c-elegir option").all_inner_texts()
    assert opciones == ["Elige un contacto…", f"{LAURA} · PRUEBA_Jefa de flota", "Otra persona"]
    # Al pasar de un contacto del CRM a "Otra persona" no se arrastran sus datos.
    movil.select_option("#c-elegir", index=1)
    assert movil.input_value("#c-nombre") == LAURA
    movil.select_option("#c-elegir", label="Otra persona")
    assert [movil.input_value(x) for x in ("#c-nombre", "#c-puesto", "#c-medio")] == ["", "", ""]
    movil.fill("#c-nombre", OTRA)
    movil.fill("#c-puesto", "PRUEBA_Compras")
    movil.fill("#c-medio", "6620000001")
    movil.select_option("#tipo-visita", "Prospecto")
    movil.select_option("#sig-paso", "Presentación con Héctor Real")
    movil.fill("#sig-fecha", (date.today() + timedelta(days=2)).isoformat())
    assert "Se abrirá el expediente" in movil.inner_text("#estado-exp")
    assert movil.evaluate("document.documentElement.scrollWidth") <= 390
    for x in ("#c-elegir", "#c-nombre", "#c-puesto", "#c-medio"):
        assert movil.locator(x).bounding_box()["height"] >= 44, x
    movil.get_by_role("button", name="Guardar", exact=True).click()
    movil.wait_for_selector("text=se abrió el expediente (Prospecto Nuevo)")
    i = _rest(adm, "GET", f"interacciones?select=contacto_nombre,contacto_puesto,contacto_medio,cuentas!inner(id_crm)&cuentas.id_crm=eq.{A}").json()
    assert [(x["contacto_nombre"], x["contacto_puesto"], x["contacto_medio"]) for x in i] == [(OTRA, "PRUEBA_Compras", "6620000001")]
    assert _foto() == antes  # no creó ni cambió contactos, clientes ni prospectos
    # La siguiente vez ya se puede elegir, y la ficha sigue mostrando solo los del CRM.
    movil.goto(f"{BASE_URL}/#/clientes/{A}")
    movil.wait_for_selector("section[aria-labelledby='cont-t']")
    assert OTRA not in movil.locator("section[aria-labelledby='cont-t']").inner_text()
    movil.goto(f"{BASE_URL}/#/interaccion?id_crm={A}")
    movil.wait_for_selector("#c-elegir")
    assert any(OTRA in o for o in movil.locator("#c-elegir option").all_inner_texts())
    assert not movil.errores, movil.errores
