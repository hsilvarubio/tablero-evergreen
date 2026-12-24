"""C02-E2 — Tablero v2 contra la meta y las 3 fuentes (D-38, D-40 a D-49, D-59, D-25).

Dev YA tiene datos reales (ventas sep–dic 2026 al 16 dic, cuentas_base, regiones, metas_fuente, metas_detalle).
Los controles con datos reales saltan si dev no tiene diciembre 2026. Todo lo sintético vive dentro de `tx`
(siempre se revierte) y lleva prefijo PRUEBA_SQL_. Ninguna venta sintética cambia la fecha de última venta.
"""
from __future__ import annotations

import datetime as dt
import json

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    GRANDES, INSUF, LLAVES_SENSIBLES, ROLES, ROLES_MARGEN, SUC1, Z1, Z2,
    como_todos, como_uno, crear_cliente, crear_cuenta, crear_expediente, crear_interaccion, crear_usuario,
    crear_zonas, falla, llaves_recursivas, rpc_json, todos, uno, usuarios_por_rol,
)

ROLES_SIN_MARGEN = [r for r in ROLES if r not in ROLES_MARGEN]
FUNCIONES_INVOKER = {
    "public.cierre_estimado(numeric, int, int, date)": "select public.cierre_estimado(1, 2026, 12, '2026-12-16')",
    "public.dias_habiles(int, int, date)": "select public.dias_habiles(2026, 12)",
    "public.config_num(text)": "select public.config_num('margen_objetivo')",
    "public.config_fecha(text)": "select public.config_fecha('fecha_corte_base')",
}


# ---------------------------------------------------------------- utilerías locales
def _tablero(cn, uid, filtros: dict | None = None):
    return rpc_json(cn, uid, "select public.tablero_resumen(%s::jsonb)", (json.dumps(filtros or {}),))


def _su_json(cn, sql: str, params=None):
    v = uno(cn, sql, params)
    return json.loads(v) if isinstance(v, str) else v


def _venta(cn, idcliente: str, fecha: str, unidades: float, zona: str | None = None, sucursal: str = SUC1,
           subsegmento: str = GRANDES, segmento: str = "TYCMORS") -> int:
    return uno(cn,
               "insert into public.ventas (fecha, anio, mes, idcliente, cliente, segmento, subsegmento, linea_negocio, "
               " familia, sucursal, venta, utilidad_bruta, unidades, zona) "
               "select d, extract(year from d)::int, extract(month from d)::int, %s, 'PRUEBA cliente', %s, %s, "
               " 'LlantaCamion', 'PRUEBA_FAM', %s, 1000, 100, %s, %s from (select %s::date as d) x returning id",
               (idcliente, segmento, subsegmento, sucursal, unidades, zona, fecha))


def _hay_diciembre_real(cn) -> None:
    n = uno(cn, "select count(*) from public.ventas where anio = 2026 and mes = 12 and idcliente not like 'PRUEBA%%'")
    if not n:
        pytest.skip("Sin ventas reales de diciembre 2026 en dev")


def _fuentes(res) -> dict:
    return {f["fuente"]: f for f in res["pilar"]["fuentes"]}


@pytest.fixture()
def usuarios(tx):
    cn = tx
    crear_zonas(cn)
    return cn, usuarios_por_rol(cn)


# ================================================================ 1. controles con datos reales (D-39, D-40, D-41, D-44)
def test_control_real_diciembre(usuarios):
    """Contra lo que haya cargado, sin fecha fija (C04-E5)."""
    cn, u = usuarios
    _hay_diciembre_real(cn)
    r = _tablero(cn, u["direccion"])
    al, total, _ = todos(cn, "select max(v.fecha)::text, sum(v.unidades)::float8, coalesce(sum(v.unidades) filter (where v.segmento = 'TYCMORS' "
                      "and s.cuenta_meta), 0)::float8 from public.ventas v left join public.subsegmentos s on s.subsegmento = v.subsegmento "
                      "where v.anio = 2026 and v.mes = 12 and v.linea_negocio = 'LlantaCamion'")[0]
    if uno(cn, "select max(fecha)::text from public.ventas") != uno(
            cn, "select max(fecha)::text from public.ventas where anio = 2026 and mes = 12"):
        pytest.skip("Diciembre 2026 ya no es el último mes cargado")
    dia = dt.date.fromisoformat(r["datos_al"])
    assert r["datos_al"] >= al and (r["anio"], r["mes"]) == (2026, 12)
    inhabiles = {f for (f,) in todos(cn, "select fecha from public.dias_inhabiles")}
    habiles = [d for d in (dt.date(2026, 12, n) for n in range(1, 32)) if d.isoweekday() != 7 and d not in inhabiles]
    assert r["dias_habiles"] == len(habiles) and r["dia_habil"] == sum(d <= dia for d in habiles)
    t = r["total"]
    assert t["meta_mes"] == 7000 and t["meta_aplica"] is True
    assert float(t["kpi"]["llantas"]) == total
    assert abs(float(t["kpi"]["cierre"]) - total / r["dia_habil"] * r["dias_habiles"]) <= 0.5  # entero más cercano


def test_suma_fuentes_mas_otros_igual_total(usuarios):
    cn, u = usuarios
    _hay_diciembre_real(cn)
    r = _tablero(cn, u["direccion"])
    f = _fuentes(r)
    assert set(f) == {"F1", "F2", "F3"}
    suma_f = sum(float(f[k]["piezas"]) for k in ("F1", "F2", "F3"))
    # Otros desde la vista (superusuario) y desde controles_fuentes() como admin: deben coincidir.
    otros_vista = float(uno(cn, "select coalesce(sum(unidades), 0) from public.v_ventas_fuente "
                                "where anio = 2026 and mes = 12 and fuente = 'OTROS'"))
    ctrl = [m for m in rpc_json(cn, u["admin"], "select public.controles_fuentes()") if (m["anio"], m["mes"]) == (2026, 12)]
    assert len(ctrl) == 1
    assert float(ctrl[0]["OTROS"]) == otros_vista
    assert abs(suma_f + otros_vista - float(r["total"]["kpi"]["llantas"])) < 0.001
    for k in ("F1", "F2", "F3"):
        assert float(f[k]["piezas"]) == float(ctrl[0][k]), k


# ================================================================ 2. cierre estimado (D-41)
def test_cierre_mes_completo_devuelve_real(tx):
    cn = tx
    assert uno(cn, "select public.cierre_estimado(1234, 2026, 11, '2026-12-16')") == 1234
    assert uno(cn, "select public.cierre_estimado(1234, 2026, 12, '2026-12-31')") == 1234


def test_cierre_mes_sin_datos_es_null(tx):
    cn = tx
    assert uno(cn, "select public.cierre_estimado(1234, 2027, 1, '2026-12-16')") is None
    assert uno(cn, "select public.cierre_estimado(null, 2026, 12, '2026-12-16')") is None
    assert uno(cn, "select public.cierre_estimado(1234, 2026, 12, null)") is None
    # 1 ene 2027 es inhábil: cero días hábiles transcurridos -> null (no división entre cero).
    assert uno(cn, "select public.cierre_estimado(10, 2027, 1, '2027-01-01')") is None


def test_cierre_mes_parcial_formula(tx):
    cn = tx
    assert uno(cn, "select public.cierre_estimado(3463, 2026, 12, '2026-12-16')") == round(3463 / 14 * 25) == 6184
    assert uno(cn, "select public.cierre_estimado(0, 2026, 12, '2026-12-16')") == 0


def test_cierre_respeta_dias_inhabiles(tx):
    cn = tx
    cn.execute("insert into public.dias_inhabiles (fecha, motivo) values ('2026-12-10', 'PRUEBA_SQL inhábil')")
    assert uno(cn, "select public.cierre_estimado(3463, 2026, 12, '2026-12-16')") == round(3463 / 13 * 24)


def test_cierre_como_usuario_autenticado(usuarios):
    """SECURITY INVOKER: corre con los privilegios del usuario y da el mismo resultado."""
    cn, u = usuarios
    for r in ROLES:
        assert como_uno(cn, u[r], "select public.cierre_estimado(3463, 2026, 12, '2026-12-16')") == 6184, r


# ================================================================ 3. D-49: cuentas base fuera del embudo
@pytest.fixture()
def embudo_base(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    return cn, u


def _con_credito(cn, u, id_crm: str) -> None:
    """Liga la ficha al EDN por Abreviacion (D-66). Con su interacción, la cuenta es de F2 (D-82)."""
    cn.execute("insert into public.edn_abreviacion (abreviacion, perfil_id) values ('PRUEBA_SQL_E2', %s) "
               "on conflict (abreviacion) do nothing", (u["edn"],))
    cn.execute("update public.clientes set abreviacion = 'PRUEBA_SQL_E2' where id_crm = %s", (id_crm,))


def _interaccion_en(cn, k, usuario, fecha: str) -> None:
    cn.execute("insert into public.interacciones (cuenta_id, usuario_id, fecha, tipo, resultado, marca_primer_contacto) "
               "values (%s, %s, %s::date, 'presencial', 'sin_contacto', true)", (k, usuario, fecha))


def _cuenta_completa(cn, u, sufijo: str, en_base: bool, credito: bool = True):
    """Cliente + cuenta operativa en Z1 con interacción, compra de Llanta Camión y expediente incorporado (5 dic 2026).
    Desde dic 2026 las ganadas de F2 exigen la compra en ventas y el crédito a un EDN (D-82)."""
    id_crm, cuenta = f"PRUEBA_SQL_CRM_{sufijo}", f"PRUEBA_SQL_CTA_{sufijo}"
    crear_cliente(cn, id_crm, cuenta, SUC1)
    if en_base:
        cn.execute("insert into public.cuentas_base (idcliente, segmento, origen) values (%s, 'TYCMORS', 'ventas')",
                   (cuenta,))
    k = crear_cuenta(cn, f"PRUEBA_SQL_K_{sufijo}", Z1, edn_id=u["edn"], id_crm=id_crm)
    if credito:
        _con_credito(cn, u, id_crm)
    _interaccion_en(cn, k, u["edn"], "2026-12-04")
    _venta(cn, cuenta, "2026-12-05", 5, zona=Z1)
    crear_expediente(cn, k, u["edn"], "incorporado", campos_sql={"primera_compra": "date '2026-12-05'"})
    return k


def _conteos(emb) -> dict:
    return {c: emb[c] for c in ("con_interaccion", "propuesta", "ganadas", "incorporadas")}


def test_d49_cuenta_base_no_entra_al_embudo(embudo_base):
    cn, u = embudo_base
    antes = _conteos(rpc_json(cn, u["direccion"], "select public.embudo(%s, null)", (Z1,)))
    _cuenta_completa(cn, u, "BASE", en_base=True)
    con_base = rpc_json(cn, u["direccion"], "select public.embudo(%s, null)", (Z1,))
    assert con_base["solo_no_base"] is True
    assert _conteos(con_base) == antes
    _cuenta_completa(cn, u, "NUEVA", en_base=False)
    con_nueva = _conteos(rpc_json(cn, u["direccion"], "select public.embudo(%s, null)", (Z1,)))
    assert con_nueva == {c: v + 1 for c, v in antes.items()}
    # D-82: sin crédito a un EDN suma en todo el embudo menos en ganadas.
    _cuenta_completa(cn, u, "SINCRED", en_base=False, credito=False)
    sin_credito = _conteos(rpc_json(cn, u["direccion"], "select public.embudo(%s, null)", (Z1,)))
    assert sin_credito == {c: v + (0 if c == "ganadas" else 1) for c, v in con_nueva.items()}


def test_d49_cuenta_base_no_entra_a_ganadas_acum(embudo_base):
    cn, u = embudo_base
    filtro = {"zona": Z1, "anio": 2026, "mes": 12}
    antes = _tablero(cn, u["direccion"], filtro)["pilar"]
    _cuenta_completa(cn, u, "BASE", en_base=True)
    con_base = _tablero(cn, u["direccion"], filtro)["pilar"]
    assert con_base["ganadas_acum"] == antes["ganadas_acum"]
    assert _conteos(con_base["embudo"]) == _conteos(antes["embudo"])
    _cuenta_completa(cn, u, "NUEVA", en_base=False)
    con_nueva = _tablero(cn, u["direccion"], filtro)["pilar"]
    assert con_nueva["ganadas_acum"] == antes["ganadas_acum"] + 1
    assert con_nueva["embudo"]["ganadas"] == antes["embudo"]["ganadas"] + 1


def test_d49_embudo_edn_tampoco_cuenta_base(embudo_base):
    cn, u = embudo_base
    antes = _conteos(rpc_json(cn, u["edn"], "select public.embudo()"))
    _cuenta_completa(cn, u, "BASE", en_base=True)
    assert _conteos(rpc_json(cn, u["edn"], "select public.embudo()")) == antes


# ================================================================ 4. D-25: margen
@pytest.mark.parametrize("rol", ROLES_SIN_MARGEN)
def test_sin_margen_no_recibe_llaves_sensibles(usuarios, rol):
    cn, u = usuarios
    res = _tablero(cn, u[rol])
    assert "margen_objetivo" not in res
    fugas = llaves_recursivas(res) & LLAVES_SENSIBLES
    assert not fugas, fugas
    # Bloques revisados uno por uno (deben existir para que la prueba tenga sentido).
    if rol == "edn":
        assert res.get("zona_sin_asignar") is not True
    for bloque in (res["total"], res["pilar"]["fuentes"], res["pilar"]["mezcla"], res["pilar"]["subsegmentos"],
                   res["edn"]):
        assert not (llaves_recursivas(bloque) & LLAVES_SENSIBLES)
    assert res["margen_visible"] is False


def test_edn_con_datos_reales_no_recibe_margen(tx):
    """EDN sintético en una zona real con ventas de diciembre: la respuesta trae datos y nada de margen."""
    cn = tx
    zona = uno(cn, "select zona from public.ventas where anio = 2026 and mes = 12 and zona is not null "
                   "and idcliente not like 'PRUEBA%%' group by zona order by sum(unidades) desc limit 1")
    if zona is None:
        pytest.skip("Sin ventas reales con zona en diciembre 2026")
    edn = crear_usuario(cn, "edn", zona=zona, nombre="PRUEBA_SQL_EDN_REAL")
    res = _tablero(cn, edn)
    assert float(res["total"]["kpi"]["llantas"]) > 0
    assert not (llaves_recursivas(res) & LLAVES_SENSIBLES)
    assert len(res["edn"]) == 1 and res["edn"][0]["id"] == str(edn)
    assert res["edn"][0]["mes"] is not None
    assert not (llaves_recursivas(res["edn"][0]["mes"]) & LLAVES_SENSIBLES)


@pytest.mark.parametrize("rol", ROLES_MARGEN)
def test_roles_con_margen_reciben_objetivo(usuarios, rol):
    cn, u = usuarios
    res = _tablero(cn, u[rol])
    assert float(res["margen_objetivo"]) == 11.0
    assert res["margen_visible"] is True


@pytest.mark.parametrize("rol", ROLES)
def test_configuracion_margen_objetivo_por_rol(usuarios, rol):
    cn, u = usuarios
    claves = {r[0] for r in como_todos(cn, u[rol], "select clave from public.configuracion")}
    assert {"llantas_por_camion_anio", "fecha_corte_base", "cuentas_f2_mes"} <= claves
    assert ("margen_objetivo" in claves) == (rol in ROLES_MARGEN)
    # config_num es SECURITY INVOKER: sin margen, el objetivo llega null.
    v = como_uno(cn, u[rol], "select public.config_num('margen_objetivo')")
    assert (v is not None) == (rol in ROLES_MARGEN)


# ================================================================ 5. clientes_ant por fuente (D-43)
def test_clientes_ant_cero_si_la_fuente_no_tuvo_clientes(usuarios):
    cn, u = usuarios
    if not uno(cn, "select exists (select 1 from public.ventas where anio = 2026 and mes = 11)"):
        pytest.skip("Sin ventas de noviembre 2026 en dev")
    crear_cliente(cn, "PRUEBA_SQL_CRM_ANT", "PRUEBA_SQL_CLI_ANT", SUC1)       # con crédito, para que sea F2 (D-82)
    _con_credito(cn, u, "PRUEBA_SQL_CRM_ANT")
    _interaccion_en(cn, crear_cuenta(cn, "PRUEBA_SQL_K_ANT", Z1, id_crm="PRUEBA_SQL_CRM_ANT"), u["edn"], "2026-12-02")
    _venta(cn, "PRUEBA_SQL_CLI_ANT", "2026-12-03", 5, zona=Z1)
    res = _tablero(cn, u["direccion"], {"zona": Z1, "anio": 2026, "mes": 12})
    f = _fuentes(res)
    for k in ("F1", "F2", "F3"):
        assert f[k]["clientes_ant"] == 0, (k, f[k]["clientes_ant"])
    assert f["F2"]["clientes"] == 1 and float(f["F2"]["piezas"]) == 5


def test_clientes_ant_null_si_el_mes_anterior_no_existe(usuarios):
    cn, u = usuarios
    # Con la serie completa (desde ene 2025), el primer mes cargado es el que no tiene mes anterior.
    anio, mes = cn.execute("select anio, mes from public.ventas order by anio, mes limit 1").fetchone()
    res = _tablero(cn, u["direccion"], {"anio": anio, "mes": mes})
    assert all(x["clientes_ant"] is None for x in res["pilar"]["fuentes"])
    assert res["total"]["anterior"]["hay_dato"] is False


# ================================================================ 6. filtro de lugar (meta no aplica)
def test_filtro_zona_sin_meta(usuarios):
    cn, u = usuarios
    res = _tablero(cn, u["direccion"], {"zona": Z1})
    assert res["total"]["meta_aplica"] is False
    for f in res["pilar"]["fuentes"]:
        assert f["meta"] is None and f["meta_clientes"] is None, f["fuente"]
        assert all(m["meta"] is None for m in f["meses"]), f["fuente"]
    assert all(s["meta"] is None for s in res["pilar"]["subsegmentos"])


def test_sin_filtro_meta_de_fuentes_presente(usuarios):
    cn, u = usuarios
    mf = dict(todos(cn, "select fuente, piezas from public.metas_fuente where anio = 2026 and mes = 12"))
    if not mf:
        pytest.skip("Sin metas_fuente de dic 2026 en dev")
    res = _tablero(cn, u["direccion"], {"anio": 2026, "mes": 12})
    assert res["total"]["meta_aplica"] is True
    f = _fuentes(res)
    for k, piezas in mf.items():
        assert f[k]["meta"] == piezas, k
    assert f["F2"]["meta_clientes"] == 15


def test_edn_siempre_con_filtro_de_su_zona(usuarios):
    """El EDN tiene zona forzada: las metas nacionales no le aplican."""
    cn, u = usuarios
    res = _tablero(cn, u["edn"], {"zona": Z2})
    assert res["total"]["meta_aplica"] is False
    assert all(f["meta"] is None for f in res["pilar"]["fuentes"])


# ================================================================ 7. desempeño por EDN (D-48)
def test_desempeno_edn_mes_con_meta(tx):
    cn = tx
    filas = todos(cn, "select clave, piezas, cuentas from public.metas_detalle where tipo = 'edn' and anio = 2026 and mes = 12")
    inc_f2 = uno(cn, "select incremento from public.metas_fuente where fuente = 'F2' and anio = 2026 and mes = 12")
    if not filas or inc_f2 is None:
        pytest.skip("Sin metas de dic 2026 en dev")
    zona = filas[0][0]
    edn = crear_usuario(cn, "edn", zona=zona, nombre="PRUEBA_SQL_EDN_META")
    res = rpc_json(cn, edn, "select public.desempeno_edn(2026, null, 12)")
    assert len(res) == 1 and res[0]["zona"] == zona
    m = res[0]["mes"]
    assert m["meta_cuentas"] == 3
    assert m["meta_piezas"] == round(inc_f2 / 5)
    piezas_f2 = float(uno(cn, "select coalesce(sum(unidades), 0) from public.v_ventas_fuente "
                              "where fuente = 'F2' and zona = %s and anio = 2026 and mes = 12", (zona,)))
    assert float(m["piezas"]) == piezas_f2
    assert m["cierre"] is not None and float(m["cierre"]) == round(piezas_f2 / 14 * 25)


def test_desempeno_edn_todas_las_zonas_con_meta(tx):
    """Cada zona de EDN tiene su meta de dic 2026: 3 cuentas y la quinta parte de F2."""
    cn = tx
    inc_f2 = uno(cn, "select incremento from public.metas_fuente where fuente = 'F2' and anio = 2026 and mes = 12")
    if inc_f2 is None:
        pytest.skip("Sin metas de dic 2026 en dev")
    filas = todos(cn, "select clave, piezas, cuentas from public.metas_detalle where tipo = 'edn' and anio = 2026 and mes = 12")
    assert filas
    for clave, piezas, cuentas in filas:
        assert (piezas, cuentas) == (round(inc_f2 / 5), 3), clave


def test_tablero_trae_bloque_mes_del_edn(usuarios):
    cn, u = usuarios
    res = _tablero(cn, u["direccion"], {"anio": 2026, "mes": 12})
    propio = [e for e in res["edn"] if e["id"] == str(u["edn"])]
    assert len(propio) == 1
    assert set(propio[0]["mes"]) >= {"cuentas_nuevas", "meta_cuentas", "piezas", "meta_piezas", "cierre", "cuentas_anio"}


# ================================================================ 8. seguridad de las funciones invoker
@pytest.mark.parametrize("firma", list(FUNCIONES_INVOKER))
def test_funciones_invoker_sin_anon(tx, firma):
    cn = tx
    assert uno(cn, "select has_function_privilege('anon', %s, 'execute')", (firma,)) is False
    assert uno(cn, "select has_function_privilege('authenticated', %s, 'execute')", (firma,)) is True
    assert uno(cn, "select prosecdef from pg_proc where oid = %s::regprocedure", (firma,)) is False
    falla(cn, None, FUNCIONES_INVOKER[firma], exc=INSUF, rol_pg="anon")


@pytest.mark.parametrize("firma", ["public.tablero_resumen(jsonb)", "public.embudo(text, uuid)",
                                   "public.desempeno_edn(int, int, int)"])
def test_funciones_tablero_sin_anon(tx, firma):
    cn = tx
    assert uno(cn, "select has_function_privilege('anon', %s, 'execute')", (firma,)) is False
    assert uno(cn, "select prosecdef from pg_proc where oid = %s::regprocedure", (firma,)) is True
    cfg = uno(cn, "select array_to_string(proconfig, ',') from pg_proc where oid = %s::regprocedure", (firma,))
    assert cfg and "search_path=" in cfg


@pytest.mark.parametrize("firma", ["public._es_cuenta_base(uuid)", "public._f2_nuevas()"])
def test_funciones_internas_sin_ejecucion(tx, firma):
    cn = tx
    for r in ("anon", "authenticated"):
        assert uno(cn, "select has_function_privilege(%s, %s, 'execute')", (r, firma)) is False, r


def test_tablero_usuario_inactivo_falla(tx):
    cn = tx
    crear_zonas(cn)
    inactivo = crear_usuario(cn, "direccion", activo=False)
    falla(cn, inactivo, "select public.tablero_resumen('{}'::jsonb)", match="sesión no válida")


# ================================================================ 9. encabezado y forma del día a día
def test_dias_del_mes_y_habiles(usuarios):
    cn, u = usuarios
    res = _tablero(cn, u["direccion"], {"anio": 2026, "mes": 12})
    for f in res["pilar"]["fuentes"]:
        assert len(f["dias"]) == 31
        assert sum(1 for d in f["dias"] if d["habil"]) == 25
        assert len(f["meses"]) == 12
        assert (f["meses"][-1]["anio"], f["meses"][-1]["mes"]) == (2026, 12)
    dias = {d["fecha"]: d["habil"] for d in res["pilar"]["fuentes"][0]["dias"]}
    assert dias["2026-12-25"] is False and dias["2026-12-06"] is False and dias["2026-12-07"] is True


def test_mezcla_por_familia(usuarios):
    cn, u = usuarios
    _venta(cn, "PRUEBA_SQL_MEZ", "2026-12-03", 7, zona=Z1)
    cn.execute("update public.ventas set familia = 'HANKOOK AH35' where idcliente = 'PRUEBA_SQL_MEZ'")
    _venta(cn, "PRUEBA_SQL_MEZ2", "2026-12-04", 4, zona=Z1)
    cn.execute("update public.ventas set familia = 'GOODYEAR' where idcliente = 'PRUEBA_SQL_MEZ2'")
    _venta(cn, "PRUEBA_SQL_MEZ3", "2026-12-04", 2, zona=Z1)
    res = _tablero(cn, u["direccion"], {"zona": Z1, "anio": 2026, "mes": 12})
    mz = res["pilar"]["mezcla"]
    assert (float(mz["hankook"]), float(mz["goodyear"]), float(mz["economica"])) == (7, 4, 2)


def test_datos_al_no_cambia_por_periodo(usuarios):
    cn, u = usuarios
    a = _tablero(cn, u["direccion"])
    b = _tablero(cn, u["direccion"], {"anio": 2026, "mes": 11})
    if a.get("sin_datos"):
        pytest.skip("Dev sin ventas")
    assert a["datos_al"] == b["datos_al"]
    assert b["dia_habil"] == b["dias_habiles"]  # mes cerrado: todos los días hábiles transcurridos
    assert dt.date.fromisoformat(a["datos_al"]) >= dt.date(2026, 11, 30)
