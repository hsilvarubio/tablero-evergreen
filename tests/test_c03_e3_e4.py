"""C03-E3 (ver cuáles son y por qué, clientes sin EDN) y C03-E4 (potencial con parque vehicular).

Datos sintéticos PRUEBA_SQL_ dentro de `tx` (siempre se revierte), en 2031 para no mezclarse con ventas reales.
"""
from __future__ import annotations

import json

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    LLAVES_SENSIBLES, Z1, crear_cliente, crear_cuenta, crear_usuario, crear_venta_en, crear_zonas, falla,
    llaves_recursivas, rpc_json, uno, usuarios_por_rol,
)

A, M = 2031, 6
MEDIANAS = "CUENTAS MEDIANAS O REGIONALES"


@pytest.fixture
def escena(tx):
    """Tres clientes que compran en jun 2031: uno asignado al EDN con interacción (cuenta), uno sin Abreviacion
    (cumple D-63/D-64 pero sin EDN: desde dic 2026 va en la lista "Sin EDN", D-82) y una cuenta mediana con parque 20 (no cuenta)."""
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    otro = crear_usuario(cn, "edn", zona=None, nombre="PRUEBA_edn_otro")
    cn.execute("insert into public.edn_abreviacion (abreviacion, perfil_id) values ('PRUEBA_SQL_AB', %s), ('PRUEBA_SQL_OT', %s)",
               (u["edn"], otro))
    crear_cliente(cn, "PRUEBA_SQL_E3A", "PRUEBA_SQL_C3A", camiones=30)
    crear_cliente(cn, "PRUEBA_SQL_E3B", "PRUEBA_SQL_C3B", camiones=30)
    crear_cliente(cn, "PRUEBA_SQL_E3C", "PRUEBA_SQL_C3C", subsegmento=MEDIANAS, camiones=20)
    cn.execute("update public.clientes set abreviacion = 'prueba_sql_ab' where id_crm in ('PRUEBA_SQL_E3A', 'PRUEBA_SQL_E3C')")
    cn.execute("update public.clientes set abreviacion = null where id_crm = 'PRUEBA_SQL_E3B'")
    crear_venta_en(cn, "PRUEBA_SQL_C3A", A, M, 10, unidades=6)
    crear_venta_en(cn, "PRUEBA_SQL_C3B", A, M, 11, unidades=4)
    crear_venta_en(cn, "PRUEBA_SQL_C3C", A, M, 12, unidades=2, subsegmento=MEDIANAS)
    k = crear_cuenta(cn, "PRUEBA_SQL cuenta A", id_crm="PRUEBA_SQL_E3A")
    cn.execute("insert into public.interacciones (cuenta_id, usuario_id, fecha, tipo, resultado) "
               "values (%s, %s, make_date(%s, %s, 10), 'presencial', 'sin_contacto')", (k, u["edn"], A, M))
    return cn, u, otro


def _detalle(cn, uid, **p):
    return rpc_json(cn, uid, "select public.cuentas_nuevas_detalle(%s::jsonb)", (json.dumps({"anio": A, "mes": M, **p}),))


def _filas(d):
    return {f["cuenta"]: f for f in d["filas"] if f["cuenta"].startswith("PRUEBA_SQL")}


# ---------------------------------------------------------------- E3 · cuentas_nuevas_detalle
def test_direccion_ve_cuentan_con_credito_y_motivo(escena):
    cn, u, _ = escena
    f, sin = _filas(_detalle(cn, u["direccion"], lista="cuentan")), _filas(_detalle(cn, u["direccion"], lista="sin_edn"))
    assert set(f) == {"PRUEBA_SQL_C3A"} and set(sin) == {"PRUEBA_SQL_C3B"}     # D-82
    a, b = f["PRUEBA_SQL_C3A"], sin["PRUEBA_SQL_C3B"]
    assert (a["cuenta_empresa"], a["sin_edn"], b["cuenta_empresa"], b["sin_edn"]) == (True, False, False, True)
    assert a["cuenta_edn"] is True and a["interaccion"]["fecha"] == f"{A}-0{M}-10" and a["interaccion"]["quien"] == "PRUEBA_edn"
    assert a["tipo"] == "nueva" and a["edn_asignado"] == "PRUEBA_edn" and a["piezas"] == 6
    assert b["cuenta_edn"] is False and b["motivo_edn"] == "Sin EDN asignado"


def test_no_cuentan_trae_motivo_de_parque(escena):
    cn, u, _ = escena
    f = _filas(_detalle(cn, u["direccion"], lista="no_cuentan"))
    assert set(f) == {"PRUEBA_SQL_C3C"}
    assert f["PRUEBA_SQL_C3C"]["motivo"] == "Parque vehicular de 20 o menos (20)"
    assert f["PRUEBA_SQL_C3C"]["cuenta_empresa"] is False


def test_filtro_por_edn_y_fuente(escena):
    cn, u, otro = escena
    f = _filas(_detalle(cn, u["direccion"], edn=str(u["edn"])))
    assert set(f) == {"PRUEBA_SQL_C3A", "PRUEBA_SQL_C3C"}  # asignadas a él por Abreviacion, cuenten o no
    assert _filas(_detalle(cn, u["direccion"], edn=str(otro))) == {}
    assert _filas(_detalle(cn, u["direccion"], fuente="F3")) == {}


def test_edn_solo_ve_lo_suyo(escena):
    cn, u, otro = escena
    f = _filas(_detalle(cn, u["edn"]))
    assert set(f) == {"PRUEBA_SQL_C3A", "PRUEBA_SQL_C3C"}
    falla(cn, u["edn"], "select public.cuentas_nuevas_detalle(%s::jsonb)",
          (json.dumps({"anio": A, "mes": M, "edn": str(otro)}),), match="tus propias")
    assert _filas(_detalle(cn, otro)) == {}


@pytest.mark.parametrize("rol", ["negociacion", "coord_ca"])
def test_roles_sin_acceso(escena, rol):
    cn, u, _ = escena
    falla(cn, u[rol], "select public.cuentas_nuevas_detalle('{}'::jsonb)", match="acceso")
    falla(cn, u[rol], "select public.clientes_sin_edn('{}'::jsonb)", match="acceso")


def test_parametros_invalidos(escena):
    cn, u, _ = escena
    falla(cn, u["direccion"], "select public.cuentas_nuevas_detalle('{\"fuente\":\"F1\"}'::jsonb)", match="fuente")
    falla(cn, u["direccion"], "select public.cuentas_nuevas_detalle('{\"lista\":\"x\"}'::jsonb)", match="lista")


def test_sin_llaves_sensibles(escena):
    cn, u, _ = escena
    for rol in ("direccion", "edn"):
        assert not (llaves_recursivas(_detalle(cn, u[rol])) & LLAVES_SENSIBLES)


@pytest.mark.parametrize("fn", ["cuentas_nuevas_detalle(jsonb)", "clientes_sin_edn(jsonb)"])
def test_anon_no_ejecuta(tx, fn):
    assert uno(tx, f"select has_function_privilege('anon', 'public.{fn}', 'execute')") is False
    assert uno(tx, f"select has_function_privilege('authenticated', 'public.{fn}', 'execute')") is True


# ---------------------------------------------------------------- E3 · clientes sin EDN
def test_clientes_sin_edn_filtra_y_ordena(escena):
    cn, u, _ = escena
    cn.execute("update public.clientes set zona = %s where id_crm like 'PRUEBA_SQL_E3%%'", (Z1,))
    cn.execute("update public.clientes set abreviacion = 'NO_EXISTE_PRUEBA' where id_crm = 'PRUEBA_SQL_E3C'")
    d = rpc_json(cn, u["comercial"], "select public.clientes_sin_edn(%s::jsonb)", (json.dumps({"zona": Z1}),))
    ids = [f["id_crm"] for f in d["filas"]]
    assert "PRUEBA_SQL_E3A" not in ids  # tiene EDN por Abreviacion
    assert {"PRUEBA_SQL_E3B", "PRUEBA_SQL_E3C"} <= set(ids)
    prio = [f["prioridad"] for f in d["filas"]]
    assert prio == sorted(prio)
    assert not (llaves_recursivas(d) & LLAVES_SENSIBLES)


def test_clientes_sin_edn_edn_no_entra(escena):
    cn, u, _ = escena
    falla(cn, u["edn"], "select public.clientes_sin_edn('{}'::jsonb)", match="acceso")


def test_edn_inactivo_cuenta_como_sin_edn(escena):
    cn, u, _ = escena
    cn.execute("update public.clientes set zona = %s where id_crm like 'PRUEBA_SQL_E3%%'", (Z1,))
    cn.execute("update public.perfiles set activo = false where id = %s", (u["edn"],))
    d = rpc_json(cn, u["admin"], "select public.clientes_sin_edn(%s::jsonb)", (json.dumps({"zona": Z1}),))
    assert "PRUEBA_SQL_E3A" in [f["id_crm"] for f in d["filas"]]


# ---------------------------------------------------------------- E4 · potencial = parque × 10 ÷ 12 (D-68)
def test_potencial_usa_parque(tx):
    cn = tx
    crear_zonas(cn)
    crear_cliente(cn, "PRUEBA_SQL_E4", "PRUEBA_SQL_C4", camiones=12)
    cn.execute("update public.clientes set parque_vehicular = 24, camiones = 999 where id_crm = 'PRUEBA_SQL_E4'")
    cn.execute("select public._calcular_potencial('PRUEBA_SQL_E4')")
    factor = uno(cn, "select coalesce(public.config_num('llantas_por_camion_anio'), 10)")
    assert uno(cn, "select potencial_llantas_mes from public.clientes where id_crm = 'PRUEBA_SQL_E4'") == round(24 * factor / 12, 1)
    cn.execute("update public.clientes set parque_vehicular = null where id_crm = 'PRUEBA_SQL_E4'")
    cn.execute("select public._calcular_potencial('PRUEBA_SQL_E4')")
    assert uno(cn, "select potencial_llantas_mes from public.clientes where id_crm = 'PRUEBA_SQL_E4'") is None


def test_ficha_muestra_parque_como_unidades(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    crear_cliente(cn, "PRUEBA_SQL_E4F", "PRUEBA_SQL_C4F", camiones=7)
    cn.execute("update public.clientes set parque_vehicular = 33 where id_crm = 'PRUEBA_SQL_E4F'")
    cn.execute("select public._calcular_potencial('PRUEBA_SQL_E4F')")
    f = rpc_json(cn, u["direccion"], "select public.ficha_cliente_v2('PRUEBA_SQL_E4F', null)")
    assert f["unidades"] == 33 and f["parque_vehicular"] == 33
    assert float(f["potencial"]) == round(33 * 10 / 12, 1)


def test_editar_parque_recalcula_potencial(tx):
    """La función queda guardada para la integración (D-87); el permiso se da solo en esta transacción."""
    cn = tx
    cn.execute("grant execute on function public.editar_cliente(text, jsonb, text) to authenticated")
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    crear_cliente(cn, "PRUEBA_SQL_E4E", "PRUEBA_SQL_C4E", camiones=7)
    r = rpc_json(cn, u["admin"], "select public.editar_cliente('PRUEBA_SQL_E4E', '{\"parque_vehicular\": \"48\"}'::jsonb, null)")
    assert float(r["ficha"]["potencial"]) == 40.0


def test_validar_factor_usa_parque():
    from pathlib import Path
    t = (Path(__file__).resolve().parents[1] / "supabase/migraciones/0024_c03_potencial_parque.sql").read_text(encoding="utf-8")
    i = t.index("create or replace function public.validar_factor_camion")
    cuerpo = t[i:t.index("end $$;", i)]
    assert "parque_vehicular" in cuerpo and "c2.camiones" not in cuerpo
