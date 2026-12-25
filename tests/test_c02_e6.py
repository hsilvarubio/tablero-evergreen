"""C02-E6 — cargas desde la pantalla de Admin (0017): solo admin, staging privado, reemplazo por mes y Crédito Express.

Datos sintéticos de un mes ficticio (2031) dentro de la transacción `tx`, que siempre se revierte.
"""
from __future__ import annotations

import json

import psycopg
import pytest

from utilerias_sql import db  # noqa: F401
from utilerias_sql import ROLES, como, como_uno, crear_zonas, falla, rpc_json, uno, usuarios_por_rol

FUNCIONES = ["public.carga_iniciar(text, text, date)", "public.carga_lote(uuid, jsonb)", "public.carga_resumen(uuid)",
             "public.carga_confirmar_mes(uuid, integer, integer, boolean)", "public.carga_confirmar_credito(uuid)",
             "public.carga_cerrar(uuid)", "public.carga_cancelar(uuid)"]
INTERNAS = ["public._exigir_admin()", "public._carga_mia(uuid)"]


def fila(dia, idc, unidades, linea="LlantaCamion", seg="TYCMORS", sub="GRANDES TRANSPORTISTAS"):
    return {"fecha": f"2031-01-{dia:02d}", "anio": 2031, "mes": 1, "idcliente": idc, "cliente": "PRUEBA_SQL cliente",
            "segmento": seg, "subsegmento": sub, "agrupador": None, "linea_negocio": linea, "familia": None,
            "producto": "PRUEBA_SQL_P", "sucursal": None, "ejecutivo": None, "venta": 1000, "utilidad_bruta": 100,
            "unidades": unidades}


@pytest.fixture
def u(tx):
    crear_zonas(tx)
    return usuarios_por_rol(tx)


def iniciar(cn, uid, tipo="ventas", archivo="PRUEBA_SQL.xlsx", fl=None):
    return como_uno(cn, uid, "select public.carga_iniciar(%s, %s, %s)", (tipo, archivo, fl))


def lote(cn, uid, carga, filas):
    return como_uno(cn, uid, "select public.carga_lote(%s, %s::jsonb)", (carga, json.dumps(filas)))


@pytest.mark.parametrize("rol", [r for r in ROLES if r != "admin"])
def test_solo_admin_inicia_cargas(tx, u, rol):
    falla(tx, u[rol], "select public.carga_iniciar('ventas', 'x.xlsx', null)", match="Solo el administrador")


@pytest.mark.parametrize("rol", [r for r in ROLES if r != "admin"])
def test_otro_rol_no_usa_la_carga_del_admin(tx, u, rol):
    c = iniciar(tx, u["admin"])
    for sql in ["select public.carga_lote(%s, '[]'::jsonb)", "select public.carga_resumen(%s)",
                "select public.carga_confirmar_mes(%s, 2031, 1)", "select public.carga_cerrar(%s)", "select public.carga_cancelar(%s)"]:
        with tx.transaction():
            falla(tx, u[rol], sql, (c,), match="Solo el administrador")


@pytest.mark.parametrize("firma", FUNCIONES + INTERNAS)
def test_sin_anon_ni_public(tx, firma):
    assert uno(tx, "select has_function_privilege('anon', %s, 'execute')", (firma,)) is False
    acl = uno(tx, "select coalesce(proacl::text, '') from pg_proc where oid = %s::regprocedure", (firma,))
    assert "=X/" not in acl.replace("authenticated=X/", "").replace("service_role=X/", "").replace("postgres=X/", "")
    assert uno(tx, "select proconfig::text like '%%search_path%%' from pg_proc where oid = %s::regprocedure", (firma,))


@pytest.mark.parametrize("firma", INTERNAS)
def test_internas_sin_authenticated(tx, firma):
    assert uno(tx, "select has_function_privilege('authenticated', %s, 'execute')", (firma,)) is False


@pytest.mark.parametrize("tabla", ["cargas_pendientes", "cargas_staging"])
def test_staging_con_rls_y_sin_acceso_directo(tx, u, tabla):
    assert uno(tx, "select relrowsecurity from pg_class where oid = %s::regclass", (f"public.{tabla}",))
    for rol in ROLES:
        with tx.transaction():
            falla(tx, u[rol], f"select count(*) from public.{tabla}", exc=psycopg.errors.InsufficientPrivilege)


def test_carga_ventas_reemplaza_el_mes_y_registra(tx, u):
    adm = u["admin"]
    tx.execute("insert into public.ventas (fecha, anio, mes, idcliente, unidades, linea_negocio) values ('2031-01-02', 2031, 1, 'PRUEBA_SQL_VIEJA', 99, 'LlantaCamion')")
    c = iniciar(tx, adm)
    filas = [fila(3, "PRUEBA_SQL_A", 10), fila(4, "PRUEBA_SQL_A", 5, sub="PEQUEÑOS TRANSPORTISTAS"),
             fila(5, "PRUEBA_SQL_B", 7, linea="Rin"), fila(19, "PRUEBA_SQL_B", 3)]
    assert lote(tx, adm, c, filas) == 4
    r = rpc_json(tx, adm, "select public.carga_resumen(%s)", (c,))
    m = r["meses"][0]
    assert (r["renglones"], m["renglones"], m["al"], m["ya_cargado"]) == (4, 4, "2031-01-19", True)
    assert (float(m["piezas_lc"]), float(m["piezas_pilar"])) == (18, 13)
    assert r["clientes_sin_ficha"] == 2
    assert como_uno(tx, adm, "select public.carga_confirmar_mes(%s, 2031, 1)", (c,)) == 4
    assert uno(tx, "select count(*) from public.ventas where anio = 2031 and idcliente = 'PRUEBA_SQL_VIEJA'") == 0
    assert uno(tx, "select sum(unidades) from public.ventas where anio = 2031") == 25
    cerr = rpc_json(tx, adm, "select public.carga_cerrar(%s)", (c,))
    assert cerr["renglones"] == 4
    assert uno(tx, "select renglones from public.cargas where entorno = %s", (f"web:{c}",)) == 4
    assert uno(tx, "select count(*) from public.cargas_staging where carga = %s", (c,)) == 0
    falla(tx, adm, "select public.carga_resumen(%s)", (c,), match="ya se cerró")


def test_no_cierra_con_meses_pendientes(tx, u):
    c = iniciar(tx, u["admin"])
    lote(tx, u["admin"], c, [fila(3, "PRUEBA_SQL_A", 1)])
    falla(tx, u["admin"], "select public.carga_cerrar(%s)", (c,), match="Faltan meses")


def test_lote_maximo_1000(tx, u):
    c = iniciar(tx, u["admin"])
    falla(tx, u["admin"], "select public.carga_lote(%s, %s::jsonb)", (c, json.dumps([fila(1, "X", 1)] * 1001)), match="1,000")


def test_carga_de_otro_admin_no_se_toca(tx, u):
    from utilerias_sql import crear_usuario
    otro = crear_usuario(tx, "admin", nombre="PRUEBA_admin2")
    c = iniciar(tx, u["admin"])
    falla(tx, otro, "select public.carga_resumen(%s)", (c,), match="no existe")


def test_credito_express_exige_fecha_y_reemplaza(tx, u):
    adm = u["admin"]
    falla(tx, adm, "select public.carga_iniciar('credito_express', 'lista.xlsx', null)", match="fecha de la lista")
    c = iniciar(tx, adm, "credito_express", "CRedito_Express_15122031.xlsx", "2031-12-15")
    lote(tx, adm, c, [{"idcliente": "9990001", "cliente": "PRUEBA_SQL", "tipo": "A", "plazo": "30", "limite": 1, "saldo": 2, "vencido": 0},
                      {"idcliente": "9990001", "cliente": "dup"}, {"idcliente": "TOTAL"}])
    assert como_uno(tx, adm, "select public.carga_confirmar_credito(%s)", (c,)) == 1
    assert uno(tx, "select count(*) from public.credito_express") == 1
    assert str(uno(tx, "select fecha_lista from public.credito_express")) == "2031-12-15"
    falla(tx, adm, "select public.carga_confirmar_mes(%s, 2031, 1)", (c,), match="ya se cerró")


def test_tipo_cruzado_rechazado(tx, u):
    c = iniciar(tx, u["admin"])
    falla(tx, u["admin"], "select public.carga_confirmar_credito(%s)", (c,), match="no es de Crédito Express")


def test_no_borra_un_mes_que_no_viene_en_la_carga(tx, u):
    tx.execute("insert into public.ventas (fecha, anio, mes, idcliente, unidades) values ('2031-02-02', 2031, 2, 'PRUEBA_SQL_FEB', 5)")
    c = iniciar(tx, u["admin"])
    lote(tx, u["admin"], c, [fila(3, "PRUEBA_SQL_A", 1)])
    falla(tx, u["admin"], "select public.carga_confirmar_mes(%s, 2031, 2)", (c,), match="no viene en la carga")
    assert tx.execute("select count(*) from public.ventas where anio = 2031 and mes = 2").fetchone()[0] == 1
