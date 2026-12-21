"""Guion del verificador: galería C-02 (capturas en galeria/C-02/, PNG ignorados por git).

Solo desarrollo (candado D-36 en cargar_entorno) y usuarios PRUEBA_. Datos sintéticos PRUEBA_ que se borran al final.
Uso: python tests/e2e/guiones/galeria_c02.py   (con python -m http.server 8080 arriba)
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(RAIZ / "tests" / "e2e"))

from comun import cargar_entorno  # noqa: E402
from crear_usuarios import Admin, usuarios_prueba  # noqa: E402
from utiles_e2e import BASE_URL, _rest, entrar, limpiar  # noqa: E402

SALIDA = RAIZ / "galeria" / "C-02"
SALIDA.mkdir(parents=True, exist_ok=True)
ESCRITORIO = {"width": 1440, "height": 900}
CELULAR = {"width": 390, "height": 844}
OBS: list[dict] = []
MIN = {"Prefer": "return=minimal"}
REP = {"Prefer": "return=representation"}
MERGE = {"Prefer": "return=minimal,resolution=merge-duplicates"}
SENSIBLES_TXT = ("Saldo", "saldo", "Margen", "margen", "Utilidad", "utilidad", "Límite", "Vencido $")
ESTADO: dict = {}


def _id(adm, correo):
    return _rest(adm, "GET", "perfiles", params={"select": "id", "correo": f"eq.{correo}"}).json()[0]["id"]


def preparar(adm, c):
    limpiar(adm)
    limpiar_extra(adm)
    _rest(adm, "POST", "sucursales?on_conflict=sucursal", headers=MERGE,
          json=[{"sucursal": "PRUEBA_SUC1", "ciudad": "PRUEBA Ciudad 1", "en_proyecto": True, "zona": "PRUEBA_Z1"},
                {"sucursal": "PRUEBA_SUC2", "ciudad": "PRUEBA Ciudad 2", "en_proyecto": True, "zona": "PRUEBA_Z2"}])
    _rest(adm, "POST", "regiones?on_conflict=sucursal", headers=MERGE,
          json=[{"sucursal": "PRUEBA_SUC1", "region": "LLYASA", "zona": "PRUEBA ZONA", "plaza": "PRUEBA PLAZA 1"},
                {"sucursal": "PRUEBA_SUC2", "region": "LLYASA", "zona": "PRUEBA ZONA", "plaza": "PRUEBA PLAZA 2"}])
    _rest(adm, "POST", "clientes", headers=MIN, json=[
        {"id_crm": "PRUEBA_1001", "cuenta": "PRUEBA_C1001", "cliente": "PRUEBA_Transportes Uno", "segmento": "TYCMORS",
         "subsegmento": "GRANDES TRANSPORTISTAS", "sucursal": "PRUEBA_SUC1", "camiones": 85,
         "saldo_vigente": 1000, "saldo_vencido": 500, "saldo_total": 1500, "potencial_llantas_mes": 70.8, "participacion": 0.12},
        {"id_crm": "PRUEBA_2001", "cuenta": "PRUEBA_C2001", "cliente": "PRUEBA_Fletes Dos", "segmento": "TYCMORS",
         "subsegmento": "MEDIANOS TRANSPORTISTAS", "sucursal": "PRUEBA_SUC2", "camiones": 30,
         "saldo_vigente": 0, "saldo_vencido": 0, "saldo_total": 0, "potencial_llantas_mes": 25, "participacion": 0.4},
        {"id_crm": "PRUEBA_3001", "cuenta": "PRUEBA_C3001", "cliente": "PRUEBA_Macro Sin Zona", "segmento": "TYCMORS",
         "subsegmento": "MACRO TRANSPORTISTAS", "sucursal": None, "camiones": 200,
         "saldo_vigente": 0, "saldo_vencido": 0, "saldo_total": 0, "potencial_llantas_mes": 166.7, "participacion": 0.05}])
    pros = [{"empresa": "PRUEBA_Carga Pesada Norte", "ciudad": "PRUEBA Ciudad 1", "subsegmento_estimado": "MACRO TRANSPORTISTAS",
             "en_top": True, "lugar_top": 1, "tipo": "Prospecto", "origen": "evergreen", "unidades": 120}]
    for i, n in enumerate(["Seguimiento", "Cotizacion", "Negociacion", "OK Venta", "Entregado CAV", "Incorporado", "Sin Interes"], start=2):
        pros.append({"empresa": f"PRUEBA_K{i} {n}", "ciudad": "PRUEBA Ciudad 1", "subsegmento_estimado": "GRANDES TRANSPORTISTAS",
                     "en_top": False, "lugar_top": None, "tipo": "Prospecto", "origen": "evergreen", "unidades": 40})
    _rest(adm, "POST", "prospectos", headers=MIN, json=pros)
    _rest(adm, "POST", "rpc/recalcular_zonas", json={})


def datos_sinteticos(adm, c):
    """Después de las capturas del tablero: caída, un solo mes, Crédito Express y expedientes del kanban."""
    # Caída (D-58): compra en sep-nov 2025 (histórico) y nada en sep-nov 2026 (ventas diarias).
    _rest(adm, "POST", "ventas_hist_mensual", headers=MIN, json=[
        {"idcliente": "PRUEBA_C1001", "cliente": "PRUEBA_Transportes Uno", "subsegmento": "GRANDES TRANSPORTISTAS",
         "linea_negocio": "LlantaCamion", "anio": 2025, "mes": m, "venta": 9_000_000, "piezas": 900, "zona": "PRUEBA_Z1"}
        for m in (9, 10, 11)] + [
        {"idcliente": "PRUEBA_C3001", "cliente": "PRUEBA_Macro Sin Zona", "subsegmento": "MACRO TRANSPORTISTAS",
         "linea_negocio": "LlantaCamion", "anio": 2026, "mes": 1, "venta": 50_000, "piezas": 5, "zona": None}])
    hoy = date.today()
    _rest(adm, "POST", "credito_express", headers=MIN, json=[
        {"idcliente": "PRUEBA_C1001", "cliente": "PRUEBA_Transportes Uno", "tipo": "PRUEBA", "plazo": "30",
         "limite": 111111, "saldo": 22222, "vencido": 3333, "fecha_lista": hoy.isoformat(), "archivo": "PRUEBA_ce.xlsx"},
        {"idcliente": "PRUEBA_C3001", "cliente": "PRUEBA_Macro Sin Zona", "tipo": "PRUEBA", "plazo": "30",
         "limite": 111111, "saldo": 22222, "vencido": 3333, "fecha_lista": hoy.isoformat(), "archivo": "PRUEBA_ce.xlsx"}])
    # Kanban: un expediente sintético por columna (además del que abre la interacción del EDN).
    edn = _id(adm, c["edn"])
    puente = _id(adm, c["puente"])
    hace = lambda d: (datetime.now(timezone.utc) - timedelta(days=d)).isoformat()  # noqa: E731
    estados = {
        "PRUEBA_K2 Seguimiento": {"etapa": "presentacion", "pres_medio": "presencial", "pres_fecha": hoy.isoformat(), "pres_resultado": "agendada"},
        "PRUEBA_K3 Cotizacion": {"etapa": "propuesta", "prop_estatus": "cotizacion_enviada", "prop_estatus_en": hace(10),
                                 "fecha_etapa": hace(10), "prop_volumen_mes": 40},
        "PRUEBA_K4 Negociacion": {"etapa": "propuesta", "prop_estatus": "en_negociacion", "prop_estatus_en": hace(2), "prop_volumen_mes": 60},
        "PRUEBA_K5 OK Venta": {"etapa": "conexion_ca", "prop_estatus": "ganada", "ca_validacion": "pendiente", "ca_entregado_en": hace(1)},
        "PRUEBA_K6 Entregado CAV": {"etapa": "conexion_ca", "prop_estatus": "ganada", "ca_validacion": "aceptada", "ca_entregado_en": hace(5),
                                    "ca_validado_en": hace(4)},
        "PRUEBA_K7 Incorporado": {"etapa": "incorporado", "prop_estatus": "ganada", "ca_validacion": "aceptada", "incorporado_en": hace(1)},
        "PRUEBA_K8 Sin Interes": {"etapa": "presentacion", "estado": "perdido", "motivo_estado": "PRUEBA sin interés"},
    }
    pr = _rest(adm, "GET", "prospectos", params={"select": "id,empresa", "empresa": "like.PRUEBA\\_K*"}).json()
    for p in pr:
        k = _rest(adm, "POST", "cuentas", headers=REP, json={"prospecto_id": p["id"], "nombre": p["empresa"],
                  "subsegmento": "GRANDES TRANSPORTISTAS", "zona": "PRUEBA_Z1", "edn_id": edn, "ciudad": "PRUEBA Ciudad 1"}).json()[0]
        cuerpo = {"cuenta_id": k["id"], "edn_id": edn, "responsable_id": puente, "primer_contacto_en": (hoy - timedelta(days=20)).isoformat()}
        cuerpo.update(estados[p["empresa"]])
        try:
            _rest(adm, "POST", "expedientes", headers=MIN, json=cuerpo)
        except AssertionError as e:
            OBS.append({"captura": "preparar-kanban", "fallo": f"{p['empresa']}: {str(e)[:200]}"})
        if p["empresa"] == "PRUEBA_K2 Seguimiento":
            # Compromiso vencido > 3 días (aviso D-55).
            _rest(adm, "POST", "interacciones", headers=MIN, json={"cuenta_id": k["id"], "usuario_id": edn,
                  "fecha": (hoy - timedelta(days=9)).isoformat(), "tipo": "llamada", "resultado": "con_interlocutor_interesado",
                  "siguiente_paso": "Enviar propuesta", "siguiente_fecha": (hoy - timedelta(days=6)).isoformat()})


def limpiar_extra(adm):
    for r in ("ventas_hist_mensual?idcliente=like.PRUEBA\\_*", "credito_express?idcliente=like.PRUEBA\\_*",
              "credito_express_entregas?idcliente=like.PRUEBA\\_*", "ventas?anio=eq.2030",
              "cargas?archivo=eq.VENTAS_2030_01.xlsx"):
        _rest(adm, "DELETE", r, headers=MIN)


def restaurar_potencial(pg):
    r = pg.evaluate("""async () => {
      const { sb } = await import('/js/supabase.js');
      const x = await sb.rpc('recalcular_potencial');
      return x.error ? 'error: ' + x.error.message : 'ok ' + x.data;
    }""")
    print("recalcular_potencial:", r, flush=True)
    if not str(r).startswith("ok"):
        OBS.append({"captura": "restaurar_potencial", "fallo": r})


class Sesion:
    def __init__(self, nav, rol, correo, movil=False):
        opts = {"viewport": CELULAR if movil else ESCRITORIO, "locale": "es-MX"}
        if movil:
            opts.update(is_mobile=True, has_touch=True)
        self.ctx = nav.new_context(**opts)
        self.pg = self.ctx.new_page()
        self.pg.set_default_timeout(30000)
        self.ancho = (CELULAR if movil else ESCRITORIO)["width"]
        self.rol = rol
        self.errores: list[str] = []
        self.pg.on("pageerror", lambda e: self.errores.append(f"pageerror: {e}"))
        self.pg.on("console", lambda m: self.errores.append(f"console.{m.type}: {m.text}") if m.type in ("error", "warning") else None)
        self.pg.on("response", lambda r: self.errores.append(f"HTTP {r.status} {r.url.split('?')[0]}") if r.status >= 400 else None)
        self.llaves: set[str] = set()
        self.pg.on("response", self._espiar)
        for intento in range(3):
            entrar(self.pg, BASE_URL, correo, esperar_app=False)
            try:
                self.pg.wait_for_selector("nav[aria-label='Menú principal']", timeout=40000)
                break
            except Exception:  # noqa: BLE001
                if intento == 2:
                    raise
                self.pg.wait_for_timeout(15000)

    def _espiar(self, r):
        if "supabase.co/rest/v1" not in r.url:
            return
        try:
            cuerpo = r.json()
        except Exception:  # noqa: BLE001
            return

        def llaves(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    self.llaves.add(k)
                    llaves(v)
            elif isinstance(o, list):
                for v in o:
                    llaves(v)
        llaves(cuerpo)

    def ir(self, hash_, esperar=None):
        self.pg.goto(BASE_URL + "/" + hash_)
        if esperar:
            self.pg.wait_for_selector(esperar, timeout=30000)
        self.pg.wait_for_load_state("networkidle")
        self.pg.wait_for_timeout(500)

    def foto(self, nombre, que):
        self.pg.wait_for_load_state("networkidle")
        self.pg.wait_for_timeout(500)
        ruta = SALIDA / f"{nombre}.png"
        if self.ancho == CELULAR["width"]:
            alto = self.pg.evaluate("document.documentElement.scrollHeight")
            self.pg.set_viewport_size({"width": CELULAR["width"], "height": max(CELULAR["height"], alto)})
            self.pg.wait_for_timeout(300)
            self.pg.screenshot(path=str(ruta))
            self.pg.set_viewport_size(CELULAR)
        else:
            self.pg.screenshot(path=str(ruta), full_page=True)
        desb = self.pg.evaluate("""(ancho) => {
          const r = [];
          if (document.documentElement.scrollWidth > ancho) r.push('página: scrollWidth ' + document.documentElement.scrollWidth);
          for (const e of document.querySelectorAll('main *, nav *, header *')) {
            const b = e.getBoundingClientRect();
            if (b.width && b.right > ancho + 1 && getComputedStyle(e).position !== 'fixed' && !e.closest('.tabla-caja, .kanban, .columnas')) {
              r.push((e.tagName + '.' + (typeof e.className === 'string' ? e.className : '')).slice(0, 40) + ' right=' + Math.round(b.right));
              if (r.length > 5) break;
            }
          }
          const rotos = [];
          const t = document.body.innerText;
          for (const p of ['undefined', 'NaN', 'null', '[object Object]', 'Invalid Date']) if (t.includes(p)) rotos.push(p);
          return { desb: r, rotos };
        }""", self.ancho)
        texto = self.pg.locator("body").inner_text()
        sens = [s for s in SENSIBLES_TXT if s in texto] if self.rol in ("edn", "coord_ca", "negociacion") else []
        sens_red = sorted(self.llaves & {"saldo_vencido", "saldo_total", "saldo_vigente", "utilidad_bruta", "margen_pct",
                                         "utilidad", "limite", "saldo", "vencido"}) if self.rol in ("edn", "coord_ca", "negociacion") else []
        OBS.append({"captura": nombre, "que": que, "rol": self.rol, "errores": list(self.errores),
                    "desbordes": desb["desb"], "textos_rotos": desb["rotos"], "sensibles_en_texto": sens, "sensibles_en_red": sens_red})
        self.errores.clear()
        print("ok", nombre, flush=True)

    def cerrar(self):
        self.ctx.close()


def paso(f):
    try:
        f()
    except Exception as e:  # noqa: BLE001
        OBS.append({"captura": f.__name__, "fallo": f"{type(e).__name__}: {str(e)[:400]}"})
        print("FALLO", f.__name__, str(e)[:400], flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    v = cargar_entorno("dev")
    if "pjitaqtizaoajezcagwy" not in v["SUPABASE_URL_DEV"]:
        sys.exit("SUPABASE_URL_DEV no es el proyecto de desarrollo.")
    adm = Admin(v["SUPABASE_URL_DEV"], v["SUPABASE_SERVICE_KEY_DEV"])
    c = usuarios_prueba(adm)
    ESTADO["trip_ultima"] = _rest(adm, "GET", "configuracion", params={"select": "valor", "clave": "eq.tripartita_ultima"}).json()
    ESTADO["ejecutivas"] = _rest(adm, "GET", "ejecutivas_negociacion", params={"select": "clave,perfil_id"}).json()
    preparar(adm, c)
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as p:
            nav = p.chromium.launch()
            correr(nav, c, adm)
            nav.close()
    finally:
        for e in ESTADO["ejecutivas"]:
            _rest(adm, "PATCH", f"ejecutivas_negociacion?clave=eq.{e['clave']}", headers=MIN, json={"perfil_id": e["perfil_id"]})
        if ESTADO["trip_ultima"]:
            _rest(adm, "PATCH", "configuracion?clave=eq.tripartita_ultima", headers=MIN, json={"valor": ESTADO["trip_ultima"][0]["valor"]})
        limpiar(adm)
        limpiar_extra(adm)
        (SALIDA / "_observaciones.json").write_text(json.dumps(OBS, ensure_ascii=False, indent=1), encoding="utf-8")


def correr(nav, c, adm):
    # ---------------- E2 tablero (antes de meter ventas sintéticas)
    def e2_direccion():
        s = Sesion(nav, "direccion", c["direccion"])
        s.pg.wait_for_selector("text=Proyecto Pilar 1 · De dónde salen", timeout=30000)
        s.pg.wait_for_selector("svg[role=img]")
        s.foto("E2-01-tablero-direccion-completo", "Tablero v2 completo (direccion), periodo por omisión")
        s.pg.evaluate("window.scrollTo(0, 0)")
        s.pg.screenshot(path=str(SALIDA / "E2-02-tablero-direccion-encabezado-kpi.png"))
        OBS.append({"captura": "E2-02-tablero-direccion-encabezado-kpi", "que": "Primer pantallazo 1440x900: encabezado y KPI", "rol": "direccion"})
        tabs = s.pg.locator("[role=tab]", has_text="Año")
        for i in range(tabs.count()):
            tabs.nth(i).click()
        s.pg.locator("text=Proyecto Pilar 1 · De dónde salen").scroll_into_view_if_needed()
        s.foto("E2-03-tablero-direccion-fuentes-vista-anio", "Tablero con las 3 fuentes en la vista Año")
        s.cerrar()

    def e2_admin():
        s = Sesion(nav, "admin", c["admin"])
        s.pg.wait_for_selector("text=Proyecto Pilar 1 · De dónde salen", timeout=30000)
        s.foto("E2-04-tablero-admin-completo", "Tablero v2 completo (admin)")
        s.cerrar()

    def e2_edn():
        s = Sesion(nav, "edn", c["edn"], movil=True)
        s.pg.wait_for_selector("text=Mi avance de")
        s.foto("E2-05-edn-inicio-meta", "Inicio del EDN (390 px) con Mi avance contra la meta")
        s.cerrar()

    for f in (e2_direccion, e2_admin, e2_edn):
        paso(f)

    datos_sinteticos(adm, c)

    # ---------------- E3 EDN celular
    def abrir_carga(s):
        s.pg.locator("nav.nav-inferior a", has_text="Interacción").click()
        s.pg.fill("#buscar-empresa", "PRUEBA_Carga")
        s.pg.click("text=PRUEBA_Carga Pesada Norte")
        s.pg.wait_for_selector("text=Objetivo de hoy:")

    def e3_interaccion():
        s = Sesion(nav, "edn", c["edn"], movil=True)
        abrir_carga(s)
        s.foto("E3-01-interaccion-v2-vacia", "Interacción v2 recién abierta (Carga Pesada Norte)")
        s.pg.locator("button.seg", has_text="Presencial").first.click()
        s.pg.select_option("#tipo-visita", "Prospecto")
        s.pg.select_option("#resultado", "con_interlocutor_interesado")
        s.pg.select_option("#c-elegir", "nuevo")
        s.pg.fill("#c-nombre", "PRUEBA Ing. Raúl")
        s.pg.fill("#c-medio", "656 000 0000")
        s.pg.select_option("#sig-paso", "Presentación con Héctor Real")
        s.pg.fill("#sig-fecha", (date.today() + timedelta(days=2)).isoformat())
        s.pg.fill("#acuerdos", "PRUEBA: presentar a Héctor Real el jueves")
        s.pg.fill("#monto", "250000")
        s.foto("E3-02-interaccion-falta-puesto", "Aviso de qué falta para abrir expediente (sin puesto)")
        s.pg.fill("#c-puesto", "Gerente de Flota")
        s.foto("E3-03-interaccion-se-abrira-expediente", "Formulario completo: Se abrirá el expediente")
        s.pg.get_by_role("button", name="Guardar", exact=True).click()
        s.pg.wait_for_selector("text=se abrió el expediente")
        s.foto("E3-04-interaccion-guardada-expediente", "Confirmación: se abrió el expediente (Prospecto Nuevo)")
        # Segunda interacción: contacto guardado + tripartita.
        s.ir("#/tablero", "text=Mi avance de")
        abrir_carga(s)
        s.pg.select_option("#tipo-visita", "Seg. Prospecto")
        s.pg.select_option("#resultado", "pide_propuesta")
        s.pg.select_option("#c-elegir", index=1)
        s.pg.select_option("#sig-paso", "Llamada tripartita")
        s.pg.fill("#sig-fecha", date.today().isoformat())
        s.pg.wait_for_selector("text=Llamada tripartita:")
        s.foto("E3-05-interaccion-contacto-guardado-tripartita", "Contacto guardado elegido + Llamada tripartita con participantes")
        s.pg.get_by_role("button", name="Guardar", exact=True).click()
        s.pg.wait_for_selector("text=Llamada tripartita agendada")
        s.foto("E3-06-interaccion-tripartita-agendada", "Confirmación de tripartita agendada")
        s.cerrar()

    def e3_campo():
        s = Sesion(nav, "edn", c["edn"], movil=True)
        s.pg.wait_for_selector("text=Mi avance de")
        s.pg.click("#btn-campo")
        s.pg.fill("#campo-plaza", "PRUEBA PLAZA 2")
        s.pg.fill("#campo-desde", date.today().isoformat())
        s.pg.fill("#campo-hasta", (date.today() + timedelta(days=3)).isoformat())
        s.foto("E3-07-semana-campo-formulario", "Formulario Semana de campo")
        s.pg.click("text=Iniciar semana de campo")
        s.pg.wait_for_selector("#aviso-campo")
        s.foto("E3-08-semana-campo-activa", "Inicio con semana de campo activa (aviso y Hoy te toca filtrado)")
        s.pg.locator("#aviso-campo button", has_text="Terminar").click()
        s.pg.wait_for_selector("#btn-campo")
        s.foto("E3-09-inicio-edn-tras-terminar", "Inicio del EDN tras terminar la semana (tripartita y Crédito Express)")
        s.cerrar()

    def e3_clientes():
        s = Sesion(nav, "edn", c["edn"], movil=True)
        s.ir("#/clientes", "#filtro-caida")
        s.foto("E3-10-clientes-edn", "Clientes del EDN con columnas Potencial/Participación")
        s.pg.click("#filtro-caida")
        s.pg.wait_for_timeout(1500)
        s.foto("E3-11-clientes-filtro-caida", "Clientes con filtro Caída activo")
        s.ir("#/clientes/PRUEBA_1001", "text=PRUEBA_Transportes Uno")
        s.pg.wait_for_selector("text=Potencial llantas/mes")
        s.foto("E3-12-ficha-potencial-credito-express", "Ficha con Potencial, caída 3 meses y Crédito Express (EDN)")
        s.cerrar()

    for f in (e3_interaccion, e3_campo, e3_clientes):
        paso(f)

    # ---------------- E4 puente escritorio
    def e4():
        s = Sesion(nav, "puente", c["puente"])
        s.ir("#/incorporacion", ".columna")
        s.foto("E4-01-kanban-8-columnas", "Kanban de Incorporación con las 8 columnas de Comercial")
        s.pg.locator(".columna[data-estatus=nuevo] a.ficha", has_text="PRUEBA_Carga Pesada Norte").click()
        s.pg.wait_for_selector("text=Seguimiento comercial")
        s.pg.fill("#c-num_bases", "3 bases")
        s.pg.fill("#c-monto_potencial_mes", "250000")
        s.pg.fill("#c-proxima_accion", "Visita a patio")
        s.pg.get_by_role("button", name="Guardar datos", exact=True).click()
        s.pg.wait_for_selector("text=Guardado.")
        s.pg.wait_for_timeout(1200)
        s.foto("E4-02-expediente-prospecto-nuevo-seguimiento", "Expediente en Prospecto Nuevo con Seguimiento comercial")
        s.pg.get_by_role("button", name="Tomar", exact=True).click()
        s.pg.get_by_role("heading", name="1. Presentación").wait_for()
        s.pg.select_option("#f-pres_medio", "presencial")
        s.pg.fill("#f-pres_fecha", date.today().isoformat())
        s.pg.select_option("#f-pres_resultado", "realizada")
        s.pg.get_by_role("button", name="Avanzar", exact=True).click()
        s.pg.get_by_role("heading", name="2. Inteligencia").wait_for()
        s.pg.get_by_role("button", name="+ Agregar competencia").click()
        s.foto("E4-03-competencia-formulario", "Inteligencia: formulario de renglón de Competencia")
        s.pg.fill("#comp-competencia", "PRUEBA Llantera Rival")
        s.pg.fill("#comp-marcas", "PRUEBA Marca X")
        s.pg.fill("#comp-aplicacion", "Tracción")
        s.pg.fill("#comp-medida", "11R22.5")
        s.pg.fill("#comp-precio", "7800")
        s.pg.select_option("#comp-evidencia", "true")
        s.pg.select_option("#comp-llamada_validacion", "false")
        s.pg.get_by_role("button", name="Guardar renglón").click()
        s.pg.locator("table", has_text="PRUEBA Llantera Rival").wait_for()
        s.foto("E4-04-expediente-inteligencia-competencia", "Expediente en Inteligencia con tabla de Competencia")
        s.ir("#/incorporacion", ".columna")
        s.foto("E4-05-kanban-con-avance", "Kanban tras tomar y avanzar el expediente")
        s.cerrar()

    paso(e4)

    # ---------------- E5 agendas
    def e5_puente():
        s = Sesion(nav, "puente", c["puente"])
        s.ir("#/agenda", "text=Agenda de hoy")
        s.pg.wait_for_selector("#tripartitas, .vacio")
        s.foto("E5-01-agenda-puente", "Agenda de Héctor Real: avisos, tripartitas, grupos 11-13")
        if s.pg.locator("#quien").count():
            s.pg.select_option("#quien", "equipo")
            s.pg.wait_for_timeout(1500)
            s.foto("E5-02-agenda-puente-equipo", "Agenda de Héctor Real: vista equipo")
        s.cerrar()

    def e5_comercial():
        s = Sesion(nav, "comercial", c["comercial"])
        s.ir("#/agenda", "#tripartitas, .vacio")
        s.foto("E5-03-agenda-comercial", "Agenda de Comercial: avisos, tripartitas y resumen por EDN")
        s.cerrar()

    def e5_negociacion():
        t = _rest(adm, "GET", "tripartitas", params={"select": "ejecutiva,cuentas!inner(nombre)",
                                                       "cuentas.nombre": "like.PRUEBA\\_*", "estado": "eq.pendiente"}).json()
        if t:
            _rest(adm, "PATCH", f"ejecutivas_negociacion?clave=eq.{t[0]['ejecutiva']}", headers=MIN,
                  json={"perfil_id": _id(adm, c["negociacion"])})
        else:
            OBS.append({"captura": "E5-04", "fallo": "No hay tripartita PRUEBA_ pendiente para ligar a negociación"})
        s = Sesion(nav, "negociacion", c["negociacion"])
        s.ir("#/agenda", "#tripartitas, .vacio")
        s.foto("E5-04-agenda-negociacion", "Agenda de Negociación: sus llamadas tripartitas")
        s.cerrar()

    for f in (e5_puente, e5_comercial, e5_negociacion):
        paso(f)

    # ---------------- E6 admin cargas
    def e6():
        from test_flujos import _excel_sintetico
        tmp = Path(tempfile.mkdtemp())
        ruta = tmp / "VENTAS_2030_01.xlsx"
        _excel_sintetico(ruta)
        s = Sesion(nav, "admin", c["admin"])
        s.ir("#/admin", "#cargas")
        s.pg.locator("#cargas").scroll_into_view_if_needed()
        s.foto("E6-01-admin-cargas", "Admin con la sección Cargas de datos")
        s.pg.select_option("#carga-tipo", "ventas")
        s.pg.set_input_files("#carga-archivo", str(ruta))
        s.pg.get_by_role("button", name="Leer archivo").click()
        s.pg.wait_for_selector("#resumen-carga", timeout=60000)
        s.pg.locator("#resumen-carga").scroll_into_view_if_needed()
        s.foto("E6-02-cargas-resumen-antes-de-confirmar", "Resumen del Excel sintético (ene 2030) antes de confirmar")
        s.pg.get_by_role("button", name="Confirmar carga").click()
        s.pg.wait_for_selector("text=Carga guardada", timeout=90000)
        s.foto("E6-03-cargas-controles-despues", "Tabla de controles tras confirmar la carga sintética")
        # La confirmación recalcula potencial y participación de todos los clientes con 2030 como último mes:
        # se borra la carga sintética y se vuelve a recalcular con los meses reales de dev.
        limpiar_extra(adm)
        restaurar_potencial(s.pg)
        s.cerrar()
        ruta.unlink(missing_ok=True)

    paso(e6)


if __name__ == "__main__":
    main()
