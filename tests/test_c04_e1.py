"""C04-E1 — F2 solo con cuentas que vienen de un EDN (D-81, D-82, D-83).

Lo sintético vive dentro de `tx` (siempre se revierte), con prefijo PRUEBA_, y cae en las zonas Z1/Z2 de prueba:
filtrando por zona, diciembre 2026 solo ve lo sintético aunque dev tenga ventas reales. Los controles con datos
reales solo comparan conteos y piezas: nunca imprimen clientes.
"""
from __future__ import annotations

import json
import re

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    GRANDES, INSUF, LLAVES_SENSIBLES, MIGRACIONES, PEQUENOS, SUC1, Z1, Z2, crear_usuario, crear_zonas, falla,
    llaves_recursivas, rpc_json, todos, uno, usuarios_por_rol,
)

CMR = "CUENTAS MEDIANAS O REGIONALES"
SUC_ORI = "PRUEBA_SQL_SUC_ORI"
P = "PRUEBA_SQL_C4_"
MIGRACION = "0026_c04_f2_edn.sql"


# ---------------------------------------------------------------- utilerías
def _venta(cn, cliente, fecha, unidades, subsegmento=GRANDES, sucursal=SUC1, zona=Z1):
    cn.execute(
        "insert into public.ventas (fecha, anio, mes, idcliente, cliente, segmento, subsegmento, linea_negocio, familia, "
        " sucursal, venta, utilidad_bruta, unidades, zona) "
        "select d, extract(year from d)::int, extract(month from d)::int, %s, 'PRUEBA cliente', 'TYCMORS', %s, "
        " 'LlantaCamion', 'PRUEBA_FAM', %s, 1000, 100, %s, %s from (select %s::date as d) x",
        (P + cliente, subsegmento, sucursal, unidades, zona, fecha))


def _ficha(cn, cliente, abrev=None, parque=50, subsegmento=GRANDES):
    """Ficha del CRM y su cuenta operativa. Regresa el id de la cuenta."""
    cn.execute("insert into public.clientes (id_crm, cuenta, cliente, segmento, subsegmento, sucursal, parque_vehicular, "
               " abreviacion, saldo_vencido, zona) values (%s, %s, %s, 'TYCMORS', %s, %s, %s, %s, 0, %s)",
               (P + cliente + "_CRM", P + cliente, P + cliente + " EMPRESA", subsegmento, SUC1, parque, abrev, Z1))
    return uno(cn, "insert into public.cuentas (id_crm, nombre, subsegmento, zona) values (%s, %s, %s, %s) returning id",
               (P + cliente + "_CRM", P + cliente, subsegmento, Z1))


def _inter(cn, cuenta, usuario, fecha, primer=False):
    cn.execute("insert into public.interacciones (cuenta_id, usuario_id, fecha, tipo, resultado, marca_primer_contacto) "
               "values (%s, %s, %s::date, 'presencial', 'sin_contacto', %s)", (cuenta, usuario, fecha, primer))


def _config(cn, clave, valor):
    cn.execute("insert into public.configuracion (clave, valor) values (%s, %s) on conflict (clave) do update set valor = excluded.valor",
               (clave, valor))


def _tablero(cn, uid, anio=2026, mes=12, **filtros):
    return rpc_json(cn, uid, "select public.tablero_resumen(%s::jsonb)", (json.dumps({"anio": anio, "mes": mes, **filtros}),))


def _detalle(cn, uid, lista, anio=2026, mes=12, **p):
    r = rpc_json(cn, uid, "select public.cuentas_nuevas_detalle(%s::jsonb)",
                 (json.dumps({"anio": anio, "mes": mes, "lista": lista, **p}),))
    return {f["cuenta"].removeprefix(P): f for f in r["filas"] if f["cuenta"].startswith(P)}


def _cifras(r) -> dict:
    """Piezas por fuente del tablero, con Otros y el total."""
    c = {f["fuente"]: float(f["piezas"]) for f in r["pilar"]["fuentes"]}
    return {**c, "OTROS": float(r["pilar"]["otros"]["piezas"]), "total": float(r["total"]["kpi"]["llantas"])}


def _sin(r) -> tuple:
    s = r["pilar"]["otros"]["sin_edn"]
    return s["cuentas"], float(s["piezas"])


def _f(r, fuente):
    return next(x for x in r["pilar"]["fuentes"] if x["fuente"] == fuente)


def _vista(cn, vista, anio, mes, zona=None) -> dict:
    d = dict(todos(cn, f"select fuente, sum(unidades)::float from public.{vista} where anio = %s and mes = %s "
                       "and (%s::text is null or zona = %s) group by fuente", (anio, mes, zona, zona)))
    r = {k: d.get(k, 0.0) for k in ("F1", "F2", "F3", "OTROS")}
    return {**r, "total": sum(d.values())}


def _edn_mes(cn, uid, edn, anio=2026, mes=12) -> tuple:
    d = rpc_json(cn, uid, "select public.desempeno_edn(%s, null, %s)", (anio, mes))
    m = next(x for x in d if x["id"] == str(edn))["mes"]
    return m["cuentas_nuevas"], float(m["piezas"]), m["cuentas_anio"]


# ---------------------------------------------------------------- escenario de diciembre 2026 (zona Z1)
@pytest.fixture()
def esc(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    u["a"] = crear_usuario(cn, "edn", zona=Z1, nombre="PRUEBA_SQL_EDN_A")
    u["b"] = crear_usuario(cn, "edn", zona=Z2, nombre="PRUEBA_SQL_EDN_B")
    cn.execute("insert into public.regiones (sucursal, region, zona, plaza) values (%s, 'LLYASA', 'PRUEBA', 'PRUEBA_PL1'), "
               "(%s, 'ORIENTE', 'PRUEBA', 'PRUEBA_PL2')", (SUC1, SUC_ORI))
    cn.execute("insert into public.edn_abreviacion (abreviacion, perfil_id) values ('PRUEBA_A', %s), ('PRUEBA_B', %s)",
               (u["a"], u["b"]))
    k = {}
    k["CON"] = _ficha(cn, "CON", "PRUEBA_A"); _venta(cn, "CON", "2026-12-05", 10); _inter(cn, k["CON"], u["a"], "2026-12-01")
    k["SIN"] = _ficha(cn, "SIN"); _venta(cn, "SIN", "2026-12-07", 20)
    k["ABR"] = _ficha(cn, "ABR", "PRUEBA_A"); _venta(cn, "ABR", "2026-12-07", 5)          # ligada, sin interacción
    k["CMR"] = _ficha(cn, "CMR", "PRUEBA_A", parque=10, subsegmento=CMR); _venta(cn, "CMR", "2026-12-08", 3, subsegmento=CMR)
    k["ORI"] = _ficha(cn, "ORI"); _venta(cn, "ORI", "2026-12-09", 6, sucursal=SUC_ORI)    # F3 sin EDN
    cn.execute("insert into public.cuentas_base (idcliente, segmento) values (%s, 'TYCMORS')", (P + "BASE",))
    _venta(cn, "BASE", "2026-12-10", 7)
    _venta(cn, "PEQ", "2026-12-10", 2, subsegmento=PEQUENOS)
    u["k"] = k
    return cn, u


DIC = {"F1": 7, "F2": 10, "F3": 6, "OTROS": 30, "total": 53}  # OTROS = SIN 20 + ABR 5 + CMR 3 + PEQ 2


# ================================================================ clasificación, tablero, vista y controles
def test_dic_f2_solo_con_credito(esc):
    cn, u = esc
    r = _tablero(cn, u["direccion"], zona=Z1)
    assert _cifras(r) == DIC
    assert _sin(r) == (2, 25)                                     # SIN y ABR; CMR (parque) y PEQ van sin etiqueta
    o = r["pilar"]["otros"]
    assert (o["aplica"], o["desde"]) == (True, "2026-12-01")
    f2 = _f(r, "F2")
    assert (f2["cuentas_nuevas"], f2["cuentas_no_cuentan"], f2["clientes"]) == (1, 1, 1)
    assert float(f2["meses"][-1]["piezas"]) == 10                 # gráfica Año
    assert sum(float(d["piezas"]) for d in f2["dias"]) == 10      # gráfica Mes
    assert f2["cierre"] == uno(cn, "select public.cierre_estimado(10, 2026, 12, (select max(fecha) from public.ventas))")


def test_f3_no_exige_credito(esc):
    cn, u = esc
    f3 = _f(_tablero(cn, u["direccion"], zona=Z1), "F3")
    assert (f3["cuentas_nuevas"], float(f3["piezas"])) == (1, 6)
    d = _detalle(cn, u["direccion"], "cuentan", fuente="F3")
    assert set(d) == {"ORI"} and d["ORI"]["cuenta_empresa"] is True and d["ORI"]["sin_edn"] is False


def test_tablero_vista_y_controles_coinciden(esc):
    """Nacional (datos reales + sintéticos) y por zona: mismas cifras en las tres lecturas; F1+F2+F3+Otros = total."""
    cn, u = esc
    assert _vista(cn, "v_ventas_fuente", 2026, 12, Z1) == DIC
    r = _cifras(_tablero(cn, u["direccion"]))
    v = _vista(cn, "v_ventas_fuente", 2026, 12)
    c = next(m for m in rpc_json(cn, u["admin"], "select public.controles_fuentes()") if (m["anio"], m["mes"]) == (2026, 12))
    assert r == v == {k: float(c[k]) for k in ("F1", "F2", "F3", "OTROS", "total")}
    assert r["F1"] + r["F2"] + r["F3"] + r["OTROS"] == r["total"]


def test_controles_suman_en_todos_los_meses(esc):
    cn, u = esc
    for m in rpc_json(cn, u["admin"], "select public.controles_fuentes()"):
        assert float(m["F1"]) + float(m["F2"]) + float(m["F3"]) + float(m["OTROS"]) == float(m["total"]), (m["anio"], m["mes"])


# ================================================================ la cuenta gana el crédito
def test_interaccion_pasa_la_cuenta_a_f2_y_al_edn(esc):
    cn, u = esc
    assert _edn_mes(cn, u["admin"], u["a"]) == (1, 10, 1)
    _inter(cn, u["k"]["ABR"], u["a"], "2026-12-20")               # posterior a la compra: excepción de dic 2026
    r = _tablero(cn, u["direccion"], zona=Z1)
    assert _cifras(r) == {**DIC, "F2": 15, "OTROS": 25} and _sin(r) == (1, 20)
    assert _f(r, "F2")["cuentas_nuevas"] == 2
    assert _edn_mes(cn, u["admin"], u["a"]) == (2, 15, 2)
    assert _edn_mes(cn, u["admin"], u["b"]) == (0, 0, 0)
    ed = rpc_json(cn, u["a"], "select public.tablero_edn()")
    assert (ed["cuentas_nuevas"], float(ed["piezas_nuevas"]), ed["cuentas_anio"]) == (2, 15, 2)
    assert float(uno(cn, "select public._piezas_edn(%s, 2026, 12)", (u["a"],))) == 15


def test_interaccion_de_otro_edn_no_da_credito(esc):
    cn, u = esc
    _inter(cn, u["k"]["ABR"], u["b"], "2026-12-01")
    assert _cifras(_tablero(cn, u["direccion"], zona=Z1)) == DIC


def test_edn_inactivo_no_acredita(esc):
    cn, u = esc
    cn.execute("update public.perfiles set activo = false where id = %s", (u["a"],))
    r = _tablero(cn, u["direccion"], zona=Z1)
    assert _cifras(r) == {**DIC, "F2": 0, "OTROS": 40} and _sin(r) == (3, 35)


# ================================================================ "cuáles son y por qué"
def test_listas_del_detalle(esc):
    cn, u = esc
    dire = u["direccion"]
    assert set(_detalle(cn, dire, "cuentan", fuente="F2")) == {"CON"}
    sin = _detalle(cn, dire, "sin_edn")
    assert set(sin) == {"SIN", "ABR"}
    assert sin["SIN"]["motivo_edn"] == "Sin EDN asignado"
    assert sin["ABR"]["motivo_edn"] == "Sin interacción del EDN antes de la compra ni dentro del mes"
    assert all(x["sin_edn"] and not x["cuenta_empresa"] and x["motivo"] is None for x in sin.values())
    assert set(_detalle(cn, dire, "no_cuentan")) == {"CMR"}
    assert set(_detalle(cn, dire, "todas")) == {"CON", "SIN", "ABR", "CMR", "ORI"}
    assert _detalle(cn, dire, "sin_edn", fuente="F3") == {}


def test_lista_sin_edn_cuadra_con_la_tarjeta(esc):
    """Nacional, con lo real: la lista trae las mismas cuentas y piezas que la línea del tablero."""
    cn, u = esc
    r = rpc_json(cn, u["direccion"], "select public.cuentas_nuevas_detalle('{\"anio\":2026,\"mes\":12,\"fuente\":\"F2\",\"lista\":\"sin_edn\"}'::jsonb)")
    n, piezas = len(r["filas"]), sum(float(f["piezas"]) for f in r["filas"])
    assert (n, piezas) == _sin(_tablero(cn, u["direccion"]))


def test_edn_ve_en_sin_edn_solo_las_suyas(esc):
    cn, u = esc
    assert set(_detalle(cn, u["a"], "sin_edn")) == {"ABR"}
    assert _detalle(cn, u["b"], "sin_edn") == {}
    r = _tablero(cn, u["a"])
    assert not (llaves_recursivas(r) & LLAVES_SENSIBLES)


# ================================================================ meses siguientes: el crédito persiste
def test_persistencia_en_enero(esc):
    cn, u = esc
    _venta(cn, "CON", "2027-01-12", 8)      # con crédito de dic: sigue en F2
    _venta(cn, "SIN", "2027-01-13", 9)      # sin crédito y ya compró: Otros sin etiqueta
    r = _tablero(cn, u["direccion"], 2027, 1, zona=Z1)
    assert _cifras(r) == {"F1": 0, "F2": 8, "F3": 0, "OTROS": 9, "total": 17} and _sin(r) == (0, 0)
    assert _vista(cn, "v_ventas_fuente", 2027, 1, Z1) == _cifras(r)
    assert _f(r, "F2")["cuentas_nuevas"] == 0
    assert [float(m["piezas"] or 0) for m in _f(r, "F2")["meses"][-2:]] == [10, 8]
    assert _edn_mes(cn, u["admin"], u["a"], 2027, 1) == (0, 8, 0)  # piezas siguen; cuentas_anio sí es por año
    ed = rpc_json(cn, u["a"], "select public.tablero_edn()")
    assert (ed["anio"], ed["mes"], ed["cuentas_nuevas"], float(ed["piezas_nuevas"]), ed["cuentas_anio"]) == (2027, 1, 0, 8, 0)


def test_enero_no_acredita_interaccion_posterior(esc):
    cn, u = esc
    k = _ficha(cn, "ENE", "PRUEBA_A"); _venta(cn, "ENE", "2027-01-12", 4); _inter(cn, k, u["a"], "2027-01-20")
    r = _tablero(cn, u["direccion"], 2027, 1, zona=Z1)
    assert (_cifras(r)["F2"], _sin(r)) == (0, (1, 4))
    _inter(cn, k, u["a"], "2027-01-12")     # el mismo día de la compra sí vale
    r = _tablero(cn, u["direccion"], 2027, 1, zona=Z1)
    assert (_cifras(r)["F2"], _sin(r)) == (4, (0, 0))


def test_credito_ganado_despues_no_mueve_meses_previos(esc):
    """SIN no tiene crédito en dic; lo gana al ser recuperable en feb 2028. Dic 2026 no se reclasifica."""
    cn, u = esc
    cn.execute("update public.clientes set abreviacion = 'PRUEBA_B' where cuenta = %s", (P + "SIN",))
    _venta(cn, "SIN", "2028-02-10", 9); _inter(cn, u["k"]["SIN"], u["b"], "2028-02-01")
    assert _vista(cn, "v_ventas_fuente", 2026, 12, Z1) == DIC
    assert _vista(cn, "v_ventas_fuente", 2028, 2, Z1)["F2"] == 9


def test_dos_creditos_no_duplican_piezas(esc):
    """Dos créditos de la misma cuenta (dic 2026 y, ya recuperable, feb 2028): las piezas se suman una sola vez.
    La regla lee la Abreviacion vigente, así que ambos créditos salen a nombre del EDN actual (B)."""
    cn, u = esc
    cn.execute("update public.clientes set abreviacion = 'PRUEBA_B' where cuenta = %s", (P + "CON",))
    _inter(cn, u["k"]["CON"], u["b"], "2026-12-02")
    _venta(cn, "CON", "2028-02-10", 11); _inter(cn, u["k"]["CON"], u["b"], "2028-02-01")
    assert uno(cn, "select count(*) from public._creditos_edn() where idcliente = %s", (P + "CON",)) == 2
    assert _edn_mes(cn, u["admin"], u["b"], 2028, 2) == (1, 11, 1)
    assert _edn_mes(cn, u["admin"], u["a"], 2028, 2) == (0, 0, 0)
    assert _cifras(_tablero(cn, u["direccion"], 2028, 2, zona=Z1))["F2"] == 11


# ================================================================ embudo
def _ganada(cn, u, cliente, edn):
    cn.execute("insert into public.expedientes (cuenta_id, edn_id, etapa, primera_compra, primer_contacto_en) "
               "values (%s, %s, 'incorporado', '2026-12-10', '2026-12-02')", (u["k"][cliente], edn))


def _ganadas(cn, u, edn=None):
    return rpc_json(cn, u["direccion"], "select public.embudo(%s, %s)", (Z1, edn))["ganadas"]


def test_embudo_ganadas_exige_la_regla(esc):
    cn, u = esc
    for c in ("SIN", "CMR"):
        _ganada(cn, u, c, u["a"])
    e = rpc_json(cn, u["direccion"], "select public.embudo(%s, null)", (Z1,))
    assert e["ganadas"] == 0 and e["incorporadas"] == 2 and e["propuesta"] == 2    # lo demás no exige crédito
    _ganada(cn, u, "ORI", u["b"])                    # F3: cuenta sin crédito
    assert _ganadas(cn, u) == 1 and _ganadas(cn, u, u["b"]) == 1
    _ganada(cn, u, "CON", u["a"])                    # F2 con crédito de A
    assert _ganadas(cn, u) == 2 and _ganadas(cn, u, u["a"]) == 1
    assert _tablero(cn, u["direccion"], zona=Z1)["pilar"]["ganadas_acum"] == 2


def test_embudo_f2_del_mismo_edn(esc):
    """Expediente de B sobre una cuenta acreditada a A: cuenta para la empresa, no para B."""
    cn, u = esc
    _ganada(cn, u, "CON", u["b"])
    assert _ganadas(cn, u) == 1 and _ganadas(cn, u, u["b"]) == 0
    d = {x["id"]: x for x in rpc_json(cn, u["admin"], "select public.desempeno_edn(2026, 12, 12)")}
    assert d[str(u["b"])]["ganadas"] == 0 and d[str(u["b"])]["ganadas_anio"] == 0 and float(d[str(u["b"])]["llantas_nuevas"]) == 0


def test_embudo_antes_de_diciembre_sin_cambio(esc):
    cn, u = esc
    k = _ficha(cn, "NOV"); _venta(cn, "NOV", "2026-11-10", 4)
    u["k"]["NOV"] = k
    cn.execute("insert into public.expedientes (cuenta_id, edn_id, etapa, primera_compra, primer_contacto_en) "
               "values (%s, %s, 'incorporado', '2026-11-10', '2026-11-02')", (k, u["a"]))
    assert _ganadas(cn, u) == 1 and _ganadas(cn, u, u["a"]) == 1


# ================================================================ noviembre 2026 y anteriores
def test_meses_anteriores_sin_cambio_en_la_vista(esc):
    cn, _ = esc
    _venta(cn, "NOVSIN", "2026-11-10", 4)
    assert uno(cn, "select count(*) from public.v_ventas_fuente_d45 where (anio, mes) < (2026, 12) and fuente = 'F2'") > 0
    dif = uno(cn, "select count(*) from public.v_ventas_fuente f join public.v_ventas_fuente_d45 d using (id) "
                  "where (f.anio, f.mes) < (2026, 12) and f.fuente is distinct from d.fuente")
    assert dif == 0
    assert _vista(cn, "v_ventas_fuente", 2026, 11, Z1)["F2"] == 4


@pytest.mark.parametrize("anio,mes", [(2026, 11), (2026, 6), (2025, 12)])
def test_tablero_de_meses_anteriores_igual_que_d45(tx, anio, mes):
    cn = tx
    if not uno(cn, "select count(*) from public.ventas where anio = %s and mes = %s", (anio, mes)):
        pytest.skip("Dev no tiene ventas de ese mes")
    u = crear_usuario(cn, "direccion", nombre="PRUEBA_SQL_direccion")
    r = _tablero(cn, u, anio, mes)
    assert _cifras(r) == _vista(cn, "v_ventas_fuente_d45", anio, mes)
    assert r["pilar"]["otros"]["aplica"] is False and _sin(r) == (0, 0)
    assert _f(r, "F2")["cuentas_nuevas"] == uno(
        cn, "select count(*) from public._cuentas_nuevas_mes(%s, %s) where cuenta and fuente = 'F2'", (anio, mes))


# ================================================================ configuración
def test_configuracion_sembrada(tx):
    assert uno(tx, "select valor from public.configuracion where clave = 'f2_solo_edn_desde'") == "2026-12"
    assert uno(tx, "select valor from public.configuracion where clave = 'abreviaciones_inactivas'") == \
        "EDSOTO,MVAZQUEZ,AARREDONDO,JFERNANDEZ,FROJAS"


@pytest.mark.parametrize("valor", ["", "diciembre", "2026-13", "2026-00", "2026-1", "12-2026", "2026-12-01"])
def test_configuracion_mal_escrita_cae_a_diciembre(tx, valor):
    _config(tx, "f2_solo_edn_desde", valor)
    assert str(uno(tx, "select public._f2_edn_desde()")) == "2026-12-01"


def test_configuracion_ausente_y_valida(tx):
    tx.execute("delete from public.configuracion where clave = 'f2_solo_edn_desde'")
    assert str(uno(tx, "select public._f2_edn_desde()")) == "2026-12-01"
    _config(tx, "f2_solo_edn_desde", " 2027-02 ")
    assert str(uno(tx, "select public._f2_edn_desde()")) == "2027-02-01"


def test_configuracion_mueve_el_mes_de_corte(esc):
    cn, u = esc
    _config(cn, "f2_solo_edn_desde", "2027-01")
    r = _tablero(cn, u["direccion"], zona=Z1)
    assert _cifras(r) == {**DIC, "F2": 38, "OTROS": 2} == _vista(cn, "v_ventas_fuente_d45", 2026, 12, Z1)
    assert r["pilar"]["otros"]["aplica"] is False and _f(r, "F2")["cuentas_nuevas"] == 3


# ================================================================ siembra de D-81
LIGAS = {"ESOTO": "Edgar Soto", "DESARROLLONEG": "Ramiro Miranda", "DESARROLLONEG2": "Angel Theriot",
         "DESARROLLONEG3": "Omar Grimaldo", "REGCOMCH": "Saul Ibañez"}
INACTIVAS = ["EDSOTO", "MVAZQUEZ", "AARREDONDO", "JFERNANDEZ", "FROJAS"]


def _siembra(cn) -> dict:
    texto = (MIGRACIONES / MIGRACION).read_text(encoding="utf-8")
    ins = re.search(r"insert into public\.edn_abreviacion.*?on conflict \(abreviacion\) do nothing;", texto, re.S)
    bor = re.search(r"delete from public\.edn_abreviacion.*?;", texto, re.S)
    assert ins and bor, "no se encontró la siembra de D-81 en 0026"
    assert bor.start() < texto.index("insert into public.configuracion"), "el borrado debe ir antes de sembrar la clave"
    cn.execute(bor.group(0))
    cn.execute(ins.group(0))
    return dict(todos(cn, "select abreviacion, perfil_id from public.edn_abreviacion where abreviacion = any(%s)",
                      (list(LIGAS) + INACTIVAS,)))


@pytest.fixture()
def sin_ligas(tx):
    """Sin las ligas de D-81 y sin perfiles con esos nombres (solo dentro de la transacción)."""
    tx.execute("delete from public.edn_abreviacion where abreviacion = any(%s)", (list(LIGAS) + INACTIVAS,))
    tx.execute("update public.perfiles set nombre = 'PRUEBA_SQL_' || id::text where public.normalizar(nombre) in "
               "(select public.normalizar(x) from unnest(%s::text[]) x)", (list(LIGAS.values()),))
    return tx


def test_siembra_liga_los_cinco(sin_ligas):
    cn = sin_ligas
    ids = {a: crear_usuario(cn, "edn", nombre=n) for a, n in LIGAS.items()}
    assert _siembra(cn) == ids
    assert _siembra(cn) == ids                                       # idempotente


def test_siembra_normaliza_acentos_y_mayusculas(sin_ligas):
    uid = crear_usuario(sin_ligas, "edn", nombre="SAÚL IBAÑEZ")
    assert _siembra(sin_ligas) == {"REGCOMCH": uid}


def test_siembra_ambigua_o_no_edn_no_liga(sin_ligas):
    cn = sin_ligas
    crear_usuario(cn, "edn", nombre="Edgar Soto"); crear_usuario(cn, "edn", nombre="EDGAR SOTO")
    crear_usuario(cn, "comercial", nombre="Omar Grimaldo")
    assert _siembra(cn) == {}


def test_siembra_no_toca_lo_ligado_a_mano(sin_ligas):
    cn = sin_ligas
    otro = crear_usuario(cn, "edn", nombre="PRUEBA_SQL_OTRO")
    crear_usuario(cn, "edn", nombre="Edgar Soto")
    cn.execute("insert into public.edn_abreviacion (abreviacion, perfil_id) values ('ESOTO', %s)", (otro,))
    assert _siembra(cn) == {"ESOTO": otro}


@pytest.mark.parametrize("primera_vez", [True, False])
def test_siembra_quita_las_inactivas_solo_la_primera_vez(sin_ligas, primera_vez):
    """Sin la clave f2_solo_edn_desde (primera aplicación) las borra; al reaplicar respeta lo que ligó el admin."""
    cn = sin_ligas
    if primera_vez:
        cn.execute("delete from public.configuracion where clave = 'f2_solo_edn_desde'")
    uid = crear_usuario(cn, "edn", nombre="PRUEBA_SQL_OTRO")
    for a in INACTIVAS:
        cn.execute("insert into public.edn_abreviacion (abreviacion, perfil_id) values (%s, %s)", (a, uid))
    assert _siembra(cn) == ({} if primera_vez else {a: uid for a in INACTIVAS})


def test_inactivas_no_ligadas_en_dev(tx):
    assert uno(tx, "select count(*) from public.edn_abreviacion where abreviacion = any(%s)", (INACTIVAS,)) == 0


# ================================================================ permisos
INTERNAS = ["_f2_edn_desde()", "_nueva_sin_edn(text, boolean, uuid, int, int)", "_creditos_edn()", "_cargar_cuentas_nuevas()",
            "_piezas_edn(uuid, int, int)", "_f2_nuevas()"]
PUBLICAS = ["embudo(text, uuid)", "tablero_resumen(jsonb)", "tablero_edn()", "desempeno_edn(int, int, int)",
            "cuentas_nuevas_detalle(jsonb)"]


@pytest.mark.parametrize("fn", INTERNAS + PUBLICAS)
def test_permisos_de_funciones(tx, fn):
    f = f"public.{fn}"
    assert uno(tx, "select has_function_privilege('anon', %s, 'execute')", (f,)) is False
    assert uno(tx, "select has_function_privilege('authenticated', %s, 'execute')", (f,)) is (fn in PUBLICAS)
    definer, conf = tx.execute("select prosecdef, proconfig from pg_proc where oid = %s::regprocedure", (f,)).fetchone()
    assert definer is True and any(c.startswith("search_path=") for c in conf or [])


@pytest.mark.parametrize("vista", ["v_ventas_fuente", "v_ventas_fuente_d45"])
def test_vistas_cerradas_para_la_app(tx, vista):
    for rol in ("anon", "authenticated"):
        for p in ("select", "insert", "update", "delete"):
            assert uno(tx, "select has_table_privilege(%s, %s, %s)", (rol, f"public.{vista}", p)) is False, (rol, p)
    assert uno(tx, "select has_table_privilege('service_role', %s, 'select')", (f"public.{vista}",)) is True
    u = crear_usuario(tx, "admin")
    falla(tx, u, f"select 1 from public.{vista} limit 1", exc=INSUF)
    falla(tx, None, f"select 1 from public.{vista} limit 1", exc=INSUF, rol_pg="anon")


@pytest.mark.parametrize("sql", ["select public._cargar_cuentas_nuevas()", "select * from public._creditos_edn()",
                                 "select public._f2_edn_desde()"])
def test_internas_rechazadas_al_ejecutar(tx, sql):
    u = crear_usuario(tx, "admin")
    falla(tx, u, sql, exc=INSUF)
    falla(tx, None, sql, exc=INSUF, rol_pg="anon")


def test_service_role_lee_la_vista_y_los_controles(tx):
    """El cargador corre con service_role: la vista llama funciones internas y debe poder leerla."""
    with tx.transaction():
        tx.execute("select set_config('request.jwt.claims', '{\"role\":\"service_role\"}', true)")
        tx.execute("set local role service_role")
        assert uno(tx, "select count(*) from public.v_ventas_fuente where anio = 2026 and mes = 12") >= 0
        assert uno(tx, "select public.controles_fuentes()") is not None
        tx.execute("reset role")
        tx.execute("select set_config('request.jwt.claims', '', true)")


# ================================================================ control con datos reales de dev (dic 2026, al 21)
@pytest.fixture()
def real(tx):
    r = tx.execute("select max(fecha)::text, sum(unidades) filter (where linea_negocio = 'LlantaCamion' and anio = 2026 and mes = 12) "
                   "from public.ventas").fetchone()
    if r[0] != "2026-12-21":
        pytest.skip("Las cifras de control son de las ventas al 21 dic 2026")
    return tx, crear_usuario(tx, "direccion", nombre="PRUEBA_SQL_direccion")


def test_real_diciembre(real):
    cn, u = real
    if uno(cn, "select count(*) from public._creditos_edn()"):
        pytest.skip("Dev ya tiene cuentas con crédito a un EDN")
    r = _tablero(cn, u)
    assert _cifras(r) == {"F1": 3385, "F2": 0, "F3": 122, "OTROS": 758, "total": 4265}
    assert _sin(r) == (11, 543)
    f2 = _f(r, "F2")
    assert (f2["cuentas_nuevas"], f2["cuentas_recuperables"], f2["cuentas_no_cuentan"], f2["cierre"]) == (0, 0, 6, 0)
    assert float(uno(cn, "select sum(piezas) from public._cuentas_nuevas_mes(2026, 12) where not cuenta and fuente = 'F2'")) == 19


def test_real_una_cuenta_gana_credito(real):
    """Sobre una cuenta real, dentro de la transacción revertida. Solo se comparan números."""
    cn, u = real
    edn = crear_usuario(cn, "edn", nombre="PRUEBA_SQL_EDN_REAL")
    fila = cn.execute("select idcliente, id_crm, piezas::float from public._cuentas_nuevas_mes(2026, 12) "
                      "where cuenta and fuente = 'F2' and edn_id is null and id_crm is not null order by piezas desc limit 1").fetchone()
    if fila is None:
        pytest.skip("Sin cuentas reales sin EDN con ficha del CRM")
    antes, sin_antes = _cifras(_tablero(cn, u)), _sin(_tablero(cn, u))
    cn.execute("insert into public.edn_abreviacion (abreviacion, perfil_id) values ('PRUEBA_REAL', %s)", (edn,))
    cn.execute("update public.clientes set abreviacion = 'PRUEBA_REAL' where id_crm = %s", (fila[1],))
    k = uno(cn, "select id from public.cuentas where id_crm = %s", (fila[1],)) or \
        uno(cn, "insert into public.cuentas (id_crm, nombre) values (%s, 'PRUEBA_SQL cuenta') returning id", (fila[1],))
    piezas = fila[2]
    del fila
    assert _cifras(_tablero(cn, u)) == antes                          # la Abreviacion sola no basta
    _inter(cn, k, edn, "2026-12-20")
    r = _tablero(cn, u)
    assert _cifras(r) == {**antes, "F2": antes["F2"] + piezas, "OTROS": antes["OTROS"] - piezas}
    assert _sin(r) == (sin_antes[0] - 1, sin_antes[1] - piezas)
    assert _vista(cn, "v_ventas_fuente", 2026, 12) == _cifras(r)
    assert next(x for x in r["edn"] if x["id"] == str(edn))["mes"]["cuentas_nuevas"] == 1
    assert _edn_mes(cn, crear_usuario(cn, "admin"), edn) == (1, piezas, 1)


# ================================================================ reaplicar la migración
def test_reaplicar_0026_no_cambia_nada(esc):
    """Idempotente: mismas cifras, misma configuración editada por el admin y la vista sigue cerrada."""
    cn, u = esc
    cn.execute("update public.configuracion set valor = 'PRUEBA' where clave = 'abreviaciones_inactivas'")
    antes = _cifras(_tablero(cn, u["direccion"], zona=Z1))
    sql = (MIGRACIONES / MIGRACION).read_text(encoding="utf-8")
    cn.execute(sql)
    cn.execute(sql)
    assert _cifras(_tablero(cn, u["direccion"], zona=Z1)) == antes == DIC
    assert uno(cn, "select valor from public.configuracion where clave = 'abreviaciones_inactivas'") == "PRUEBA"
    assert uno(cn, "select has_table_privilege('authenticated', 'public.v_ventas_fuente', 'select')") is False
