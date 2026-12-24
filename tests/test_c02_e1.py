"""C02-E1 — Cargas v2, catálogos, fuentes y metas (D-39…D-50, D-57, D-59, D-60, D-61; T-11, T-14, T-15).

Dev YA tiene datos reales (ventas sep–dic 2026, cuentas_base, regiones, metas_fuente). Las pruebas sintéticas
se aíslan así: todo vive dentro de la transacción `tx` (siempre se revierte) y, cuando una función trabaja sobre
toda la tabla (congelar_base, generar_metas), primero se borra dentro de esa transacción lo que estorba.
Los datos sintéticos llevan prefijo PRUEBA_SQL_. Las pruebas del cargador (sección 8) no tocan la base.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    GRANDES, HOMBRES, INSUF, MACRO, MEDIANOS, PEQUENOS, RAISE, ROLES, ROLES_MARGEN, SUC1, SUC2, Z1, Z2,
    como_filas, como_todos, como_uno, crear_cliente, crear_usuario, crear_zonas, falla, rpc_json, todos, uno,
    usuarios_por_rol,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cargar_datos as cd  # noqa: E402

CUENTAS_META = "CUENTAS MEDIANAS O REGIONALES"
SUC3 = "PRUEBA_SQL_SUC3"
TABLAS_NUEVAS = ["regiones", "configuracion", "dias_inhabiles", "credito_express", "credito_express_entregas",
                 "cuentas_base", "bases_mensuales", "metas_fuente", "metas_detalle"]
TABLAS_ADMIN = ["regiones", "configuracion", "dias_inhabiles", "metas_fuente", "metas_detalle"]
NO_ADMIN = [r for r in ROLES if r != "admin"]


# ---------------------------------------------------------------- utilerías locales
def venta(cn, idcliente: str, fecha: str, unidades: float, segmento: str = "TYCMORS", subsegmento: str = GRANDES,
          sucursal: str = SUC1, linea: str = "LlantaCamion", familia: str | None = "PRUEBA_FAM",
          zona: str | None = None) -> int:
    """Venta sintética en fecha fija (ISO). Regresa el id."""
    return uno(cn,
               "insert into public.ventas (fecha, anio, mes, idcliente, cliente, segmento, subsegmento, linea_negocio, "
               " familia, sucursal, venta, utilidad_bruta, unidades, zona) "
               "select d, extract(year from d)::int, extract(month from d)::int, %s, 'PRUEBA cliente', %s, %s, %s, "
               " %s, %s, 1000, 100, %s, %s from (select %s::date as d) x returning id",
               (idcliente, segmento, subsegmento, linea, familia, sucursal, unidades, zona, fecha))


def hist(cn, idcliente: str, anio: int, mes: int, piezas: float, linea: str = "LlantaCamion") -> None:
    cn.execute("insert into public.ventas_hist_mensual (idcliente, cliente, subsegmento, linea_negocio, sucursal, "
               " anio, mes, venta, utilidad_bruta, piezas) values (%s, 'PRUEBA cliente', %s, %s, %s, %s, %s, 1000, 100, %s)",
               (idcliente, GRANDES, linea, SUC1, anio, mes, piezas))


def region(cn, sucursal: str, reg: str) -> None:
    cn.execute("insert into public.regiones (sucursal, region, zona, plaza) values (%s, %s, 'PRUEBA_ZONA', %s) "
               "on conflict (sucursal) do update set region = excluded.region", (sucursal, reg, f"PRUEBA_PLAZA_{sucursal}"))


def sucursales_y_regiones(cn) -> None:
    """SUC1 = NORTE (no F3), SUC2 = ORIENTE (F3), SUC3 = ' guadalajara ' (F3, sin normalizar)."""
    crear_zonas(cn)
    cn.execute("insert into public.sucursales (sucursal, ciudad, en_proyecto, zona) values (%s, 'PRUEBA_CIUDAD3', true, %s)",
               (SUC3, Z2))
    region(cn, SUC1, "PRUEBA_NORTE")
    region(cn, SUC2, "ORIENTE")
    region(cn, SUC3, " guadalajara ")


def su_json(cn, sql: str, params=None):
    v = uno(cn, sql, params)
    return json.loads(v) if isinstance(v, str) else v


# ================================================================ 1. días hábiles (D-40)
def test_dias_habiles_diciembre_2026(tx):
    cn = tx
    assert uno(cn, "select public.dias_habiles(2026, 12)") == 25
    assert uno(cn, "select public.dias_habiles(2026, 12, '2026-12-16')") == 14


def test_dias_habiles_domingo_no_cuenta(tx):
    cn = tx
    assert uno(cn, "select extract(isodow from date '2026-12-06')::int") == 7
    sab = uno(cn, "select public.dias_habiles(2026, 12, '2026-12-05')")
    dom = uno(cn, "select public.dias_habiles(2026, 12, '2026-12-06')")
    lun = uno(cn, "select public.dias_habiles(2026, 12, '2026-12-07')")
    assert sab == 5 and dom == 5 and lun == 6


def test_dias_habiles_dia_inhabil_agregado(tx):
    cn = tx
    cn.execute("insert into public.dias_inhabiles (fecha, motivo) values ('2026-12-10', 'PRUEBA_SQL inhábil')")
    assert uno(cn, "select public.dias_habiles(2026, 12)") == 24
    assert uno(cn, "select public.dias_habiles(2026, 12, '2026-12-16')") == 13
    assert uno(cn, "select public.dias_habiles(2026, 12, '2026-12-09')") == 8


def test_semilla_dias_inhabiles_y_configuracion(tx):
    cn = tx
    fechas = {r[0] for r in todos(cn, "select fecha from public.dias_inhabiles")}
    assert {dt.date(2026, 12, 25), dt.date(2026, 12, 31), dt.date(2027, 1, 1)} <= fechas
    conf = dict(todos(cn, "select clave, valor from public.configuracion"))
    assert conf["margen_objetivo"] == "0.11"
    assert conf["llantas_por_camion_anio"] == "10"
    assert conf["fecha_corte_base"] == "2026-12-01"
    assert uno(cn, "select llantas_meta from public.metas where anio = 2026 and mes = 12") == 7000


# ================================================================ 2. clasificación por fuente (D-45)
@pytest.fixture()
def fuentes(tx):
    cn = tx
    sucursales_y_regiones(cn)
    cn.execute("insert into public.cuentas_base (idcliente, segmento, origen) values "
               "('PRUEBA_SQL_BASE1', 'TYCMORS', 'ventas'), ('PRUEBA_SQL_BASE2', 'PRUEBA_OTRO_SEG', 'ventas') "
               "on conflict (idcliente) do nothing")
    f = "2026-12-10"
    ids = {
        # F3: TYCMORS en ORIENTE aunque el cliente sea base.
        "base_oriente": venta(cn, "PRUEBA_SQL_BASE1", f, 7, sucursal=SUC2),
        "nueva_guadalajara": venta(cn, "PRUEBA_SQL_NUEVA1", f, 11, sucursal=SUC3, subsegmento=PEQUENOS),
        # F1: base, fuera de F3 (sucursal no F3, o región F3 pero segmento no TYCMORS).
        "base_norte": venta(cn, "PRUEBA_SQL_BASE1", f, 13, sucursal=SUC1),
        "base_otro_seg_oriente": venta(cn, "PRUEBA_SQL_BASE2", f, 17, sucursal=SUC2, segmento="PRUEBA_OTRO_SEG",
                                       subsegmento="PRUEBA_SUB"),
        "base_pequeno": venta(cn, "PRUEBA_SQL_BASE1", f, 19, sucursal=SUC1, subsegmento=PEQUENOS),
        # F2: TYCMORS no base en los 4 subsegmentos del Pilar 1.
        "nueva_grandes": venta(cn, "PRUEBA_SQL_NUEVA2", f, 23, subsegmento=GRANDES),
        "nueva_macro": venta(cn, "PRUEBA_SQL_NUEVA2", f, 29, subsegmento=MACRO),
        "nueva_medianos": venta(cn, "PRUEBA_SQL_NUEVA2", f, 31, subsegmento=MEDIANOS),
        "nueva_cuentas_med": venta(cn, "PRUEBA_SQL_NUEVA2", f, 37, subsegmento=CUENTAS_META),
        # OTROS.
        "nueva_pequeno": venta(cn, "PRUEBA_SQL_NUEVA3", f, 41, subsegmento=PEQUENOS),
        "nueva_hombres": venta(cn, "PRUEBA_SQL_NUEVA3", f, 43, subsegmento=HOMBRES),
        "nueva_otro_seg_oriente": venta(cn, "PRUEBA_SQL_NUEVA4", f, 47, sucursal=SUC2, segmento="PRUEBA_OTRO_SEG",
                                        subsegmento=GRANDES),
        "sin_region": venta(cn, "PRUEBA_SQL_NUEVA5", f, 53, sucursal="PRUEBA_SQL_SIN_REGION", subsegmento=PEQUENOS),
    }
    rin = venta(cn, "PRUEBA_SQL_BASE1", f, 1000, linea="Rin")
    return cn, ids, rin


# Clasificación de D-45 (v_ventas_fuente_d45). La final (v_ventas_fuente) manda a OTROS lo de F2 sin crédito a un EDN
# desde dic 2026 (D-82): aquí nadie tiene crédito.
ESPERADO_FUENTE = {
    "base_oriente": "F3", "nueva_guadalajara": "F3",
    "base_norte": "F1", "base_otro_seg_oriente": "F1", "base_pequeno": "F1",
    "nueva_grandes": "F2", "nueva_macro": "F2", "nueva_medianos": "F2", "nueva_cuentas_med": "F2",
    "nueva_pequeno": "OTROS", "nueva_hombres": "OTROS", "nueva_otro_seg_oriente": "OTROS", "sin_region": "OTROS",
}


@pytest.mark.parametrize("vista,esperado", [
    ("v_ventas_fuente_d45", ESPERADO_FUENTE),
    ("v_ventas_fuente", {k: "OTROS" if v == "F2" else v for k, v in ESPERADO_FUENTE.items()}),
])
def test_clasificacion_por_fuente(fuentes, vista, esperado):
    cn, ids, _ = fuentes
    por_id = {r[0]: r[1] for r in todos(cn, f"select id, fuente from public.{vista} where id = any(%s)",
                                        (list(ids.values()),))}
    obtenido = {k: por_id.get(v) for k, v in ids.items()}
    assert obtenido == esperado


@pytest.mark.parametrize("vista,f2", [("v_ventas_fuente_d45", 23 + 29 + 31 + 37), ("v_ventas_fuente", 0)])
def test_cada_renglon_en_una_sola_fuente_y_suma(fuentes, vista, f2):
    cn, ids, rin = fuentes
    filas = todos(cn, f"select id, count(*) from public.{vista} where idcliente like 'PRUEBA_SQL_%%' "
                      "group by id")
    assert len(filas) == len(ids) and all(n == 1 for _, n in filas)
    assert uno(cn, f"select count(*) from public.{vista} where id = %s", (rin,)) == 0  # Rin no es LC
    suma = dict(todos(cn, f"select fuente, sum(unidades) from public.{vista} "
                          "where idcliente like 'PRUEBA_SQL_%%' group by fuente"))
    total_lc = uno(cn, "select sum(unidades) from public.ventas where idcliente like 'PRUEBA_SQL_%%' "
                       "and linea_negocio = 'LlantaCamion'")
    assert sum(suma.values()) == total_lc
    assert float(suma["F3"]) == 7 + 11 and float(suma["F1"]) == 13 + 17 + 19
    assert float(suma.get("F2", 0)) == f2
    assert float(suma["OTROS"]) == 41 + 43 + 47 + 53 + (23 + 29 + 31 + 37 - f2)   # D-82: lo que sale de F2 cae en OTROS


def test_vista_no_duplica_renglones_toda_la_tabla(tx):
    """Con todos los datos de dev: la vista tiene exactamente los renglones de Llanta Camión de ventas."""
    cn = tx
    assert uno(cn, "select count(*) from public.v_ventas_fuente") == \
        uno(cn, "select count(*) from public.ventas where linea_negocio = 'LlantaCamion'")
    assert uno(cn, "select count(*) from public.v_ventas_fuente where fuente not in ('F1','F2','F3','OTROS')") == 0


def test_controles_fuentes_suman_el_total_por_mes(fuentes):
    """F1+F2+F3+OTROS = total en cada mes (datos reales de dev más los sintéticos)."""
    cn, _, _ = fuentes
    meses = su_json(cn, "select public.controles_fuentes()")
    assert meses, "controles_fuentes() no regresó meses"
    for m in meses:
        assert abs(float(m["F1"]) + float(m["F2"]) + float(m["F3"]) + float(m["OTROS"]) - float(m["total"])) < 0.001, m


def test_controles_fuentes_solo_admin(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    assert como_uno(cn, u["admin"], "select public.controles_fuentes()") is not None
    for r in NO_ADMIN:
        assert como_uno(cn, u[r], "select public.controles_fuentes()") is None, r


def test_vista_cerrada_y_ventas_respeta_zona_del_edn(fuentes):
    """C-04: la vista ya no se lee desde la app (solo funciones y service_role). La zona se sigue cuidando en ventas."""
    cn, _, _ = fuentes
    venta(cn, "PRUEBA_SQL_ZONA1", "2026-12-11", 3, zona=Z1)
    venta(cn, "PRUEBA_SQL_ZONA2", "2026-12-11", 5, sucursal=SUC2, zona=Z2)
    edn = crear_usuario(cn, "edn", zona=Z1)
    for r in (edn, crear_usuario(cn, "admin")):
        falla(cn, r, "select idcliente from public.v_ventas_fuente limit 1", exc=INSUF)
    filas = como_todos(cn, edn, "select idcliente from public.ventas "
                                "where idcliente in ('PRUEBA_SQL_ZONA1', 'PRUEBA_SQL_ZONA2')")
    assert [f[0] for f in filas] == ["PRUEBA_SQL_ZONA1"]


# ================================================================ 3. congelar_base (D-45, D-46, T-11, T-14)
@pytest.fixture()
def base_sintetica(tx):
    """Periodo dic 2025–nov 2026 vacío de datos reales; ventas diarias sintéticas en oct y nov 2026."""
    cn = tx
    sucursales_y_regiones(cn)
    cn.execute("delete from public.ventas where fecha >= '2025-12-01' and fecha < '2026-12-01'")
    cn.execute("delete from public.ventas_hist_mensual where make_date(anio, mes, 1) >= '2025-11-01' "
               "and make_date(anio, mes, 1) < '2026-12-01'")
    # Ventas diarias (oct y nov 2026).
    venta(cn, "PRUEBA_SQL_B1", "2026-10-05", 10)                              # base, GRANDES
    venta(cn, "PRUEBA_SQL_B1", "2026-11-05", 20)
    venta(cn, "PRUEBA_SQL_B2", "2026-11-06", 4, segmento="PRUEBA_OTRO_SEG",
          subsegmento="PRUEBA_SUB")                                           # base, cualquier segmento
    venta(cn, "PRUEBA_SQL_B3", "2026-10-07", 5)                               # neto 0 -> no
    venta(cn, "PRUEBA_SQL_B3", "2026-11-07", -5)
    venta(cn, "PRUEBA_SQL_B4", "2026-11-08", -3)                              # neto negativo -> no
    venta(cn, "PRUEBA_SQL_B5", "2026-11-09", 50, linea="Rin")                 # no es LC -> no
    venta(cn, "PRUEBA_SQL_B6", "2026-12-02", 9)                               # fuera del periodo -> no
    venta(cn, "PRUEBA_SQL_B7", "2026-11-10", 8, sucursal=SUC2, subsegmento=MACRO)  # base y F3
    # Histórico mensual.
    hist(cn, "PRUEBA_SQL_H1", 2026, 3, 7)        # solo histórico, mes sin ventas diarias -> entra 'historico'
    hist(cn, "PRUEBA_SQL_H2", 2026, 11, 7)       # mes con ventas diarias -> no
    hist(cn, "PRUEBA_SQL_H3", 2026, 3, 5)        # neto 0 en el histórico -> no (T-11)
    hist(cn, "PRUEBA_SQL_H3", 2026, 4, -5)
    hist(cn, "PRUEBA_SQL_H4", 2025, 11, 7)       # antes del periodo -> no
    hist(cn, "PRUEBA_SQL_H5", 2026, 3, 7, linea="Rin")  # no es LC -> no
    hist(cn, "PRUEBA_SQL_B1", 2026, 3, 7)        # ya está por ventas: se queda origen 'ventas'
    return cn


def _congelar_su(cn):
    return su_json(cn, "select public.congelar_base()")


def test_congelar_base_quien_entra(base_sintetica):
    cn = base_sintetica
    res = _congelar_su(cn)
    base = {r[0]: r[1:] for r in todos(cn, "select idcliente, origen, piezas_total, piezas_prom, meses_con_compra "
                                           "from public.cuentas_base")}
    assert set(base) == {"PRUEBA_SQL_B1", "PRUEBA_SQL_B2", "PRUEBA_SQL_B7", "PRUEBA_SQL_H1"}
    assert base["PRUEBA_SQL_B1"][0] == "ventas"
    assert float(base["PRUEBA_SQL_B1"][1]) == 30 and float(base["PRUEBA_SQL_B1"][2]) == 15
    assert base["PRUEBA_SQL_B1"][3] == 2
    assert base["PRUEBA_SQL_H1"][0] == "historico"
    assert res["cuentas"] == 4 and res["cuentas_historico"] == 1 and res["meses"] == 2


def test_congelar_base_bases_mensuales(base_sintetica):
    cn = base_sintetica
    _congelar_su(cn)
    b = {r[0]: (float(r[1]), r[2]) for r in todos(cn, "select clave, piezas, meses from public.bases_mensuales")}
    # LC del periodo: 10+20+4+5-5-3+8 = 39 en 2 meses.
    assert b["TOTAL"] == (19.5, 2)
    assert b["F1"] == (17.0, 2)           # B1 30 + B2 4 (B7 es F3)
    assert b["F3"] == (4.0, 2)            # B7 8
    assert b[f"SUB:{GRANDES}"] == (13.5, 2)  # 10+20+5-5-3
    assert b[f"SUB:{MACRO}"] == (4.0, 2)
    assert b[f"SUB:{MEDIANOS}"] == (0.0, 2)
    assert f"SUB:{PEQUENOS}" not in b


def test_congelar_base_guarda_meses_y_no_toca_metas(base_sintetica):
    cn = base_sintetica
    cn.execute("delete from public.metas_fuente where anio = 2026 and mes = 12")
    cn.execute("insert into public.metas_fuente (anio, mes, fuente, piezas, clientes) values (2026, 12, 'F1', 4321, null)")
    antes = todos(cn, "select * from public.metas_fuente order by 1, 2, 3")
    antes_det = todos(cn, "select * from public.metas_detalle order by 1, 2, 3, 4")
    _congelar_su(cn)
    assert uno(cn, "select valor from public.configuracion where clave = 'base_meses'") == "2026-10,2026-11"
    assert todos(cn, "select * from public.metas_fuente order by 1, 2, 3") == antes
    assert todos(cn, "select * from public.metas_detalle order by 1, 2, 3, 4") == antes_det


def test_congelar_base_solo_admin(base_sintetica):
    cn = base_sintetica
    u = usuarios_por_rol(cn)
    for r in NO_ADMIN:
        falla(cn, u[r], "select public.congelar_base()", exc=RAISE, match="solo el administrador")
    res = rpc_json(cn, u["admin"], "select public.congelar_base()")
    assert res["cuentas"] == 4


def test_congelar_base_sin_ventas_del_periodo_falla(tx):
    cn = tx
    cn.execute("delete from public.ventas where fecha >= '2025-12-01' and fecha < '2026-12-01'")
    with pytest.raises(RAISE, match="no hay ventas diarias"):
        with cn.transaction():
            cn.execute("select public.congelar_base()")


def test_congelar_base_anon_sin_permiso(tx):
    cn = tx
    assert uno(cn, "select has_function_privilege('anon', 'public.congelar_base()', 'execute')") is False


# ================================================================ 4. generar_metas (D-47, D-48, T-14)
@pytest.fixture()
def metas(tx):
    cn = tx
    crear_zonas(cn)
    cn.execute("delete from public.bases_mensuales where true")
    cn.execute("insert into public.bases_mensuales (clave, piezas, meses) values "
               "('TOTAL', 5000, 3), ('F1', 3000.4, 3), ('F3', 800.6, 3), (%s, 1000, 3), (%s, 500, 3), (%s, 333, 3)",
               (f"SUB:{GRANDES}", f"SUB:{MACRO}", f"SUB:{MEDIANOS}"))
    cn.execute("delete from public.metas_fuente where true")
    cn.execute("delete from public.metas_detalle where true")
    return cn


def _mf(cn, fuente, anio=2026, mes=12):
    return cn.execute("select piezas, clientes, incremento from public.metas_fuente "
                      "where anio = %s and mes = %s and fuente = %s", (anio, mes, fuente)).fetchone()


def test_generar_metas_diciembre(metas):
    cn = metas
    uno(cn, "select public.generar_metas(false)")
    f1, f2, f3 = _mf(cn, "F1"), _mf(cn, "F2"), _mf(cn, "F3")
    assert f1[0] == 3000 + 514 and f1[2] == 514 and f1[1] is None
    assert f2[0] == 557 and f2[1] == 15
    assert f3[0] == 801 + 429 and f3[2] == 429 and f3[1] is None
    assert f1[2] + f2[0] + f3[2] == 7000 - 5500


def test_generar_metas_detalle_edn_y_subsegmento(metas):
    cn = metas
    uno(cn, "select public.generar_metas(false)")
    edn = {r[0]: (r[1], r[2]) for r in todos(cn, "select clave, piezas, cuentas from public.metas_detalle "
                                                 "where anio = 2026 and mes = 12 and tipo = 'edn'")}
    zonas = {r[0] for r in todos(cn, "select zona from public.zonas")}
    assert set(edn) == zonas and {Z1, Z2} <= zonas
    assert all(v == (round(557 / 5), 3) for v in edn.values())
    sub = {r[0]: r[1] for r in todos(cn, "select clave, piezas from public.metas_detalle "
                                         "where anio = 2026 and mes = 12 and tipo = 'subsegmento'")}
    assert sub[GRANDES] == round(1000 * 7000 / 5000)
    assert sub[MACRO] == round(500 * 7000 / 5000)
    assert sub[MEDIANOS] == round(333 * 7000 / 5000)
    assert PEQUENOS not in sub


def test_generar_metas_respeta_edicion_y_reemplazar_la_sobreescribe(metas):
    cn = metas
    u = usuarios_por_rol(cn)
    uno(cn, "select public.generar_metas(false)")
    assert como_filas(cn, u["admin"], "update public.metas_fuente set piezas = 1234 "
                                      "where anio = 2026 and mes = 12 and fuente = 'F1'") == 1
    assert como_filas(cn, u["admin"], "update public.metas_detalle set piezas = 99 "
                                      "where anio = 2026 and mes = 12 and tipo = 'edn' and clave = %s", (Z1,)) == 1
    como_uno(cn, u["admin"], "select public.generar_metas(false)")
    assert _mf(cn, "F1")[0] == 1234
    assert uno(cn, "select piezas from public.metas_detalle where anio = 2026 and mes = 12 and tipo = 'edn' "
                   "and clave = %s", (Z1,)) == 99
    como_uno(cn, u["admin"], "select public.generar_metas(true)")
    assert _mf(cn, "F1")[0] == 3514
    assert uno(cn, "select piezas from public.metas_detalle where anio = 2026 and mes = 12 and tipo = 'edn' "
                   "and clave = %s", (Z1,)) == 111


def test_generar_metas_solo_admin(metas):
    cn = metas
    u = usuarios_por_rol(cn)
    for r in NO_ADMIN:
        falla(cn, u[r], "select public.generar_metas(true)", exc=RAISE, match="solo el administrador")
    assert uno(cn, "select count(*) from public.metas_fuente") == 0


# ================================================================ 5. controles con los datos reales
def _control(cn, anio, mes):
    meses = su_json(cn, "select public.controles_fuentes()") or []
    for m in meses:
        if m["anio"] == anio and m["mes"] == mes:
            return m
    pytest.skip(f"Sin ventas reales de {anio}-{mes:02d} en dev")


def test_controles_reales_noviembre(tx):
    m = _control(tx, 2026, 11)
    assert float(m["total"]) == 5026
    assert float(m["pilar"]) == 2976


def test_controles_reales_diciembre(tx):
    # Diciembre sigue abierto: se compara contra lo que haya cargado, no contra una fecha fija (C04-E5).
    m = _control(tx, 2026, 12)
    al, total, pilar = todos(tx, "select max(v.fecha)::text, sum(v.unidades)::float8, coalesce(sum(v.unidades) filter (where v.segmento = 'TYCMORS' "
                      "and s.cuenta_meta), 0)::float8 from public.ventas v left join public.subsegmentos s on s.subsegmento = v.subsegmento "
                      "where v.anio = 2026 and v.mes = 12 and v.linea_negocio = 'LlantaCamion'")[0]
    assert (str(m["max_fecha"]), float(m["total"]), float(m["pilar"])) == (al, total, pilar)


# ================================================================ 6. potencial y participación (D-50, T-15)
def test_recalcular_potencial(tx):
    cn = tx
    crear_zonas(cn)
    ultimos = todos(cn, "select anio, mes from (select distinct anio, mes from public.ventas) m "
                        "order by anio desc, mes desc limit 4")
    if len(ultimos) < 4:
        pytest.skip("dev necesita al menos 4 meses en ventas")
    crear_cliente(cn, "PRUEBA_SQL_POT1", "PRUEBA_SQL_CTA_POT1", camiones=12)
    crear_cliente(cn, "PRUEBA_SQL_POT2", "PRUEBA_SQL_CTA_POT2", camiones=0)
    crear_cliente(cn, "PRUEBA_SQL_POT3", "PRUEBA_SQL_CTA_POT3", camiones=24)  # sin ventas: participación 0
    cn.execute("update public.clientes set camiones = null where id_crm = 'PRUEBA_SQL_POT2'")
    (a1, m1), (a2, m2), (a3, m3), (a4, m4) = ultimos
    venta(cn, "PRUEBA_SQL_CTA_POT1", f"{a1}-{m1:02d}-01", 12)
    venta(cn, "PRUEBA_SQL_CTA_POT1", f"{a2}-{m2:02d}-01", 18)
    venta(cn, "PRUEBA_SQL_CTA_POT1", f"{a3}-{m3:02d}-01", 0)
    venta(cn, "PRUEBA_SQL_CTA_POT1", f"{a4}-{m4:02d}-01", 500)          # 4º mes: no cuenta
    venta(cn, "PRUEBA_SQL_CTA_POT1", f"{a1}-{m1:02d}-01", 300, linea="Rin")  # no es LC
    venta(cn, "PRUEBA_SQL_CTA_POT2", f"{a1}-{m1:02d}-01", 30)
    n = uno(cn, "select public.recalcular_potencial()")
    assert n >= 3
    r = dict((x[0], x[1:]) for x in todos(cn, "select id_crm, potencial_llantas_mes, participacion from public.clientes "
                                              "where id_crm like 'PRUEBA_SQL_POT%%'"))
    assert float(r["PRUEBA_SQL_POT1"][0]) == 10.0
    assert float(r["PRUEBA_SQL_POT1"][1]) == round((12 + 18 + 0) / 3 / 10.0, 3)  # 1.000
    assert r["PRUEBA_SQL_POT2"] == (None, None)
    assert float(r["PRUEBA_SQL_POT3"][0]) == 20.0 and float(r["PRUEBA_SQL_POT3"][1]) == 0


def test_recalcular_potencial_solo_admin(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    for r in NO_ADMIN:
        falla(cn, u[r], "select public.recalcular_potencial()", exc=RAISE, match="solo el administrador")


# ================================================================ 7. seguridad
def test_rls_activado_en_tablas_nuevas(tx):
    filas = dict(todos(tx, "select c.relname, c.relrowsecurity from pg_class c join pg_namespace n on n.oid = c.relnamespace "
                           "where n.nspname = 'public' and c.relname = any(%s)", (TABLAS_NUEVAS,)))
    assert filas == {t: True for t in TABLAS_NUEVAS}


@pytest.mark.parametrize("tabla", TABLAS_NUEVAS + ["v_ventas_fuente", "v_ventas_fuente_d45"])
def test_anon_sin_privilegios(tx, tabla):
    cn = tx
    for p in ("select", "insert", "update", "delete"):
        assert uno(cn, "select has_table_privilege('anon', %s, %s)", (f"public.{tabla}", p)) is False, p
    assert uno(cn, "select has_any_column_privilege('anon', %s, 'select')", (f"public.{tabla}",)) is False
    falla(cn, None, f"select * from public.{tabla} limit 1", exc=INSUF, rol_pg="anon")


def test_anon_sin_columnas_de_potencial_ni_funciones(tx):
    cn = tx
    for c in ("potencial_llantas_mes", "participacion"):
        assert uno(cn, "select has_column_privilege('anon', 'public.clientes', %s, 'select')", (c,)) is False
    for f in ("public.config_num(text)", "public.config_fecha(text)", "public.mezcla_familia(text)",
              "public.dias_habiles(int, int, date)", "public.congelar_base()", "public.generar_metas(boolean)",
              "public.recalcular_potencial()", "public.controles_fuentes()"):
        assert uno(cn, "select has_function_privilege('anon', %s, 'execute')", (f,)) is False, f


@pytest.fixture()
def seguridad(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    u["inactivo"] = crear_usuario(cn, "admin", activo=False)
    region(cn, SUC1, "PRUEBA_NORTE")
    cn.execute("insert into public.credito_express (idcliente, cliente, tipo, plazo, limite, saldo, vencido, fecha_lista, "
               " archivo) values ('PRUEBA_SQL_CE1', 'PRUEBA cliente', 'PRUEBA', '30', 1000, 500, 100, '2026-11-28', "
               " 'PRUEBA.xlsx') on conflict (idcliente) do nothing")
    cn.execute("insert into public.cuentas_base (idcliente, segmento, piezas_total, piezas_prom) values "
               "('PRUEBA_SQL_CB1', 'TYCMORS', 30, 10) on conflict (idcliente) do nothing")
    cn.execute("insert into public.credito_express_entregas (idcliente, usuario_id, comentario) values "
               "('PRUEBA_SQL_CE1', %s, 'PRUEBA')", (u["edn"],))
    return cn, u


@pytest.mark.parametrize("rol", ROLES)
def test_lectura_por_rol(seguridad, rol):
    cn, u = seguridad
    uid = u[rol]
    for t in ["regiones", "configuracion", "dias_inhabiles", "metas_fuente", "metas_detalle", "bases_mensuales",
              "credito_express_entregas"]:
        como_uno(cn, uid, f"select count(*) from public.{t}")  # no falla
    assert como_uno(cn, uid, "select count(*) from public.regiones where sucursal = %s", (SUC1,)) == 1
    # D-25: el margen objetivo solo lo leen los roles con margen (política configuracion_leer).
    assert como_uno(cn, uid, "select count(*) from public.configuracion where clave = 'margen_objetivo'") == (
        1 if rol in ROLES_MARGEN else 0)
    # cee_leer: roles con margen, y el EDN solo para clientes de su zona (PRUEBA_SQL_CE1 no tiene ficha ni zona).
    assert como_uno(cn, uid, "select count(*) from public.credito_express_entregas where idcliente = 'PRUEBA_SQL_CE1'") == (
        1 if rol in ROLES_MARGEN else 0)
    assert como_uno(cn, uid, "select count(*) from public.cuentas_base where idcliente = 'PRUEBA_SQL_CB1'") == 1
    ve_ce = como_uno(cn, uid, "select count(*) from public.credito_express where idcliente = 'PRUEBA_SQL_CE1'")
    assert ve_ce == (1 if rol in ROLES_MARGEN else 0)


def test_usuario_inactivo_no_ve_nada(seguridad):
    cn, u = seguridad
    for t in ["regiones", "configuracion", "credito_express", "credito_express_entregas", "metas_fuente"]:
        assert como_uno(cn, u["inactivo"], f"select count(*) from public.{t}") == 0, t


@pytest.mark.parametrize("rol", ROLES)
def test_cuentas_base_solo_idcliente(seguridad, rol):
    cn, u = seguridad
    falla(cn, u[rol], "select piezas_prom from public.cuentas_base limit 1", exc=INSUF)
    falla(cn, u[rol], "select piezas_total from public.cuentas_base limit 1", exc=INSUF)
    falla(cn, u[rol], "select * from public.cuentas_base limit 1", exc=INSUF)


def test_edn_no_lee_credito_express_ni_saldos(seguridad):
    cn, u = seguridad
    assert como_uno(cn, u["edn"], "select count(*) from public.credito_express") == 0
    assert como_uno(cn, u["coord_ca"], "select count(*) from public.credito_express") == 0


@pytest.mark.parametrize("tabla,fila", [
    ("configuracion", "(clave, valor) values ('PRUEBA_SQL_CLAVE', '1')"),
    ("regiones", "(sucursal, region, plaza) values ('PRUEBA_SQL_SUCX', 'X', 'X')"),
    ("dias_inhabiles", "(fecha, motivo) values ('2030-01-02', 'PRUEBA')"),
    ("metas_fuente", "(anio, mes, fuente, piezas) values (2030, 1, 'F1', 1)"),
    ("metas_detalle", "(anio, mes, tipo, clave, piezas) values (2030, 1, 'edn', 'PRUEBA', 1)"),
])
def test_solo_admin_escribe_tablas_editables(seguridad, tabla, fila):
    cn, u = seguridad
    for r in NO_ADMIN:
        falla(cn, u[r], f"insert into public.{tabla} {fila}", exc=INSUF)
    falla(cn, u["inactivo"], f"insert into public.{tabla} {fila}", exc=INSUF)
    assert como_filas(cn, u["admin"], f"insert into public.{tabla} {fila}") == 1


@pytest.mark.parametrize("rol", NO_ADMIN)
def test_no_admin_no_actualiza_ni_borra(seguridad, rol):
    cn, u = seguridad
    uid = u[rol]
    assert como_filas(cn, uid, "update public.configuracion set valor = '0.5' where clave = 'margen_objetivo'") == 0
    assert como_filas(cn, uid, "delete from public.dias_inhabiles where fecha = '2026-12-25'") == 0
    assert como_filas(cn, uid, "update public.metas_fuente set piezas = 1") == 0
    assert como_filas(cn, uid, "delete from public.regiones where sucursal = %s", (SUC1,)) == 0
    assert uno(cn, "select valor from public.configuracion where clave = 'margen_objetivo'") == "0.11"


def test_admin_actualiza_configuracion(seguridad):
    cn, u = seguridad
    assert como_filas(cn, u["admin"], "update public.configuracion set valor = '0.12' where clave = 'margen_objetivo'") == 1


@pytest.mark.parametrize("rol", ROLES)
def test_nadie_escribe_directo_tablas_de_carga(seguridad, rol):
    """credito_express, cuentas_base, bases_mensuales y entregas solo se escriben por carga o funciones."""
    cn, u = seguridad
    uid = u[rol]
    falla(cn, uid, "insert into public.credito_express (idcliente, fecha_lista) values ('PRUEBA_SQL_X', '2026-11-28')",
          exc=INSUF)
    falla(cn, uid, "insert into public.cuentas_base (idcliente) values ('PRUEBA_SQL_X')", exc=INSUF)
    falla(cn, uid, "insert into public.bases_mensuales (clave, piezas, meses) values ('PRUEBA', 1, 1)", exc=INSUF)
    falla(cn, uid, "delete from public.cuentas_base", exc=INSUF)
    falla(cn, uid, "update public.credito_express set saldo = 0", exc=INSUF)


def test_mezcla_familia(tx):
    cn = tx
    assert uno(cn, "select public.mezcla_familia('HANKOOK')") == "HANKOOK"
    assert uno(cn, "select public.mezcla_familia('Hankook Smartflex')") == "HANKOOK"
    assert uno(cn, "select public.mezcla_familia('GOODYEAR')") == "GOODYEAR"
    assert uno(cn, "select public.mezcla_familia('PRUEBA_MARCA')") == "ECONOMICA"
    assert uno(cn, "select public.mezcla_familia(null)") == "ECONOMICA"


# ================================================================ 8. cargador (Python puro, sin base)
COLS_VENTAS = ["Segmento", "Subsegmento", "Agrupador", "IdCliente", "Cliente", "LineaNegocio", "Familia", "Producto",
               "Sucursal", "Ejecutivo", "Fecha", "Anio", "Mes", "Venta", "Utilidad Bruta", "Unidades", "Margen"]


def _filas_ventas():
    base = dict(Segmento="TYCMORS", Subsegmento=GRANDES, Agrupador="PRUEBA_AGR", Cliente="PRUEBA_CLIENTE",
                LineaNegocio="LlantaCamion", Familia="HANKOOK", Producto="PRUEBA_PROD", Sucursal="PRUEBA_SUC",
                Ejecutivo="PRUEBA_EJE", Anio=2026, Mes=12, Margen="15%")
    return [
        {**base, "IdCliente": 900001, "Fecha": dt.datetime(2026, 12, 1), "Venta": "$3,754.50",
         "Utilidad Bruta": "$563.18", "Unidades": 2},
        {**base, "IdCliente": 900002, "Fecha": dt.datetime(2026, 12, 2), "Venta": "($1,200.00)",
         "Utilidad Bruta": "($180.00)", "Unidades": "(1)"},
        {**base, "IdCliente": 900003, "Fecha": "16/12/2026", "Venta": 1500.25, "Utilidad Bruta": 200,
         "Unidades": 3},
        {**base, "IdCliente": None, "Fecha": dt.datetime(2026, 12, 3), "Venta": "$1", "Utilidad Bruta": "$1",
         "Unidades": 1},
        {"Segmento": "Total", "Venta": "$4,054.75", "Utilidad Bruta": "$583.18", "Unidades": 4},
        {"Segmento": "Filtros aplicados: Fecha es posterior o igual a 01/12/2026 y LineaNegocio es LlantaCamion"},
    ]


def _verificar_ventas(filas, descartadas):
    assert descartadas == 3
    assert [f["idcliente"] for f in filas] == ["900001", "900002", "900003"]
    a, b, c = filas
    assert a["fecha"] == "2026-12-01" and a["venta"] == 3754.5 and a["utilidad_bruta"] == 563.18 and a["unidades"] == 2
    assert b["venta"] == -1200.0 and b["utilidad_bruta"] == -180.0 and b["unidades"] == -1
    assert c["fecha"] == "2026-12-16" and c["venta"] == 1500.25
    assert a["linea_negocio"] == "LlantaCamion" and a["familia"] == "HANKOOK" and a["sucursal"] == "PRUEBA_SUC"
    assert a["anio"] == 2026 and a["mes"] == 12 and a["subsegmento"] == GRANDES


def test_leer_ventas_excel_del_erp(tmp_path):
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(COLS_VENTAS)
    for f in _filas_ventas():
        ws.append([f.get(c) for c in COLS_VENTAS])
    ruta = tmp_path / "VENTAS_PRUEBA_122026.xlsx"
    wb.save(ruta)
    assert len(COLS_VENTAS) == 17
    _verificar_ventas(*cd.leer_ventas(ruta))


def test_leer_ventas_csv(tmp_path):
    import csv

    ruta = tmp_path / "VENTAS_PRUEBA.csv"
    with open(ruta, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(COLS_VENTAS)
        for f in _filas_ventas():
            fila = []
            for c in COLS_VENTAS:
                v = f.get(c)
                fila.append(v.strftime("%Y-%m-%d") if isinstance(v, dt.datetime) else ("" if v is None else v))
            w.writerow(fila)
    _verificar_ventas(*cd.leer_ventas(ruta))


def test_fila_ventas_descarta_total_y_filtros():
    assert cd.fila_ventas({"segmento": "Total general", "idcliente": "1", "fecha": "2026-12-01"}) is None
    assert cd.fila_ventas({"segmento": "FILTROS APLICADOS: x", "idcliente": "1", "fecha": "2026-12-01"}) is None
    assert cd.fila_ventas({"segmento": "TYCMORS", "idcliente": None, "fecha": "2026-12-01"}) is None
    x = cd.fila_ventas({"segmento": "TYCMORS", "idcliente": "12345.0", "fecha": "2026-12-01", "venta": "$1,000"})
    assert x["idcliente"] == "12345" and x["venta"] == 1000


def test_numero_montos_del_erp():
    assert cd.numero("$3754") == 3754
    assert cd.numero("($4)") == -4
    assert cd.numero("1,234.5") == 1234.5
    assert cd.numero("-$12.50") == -12.5
    assert cd.numero("") is None


def test_fecha_de_nombre():
    assert cd.fecha_de_nombre("CRedito_Express_28112026.xlsx") == "2026-11-28"
    assert cd.fecha_de_nombre("Credito_Express_05012027") == "2027-01-05"
    assert cd.fecha_de_nombre("Credito_Express.xlsx") is None


def test_leer_credito_express(tmp_path):
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["PRUEBA Lista de Cartera · Crédito Express"])
    ws.append(["Fecha de corte 28/11/2026"])
    ws.append(["No.", "Cliente", "TipoCliente", "Plazo", "LimiteCredito", "Saldo", "Vencido"])
    ws.append([800001, "PRUEBA_CLIENTE_1", "PRUEBA_TIPO", "30 días", "$50,000.00", "$12,345.60", "$0.00"])
    ws.append(["800002", "PRUEBA_CLIENTE_2", "PRUEBA_TIPO", "15 días", 20000, 1500.5, "($10.00)"])
    ws.append([800001, "PRUEBA_DUPLICADO", "PRUEBA_TIPO", "30 días", 1, 1, 1])
    ws.append([None, "Total", None, None, "$70,000.00", "$13,846.10", "$0.00"])
    ws.append(["Total general", None, None, None, 70000, 13846.1, 0])
    ruta = tmp_path / "CRedito_Express_28112026.xlsx"
    wb.save(ruta)
    filas = cd.leer_credito_express(ruta)
    assert [f["idcliente"] for f in filas] == ["800001", "800002"]
    a, b = filas
    assert all(f["fecha_lista"] == "2026-11-28" and f["archivo"] == ruta.name for f in filas)
    assert a["limite"] == 50000 and a["saldo"] == 12345.6 and a["vencido"] == 0
    assert a["tipo"] == "PRUEBA_TIPO" and a["plazo"] == "30 días" and a["cliente"] == "PRUEBA_CLIENTE_1"
    assert b["limite"] == 20000 and b["saldo"] == 1500.5 and b["vencido"] == -10


def test_leer_credito_express_sin_fecha_en_nombre(tmp_path):
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["t"]); ws.append(["t"]); ws.append(["No.", "Cliente"]); ws.append([1, "PRUEBA"])  # noqa: E702
    ruta = tmp_path / "Credito_Express.xlsx"
    wb.save(ruta)
    with pytest.raises(SystemExit):
        cd.leer_credito_express(ruta)


def test_leer_regiones(tmp_path):
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Región", "Zona", "Plaza", "Sucursal"])
    ws.append(["oriente", "PRUEBA_ZONA_A", "PRUEBA_PLAZA_A", "PRUEBA_SUC_A"])
    ws.append(["Guadalajara ", "PRUEBA_ZONA_B", None, "PRUEBA_SUC_B"])
    ws.append(["norte", "PRUEBA_ZONA_C", "PRUEBA_PLAZA_C", "PRUEBA_SUC_A"])  # duplicada: se ignora
    ws.append(["norte", "PRUEBA_ZONA_C", "PRUEBA_PLAZA_C", None])            # sin sucursal: se ignora
    ruta = tmp_path / "REGIONES_PRUEBA.xlsx"
    wb.save(ruta)
    filas = cd.leer_regiones(ruta)
    assert filas == [
        {"sucursal": "PRUEBA_SUC_A", "region": "ORIENTE", "zona": "PRUEBA_ZONA_A", "plaza": "PRUEBA_PLAZA_A"},
        {"sucursal": "PRUEBA_SUC_B", "region": "GUADALAJARA", "zona": "PRUEBA_ZONA_B", "plaza": "PRUEBA_SUC_B"},
        {"sucursal": "LOPEZ MATEOS", "region": "LLYASA", "zona": "ZONA BAJIO", "plaza": "PLAZA CELAYA"},  # D-70: la agrega el cargador
    ]
