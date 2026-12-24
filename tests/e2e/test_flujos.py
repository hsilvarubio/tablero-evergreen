"""e2e por épica (C01-E3…E8) contra http://localhost:8080 y el Supabase de desarrollo, con usuarios PRUEBA_."""
from __future__ import annotations

import json
import os
import time
from datetime import date, timedelta

import pytest

from utiles_e2e import BASE_URL, _rest, entrar

SENSIBLES = ("saldo_vencido", "saldo_total", "saldo_vigente", "utilidad_bruta", "margen_pct", "utilidad", "margen_objetivo", "saldo", "limite", "vencido")

MENUS = {
    "admin": ["Tablero", "Agenda", "Clientes", "Incorporación", "Negociaciones", "Entregas por validar", "Admin"],
    "puente": ["Tablero", "Agenda", "Clientes", "Incorporación", "Negociaciones"],
    "comercial": ["Tablero", "Agenda", "Clientes", "Incorporación", "Negociaciones"],  # C02-E5
    "direccion": ["Tablero", "Clientes", "Incorporación", "Negociaciones"],
    "negociacion": ["Tablero", "Agenda", "Clientes", "Negociaciones"],  # C02-E5 (tripartitas)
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


def test_e4_solicitud_de_correccion_llega_al_admin(navegador, servidor, usuarios, adm):
    """C03-E8 (D-73) sustituye "Solicitar corrección": el puente edita en la ficha, se ve de inmediato con la marca
    "pendiente de CRM" y el cambio llega a Admin → "Cambios por impactar en CRM", donde se marca como enviado."""
    ctx = navegador.new_context(viewport={"width": 1440, "height": 900})
    pg = ctx.new_page()
    try:
        entrar(pg, BASE_URL, usuarios["puente"])
        pg.goto(BASE_URL + "/#/clientes/PRUEBA_1001")
        pg.wait_for_selector("text=Datos del CRM")
        assert pg.locator("text=Solicitar corrección de datos").count() == 0
        pg.get_by_role("button", name="Editar parque y dirección").click()
        pg.fill("#ed-parque_vehicular", "90")
        pg.fill("#ed-com-unidades", "PRUEBA flujo e4")
        pg.get_by_role("button", name="Guardar", exact=True).click()
        pg.wait_for_selector("[data-campo='parque_vehicular'] .chip:text('pendiente de CRM')")
        assert "90" in pg.locator("[data-campo='parque_vehicular']").inner_text()
        ctx.close()
        ctx = navegador.new_context(viewport={"width": 1440, "height": 900})
        pg = ctx.new_page()
        entrar(pg, BASE_URL, usuarios["admin"])
        pg.goto(BASE_URL + "/#/admin")
        sec = pg.locator("#cambios-crm")
        fila = sec.locator("tr[data-cambio]", has_text="PRUEBA_Transportes Uno").filter(has_text="Parque vehicular").first
        fila.wait_for()
        assert "90" in fila.inner_text() and "PRUEBA_puente" in fila.inner_text()
        fila.get_by_role("checkbox").check()
        sec.get_by_role("button", name="Marcar como enviado").click()
        sec.locator("text=1 cambio marcado como enviado a TI.").wait_for()
    finally:
        ctx.close()
        _rest(adm, "PATCH", "clientes?id_crm=eq.PRUEBA_1001", json={"parque_vehicular": None},
              headers={"Prefer": "return=minimal"})


# ------------------------------------------------------------------ E5
def _abrir_carga_pesada(movil):
    movil.locator("nav.nav-inferior a", has_text="Interacción").click()
    movil.fill("#buscar-empresa", "PRUEBA_Carga")
    movil.click("text=PRUEBA_Carga Pesada Norte")
    movil.wait_for_selector("text=Objetivo de hoy:")


def test_e5_registrar_interaccion_en_celular(movil, usuarios, adm):
    # C02-E3 (D-52, D-54): contacto nuevo + siguiente paso del catálogo => el expediente se abre solo.
    entrar(movil, BASE_URL, usuarios["edn"])
    _abrir_carga_pesada(movil)
    movil.locator("button.seg", has_text="WhatsApp").click()
    movil.select_option("#tipo-visita", "Prospecto")
    movil.select_option("#resultado", "con_interlocutor_interesado")
    movil.select_option("#c-elegir", "nuevo")
    movil.fill("#c-nombre", "PRUEBA Ing. Raúl")
    movil.fill("#c-medio", "656 000 0000")
    movil.select_option("#sig-paso", "Presentación con Héctor Real")
    movil.fill("#sig-fecha", (date.today() + timedelta(days=2)).isoformat())
    assert "el puesto del contacto" in movil.inner_text("#estado-exp")
    movil.fill("#c-puesto", "Gerente de Flota")
    assert "Se abrirá el expediente" in movil.inner_text("#estado-exp")
    movil.get_by_role("button", name="Guardar", exact=True).click()
    movil.wait_for_selector("text=se abrió el expediente (Prospecto Nuevo)")
    assert movil.evaluate("document.documentElement.scrollWidth") <= 390
    exp = _rest(adm, "GET", "expedientes?select=etapa,cuentas!inner(nombre)&cuentas.nombre=eq.PRUEBA_Carga Pesada Norte").json()
    assert len(exp) == 1 and exp[0]["etapa"] == "por_tomar"
    assert not movil.errores


def test_c02_e3_interaccion_con_contacto_guardado_en_menos_de_un_minuto(movil, usuarios):
    # Criterio de C02-E3: elegir un contacto guardado y un siguiente paso del catálogo en < 1 min.
    entrar(movil, BASE_URL, usuarios["edn"])
    t0 = time.time()
    _abrir_carga_pesada(movil)
    movil.select_option("#tipo-visita", "Seg. Prospecto")
    movil.select_option("#resultado", "pide_propuesta")
    movil.select_option("#c-elegir", index=1)        # primer contacto guardado
    assert movil.input_value("#c-nombre") == "PRUEBA Ing. Raúl"
    movil.select_option("#sig-paso", "Enviar propuesta")
    movil.fill("#sig-fecha", (date.today() + timedelta(days=3)).isoformat())
    movil.fill("#acuerdos", "Enviar propuesta de 120 unidades")
    movil.get_by_role("button", name="Guardar", exact=True).click()
    movil.wait_for_selector("text=Interacción registrada.")
    assert time.time() - t0 < 60
    assert not movil.errores


def test_c02_e3_tripartita_muestra_participantes(movil, usuarios):
    entrar(movil, BASE_URL, usuarios["edn"])
    _abrir_carga_pesada(movil)
    movil.select_option("#sig-paso", "Llamada tripartita")
    aviso = movil.locator("text=Llamada tripartita:").locator("..")
    aviso.wait_for()
    assert "participan" in aviso.inner_text()


def test_e5_d15_no_abre_expediente(movil, usuarios):
    entrar(movil, BASE_URL, usuarios["edn"])
    movil.goto(BASE_URL + "/#/interaccion")
    movil.locator("summary", has_text="Nueva empresa").click()
    movil.fill("#nueva-nombre", "PRUEBA_Hombre Camión Nuevo")
    movil.select_option("#nueva-sub", "HOMBRES CAMION")
    movil.click("text=Usar esta empresa")
    movil.wait_for_selector("text=No abre expediente:")


def test_c02_e3_semana_de_campo(movil, usuarios, adm):
    # D-51: con semana de campo en otra plaza, "Hoy te toca" solo trae esa plaza; al terminar, lo pospuesto regresa.
    # Pendiente en PLAZA 1: compromiso vencido con PRUEBA_Transportes Uno (cliente de la zona del EDN).
    edn = _rest(adm, "GET", "perfiles", params={"select": "id", "correo": f"eq.{usuarios['edn']}"}).json()[0]["id"]
    h = {"Prefer": "return=representation"}
    k = _rest(adm, "POST", "cuentas", headers=h, json={"id_crm": "PRUEBA_1001", "nombre": "PRUEBA_Transportes Uno",
              "subsegmento": "GRANDES TRANSPORTISTAS", "zona": "PRUEBA_Z1", "edn_id": edn}).json()[0]["id"]
    _rest(adm, "POST", "interacciones", headers=h, json={"cuenta_id": k, "usuario_id": edn,
          "fecha": (date.today() - timedelta(days=5)).isoformat(), "tipo": "llamada", "resultado": "con_interlocutor_interesado",
          "siguiente_paso": "Enviar propuesta", "siguiente_fecha": (date.today() - timedelta(days=3)).isoformat()})
    entrar(movil, BASE_URL, usuarios["edn"])
    movil.wait_for_selector("text=Mi avance de")
    assert "PRUEBA_Transportes Uno" in movil.inner_text("#hoy-te-toca")
    movil.click("#btn-campo")
    movil.fill("#campo-plaza", "PRUEBA PLAZA 2")
    movil.fill("#campo-desde", date.today().isoformat())
    movil.fill("#campo-hasta", (date.today() + timedelta(days=3)).isoformat())
    movil.click("text=Iniciar semana de campo")
    movil.wait_for_selector("#aviso-campo")
    assert "Semana de campo en PRUEBA PLAZA 2" in movil.inner_text("#aviso-campo")
    assert "Plaza de otra zona" in movil.inner_text("#aviso-campo")
    assert "pendientes de otras plazas pospuestos" in movil.inner_text("#aviso-campo")
    assert "0 pendientes" not in movil.inner_text("#aviso-campo")
    assert "PRUEBA_Transportes Uno" not in movil.inner_text(".movil-cuerpo")
    movil.locator("#aviso-campo button", has_text="Terminar").click()
    movil.wait_for_selector("#btn-campo")
    assert movil.locator("#aviso-campo").count() == 0
    assert "PRUEBA_Transportes Uno" in movil.inner_text("#hoy-te-toca")
    assert not movil.errores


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
    # C02-E4 (D-56): columnas en el orden del formato de Comercial; el expediente nuevo en "Prospecto Nuevo".
    pg.locator(".vista-lista [data-vista=tarjetas]").click()  # C04-E3: en computadora abre como tabla
    pg.wait_for_selector(".columna")
    cols = [t.split("\n")[0].strip() for t in pg.locator(".columna-cab").all_inner_texts()]
    assert cols == ["Prospecto Nuevo", "En Seguimiento", "Cotización Enviada", "En Negociación", "OK Venta",
                    "OK Entregado CAV", "Incorporado", "Cte. Sin Interés"], cols
    pg.locator(".columna[data-estatus=nuevo] a.ficha", has_text="PRUEBA_Carga Pesada Norte").click()
    pg.wait_for_selector("text=Entregado a Héctor R.")
    pg.fill("#c-num_bases", "3 bases")
    pg.fill("#c-monto_potencial_mes", "250000")
    pg.fill("#c-proxima_accion", "Visita a patio")
    pg.get_by_role("button", name="Guardar datos", exact=True).click()
    pg.wait_for_selector("text=Guardado.")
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
    pg.get_by_role("button", name="+ Agregar competencia").click()
    pg.fill("#comp-competencia", "PRUEBA Llantera Rival")
    pg.fill("#comp-precio", "7800")
    pg.select_option("#comp-evidencia", "true")
    pg.get_by_role("button", name="Guardar renglón").click()
    pg.locator("table", has_text="PRUEBA Llantera Rival").wait_for()
    assert pg.input_value("#c-num_bases") == "3 bases"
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
    fallas = []
    pagina.on("response", lambda r: r.status >= 400 and fallas.append(f"{r.status} {r.url[-60:]} {r.text()[:300]}"))
    t0 = time.time()
    entrar(pagina, BASE_URL, usuarios["direccion"])
    try:
        pagina.wait_for_selector("text=Llanta Camión total", timeout=15000)
    except Exception:
        raise AssertionError(pagina.inner_text("main")[-200:] + str(pagina.errores) + str(fallas))
    assert time.time() - t0 < 6  # login + tablero; el tablero solo debe tardar < 3 s
    pagina.wait_for_selector("text=Proyecto Pilar 1 · De dónde salen")
    assert "Ventas registradas al" in pagina.inner_text("#datos-al")   # D-44, siempre visible
    assert "Día hábil" in pagina.inner_text("#datos-al")
    assert pagina.locator(".kpi-et", has_text="Margen bruto").count() == 1   # contra el objetivo (D-42)
    assert pagina.locator("svg[role=img]").count() >= 4             # curva total + una gráfica por fuente (C02-E2)
    assert pagina.locator("h2", has_text="Por segmento").count() == 1
    assert pagina.locator("[role=tab]").count() == 6                # Mes / Año por fuente
    assert not pagina.errores


def test_e8_agenda_puente(pagina, usuarios):
    entrar(pagina, BASE_URL, usuarios["puente"])
    pagina.goto(BASE_URL + "/#/agenda")
    pagina.wait_for_selector("text=Agenda de hoy")
    pagina.wait_for_selector("text=Avance de los EDN")
    pagina.select_option("#quien", "equipo")
    pagina.wait_for_selector(".grupo")


# ------------------------------------------------------------------ C02-E5
def _perfil_id(adm, correo):
    return _rest(adm, "GET", "perfiles", params={"select": "id", "correo": f"eq.{correo}"}).json()[0]["id"]


def _ver_tripartita(navegador, usuarios, rol, cuenta, ruta="/#/agenda"):
    ctx = navegador.new_context(viewport={"width": 1440, "height": 900}, locale="es-MX")
    pg = ctx.new_page()
    entrar(pg, BASE_URL, usuarios[rol])
    pg.goto(BASE_URL + ruta)
    pg.wait_for_selector("#hoy-te-toca, #tripartitas, .vacio", timeout=30000)
    hay = cuenta in pg.inner_text("body")
    return ctx, pg, hay


def test_c02_e5_tripartita_en_las_4_agendas(navegador, servidor, usuarios, adm):
    """D-53: la tripartita aparece para EDN, Armando, Héctor Real y la ejecutiva; al marcarla desaparece de todas."""
    cuenta = "PRUEBA_Carga Pesada Norte"
    # El EDN la agenda desde la interacción.
    ctx = navegador.new_context(viewport={"width": 390, "height": 844}, locale="es-MX", is_mobile=True, has_touch=True)
    m = ctx.new_page()
    entrar(m, BASE_URL, usuarios["edn"])
    _abrir_carga_pesada(m)
    m.select_option("#tipo-visita", "Seg. Prospecto")
    m.select_option("#resultado", "con_interlocutor_interesado")
    m.select_option("#c-elegir", "nuevo")
    m.fill("#c-nombre", "PRUEBA Lic. Tripartita")
    m.fill("#c-puesto", "Director")
    m.select_option("#sig-paso", "Llamada tripartita")
    m.fill("#sig-fecha", date.today().isoformat())
    m.get_by_role("button", name="Guardar", exact=True).click()
    m.wait_for_selector("text=Llamada tripartita agendada")
    ctx.close()
    t = _rest(adm, "GET", "tripartitas", params={"select": "id,ejecutiva,estado,cuentas!inner(nombre)",
                                                   "cuentas.nombre": f"eq.{cuenta}", "estado": "eq.pendiente"}).json()
    assert len(t) >= 1
    clave = t[0]["ejecutiva"]
    # Liga temporal de la ejecutiva con el usuario PRUEBA de negociación (en producción la hace el Orquestador).
    previo = _rest(adm, "GET", "ejecutivas_negociacion", params={"select": "perfil_id", "clave": f"eq.{clave}"}).json()[0]["perfil_id"]
    _rest(adm, "PATCH", f"ejecutivas_negociacion?clave=eq.{clave}", json={"perfil_id": _perfil_id(adm, usuarios["negociacion"])})
    try:
        for rol in ("puente", "comercial", "negociacion"):
            c, pg, hay = _ver_tripartita(navegador, usuarios, rol, cuenta)
            assert hay and pg.locator("#tripartitas").count() == 1, rol
            assert not pg.errores if hasattr(pg, "errores") else True
            c.close()
        c, pg, hay = _ver_tripartita(navegador, usuarios, "edn", cuenta, ruta="/#/tablero")
        assert pg.locator(f"[data-tripartita]", has_text=cuenta).count() >= 1
        c.close()
        # Armando la marca realizada.
        c, pg, _ = _ver_tripartita(navegador, usuarios, "comercial", cuenta)
        for _ in range(len(t)):
            r = pg.locator("#tripartitas [data-tripartita]", has_text=cuenta).first
            r.locator("input").fill("PRUEBA hecha")
            r.get_by_role("button", name="Realizada").click()
            pg.wait_for_selector(f"text=Realizada: {cuenta}")
            pg.reload(); pg.wait_for_selector("#tripartitas")
        c.close()
        for rol in ("puente", "comercial", "negociacion"):
            c, pg, _ = _ver_tripartita(navegador, usuarios, rol, cuenta)
            assert pg.locator("#tripartitas [data-tripartita]", has_text=cuenta).count() == 0, rol
            c.close()
        c, pg, _ = _ver_tripartita(navegador, usuarios, "edn", cuenta, ruta="/#/tablero")
        assert pg.locator("[data-tripartita]", has_text=cuenta).count() == 0
        c.close()
    finally:
        _rest(adm, "PATCH", f"ejecutivas_negociacion?clave=eq.{clave}", json={"perfil_id": previo})


# ------------------------------------------------------------------ C02-E6
COLS_VENTAS = ["Fecha", "Anio", "Mes", "IdCliente", "Cliente", "Segmento", "Subsegmento", "Agrupador", "LineaNegocio",
               "Familia", "Producto", "Sucursal", "Ejecutivo", "Venta", "Utilidad_Bruta", "Unidades", "Zona"]


def _excel_sintetico(ruta):
    """Ventas sintéticas de ene 2030 (mes ficticio) con los casos de limpieza del script."""
    import pandas as pd
    filas = []
    for i in range(1, 41):
        filas.append([f"2030-01-{1 + i % 28:02d}", 2030, 1, f"PRUEBA_V{i % 7}", f"PRUEBA_Cliente {i % 7}", "TYCMORS",
                      "GRANDES TRANSPORTISTAS" if i % 2 else "PEQUEÑOS TRANSPORTISTAS", "", "LlantaCamion" if i % 5 else "Rin",
                      "HANKOOK", f"PRUEBA_P{i}", "PRUEBA_SUC1", "", f"${i * 1000:,}", f"({i})" if i % 9 == 0 else f"{i * 10}", i % 4 + 1, ""])
    filas.append(["2030-01-05", 2030, 1, "", "sin id", "TYCMORS", "", "", "LlantaCamion", "", "", "", "", "$1", "1", 1, ""])
    filas.append([None, None, None, None, None, "Total general", None, None, None, None, None, None, None, "$999", None, 999, None])
    filas.append([None, None, None, None, None, "Filtros aplicados: algo", None, None, None, None, None, None, None, None, None, None, None])
    import datetime as _dt
    filas[0][0] = _dt.datetime(2030, 1, 2)  # celda de tipo fecha, como la trae el ERP
    filas[1][0] = _dt.datetime(2030, 1, 31)
    pd.DataFrame(filas, columns=COLS_VENTAS).to_excel(ruta, index=False)


def test_c02_e6_carga_de_ventas_desde_admin_igual_que_el_script(pagina, usuarios, adm, tmp_path):
    from cargar_datos import SUBSEG_META, leer_ventas
    ruta = tmp_path / "VENTAS_2030_01.xlsx"
    _excel_sintetico(ruta)
    filas, descartadas = leer_ventas(ruta)
    lc = sum(f["unidades"] or 0 for f in filas if f["linea_negocio"] == "LlantaCamion")
    pilar = sum(f["unidades"] or 0 for f in filas if f["linea_negocio"] == "LlantaCamion" and f["segmento"] == "TYCMORS"
                and f["subsegmento"] in SUBSEG_META)
    try:
        pagina.consola = []
        pagina.on("console", lambda m: m.type == "error" and pagina.consola.append(m.text))
        entrar(pagina, BASE_URL, usuarios["admin"])
        pagina.goto(BASE_URL + "/#/admin")
        pagina.wait_for_selector("#cargas")
        pagina.select_option("#carga-tipo", "ventas")
        pagina.set_input_files("#carga-archivo", str(ruta))
        pagina.get_by_role("button", name="Leer archivo").click()
        try:
            pagina.wait_for_selector("#resumen-carga", timeout=60000)
        except Exception:
            raise AssertionError(pagina.inner_text("#cargas")[-300:] + str(pagina.errores) + str(getattr(pagina, "consola", "")))
        res = pagina.inner_text("#resumen-carga")
        assert f"{len(filas)} renglones" in res and f"{descartadas} descartados" in res, res
        fila_mes = pagina.locator("#resumen-carga tr", has_text="2030").inner_text()
        assert f"{lc:,.0f}" in fila_mes and f"{pilar:,.0f}" in fila_mes, (fila_mes, lc, pilar)
        pagina.get_by_role("button", name="Confirmar carga").click()
        try:
            pagina.wait_for_selector("text=Carga guardada", timeout=90000)
        except Exception:
            raise AssertionError(pagina.inner_text("#cargas")[:600] + str(pagina.errores) + str(pagina.consola))
        n = _rest(adm, "GET", "ventas", params={"select": "id", "anio": "eq.2030", "mes": "eq.1"},
                  headers={"Prefer": "count=exact", "Range": "0-0"}).headers["content-range"].split("/")[1]
        assert int(n) == len(filas)
        assert not pagina.errores
    finally:
        _rest(adm, "DELETE", "ventas?anio=eq.2030", headers={"Prefer": "return=minimal"})
        _rest(adm, "DELETE", "cargas?archivo=eq.VENTAS_2030_01.xlsx", headers={"Prefer": "return=minimal"})
        # La carga recalculó potencial y participación con ene 2030 como último mes: se regresan a los datos reales.
        try:
            _rest(adm, "POST", "rpc/recalcular_potencial", json={})
        except AssertionError as e:  # no tapar el error original de la prueba
            print(f"AVISO: no se recalculó el potencial al limpiar: {e}")


@pytest.mark.parametrize("rol", ["direccion", "puente", "edn"])
def test_c02_e6_no_admin_no_ve_ni_usa_cargas(pagina, usuarios, rol):
    entrar(pagina, BASE_URL, usuarios[rol])
    r = pagina.evaluate("""async () => {
      const { sb } = await import('/js/supabase.js');
      const x = await sb.rpc('carga_iniciar', { p_tipo: 'ventas', p_archivo: 'x.xlsx' });
      return x.error ? x.error.message : 'sin error';
    }""")
    assert "Solo el administrador" in r
