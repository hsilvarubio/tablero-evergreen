"""C05-E3 en el navegador: Admin → Cierre de mes, aviso en el Tablero y casilla en Cargas (D-86).

Las respuestas de cerrar y reabrir se simulan con `page.route`: cerrar diciembre de verdad cambiaría los datos de dev.
Los permisos sí se prueban contra la API real. Las cifras simuladas son inventadas.
"""
from __future__ import annotations

import json
import re

import pytest
import requests

from test_c03_e6_cargador import _filas, ventas_xlsx
from test_d35_api import Cliente, _llave_publica
from utiles_e2e import BASE_URL, entrar, sql_dev

NO_ADMIN = ["direccion", "comercial", "puente", "negociacion", "edn", "coord_ca"]
PREVIO = {"F1": 1234, "F2": 56, "F3": 78, "OTROS": 9, "total": 1377, "datos_al": "2026-12-31", "clientes": 321, "nuevas_con_edn": 4,
          "piezas_con_edn": 40, "nuevas_sin_edn": 5, "piezas_sin_edn": 55, "anio": 2026, "mes": 12, "impide": None,
          "ultimo_dia_habil": "2026-12-31"}


@pytest.fixture(autouse=True)
def _sin_cierres_de_verdad():
    antes = sql_dev("select count(*) from public.cierres_bitacora", filas=True)
    yield
    assert sql_dev("select count(*) from public.cierres_bitacora", filas=True) == antes, "la prueba cerró o reabrió un mes de verdad en dev"


class Base:
    """RPC simuladas; guarda lo que mandó la página. Lo que no está en `resp` sigue a la API real."""

    def __init__(self, pg, **resp):
        self.llamadas, self.resp = [], resp
        self.dic = {"anio": 2026, "mes": 12, "estado": "abierto", "cerrado_en": None, "cerrado_por": None, "reabierto_en": None,
                    "reabierto_por": None, "motivo": None, "impide": None, "ventas_distintas": False}
        self.ene = {**self.dic, "anio": 2027, "mes": 1, "impide": "El mes aún no termina"}
        self.previo, self.error = dict(PREVIO), None
        pg.route("**/rest/v1/rpc/*", self.atender)

    def de(self, fn):
        return [a for f, a in self.llamadas if f == fn]

    def atender(self, route):
        fn = re.search(r"/rpc/(\w+)", route.request.url).group(1)
        if route.request.method != "POST":
            return route.continue_()
        args = json.loads(route.request.post_data or "{}")
        if fn in ("cerrar_mes", "reabrir_mes", "cierre_previo", "cierres_lista") or fn.startswith("carga_") or fn in self.resp:
            self.llamadas.append((fn, args))
        if fn in ("cerrar_mes", "reabrir_mes") and self.error:
            return route.fulfill(status=400, json={"code": "P0001", "message": self.error, "details": None, "hint": None})
        if fn == "cierres_lista":
            return route.fulfill(json=[self.ene, self.dic])
        if fn == "cierre_previo":
            return route.fulfill(json=self.previo)
        if fn == "cerrar_mes":
            self.dic.update(estado="cerrado", cerrado_en="2027-01-05T18:00:00+00:00", cerrado_por="PRUEBA_admin", impide="El mes ya está cerrado")
            return route.fulfill(json=PREVIO)
        if fn == "reabrir_mes":
            self.dic.update(estado="abierto", cerrado_en=None, reabierto_en="2027-01-06T18:00:00+00:00", reabierto_por="PRUEBA_admin",
                            motivo=args["p_motivo"], impide=None)
            return route.fulfill(status=204, body="")
        if fn in self.resp:
            r = self.resp[fn]
            return route.fulfill(json=r(args) if callable(r) else r)
        if fn.startswith("carga_"):
            raise AssertionError(f"RPC sin simular: {fn}")
        return route.continue_()


def _admin(pg, usuarios):
    entrar(pg, BASE_URL, usuarios["admin"])
    pg.goto(f"{BASE_URL}/#/admin")
    pg.locator("[data-cierre='2026-12']").wait_for(timeout=20000)


def _dic(pg):
    return pg.locator("[data-cierre='2026-12']")


def test_cerrar_pide_la_frase_y_muestra_el_resumen(pagina, usuarios):
    b = Base(pagina)
    _admin(pagina, usuarios)
    ene = pagina.locator("[data-cierre='2027-01']")
    assert "El mes aún no termina" in ene.inner_text() and ene.get_by_role("button").is_disabled()
    assert "Abierto" in _dic(pagina).inner_text() and "Listo para cerrar" in _dic(pagina).inner_text()
    pagina.get_by_role("button", name="Cerrar diciembre 2026").click()
    pagina.wait_for_selector("#cierre-conf")
    panel = pagina.locator("#cierre-panel")
    txt = panel.inner_text()
    for x in ("1,234", "56", "78", "9", "1,377", "321", "4 · 40 pzas", "5 · 55 pzas", "31 dic 2026"):
        assert x in txt, x
    assert "Faltan ventas" not in txt
    boton = panel.get_by_role("button", name="Cerrar mes", exact=True)
    for mal in ("", "cerrar 2026-12", "CERRAR 2026-11", "CERRAR"):
        pagina.fill("#cierre-conf", mal)
        boton.click()
        assert "Escribe CERRAR 2026-12 para confirmar." in panel.inner_text()
    assert b.de("cerrar_mes") == []
    pagina.fill("#cierre-conf", "CERRAR 2026-12")
    boton.click()
    pagina.wait_for_selector("text=quedó cerrado con 1,377 piezas")
    _dic(pagina).get_by_text("Cerrado el 5 ene 2027 por PRUEBA_admin").wait_for()
    assert b.de("cerrar_mes") == [{"p_anio": 2026, "p_mes": 12}]
    assert pagina.locator("#cierre-conf").count() == 0
    assert not pagina.errores


def test_avisa_si_faltan_ventas_cancela_y_muestra_el_error(pagina, usuarios):
    b = Base(pagina)
    b.previo.update(datos_al="2026-12-21")
    _admin(pagina, usuarios)
    pagina.get_by_role("button", name="Cerrar diciembre 2026").click()
    pagina.wait_for_selector("text=Faltan ventas: el último día hábil del mes fue el 31 dic 2026")
    pagina.locator("#cierre-panel").get_by_role("button", name="Cancelar").click()
    assert pagina.locator("#cierre-conf").count() == 0 and b.de("cerrar_mes") == []
    b.error = "CRM: El mes ya está cerrado"
    pagina.get_by_role("button", name="Cerrar diciembre 2026").click()
    pagina.fill("#cierre-conf", "CERRAR 2026-12")
    boton = pagina.locator("#cierre-panel").get_by_role("button", name="Cerrar mes", exact=True)
    boton.click()
    pagina.locator("#cierre-panel").get_by_text("El mes ya está cerrado").wait_for()
    assert boton.is_enabled() and not pagina.errores


def test_reabrir_exige_motivo_y_lo_muestra(pagina, usuarios):
    b = Base(pagina)
    b.dic.update(estado="cerrado", cerrado_en="2027-01-05T18:00:00+00:00", cerrado_por="PRUEBA_admin", impide="El mes ya está cerrado",
                 ventas_distintas=True)
    _admin(pagina, usuarios)
    assert "Se cargaron ventas distintas después de cerrar" in _dic(pagina).inner_text()
    pagina.get_by_role("button", name="Reabrir diciembre 2026").click()
    panel = pagina.locator("#cierre-panel")
    boton = panel.get_by_role("button", name="Reabrir mes", exact=True)
    for mal in ("", "   \n "):
        pagina.fill("#cierre-motivo", mal)
        boton.click()
        assert "Escribe el motivo para reabrir el mes." in panel.inner_text()
    assert b.de("reabrir_mes") == []
    pagina.fill("#cierre-motivo", "  PRUEBA_<b>motivo</b> ")
    boton.click()
    pagina.wait_for_selector("text=quedó abierto")
    _dic(pagina).get_by_text("Reabierto el 6 ene 2027 por PRUEBA_admin: PRUEBA_<b>motivo</b>").wait_for()   # como texto, no HTML
    assert b.de("reabrir_mes") == [{"p_anio": 2026, "p_mes": 12, "p_motivo": "PRUEBA_<b>motivo</b>"}]
    assert not pagina.errores


def test_admin_a_390_sin_desplazamiento(movil, usuarios):
    b = Base(movil)
    b.dic.update(estado="cerrado", cerrado_en="2027-01-05T18:00:00+00:00", cerrado_por="PRUEBA_admin", ventas_distintas=True)
    _admin(movil, usuarios)
    movil.get_by_role("button", name="Reabrir diciembre 2026").click()
    movil.wait_for_selector("#cierre-motivo")
    assert movil.evaluate("document.documentElement.scrollWidth") <= 391
    bajos = movil.evaluate("""() => [...document.querySelectorAll('#cierres button, #cierres input, #cierres textarea')]
      .filter((n) => n.getBoundingClientRect().height < 43.5).map((n) => n.textContent || n.id)""")
    assert not bajos, bajos


@pytest.mark.parametrize("cerrado", [True, False])
def test_aviso_de_mes_cerrado_en_el_tablero(pagina, usuarios, cerrado):
    def con_cierre(route):
        r = route.fetch()
        d = r.json()
        if "cerrado_en" in d:
            d.update(anio=2026, mes=12, cerrado_en="2027-01-05" if cerrado else None)
        route.fulfill(response=r, json=d)

    pagina.route("**/rest/v1/rpc/tablero_resumen", con_cierre)
    entrar(pagina, BASE_URL, usuarios["direccion"])
    pagina.locator("#datos-al").wait_for(timeout=30000)
    txt = pagina.locator("#datos-al").inner_text()
    if cerrado:
        assert pagina.locator("#mes-cerrado").inner_text() == "Mes cerrado el 5 ene 2027" and "Día hábil" not in txt
    else:
        assert "Día hábil" in txt and pagina.locator("#mes-cerrado").count() == 0
    assert not pagina.errores
    pagina.wait_for_load_state("networkidle")
    pagina.unroute_all(behavior="wait")  # que no quede una petición simulada en vuelo al cerrar


@pytest.mark.parametrize("cerrado", [True, False])
def test_cargar_ventas_de_un_mes_cerrado_pide_la_casilla(pagina, usuarios, tmp_path, cerrado):
    meses = [{"anio": 2026, "mes": 12, "renglones": 2, "al": "2026-12-02", "piezas_lc": 6, "piezas_pilar": 6, "ya_cargado": True, "cerrado": cerrado},
             {"anio": 2027, "mes": 1, "renglones": 2, "al": "2027-01-02", "piezas_lc": 6, "piezas_pilar": 6, "ya_cargado": False, "cerrado": False}]
    b = Base(pagina, carga_iniciar="00000000-0000-0000-0000-000000000001", carga_lote=4, carga_confirmar_mes=2,
             carga_resumen={"tipo": "ventas", "archivo": "PRUEBA_VENTAS.xlsx", "renglones": 4, "clientes": 2, "clientes_sin_ficha": 2, "meses": meses},
             carga_cerrar={"renglones": 4}, recalcular_potencial=None,
             controles_fuentes=[{"anio": m["anio"], "mes": m["mes"], "total": 6, "pilar": 6, "F1": 0, "F2": 0, "F3": 0, "OTROS": 6, "cerrado": m["cerrado"]}
                                for m in meses])
    _admin(pagina, usuarios)
    pagina.select_option("#carga-tipo", "ventas")
    pagina.set_input_files("#carga-archivo", str(ventas_xlsx(tmp_path / "PRUEBA_VENTAS.xlsx", _filas(2026, 12) + _filas(2027, 1))))
    pagina.get_by_role("button", name="Leer archivo").click()
    pagina.wait_for_selector("#resumen-carga", timeout=60000)
    conf = pagina.get_by_role("button", name="Confirmar carga")
    if cerrado:
        assert "dic 2026: el mes está cerrado. Se guardan las ventas, pero la foto no cambia hasta reabrirlo." in pagina.inner_text("#resumen-carga")
        assert conf.is_disabled()
        pagina.check("#carga-cerrado")
        assert conf.is_enabled()
        pagina.uncheck("#carga-cerrado")
        assert conf.is_disabled()
        pagina.check("#carga-cerrado")
    else:
        assert pagina.locator("#carga-cerrado").count() == 0
    conf.click()
    pagina.wait_for_selector("text=Carga guardada: 4 renglones", timeout=20000)
    pedidos = b.de("carga_confirmar_mes")
    assert [(x["p_mes"], x.get("p_aceptar_cerrado")) for x in pedidos] == [(12, True if cerrado else None), (1, None)]
    assert ("dic 2026 (cerrado)" in pagina.inner_text("#cargas")) is cerrado
    assert not pagina.errores


# ---------------------------------------------------------------- API real
LLAMADAS = [("cerrar_mes", {"p_anio": 2026, "p_mes": 12}), ("reabrir_mes", {"p_anio": 2026, "p_mes": 12, "p_motivo": "PRUEBA"}),
            ("cierre_previo", {"p_anio": 2026, "p_mes": 12}), ("cierres_lista", {})]


@pytest.mark.parametrize("rol", NO_ADMIN)
def test_api_un_no_admin_no_cierra_ni_reabre(usuarios, rol):
    c = Cliente(usuarios[rol])
    for fn, args in LLAMADAS:
        r = c.rpc(fn, args)
        assert r.status_code == 400 and "Solo el administrador cierra o reabre meses" in r.json()["message"], (fn, r.status_code)
    for t in ("cierres_ventas", "cierres_cuentas"):
        assert c.get(f"{t}?select=anio&limit=1").status_code in (401, 403), t
    assert c.get("cierres_mes?select=cerrado_por,motivo").status_code in (401, 403)
    assert c.get("cierres_bitacora?select=*").json() == []
    assert c.get("cierres_mes?select=anio,mes,estado,cerrado_en").status_code == 200


def test_api_sin_sesion_no_alcanza_nada(usuarios):
    c = Cliente(usuarios["edn"])                  # solo para armar la URL
    s = requests.Session()
    s.headers.update({"apikey": _llave_publica(), "Content-Type": "application/json"})
    for fn, args in LLAMADAS:
        assert s.post(f"{c.rest}/rpc/{fn}", json=args, timeout=30).status_code in (401, 403, 404), fn
    for t in ("cierres_mes", "cierres_ventas", "cierres_cuentas", "cierres_bitacora"):
        assert s.get(f"{c.rest}/{t}?select=anio&limit=1", timeout=30).status_code in (401, 403, 404), t


def test_api_admin_ve_la_lista_y_diciembre_aun_no_se_cierra(usuarios):
    """Sin cerrar nada: solo lee la lista y el resumen previo reales."""
    c = Cliente(usuarios["admin"])
    r = c.rpc("cierres_lista")
    assert r.status_code == 200 and any((x["anio"], x["mes"]) == (2026, 12) for x in r.json())
    p = c.rpc("cierre_previo", {"p_anio": 2026, "p_mes": 12})
    assert p.status_code == 200, p.status_code
    p = p.json()
    assert p["F1"] + p["F2"] + p["F3"] + p["OTROS"] == p["total"]
