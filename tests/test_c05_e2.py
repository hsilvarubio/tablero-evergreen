"""C05-E2 — CRM beta de solo lectura frente al CRM Llyasa (0030, D-87).

Nadie edita clientes ni contactos ni da de alta clientes o prospectos; "Otra persona" vive solo en la interacción; la carga
del CRM desde Admin manda sobre lo editado antes. Todo es sintético dentro de `tx`, que siempre se revierte.
La misma regla por la API real y en pantalla: tests/e2e/test_c05_e2.py.
"""
from __future__ import annotations

import json
import re

import pytest

from test_c02_e6 import iniciar, lote
from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (CIUDAD1, GRANDES, HOMBRES, INSUF, RAISE, ROLES, SUC1, Z1, como_uno, crear_cliente,
                           crear_contacto, crear_prospecto, crear_usuario, crear_zonas, falla, rpc_json, todos,
                           uno, usuarios_por_rol)

C, CTA = "PRUEBA_SQL_L1", "PRUEBA_SQL_LCTA1"
CRM = "crm:PRUEBA_SF_L1:L1"
QUIENES = [*ROLES, "anon"]

LLAMADAS = {
    "editar_cliente(text, jsonb, text)": f"select public.editar_cliente('{C}', '{{\"camiones\": \"9\"}}'::jsonb, null)",
    "guardar_contacto(text, text, jsonb, text)": f"select public.guardar_contacto('{C}', null, '{{\"nombre\": \"PRUEBA X\"}}'::jsonb, null)",
    "baja_contacto(text, text, text)": f"select public.baja_contacto('{C}', '{CRM}', null)",
    "marcar_cambios_enviados(uuid[])": "select public.marcar_cambios_enviados('{}'::uuid[])",
    "conciliar_cambios_crm(boolean)": "select public.conciliar_cambios_crm(true)",
    "catalogos_edicion()": "select public.catalogos_edicion()",
    "puede_editar(text, text)": f"select public.puede_editar('{C}', 'camiones')",
}
ESCRITURAS = {
    "clientes": ("insert into public.clientes (id_crm, cliente) values ('PRUEBA_SQL_L9', 'PRUEBA_X')",
                 f"update public.clientes set camiones = 9 where id_crm = '{C}'",
                 f"delete from public.clientes where id_crm = '{C}'"),
    "contactos_crm": (f"insert into public.contactos_crm (sisflota_folio, cont_folio, cuenta, contacto) values ('PRUEBA_SF_L9', '9', '{CTA}', 'PRUEBA X')",
                      f"update public.contactos_crm set puesto = 'PRUEBA_X' where cuenta = '{CTA}'",
                      f"delete from public.contactos_crm where cuenta = '{CTA}'"),
    "contactos_beta": (f"insert into public.contactos_beta (cuenta, nombre) values ('{CTA}', 'PRUEBA X')",
                       f"update public.contactos_beta set puesto = 'PRUEBA_X' where cuenta = '{CTA}'",
                       f"delete from public.contactos_beta where cuenta = '{CTA}'"),
    "prospectos": ("insert into public.prospectos (empresa, origen, tipo) values ('PRUEBA_SQL_X', 'edn', 'Prospecto')",
                   "update public.prospectos set unidades = 9 where empresa = 'PRUEBA_SQL_LPROS'",
                   "delete from public.prospectos where empresa = 'PRUEBA_SQL_LPROS'"),
    "cambios_crm": (f"insert into public.cambios_crm (id_crm, entidad, campo) values ('{C}', 'cliente', 'camiones')",
                    f"update public.cambios_crm set estado = 'enviado' where id_crm = '{C}'",
                    f"delete from public.cambios_crm where id_crm = '{C}'"),
}
OTRA = {"contacto_nombre": "PRUEBA Otra Persona", "contacto_puesto": "PRUEBA Compras", "contacto_medio": "6620000001"}
COMPLETA = {"tipo": "presencial", "resultado": "con_interlocutor_interesado", **OTRA,
            "siguiente_paso": "Presentación con Héctor Real", "siguiente_fecha": "2099-01-01"}


@pytest.fixture()
def esc(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    crear_cliente(cn, C, CTA, SUC1)
    crear_contacto(cn, CTA, "PRUEBA Laura CRM", "L1")
    pros = crear_prospecto(cn, "PRUEBA_SQL_LPROS", CIUDAD1)
    # Zona directa: recalcular_zonas() recorre todas las ventas de dev y aquí no hace falta.
    cn.execute("update public.clientes set zona = %s where id_crm = %s", (Z1, C))
    cn.execute("update public.prospectos set zona = %s where id = %s", (Z1, pros))
    # Historia de cuando sí se editaba: un contacto de la beta, una sobrescritura y un cambio abierto de cada quien.
    cn.execute("insert into public.contactos_beta (cuenta, nombre, puesto) values (%s, 'PRUEBA Pedro Beta', 'PRUEBA_VIEJO')", (CTA,))
    cn.execute("insert into public.contactos_beta (cuenta, sisflota_folio, cont_folio, nombre, puesto) "
               "values (%s, 'PRUEBA_SF_L1', 'L1', 'PRUEBA Laura Editada', 'PRUEBA_EDITADO')", (CTA,))
    for rol in ROLES:
        cn.execute("insert into public.cambios_crm (id_crm, cuenta, entidad, campo, valor_crm, valor_anterior, valor_nuevo, creado_por, "
                   " creado_en) values (%s, %s, 'cliente', 'cp', '83000', '83000', '83111', %s, now() - interval '1 hour')", (C, CTA, u[rol]))
    cn.execute("update public.clientes set cp = '83111' where id_crm = %s", (C,))
    return cn, u, str(pros)


def _quien(u, quien):
    return {"uid": None, "rol_pg": "anon"} if quien == "anon" else {"uid": u[quien], "rol_pg": "authenticated"}


def _huella(cn):
    """Lo sintético de las cinco tablas; no debe cambiar tras un intento rechazado."""
    return [uno(cn, f"select md5(coalesce(string_agg(t::text, '|' order by t::text), '')) from public.{t} t where {w}") for t, w in (
        ("clientes", "id_crm like 'PRUEBA%'"), ("contactos_crm", "cuenta like 'PRUEBA%'"), ("contactos_beta", "cuenta like 'PRUEBA%'"),
        ("prospectos", "empresa like 'PRUEBA%'"), ("cambios_crm", "id_crm like 'PRUEBA%'"))]


def _registrar(cn, uid, **cambios):
    return rpc_json(cn, uid, "select public.registrar_interaccion(%s::jsonb)", (json.dumps({**COMPLETA, **cambios}),))


# ---------------------------------------------------------------- criterio 1: nadie edita ni da de alta
@pytest.mark.parametrize("quien", QUIENES)
def test_ninguna_funcion_de_edicion_se_puede_llamar(esc, quien):
    cn, u, _ = esc
    antes = _huella(cn)
    for fn, sql in LLAMADAS.items():
        e = falla(cn, exc=INSUF, sql=sql, **_quien(u, quien))
        assert f"function {fn.split('(')[0]}" in str(e), (quien, fn)  # el permiso, no una validación de adentro
    assert _huella(cn) == antes


@pytest.mark.parametrize("fn", LLAMADAS)
def test_funciones_guardadas_pero_sin_permiso(tx, fn):
    """Existen para la integración futura; solo postgres (SQL Editor) las ejecuta."""
    assert uno(tx, "select to_regprocedure(%s) is not null", (f"public.{fn}",)) is True
    con = [r for r in ("anon", "authenticated", "service_role")
           if uno(tx, "select has_function_privilege(%s, %s, 'execute')", (r, f"public.{fn}"))]
    assert con == []


@pytest.mark.parametrize("quien", QUIENES)
@pytest.mark.parametrize("tabla", ESCRITURAS)
def test_nadie_escribe_las_tablas_directo(esc, tabla, quien):
    cn, u, _ = esc
    antes = _huella(cn)
    for sql in ESCRITURAS[tabla]:
        falla(cn, sql=sql, exc=INSUF, **_quien(u, quien))
    assert _huella(cn) == antes


@pytest.mark.parametrize("tabla", ESCRITURAS)
def test_anon_no_lee_las_tablas(esc, tabla):
    cn, *_ = esc
    falla(cn, None, f"select count(*) from public.{tabla}", exc=INSUF, rol_pg="anon")


def test_solo_las_cargas_de_admin_escriben_clientes_y_contactos(tx):
    """Barrido: ninguna otra función que la app pueda llamar escribe las tablas del CRM, prospectos ni contactos_beta."""
    escribe = re.compile(r"\b(insert\s+into|update|delete\s+from|truncate)\s+(only\s+)?(public\.)?"
                         r"(clientes|contactos_crm|contactos_beta|prospectos|cambios_crm)\b", re.I)
    filas = todos(tx, "select p.proname, p.prosrc from pg_proc p where p.pronamespace = 'public'::regnamespace "
                      "and (has_function_privilege('authenticated', p.oid, 'execute') or has_function_privilege('anon', p.oid, 'execute'))")
    abiertas = {n for n, src in filas if escribe.search(src)}
    solo_admin = {n for n, src in filas if "_exigir_admin()" in src or "'admin'" in src}
    assert abiertas <= solo_admin, abiertas - solo_admin
    assert {n for n in abiertas if not n.startswith(("carga_", "recalcular_"))} == set()


@pytest.mark.parametrize("rol", ["edn", "puente", "admin"])
@pytest.mark.parametrize("con_empresa", [False, True])
def test_interaccion_no_da_de_alta_empresas(esc, rol, con_empresa):
    """Ni sola ni acompañada de un cliente que sí existe."""
    cn, u, _ = esc
    antes = _huella(cn)
    p = {**COMPLETA, "nueva": {"nombre": "PRUEBA_SQL_Alta", "ciudad": CIUDAD1, "subsegmento": GRANDES}, "unidades": 30}
    if con_empresa:
        p["id_crm"] = C
    falla(cn, u[rol], "select public.registrar_interaccion(%s::jsonb)", (json.dumps(p),), exc=RAISE, match="no se dan de alta empresas")
    assert _huella(cn) == antes
    assert uno(cn, "select count(*) from public.cuentas where nombre = 'PRUEBA_SQL_Alta'") == 0
    assert uno(cn, "select count(*) from public.interacciones where usuario_id = %s", (u[rol],)) == 0


def test_interaccion_sin_empresa_no_guarda(esc):
    cn, u, _ = esc
    falla(cn, u["edn"], "select public.registrar_interaccion(%s::jsonb)", (json.dumps(COMPLETA),))
    assert uno(cn, "select count(*) from public.interacciones where usuario_id = %s", (u["edn"],)) == 0


# ---------------------------------------------------------------- criterio 2: "Otra persona"
@pytest.mark.parametrize("destino", ["cliente", "prospecto"])
@pytest.mark.parametrize("rol", ["edn", "puente", "admin"])
def test_otra_persona_solo_en_la_interaccion_y_abre_expediente(esc, rol, destino):
    cn, u, pros = esc
    antes = _huella(cn)
    r = _registrar(cn, u[rol], **({"id_crm": C} if destino == "cliente" else {"prospecto_id": pros}))
    fila = cn.execute("select contacto_nombre, contacto_puesto, contacto_medio, marca_primer_contacto from public.interacciones where id = %s",
                      (r["interaccion_id"],)).fetchone()
    assert fila == (*OTRA.values(), True)
    assert _huella(cn) == antes  # ni contactos_beta, ni contactos_crm, ni clientes, ni prospectos, ni cambios_crm
    assert r["primer_contacto"] is True
    assert cn.execute("select etapa::text, estado::text from public.expedientes where id = %s", (r["expediente_id"],)).fetchone() == \
        ("por_tomar", "activo")
    assert uno(cn, "select count(*) from public.expediente_eventos where expediente_id = %s and evento = 'creado'", (r["expediente_id"],)) == 1


@pytest.mark.parametrize("cambios, falta", [
    ({"contacto_nombre": " "}, "el nombre del contacto"), ({"contacto_puesto": ""}, "el puesto del contacto"),
    ({"siguiente_paso": None, "siguiente_fecha": None}, "el siguiente paso")])
def test_otra_persona_incompleta_registra_y_no_abre(esc, cambios, falta):
    cn, u, _ = esc
    r = _registrar(cn, u["edn"], id_crm=C, **cambios)
    assert r["interaccion_id"] and r["expediente_id"] is None and r["faltan_expediente"] == [falta]


def test_otra_persona_no_abre_si_el_subsegmento_no_abre(esc):
    """D-15 sigue igual."""
    cn, u, _ = esc
    pid = crear_prospecto(cn, "PRUEBA_SQL_LHC", CIUDAD1, subsegmento=HOMBRES)
    r = _registrar(cn, u["edn"], prospecto_id=str(pid))
    assert r["interaccion_id"] and r["expediente_id"] is None and "no abre expediente" in r["motivo_expediente"]


# ---------------------------------------------------------------- la ficha y la lista de contactos: como vienen del CRM
@pytest.mark.parametrize("rol", ROLES)
def test_ficha_solo_trae_contactos_del_crm(esc, rol):
    cn, u, _ = esc
    if rol == "edn":
        _registrar(cn, u["edn"], id_crm=C)  # "Otra persona" tampoco entra a la ficha
    f = rpc_json(cn, u[rol], "select public.ficha_cliente_v2(%s, null)", (C,))
    assert [(k["id"], k["origen"], k["nombre"], k["puesto"]) for k in f["contactos"]] == [(CRM, "crm", "PRUEBA Laura CRM", "PRUEBA_PUESTO")]


def test_interaccion_ofrece_los_del_crm_y_los_de_interacciones_previas(esc):
    cn, u, _ = esc
    ctx = lambda: {(k["nombre"], k["puesto"], k["origen"]) for k in  # noqa: E731
                   rpc_json(cn, u["edn"], "select public.contexto_interaccion(%s, null)", (C,))["contactos"]}
    assert ctx() == {("PRUEBA Laura CRM", "PRUEBA_PUESTO", "crm")}
    _registrar(cn, u["edn"], id_crm=C)
    assert ctx() == {("PRUEBA Laura CRM", "PRUEBA_PUESTO", "crm"), (OTRA["contacto_nombre"], OTRA["contacto_puesto"], "interaccion")}


# ---------------------------------------------------------------- cambios_crm: historia, solo admin
@pytest.mark.parametrize("rol", ROLES)
def test_historia_de_cambios_solo_la_lee_admin(esc, rol):
    """Cada rol hizo un cambio: ya ni siquiera ve el suyo."""
    cn, u, _ = esc
    n = como_uno(cn, u[rol], "select count(*) from public.cambios_crm where id_crm = %s", (C,))
    assert n == (len(ROLES) if rol == "admin" else 0)
    if rol != "admin":
        falla(cn, u[rol], "select public.cambios_por_impactar('{}'::jsonb)", exc=RAISE, match="administrador")


def test_admin_dado_de_baja_no_lee_la_historia(esc):
    cn, *_ = esc
    baja = crear_usuario(cn, "admin", nombre="PRUEBA_SQL admin baja", activo=False)
    assert como_uno(cn, baja, "select count(*) from public.cambios_crm") == 0


# ---------------------------------------------------------------- criterio 3: la carga del CRM desde Admin
def _paso(cn, uid, fn, c):
    return rpc_json(cn, uid, f"select public.{fn}(%s)", (c,))


def test_carga_del_crm_manda_sobre_lo_editado(esc):
    """El cp se editó antes (83111) y sigue abierto en la historia; el archivo trae 83000: queda 83000, sin conciliar."""
    cn, u, _ = esc
    adm = u["admin"]
    historia = _huella(cn)[4]
    c = iniciar(cn, adm, "clientes", "PRUEBA_CRM.xlsx", uno(cn, "select public.hoy_negocio()"))
    base = {"segmento": "TYCMORS", "subsegmento": GRANDES, "sucursal": SUC1, "parque_vehicular": 60, "camiones": 5}
    lote(cn, adm, c, [{"id_crm": C, "cuenta": CTA, "cliente": "PRUEBA_SQL L1", "cp": "83000", **base},
                      {"id_crm": "PRUEBA_SQL_L2", "cuenta": "PRUEBA_SQL_LCTA2", "cliente": "PRUEBA_SQL L2", "cp": "83002", **base}])
    res = _paso(cn, adm, "carga_resumen_clientes", c)
    assert (res["en_archivo"], res["nuevos"]) == (2, 1) and "conciliacion" not in res
    while _paso(cn, adm, "carga_confirmar_clientes", c):
        pass
    con = _paso(cn, adm, "carga_conciliar_clientes", c)
    assert set(con) == {"ausentes_marcados", "por_recalcular"}
    while _paso(cn, adm, "carga_recalcular_clientes", c):
        pass
    assert _paso(cn, adm, "carga_cerrar_clientes", c)["renglones"] == 2
    filas = {r[0]: r[1:] for r in todos(cn, "select id_crm, cp, zona, potencial_llantas_mes::float from public.clientes "
                                            "where id_crm in (%s, 'PRUEBA_SQL_L2')", (C,))}
    assert filas == {C: ("83000", Z1, 50.0), "PRUEBA_SQL_L2": ("83002", Z1, 50.0)}
    assert _huella(cn)[4] == historia  # la historia se conserva tal cual
    f = rpc_json(cn, u["edn"], "select public.ficha_cliente_v2(%s, null)", (C,))
    assert f["cp"] == "83000" and [k["id"] for k in f["contactos"]] == [CRM]


@pytest.mark.parametrize("rol", [r for r in ROLES if r != "admin"])
def test_carga_del_crm_solo_admin(esc, rol):
    cn, u, _ = esc
    falla(cn, u[rol], "select public.carga_iniciar('clientes', 'PRUEBA.xlsx', public.hoy_negocio())", match="Solo el administrador")


def test_script_de_carga_no_concilia():
    from pathlib import Path

    assert "conciliar_cambios_crm" not in (Path(__file__).resolve().parents[1] / "scripts" / "cargar_datos.py").read_text(encoding="utf-8")
