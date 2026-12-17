"""Guion del verificador: galería C-01 (capturas en galeria/C-01/, PNG ignorados por git).

Solo desarrollo y usuarios PRUEBA_. Datos sintéticos PRUEBA_ que se borran al final con limpiar(adm).
Uso: python tests/e2e/guiones/galeria_c01.py   (con python -m http.server 8080 arriba)
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(RAIZ / "tests" / "e2e"))

from comun import cargar_entorno  # noqa: E402
from crear_usuarios import Admin, usuarios_prueba  # noqa: E402
from utiles_e2e import BASE_URL, _rest, entrar, limpiar  # noqa: E402

SALIDA = RAIZ / "galeria" / "C-01"
SALIDA.mkdir(parents=True, exist_ok=True)
ESCRITORIO = {"width": 1440, "height": 900}
CELULAR = {"width": 390, "height": 844}
OBS: list[dict] = []


def preparar(adm):
    h = {"Prefer": "return=minimal,resolution=merge-duplicates"}
    limpiar(adm)
    _rest(adm, "POST", "sucursales?on_conflict=sucursal", headers=h,
          json=[{"sucursal": "PRUEBA_SUC1", "ciudad": "PRUEBA Ciudad 1", "en_proyecto": True, "zona": "PRUEBA_Z1"},
                {"sucursal": "PRUEBA_SUC2", "ciudad": "PRUEBA Ciudad 2", "en_proyecto": True, "zona": "PRUEBA_Z2"}])
    _rest(adm, "POST", "clientes", headers={"Prefer": "return=minimal"}, json=[
        {"id_crm": "PRUEBA_1001", "cuenta": "PRUEBA_C1001", "cliente": "PRUEBA_Transportes Uno", "segmento": "TYCMORS",
         "subsegmento": "GRANDES TRANSPORTISTAS", "sucursal": "PRUEBA_SUC1", "camiones": 85,
         "saldo_vigente": 1000, "saldo_vencido": 500, "saldo_total": 1500},
        {"id_crm": "PRUEBA_2001", "cuenta": "PRUEBA_C2001", "cliente": "PRUEBA_Fletes Dos", "segmento": "TYCMORS",
         "subsegmento": "MEDIANOS TRANSPORTISTAS", "sucursal": "PRUEBA_SUC2", "camiones": 30,
         "saldo_vigente": 0, "saldo_vencido": 0, "saldo_total": 0}])
    _rest(adm, "POST", "prospectos", headers={"Prefer": "return=minimal"}, json=[
        {"empresa": "PRUEBA_Carga Pesada Norte", "ciudad": "PRUEBA Ciudad 1", "subsegmento_estimado": "MACRO TRANSPORTISTAS",
         "en_top": True, "lugar_top": 1, "tipo": "Prospecto", "origen": "evergreen", "unidades": 120},
        {"empresa": "PRUEBA_Autotransportes Sur", "ciudad": "PRUEBA Ciudad 2", "subsegmento_estimado": "GRANDES TRANSPORTISTAS",
         "en_top": True, "lugar_top": 2, "tipo": "Prospecto", "origen": "evergreen", "unidades": 60}])
    _rest(adm, "POST", "rpc/recalcular_zonas", json={})


class Sesion:
    def __init__(self, nav, rol, correo, movil=False):
        opts = {"viewport": CELULAR if movil else ESCRITORIO, "locale": "es-MX"}
        if movil:
            opts.update(is_mobile=True, has_touch=True)
        self.ctx = nav.new_context(**opts)
        self.pg = self.ctx.new_page()
        self.ancho = (CELULAR if movil else ESCRITORIO)["width"]
        self.rol = rol
        self.errores: list[str] = []
        self.pg.on("pageerror", lambda e: self.errores.append(f"pageerror: {e}"))
        self.pg.on("console", lambda m: self.errores.append(f"console.{m.type}: {m.text}") if m.type in ("error", "warning") else None)
        self.pg.on("response", lambda r: self.errores.append(f"HTTP {r.status} {r.url.split('?')[0]}") if r.status >= 400 else None)
        if correo:
            for intento in range(3):
                entrar(self.pg, BASE_URL, correo, esperar_app=False)
                try:
                    self.pg.wait_for_selector("nav[aria-label='Menú principal']", timeout=40000)
                    break
                except Exception:  # noqa: BLE001
                    self.errores.append(f"login intento {intento + 1} sin menú: " + self.pg.locator('body').inner_text()[:150])
                    if intento == 2:
                        raise
                    self.pg.wait_for_timeout(15000)

    def ir(self, hash_, esperar=None):
        self.pg.goto(BASE_URL + "/" + hash_)
        if esperar:
            self.pg.wait_for_selector(esperar, timeout=15000)
        self.pg.wait_for_load_state("networkidle")
        self.pg.wait_for_timeout(500)

    def foto(self, nombre, que):
        self.pg.wait_for_load_state("networkidle")
        self.pg.wait_for_timeout(400)
        ruta = SALIDA / f"{nombre}.png"
        if self.ancho == CELULAR["width"]:
            # La barra inferior es fija: se agranda la ventana al alto del documento para que no tape contenido.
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
            if (b.width && b.right > ancho + 1 && getComputedStyle(e).position !== 'fixed') {
              r.push((e.tagName + '.' + (e.className && e.className.baseVal === undefined ? e.className : '')).slice(0, 40) + ' right=' + Math.round(b.right));
              if (r.length > 5) break;
            }
            if (e.children.length === 0 && e.scrollWidth > e.clientWidth + 1 && ['hidden', 'clip'].includes(getComputedStyle(e).overflowX)
                && getComputedStyle(e).textOverflow !== 'ellipsis') {
              r.push('texto recortado en ' + e.tagName + ': ' + (e.textContent || '').slice(0, 30));
            }
          }
          const rotos = [];
          const t = document.body.innerText;
          for (const p of ['undefined', 'NaN', 'null', '[object Object]', 'Invalid Date']) if (t.includes(p)) rotos.push(p);
          return { desb: r, rotos };
        }""", self.ancho)
        OBS.append({"captura": nombre, "que": que, "rol": self.rol, "errores": list(self.errores),
                    "desbordes": desb["desb"], "textos_rotos": desb["rotos"]})
        self.errores.clear()
        print("ok", nombre, flush=True)

    def cerrar(self):
        self.ctx.close()


def paso(f):
    try:
        f()
    except Exception as e:  # noqa: BLE001
        OBS.append({"captura": f.__name__, "fallo": f"{type(e).__name__}: {str(e)[:300]}"})
        print("FALLO", f.__name__, e, flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    v = cargar_entorno("dev")
    adm = Admin(v["SUPABASE_URL_DEV"], v["SUPABASE_SERVICE_KEY_DEV"])
    correos = usuarios_prueba(adm)
    preparar(adm)
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as p:
            nav = p.chromium.launch()
            correr(nav, correos)
            nav.close()
    finally:
        limpiar(adm)
        (SALIDA / "_observaciones.json").write_text(json.dumps(OBS, ensure_ascii=False, indent=1), encoding="utf-8")


def correr(nav, c):
    # ---------------- E3
    def e3_login():
        s = Sesion(nav, "anon", None)
        s.ir("")
        s.pg.wait_for_selector("#correo")
        s.foto("E3-01-login", "Pantalla de inicio de sesión")
        s.cerrar()

    def e3_menus():
        for i, rol in enumerate(["admin", "direccion", "puente", "coord_ca", "negociacion"], start=2):
            s = Sesion(nav, rol, c[rol])
            s.pg.wait_for_selector("h1")
            s.foto(f"E3-{i:02d}-menu-{rol}", f"Menú y pantalla inicial de {rol}")
            s.cerrar()

    def e3_edn():
        s = Sesion(nav, "edn", c["edn"], movil=True)
        s.pg.wait_for_selector("text=Hoy te toca")
        s.foto("E3-07-edn-movil-inicio", "Inicio del EDN en celular")
        s.ir("#/admin", "text=No tienes acceso")
        s.foto("E3-08-edn-sin-acceso-admin", "EDN en #/admin")
        s.cerrar()

    for f in (e3_login, e3_menus, e3_edn):
        paso(f)

    # ---------------- E4
    def e4_dir():
        s = Sesion(nav, "direccion", c["direccion"])
        s.ir("#/clientes", "table")
        s.foto("E4-01-clientes-lista-direccion", "Lista de clientes como direccion")
        s.ir("#/clientes/PRUEBA_1001", "text=PRUEBA_Transportes Uno")
        s.foto("E4-02-ficha-direccion-con-saldos", "Ficha del cliente sintético como direccion")
        s.cerrar()

    def e4_edn():
        s = Sesion(nav, "edn", c["edn"], movil=True)
        s.ir("#/clientes/PRUEBA_1001", "text=PRUEBA_Transportes Uno")
        txt = s.pg.locator("main").inner_text()
        if "Saldo total" in txt or "Margen" in txt:
            OBS.append({"captura": "E4-03", "fallo": "La ficha del EDN muestra Saldo total o Margen"})
        s.foto("E4-03-ficha-edn-sin-saldos", "Misma ficha como EDN (celular)")
        s.cerrar()

    def e4_corr():
        s = Sesion(nav, "puente", c["puente"])
        s.ir("#/clientes/PRUEBA_1001", "text=PRUEBA_Transportes Uno")
        s.pg.click("text=Solicitar corrección de datos")
        s.pg.select_option("#corr-campo", "camiones")
        s.pg.fill("#corr-propuesto", "90")
        s.pg.fill("#corr-coment", "PRUEBA: dato sintético del verificador")
        s.foto("E4-04-formulario-correccion", "Formulario de solicitud de corrección")
        s.pg.click("text=Enviar solicitud")
        s.pg.wait_for_selector("text=Solicitud enviada al administrador.")
        s.cerrar()
        s = Sesion(nav, "admin", c["admin"])
        s.ir("#/admin", "text=PRUEBA_Transportes Uno")
        s.foto("E4-05-admin-bandeja", "Admin con bandeja de solicitudes")
        s.cerrar()

    for f in (e4_dir, e4_edn, e4_corr):
        paso(f)

    # ---------------- E5
    def e5():
        s = Sesion(nav, "edn", c["edn"], movil=True)
        s.pg.locator("nav.nav-inferior a", has_text="Interacción").click()
        s.pg.fill("#buscar-empresa", "PRUEBA_")
        s.pg.wait_for_selector("text=PRUEBA_Carga Pesada Norte")
        s.foto("E5-01-interaccion-buscador", "Buscador de empresa (celular)")
        s.pg.click("text=PRUEBA_Carga Pesada Norte")
        s.pg.wait_for_selector("text=Objetivo de hoy:")
        s.pg.locator("button.seg", has_text="WhatsApp").click()
        s.pg.select_option("#resultado", "con_interlocutor_interesado")
        s.pg.fill("#c-nombre", "PRUEBA Ing. Raúl")
        s.pg.fill("#c-puesto", "Gerente de Flota")
        s.pg.fill("#c-medio", "656 000 0000")
        s.pg.fill("#sig-paso", "Presentación con H. Real")
        s.pg.check("#pasar")
        s.foto("E5-02-interaccion-formulario", "Formulario de interacción lleno, con Pasar a Héctor Real")
        s.pg.click("text=Guardar")
        s.pg.wait_for_selector("text=primer contacto registrado")
        s.foto("E5-03-interaccion-guardada", "Confirmación de primer contacto")
        # D-15
        s.ir("#/tablero")
        s.ir("#/interaccion", "#buscar-empresa")
        s.pg.locator("summary", has_text="Nueva empresa").click()
        s.pg.fill("#nueva-nombre", "PRUEBA_Hombre Camión Nuevo")
        s.pg.select_option("#nueva-sub", "HOMBRES CAMION")
        s.pg.click("text=Usar esta empresa")
        s.pg.wait_for_selector("text=No cuenta para la meta")
        s.foto("E5-04-aviso-d15-hombre-camion", "Aviso D-15 con Hombres camión (Pasar a HR deshabilitado)")
        # D-33
        s.ir("#/tablero")
        s.ir("#/interaccion", "#buscar-empresa")
        s.pg.fill("#buscar-empresa", "PRUEBA_Autotransportes")
        s.pg.click("text=PRUEBA_Autotransportes Sur")
        s.pg.wait_for_selector("text=Esta empresa es de la zona")
        s.foto("E5-05-aviso-d33-otra-zona", "Aviso D-33 con prospecto de otra zona")
        s.pg.locator("button.seg", has_text="Llamada").click()
        s.pg.select_option("#resultado", "con_interlocutor_interesado")
        s.pg.fill("#c-nombre", "PRUEBA Lic. Sur")
        s.pg.fill("#c-puesto", "Director")
        s.pg.fill("#c-medio", "656 000 0001")
        s.pg.check("#pasar")
        s.pg.click("text=Guardar")
        s.pg.wait_for_selector("text=Listo")
        s.cerrar()

    paso(e5)

    # ---------------- E6
    def e6():
        s = Sesion(nav, "puente", c["puente"])
        s.ir("#/incorporacion", "a.ficha")
        s.foto("E6-01-kanban-por-tomar", "Kanban de Incorporación con expedientes en Por tomar")
        s.pg.locator("a.ficha", has_text="PRUEBA_Carga Pesada Norte").click()
        s.pg.get_by_role("button", name="Tomar", exact=True).wait_for()
        s.foto("E6-02-expediente-por-tomar", "Expediente en Por tomar")
        s.pg.get_by_role("button", name="Tomar", exact=True).click()
        s.pg.get_by_role("heading", name="1. Presentación").wait_for()
        s.foto("E6-03-expediente-presentacion", "Expediente en 1. Presentación")
        hoy = time.strftime("%Y-%m-%d")
        av = lambda: s.pg.get_by_role("button", name="Avanzar", exact=True).click()  # noqa: E731
        s.pg.select_option("#f-pres_medio", "presencial")
        s.pg.fill("#f-pres_fecha", hoy)
        s.pg.select_option("#f-pres_resultado", "realizada")
        av()
        s.pg.get_by_role("heading", name="2. Inteligencia").wait_for()
        s.pg.fill("#f-int_decide_nombre", "PRUEBA Decide")
        s.pg.fill("#f-int_decide_puesto", "Director General")
        s.pg.fill("#f-int_consumo_mes", "80")
        s.pg.fill("#f-int_compra_a", "PRUEBA Competidor")
        av()
        s.pg.get_by_role("heading", name="3. Propuesta").wait_for()
        s.pg.fill("#f-prop_volumen_mes", "60")
        s.pg.fill("#f-prop_precio_condiciones", "PRUEBA lista -5%, 30 días")
        s.pg.select_option("#f-prop_estatus", "ganada")
        av()
        s.pg.get_by_role("heading", name="4. Conexión con el Centro de Atención").wait_for()
        s.pg.fill("#f-ca_ejecutivo", "PRUEBA Ejecutivo CA")
        s.pg.fill("#f-ca_id_crm", "PRUEBA_9999")
        s.pg.fill("#f-ca_quien_pide", "PRUEBA Pide 656 000 0002")
        s.pg.fill("#f-ca_quien_paga", "PRUEBA Paga 656 000 0003")
        s.foto("E6-04-expediente-conexion-ca", "Expediente en 4. Conexión CA antes de entregar")
        s.pg.get_by_role("button", name="Entregar al Centro de Atención").click()
        s.pg.wait_for_selector("text=pendiente de que Israel lo acepte")
        s.foto("E6-05-expediente-entregado", "Expediente entregado, pendiente de Israel")
        s.ir("#/incorporacion", "a.ficha")
        s.foto("E6-06-kanban-con-avance", "Kanban con un expediente en Conexión CA y otro en Por tomar")
        s.cerrar()
        s = Sesion(nav, "coord_ca", c["coord_ca"])
        s.ir("#/entregas", "text=PRUEBA_Carga Pesada Norte")
        s.foto("E6-07-bandeja-entregas-ca", "Bandeja de Entregas por validar del CA")
        s.cerrar()

    paso(e6)

    # ---------------- E7
    def e7():
        s = Sesion(nav, "puente", c["puente"])
        s.ir("#/negociaciones", "#n-cliente")
        s.pg.fill("#n-cliente", "PRUEBA_Operación Grande")
        s.pg.fill("#n-vol", "60")
        s.pg.fill("#n-contacto", "Lic. Prueba")
        s.pg.fill("#n-notas", "PRUEBA: dato sintético")
        s.foto("E7-01-negociaciones-alta-llena", "Formulario de alta de negociación lleno")
        s.pg.get_by_role("button", name="Registrar", exact=True).click()
        s.pg.locator("tr", has_text="PRUEBA_Operación Grande").wait_for()
        s.foto("E7-02-negociaciones-lista", "Lista de negociaciones con la operación nueva")
        s.cerrar()

    paso(e7)

    # ---------------- E8
    def e8_dir():
        s = Sesion(nav, "direccion", c["direccion"])
        s.pg.wait_for_selector("text=Proyecto Pilar 1 · TYCMORS", timeout=15000)
        opciones = s.pg.locator("select[aria-label='Periodo'] option").evaluate_all("os => os.map(o => o.value)")
        if "2026-10" in opciones:
            s.pg.select_option("select[aria-label='Periodo']", "2026-10")
        else:
            OBS.append({"captura": "E8-01", "fallo": f"No hay Oct 2026 en Periodo: {opciones}"})
        s.pg.wait_for_selector("text=Proyecto Pilar 1 · TYCMORS", timeout=15000)
        s.pg.wait_for_load_state("networkidle")
        s.foto("E8-01-tablero-direccion-oct-2026", "Tablero de direccion, periodo Oct 2026, dos niveles (D-38)")
        s.cerrar()

    def e8_com():
        s = Sesion(nav, "comercial", c["comercial"])
        s.pg.wait_for_selector("text=Llanta Camión total", timeout=15000)
        s.foto("E8-02-tablero-comercial", "Tablero de comercial (periodo por omisión)")
        s.cerrar()

    def e8_agenda():
        s = Sesion(nav, "puente", c["puente"])
        s.ir("#/agenda", "text=Agenda de hoy")
        s.pg.wait_for_selector("text=Avance de los EDN")
        s.foto("E8-03-agenda-puente-yo", "Agenda de Héctor Real: yo")
        s.pg.select_option("#quien", "equipo")
        s.pg.wait_for_selector(".grupo")
        s.foto("E8-04-agenda-puente-equipo", "Agenda: equipo")
        s.cerrar()

    def e8_edn():
        s = Sesion(nav, "edn", c["edn"], movil=True)
        s.pg.wait_for_selector("text=Mi avance de")
        s.foto("E8-05-edn-inicio-avance", "Inicio del EDN con su avance (celular)")
        s.cerrar()

    for f in (e8_dir, e8_com, e8_agenda, e8_edn):
        paso(f)


if __name__ == "__main__":
    main()
