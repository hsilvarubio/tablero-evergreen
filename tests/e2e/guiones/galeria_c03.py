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
from utiles_e2e import BASE_URL, _rest, entrar, limpiar, sql_dev  # noqa: E402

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
G8 = "PRUEBA_G8_A"                       # E8/E4: cliente editable en la zona del EDN de prueba
LAURA_G8 = "PRUEBA_G8 Laura Contacto"
G3N, G3M, ABR_G3 = "PRUEBA_G3_N", "PRUEBA_G3_M", "PRUEBA_G3_AB"   # E3: crédito al EDN de prueba (dic 2026)


# ---------------------------------------------------------------- datos sintéticos
def limpiar_extra(adm):
    for r in ("contactos_crm?sisflota_folio=like.PRUEBA\\_*", "ventas_hist_mensual?idcliente=like.PRUEBA\\_*"):
        _rest(adm, "DELETE", r, headers=MIN)


def preparar(adm):
    limpiar_credito_edn()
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
    # C03-E8/E4: cliente editable (zona del EDN de prueba, sin Abreviacion) con parque, dirección y un contacto del CRM.
    _rest(adm, "POST", "clientes", headers=MIN, json=[
        {**base, "id_crm": G8, "cuenta": f"{G8}_CTA", "cliente": f"{G8} Transportes", "camiones": 36, "parque_vehicular": 36,
         "direccion": "PRUEBA CALLE 1", "cp": "83000", "poblacion": "PRUEBA POBLACION", "abreviacion": None,
         "saldo_vencido": 0, "saldo_total": 0}])
    _rest(adm, "POST", "contactos_crm", headers=MIN, json=[
        {"sisflota_folio": "PRUEBA_G8_SF", "cont_folio": "1", "cuenta": f"{G8}_CTA", "contacto": LAURA_G8,
         "puesto": "PRUEBA_Jefa de flota", "celular": "5500000000"}])
    sql_dev("select public._calcular_potencial(%s)", (G8,))  # potencial = parque × 10 ÷ 12 (D-68)
    # Zona de prospectos/cuentas sin tocar ventas (las ventas sintéticas no existen; en ventas se trabaja por mes).
    _rest(adm, "POST", "rpc/recalcular_zonas_sin_ventas", json={})


# C03-E3: cuenta sintética de diciembre acreditada al EDN de prueba (Abreviacion PRUEBA_ + interacción antes de la
# compra) y una cuenta mediana con parque 15 que no cuenta. Suma 1 a F2 real mientras existe: se borra al terminar.
def sembrar_credito_edn(adm, edn_id):
    limpiar_credito_edn()
    _rest(adm, "POST", "clientes", headers=MIN, json=[
        {"id_crm": G3N, "cuenta": f"{G3N}_CTA", "cliente": f"{G3N} Autotransportes", "segmento": "TYCMORS",
         "subsegmento": "GRANDES TRANSPORTISTAS", "sucursal": "PRUEBA_SUC1", "zona": "PRUEBA_Z1", "camiones": 40,
         "parque_vehicular": 40, "abreviacion": ABR_G3, "saldo_vigente": 0, "saldo_vencido": 0, "saldo_total": 0},
        {"id_crm": G3M, "cuenta": f"{G3M}_CTA", "cliente": f"{G3M} Fletes", "segmento": "TYCMORS",
         "subsegmento": "CUENTAS MEDIANAS O REGIONALES", "sucursal": "PRUEBA_SUC1", "zona": "PRUEBA_Z1", "camiones": 15,
         "parque_vehicular": 15, "abreviacion": ABR_G3, "saldo_vigente": 0, "saldo_vencido": 0, "saldo_total": 0}])
    # service_role no tiene permiso sobre edn_abreviacion: por SQL de dev (igual que tests/e2e/test_c03_e8.py).
    sql_dev("insert into public.edn_abreviacion (abreviacion, perfil_id) values (%s, %s)", (ABR_G3, edn_id))
    for idc, sub, dia, u in ((f"{G3N}_CTA", "GRANDES TRANSPORTISTAS", 10, 8), (f"{G3M}_CTA", "CUENTAS MEDIANAS O REGIONALES", 11, 4)):
        sql_dev("insert into public.ventas (fecha, anio, mes, idcliente, cliente, segmento, subsegmento, linea_negocio, "
                " sucursal, venta, utilidad_bruta, unidades) values (make_date(2026, 12, %s), 2026, 12, %s, 'PRUEBA cliente', "
                " 'TYCMORS', %s, 'LlantaCamion', 'PRUEBA_SUC1', 40000, 6000, %s)", (dia, idc, sub, u))
    cid = sql_dev("insert into public.cuentas (id_crm, nombre, subsegmento, unidades, zona, edn_id, creado_por) "
                  "values (%s, 'PRUEBA_G3 cuenta N', 'GRANDES TRANSPORTISTAS', 40, 'PRUEBA_Z1', %s, %s) returning id",
                  (G3N, edn_id, edn_id), filas=True)[0][0]
    sql_dev("insert into public.interacciones (cuenta_id, usuario_id, fecha, tipo, resultado) "
            "values (%s, %s, date '2026-12-05', 'presencial', 'sin_contacto')", (cid, edn_id))


def limpiar_credito_edn():
    sql_dev(r"delete from public.interacciones where cuenta_id in (select id from public.cuentas where nombre like 'PRUEBA\_G3%')")
    sql_dev(r"delete from public.cuentas where nombre like 'PRUEBA\_G3%'")
    sql_dev(r"delete from public.ventas where idcliente like 'PRUEBA\_G3%'")
    sql_dev(r"delete from public.edn_abreviacion where abreviacion like 'PRUEBA\_G3%'")
    sql_dev(r"delete from public.clientes where id_crm like 'PRUEBA\_G3%'")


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
          // Texto cortado: contenido más ancho que su caja con overflow oculto o elipsis.
          const cortados = [];
          for (const e of document.querySelectorAll('main *')) {
            const cs = getComputedStyle(e);
            if (!e.clientWidth || !(cs.overflowX === 'hidden' || cs.textOverflow === 'ellipsis' || cs.overflowX === 'clip')) continue;
            if (e.scrollWidth > e.clientWidth + 1 && e.innerText.trim()) cortados.push(e.innerText.trim().slice(0, 40));
            if (cortados.length > 5) break;
          }
          // Objetivos táctiles (solo celular): botones, ligas, campos y pestañas visibles de menos de 44 px de alto.
          const chicos = [];
          if (ancho <= 400) {
            for (const e of document.querySelectorAll('main a, main button, main input, main select, main [role=tab], nav a, nav button, header button')) {
              const b = e.getBoundingClientRect();
              if (!b.width || !b.height || getComputedStyle(e).visibility === 'hidden') continue;
              if (e.type === 'checkbox' || e.type === 'radio') continue;
              if (b.height < 44) chicos.push(`${e.tagName.toLowerCase()} "${(e.innerText || e.value || e.getAttribute('aria-label') || '').trim().slice(0, 30)}" ${Math.round(b.width)}x${Math.round(b.height)}`
                + (getComputedStyle(e).display === 'inline' ? ' (liga en línea)' : ''));
            }
          }
          return { desb: r, rotos, cortados, chicos };
        }""", self.ancho)
        texto = self.pg.evaluate("document.body.innerText")
        dobles = [texto[max(0, m.start() - 25):m.end() + 25].encode("unicode_escape").decode()
                  for m in DOBLE.finditer(texto)][:5]
        o = {"captura": nombre, "que": que, "rol": self.rol, "errores": list(self.errores),
             "desbordes": desb["desb"], "textos_rotos": desb["rotos"], "doble_codificacion": dobles,
             "texto_cortado": desb["cortados"], "tactiles_menores_44": desb["chicos"],
             "solicitar_correccion": "Solicitar correcci\u00f3n" in texto}
        o.update(extra or {})
        OBS.append(o)
        self.errores.clear()
        print("ok", nombre, "| dobles:", len(dobles), "| errores:", len(o["errores"]), "| desbordes:", len(o["desbordes"]),
              "| cortados:", len(o["texto_cortado"]), "| <44:", len(o["tactiles_menores_44"]), flush=True)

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


# ---------------------------------------------------------------- E8 · edición de clientes (D-73, D-74, D-75)
def _esperar(pg, cond, intentos=150, ms=100):
    for _ in range(intentos):
        if cond():
            return True
        pg.wait_for_timeout(ms)
    return False


def _perfil_id(adm, correo):
    return _rest(adm, "GET", f"perfiles?select=id&correo=eq.{correo}").json()[0]["id"]


def e8(nav, c, adm):
    datos = "section[aria-labelledby='datos-crm-t']"
    contactos = "section[aria-labelledby='cont-t']"

    def ficha_datos_crm():
        s = Sesion(nav, "puente", c["puente"])
        t = s.ir(f"#/clientes/{G8}", f"text={G8} Transportes")
        s.recorte("E8-01-datos-crm-vista", "Ficha (puente): tarjeta 'Datos del CRM' en vista, con Editar por sección", [datos],
                  {"sin_solicitar_correccion": "Solicitar correcci\u00f3n" not in t,
                   "botones_editar": s.pg.locator(f"{datos} button").all_inner_texts()})
        s.pg.get_by_role("button", name="Editar parque y dirección").click()
        s.pg.fill("#ed-parque_vehicular", "48")
        s.pg.fill("#ed-poblacion", "PRUEBA POBLACION NUEVA")
        s.pg.fill("#ed-com-unidades", "PRUEBA visita a la flota")
        s.recorte("E8-02-datos-crm-editar-seccion", "Modo Editar de 'Parque y dirección' con comentario", [datos])
        s.pg.get_by_role("button", name="Guardar", exact=True).click()
        s.pg.wait_for_selector("[data-campo='parque_vehicular'] .chip:text('pendiente de CRM')")
        s.cargado(datos)
        s.recorte("E8-03-datos-crm-pendiente-de-crm", "Tras guardar: valor nuevo y marca 'pendiente de CRM' en los campos editados", [datos],
                  {"parque": s.pg.locator("[data-campo='parque_vehicular']").inner_text(),
                   "poblacion": s.pg.locator("[data-campo='poblacion']").inner_text(),
                   "cp_sin_marca": "pendiente" not in s.pg.locator("[data-campo='cp']").inner_text(),
                   "aviso": s.pg.locator("#aviso-edicion").inner_text()})
        s.foto("E8-04-ficha-completa-puente", "Ficha completa (puente) tras editar: potencial recalculado con parque 48",
               {"potencial": s.pg.locator(".kpi", has_text="Potencial llantas/mes").first.inner_text()})
        s.cerrar()

    def contactos_alta_edicion():
        s = Sesion(nav, "comercial", c["comercial"])
        s.pg.on("dialog", lambda d: d.accept())
        s.ir(f"#/clientes/{G8}", f"text={LAURA_G8}")
        tarjeta = s.pg.locator(contactos)
        tarjeta.get_by_role("button", name="Agregar contacto").click()
        s.pg.fill("#ct-nombre-nuevo", "PRUEBA_G8 Pedro Nuevo")
        s.pg.fill("#ct-puesto-nuevo", "PRUEBA_Compras")
        s.pg.fill("#ct-celular-nuevo", "6621234567")
        s.pg.fill("#ct-email-nuevo", "pedro@prueba.com")
        s.recorte("E8-05-contacto-alta-formulario", "Contactos (comercial): formulario 'Nuevo contacto'", [contactos])
        tarjeta.get_by_role("button", name="Agregar", exact=True).click()
        s.pg.locator("[data-contacto^='beta:']", has_text="PRUEBA_G8 Pedro Nuevo").wait_for()
        s.pg.get_by_role("button", name=f"Editar contacto {LAURA_G8}").click()
        s.pg.locator("[id^='ct-puesto-crm']").fill("PRUEBA_Gerente de flota")
        s.recorte("E8-06-contacto-editar-formulario", "Contactos: 'Editar contacto' de un contacto del CRM", [contactos])
        s.pg.get_by_role("button", name="Guardar contacto").click()
        laura = s.pg.locator("[data-contacto='crm:PRUEBA_G8_SF:1']")
        _esperar(s.pg, lambda: "PRUEBA_Gerente de flota" in laura.inner_text())
        s.cargado(contactos)
        s.recorte("E8-07-contactos-pendientes", "Contactos tras alta y edición: ambos con 'pendiente de CRM'", [contactos],
                  {"tarjeta": tarjeta.inner_text()})
        s.cerrar()

    def edn_390():
        s = Sesion(nav, "edn", c["edn"], movil=True)
        s.ir(f"#/clientes/{G8}", f"text={G8} Transportes")
        s.foto("E8-08-ficha-edn-390", "Ficha como EDN (390 px): Editar solo en 'Parque y dirección'; sin Editar en Asignación ni Clasificación",
               {"editar_unidades": s.pg.locator("[data-seccion='unidades'] button").count(),
                "editar_asignacion": s.pg.locator("[data-seccion='asignacion'] button").count(),
                "editar_clasificacion": s.pg.locator("[data-seccion='clasificacion'] button").count(),
                "agregar_contacto": s.pg.get_by_role("button", name="Agregar contacto").count()})
        s.pg.get_by_role("button", name="Editar parque y dirección").click()
        s.foto("E8-09-ficha-edn-390-editar", "EDN (390 px) en modo Editar de 'Parque y dirección'")
        s.cerrar()

    def admin_cambios():
        s = Sesion(nav, "admin", c["admin"])
        with s.pg.expect_response(lambda r: "rpc/cambios_por_impactar" in r.url):
            s.pg.goto(BASE_URL + "/#/admin")
        s.cargado("#cambios-crm")
        sec = s.pg.locator("#cambios-crm")

        def filtro(accion):
            with s.pg.expect_response(lambda r: "rpc/cambios_por_impactar" in r.url):
                accion()
            s.pg.wait_for_timeout(300)

        filtro(lambda: s.pg.select_option("#cc-usuario", label="PRUEBA_puente"))
        sec.locator("tr[data-cambio]").first.wait_for()
        s.recorte("E8-10-admin-cambios-pendientes", "Admin · 'Cambios por impactar en CRM' filtrado por usuario PRUEBA_puente (pendientes)",
                  ["#cambios-crm"], {"filas": sec.locator("tr[data-cambio]").count()})
        filtro(lambda: s.pg.select_option("#cc-usuario", label="PRUEBA_comercial"))
        filtro(lambda: s.pg.select_option("#cc-campo", "puesto"))
        s.recorte("E8-11-admin-cambios-filtro-campo", "Filtros usuario PRUEBA_comercial + campo 'puesto'", ["#cambios-crm"],
                  {"filas": sec.locator("tr[data-cambio]").count()})
        filtro(lambda: s.pg.select_option("#cc-campo", ""))
        filtro(lambda: s.pg.select_option("#cc-usuario", label="PRUEBA_puente"))
        fila = sec.locator("tr[data-cambio]", has_text="Parque vehicular").first
        fila.get_by_role("checkbox").check()
        sec.get_by_role("button", name="Marcar como enviado").click()
        sec.locator("text=1 cambio marcado como enviado a TI.").wait_for()
        s.pg.wait_for_timeout(800)
        s.recorte("E8-12-admin-marcar-enviado", "Tras 'Marcar como enviado' (1 renglón): aviso y lista de pendientes sin él", ["#cambios-crm"])
        filtro(lambda: s.pg.select_option("#cc-estado", "enviado"))
        s.recorte("E8-13-admin-cambios-enviados", "Filtro estado 'Enviado a TI'", ["#cambios-crm"],
                  {"filas": sec.locator("tr[data-cambio]").count()})
        s.foto("E8-14-admin-completo", "Admin completo 1440x900")
        s.cerrar()

    for f in (ficha_datos_crm, contactos_alta_edicion, edn_390, admin_cambios):
        paso(f)


# ---------------------------------------------------------------- E2 · cuentas nuevas y recuperables (D-62 a D-67)
def e2(nav, c, adm):
    def tarjetas_f2_f3():
        s = Sesion(nav, "direccion", c["direccion"])
        s.cargado(".cabeza-fuente")
        f2 = s.pg.locator("section[aria-labelledby='fu-F2-t']")
        f3 = s.pg.locator("section[aria-labelledby='fu-F3-t']")
        lin = lambda sec: sec.locator(".linea-fuente", has_text="Cuentas nuevas").first.inner_text().replace("\n", " ")  # noqa: E731
        s.recorte("E2-01-tarjetas-f2-f3-dic", "Tarjetas F2 y F3 del tablero de dirección, dic 2026",
                  ["section[aria-labelledby='fu-F2-t']", "section[aria-labelledby='fu-F3-t']"],
                  {"f2_cuentas": lin(f2), "f2_desglose": f2.locator(".peq").last.inner_text(),
                   "f3_cuentas": lin(f3) if f3.locator(".linea-fuente", has_text="Cuentas nuevas").count() else None,
                   "datos_al": s.pg.locator("#datos-al").inner_text()})
        s.cerrar()

    paso(tarjetas_f2_f3)


# ---------------------------------------------------------------- E3 · ver cuáles son y por qué (D-69, D-67)
def e3(nav, c, adm):
    def detalle(s):
        filas = s.pg.locator("[data-cuenta]")
        return {"resumen": s.pg.locator("#cn-panel [role=status]").first.inner_text() if s.pg.locator("#cn-panel [role=status]").count() else "",
                "subtitulo": s.pg.locator("p.sub").first.inner_text(), "filas": filas.count()}

    def lista_f2():
        s = Sesion(nav, "direccion", c["direccion"])
        s.cargado(".cabeza-fuente")
        s.pg.locator("section[aria-labelledby='fu-F2-t'] a[href*='cuentas-nuevas']").click()
        s.cargado("#cn-panel [role=status]")
        d = detalle(s)
        tipos = s.pg.locator("tr[data-cuenta] td:nth-child(2)").all_inner_texts()
        d.update(url=s.pg.url.split("#")[1], nuevas=tipos.count("Nueva"), recuperables=tipos.count("Recuperable"))
        s.foto("E3-01-cuentas-nuevas-f2-cuentan", "Desde el 11 de F2: #/cuentas-nuevas (F2, Cuentan) — nombres reales, captura no versionada", d)
        with s.pg.expect_response(lambda r: "rpc/cuentas_nuevas_detalle" in r.url):
            s.pg.get_by_role("tab", name="No cuentan").click()
        s.cargado("#cn-panel [role=status]")
        d = detalle(s)
        motivos = s.pg.locator("tr[data-cuenta] td:last-child").all_inner_texts()
        d.update(con_motivo_parque=sum("Parque vehicular de 20 o menos" in m for m in motivos),
                 motivos=[re.sub(r"\(\d+\)", "(n)", m.strip()) for m in motivos])
        s.foto("E3-02-cuentas-nuevas-f2-no-cuentan", "Pestaña 'No cuentan' de F2 con su motivo", d)
        s.cerrar()

    def sin_edn():
        s = Sesion(nav, "direccion", c["direccion"])
        s.ir("#/clientes", "text=Clientes y prospectos")
        s.pg.get_by_role("link", name="Clientes sin EDN asignado").click()
        s.cargado("text=Clientes sin EDN asignado")
        s.cargado("table")
        res = s.pg.locator("p.peq[role=status]").inner_text()
        s.foto("E3-03-sin-edn-desde-clientes", "Clientes sin EDN asignado (dirección, desde Clientes), todas las zonas",
               {"resumen": res, "zonas": s.pg.locator("#se-zona option").all_inner_texts()})
        opciones = [o for o in s.pg.locator("#se-zona option").evaluate_all("os => os.map(o => o.value)") if o]
        if opciones:
            with s.pg.expect_response(lambda r: "rpc/clientes_sin_edn" in r.url):
                s.pg.select_option("#se-zona", opciones[0])
            s.cargado("#se-zona")
            s.foto("E3-04-sin-edn-filtro-zona", f"Clientes sin EDN asignado filtrado por zona {opciones[0]}",
                   {"zona": opciones[0], "resumen": s.pg.locator("p.peq[role=status]").inner_text()})
        s.cerrar()
        s = Sesion(nav, "admin", c["admin"])
        s.ir("#/admin", "#cambios-crm")
        s.pg.locator("#cambios-crm").get_by_role("link", name="Clientes sin EDN asignado").click()
        s.cargado("table")
        s.foto("E3-05-sin-edn-desde-admin", "Clientes sin EDN asignado (admin, desde Admin)",
               {"resumen": s.pg.locator("p.peq[role=status]").inner_text()})
        s.cerrar()

    def credito_edn():
        edn_id = _perfil_id(adm, c["edn"])
        try:
            sembrar_credito_edn(adm, edn_id)
            s = Sesion(nav, "direccion", c["direccion"])
            s.cargado("section[aria-labelledby='edn-t']")
            sec = "section[aria-labelledby='edn-t']"
            fila = s.pg.locator(f"{sec} tr", has_text="PRUEBA_edn ·").first
            ligas = s.pg.locator(f"{sec} a[href*='cuentas-nuevas']").count()
            s.recorte("E3-06-desempeno-por-edn", "Desempeño por EDN con números ligados (PRUEBA_edn con la cuenta sintética)", [sec],
                      {"ligas": ligas, "fila_prueba_edn": fila.inner_text().replace("\t", " | ")})
            fila.locator("a[href*='credito=true']").click()
            s.cargado("#cn-panel [role=status]")
            s.foto("E3-07-desempeno-edn-liga-cuentas", "Al tocar las cuentas nuevas de PRUEBA_edn: las que le cuentan, con interacción", detalle(s))
            s.pg.go_back()
            s.cargado(f"{sec}")
            s.pg.locator(f"{sec} tr", has_text="PRUEBA_edn ·").first.locator("a[href*='lista=todas']").click()
            s.cargado("#cn-panel [role=status]")
            s.foto("E3-08-desempeno-edn-liga-piezas", "Al tocar las piezas de PRUEBA_edn: todas sus cuentas (cuentan y no cuentan)", detalle(s))
            s.cerrar()
            s = Sesion(nav, "edn", c["edn"], movil=True)
            s.cargado("text=Hoy te toca")
            s.pg.get_by_role("link", name="Ver mis cuentas nuevas y por qué cuentan o no").click()
            s.cargado("#cn-panel [role=status]")
            s.foto("E3-09-cuentas-edn-390-tarjetas", "Lista de cuentas del EDN en celular (390 px) en tarjetas", detalle(s))
            s.cerrar()
        finally:
            limpiar_credito_edn()

    for f in (lista_f2, sin_edn, credito_edn):
        paso(f)


# ---------------------------------------------------------------- E4 · potencial con parque vehicular (D-68)
def e4(nav, c, adm):
    def ficha_y_lista():
        s = Sesion(nav, "direccion", c["direccion"])
        t = s.ir(f"#/clientes/{G8}", f"text={G8} Transportes")
        kpi = s.pg.locator(".kpi", has_text="Potencial llantas/mes").first.inner_text()
        s.foto("E4-01-ficha-potencial-parque", "Ficha: chip 'N unidades de parque' y Potencial = parque × 10 ÷ 12",
               {"chip_parque": re.findall(r"\d[\d,]* unidades de parque", t), "kpi_potencial": kpi,
                "leyenda": "parque vehicular \u00d7 10 llantas al a\u00f1o \u00f7 12" in t})
        s.ir("#/clientes", "text=Clientes y prospectos")
        with s.pg.expect_response(lambda r: "rpc/buscar_clientes" in r.url):
            s.pg.fill("input[type=search]", "PRUEBA_G8")
        s.cargado("table")
        _esperar(s.pg, lambda: G8 in s.pg.locator("table").inner_text())
        enc = s.pg.locator("table thead th").all_inner_texts()
        s.foto("E4-02-lista-clientes-columna-parque", "Lista de clientes con la columna 'Parque' (búsqueda PRUEBA_G8)",
               {"encabezados": enc, "fila": s.pg.locator("table tbody tr").first.inner_text().replace("\t", " | ")})
        s.cerrar()

    paso(ficha_y_lista)


EPICAS = {"E1": e1, "E7": e7, "E8": e8, "E2": e2, "E3": e3, "E4": e4}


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
        limpiar_credito_edn()
        limpiar_extra(adm)
        limpiar(adm)
        # Conserva las observaciones de las épicas que no se corrieron esta vez.
        archivo = SALIDA / "_observaciones.json"
        previas = json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else []
        previas = [o for o in previas if str(o.get("captura", "")).split("-")[0] not in elegidas]
        archivo.write_text(json.dumps(previas + OBS, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
