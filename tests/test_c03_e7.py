"""C03-E7 — Ajustes menores: LOPEZ MATEOS (D-70), saldo vencido ≥ $100 (D-71), puesto (D-72),
"Clientes con venta" a los mismos días hábiles (D-78).

Todo lo sintético vive dentro de `tx` (siempre se revierte) y lleva prefijo PRUEBA_SQL_. Las ventas sintéticas
caen en una zona PRUEBA_SQL_ en fechas ≤ la última venta real, así que no cambian `max(fecha)` (el periodo
por omisión del Tablero) y el EDN de prueba solo ve esas ventas.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    GRANDES, INSUF, LLAVES_SENSIBLES, SUC1, Z1, Z2, como, como_todos, como_uno, crear_cliente, crear_contacto,
    crear_usuario, crear_zonas, falla, llaves_recursivas, rpc_json, todos, uno, usuarios_por_rol,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


# ---------------------------------------------------------------- utilerías locales
def _tablero(cn, uid, filtros: dict | None = None):
    return rpc_json(cn, uid, "select public.tablero_resumen(%s::jsonb)", (json.dumps(filtros or {}),))


def _venta(cn, idcliente: str, fecha: str, unidades: float = 4, zona: str = Z1) -> None:
    cn.execute(
        "insert into public.ventas (fecha, anio, mes, idcliente, cliente, segmento, subsegmento, linea_negocio, "
        " familia, sucursal, venta, utilidad_bruta, unidades, zona) "
        "select d, extract(year from d)::int, extract(month from d)::int, %s, 'PRUEBA cliente', 'TYCMORS', %s, "
        " 'LlantaCamion', 'PRUEBA_FAM', %s, 1000, 100, %s, %s from (select %s::date as d) x",
        (idcliente, GRANDES, SUC1, unidades, zona, fecha))


def _marca(cn, id_crm: str) -> bool:
    return uno(cn, "select con_saldo_vencido from public.clientes where id_crm = %s", (id_crm,))


def _zona_clientes(cn) -> None:
    cn.execute("update public.clientes c set zona = s.zona from public.sucursales s "
               "where s.sucursal = c.sucursal and c.id_crm like 'PRUEBA_SQL%%'")


def _dia_habil_n(cn, anio: int, mes: int, n: int) -> dt.date:
    """Cálculo independiente (Python) del n-ésimo día hábil: sin domingos ni dias_inhabiles."""
    inicio = dt.date(anio, mes, 1)
    fin = (inicio.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    if n <= 0:
        return inicio - dt.timedelta(days=1)
    inh = {r[0] for r in todos(cn, "select fecha from public.dias_inhabiles where fecha between %s and %s", (inicio, fin))}
    d, k = inicio, 0
    while d <= fin:
        if d.isoweekday() != 7 and d not in inh:
            k += 1
            if k == n:
                return d
        d += dt.timedelta(days=1)
    return fin


@pytest.fixture()
def esc(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    u["edn2"] = crear_usuario(cn, "edn", zona=Z2, nombre="PRUEBA_SQL_edn2")
    return cn, u


# ================================================================ D-71 · saldo vencido ≥ $100
@pytest.mark.parametrize("vencido, marca", [(0, False), (1, False), (99.99, False), (100, True), (100.01, True), (5000, True)])
def test_marca_saldo_vencido_al_insertar(esc, vencido, marca):
    cn, _ = esc
    crear_cliente(cn, "PRUEBA_SQL_SV", "PRUEBA_SQL_CTASV", saldo_vencido=vencido)
    assert _marca(cn, "PRUEBA_SQL_SV") is marca


def test_umbral_en_configuracion_es_100(tx):
    assert float(uno(tx, "select valor from public.configuracion where clave = 'saldo_vencido_minimo'")) == 100


def test_marca_saldo_vencido_al_actualizar(esc):
    cn, _ = esc
    crear_cliente(cn, "PRUEBA_SQL_SV", "PRUEBA_SQL_CTASV", saldo_vencido=1)
    assert _marca(cn, "PRUEBA_SQL_SV") is False
    cn.execute("update public.clientes set saldo_vencido = 100 where id_crm = 'PRUEBA_SQL_SV'")
    assert _marca(cn, "PRUEBA_SQL_SV") is True
    cn.execute("update public.clientes set saldo_vencido = 99.99 where id_crm = 'PRUEBA_SQL_SV'")
    assert _marca(cn, "PRUEBA_SQL_SV") is False
    cn.execute("update public.clientes set saldo_vencido = null where id_crm = 'PRUEBA_SQL_SV'")
    assert _marca(cn, "PRUEBA_SQL_SV") is False


def test_marca_no_se_puede_forzar_a_mano_al_cargar(esc):
    """El cargador inserta clientes con saldo; si mandara con_saldo_vencido=true con $1, el disparador manda."""
    cn, _ = esc
    cn.execute("insert into public.clientes (id_crm, cuenta, cliente, sucursal, saldo_vencido, con_saldo_vencido) "
               "values ('PRUEBA_SQL_SV', 'PRUEBA_SQL_CTASV', 'PRUEBA_SQL SV', %s, 1, true)", (SUC1,))
    assert _marca(cn, "PRUEBA_SQL_SV") is False


def test_cambio_de_umbral_remarca_a_todos(esc):
    cn, _ = esc
    crear_cliente(cn, "PRUEBA_SQL_SV1", "PRUEBA_SQL_CTA1", saldo_vencido=1)
    crear_cliente(cn, "PRUEBA_SQL_SV50", "PRUEBA_SQL_CTA50", saldo_vencido=50)
    crear_cliente(cn, "PRUEBA_SQL_SV150", "PRUEBA_SQL_CTA150", saldo_vencido=150)
    cn.execute("update public.configuracion set valor = '50' where clave = 'saldo_vencido_minimo'")
    assert [_marca(cn, x) for x in ("PRUEBA_SQL_SV1", "PRUEBA_SQL_SV50", "PRUEBA_SQL_SV150")] == [False, True, True]
    cn.execute("update public.configuracion set valor = '200' where clave = 'saldo_vencido_minimo'")
    assert [_marca(cn, x) for x in ("PRUEBA_SQL_SV1", "PRUEBA_SQL_SV50", "PRUEBA_SQL_SV150")] == [False, False, False]
    # Toda la tabla queda consistente con el umbral nuevo (no solo los sintéticos).
    assert uno(cn, "select count(*) from public.clientes "
                   "where con_saldo_vencido is distinct from (coalesce(saldo_vencido, 0) >= 200)") == 0
    cn.execute("update public.configuracion set valor = '100' where clave = 'saldo_vencido_minimo'")
    assert [_marca(cn, x) for x in ("PRUEBA_SQL_SV1", "PRUEBA_SQL_SV50", "PRUEBA_SQL_SV150")] == [False, False, True]


def test_datos_reales_consistentes_con_umbral(tx):
    assert uno(tx, "select count(*) from public.clientes where con_saldo_vencido is distinct from "
                   "(coalesce(saldo_vencido, 0) >= coalesce(public.config_num('saldo_vencido_minimo'), 100))") == 0


def test_con_saldo_vencido_ya_no_es_generada_y_tiene_disparadores(tx):
    assert uno(tx, "select is_generated from information_schema.columns where table_schema = 'public' "
                   "and table_name = 'clientes' and column_name = 'con_saldo_vencido'") == "NEVER"
    trig = {r[0] for r in todos(tx, "select tgname from pg_trigger where not tgisinternal "
                                    "and tgname in ('clientes_saldo_vencido', 'configuracion_saldo_vencido')")}
    assert trig == {"clientes_saldo_vencido", "configuracion_saldo_vencido"}


def test_edn_lee_marca_pero_no_saldo_d25(esc):
    cn, u = esc
    crear_cliente(cn, "PRUEBA_SQL_SV", "PRUEBA_SQL_CTASV", saldo_vencido=150)
    _zona_clientes(cn)
    filas = como_todos(cn, u["edn"], "select con_saldo_vencido from public.clientes where id_crm = 'PRUEBA_SQL_SV'")
    assert filas == [(True,)]
    falla(cn, u["edn"], "select saldo_vencido from public.clientes where id_crm = 'PRUEBA_SQL_SV'", exc=INSUF)
    ficha = rpc_json(cn, u["edn"], "select public.ficha_cliente_v2('PRUEBA_SQL_SV', null)")
    assert ficha["con_saldo_vencido"] is True
    assert not (llaves_recursivas(ficha) & LLAVES_SENSIBLES)


@pytest.mark.parametrize("vencido, marca", [(1, False), (100, True)])
def test_ficha_refleja_umbral(esc, vencido, marca):
    cn, u = esc
    crear_cliente(cn, "PRUEBA_SQL_SV", "PRUEBA_SQL_CTASV", saldo_vencido=vencido)
    _zona_clientes(cn)
    for rol in ("edn", "direccion", "admin"):
        assert rpc_json(cn, u[rol], "select public.ficha_cliente_v2('PRUEBA_SQL_SV', null)")["con_saldo_vencido"] is marca, rol


def test_anon_no_lee_clientes(esc):
    cn, _ = esc
    falla(cn, None, "select con_saldo_vencido from public.clientes limit 1", exc=INSUF, rol_pg="anon")


@pytest.mark.parametrize("fn", ["public.saldo_vencido_minimo()", "public._marcar_saldo_vencido()",
                                "public._umbral_saldo_cambio()"])
def test_funciones_internas_sin_execute_para_la_app(tx, fn):
    for rol in ("anon", "authenticated"):
        assert uno(tx, "select has_function_privilege(%s, %s, 'execute')", (rol, fn)) is False, (rol, fn)


def test_edn_no_cambia_umbral(esc):
    cn, u = esc
    n = 0
    try:
        with como(cn, u["edn"]) as c:
            n = c.execute("update public.configuracion set valor = '1' where clave = 'saldo_vencido_minimo'").rowcount
    except Exception:  # noqa: BLE001  RLS/privilegios lo rechazan: también vale
        n = 0
    assert n == 0
    assert float(uno(cn, "select valor from public.configuracion where clave = 'saldo_vencido_minimo'")) == 100



# ================================================================ D-78 · fecha_dia_habil
@pytest.mark.parametrize("anio, mes, n, esperado", [
    (2026, 12, 0, "2026-11-30"),      # n ≤ 0: el día anterior al mes
    (2026, 12, -3, "2026-11-30"),
    (2026, 11, 1, "2026-11-02"),      # 1 nov 2026 es domingo
    (2026, 11, 18, "2026-11-21"),
    (2026, 12, 18, "2026-12-21"),
    (2026, 12, 21, "2026-12-24"),
    (2026, 12, 22, "2026-12-26"),     # salta el 25 (inhábil) y el domingo 27 no cuenta
    (2026, 12, 25, "2026-12-30"),     # último hábil: el 31 es inhábil
    (2026, 12, 26, "2026-12-31"),     # mayor que los días hábiles: último día del mes
    (2026, 12, 99, "2026-12-31"),
    (2027, 1, 1, "2027-01-02"),       # 1 ene inhábil
    (2027, 2, 30, "2027-02-28"),
])
def test_fecha_dia_habil_bordes(tx, anio, mes, n, esperado):
    assert str(uno(tx, "select public.fecha_dia_habil(%s, %s, %s)", (anio, mes, n))) == esperado


def test_fecha_dia_habil_coincide_con_calculo_independiente(tx):
    for anio, mes in ((2025, 12), (2026, 11), (2026, 12), (2027, 3)):
        for n in (1, 10, 18, 25, 27):
            assert uno(tx, "select public.fecha_dia_habil(%s, %s, %s)", (anio, mes, n)) == _dia_habil_n(tx, anio, mes, n), (anio, mes, n)


def test_fecha_dia_habil_respeta_inhabil_nuevo(tx):
    cn = tx
    cn.execute("insert into public.dias_inhabiles (fecha, motivo) values ('2026-11-02', 'PRUEBA_SQL') on conflict do nothing")
    assert str(uno(cn, "select public.fecha_dia_habil(2026, 11, 1)")) == "2026-11-03"
    assert str(uno(cn, "select public.fecha_dia_habil(2026, 11, 18)")) == "2026-11-23"  # 22 es domingo


def test_fecha_dia_habil_null_es_antes_del_mes(tx):
    assert str(uno(tx, "select public.fecha_dia_habil(2026, 12, null)")) == "2026-11-30"


def test_fecha_dia_habil_permisos(esc):
    cn, u = esc
    assert str(como_uno(cn, u["edn"], "select public.fecha_dia_habil(2026, 11, 18)")) == "2026-11-21"
    falla(cn, None, "select public.fecha_dia_habil(2026, 11, 18)", exc=INSUF, rol_pg="anon")


# ================================================================ D-78 · tablero_resumen con ventas sintéticas
@pytest.fixture()
def comparacion(esc):
    """Zona PRUEBA_SQL_Z1: ventas que prueban el corte por día hábil del mes anterior y del año anterior."""
    cn, u = esc
    datos_al = uno(cn, "select max(fecha) from public.ventas")
    if datos_al is None or (datos_al.year, datos_al.month) != (2026, 12) or datos_al.day >= 31:
        pytest.skip("Dev no tiene un diciembre 2026 abierto como último mes de ventas")
    n = uno(cn, "select public.dias_habiles(2026, 12, %s)", (datos_al,))
    lim_ant = _dia_habil_n(cn, 2026, 11, n)
    lim_ly = _dia_habil_n(cn, 2025, 12, n)
    p = "PRUEBA_SQL_V"
    # diciembre 2026 (mes abierto): 2 clientes
    _venta(cn, f"{p}D1", "2026-12-01"); _venta(cn, f"{p}D2", str(datos_al))
    # noviembre 2026: 2 dentro del corte (uno justo en el límite), 2 después
    _venta(cn, f"{p}N1", "2026-11-03"); _venta(cn, f"{p}N2", str(lim_ant))
    _venta(cn, f"{p}N3", str(lim_ant + dt.timedelta(days=2))); _venta(cn, f"{p}N4", "2026-11-30")
    # cliente con devolución dentro del corte y compra después: dentro del corte suma 0 -> no cuenta
    _venta(cn, f"{p}N5", "2026-11-04", unidades=2); _venta(cn, f"{p}N5", "2026-11-05", unidades=-2)
    _venta(cn, f"{p}N5", "2026-11-28", unidades=3)
    # diciembre 2025: 1 dentro, 2 después
    _venta(cn, f"{p}L1", str(lim_ly)); _venta(cn, f"{p}L2", str(lim_ly + dt.timedelta(days=1)))
    _venta(cn, f"{p}L3", "2025-12-30")
    # octubre 2026 (mes anterior de noviembre, que ya cerró): 2 clientes, uno el último día
    _venta(cn, f"{p}O1", "2026-10-02"); _venta(cn, f"{p}O2", "2026-10-31")
    # noviembre 2025 (año anterior de noviembre): 1 cliente el último día
    _venta(cn, f"{p}M1", "2025-11-29")
    assert uno(cn, "select max(fecha) from public.ventas") == datos_al  # no movimos el periodo
    return cn, u, n, lim_ant, lim_ly


def test_mes_abierto_compara_mismos_dias_habiles(comparacion):
    cn, u, n, _, _ = comparacion
    r = _tablero(cn, u["edn"], {"anio": 2026, "mes": 12})
    assert (r["anio"], r["mes"]) == (2026, 12)
    assert r["comparacion_dias"] == n == r["dia_habil"]
    t = r["total"]
    assert t["kpi"]["clientes"] == 2
    assert t["anterior"]["clientes"] == 2          # N1, N2 (N5 suma 0 dentro del corte)
    assert t["anterior"]["clientes_mes"] == 5      # mes completo: N1..N5
    assert t["anio_anterior"]["clientes"] == 1     # L1
    assert r["pilar"]["anterior"]["clientes"] == 2
    f2 = {f["fuente"]: f for f in r["pilar"]["fuentes"]}["F2"]
    # D-82: D1 y D2 no tienen crédito a un EDN, así que en dic 2026 no son de F2; nov y dic 2025 no cambian.
    assert f2["clientes"] == 0 and f2["clientes_ant"] == 2 and f2["clientes_ly"] == 1
    cn.execute("update public.configuracion set valor = '2027-01' where clave = 'f2_solo_edn_desde'")
    f2 = {f["fuente"]: f for f in _tablero(cn, u["edn"], {"anio": 2026, "mes": 12})["pilar"]["fuentes"]}["F2"]
    assert f2["clientes"] == 2 and f2["clientes_ant"] == 2 and f2["clientes_ly"] == 1


def test_mes_abierto_por_omision_es_el_mismo(comparacion):
    cn, u, n, _, _ = comparacion
    r = _tablero(cn, u["edn"])
    assert (r["anio"], r["mes"]) == (2026, 12) and r["comparacion_dias"] == n
    assert r["total"]["anterior"]["clientes"] == 2


def test_mes_cerrado_compara_mes_completo(comparacion):
    cn, u, _, _, _ = comparacion
    r = _tablero(cn, u["edn"], {"anio": 2026, "mes": 11})
    assert r["comparacion_dias"] is None
    t = r["total"]
    assert t["kpi"]["clientes"] == 5
    assert t["anterior"]["clientes"] == 2 == t["anterior"]["clientes_mes"]   # octubre completo (incluye el 31)
    assert t["anio_anterior"]["clientes"] == 1                                # 29 nov 2025 cuenta
    f2 = {f["fuente"]: f for f in r["pilar"]["fuentes"]}["F2"]
    assert f2["clientes_ant"] == 2 and f2["clientes_ly"] == 1


def test_edn_de_otra_zona_no_ve_las_ventas(comparacion):
    cn, u, _, _, _ = comparacion
    r = _tablero(cn, u["edn2"], {"anio": 2026, "mes": 12})
    assert r["total"]["kpi"]["clientes"] == 0 and r["total"]["anterior"]["clientes"] == 0


def test_tablero_sin_llaves_sensibles_para_edn(comparacion):
    cn, u, _, _, _ = comparacion
    r = _tablero(cn, u["edn"], {"anio": 2026, "mes": 12})
    assert not (llaves_recursivas(r) & LLAVES_SENSIBLES)


def test_tablero_anon_no_ejecuta(esc):
    cn, _ = esc
    falla(cn, None, "select public.tablero_resumen('{}'::jsonb)", exc=INSUF, rol_pg="anon")


# ================================================================ D-78 · control con datos reales (dic 2026 vs nov)
def _clientes_reales(cn, anio, mes, hasta: dt.date | None) -> int:
    return uno(cn, "select count(*) from (select idcliente from public.ventas where linea_negocio = 'LlantaCamion' "
                   "and anio = %s and mes = %s and (%s::date is null or fecha <= %s::date) "
                   "group by idcliente having sum(coalesce(unidades, 0)) > 0) t", (anio, mes, hasta, hasta))


def test_control_real_diciembre_contra_noviembre(esc):
    cn, u = esc
    datos_al = uno(cn, "select max(fecha) from public.ventas")
    if datos_al is None or (datos_al.year, datos_al.month) != (2026, 12) or datos_al.day >= 31:
        pytest.skip("Dev no tiene un diciembre 2026 abierto como último mes de ventas")
    r = _tablero(cn, u["direccion"], {"anio": 2026, "mes": 12})
    n = r["dia_habil"]
    if datos_al == dt.date(2026, 12, 21):
        assert n == 18
        assert _dia_habil_n(cn, 2026, 11, n) == dt.date(2026, 11, 21)
    assert r["comparacion_dias"] == n
    lim_ant, lim_ly = _dia_habil_n(cn, 2026, 11, n), _dia_habil_n(cn, 2025, 12, n)
    t = r["total"]
    assert t["anterior"]["clientes"] == _clientes_reales(cn, 2026, 11, lim_ant)
    assert t["anterior"]["clientes_mes"] == _clientes_reales(cn, 2026, 11, None)
    assert t["anterior"]["clientes"] < t["anterior"]["clientes_mes"]
    if t["anio_anterior"] is not None:
        assert t["anio_anterior"]["clientes"] == _clientes_reales(cn, 2025, 12, lim_ly)
    # Noviembre (cerrado) contra octubre completo
    r11 = _tablero(cn, u["direccion"], {"anio": 2026, "mes": 11})
    assert r11["comparacion_dias"] is None
    assert r11["total"]["anterior"]["clientes"] == _clientes_reales(cn, 2026, 10, None) == r11["total"]["anterior"]["clientes_mes"]


# ================================================================ D-70 · LOPEZ MATEOS
def test_lopez_mateos_en_sucursales_y_regiones(tx):
    assert todos(tx, "select zona, ciudad from public.sucursales where sucursal = 'LOPEZ MATEOS'") == [("BAJ", "Celaya")]
    assert todos(tx, "select region, zona, plaza from public.regiones where sucursal = 'LOPEZ MATEOS'") == \
        [("LLYASA", "ZONA BAJIO", "PLAZA CELAYA")]


def test_lopez_mateos_clientes_y_ventas_con_zona_baj(tx):
    """Tras recalcular, los clientes y ventas de LOPEZ MATEOS quedan en BAJ (si dev los tiene)."""
    malos = uno(tx, "select count(*) from public.clientes where sucursal = 'LOPEZ MATEOS' and zona is distinct from 'BAJ'")
    malos_v = uno(tx, "select count(*) from public.ventas where sucursal = 'LOPEZ MATEOS' and zona is distinct from 'BAJ'")
    assert (malos, malos_v) == (0, 0)


def test_lopez_mateos_cuenta_en_zona_baj_para_su_edn(esc):
    cn, u = esc
    edn_baj = crear_usuario(cn, "edn", zona="BAJ", nombre="PRUEBA_SQL_edn_baj")
    cn.execute("insert into public.clientes (id_crm, cuenta, cliente, sucursal, saldo_vencido) "
               "values ('PRUEBA_SQL_LM', 'PRUEBA_SQL_CTALM', 'PRUEBA_SQL LM', 'LOPEZ MATEOS', 0)")
    _zona_clientes(cn)
    assert uno(cn, "select zona from public.clientes where id_crm = 'PRUEBA_SQL_LM'") == "BAJ"
    assert rpc_json(cn, edn_baj, "select public.ficha_cliente_v2('PRUEBA_SQL_LM', null)")["nombre"] == "PRUEBA_SQL LM"


def _cd():
    import cargar_datos
    return cargar_datos


def test_leer_regiones_agrega_lopez_mateos(tmp_path):
    cd = _cd()
    arch = tmp_path / "REGIONES_PRUEBA.csv"
    arch.write_text("Sucursal,Region,Zona,Plaza\nPRUEBA_SUC_A,llyasa,PRUEBA ZONA A,PRUEBA PLAZA A\n"
                    "PRUEBA_SUC_B,Oriente,PRUEBA ZONA B,\n", encoding="utf-8")
    filas = {f["sucursal"]: f for f in cd.leer_regiones(arch)}
    assert set(filas) == {"PRUEBA_SUC_A", "PRUEBA_SUC_B", "LOPEZ MATEOS"}
    assert filas["LOPEZ MATEOS"] == {"sucursal": "LOPEZ MATEOS", "region": "LLYASA", "zona": "ZONA BAJIO", "plaza": "PLAZA CELAYA"}
    assert filas["PRUEBA_SUC_A"]["region"] == "LLYASA"
    assert filas["PRUEBA_SUC_B"]["plaza"] == "PRUEBA_SUC_B"


def test_leer_regiones_respeta_lopez_mateos_del_archivo(tmp_path):
    cd = _cd()
    arch = tmp_path / "REGIONES_PRUEBA.csv"
    arch.write_text("Sucursal,Region,Zona,Plaza\nLOPEZ MATEOS,Llyasa,PRUEBA ZONA ARCHIVO,PRUEBA PLAZA ARCHIVO\n",
                    encoding="utf-8")
    filas = cd.leer_regiones(arch)
    assert len(filas) == 1
    assert filas[0] == {"sucursal": "LOPEZ MATEOS", "region": "LLYASA", "zona": "PRUEBA ZONA ARCHIVO", "plaza": "PRUEBA PLAZA ARCHIVO"}


def test_leer_regiones_no_muta_el_complemento(tmp_path):
    cd = _cd()
    arch = tmp_path / "REGIONES_PRUEBA.csv"
    arch.write_text("Sucursal,Region,Zona,Plaza\nPRUEBA_SUC_A,LLYASA,Z,P\n", encoding="utf-8")
    cd.leer_regiones(arch)[-1]["zona"] = "PRUEBA_MUTADA"
    assert cd.REGIONES_COMPLEMENTO[0]["zona"] == "ZONA BAJIO"


# ================================================================ D-72 · puesto
@pytest.fixture()
def con_contacto(esc):
    cn, u = esc
    crear_cliente(cn, "PRUEBA_SQL_CP", "PRUEBA_SQL_CTACP", saldo_vencido=0)
    _zona_clientes(cn)
    crear_contacto(cn, "PRUEBA_SQL_CTACP", "PRUEBA_SQL Laura Contacto", "PRUEBA_SQL_1")  # puesto PRUEBA_PUESTO
    return cn, u


def test_puesto_en_ficha(con_contacto):
    cn, u = con_contacto
    for rol in ("edn", "direccion", "negociacion"):
        try:
            ficha = rpc_json(cn, u[rol], "select public.ficha_cliente_v2('PRUEBA_SQL_CP', null)")
        except Exception:  # noqa: BLE001
            if rol == "negociacion":
                continue
            raise
        cont = {c["nombre"]: c for c in ficha["contactos"]}
        assert cont["PRUEBA_SQL Laura Contacto"]["puesto"] == "PRUEBA_PUESTO", rol


def test_puesto_en_contexto_interaccion(con_contacto):
    cn, u = con_contacto
    ctx = rpc_json(cn, u["edn"], "select public.contexto_interaccion('PRUEBA_SQL_CP', null)")
    cont = {c["nombre"]: c for c in ctx["contactos"]}
    assert cont["PRUEBA_SQL Laura Contacto"]["puesto"] == "PRUEBA_PUESTO"
    assert cont["PRUEBA_SQL Laura Contacto"]["origen"] == "crm"


def test_puesto_cargado_de_contactos_reales(tx):
    """La columna Puesto de CONTACTOS.xlsx llegó: hay contactos con puesto (solo conteo, sin datos)."""
    total = uno(tx, "select count(*) from public.contactos_crm where sisflota_folio not like 'PRUEBA%%'")
    if not total:
        pytest.skip("Sin contactos reales en dev")
    assert uno(tx, "select count(*) from public.contactos_crm where nullif(trim(puesto), '') is not null "
                   "and sisflota_folio not like 'PRUEBA%%'") > 0
