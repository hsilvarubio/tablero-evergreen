"""e2e por épica (C01-E3…E8) contra http://localhost:8080 y el Supabase de desarrollo, con usuarios PRUEBA_."""
from __future__ import annotations

import json
import os
import time

import pytest

from utiles_e2e import BASE_URL, _rest, entrar

SENSIBLES = ("saldo_vencido", "saldo_total", "saldo_vigente", "utilidad_bruta", "margen_pct", "utilidad")

MENUS = {
    "admin": ["Tablero", "Agenda", "Clientes", "Incorporación", "Negociaciones", "Entregas por validar", "Admin"],
    "puente": ["Tablero", "Agenda", "Clientes", "Incorporación", "Negociaciones"],
    "comercial": ["Tablero", "Clientes", "Incorporación", "Negociaciones"],
    "direccion": ["Tablero", "Clientes", "Incorporación", "Negociaciones"],
    "negociacion": ["Tablero", "Clientes", "Negociaciones"],
    "coord_ca": ["Tablero", "Entregas por validar", "Clientes", "Incorporación"],
}


def _llaves(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _llaves(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _llaves(v)


def _espiar(page):
    """Guarda las respuestas JSON de Supabase para revisar qué llaves recibió el navegador."""
    page.respuestas = []

    def guardar(r):
        if "supabase.co/rest/v1" in r.url:
            try:
                page.respuestas.append((r.url, r.json()))
            except Exception:  # noqa: BLE001
                pass
    page.on("response", guardar)


# ------------------------------------------------------------------ E3
@pytest.mark.parametrize("rol", list(MENUS))
def test_e3_cada_rol_entra_a_su_tablero_con_su_menu(pagina, usuarios, rol):
    entrar(pagina, BASE_URL, usuarios[rol])
    assert pagina.url.endswith("#/tablero")
    menu = pagina.locator("nav[aria-label='Menú principal'] a").all_inner_texts()
    assert menu == MENUS[rol]
    assert pagina.locator(".usuario").inner_text().startswith(f"PRUEBA_{rol}")
    pagina.wait_for_selector("h1")
    assert pagina.errores == []


def test_e3_edn_movil_barra_inferior_y_sin_acceso_a_admin(movil, usuarios):
    entrar(movil, BASE_URL, usuarios["edn"])
    nav = movil.locator("nav.nav-inferior a").all_inner_texts()
    assert [t.strip() for t in nav] == ["Inicio", "Interacción", "Clientes"]
    movil.wait_for_selector("text=Hoy te toca")
    movil.goto(BASE_URL + "/#/admin")
    movil.wait_for_selector("text=No tienes acceso")


def test_e3_primer_ingreso_exige_cambio_de_contrasena(pagina, usuarios, adm):
    correo = usuarios["comercial"]
    h = {"Prefer": "return=minimal"}
    _rest(adm, "PATCH", f"perfiles?correo=eq.{correo}", json={"debe_cambiar_password": True}, headers=h)
    try:
        entrar(pagina, BASE_URL, correo, esperar_app=False)
        pagina.wait_for_selector("text=Cambia tu contraseña")
        nueva = os.environ["PRUEBAS_PASSWORD"] + "x1"
        pagina.fill("#nueva", "corta")
        pagina.fill("#confirmar", "corta")
        pagina.click("button[type=submit]")
        pagina.wait_for_selector("text=al menos 10 caracteres")
        pagina.fill("#nueva", nueva)
        pagina.fill("#confirmar", nueva)
        pagina.click("button[type=submit]")
        pagina.wait_for_selector("nav[aria-label='Menú principal']")
        perfil = _rest(adm, "GET", f"perfiles?correo=eq.{correo}&select=debe_cambiar_password").json()[0]
        assert perfil["debe_cambiar_password"] is False
    finally:
        from crear_usuarios import usuarios_prueba
        usuarios_prueba(adm, os.environ["PRUEBAS_PASSWORD"])  # restablece contraseña y bandera


def test_e3_login_incorrecto_no_revela_si_existe(pagina, usuarios):
    pagina.goto(BASE_URL + "/")
    pagina.fill("#correo", "no.existe@llyasa.com")
    pagina.fill("#password", "x" * 12)
    pagina.click("button[type=submit]")
    pagina.wait_for_selector("text=Correo o contraseña incorrectos.")
    pagina.fill("#correo", usuarios["edn"])
    pagina.fill("#password", "x" * 12)
    pagina.click("button[type=submit]")
    pagina.wait_for_selector("text=Correo o contraseña incorrectos.")


# ------------------------------------------------------------------ E4
def test_e4_edn_no_recibe_margen_ni_saldo_en_ficha(movil, usuarios):
    _espiar(movil)
    entrar(movil, BASE_URL, usuarios["edn"])
    movil.goto(BASE_URL + "/#/clientes/PRUEBA_1001")
    movil.wait_for_selector("text=PRUEBA_Transportes Uno")
    movil.wait_for_selector("text=Con saldo vencido")
    texto = movil.locator("main").inner_text()
    assert "Saldo total" not in texto and "Margen" not in texto
    for url, cuerpo in movil.respuestas:
        assert not set(_llaves(cuerpo)) & set(SENSIBLES), url


def test_e4_busqueda_rapida(pagina, usuarios):
    entrar(pagina, BASE_URL, usuarios["direccion"])
    pagina.goto(BASE_URL + "/#/clientes")
    pagina.wait_for_selector("table")
    t0 = time.time()
    with pagina.expect_response(lambda r: "rpc/buscar_clientes" in r.url):
        pagina.fill("input[aria-label='Buscar']", "PRUEBA_Transportes")
    pagina.wait_for_selector("text=PRUEBA_Transportes Uno")
    assert time.time() - t0 < 2.5  # incluye 400 ms de espera del teclado


def test_e4_solicitud_de_correccion_llega_al_admin(navegador, servidor, usuarios):
    ctx = navegador.new_context(viewport={"width": 1440, "height": 900})
    pg = ctx.new_page()
    entrar(pg, BASE_URL, usuarios["puente"])
    pg.goto(BASE_URL + "/#/clientes/PRUEBA_1001")
    pg.click("text=Solicitar corrección de datos")
    pg.select_option("#corr-campo", "camiones")
    assert pg.input_value("#corr-actual") == "85"
    pg.fill("#corr-propuesto", "90")
    pg.click("text=Enviar solicitud")
    pg.wait_for_selector("text=Solicitud enviada al administrador.")
    ctx.close()
    ctx = navegador.new_context(viewport={"width": 1440, "height": 900})
    pg = ctx.new_page()
    entrar(pg, BASE_URL, usuarios["admin"])
    pg.goto(BASE_URL + "/#/admin")
    fila = pg.locator(".renglon", has_text="PRUEBA_Transportes Uno").first
    fila.wait_for()
    fila.locator("text=Marcar corregido").click()
    pg.wait_for_selector("text=Atendidas recientemente")
    ctx.close()


# ------------------------------------------------------------------ E5
def test_e5_registrar_interaccion_en_celular(movil, usuarios, adm):
    entrar(movil, BASE_URL, usuarios["edn"])
    t0 = time.time()
    movil.locator("nav.nav-inferior a", has_text="Interacción").click()
    movil.fill("#buscar-empresa", "PRUEBA_Carga")
    movil.click("text=PRUEBA_Carga Pesada Norte")
    movil.wait_for_selector("text=Objetivo de hoy:")
    movil.locator("button.seg", has_text="WhatsApp").click()
    movil.select_option("#resultado", "con_interlocutor_interesado")
    movil.fill("#c-nombre", "PRUEBA Ing. Raúl")
    movil.fill("#c-puesto", "Gerente de Flota")
    movil.fill("#c-medio", "656 000 0000")
    movil.fill("#sig-paso", "Presentación con H. Real")
    movil.check("#pasar")
    movil.click("text=Guardar")
    movil.wait_for_selector("text=primer contacto registrado")
    assert time.time() - t0 < 60
    ancho = movil.evaluate("document.documentElement.scrollWidth")
    assert ancho <= 390
    exp = _rest(adm, "GET", "expedientes?select=etapa,cuentas!inner(nombre)&cuentas.nombre=eq.PRUEBA_Carga Pesada Norte").json()
    assert len(exp) == 1 and exp[0]["etapa"] == "por_tomar"


def test_e5_d15_deshabilita_pasar_a_hr(movil, usuarios):
    entrar(movil, BASE_URL, usuarios["edn"])
    movil.goto(BASE_URL + "/#/interaccion")
    movil.locator("summary", has_text="Nueva empresa").click()
    movil.fill("#nueva-nombre", "PRUEBA_Hombre Camión Nuevo")
    movil.select_option("#nueva-sub", "HOMBRES CAMION")
    movil.click("text=Usar esta empresa")
    movil.wait_for_selector("text=No cuenta para la meta: canalízalo a la sucursal")
    assert movil.is_disabled("#pasar")


# ------------------------------------------------------------------ E6
def test_e6_puente_toma_y_coord_ca_ve_bandeja(navegador, servidor, usuarios, adm):
    # Requiere el expediente creado en test_e5_registrar_interaccion_en_celular.
    exp = _rest(adm, "GET", "expedientes?select=id,etapa,cuentas!inner(nombre)&cuentas.nombre=eq.PRUEBA_Carga Pesada Norte").json()
    if not exp:
        pytest.skip("Sin expediente de prueba")
    ctx = navegador.new_context(viewport={"width": 1440, "height": 900})
    pg = ctx.new_page()
    entrar(pg, BASE_URL, usuarios["puente"])
    pg.goto(BASE_URL + "/#/incorporacion")
    pg.locator("a.ficha", has_text="PRUEBA_Carga Pesada Norte").click()
    pg.get_by_role("button", name="Tomar", exact=True).click()
    pg.get_by_role("heading", name="1. Presentación").wait_for()
    pg.select_option("#f-pres_medio", "presencial")
    pg.fill("#f-pres_fecha", time.strftime("%Y-%m-%d"))
    pg.select_option("#f-pres_resultado", "agendada")
    pg.get_by_role("button", name="Avanzar", exact=True).click()
    pg.wait_for_selector("text=Faltan datos para avanzar")
    pg.select_option("#f-pres_resultado", "realizada")
    pg.get_by_role("button", name="Avanzar", exact=True).click()
    pg.get_by_role("heading", name="2. Inteligencia").wait_for()
    ctx.close()
    ev = _rest(adm, "GET", f"expediente_eventos?expediente_id=eq.{exp[0]['id']}&select=evento,a").json()
    assert {"creado", "etapa"} <= {e["evento"] for e in ev}


# ------------------------------------------------------------------ E7
def test_e7_alta_edicion_y_filtro(pagina, usuarios):
    entrar(pagina, BASE_URL, usuarios["puente"])
    pagina.goto(BASE_URL + "/#/negociaciones")
    pagina.fill("#n-cliente", "PRUEBA_Operación Grande")
    pagina.fill("#n-vol", "60")
    pagina.fill("#n-contacto", "Lic. Prueba")
    pagina.get_by_role("button", name="Registrar", exact=True).click()
    fila = pagina.locator("tr", has_text="PRUEBA_Operación Grande")
    fila.wait_for()
    fila.locator("select").select_option("ganada")
    fila.locator("text=Guardar").click()
    pagina.wait_for_timeout(1000)
    assert pagina.locator("tr", has_text="PRUEBA_Operación Grande").count() == 0  # filtro "Abiertas"
    pagina.select_option("select[aria-label='Filtro']", "ganada")
    pagina.locator("tr", has_text="PRUEBA_Operación Grande").wait_for()


# ------------------------------------------------------------------ E8
def test_e8_edn_no_recibe_margen_en_tablero(movil, usuarios):
    _espiar(movil)
    entrar(movil, BASE_URL, usuarios["edn"])
    movil.wait_for_selector("text=Mi avance de")
    movil.wait_for_timeout(1000)
    for url, cuerpo in movil.respuestas:
        assert not set(_llaves(cuerpo)) & set(SENSIBLES), url


def test_e8_tablero_direccion_carga_rapido_con_margen(pagina, usuarios):
    t0 = time.time()
    entrar(pagina, BASE_URL, usuarios["direccion"])
    pagina.wait_for_selector("text=Llanta Camión total", timeout=15000)
    assert time.time() - t0 < 6  # login + tablero; el tablero solo debe tardar < 3 s
    pagina.wait_for_selector("text=Proyecto Pilar 1 · TYCMORS")
    assert pagina.locator("text=Margen bruto").count() == 2          # total y Pilar 1
    assert pagina.locator("svg[role=img]").count() >= 2             # curva contra meta y tendencia del Pilar 1
    assert pagina.locator("h2", has_text="Por segmento").count() == 1


def test_e8_agenda_puente(pagina, usuarios):
    entrar(pagina, BASE_URL, usuarios["puente"])
    pagina.goto(BASE_URL + "/#/agenda")
    pagina.wait_for_selector("text=Agenda de hoy")
    pagina.wait_for_selector("text=Avance de los EDN")
    pagina.select_option("#quien", "equipo")
    pagina.wait_for_selector(".grupo")
