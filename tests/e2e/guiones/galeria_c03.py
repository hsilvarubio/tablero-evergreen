"""Guion del verificador: galería C-03 (capturas en galeria/C-03/, PNG ignorados por git).

Solo desarrollo (candado D-36 en cargar_entorno + revisión del proyecto) y usuarios PRUEBA_.
Datos sintéticos PRUEBA_ creados por REST con el admin de servicio y borrados al final.
Una función por épica (e1, e7, ...): para ampliar, agrega la función y su entrada en EPICAS.
Uso: python tests/e2e/guiones/galeria_c03.py [E1 E7 ...]   (con python -m http.server 8080 arriba)
Sin wait_for_function: la CSP de la app (sin 'unsafe-eval') lo bloquea; se espera desde Python.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(RAIZ / "tests" / "e2e"))

from comun import cargar_entorno  # noqa: E402
from crear_usuarios import Admin, usuarios_prueba  # noqa: E402
from utiles_e2e import BASE_URL, _rest, entrar, limpiar  # noqa: E402

PROYECTO_DEV = "pjitaqtizaoajezcagwy"
SALIDA = RAIZ / "galeria" / "C-03"
SALIDA.mkdir(parents=True, exist_ok=True)
ESCRITORIO = {"width": 1440, "height": 900}
CELULAR = {"width": 390, "height": 844}
MIN = {"Prefer": "return=minimal"}
MERGE = {"Prefer": "return=minimal,resolution=merge-duplicates"}
# Doble codificación (D-79): solo escapes, nunca literales.
DOBLE = re.compile("[\u00c3\u00c2].", re.S)
OBJETIVO = "Entender por qu\u00e9 baj\u00f3 su compra y recuperar el volumen"
OBS: list[dict] = []


# ---------------------------------------------------------------- datos sintéticos
def limpiar_extra(adm):
    for r in ("contactos_crm?sisflota_folio=like.PRUEBA\\_*", "ventas_hist_mensual?idcliente=like.PRUEBA\\_*"):
        _rest(adm, "DELETE", r, headers=MIN)


def preparar(adm):
    limpiar_extra(adm)
    limpiar(adm)
    _rest(adm, "POST", "sucursales?on_conflict=sucursal", headers=MERGE,
          json=[{"sucursal": "PRUEBA_SUC1", "ciudad": "PRUEBA Ciudad 1", "en_proyecto": True, "zona": "PRUEBA_Z1"}])
    _rest(adm, "POST", "regiones?on_conflict=sucursal", headers=MERGE,
          json=[{"sucursal": "PRUEBA_SUC1", "region": "LLYASA", "zona": "PRUEBA ZONA", "plaza": "PRUEBA PLAZA 1"}])
    base = {"segmento": "TYCMORS", "subsegmento": "GRANDES TRANSPORTISTAS", "sucursal": "PRUEBA_SUC1",
            "camiones": 20, "zona": "PRUEBA_Z1", "saldo_vigente": 0}
    _rest(adm, "POST", "clientes", headers=MIN, json=[
        {**base, "id_crm": "PRUEBA_1001", "cuenta": "PRUEBA_C1001", "cliente": "PRUEBA_Transportes Uno", "camiones": 85,
         "saldo_vencido": 0, "saldo_total": 0},
        {**base, "id_crm": "PRUEBA_E7_V1", "cuenta": "PRUEBA_E7_V1_CTA", "cliente": "PRUEBA_E7_V1 Transportes",
         "saldo_vencido": 1, "saldo_total": 1},
        {**base, "id_crm": "PRUEBA_E7_V100", "cuenta": "PRUEBA_E7_V100_CTA", "cliente": "PRUEBA_E7_V100 Transportes",
         "saldo_vencido": 100, "saldo_total": 100}])
    _rest(adm, "POST", "contactos_crm", headers=MIN, json=[
        {"sisflota_folio": "PRUEBA_E7_SF", "cont_folio": "1", "cuenta": "PRUEBA_E7_V1_CTA",
         "contacto": "PRUEBA_E7 Laura Contacto", "puesto": "PRUEBA_Jefa de flota", "celular": "5500000000"}])
    _rest(adm, "POST", "prospectos", headers=MIN, json=[
        {"empresa": "PRUEBA_Carga Pesada Norte", "ciudad": "PRUEBA Ciudad 1", "subsegmento_estimado": "MACRO TRANSPORTISTAS",
         "en_top": True, "lugar_top": 1, "tipo": "Prospecto", "origen": "evergreen", "unidades": 120}])
    # Caída (D-58) para que "Hoy te toca" traiga "compra N% vs año anterior": compra en sep-nov 2025, nada en 2026.
    _rest(adm, "POST", "ventas_hist_mensual", headers=MIN, json=[
        {"idcliente": "PRUEBA_C1001", "cliente": "PRUEBA_Transportes Uno", "subsegmento": "GRANDES TRANSPORTISTAS",
         "linea_negocio": "LlantaCamion", "anio": 2025, "mes": m, "venta": 9_000_000, "piezas": 900, "zona": "PRUEBA_Z1"}
        for m in (9, 10, 11)])
    # Zona de prospectos/cuentas sin tocar ventas (las ventas sintéticas no existen; en ventas se trabaja por mes).
    _rest(adm, "POST", "rpc/recalcular_zonas_sin_ventas", json={})


# ---------------------------------------------------------------- sesión del navegador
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
        self.pg.on("console", lambda m: self.errores.append(f"console.{m.type}: {m.text}")
                   if m.type in ("error", "warning") else None)
        self.pg.on("response", lambda r: self.errores.append(f"HTTP {r.status} {r.url.split('?')[0]}")
                   if r.status >= 400 else None)
        for intento in range(3):
            entrar(self.pg, BASE_URL, correo, esperar_app=False)
            try:
                self.pg.wait_for_selector("nav[aria-label='Menú principal']", timeout=40000)
                break
            except Exception:  # noqa: BLE001
                if intento == 2:
                    raise
                self.pg.wait_for_timeout(15000)

    def cargado(self, selector, espera_ms=60000) -> str:
        self.pg.wait_for_selector(selector, timeout=espera_ms)
        self.pg.wait_for_load_state("networkidle")
        for _ in range(300):
            if self.pg.locator(".cargando").count() == 0:
                break
            self.pg.wait_for_timeout(100)
        self.pg.wait_for_timeout(400)
        return self.pg.evaluate("document.body.innerText")

    def ir(self, hash_, selector) -> str:
        self.pg.goto(BASE_URL + "/" + hash_)
        return self.cargado(selector)

    def _revisar(self, nombre, que, extra=None):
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
        texto = self.pg.evaluate("document.body.innerText")
        dobles = [texto[max(0, m.start() - 25):m.end() + 25].encode("unicode_escape").decode()
                  for m in DOBLE.finditer(texto)][:5]
        o = {"captura": nombre, "que": que, "rol": self.rol, "errores": list(self.errores),
             "desbordes": desb["desb"], "textos_rotos": desb["rotos"], "doble_codificacion": dobles}
        o.update(extra or {})
        OBS.append(o)
        self.errores.clear()
        print("ok", nombre, "| dobles:", len(dobles), "| errores:", len(o["errores"]), flush=True)

    def foto(self, nombre, que, extra=None):
        self.pg.wait_for_load_state("networkidle")
        self.pg.wait_for_timeout(400)
        ruta = SALIDA / f"{nombre}.png"
        if self.ancho == CELULAR["width"]:
            alto = self.pg.evaluate("document.documentElement.scrollHeight")
            self.pg.set_viewport_size({"width": CELULAR["width"], "height": max(CELULAR["height"], alto)})
            self.pg.wait_for_timeout(300)
            self.pg.screenshot(path=str(ruta))
            self.pg.set_viewport_size(CELULAR)
        else:
            self.pg.screenshot(path=str(ruta), full_page=True)
        self._revisar(nombre, que, extra)

    def recorte(self, nombre, que, selectores, extra=None, margen=8):
        """Captura de la caja que une los selectores (página completa como fondo)."""
        cajas = []
        for sel in selectores:
            loc = self.pg.locator(sel).first
            loc.scroll_into_view_if_needed()
            b = loc.evaluate("""(e) => { const r = e.getBoundingClientRect();
                return {x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height}; }""")
            cajas.append(b)
        x0 = max(0, min(b["x"] for b in cajas) - margen)
        y0 = max(0, min(b["y"] for b in cajas) - margen)
        x1 = max(b["x"] + b["w"] for b in cajas) + margen
        y1 = max(b["y"] + b["h"] for b in cajas) + margen
        self.pg.screenshot(path=str(SALIDA / f"{nombre}.png"), full_page=True,
                           clip={"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0})
        self._revisar(nombre, que, extra)

    def cerrar(self):
        self.ctx.close()


def paso(f, *a):
    try:
        f(*a)
    except Exception as e:  # noqa: BLE001
        OBS.append({"captura": f.__name__, "fallo": f"{type(e).__name__}: {str(e)[:400]}"})
        print("FALLO", f.__name__, str(e)[:400], flush=True)


# ---------------------------------------------------------------- E1 · acentos (D-79)
def e1(nav, c, adm):
    def agenda_edn():
        s = Sesion(nav, "edn", c["edn"], movil=True)
        t = s.cargado("text=Hoy te toca")
        s.foto("E1-01-agenda-edn-hoy-te-toca", "Inicio/Agenda del EDN (390 px): Hoy te toca con caída 'vs año anterior' y separadores '·'",
               {"tiene_anio": "a\u00f1o" in t, "tiene_punto_medio": "\u00b7" in t})
        s.cerrar()

    def interaccion_objetivo():
        s = Sesion(nav, "edn", c["edn"], movil=True)
        pid = _rest(adm, "GET", "prospectos?select=id&empresa=eq.PRUEBA_Carga Pesada Norte").json()[0]["id"]
        t = s.ir("#/interaccion?" + urlencode({"prospecto": pid, "objetivo": OBJETIVO}), "text=Objetivo de hoy:")
        s.foto("E1-02-interaccion-objetivo-de-hoy", "Registrar interacción (390 px) con 'Objetivo de hoy' (qué / bajó)",
               {"objetivo_integro": OBJETIVO in t})
        s.cerrar()

    def tablero_direccion():
        s = Sesion(nav, "direccion", c["direccion"])
        t = s.cargado(".cabeza-fuente")
        s.foto("E1-03-tablero-direccion", "Tablero de dirección 1440x900 sin doble codificación",
               {"tiene_anio": "A\u00f1o" in t or "a\u00f1o" in t, "tiene_punto_medio": "\u00b7" in t})
        s.cerrar()

    for f in (agenda_edn, interaccion_objetivo, tablero_direccion):
        paso(f)


# ---------------------------------------------------------------- E7 · ajustes (D-71, D-72, D-78, diseño)
def e7(nav, c, adm):
    def tablero():
        s = Sesion(nav, "direccion", c["direccion"])
        s.cargado(".cabeza-fuente")
        s.foto("E7-01-tablero-direccion-completo", "Tablero de dirección completo 1440x900")
        fuentes = [f"section[aria-labelledby='fu-{f}-t']" for f in ("F1", "F2", "F3")]
        geo = s.pg.evaluate("""() => [...document.querySelectorAll('.cabeza-fuente')].map(c => {
            const h = c.querySelector('h2').getBoundingClientRect(), t = c.querySelector('[role=tablist]').getBoundingClientRect();
            return {h2: c.querySelector('h2').innerText, h2_y: Math.round(h.top), tab_y: Math.round(t.top),
                    misma_linea: t.top < h.bottom && h.top < t.bottom && t.left >= h.right - 1}; })""")
        dia = s.pg.evaluate("""() => ['F1','F2','F3'].map(f => {
            const sv = document.querySelector('#fu-' + f + '-g svg'); if (!sv) return {f, falta: true};
            const c = sv.getBoundingClientRect(); const ts = [...sv.querySelectorAll('text')].filter(x => x.textContent.startsWith('día '));
            const u = ts[ts.length - 1]; if (!u) return {f, sin_etiqueta: true};
            const b = u.getBoundingClientRect();
            return {f, ultimo: u.textContent, dentro: b.left >= c.left - 0.5 && b.right <= c.right + 0.5}; })""")
        s.recorte("E7-02-fuentes-vista-mes", "Tarjetas F1/F2/F3 en vista Mes: selector en la línea del título, 'día 25' completo",
                  fuentes, {"cabezas": geo, "etiqueta_ultimo_dia": dia})
        for f in ("F1", "F2", "F3"):
            s.pg.click(f"#fu-{f}-anio")
        s.pg.wait_for_load_state("networkidle")
        s.pg.wait_for_timeout(800)
        s.recorte("E7-03-fuentes-vista-anio", "Tarjetas F1/F2/F3 en vista Año", fuentes)
        s.pg.evaluate("window.scrollTo(0, 0)")
        kpi = s.pg.locator(".kpi", has_text="Clientes con venta").first
        texto_kpi = kpi.inner_text()
        datos_al = s.pg.locator("#datos-al").inner_text() if s.pg.locator("#datos-al").count() else ""
        s.recorte("E7-04-kpi-clientes-con-venta", "KPI 'Clientes con venta' con '(a N días hábiles)'",
                  [".kpi:has-text('Clientes con venta')"],
                  {"kpi": texto_kpi, "datos_al": datos_al, "dice_dias_habiles": "d\u00edas h\u00e1biles" in texto_kpi
                   or "d\u00eda h\u00e1bil" in texto_kpi}, margen=4)
        s.cerrar()

    def fichas():
        s = Sesion(nav, "direccion", c["direccion"])
        t = s.ir("#/clientes/PRUEBA_E7_V1", "text=PRUEBA_E7 Laura Contacto")
        s.foto("E7-05-ficha-vencido-1-con-puesto", "Ficha (direccion) de cliente con vencido $1: sin 'Con saldo vencido'; contacto 'Nombre · Puesto'",
               {"marca_saldo": "Con saldo vencido" in t,
                "contacto_con_puesto": "PRUEBA_E7 Laura Contacto \u00b7 PRUEBA_Jefa de flota" in t})
        t = s.ir("#/clientes/PRUEBA_E7_V100", "text=PRUEBA_E7_V100 Transportes")
        s.foto("E7-06-ficha-vencido-100", "Ficha (direccion) de cliente con vencido $100: con 'Con saldo vencido'",
               {"marca_saldo": "Con saldo vencido" in t})
        s.cerrar()

    for f in (tablero, fichas):
        paso(f)


EPICAS = {"E1": e1, "E7": e7}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    v = cargar_entorno("dev")
    if PROYECTO_DEV not in v["SUPABASE_URL_DEV"]:
        sys.exit("SUPABASE_URL_DEV no es el proyecto de desarrollo.")
    elegidas = [a.upper() for a in sys.argv[1:]] or list(EPICAS)
    adm = Admin(v["SUPABASE_URL_DEV"], v["SUPABASE_SERVICE_KEY_DEV"])
    c = usuarios_prueba(adm)
    from playwright.sync_api import sync_playwright

    try:
        preparar(adm)
        with sync_playwright() as p:
            nav = p.chromium.launch()
            for e in elegidas:
                paso(EPICAS[e], nav, c, adm)
            nav.close()
    finally:
        limpiar_extra(adm)
        limpiar(adm)
        (SALIDA / "_observaciones.json").write_text(json.dumps(OBS, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
