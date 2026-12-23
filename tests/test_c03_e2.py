"""C03-E2 — Cuentas nuevas y recuperables, filtro de parque, F2/F3 y crédito al EDN por Abreviacion (D-62 a D-67).

Lo sintético vive dentro de `tx` (siempre se revierte) y lleva prefijo PRUEBA_SQL_. Las ventas sintéticas caen en
2030-2031, meses sin datos reales, así que el cálculo de junio 2031 solo ve los clientes de prueba. El control con
datos reales (diciembre 2026) solo compara conteos y piezas: nunca imprime nombres de clientes.
"""
from __future__ import annotations

import json
import re
import time

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    GRANDES, INSUF, MACRO, MEDIANOS, MIGRACIONES, PEQUENOS, SUC1, SUC2, Z1, Z2, crear_usuario, crear_zonas, falla,
    rpc_json, todos, uno, usuarios_por_rol,
)

A, M = 2031, 6                     # mes sintético
CMR = "CUENTAS MEDIANAS O REGIONALES"
SUC_ORI = "PRUEBA_SQL_SUC_ORI"     # región ORIENTE -> F3
P = "PRUEBA_SQL_CN_"
COLS = ["anio", "mes", "idcliente", "tipo", "fuente", "sucursal", "zona", "subsegmento", "piezas", "primera_compra",
        "ultima_previa", "parque", "id_crm", "cliente", "abreviacion", "edn_id", "interaccion_fecha", "cuenta",
        "motivo", "motivo_edn"]


# ---------------------------------------------------------------- utilerías locales
def _venta(cn, idcliente, fecha, unidades=10, subsegmento=GRANDES, segmento="TYCMORS", sucursal=SUC1,
           linea="LlantaCamion"):
    cn.execute(
        "insert into public.ventas (fecha, anio, mes, idcliente, cliente, segmento, subsegmento, linea_negocio, "
        " familia, sucursal, venta, utilidad_bruta, unidades) "
        "select d, extract(year from d)::int, extract(month from d)::int, %s, 'PRUEBA cliente', %s, %s, %s, "
        " 'PRUEBA_FAM', %s, 1000, 100, %s from (select %s::date as d) x",
        (idcliente, segmento, subsegmento, linea, sucursal, unidades, fecha))


def _ficha(cn, idcliente, abrev=None, parque=50, sufijo="", subsegmento=GRANDES, sucursal=SUC1, zona=Z1):
    """Cliente del CRM (cuenta = idcliente del ERP) y su cuenta operativa. Regresa el id de la cuenta."""
    id_crm = f"{idcliente}_CRM{sufijo}"
    cn.execute("insert into public.clientes (id_crm, cuenta, cliente, segmento, subsegmento, sucursal, parque_vehicular, "
               " abreviacion, saldo_vencido, zona) values (%s, %s, %s, 'TYCMORS', %s, %s, %s, %s, 0, %s)",
               (id_crm, idcliente, f"{id_crm} EMPRESA", subsegmento, sucursal, parque, abrev, zona))
    return uno(cn, "insert into public.cuentas (id_crm, nombre, subsegmento, zona) values (%s, %s, %s, %s) returning id",
               (id_crm, f"{id_crm} EMPRESA", subsegmento, zona))


def _inter(cn, cuenta_id, usuario_id, fecha):
    cn.execute("insert into public.interacciones (cuenta_id, usuario_id, fecha, tipo, resultado) "
               "values (%s, %s, %s::date, 'presencial', 'sin_contacto')", (cuenta_id, usuario_id, fecha))


def _mes(cn, anio=A, mes=M) -> dict:
    filas = todos(cn, "select * from public._cuentas_nuevas_mes(%s, %s)", (anio, mes))
    return {f[2]: dict(zip(COLS, f)) for f in filas}


def _sinteticos(d: dict) -> dict:
    return {k: v for k, v in d.items() if k.startswith(P)}


def _posterior(cn, valor: str) -> None:
    cn.execute("update public.configuracion set valor = %s where clave = 'credito_edn_interaccion_posterior'", (valor,))


# ---------------------------------------------------------------- escenario de junio 2031
@pytest.fixture()
def esc(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)                     # u["edn"] queda en Z1
    edn_a = crear_usuario(cn, "edn", zona=Z1, nombre="PRUEBA_SQL_EDN_A")
    edn_b = crear_usuario(cn, "edn", zona=Z2, nombre="PRUEBA_SQL_EDN_B")
    edn_i = crear_usuario(cn, "edn", zona=Z1, nombre="PRUEBA_SQL_EDN_I", activo=False)
    u.update(a=edn_a, b=edn_b, i=edn_i)
    cn.execute("insert into public.regiones (sucursal, region, zona, plaza) values "
               "(%s, 'LLYASA', 'PRUEBA', 'PRUEBA_PLAZA1'), (%s, 'LLYASA', 'PRUEBA', 'PRUEBA_PLAZA2'), "
               "(%s, 'ORIENTE', 'PRUEBA', 'PRUEBA_PLAZA_ORI') on conflict (sucursal) do update set region = excluded.region",
               (SUC1, SUC2, SUC_ORI))
    cn.execute("insert into public.edn_abreviacion (abreviacion, perfil_id) values ('PRUEBA_A', %s), ('PRUEBA_I', %s)",
               (edn_a, edn_i))
    _posterior(cn, "2026-12")                    # el valor de la migración: no aplica a 2031-06

    # nueva, interacción el mismo día de la compra
    c = _ficha(cn, P + "NUEVA", "PRUEBA_A"); _venta(cn, P + "NUEVA", "2031-06-10", 10); _inter(cn, c, edn_a, "2031-06-10")
    # recuperable: última compra hace 13 meses (de otro segmento: vale cualquiera)
    c = _ficha(cn, P + "REC13", "prueba_a ")     # la Abreviacion se normaliza (mayúsculas, espacios)
    _venta(cn, P + "REC13", "2030-05-20", 4, segmento="OTRO SEGMENTO", subsegmento=PEQUENOS)
    _venta(cn, P + "REC13", "2031-06-05", 8, subsegmento=MACRO); _inter(cn, c, edn_a, "2031-05-01")
    # 12 meses: no cuenta
    c = _ficha(cn, P + "REC12", "PRUEBA_A")
    _venta(cn, P + "REC12", "2030-06-28", 4); _venta(cn, P + "REC12", "2031-06-03", 6); _inter(cn, c, edn_a, "2031-06-01")
    # compra previa con neto 0 y otra línea: no son compra previa -> nueva; Abreviacion vacía
    _ficha(cn, P + "PREVNEG", "")
    _venta(cn, P + "PREVNEG", "2030-01-10", 3); _venta(cn, P + "PREVNEG", "2030-01-20", -3)
    _venta(cn, P + "PREVNEG", "2031-01-15", 9, linea="LlantaAuto")
    _venta(cn, P + "PREVNEG", "2031-06-11", 5)
    # filtro de parque (CUENTAS MEDIANAS O REGIONALES)
    for nombre, parque in (("CMR20", 20), ("CMR21", 21), ("CMRNULL", None), ("CMR0", 0)):
        _ficha(cn, P + nombre, None, parque=parque, subsegmento=CMR)
        _venta(cn, P + nombre, "2031-06-12", 3, subsegmento=CMR)
    _ficha(cn, P + "CMRDOS", None, parque=5, subsegmento=CMR)                # dos fichas: manda el máximo
    _ficha(cn, P + "CMRDOS", None, parque=25, subsegmento=CMR, sufijo="2")
    _venta(cn, P + "CMRDOS", "2031-06-12", 3, subsegmento=CMR)
    _ficha(cn, P + "CMRMIX", None, parque=None, subsegmento=CMR)            # piezas de otro subsegmento: cuenta
    _venta(cn, P + "CMRMIX", "2031-06-12", 5, subsegmento=CMR); _venta(cn, P + "CMRMIX", "2031-06-13", 2, subsegmento=MEDIANOS)
    # no aparecen: base, neto <= 0, subsegmento fuera de la meta, segmento distinto
    cn.execute("insert into public.cuentas_base (idcliente, segmento) values (%s, 'TYCMORS')", (P + "BASE",))
    _ficha(cn, P + "BASE", "PRUEBA_A"); _venta(cn, P + "BASE", "2031-06-02", 7)
    _venta(cn, P + "NETO0", "2031-06-02", 5); _venta(cn, P + "NETO0", "2031-06-09", -5)
    _venta(cn, P + "NETONEG", "2031-06-02", 3); _venta(cn, P + "NETONEG", "2031-06-09", -5)
    _venta(cn, P + "NOMETA", "2031-06-02", 4, subsegmento=PEQUENOS)
    _venta(cn, P + "NOTYC", "2031-06-02", 4, segmento="OTRO SEGMENTO")
    # F3 por región ORIENTE (la primera compra decide la fuente)
    c = _ficha(cn, P + "ORI", "PRUEBA_A", sucursal=SUC_ORI)
    _venta(cn, P + "ORI", "2031-06-04", 6, sucursal=SUC_ORI); _venta(cn, P + "ORI", "2031-06-20", 1, sucursal=SUC1)
    _inter(cn, c, edn_a, "2031-06-04")
    # Abreviacion sin EDN y EDN inactivo
    c = _ficha(cn, P + "SINEDN", "PRUEBA_ZZ"); _venta(cn, P + "SINEDN", "2031-06-10", 2); _inter(cn, c, edn_a, "2031-06-01")
    c = _ficha(cn, P + "INACT", "PRUEBA_I"); _venta(cn, P + "INACT", "2031-06-10", 2); _inter(cn, c, edn_i, "2031-06-01")
    # interacción posterior dentro del mes / del mes siguiente / de otro EDN
    c = _ficha(cn, P + "POST", "PRUEBA_A"); _venta(cn, P + "POST", "2031-06-10", 3); _inter(cn, c, edn_a, "2031-06-20")
    c = _ficha(cn, P + "SIG", "PRUEBA_A"); _venta(cn, P + "SIG", "2031-06-10", 3); _inter(cn, c, edn_a, "2031-07-02")
    c = _ficha(cn, P + "OTROEDN", "PRUEBA_A"); _venta(cn, P + "OTROEDN", "2031-06-10", 3); _inter(cn, c, edn_b, "2031-06-01")
    # venta en la zona del EDN B, Abreviacion del EDN A: se le acredita a A (no por zona)
    c = _ficha(cn, P + "ZONA", "PRUEBA_A", sucursal=SUC2, zona=Z2)
    _venta(cn, P + "ZONA", "2031-06-15", 11, sucursal=SUC2); _inter(cn, c, edn_a, "2031-06-14")
    # nueva en marzo (acreditada a A); en junio vuelve a comprar y ya no es cuenta nueva
    c = _ficha(cn, P + "PREVMES", "PRUEBA_A")
    _venta(cn, P + "PREVMES", "2031-03-10", 5); _venta(cn, P + "PREVMES", "2031-06-16", 13); _inter(cn, c, edn_a, "2031-03-01")
    return cn, u


EN_F2_CUENTA = {"NUEVA", "REC13", "PREVNEG", "CMR21", "CMRDOS", "CMRMIX", "SINEDN", "INACT", "POST", "SIG", "OTROEDN", "ZONA"}
EN_F2_CREDITO = {"NUEVA", "REC13", "ZONA"}                  # D-82: las únicas de F2 con crédito a un EDN
EN_F2_NO = {"REC12", "CMR20", "CMRNULL", "CMR0", "PREVMES"}
PIEZAS_A = {"NUEVA": 10, "REC13": 8, "ORI": 7, "ZONA": 11}   # piezas de junio de las cuentas acreditadas a A


# ================================================================ quiénes aparecen
def test_aparecen_solo_los_candidatos(esc):
    cn, _ = esc
    d = _sinteticos(_mes(cn))
    assert set(d) == {P + x for x in EN_F2_CUENTA | EN_F2_NO | {"ORI"}}
    for x in ("BASE", "NETO0", "NETONEG", "NOMETA", "NOTYC"):
        assert P + x not in d, x


def test_no_hay_ruido_real_en_el_mes_sintetico(esc):
    cn, _ = esc
    assert set(_mes(cn)) == set(_sinteticos(_mes(cn)))


# ================================================================ nueva / recuperable (D-63)
def test_nueva_sin_compra_previa(esc):
    cn, _ = esc
    r = _mes(cn)[P + "NUEVA"]
    assert (r["tipo"], r["cuenta"], r["ultima_previa"], r["motivo"], r["fuente"]) == ("nueva", True, None, None, "F2")
    assert str(r["primera_compra"]) == "2031-06-10" and r["piezas"] == 10


def test_recuperable_13_meses_de_cualquier_segmento(esc):
    cn, _ = esc
    r = _mes(cn)[P + "REC13"]
    assert (r["tipo"], r["cuenta"], str(r["ultima_previa"])) == ("recuperable", True, "2030-05-01")
    assert r["subsegmento"] == MACRO


def test_12_meses_no_cuenta(esc):
    cn, _ = esc
    r = _mes(cn)[P + "REC12"]
    assert (r["tipo"], r["cuenta"], str(r["ultima_previa"])) == ("no_cuenta", False, "2030-06-01")
    assert r["motivo"] == "Compró Llanta Camión en los últimos 12 meses"
    assert r["edn_id"] is None and r["motivo_edn"] is None    # aunque tenga interacción, no se acredita


def test_compra_previa_neta_cero_u_otra_linea_no_cuentan(esc):
    cn, _ = esc
    r = _mes(cn)[P + "PREVNEG"]
    assert (r["tipo"], r["cuenta"], r["ultima_previa"]) == ("nueva", True, None)


def test_cuenta_nueva_una_sola_vez(esc):
    cn, u = esc
    marzo = _mes(cn, A, 3)[P + "PREVMES"]
    assert (marzo["tipo"], marzo["cuenta"], marzo["edn_id"]) == ("nueva", True, u["a"])
    junio = _mes(cn)[P + "PREVMES"]
    assert (junio["tipo"], junio["cuenta"], str(junio["ultima_previa"])) == ("no_cuenta", False, "2031-03-01")


def test_meses_recuperable_configurable(esc):
    cn, _ = esc
    cn.execute("update public.configuracion set valor = '12' where clave = 'meses_recuperable'")
    r = _mes(cn)[P + "REC12"]
    assert (r["tipo"], r["cuenta"]) == ("recuperable", True)


# ================================================================ filtro de parque (D-64)
def test_parque_20_no_cuenta(esc):
    cn, _ = esc
    r = _mes(cn)[P + "CMR20"]
    assert (r["tipo"], r["cuenta"], r["parque"]) == ("nueva", False, 20)
    assert r["motivo"] == "Parque vehicular de 20 o menos (20)"
    assert r["edn_id"] is None and r["motivo_edn"] is None


def test_parque_21_cuenta(esc):
    cn, _ = esc
    r = _mes(cn)[P + "CMR21"]
    assert (r["cuenta"], r["motivo"], r["parque"]) == (True, None, 21)


@pytest.mark.parametrize("cliente", ["CMRNULL", "CMR0"])
def test_parque_sin_dato_no_cuenta(esc, cliente):
    cn, _ = esc
    r = _mes(cn)[P + cliente]
    assert r["cuenta"] is False
    assert r["motivo"] == "Cuenta mediana sin dato de parque vehicular"


def test_parque_es_el_maximo_de_las_fichas(esc):
    cn, _ = esc
    r = _mes(cn)[P + "CMRDOS"]
    assert (r["parque"], r["cuenta"]) == (25, True)


def test_cmr_con_piezas_de_otro_subsegmento_cuenta(esc):
    cn, _ = esc
    r = _mes(cn)[P + "CMRMIX"]
    assert (r["cuenta"], r["motivo"], r["piezas"]) == (True, None, 7)


def test_parque_minimo_configurable(esc):
    cn, _ = esc
    cn.execute("update public.configuracion set valor = '19' where clave = 'parque_minimo_cuentas_medianas'")
    assert _mes(cn)[P + "CMR20"]["cuenta"] is True


def test_parque_editado_cambia_el_resultado(esc):
    cn, _ = esc
    cn.execute("update public.clientes set parque_vehicular = 21 where cuenta = %s", (P + "CMR20",))
    assert _mes(cn)[P + "CMR20"]["cuenta"] is True


# ================================================================ F2 / F3 (D-65)
def test_f3_por_region_oriente(esc):
    cn, u = esc
    r = _mes(cn)[P + "ORI"]
    assert (r["fuente"], r["tipo"], r["cuenta"], r["sucursal"]) == ("F3", "nueva", True, SUC_ORI)
    assert r["piezas"] == 6 and r["edn_id"] == u["a"]     # piezas de la misma fuente que la primera compra


def test_guadalajara_tambien_es_f3(esc):
    cn, _ = esc
    cn.execute("update public.regiones set region = 'GUADALAJARA' where sucursal = %s", (SUC_ORI,))
    assert _mes(cn)[P + "ORI"]["fuente"] == "F3"


# ================================================================ crédito al EDN (D-66)
def test_interaccion_mismo_dia_acredita(esc):
    cn, u = esc
    r = _mes(cn)[P + "NUEVA"]
    assert r["edn_id"] == u["a"] and str(r["interaccion_fecha"]) == "2031-06-10" and r["motivo_edn"] is None


def test_interaccion_anterior_acredita(esc):
    cn, u = esc
    r = _mes(cn)[P + "REC13"]
    assert r["edn_id"] == u["a"] and str(r["interaccion_fecha"]) == "2031-05-01"


def test_interaccion_posterior_sin_excepcion_no_acredita(esc):
    cn, _ = esc
    r = _mes(cn)[P + "POST"]
    assert r["cuenta"] is True and r["edn_id"] is None and r["interaccion_fecha"] is None
    assert r["motivo_edn"] == "Sin interacción del EDN antes de la compra"


def test_interaccion_posterior_con_excepcion_acredita(esc):
    cn, u = esc
    _posterior(cn, "2026-12, 2031-06")
    r = _mes(cn)[P + "POST"]
    assert r["edn_id"] == u["a"] and str(r["interaccion_fecha"]) == "2031-06-20" and r["motivo_edn"] is None


def test_interaccion_mes_siguiente_nunca_acredita(esc):
    cn, _ = esc
    r = _mes(cn)[P + "SIG"]
    assert r["edn_id"] is None and r["motivo_edn"] == "Sin interacción del EDN antes de la compra"
    _posterior(cn, "2031-06")
    r = _mes(cn)[P + "SIG"]
    assert r["edn_id"] is None and r["motivo_edn"] == "Sin interacción del EDN antes de la compra ni dentro del mes"


def test_interaccion_de_otro_edn_no_acredita(esc):
    cn, _ = esc
    r = _mes(cn)[P + "OTROEDN"]
    assert r["edn_id"] is None and r["motivo_edn"] == "Sin interacción del EDN antes de la compra"


def test_abreviacion_vacia(esc):
    cn, _ = esc
    r = _mes(cn)[P + "PREVNEG"]
    assert (r["abreviacion"], r["edn_id"], r["motivo_edn"]) == (None, None, "Sin EDN asignado")


def test_abreviacion_sin_edn(esc):
    cn, _ = esc
    r = _mes(cn)[P + "SINEDN"]
    assert r["cuenta"] is True and r["edn_id"] is None
    assert r["motivo_edn"] == "Sin EDN asignado (Abreviacion PRUEBA_ZZ sin EDN)"


def test_edn_inactivo_no_acredita(esc):
    cn, u = esc
    r = _mes(cn)[P + "INACT"]
    assert r["cuenta"] is True and r["edn_id"] is None
    assert r["motivo_edn"] == "Sin EDN asignado (Abreviacion PRUEBA_I sin EDN)"
    cn.execute("update public.perfiles set activo = true where id = %s", (u["i"],))
    assert _mes(cn)[P + "INACT"]["edn_id"] == u["i"]


def test_acredita_por_abreviacion_no_por_zona(esc):
    cn, u = esc
    r = _mes(cn)[P + "ZONA"]
    assert r["edn_id"] == u["a"] and r["zona"] == Z2


# ================================================================ _cuentas_nuevas_rango, _piezas_edn, _f2_nuevas
def test_rango_es_la_union_de_los_meses(esc):
    cn, _ = esc
    rango = {(f[0], f[1], f[2]) for f in todos(cn, "select * from public._cuentas_nuevas_rango('2031-01-01', '2031-06-01')")}
    esperado = {(A, 3, k) for k in _mes(cn, A, 3)} | {(A, M, k) for k in _mes(cn)}
    assert rango == esperado
    assert (2030, 5, P + "REC13") not in rango


def test_piezas_edn(esc):
    cn, u = esc
    # junio: las acreditadas en junio + PREVMES (acreditada en marzo, compra otra vez en junio)
    assert uno(cn, "select public._piezas_edn(%s, %s, %s)", (u["a"], A, M)) == sum(PIEZAS_A.values()) + 13
    assert uno(cn, "select public._piezas_edn(%s, %s, 3)", (u["a"], A)) == 5
    assert uno(cn, "select public._piezas_edn(%s, %s, %s)", (u["b"], A, M)) == 0


def test_piezas_edn_con_excepcion(esc):
    cn, u = esc
    _posterior(cn, "2031-06")
    assert uno(cn, "select public._piezas_edn(%s, %s, %s)", (u["a"], A, M)) == sum(PIEZAS_A.values()) + 13 + 3


def _antes_de_d82(cn) -> None:
    """Mueve el corte de D-82 después de los meses sintéticos: vuelve la regla de C-03."""
    cn.execute("update public.configuracion set valor = '2099-01' where clave = 'f2_solo_edn_desde'")


def test_f2_nuevas_solo_con_credito(esc):
    """D-82 (C-04): desde dic 2026 solo las F2 acreditadas a un EDN."""
    cn, _ = esc
    filas = todos(cn, "select idcliente, anio, mes from public._f2_nuevas() where idcliente like %s", (P + "%",))
    assert set(filas) == {(P + x, A, M) for x in EN_F2_CREDITO} | {(P + "PREVMES", A, 3)}


def test_f2_nuevas_compatibilidad(esc):
    cn, _ = esc
    _antes_de_d82(cn)
    filas = todos(cn, "select idcliente, anio, mes from public._f2_nuevas() where idcliente like %s", (P + "%",))
    # REC12 compró en 2030-06 (su "compra previa"), que en ese mes fue cuenta nueva; la de REC13 en 2030-05 era de
    # otro segmento y la de PREVNEG en 2030-01 fue neta 0: esas no son candidatas.
    assert {(i, a, m) for i, a, m in filas} == \
        {(P + x, A, M) for x in EN_F2_CUENTA} | {(P + "PREVMES", A, 3), (P + "REC12", 2030, 6)}


# ================================================================ tablero_resumen (F2/F3)
def test_tablero_resumen_cuentas_f2_f3(esc):
    cn, u = esc
    r = rpc_json(cn, u["direccion"], "select public.tablero_resumen(%s::jsonb)", (json.dumps({"anio": A, "mes": M}),))
    f = {x["fuente"]: x for x in r["pilar"]["fuentes"]}
    assert (f["F2"]["cuentas_nuevas"], f["F2"]["cuentas_recuperables"], f["F2"]["cuentas_no_cuentan"]) == \
        (len(EN_F2_CREDITO), 1, len(EN_F2_NO))
    # D-82: las demás que cumplen D-63/D-64 siguen a la vista, en Otros como "sin EDN".
    assert r["pilar"]["otros"]["sin_edn"]["cuentas"] == len(EN_F2_CUENTA - EN_F2_CREDITO)
    assert (f["F3"]["cuentas_nuevas"], f["F3"]["cuentas_recuperables"], f["F3"]["cuentas_no_cuentan"]) == (1, 0, 0)
    assert f["F1"]["cuentas_nuevas"] is None and f["F1"]["piezas"] == 7     # BASE
    assert f["F3"]["piezas"] == 6
    _antes_de_d82(cn)                                                       # la regla de C-03 sigue dando lo mismo
    r = rpc_json(cn, u["direccion"], "select public.tablero_resumen(%s::jsonb)", (json.dumps({"anio": A, "mes": M}),))
    f2 = next(x for x in r["pilar"]["fuentes"] if x["fuente"] == "F2")
    assert (f2["cuentas_nuevas"], f2["cuentas_recuperables"], f2["cuentas_no_cuentan"]) == (len(EN_F2_CUENTA), 1, len(EN_F2_NO))


# ================================================================ tablero_edn y desempeno_edn (D-66)
def test_tablero_edn_por_credito(esc):
    cn, u = esc
    ra = rpc_json(cn, u["a"], "select public.tablero_edn()")
    assert (ra["anio"], ra["mes"]) == (A, M)
    assert ra["cuentas_nuevas"] == len(PIEZAS_A)
    assert ra["piezas_nuevas"] == sum(PIEZAS_A.values()) + 13
    assert ra["cuentas_anio"] == len(PIEZAS_A) + 1            # + PREVMES de marzo
    # B está en la zona de la venta ZONA pero no tiene crédito; el EDN de Z1 sin Abreviacion tampoco.
    for quien in ("b", "edn"):
        r = rpc_json(cn, u[quien], "select public.tablero_edn()")
        assert (r["cuentas_nuevas"], r["piezas_nuevas"], r["cuentas_anio"]) == (0, 0, 0), quien


def test_tablero_edn_con_excepcion(esc):
    cn, u = esc
    _posterior(cn, "2031-06")
    ra = rpc_json(cn, u["a"], "select public.tablero_edn()")
    assert ra["cuentas_nuevas"] == len(PIEZAS_A) + 1


def test_desempeno_edn_por_credito(esc):
    cn, u = esc
    d = rpc_json(cn, u["admin"], "select public.desempeno_edn(%s, null, %s)", (A, M))
    por_id = {x["id"]: x for x in d}
    a, b = por_id[str(u["a"])]["mes"], por_id[str(u["b"])]["mes"]
    assert (a["cuentas_nuevas"], a["piezas"], a["cuentas_anio"]) == (len(PIEZAS_A), sum(PIEZAS_A.values()) + 13, len(PIEZAS_A) + 1)
    assert (b["cuentas_nuevas"], b["piezas"], b["cuentas_anio"]) == (0, 0, 0)
    assert str(u["i"]) not in por_id                           # inactivo no se lista


def test_desempeno_edn_en_tablero_resumen(esc):
    cn, u = esc
    r = rpc_json(cn, u["direccion"], "select public.tablero_resumen(%s::jsonb)", (json.dumps({"anio": A, "mes": M}),))
    # dirección no es PRUEBA_ admin: los EDN PRUEBA_ se ocultan salvo que quien consulta sea PRUEBA_ (lo es)
    por_id = {x["id"]: x for x in r["edn"]}
    assert por_id[str(u["a"])]["mes"]["cuentas_nuevas"] == len(PIEZAS_A)
    assert por_id[str(u["b"])]["mes"]["cuentas_nuevas"] == 0


def test_edn_solo_ve_su_desempeno(esc):
    cn, u = esc
    d = rpc_json(cn, u["b"], "select public.desempeno_edn(%s, null, %s)", (A, M))
    assert [x["id"] for x in d] == [str(u["b"])]


# ================================================================ permisos
HELPERS = ["public._cuentas_nuevas_mes(int, int)", "public._cuentas_nuevas_rango(date, date)",
           "public._piezas_edn(uuid, int, int)", "public._f2_nuevas()"]


@pytest.mark.parametrize("fn", HELPERS)
def test_helpers_sin_execute_para_la_app(tx, fn):
    for rol in ("anon", "authenticated", "public"):
        if rol == "public":
            assert uno(tx, "select bool_or(a.grantee = 0) from pg_proc p, aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a "
                           "where p.oid = %s::regprocedure and a.privilege_type = 'EXECUTE'", (fn,)) is False, fn
        else:
            assert uno(tx, "select has_function_privilege(%s, %s, 'execute')", (rol, fn)) is False, (rol, fn)


@pytest.mark.parametrize("sql", ["select * from public._cuentas_nuevas_mes(2031, 6)",
                                 "select * from public._cuentas_nuevas_rango('2031-01-01', '2031-06-01')",
                                 "select public._piezas_edn(gen_random_uuid(), 2031, 6)",
                                 "select * from public._f2_nuevas()"])
def test_helpers_rechazados_al_ejecutar(esc, sql):
    cn, u = esc
    falla(cn, u["direccion"], sql, exc=INSUF)
    falla(cn, None, sql, exc=INSUF, rol_pg="anon")


@pytest.mark.parametrize("sql", ["select public.tablero_edn()", "select public.desempeno_edn(2031, null, 6)",
                                 "select public.tablero_resumen('{}'::jsonb)"])
def test_anon_no_ejecuta_tableros(esc, sql):
    cn, _ = esc
    falla(cn, None, sql, exc=INSUF, rol_pg="anon")


# ================================================================ configuración y siembra
def test_configuracion(tx):
    conf = dict(todos(tx, "select clave, valor from public.configuracion where clave in "
                          "('parque_minimo_cuentas_medianas', 'meses_recuperable', 'credito_edn_interaccion_posterior')"))
    assert conf == {"parque_minimo_cuentas_medianas": "20", "meses_recuperable": "13",
                    "credito_edn_interaccion_posterior": "2026-12"}


def _sql_siembra() -> str:
    texto = (MIGRACIONES / "0023_c03_cuentas_nuevas.sql").read_text(encoding="utf-8")
    m = re.search(r"insert into public\.edn_abreviacion.*?on conflict \(abreviacion\) do nothing;", texto, re.S)
    assert m, "no se encontró la siembra de edn_abreviacion en 0023"
    return m.group(0)


def _siembra(cn):
    cn.execute("delete from public.edn_abreviacion where abreviacion = 'EDSOTO'")
    cn.execute(_sql_siembra())
    return uno(cn, "select perfil_id from public.edn_abreviacion where abreviacion = 'EDSOTO'")


def test_siembra_un_solo_edn(tx):
    if uno(tx, "select count(*) from public.perfiles where public.normalizar(nombre) = 'edgar soto'"):
        pytest.skip("dev ya tiene un perfil con ese nombre")
    uid = crear_usuario(tx, "edn", nombre="Édgar Soto")    # normaliza acentos y mayúsculas
    assert _siembra(tx) == uid
    tx.execute(_sql_siembra())                              # idempotente
    assert uno(tx, "select count(*) from public.edn_abreviacion where abreviacion = 'EDSOTO'") == 1


def test_siembra_ambigua_no_inserta(tx):
    if uno(tx, "select count(*) from public.perfiles where public.normalizar(nombre) = 'edgar soto'"):
        pytest.skip("dev ya tiene un perfil con ese nombre")
    crear_usuario(tx, "edn", nombre="Edgar Soto")
    crear_usuario(tx, "edn", nombre="EDGAR SOTO")
    assert _siembra(tx) is None


def test_siembra_solo_rol_edn(tx):
    if uno(tx, "select count(*) from public.perfiles where public.normalizar(nombre) = 'edgar soto'"):
        pytest.skip("dev ya tiene un perfil con ese nombre")
    crear_usuario(tx, "comercial", nombre="Edgar Soto")
    assert _siembra(tx) is None


def test_siembra_en_dev_no_inserto_nada(tx):
    assert uno(tx, "select count(*) from public.edn_abreviacion where abreviacion = 'EDSOTO'") == 0


# ================================================================ control con datos reales de dev (diciembre 2026)
@pytest.fixture()
def real(tx):
    if uno(tx, "select count(*) from public.ventas where anio = 2026 and mes = 12 and idcliente not like 'PRUEBA%%'") == 0:
        pytest.skip("Dev no tiene ventas de diciembre 2026")
    return tx


def test_real_diciembre_cuentas(real):
    cn = real
    r = todos(cn, "select count(*), "
                  " count(*) filter (where cuenta and fuente = 'F2'), "
                  " count(*) filter (where cuenta and fuente = 'F2' and tipo = 'recuperable'), "
                  " count(*) filter (where not cuenta and (motivo like 'Parque vehicular%%' or motivo like 'Cuenta mediana sin dato%%')), "
                  " count(*) filter (where fuente = 'F3'), "
                  " count(*) filter (where tipo = 'no_cuenta') "
                  "from public._cuentas_nuevas_mes(2026, 12)")[0]
    assert r == (17, 11, 3, 6, 0, 0)


def test_real_macro_500_cuenta_en_f2(real):
    n = uno(real, "select count(*) from public._cuentas_nuevas_mes(2026, 12) where subsegmento = %s and piezas = 500 "
                  "and primera_compra = '2026-12-14' and cuenta and fuente = 'F2'", (MACRO,))
    assert n == 1
    if uno(real, "select count(*) from public.edn_abreviacion") == 0:
        assert uno(real, "select count(*) from public._cuentas_nuevas_mes(2026, 12) where edn_id is not null") == 0


def test_real_diciembre_piezas_por_fuente(real):
    cn = real
    u = crear_usuario(cn, "direccion", nombre="PRUEBA_SQL_direccion")
    r = rpc_json(cn, u, "select public.tablero_resumen(%s::jsonb)", (json.dumps({"anio": 2026, "mes": 12}),))
    f = {x["fuente"]: x for x in r["pilar"]["fuentes"]}
    # D-82: sin créditos en dev, las 558 piezas que eran F2 están en Otros (558 + 200 = 758). El total no cambia.
    if uno(cn, "select count(*) from public._creditos_edn()"):
        pytest.skip("Dev ya tiene cuentas con crédito a un EDN")
    assert (f["F1"]["piezas"], f["F2"]["piezas"], f["F3"]["piezas"]) == (3385, 0, 122)
    assert uno(cn, "select sum(unidades) from public.v_ventas_fuente_d45 where anio = 2026 and mes = 12 and fuente = 'F2'") == 558
    otros = uno(cn, "select coalesce(sum(unidades), 0) from public.v_ventas_fuente where anio = 2026 and mes = 12 and fuente = 'OTROS'")
    assert otros == 758 == r["pilar"]["otros"]["piezas"]
    assert 3385 + 0 + 122 + otros == r["total"]["kpi"]["llantas"] == 4265
    assert (f["F2"]["cuentas_nuevas"], f["F2"]["cuentas_recuperables"], f["F2"]["cuentas_no_cuentan"]) == (0, 0, 6)
    assert r["pilar"]["otros"]["sin_edn"] == {"cuentas": 11, "piezas": 543}
    assert (f["F3"]["cuentas_nuevas"], f["F3"]["cuentas_no_cuentan"]) == (0, 0)


def test_real_rango_anual_menos_de_3_s(real):
    t0 = time.perf_counter()
    uno(real, "select count(*) from public._cuentas_nuevas_rango('2026-01-01', '2026-12-01')")
    seg = time.perf_counter() - t0
    print(f"\n_cuentas_nuevas_rango 2026: {seg:.2f} s")
    assert seg < 3
