"""C03-E8 · Edición de clientes en la ficha, contactos y "Cambios por impactar en CRM" en Admin (D-73, D-74).

Clientes sintéticos PRUEBA_E8_* (con su contacto del CRM y una Abreviacion PRUEBA_) se crean aquí y se borran al final,
junto con sus renglones de cambios_crm y contactos_beta.
Sin wait_for_function: la CSP de la app (sin 'unsafe-eval') lo bloquea; se espera desde Python.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
import requests

from utiles_e2e import BASE_URL, _rest, entrar, sql_dev

RAIZ = Path(__file__).resolve().parents[2]
H = {"Prefer": "return=minimal"}
A, B = "PRUEBA_E8_A", "PRUEBA_E8_B"  # A: zona PRUEBA_Z1 sin asignar · B: zona PRUEBA_Z2 asignado al EDN por Abreviacion
ABR = "PRUEBA_E8_ABR"
LAURA = "PRUEBA_E8 Laura Contacto"
SENSIBLES = {"utilidad_bruta", "saldo_vencido", "saldo_total", "saldo_vigente", "margen_pct", "margen_objetivo"}


def _borrar(adm):
    sql_dev(r"delete from public.cambios_crm where id_crm like 'PRUEBA\_E8\_%'")
    sql_dev(r"delete from public.contactos_beta where cuenta like 'PRUEBA\_E8\_%'")
    sql_dev(r"delete from public.edn_abreviacion where abreviacion like 'PRUEBA\_E8\_%'")
    _rest(adm, "DELETE", "contactos_crm?sisflota_folio=like.PRUEBA\\_E8*", headers=H)
    _rest(adm, "DELETE", "clientes?id_crm=like.PRUEBA\\_E8\\_*", headers=H)


@pytest.fixture(scope="module")
def datos(adm, usuarios):
    _borrar(adm)
    edn_id = _rest(adm, "GET", f"perfiles?select=id&correo=eq.{usuarios['edn']}").json()[0]["id"]
    _rest(adm, "POST", "clientes", headers=H, json=[
        {"id_crm": A, "cuenta": f"{A}_CTA", "cliente": f"{A} Transportes", "segmento": "TYCMORS", "abreviacion": None,
         "subsegmento": "GRANDES TRANSPORTISTAS", "sucursal": "PRUEBA_SUC1", "zona": "PRUEBA_Z1", "camiones": 24,
         "parque_vehicular": 24, "direccion": "PRUEBA CALLE 1", "cp": "83000", "poblacion": "PRUEBA POBLACION",
         "saldo_vigente": 0, "saldo_vencido": 0, "saldo_total": 0},
        {"id_crm": B, "cuenta": f"{B}_CTA", "cliente": f"{B} Fletes", "segmento": "TYCMORS", "abreviacion": ABR,
         "subsegmento": "MEDIANOS TRANSPORTISTAS", "sucursal": "PRUEBA_SUC2", "zona": "PRUEBA_Z2", "camiones": 30,
         "parque_vehicular": 30, "direccion": None, "cp": None, "poblacion": None,
         "saldo_vigente": 0, "saldo_vencido": 900, "saldo_total": 900}])
    _rest(adm, "POST", "contactos_crm", headers=H, json=[
        {"sisflota_folio": "PRUEBA_E8_SF", "cont_folio": "1", "cuenta": f"{A}_CTA", "contacto": LAURA,
         "puesto": "PRUEBA_Jefa de flota", "celular": "5500000000"}])
    # La API de service_role no tiene permiso sobre edn_abreviacion (ver reporte): se siembra por SQL de dev.
    sql_dev("insert into public.edn_abreviacion (abreviacion, perfil_id) values (%s, %s)", (ABR, edn_id))
    yield {"edn_id": edn_id}
    _borrar(adm)


# ---------------------------------------------------------------- utilerías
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


def _esperar(cond, pg, intentos: int = 100, paso_ms: int = 100, msg: str = ""):
    for _ in range(intentos):
        if cond():
            return
        pg.wait_for_timeout(paso_ms)
    raise AssertionError(msg or "No se cumplió la condición")


def _ficha(pg, correo, id_crm, texto):
    entrar(pg, BASE_URL, correo)
    pg.goto(f"{BASE_URL}/#/clientes/{id_crm}")
    return _cargado(pg, f"text={texto}")


def _cliente(adm, id_crm, cols="camiones,parque_vehicular,potencial_llantas_mes"):
    return _rest(adm, "GET", f"clientes?select={cols}&id_crm=eq.{id_crm}").json()[0]


def _llave_publica() -> str:
    txt = (RAIZ / "js" / "config.js").read_text(encoding="utf-8")
    bloque = txt[txt.index("dev:"):]
    return re.search(r"anon:\s*'([^']+)'", bloque).group(1)


class Api:
    """Sesión de un usuario de la app contra la API, igual que el navegador."""

    def __init__(self, correo: str | None):
        base = re.sub(r"/rest/v1/?$", "", os.environ["SUPABASE_URL_DEV"].rstrip("/"))
        self.rest = base + "/rest/v1"
        self.s = requests.Session()
        llave = _llave_publica()
        self.s.headers.update({"apikey": llave, "Content-Type": "application/json"})
        if correo:
            r = self.s.post(f"{base}/auth/v1/token?grant_type=password",
                            json={"email": correo, "password": os.environ["PRUEBAS_PASSWORD"]}, timeout=30)
            assert r.status_code == 200, f"login {r.status_code}"
            self.s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

    def rpc(self, fn, args=None):
        return self.s.post(f"{self.rest}/rpc/{fn}", json=args or {}, timeout=60)

    def get(self, ruta):
        return self.s.get(f"{self.rest}/{ruta}", timeout=30)


def _llaves(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _llaves(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _llaves(v)


# ---------------------------------------------------------------- ficha: editar y ver "pendiente de CRM"
def test_editar_desde_la_ficha_marca_pendiente_de_crm(pagina, usuarios, datos, adm):
    _ficha(pagina, usuarios["puente"], A, f"{A} Transportes")
    assert pagina.locator("text=Solicitar corrección").count() == 0
    sec = pagina.locator("[data-seccion='unidades']")
    sec.get_by_role("button", name="Editar parque y dirección").click()
    pagina.fill("#ed-parque_vehicular", "36")
    pagina.fill("#ed-poblacion", "PRUEBA POBLACION NUEVA")
    pagina.fill("#ed-com-unidades", "PRUEBA visita a la flota")
    pagina.get_by_role("button", name="Guardar", exact=True).click()
    pagina.wait_for_selector("[data-campo='parque_vehicular'] .chip:text('pendiente de CRM')")
    cam = pagina.locator("[data-campo='parque_vehicular']").inner_text()
    assert "36" in cam and "pendiente de CRM" in cam
    assert "pendiente de CRM" in pagina.locator("[data-campo='poblacion']").inner_text()
    assert "pendiente de CRM" not in pagina.locator("[data-campo='cp']").inner_text()
    _esperar(lambda: pagina.locator("#aviso-edicion").inner_text() == "Guardado. Queda pendiente de impactar en el CRM.", pagina,
             msg="Sin aviso de guardado")
    foco = pagina.evaluate("document.activeElement && document.activeElement.getAttribute('aria-label')")
    assert foco == "Editar parque y dirección", foco
    # Efecto inmediato en la base: valor y potencial (parque vehicular × 10 ÷ 12, D-68).
    c = _cliente(adm, A)
    assert float(c["parque_vehicular"]) == 36 and float(c["potencial_llantas_mes"]) == 30.0
    assert "30" in pagina.locator("section", has_text="Potencial llantas/mes").first.inner_text()
    assert not pagina.errores, pagina.errores


def test_error_de_validacion_se_muestra_y_no_guarda(pagina, usuarios, datos, adm):
    _ficha(pagina, usuarios["puente"], A, f"{A} Transportes")
    pagina.get_by_role("button", name="Editar parque y dirección").click()
    pagina.fill("#ed-cp", "123")
    pagina.get_by_role("button", name="Guardar", exact=True).click()
    pagina.wait_for_selector("text=5 dígitos")
    assert _cliente(adm, A, "cp")["cp"] == "83000"


# ---------------------------------------------------------------- contactos
def test_contactos_agregar_editar_y_dar_de_baja(pagina, usuarios, datos, adm):
    pagina.on("dialog", lambda d: d.accept())
    _ficha(pagina, usuarios["comercial"], A, LAURA)
    tarjeta = pagina.locator("section[aria-labelledby='cont-t']")
    # Agregar
    tarjeta.get_by_role("button", name="Agregar contacto").click()
    pagina.fill("#ct-nombre-nuevo", "PRUEBA_E8 Pedro Nuevo")
    pagina.fill("#ct-puesto-nuevo", "PRUEBA_Compras")
    pagina.fill("#ct-celular-nuevo", "6621234567")
    pagina.fill("#ct-email-nuevo", "pedro@prueba.com")
    tarjeta.get_by_role("button", name="Agregar", exact=True).click()
    pedro = pagina.locator("[data-contacto^='beta:']", has_text="PRUEBA_E8 Pedro Nuevo")
    pedro.wait_for()
    assert "pendiente de CRM" in pedro.inner_text() and "6621234567" in pedro.inner_text()
    # Editar un contacto del CRM
    pagina.get_by_role("button", name=f"Editar contacto {LAURA}").click()
    pagina.locator("[id^='ct-puesto-crm']").fill("PRUEBA_Gerente de flota")
    pagina.get_by_role("button", name="Guardar contacto").click()
    laura = pagina.locator("[data-contacto='crm:PRUEBA_E8_SF:1']")
    _esperar(lambda: "PRUEBA_Gerente de flota" in laura.inner_text(), pagina, msg="No se ve el puesto editado")
    assert "pendiente de CRM" in laura.inner_text()
    filas = _rest(adm, "GET", f"contactos_crm?select=puesto&cuenta=eq.{A}_CTA").json()
    assert filas == [{"puesto": "PRUEBA_Jefa de flota"}]  # el CRM no se toca
    # Dar de baja
    pagina.get_by_role("button", name=f"Dar de baja contacto {LAURA}").click()
    _esperar(lambda: pagina.locator("[data-contacto='crm:PRUEBA_E8_SF:1']").count() == 0, pagina, msg="Sigue el contacto")
    cambios = sql_dev("select campo, contacto_id is not null, estado from public.cambios_crm "
                      "where id_crm = %s and entidad = 'contacto' order by creado_en", (A,), filas=True)
    assert [c[0] for c in cambios] == ["alta", "puesto", "baja"] and all(c[1] and c[2] == "pendiente" for c in cambios)
    assert not pagina.errores, pagina.errores


def test_negociacion_edita_contactos_pero_no_datos(pagina, usuarios, datos):
    _ficha(pagina, usuarios["negociacion"], A, f"{A} Transportes")
    assert pagina.get_by_role("button", name="Agregar contacto").count() == 1
    assert pagina.locator("section[aria-labelledby='datos-crm-t']").get_by_role("button", name="Editar").count() == 0


def test_direccion_no_edita_nada(pagina, usuarios, datos):
    _ficha(pagina, usuarios["direccion"], A, f"{A} Transportes")
    assert pagina.get_by_role("button", name=re.compile("^Editar")).count() == 0
    assert pagina.get_by_role("button", name="Agregar contacto").count() == 0
    assert pagina.get_by_role("button", name=re.compile("^Dar de baja")).count() == 0


# ---------------------------------------------------------------- EDN: solo sus campos, 390 px
def test_edn_no_ve_editar_en_campos_que_no_le_tocan(movil, usuarios, datos):
    t = _ficha(movil, usuarios["edn"], A, f"{A} Transportes")
    assert "Datos del CRM" in t
    assert movil.locator("[data-seccion='unidades']").get_by_role("button", name="Editar parque y dirección").count() == 1
    assert movil.locator("[data-seccion='asignacion'] button").count() == 0
    assert movil.locator("[data-seccion='clasificacion'] button").count() == 0
    assert movil.get_by_role("button", name="Agregar contacto").count() == 1


def test_edn_390_edita_parque_sin_desbordar(movil, usuarios, datos, adm):
    _ficha(movil, usuarios["edn"], A, f"{A} Transportes")
    btn = movil.get_by_role("button", name="Editar parque y dirección")
    assert btn.bounding_box()["height"] >= 44
    btn.click()
    movil.fill("#ed-parque_vehicular", "27")
    guardar = movil.get_by_role("button", name="Guardar", exact=True)
    assert guardar.bounding_box()["height"] >= 44
    guardar.click()
    movil.wait_for_selector("[data-campo='parque_vehicular'] .chip:text('pendiente de CRM')")
    assert "27" in movil.locator("[data-campo='parque_vehicular']").inner_text()
    ancho = movil.evaluate("document.documentElement.scrollWidth")
    assert ancho <= 390, f"La ficha desborda a {ancho} px"
    for b in movil.locator("section[aria-labelledby='cont-t'] button").all():
        assert b.bounding_box()["height"] >= 44, b.inner_text()
    assert float(_cliente(adm, A)["parque_vehicular"]) == 27
    assert not movil.errores, movil.errores


def test_edn_abre_y_edita_su_cliente_por_abreviacion(movil, usuarios, datos):
    t = _ficha(movil, usuarios["edn"], B, f"{B} Fletes")
    assert "PRUEBA_edn" in movil.locator("[data-campo='abreviacion']").inner_text()
    assert movil.get_by_role("button", name="Editar parque y dirección").count() == 1
    assert "Saldo total" not in t and "vencido $" not in t


def test_edn_api_directa_respeta_permisos_y_d25(usuarios, datos):
    """Criterio: el EDN no cambia Abreviacion, segmento ni clientes de otra zona ya asignados (API directa)."""
    edn = Api(usuarios["edn"])
    for campos in ({"abreviacion": "OTRA"}, {"segmento": "MAYOREO"}, {"sucursal": "PRUEBA_SUC2"}):
        r = edn.rpc("editar_cliente", {"p_id_crm": A, "p_campos": campos})
        assert r.status_code >= 400 and "No tienes permiso" in r.text, (campos, r.status_code, r.text[:200])
    edn2 = Api(usuarios["edn2"])  # Z2, pero B está asignado al EDN de Z1
    r = edn2.rpc("editar_cliente", {"p_id_crm": B, "p_campos": {"parque_vehicular": "1"}})
    assert r.status_code >= 400, r.text[:200]
    r = edn.rpc("ficha_cliente_v2", {"p_id_crm": B, "p_prospecto": None})
    assert r.status_code == 200 and not set(_llaves(r.json())) & SENSIBLES
    r = edn.rpc("cambios_por_impactar", {"p": {}})
    assert r.status_code >= 400


def test_anon_sin_acceso(datos):
    anon = Api(None)
    for fn, args in [("editar_cliente", {"p_id_crm": A, "p_campos": {"camiones": "1"}}),
                     ("cambios_por_impactar", {"p": {}}), ("marcar_cambios_enviados", {"p_ids": []}),
                     ("guardar_contacto", {"p_id_crm": A, "p_contacto_id": None, "p_datos": {"nombre": "x"}})]:
        r = anon.rpc(fn, args)
        assert r.status_code in (401, 403, 404), (fn, r.status_code)
    for t in ("cambios_crm", "contactos_beta", "edn_abreviacion"):
        r = anon.get(f"{t}?select=*&limit=1")
        assert r.status_code in (401, 403) or r.json() == [], (t, r.status_code)


# ---------------------------------------------------------------- Admin: cambios por impactar
@pytest.fixture()
def pendientes(usuarios, datos):
    """Dos cambios pendientes de PRUEBA_comercial hechos por la API."""
    com = Api(usuarios["comercial"])
    # Valores que cambian en cada llamada: sin cambio real no hay renglón.
    sql_dev("update public.clientes set cp = '83000', direccion = 'PRUEBA CALLE 1' where id_crm = %s", (A,))
    r = com.rpc("editar_cliente", {"p_id_crm": A, "p_campos": {"cp": "83045", "direccion": "PRUEBA CALLE 45"},
                                   "p_comentario": "PRUEBA admin"})
    assert r.status_code == 200, r.text[:200]
    return com


def _filtro(pg, accion):
    """Cambia un filtro y espera la respuesta de esa consulta (una a la vez: ver reporte, respuestas fuera de orden)."""
    with pg.expect_response(lambda r: "rpc/cambios_por_impactar" in r.url):
        accion()
    pg.wait_for_timeout(200)


def _admin_cambios(pg, usuarios):
    entrar(pg, BASE_URL, usuarios["admin"])
    with pg.expect_response(lambda r: "rpc/cambios_por_impactar" in r.url):
        pg.goto(f"{BASE_URL}/#/admin")
    _cargado(pg, "#cambios-crm")
    _filtro(pg, lambda: pg.select_option("#cc-usuario", label="PRUEBA_comercial"))
    return pg.locator("#cambios-crm")


def test_admin_lista_con_filtros_y_marca_enviado(pagina, usuarios, pendientes):
    sec = _admin_cambios(pagina, usuarios)
    fila = sec.locator("tr[data-cambio]", has_text="Código postal").first
    fila.wait_for()
    texto = fila.inner_text()
    assert A in texto and "83045" in texto and "PRUEBA_comercial" in texto and "Pendiente" in texto
    # Filtro por campo
    _filtro(pagina, lambda: pagina.select_option("#cc-campo", "direccion"))
    _esperar(lambda: sec.locator("tr[data-cambio]", has_text="Código postal").count() == 0, pagina, msg="El filtro de campo no filtra")
    assert sec.locator("tr[data-cambio]", has_text="PRUEBA CALLE 45").count() >= 1
    # Filtro de fechas en el pasado: nada
    _filtro(pagina, lambda: (pagina.fill("#cc-hasta", "2001-01-01"), pagina.dispatch_event("#cc-hasta", "change")))
    sec.locator("text=Sin cambios con estos filtros.").wait_for()
    _filtro(pagina, lambda: (pagina.fill("#cc-hasta", ""), pagina.dispatch_event("#cc-hasta", "change")))
    _filtro(pagina, lambda: pagina.select_option("#cc-campo", ""))
    # Marcar como enviado (selección de un renglón)
    fila = sec.locator("tr[data-cambio]", has_text="Código postal").first
    fila.wait_for()
    fila.get_by_role("checkbox").check()
    sec.get_by_role("button", name="Marcar como enviado").click()
    sec.locator("text=1 cambios marcados como enviados a TI.").wait_for()
    _esperar(lambda: sec.locator("tr[data-cambio]", has_text="Código postal").count() == 0, pagina,
             msg="El enviado sigue en la lista de pendientes")
    _filtro(pagina, lambda: pagina.select_option("#cc-estado", "enviado"))
    env = sec.locator("tr[data-cambio]", has_text="Código postal").first
    env.wait_for()
    assert "Enviado a TI" in env.inner_text()
    assert env.get_by_role("checkbox").count() == 0  # ya no se puede volver a marcar
    estados = sql_dev("select campo, estado from public.cambios_crm where id_crm = %s and campo in ('cp', 'direccion') "
                      "and comentario = 'PRUEBA admin'", (A,), filas=True)
    assert dict(estados) == {"cp": "enviado", "direccion": "pendiente"}
    assert not pagina.errores, pagina.errores


def test_admin_descarga_excel_con_los_pendientes(pagina, usuarios, pendientes, tmp_path):
    import openpyxl

    sec = _admin_cambios(pagina, usuarios)
    sec.locator("tr[data-cambio]").first.wait_for()
    n = sec.locator("tr[data-cambio]").count()
    with pagina.expect_download() as d:
        sec.get_by_role("button", name="Descargar Excel").click()
    ruta = tmp_path / "cambios.xlsx"
    d.value.save_as(ruta)
    ws = openpyxl.load_workbook(ruta).active
    filas = list(ws.iter_rows(values_only=True))
    enc = list(filas[0])
    for col in ("ID CRM", "Cuenta", "Cliente", "Entidad", "Campo", "Valor anterior", "Valor nuevo", "Comentario", "Quién", "Cuándo"):
        assert col in enc, col
    datos_ = [dict(zip(enc, f)) for f in filas[1:]]
    assert len(datos_) == n
    assert all(x["Estado"] == "Pendiente" for x in datos_)
    assert any(x["ID CRM"] == A and x["Campo"] == "Código postal" and x["Valor nuevo"] == "83045" for x in datos_)


def test_marcar_todos_conserva_seleccion(pagina, usuarios, pendientes):
    sec = _admin_cambios(pagina, usuarios)
    sec.locator("tr[data-cambio]").first.wait_for()
    _filtro(pagina, lambda: sec.locator("#cc-todos").check())
    _esperar(lambda: sec.locator("#cc-todos").is_checked(), pagina, msg="'Seleccionar todos' pierde su estado")
    marcadas = sec.locator("tr[data-cambio] input[type=checkbox]")
    assert marcadas.count() >= 2 and all(marcadas.nth(i).is_checked() for i in range(marcadas.count()))


def test_menu_admin_solo_admin(pagina, usuarios, datos):
    entrar(pagina, BASE_URL, usuarios["comercial"])
    pagina.goto(f"{BASE_URL}/#/admin")
    pagina.wait_for_selector("text=No tienes acceso")
