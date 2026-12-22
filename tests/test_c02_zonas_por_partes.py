"""0019 · recalcular_zonas por partes: recalcular_zonas_sin_ventas() + recalcular_zonas_mes(anio, mes).

Datos sintéticos PRUEBA_SQL_ en 2031 (ningún mes real), dentro de la transacción `tx` (se revierte).
La equivalencia con la versión de 0006 sobre los datos reales se midió en dev con huella md5 de (id, zona) de las
417,596 ventas: idéntica (docs/reportes/C-02.md).
"""
from __future__ import annotations

import pytest

from utilerias_sql import (INSUF, RAISE, SUC1, Z1, Z2, como, crear_cliente, crear_usuario, crear_venta_en, crear_zonas,
                           falla, uno)

ANIO = 2031


def _zonas_de(cn, cuenta: str, mes: int) -> list:
    return [r[0] for r in cn.execute(
        "select zona from public.ventas where idcliente = %s and anio = %s and mes = %s order by fecha",
        (cuenta, ANIO, mes)).fetchall()]


@pytest.fixture()
def esc(tx):
    cn = tx
    crear_zonas(cn)
    crear_cliente(cn, "PRUEBA_SQL_ZP1", "PRUEBA_SQL_ZPC1", sucursal=SUC1)
    for mes in (3, 4):
        crear_venta_en(cn, "PRUEBA_SQL_ZPC1", ANIO, mes, 5)
        crear_venta_en(cn, "PRUEBA_SQL_ZPC1", ANIO, mes, 6)
    crear_venta_en(cn, "PRUEBA_SQL_SIN_CLIENTE", ANIO, 3, 7)
    cn.execute("select public.recalcular_zonas_sin_ventas()")
    # Caso de producción: ventas sin zona, salvo una que trae una zona que ya no le toca.
    cn.execute("update public.ventas set zona = null where anio = %s and idcliente like 'PRUEBA_SQL_%%'", (ANIO,))
    cn.execute("update public.ventas set zona = %s where idcliente = 'PRUEBA_SQL_SIN_CLIENTE' and anio = %s", (Z2, ANIO))
    return cn


def test_sin_ventas_pone_zona_a_clientes_y_no_toca_ventas(esc):
    cn = esc
    assert uno(cn, "select zona from public.clientes where id_crm = 'PRUEBA_SQL_ZP1'") == Z1
    cn.execute("update public.ventas set zona = %s where idcliente = 'PRUEBA_SQL_ZPC1' and anio = %s", (Z2, ANIO))
    cn.execute("select public.recalcular_zonas_sin_ventas()")
    assert set(_zonas_de(cn, "PRUEBA_SQL_ZPC1", 3) + _zonas_de(cn, "PRUEBA_SQL_ZPC1", 4)) == {Z2}


def test_mes_solo_actualiza_ese_mes(esc):
    cn = esc
    n = uno(cn, "select public.recalcular_zonas_mes(%s, 3)", (ANIO,))
    assert n == 3  # 2 ventas toman la zona del cliente + 1 sin cliente pierde la zona que traía
    assert _zonas_de(cn, "PRUEBA_SQL_ZPC1", 3) == [Z1, Z1]
    assert _zonas_de(cn, "PRUEBA_SQL_SIN_CLIENTE", 3) == [None]
    assert _zonas_de(cn, "PRUEBA_SQL_ZPC1", 4) == [None, None]  # abril no se toca


def test_mes_es_idempotente(esc):
    cn = esc
    uno(cn, "select public.recalcular_zonas_mes(%s, 3)", (ANIO,))
    assert uno(cn, "select public.recalcular_zonas_mes(%s, 3)", (ANIO,)) == 0


def test_recalcular_zonas_completa_sigue_igual(esc):
    """La de siempre (crear_usuarios.py, pruebas) llama a las dos partes: clientes primero, luego cada mes."""
    cn = esc
    cn.execute("update public.clientes set zona = null where id_crm = 'PRUEBA_SQL_ZP1'")
    cn.execute("select public.recalcular_zonas()")
    assert uno(cn, "select zona from public.clientes where id_crm = 'PRUEBA_SQL_ZP1'") == Z1
    assert _zonas_de(cn, "PRUEBA_SQL_ZPC1", 3) + _zonas_de(cn, "PRUEBA_SQL_ZPC1", 4) == [Z1] * 4
    assert _zonas_de(cn, "PRUEBA_SQL_SIN_CLIENTE", 3) == [None]


@pytest.mark.parametrize("mes", [0, 13, None])
def test_mes_no_valido(esc, mes):
    with pytest.raises(RAISE, match="mes no válido"):
        with esc.transaction():
            esc.execute("select public.recalcular_zonas_mes(%s, %s)", (ANIO, mes))


@pytest.mark.parametrize("llamada", ["select public.recalcular_zonas_sin_ventas()",
                                     f"select public.recalcular_zonas_mes({ANIO}, 3)"])
def test_solo_admin_o_servicio(esc, llamada):
    cn = esc
    for rol in ("direccion", "comercial", "puente", "edn", "coord_ca"):
        uid = crear_usuario(cn, rol, zona=Z1 if rol == "edn" else None)
        falla(cn, uid, llamada, exc=RAISE, match="solo el administrador")
    with como(cn, crear_usuario(cn, "admin")):
        cn.execute(llamada)
    falla(cn, None, llamada, exc=INSUF, rol_pg="anon")


# ---------------------------------------------------------------- script: meses a recorrer (sin base)
class _RestFalso:
    def __init__(self, filas):
        self.filas = filas  # [(anio, mes)]

    def _r(self, metodo, ruta):
        class R:
            def __init__(s, j): s._j = j
            def json(s): return s._j
        orden = sorted(self.filas, reverse="anio.desc" in ruta)
        return R([{"anio": orden[0][0], "mes": orden[0][1]}] if orden else [])


def test_meses_de_ventas_cruza_el_anio_y_tabla_vacia():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from cargar_datos import _meses_de_ventas
    assert _meses_de_ventas(_RestFalso([])) == []
    meses = _meses_de_ventas(_RestFalso([(2026, 12), (2025, 11), (2026, 1)]))
    assert meses[0] == (2025, 11) and meses[-1] == (2026, 12) and len(meses) == 14
    assert (2025, 12) in meses and (2026, 1) in meses
