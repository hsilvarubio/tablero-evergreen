"""C04-E2 — cargar Clientes (CRM) desde Admin (0028): solo admin, upsert sin borrar y marca de ausentes.
Desde C05-E2 (0030, D-87) ya no concilia: manda lo que trae el archivo.

Datos sintéticos dentro de `tx`, que siempre se revierte. El ensayo de tamaño real usa los clientes ya cargados en dev.
"""
from __future__ import annotations

import json
import time

import psycopg
import pytest

from test_c02_e6 import iniciar, lote
from utilerias_sql import db  # noqa: F401
from utilerias_sql import (ROLES, SUC1, SUC2, Z1, Z2, como_uno, crear_cliente, crear_venta, crear_zonas, falla, rpc_json, uno,
                           usuarios_por_rol)

FUNCIONES = ["public.carga_resumen_clientes(uuid)", "public.carga_confirmar_clientes(uuid, integer)",
             "public.carga_conciliar_clientes(uuid)", "public.carga_recalcular_clientes(uuid)", "public.carga_cerrar_clientes(uuid)"]
INTERNAS = ["public._carga_clientes_filas(uuid)", "public._marcar_ausentes_crm(timestamptz, date)", "public.marcar_ausentes_crm(text)"]
HOY = "select public.hoy_negocio()"


@pytest.fixture
def u(tx):
    crear_zonas(tx)
    return usuarios_por_rol(tx)


def _cli(i, suc=SUC1, parque=30, **kw):
    return {"id_crm": f"PRUEBA_SQL_{i}", "cuenta": f"PRUEBA_SQL_CTA_{i}", "cliente": f"PRUEBA_SQL {i}", "segmento": "TYCMORS",
            "subsegmento": "GRANDES TRANSPORTISTAS", "sucursal": suc, "abreviacion": "PRUEBA_AB", "parque_vehicular": parque,
            "camiones": 5, **kw}


def _cargar(cn, adm, filas):
    """Toda la carga como la hace la página. Devuelve (resumen, conciliación, cierre)."""
    c = iniciar(cn, adm, "clientes", "PRUEBA_CRM.xlsx", uno(cn, HOY))
    lote(cn, adm, c, filas)
    res = rpc_json(cn, adm, "select public.carga_resumen_clientes(%s)", (c,))
    while como_uno(cn, adm, "select public.carga_confirmar_clientes(%s, 2)", (c,)):
        pass
    con = rpc_json(cn, adm, "select public.carga_conciliar_clientes(%s)", (c,))
    while como_uno(cn, adm, "select public.carga_recalcular_clientes(%s)", (c,)):
        pass
    return res, con, rpc_json(cn, adm, "select public.carga_cerrar_clientes(%s)", (c,)), c


@pytest.mark.parametrize("rol", [r for r in ROLES if r != "admin"])
def test_otro_rol_no_usa_ninguna_funcion(tx, u, rol):
    c = iniciar(tx, u["admin"], "clientes", "PRUEBA.xlsx", uno(tx, HOY))
    for f in FUNCIONES:
        with tx.transaction():
            falla(tx, u[rol], f"select {f.split('(')[0]}(%s)", (c,), match="Solo el administrador")


@pytest.mark.parametrize("firma", FUNCIONES + INTERNAS)
def test_permisos(tx, firma):
    assert uno(tx, "select has_function_privilege('anon', %s, 'execute')", (firma,)) is False
    assert uno(tx, "select has_function_privilege('authenticated', %s, 'execute')", (firma,)) is (firma in FUNCIONES)


def test_recalculo_pendiente_sin_acceso_directo(tx, u):
    assert uno(tx, "select relrowsecurity from pg_class where oid = 'public.cargas_recalculo'::regclass")
    falla(tx, u["admin"], "select count(*) from public.cargas_recalculo", exc=psycopg.errors.InsufficientPrivilege)


def test_exige_fecha_no_futura(tx, u):
    for f in ("null", "public.hoy_negocio() + 1"):
        with tx.transaction():
            falla(tx, u["admin"], f"select public.carga_iniciar('clientes', 'x.xlsx', {f})", match="fecha del archivo")


def test_carga_completa(tx, u):
    adm = u["admin"]
    for i, suc in (("A", SUC1), ("B", SUC1), ("C", SUC1)):
        crear_cliente(tx, f"PRUEBA_SQL_{i}", f"PRUEBA_SQL_CTA_{i}", sucursal=suc)
    crear_venta(tx, "PRUEBA_SQL_CTA_B", 3)
    tx.execute("select public._recalcular_zona_cuenta('PRUEBA_SQL_CTA_B')")
    assert uno(tx, "select zona from public.ventas where idcliente = 'PRUEBA_SQL_CTA_B'") == Z1
    antes = uno(tx, "select count(*) from public.clientes")
    base = uno(tx, "select count(*) from public.cuentas_base")
    # A igual, B cambia de sucursal y parque, D es nuevo, C ya no viene.
    res, con, cierre, c = _cargar(tx, adm, [_cli("A"), _cli("B", SUC2, 60), _cli("D", parque=12)])
    assert (res["en_archivo"], res["nuevos"]) == (3, 1) and res["cambios"]["sucursal"] == 1
    assert res["ya_no_vienen"] == con["ausentes_marcados"] == antes - 2
    assert uno(tx, "select count(*) from public.clientes") == antes + 1                      # no se borra a nadie
    hoy = uno(tx, HOY)
    assert uno(tx, "select no_viene_crm from public.clientes where id_crm = 'PRUEBA_SQL_C'") == hoy
    assert uno(tx, "select no_viene_crm from public.clientes where id_crm = 'PRUEBA_SQL_A'") is None
    assert uno(tx, "select zona from public.ventas where idcliente = 'PRUEBA_SQL_CTA_B'") == Z2
    assert float(uno(tx, "select potencial_llantas_mes from public.clientes where id_crm = 'PRUEBA_SQL_B'")) == 50
    assert float(uno(tx, "select potencial_llantas_mes from public.clientes where id_crm = 'PRUEBA_SQL_D'")) == 10
    assert cierre["renglones"] == 3 == uno(tx, "select renglones from public.cargas where entorno = %s", (f"web:{c}",))
    assert uno(tx, "select count(*) from public.cuentas_base") == base                       # nunca congela la base
    # La marca se ve en la ficha y en la lista.
    f = rpc_json(tx, adm, "select public.ficha_cliente_v2('PRUEBA_SQL_C', null)")
    assert f["no_viene_crm"] == hoy.isoformat()
    b = rpc_json(tx, adm, "select public.buscar_clientes('PRUEBA_SQL_C')")["filas"]
    assert [x["no_viene_crm"] for x in b if x["id_crm"] == "PRUEBA_SQL_C"] == [hoy.isoformat()]


def test_carga_cortada_la_termina_la_siguiente(tx, u):
    """Se guardaron los clientes y se cortó antes de recalcular; al subir otra vez el mismo archivo ya no hay diferencias."""
    adm = u["admin"]
    crear_cliente(tx, "PRUEBA_SQL_B", "PRUEBA_SQL_CTA_B")
    crear_venta(tx, "PRUEBA_SQL_CTA_B", 3)
    tx.execute("select public._recalcular_zona_cuenta('PRUEBA_SQL_CTA_B')")
    filas = [_cli("B", SUC2, 60), _cli("D", parque=12)]
    c = iniciar(tx, adm, "clientes", "PRUEBA_CRM.xlsx", uno(tx, HOY))
    lote(tx, adm, c, filas)
    assert como_uno(tx, adm, "select public.carga_confirmar_clientes(%s)", (c,)) == 0
    como_uno(tx, adm, "select public.carga_cancelar(%s)", (c,))
    _cargar(tx, adm, filas)
    assert uno(tx, "select zona from public.ventas where idcliente = 'PRUEBA_SQL_CTA_B'") == Z2
    assert float(uno(tx, "select potencial_llantas_mes from public.clientes where id_crm = 'PRUEBA_SQL_D'")) == 10


def test_cliente_sin_cuenta_recibe_zona(tx, u):
    crear_cliente(tx, "PRUEBA_SQL_B", None)
    _cargar(tx, u["admin"], [_cli("A", cuenta=None), _cli("B", SUC2, cuenta=None)])
    assert dict(tx.execute("select id_crm, zona from public.clientes where id_crm in ('PRUEBA_SQL_A', 'PRUEBA_SQL_B')").fetchall()) \
        == {"PRUEBA_SQL_A": Z1, "PRUEBA_SQL_B": Z2}


def test_marca_por_la_via_del_script(tx, u):
    """Lotes con horas distintas; el archivo parcial no marca a nadie; service_role escribe y el cliente vuelve."""
    tx.execute("update public.clientes set cargado_en = now() - interval '1 hour', no_viene_crm = null")
    for i in ("A", "B", "C", "D"):
        crear_cliente(tx, f"PRUEBA_SQL_{i}", f"PRUEBA_SQL_CTA_{i}")
    tx.execute("update public.clientes set cargado_en = now() - interval '2 hours' where id_crm = 'PRUEBA_SQL_C'")
    tx.execute("update public.clientes set cargado_en = now() - interval '59 minutes' where id_crm = 'PRUEBA_SQL_B'")
    tx.execute("update public.clientes set cargado_en = now() - interval '1 hour' where id_crm in ('PRUEBA_SQL_A', 'PRUEBA_SQL_D')")
    marcar = "select public.marcar_ausentes_crm('PRUEBA_SQL_%s')"
    assert como_uno(tx, None, marcar % "B", rol_pg="service_role") == -1
    assert como_uno(tx, None, marcar % "A", rol_pg="service_role") == 1
    # Conteos, no la lista: si falla no debe imprimir folios reales.
    assert tx.execute("select count(*), count(*) filter (where id_crm = 'PRUEBA_SQL_C') from public.clientes "
                      "where no_viene_crm is not null").fetchone() == (1, 1)
    with tx.transaction():
        tx.execute("set local role service_role")
        tx.execute("update public.clientes set cliente = 'PRUEBA_SQL vuelve' where id_crm = 'PRUEBA_SQL_C'")
        tx.execute("reset role")
    assert uno(tx, "select no_viene_crm from public.clientes where id_crm = 'PRUEBA_SQL_C'") is None


def test_retorno_de_carro_de_excel_no_sustituye_lo_editado(tx, u):
    from cargar_datos import texto

    assert texto("Calle 1_x000D_\nCentro") == texto("Calle 1\r\nCentro") == "Calle 1 Centro" and texto("_x000D_") is None
    _editado(tx, u["admin"], "A", "Calle 1_x000D_ Centro", "Calle 9", campo="direccion")
    _cargar(tx, u["admin"], [_cli("A", direccion="Calle 1 Centro")])
    con = _conciliar(tx)
    assert (con["reaplicados"], con["sustituidos"]) == (1, 0)
    for campo, sucio, limpio in (("telefono", "662 123 4567_x000D_", "6621234567"), ("celular", "6621234567_x000D_", "6621234567"),
                                 ("email", "a@b.mx_x000D_", "A@b.mx"), ("cp", "83000_x000D_", "83000.0"),
                                 ("parque_vehicular", "25_x000D_", "25.0"), ("cliente", "_x000D_", None)):
        assert uno(tx, "select public._valor_norm(%s, %s) is not distinct from public._valor_norm(%s, %s)", (campo, sucio, campo, limpio)), campo


def test_el_que_vuelve_queda_vigente(tx, u):
    crear_cliente(tx, "PRUEBA_SQL_A", "PRUEBA_SQL_CTA_A")
    tx.execute("update public.clientes set no_viene_crm = '2026-01-01' where id_crm = 'PRUEBA_SQL_A'")
    res, *_ = _cargar(tx, u["admin"], [_cli("A")])
    assert res["regresan"] == 1 and res["nuevos"] == 0
    assert uno(tx, "select no_viene_crm from public.clientes where id_crm = 'PRUEBA_SQL_A'") is None


def _editado(cn, uid, i, crm, nuevo, campo="cp"):
    crear_cliente(cn, f"PRUEBA_SQL_{i}", f"PRUEBA_SQL_CTA_{i}")
    cn.execute(f"update public.clientes set {campo} = %s where id_crm = %s", (nuevo, f"PRUEBA_SQL_{i}"))
    cn.execute("insert into public.cambios_crm (id_crm, cuenta, entidad, campo, valor_crm, valor_anterior, valor_nuevo, creado_por, creado_en) "
               "values (%s, %s, 'cliente', %s, %s, %s, %s, %s, now() - interval '1 hour')",
               (f"PRUEBA_SQL_{i}", f"PRUEBA_SQL_CTA_{i}", campo, crm, crm, nuevo, uid))


def _conciliar(cn):
    """La función se conserva para la integración; ya no la llama la carga (D-87). Aquí, como postgres."""
    r = uno(cn, "select public.conciliar_cambios_crm(false)")
    return json.loads(r) if isinstance(r, str) else r


def test_manda_el_archivo_sobre_lo_editado_antes(tx, u):
    """D-87: traiga el valor viejo, el nuevo u otro, queda el del archivo; la historia de cambios no se toca."""
    adm = u["admin"]
    for i in ("A", "B", "C"):
        _editado(tx, adm, i, "83000", "83111")
    res, con, *_ = _cargar(tx, adm, [_cli("A", cp="83000"), _cli("B", cp="83111"), _cli("C", cp="99999")])
    assert "conciliacion" not in res and not {"reaplicados", "impactados", "sustituidos"} & set(con)
    cp = dict(tx.execute("select id_crm, cp from public.clientes where id_crm like 'PRUEBA\\_SQL\\__'").fetchall())
    assert cp == {"PRUEBA_SQL_A": "83000", "PRUEBA_SQL_B": "83111", "PRUEBA_SQL_C": "99999"}
    assert tx.execute("select count(*), count(*) filter (where estado = 'pendiente') from public.cambios_crm "
                      "where id_crm like 'PRUEBA\\_SQL\\__'").fetchone() == (3, 3)


def test_el_resumen_no_escribe(tx, u):
    _editado(tx, u["admin"], "A", "83000", "83111")
    foto = "select md5(string_agg(c::text, '|' order by id_crm)) from public.clientes c where id_crm like 'PRUEBA%%'"
    antes = uno(tx, foto)
    c = iniciar(tx, u["admin"], "clientes", "PRUEBA.xlsx", uno(tx, HOY))
    lote(tx, u["admin"], c, [_cli("A", SUC2, cp="99999"), _cli("Z")])
    r = rpc_json(tx, u["admin"], "select public.carga_resumen_clientes(%s)", (c,))
    assert "conciliacion" not in r and r["cambios"]["sucursal"] == 1
    assert uno(tx, foto) == antes
    assert uno(tx, "select estado from public.cambios_crm where id_crm = 'PRUEBA_SQL_A'") == "pendiente"


def test_no_concilia_ni_cierra_a_medias(tx, u):
    adm = u["admin"]
    c = iniciar(tx, adm, "clientes", "PRUEBA.xlsx", uno(tx, HOY))
    with tx.transaction():
        falla(tx, adm, "select public.carga_conciliar_clientes(%s)", (c,), match="no tiene clientes guardados")
    lote(tx, adm, c, [_cli("A"), _cli("B")])
    como_uno(tx, adm, "select public.carga_confirmar_clientes(%s, 1)", (c,))
    with tx.transaction():
        falla(tx, adm, "select public.carga_conciliar_clientes(%s)", (c,), match="Faltan clientes")
    with tx.transaction():
        falla(tx, adm, "select public.carga_cerrar_clientes(%s)", (c,), match="no ha terminado")
    v = iniciar(tx, adm)
    falla(tx, adm, "select public.carga_confirmar_clientes(%s)", (v,), match="no es de clientes")


def test_ensayo_de_tamano_real(tx, u):
    """El mismo CRM que ya está cargado: nada cambia, nadie queda marcado y ninguna llamada se acerca a los 8 s."""
    adm = u["admin"]
    n = uno(tx, "select count(*) from public.clientes where id_crm not like 'PRUEBA%%' and no_viene_crm is null")
    if n < 1000:
        pytest.skip("dev sin CRM cargado")
    tx.execute("delete from public.clientes where id_crm like 'PRUEBA%%'")
    huella = "select md5(string_agg(md5((to_jsonb(c) - 'cargado_en')::text), '' order by id_crm)) from public.clientes c"
    antes = uno(tx, huella)
    c = iniciar(tx, adm, "clientes", "PRUEBA_CRM.xlsx", uno(tx, HOY))
    tx.execute("insert into public.cargas_staging (carga, fila) select %s, to_jsonb(k) - array['zona', 'cargado_en', 'no_viene_crm', "
               "'con_saldo_vencido', 'potencial_llantas_mes', 'participacion'] from public.clientes k where no_viene_crm is null", (c,))
    t = {}

    def medir(nombre, sql):
        t0 = time.perf_counter()
        x = como_uno(tx, adm, sql, (c,))
        t[nombre] = max(t.get(nombre, 0), time.perf_counter() - t0)
        return x

    res = medir("resumen", "select public.carga_resumen_clientes(%s)")
    res = json.loads(res) if isinstance(res, str) else res
    assert res["en_archivo"] == n and res["nuevos"] == res["ya_no_vienen"] == 0
    while medir("confirmar", "select public.carga_confirmar_clientes(%s)"):
        pass
    con = medir("conciliar", "select public.carga_conciliar_clientes(%s)")
    con = json.loads(con) if isinstance(con, str) else con
    assert con["ausentes_marcados"] == 0
    while medir("recalcular", "select public.carga_recalcular_clientes(%s)"):
        pass
    medir("cerrar", "select public.carga_cerrar_clientes(%s)")
    print({k: round(v, 2) for k, v in t.items()}, n)
    assert max(t.values()) < 6, t
    assert uno(tx, huella) == antes
