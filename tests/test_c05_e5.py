"""C05-E5 — Tablas y RPC del chat (0033; D-88, D-91, D-92, D-93).

Todo es sintético dentro de `tx`, que siempre se revierte. La Edge Function se prueba en tests/e2e/test_c05_preguntar.py.
"""
from __future__ import annotations

import json
import uuid

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import INSUF, MIGRACIONES, RAISE, ROLES, como, como_filas, como_todos, como_uno, crear_usuario, falla, falla_su, rpc_json, todos, uno

SQL_0033 = (MIGRACIONES / "0033_c05_chat.sql").read_text(encoding="utf-8")
ROLES_CHAT = {"admin", "direccion", "comercial", "puente"}
TABLAS = ["chat_usuarios", "chat_conversaciones", "chat_mensajes", "chat_bitacora"]
QUIENES = [*ROLES, "anon"]
RESP = {"conclusion": "PRUEBA conclusión", "cifras": [], "como_lo_calcule": "PRUEBA"}
CIERRE = {"consultas": [{"sql": "select 1", "renglones": 1, "truncado": False, "ms": 5, "error": None},
                        {"sql": "select mal", "renglones": None, "truncado": False, "ms": 2, "error": "PRUEBA falla"}],
          "modelo": "prueba-modelo", "tokens_entrada": 1000, "tokens_salida": 200, "tokens_cache_escritura": 30, "tokens_cache_lectura": 4000,
          "costo_usd": 0.01234, "duracion_ms": 4321}


@pytest.fixture()
def esc(tx):
    """Los 7 roles; `direccion` (A) y `comercial` (B) están en la lista. Los límites quedan en valores conocidos."""
    u = {r: crear_usuario(tx, r) for r in ROLES}
    tx.execute("insert into public.chat_usuarios (perfil_id) values (%s), (%s)", (u["direccion"], u["comercial"]))
    _conf(tx, "chat_activo", "true")
    _conf(tx, "chat_limite_diario", "40")
    return tx, u, u["direccion"], u["comercial"]


def _conf(cn, clave, valor):
    assert cn.execute("update public.configuracion set valor = %s where clave = %s", (valor, clave)).rowcount == 1


def iniciar(cn, perfil, pregunta="PRUEBA ¿cuánto vendimos?", conv=None):
    with como(cn, None, "service_role"):
        return uno(cn, "select public.chat_iniciar(%s, %s, %s)", (perfil, conv, pregunta))


def terminar(cn, bitacora, **p):
    with como(cn, None, "service_role"):
        return uno(cn, "select public.chat_terminar(%s, %s::jsonb)", (bitacora, json.dumps(p)))


def turno(cn, perfil, pregunta="PRUEBA ¿cuánto vendimos?", conv=None):
    r = iniciar(cn, perfil, pregunta, conv)
    assert r["codigo"] == 200, r
    return r["bitacora"], terminar(cn, r["bitacora"], respuesta=RESP, **CIERRE)


def _n(cn, tabla="chat_bitacora"):
    return uno(cn, f"select count(*) from public.{tabla}")


def _rechaza(cn, codigo, perfil, *a, **k):
    """No procede: el código esperado, solo {codigo, mensaje} y nada en la bitácora."""
    antes = _n(cn)
    r = iniciar(cn, perfil, *a, **k)
    assert r["codigo"] == codigo and set(r) == {"codigo", "mensaje"} and r["mensaje"].strip()
    assert _n(cn) == antes
    return r["mensaje"]


# ================================================================ chat_iniciar: quién y cuándo
@pytest.mark.parametrize("rol", ROLES)
def test_fuera_de_la_lista_no_entra_ningun_rol(esc, rol):
    cn, u, *_ = esc
    cn.execute("delete from public.chat_usuarios where perfil_id = %s", (u[rol],))
    _rechaza(cn, 403, u[rol])


@pytest.mark.parametrize("rol", ROLES)
def test_estar_en_la_lista_no_basta_si_el_rol_no_va(esc, rol):
    """Solo admin, dirección, comercial y puente; un EDN o el Centro de Atención quedan fuera aunque los den de alta."""
    cn, u, *_ = esc
    yo, va = u[rol], rol in ROLES_CHAT
    cn.execute("insert into public.chat_usuarios (perfil_id) values (%s) on conflict do nothing", (yo,))
    conv = uno(cn, "insert into public.chat_conversaciones (perfil_id, titulo) values (%s, 'PRUEBA') returning id", (yo,))
    cn.execute("insert into public.chat_mensajes (conversacion_id, rol, contenido) values (%s, 'usuario', '{}')", (conv,))
    assert como_uno(cn, yo, "select public.chat_acceso()") is va
    assert _ve(cn, yo, "chat_conversaciones") == _ve(cn, yo, "chat_mensajes") == int(va)
    if va:
        assert iniciar(cn, yo, conv=conv)["codigo"] == 200
        assert len(rpc_json(cn, yo, "select public.chat_lista()")) == 1
    else:
        _rechaza(cn, 403, yo, conv=conv)
        for f in ("chat_lista()", f"chat_leer('{conv}')", "chat_crear('PRUEBA')", f"chat_renombrar('{conv}', 'PRUEBA')"):
            falla(cn, yo, f"select public.{f}", exc=RAISE, match="No tienes acceso")


def test_perder_el_rol_quita_el_acceso(esc):
    cn, _, a, _ = esc
    turno(cn, a)
    cn.execute("update public.perfiles set rol = 'edn' where id = %s", (a,))
    assert _ve(cn, a, "chat_conversaciones") == _ve(cn, a, "chat_mensajes") == 0
    _rechaza(cn, 403, a)


def test_desconocido_nulo_inactivo_y_perfil_dado_de_baja(esc):
    cn, _, a, b = esc
    _rechaza(cn, 403, uuid.uuid4())
    _rechaza(cn, 403, None)
    cn.execute("update public.chat_usuarios set activo = false where perfil_id = %s", (a,))
    _rechaza(cn, 403, a)
    cn.execute("update public.perfiles set activo = false where id = %s", (b,))
    _rechaza(cn, 403, b)


@pytest.mark.parametrize("valor", ["false", "", "FALSE", "no", None])
def test_chat_apagado(esc, valor):
    cn, _, a, _ = esc
    if valor is None:
        cn.execute("delete from public.configuracion where clave = 'chat_activo'")
    else:
        _conf(cn, "chat_activo", valor)
    assert "apagado" in _rechaza(cn, 503, a)


def test_pregunta_vacia_o_larga(esc):
    cn, _, a, _ = esc
    for p in ("", "   ", None):
        _rechaza(cn, 400, a, p)
    _rechaza(cn, 400, a, "x" * 2001)
    assert iniciar(cn, a, "x" * 2000)["codigo"] == 200


def test_conversacion_ajena_o_inexistente(esc):
    cn, _, a, b = esc
    _, conv = turno(cn, a)
    m1 = _rechaza(cn, 404, b, conv=conv)
    m2 = _rechaza(cn, 404, b, conv=uuid.uuid4())
    assert m1 == m2  # no delata que existe
    assert iniciar(cn, a, conv=conv)["codigo"] == 200


# ================================================================ límite diario (D-92)
def test_limite_general_y_por_persona(esc):
    cn, _, a, b = esc
    _conf(cn, "chat_limite_diario", "2")
    cn.execute("update public.chat_usuarios set limite_diario = 3 where perfil_id = %s", (b,))
    for perfil, lim in ((a, 2), (b, 3)):
        for _ in range(lim):
            assert iniciar(cn, perfil)["codigo"] == 200
        assert str(lim) in _rechaza(cn, 429, perfil)


def test_limite_cero_y_los_errores_tambien_cuentan(esc):
    cn, _, a, b = esc
    cn.execute("update public.chat_usuarios set limite_diario = 0 where perfil_id = %s", (a,))
    _rechaza(cn, 429, a)
    cn.execute("update public.chat_usuarios set limite_diario = 1 where perfil_id = %s", (b,))
    terminar(cn, iniciar(cn, b)["bitacora"], error="PRUEBA")
    _rechaza(cn, 429, b)


def test_limite_es_por_dia_del_negocio(esc):
    cn, _, a, _ = esc
    cn.execute("update public.chat_usuarios set limite_diario = 1 where perfil_id = %s", (a,))
    i = iniciar(cn, a)["bitacora"]
    medianoche = "(public.hoy_negocio()::timestamp at time zone coalesce((select valor from public.configuracion where clave = 'zona_horaria'), 'America/Mexico_City'))"
    cn.execute(f"update public.chat_bitacora set creado = {medianoche} where id = %s", (i,))
    _rechaza(cn, 429, a)
    cn.execute(f"update public.chat_bitacora set creado = {medianoche} - interval '1 second' where id = %s", (i,))
    assert iniciar(cn, a)["codigo"] == 200


def test_toma_candado_por_persona(esc):
    """Dos preguntas simultáneas no se saltan el límite: la segunda espera el candado de la primera."""
    cn, _, a, _ = esc
    q = "select count(*) from pg_locks where locktype = 'advisory' and pid = pg_backend_pid() and granted"
    antes = uno(cn, q)
    iniciar(cn, a)
    assert uno(cn, q) == antes + 1


# ================================================================ contexto
def test_contexto_completo(esc):
    cn, _, a, _ = esc
    r = iniciar(cn, a, "  PRUEBA con espacios  ")
    assert set(r) == {"codigo", "bitacora", "modelo", "esfuerzo", "precios", "max_consultas", "instrucciones", "hoy", "datos_al", "glosario", "vistas", "historial"}
    conf = dict(todos(cn, "select clave, valor from public.configuracion where clave like 'chat%'"))
    assert (r["modelo"], r["esfuerzo"], r["precios"], r["instrucciones"]) == tuple(conf[f"chat_{k}"] for k in ("modelo", "esfuerzo", "precios", "instrucciones"))
    assert r["max_consultas"] == int(conf["chat_max_consultas"])
    assert set(json.loads(r["precios"])) == {"entrada", "salida", "cache_escritura", "cache_lectura"}
    assert (r["hoy"], r["datos_al"]) == tuple(str(x) for x in cn.execute("select public.hoy_negocio(), (select max(fecha) from public.ventas)").fetchone())
    assert len(r["glosario"]) == uno(cn, "select count(*) from analitica.glosario")
    assert set(r["glosario"][0]) == {"termino", "definicion", "como_se_calcula", "columnas"}
    vistas = {v["vista"]: v["columnas"] for v in r["vistas"]}
    assert set(vistas) == {v for (v,) in todos(cn, "select viewname from pg_views where schemaname = 'analitica'")}
    assert "venta numeric" in vistas["ventas"] and "fuente text" in vistas["ventas"]
    assert r["historial"] == []
    assert cn.execute("select perfil_id, conversacion_id, pregunta, modelo, estado, consultas from public.chat_bitacora where id = %s",
                      (r["bitacora"],)).fetchone() == (a, None, "PRUEBA con espacios", conf["chat_modelo"], "en_curso", [])


def test_historial_solo_de_esa_conversacion_y_ultimos_6(esc):
    cn, _, a, b = esc
    _, conv = turno(cn, a, "PRUEBA 0")
    turno(cn, a, "PRUEBA otra conversación")
    turno(cn, b, "PRUEBA de otra persona")
    for i in range(1, 8):
        turno(cn, a, f"PRUEBA {i}", conv)
    terminar(cn, iniciar(cn, a, "PRUEBA fallida", conv)["bitacora"], error="PRUEBA")
    h = iniciar(cn, a, "PRUEBA sigue", conv)["historial"]
    assert [x["pregunta"] for x in h] == [f"PRUEBA {i}" for i in range(2, 8)]
    assert all(set(x) == {"pregunta", "respuesta", "consultas"} for x in h)
    assert h[0]["respuesta"]["conclusion"] == RESP["conclusion"]
    assert h[0]["consultas"] == ["select 1"]  # la que falló no se repite
    assert iniciar(cn, a, "PRUEBA nueva")["historial"] == []


# ================================================================ chat_terminar
def test_terminar_guarda_todo(esc):
    cn, _, a, _ = esc
    b, conv = turno(cn, a, "PRUEBA  ¿cuánto\nvendimos? " + "x" * 200)
    perfil, titulo = cn.execute("select perfil_id, titulo from public.chat_conversaciones where id = %s", (conv,)).fetchone()
    assert perfil == a and titulo.startswith("PRUEBA ¿cuánto vendimos? xxx") and len(titulo) == 80
    m = todos(cn, "select rol, contenido from public.chat_mensajes where conversacion_id = %s order by id", (conv,))
    assert [r for r, _ in m] == ["usuario", "asistente"]
    assert m[0][1]["texto"].startswith("PRUEBA  ¿cuánto") and m[1][1] == {**RESP, "bitacora": b}
    f = cn.execute("select conversacion_id, consultas, modelo, tokens_entrada, tokens_salida, tokens_cache_escritura, tokens_cache_lectura, costo_usd::float, "
                   "duracion_ms, estado, error from public.chat_bitacora where id = %s", (b,)).fetchone()
    assert f == (conv, CIERRE["consultas"], "prueba-modelo", 1000, 200, 30, 4000, 0.01234, 4321, "ok", None)


def test_terminar_en_conversacion_existente(esc):
    cn, _, a, _ = esc
    _, conv = turno(cn, a)
    cn.execute("update public.chat_conversaciones set actualizada = now() - interval '3 days' where id = %s", (conv,))
    antes = _n(cn, "chat_conversaciones")
    assert turno(cn, a, "PRUEBA dos", conv)[1] == conv
    assert _n(cn, "chat_conversaciones") == antes
    assert uno(cn, "select count(*) from public.chat_mensajes where conversacion_id = %s", (conv,)) == 4
    assert uno(cn, "select actualizada = now() from public.chat_conversaciones where id = %s", (conv,)) is True


def test_no_se_cierra_dos_veces_ni_una_inexistente(esc):
    cn, _, a, _ = esc
    ok, _ = turno(cn, a)
    mal = iniciar(cn, a)["bitacora"]
    terminar(cn, mal, error="PRUEBA")
    antes = _n(cn, "chat_mensajes")
    for b in (ok, mal, -1):
        falla(cn, None, "select public.chat_terminar(%s, %s::jsonb)", (b, json.dumps({"respuesta": RESP})), exc=RAISE, match="ya se había cerrado", rol_pg="service_role")
    assert _n(cn, "chat_mensajes") == antes


def test_con_error_no_deja_mensajes_pero_si_bitacora(esc):
    cn, _, a, _ = esc
    antes = _n(cn, "chat_mensajes"), _n(cn, "chat_conversaciones")
    b = iniciar(cn, a)["bitacora"]
    assert terminar(cn, b, error="PRUEBA tiempo agotado", **CIERRE) is None
    assert (_n(cn, "chat_mensajes"), _n(cn, "chat_conversaciones")) == antes
    assert cn.execute("select estado, error, tokens_entrada, costo_usd::float, jsonb_array_length(consultas) from public.chat_bitacora where id = %s",
                      (b,)).fetchone() == ("error", "PRUEBA tiempo agotado", 1000, 0.01234, 2)


# ================================================================ RLS
def _ve(cn, uid, tabla, donde="true", p=()):
    return como_uno(cn, uid, f"select count(*) from public.{tabla} where {donde}", p)


def test_cada_quien_ve_solo_lo_suyo(esc):
    cn, u, a, b = esc
    convs = {x: turno(cn, x, f"PRUEBA {i}")[1] for i, x in enumerate((a, b))}
    for yo, otro in ((a, b), (b, a)):
        assert como_todos(cn, yo, "select id from public.chat_conversaciones") == [(convs[yo],)]
        assert {c for (c,) in como_todos(cn, yo, "select conversacion_id from public.chat_mensajes")} == {convs[yo]}
        assert [x["id"] for x in rpc_json(cn, yo, "select public.chat_lista()")] == [str(convs[yo])]
        falla(cn, yo, "select public.chat_leer(%s)", (convs[otro],), exc=RAISE, match="No encontré")
        falla(cn, yo, "select public.chat_renombrar(%s, 'PRUEBA robo')", (convs[otro],), exc=RAISE, match="No encontré")
    for rol in ROLES:  # nadie más, tampoco admin
        if u[rol] not in (a, b):
            assert _ve(cn, u[rol], "chat_conversaciones") == _ve(cn, u[rol], "chat_mensajes") == 0, rol
    cn.execute("insert into public.chat_usuarios (perfil_id) values (%s) on conflict do nothing", (u["admin"],))
    assert _ve(cn, u["admin"], "chat_conversaciones") == _ve(cn, u["admin"], "chat_mensajes") == 0


@pytest.mark.parametrize("como_sale", ["inactivo", "borrado", "perfil"])
def test_quien_sale_de_la_lista_no_ve_ni_lo_que_tuvo(esc, como_sale):
    cn, _, a, _ = esc
    _, conv = turno(cn, a)
    assert _ve(cn, a, "chat_mensajes") == 2
    cn.execute({"inactivo": "update public.chat_usuarios set activo = false where perfil_id = %s", "borrado": "delete from public.chat_usuarios where perfil_id = %s",
                "perfil": "update public.perfiles set activo = false where id = %s"}[como_sale], (a,))
    assert _ve(cn, a, "chat_conversaciones") == _ve(cn, a, "chat_mensajes") == 0
    assert como_uno(cn, a, "select public.chat_acceso()") is False
    for sql, p in (("select public.chat_lista()", ()), ("select public.chat_leer(%s)", (conv,)), ("select public.chat_crear('PRUEBA')", ()), ("select public.chat_renombrar(%s, 'PRUEBA')", (conv,))):
        falla(cn, a, sql, p or None, exc=RAISE, match="No tienes acceso")


@pytest.mark.parametrize("rol", ROLES)
def test_bitacora_y_lista_solo_admin(esc, rol):
    cn, u, a, _ = esc
    b, _ = turno(cn, a)
    cn.execute("insert into public.chat_usuarios (perfil_id) values (%s) on conflict do nothing", (u[rol],))  # estar en la lista no basta
    ve = _ve(cn, u[rol], "chat_bitacora", "id = %s", (b,)), _ve(cn, u[rol], "chat_usuarios", "perfil_id = %s", (a,))
    assert ve == ((1, 1) if rol == "admin" else (0, 0))


def test_admin_dado_de_baja_no_ve_la_bitacora(esc):
    cn, u, a, _ = esc
    turno(cn, a)
    cn.execute("update public.perfiles set activo = false where id = %s", (u["admin"],))
    assert _ve(cn, u["admin"], "chat_bitacora") == _ve(cn, u["admin"], "chat_usuarios") == 0


@pytest.mark.parametrize("quien", [*QUIENES, "service_role"])
def test_nadie_escribe_directo(esc, quien):
    cn, u, a, _ = esc
    b, conv = turno(cn, a)
    yo = u.get(quien, a)
    k = {"uid": u.get(quien), "rol_pg": quien if quien in ("anon", "service_role") else "authenticated"}
    for sql, p in (
        ("insert into public.chat_usuarios (perfil_id) values (%s)", (yo,)), ("update public.chat_usuarios set limite_diario = 999", None), ("delete from public.chat_usuarios", None),
        ("insert into public.chat_conversaciones (perfil_id, titulo) values (%s, 'PRUEBA')", (yo,)), ("update public.chat_conversaciones set titulo = 'PRUEBA'", None), ("delete from public.chat_conversaciones", None),
        ("insert into public.chat_mensajes (conversacion_id, rol, contenido) values (%s, 'asistente', '{}')", (conv,)), ("update public.chat_mensajes set contenido = '{}'", None), ("delete from public.chat_mensajes", None),
        ("insert into public.chat_bitacora (perfil_id, pregunta) values (%s, 'PRUEBA')", (yo,)), ("update public.chat_bitacora set pregunta = 'x'", None), ("delete from public.chat_bitacora", None),
        ("truncate public.chat_bitacora", None),
    ):
        falla(cn, sql=sql, params=p, exc=INSUF, **k)
    if quien in ("anon", "service_role"):
        for t in TABLAS:
            falla(cn, sql=f"select 1 from public.{t}", exc=INSUF, **k)


@pytest.mark.parametrize("quien", QUIENES)
def test_funciones_internas_solo_service_role(esc, quien):
    cn, u, a, _ = esc
    b = iniciar(cn, a)["bitacora"]
    k = {"uid": u.get(quien), "rol_pg": "anon" if quien == "anon" else "authenticated"}
    falla(cn, sql="select public.chat_iniciar(%s, null, 'PRUEBA')", params=(u.get(quien, a),), exc=INSUF, match="function chat_iniciar", **k)
    falla(cn, sql="select public.chat_terminar(%s, '{}')", params=(b,), exc=INSUF, match="function chat_terminar", **k)
    falla(cn, sql="select public._chat_exigir()", exc=INSUF, **k)
    if quien == "anon":
        for f in ("chat_acceso()", "chat_lista()", "chat_crear('x')", "chat_renombrar(null, 'x')", "chat_leer(null)"):
            falla(cn, sql=f"select public.{f}", exc=INSUF, **k)


def test_rls_encendido_y_nada_para_anon(tx):
    assert todos(tx, "select relname from pg_class where relnamespace = 'public'::regnamespace and relname = any(%s) and relrowsecurity order by 1", (TABLAS,)) == [(t,) for t in sorted(TABLAS)]
    assert todos(tx, "select policyname from pg_policies where tablename = any(%s) and (roles::text ~ 'anon|public' or cmd <> 'SELECT')", (TABLAS,)) == []


def test_funciones_definer_fijan_search_path(tx):
    f = dict(todos(tx, "select proname, prosecdef and array_to_string(proconfig, ',') like 'search_path=%%pg_temp' from pg_proc where pronamespace = 'public'::regnamespace and proname ~ '^_?chat_'"))
    assert set(f) == {"chat_acceso", "_chat_exigir", "chat_lista", "chat_crear", "chat_renombrar", "chat_leer", "chat_iniciar", "chat_terminar", "chat_consultar"}
    # chat_consultar busca en analitica; las demás, en public. Todas con pg_temp al final.
    assert {n for n, ok in f.items() if not ok} <= {"chat_consultar"}


# ================================================================ RPC de la página
def test_crear_renombrar_leer(esc):
    cn, _, a, _ = esc
    conv = como_uno(cn, a, "select public.chat_crear('  PRUEBA uno  ')")
    assert cn.execute("select perfil_id, titulo from public.chat_conversaciones where id = %s", (conv,)).fetchone() == (a, "PRUEBA uno")
    como_uno(cn, a, "select public.chat_renombrar(%s, %s)", (conv, "PRUEBA " + "y" * 200))
    assert uno(cn, "select length(titulo) from public.chat_conversaciones where id = %s", (conv,)) == 120
    assert rpc_json(cn, a, "select public.chat_leer(%s)", (conv,)) == []
    turno(cn, a, "PRUEBA pregunta", conv)
    m = rpc_json(cn, a, "select public.chat_leer(%s)", (conv,))
    assert [(x["rol"], set(x)) for x in m] == [("usuario", {"rol", "contenido", "creado"}), ("asistente", {"rol", "contenido", "creado"})]
    for t in ("", "   ", None):
        falla(cn, a, "select public.chat_crear(%s)", (t,), exc=RAISE, match="Escribe el nombre")
        falla(cn, a, "select public.chat_renombrar(%s, %s)", (conv, t), exc=RAISE, match="Escribe el nombre")


def test_lista_vacia_y_orden(esc):
    cn, _, a, _ = esc
    assert rpc_json(cn, a, "select public.chat_lista()") == []
    ids = [como_uno(cn, a, "select public.chat_crear(%s)", (f"PRUEBA {i}",)) for i in range(3)]
    for i, c in enumerate(ids):
        cn.execute("update public.chat_conversaciones set actualizada = now() - make_interval(hours => %s) where id = %s", (i, c))
    assert [x["id"] for x in rpc_json(cn, a, "select public.chat_lista()")] == [str(c) for c in ids]


@pytest.mark.parametrize("rol", ROLES)
def test_rpc_de_la_pagina_exige_la_lista(esc, rol):
    cn, u, a, b = esc
    esta = u[rol] in (a, b)
    assert como_uno(cn, u[rol], "select public.chat_acceso()") is esta
    if not esta:
        falla(cn, u[rol], "select public.chat_lista()", exc=RAISE, match="No tienes acceso")
        falla(cn, u[rol], "select public.chat_crear('PRUEBA')", exc=RAISE, match="No tienes acceso")


# ================================================================ configuración
@pytest.mark.parametrize("rol", ROLES)
def test_claves_del_chat_solo_admin_y_las_demas_igual(esc, rol):
    cn, u, *_ = esc
    cn.execute("insert into public.configuracion (clave, valor) values ('chatarra_PRUEBA', '1'), ('margen_objetivo', '0.11') on conflict (clave) do nothing")
    todas = {c for (c,) in todos(cn, "select clave from public.configuracion")}
    chat = {c for c in todas if c.startswith("chat_")}
    assert {"chat_activo", "chat_modelo", "chat_instrucciones", "chat_max_consultas", "chat_limite_diario", "chat_precios", "chat_esfuerzo"} <= chat
    espera = todas if rol == "admin" else todas - chat - (set() if rol in ("direccion", "comercial", "puente") else {"margen_objetivo"})
    assert {c for (c,) in como_todos(cn, u[rol], "select clave from public.configuracion")} == espera
    assert "chatarra_PRUEBA" in espera  # el guion bajo es literal
    # Tampoco por la función que lee configuración.
    assert (como_uno(cn, u[rol], "select public.config_num('chat_limite_diario')") is not None) is (rol == "admin")
    if rol != "admin":
        assert como_filas(cn, u[rol], "update public.configuracion set valor = '9' where clave like 'chat%'") == 0


def test_configuracion_cerrada_para_anon_y_perfil_inactivo(esc):
    cn, u, *_ = esc
    falla(cn, None, "select 1 from public.configuracion", exc=INSUF, rol_pg="anon")
    cn.execute("update public.perfiles set activo = false where id = %s", (u["admin"],))
    assert _ve(cn, u["admin"], "configuracion") == 0


def test_valores_iniciales_d89_d92():
    for clave, valor in (("chat_activo", "true"), ("chat_modelo", "claude-sonnet-5-5"), ("chat_max_consultas", "8"), ("chat_limite_diario", "40")):
        assert f"('{clave}', '{valor}'" in SQL_0033, clave


# ================================================================ restricciones y migración
def test_restricciones(esc):
    cn, _, a, _ = esc
    _, conv = turno(cn, a)
    for sql, p in (("insert into public.chat_mensajes (conversacion_id, rol, contenido) values (%s, 'sistema', '{}')", (conv,)),
                   ("update public.chat_usuarios set limite_diario = -1 where perfil_id = %s", (a,)),
                   ("update public.chat_bitacora set estado = 'x' where perfil_id = %s", (a,)),
                   ("update public.chat_conversaciones set titulo = '' where perfil_id = %s", (a,))):
        falla_su(cn, sql, p, match="check constraint")


def test_borrar_la_conversacion_conserva_la_bitacora(esc):
    cn, _, a, _ = esc
    b, conv = turno(cn, a)
    cn.execute("delete from public.chat_conversaciones where id = %s", (conv,))
    assert uno(cn, "select count(*) from public.chat_mensajes where conversacion_id = %s", (conv,)) == 0
    assert cn.execute("select conversacion_id, estado from public.chat_bitacora where id = %s", (b,)).fetchone() == (None, "ok")


def _huella(cn):
    return [todos(cn, q) for q in (
        "select relname, relacl::text, relrowsecurity from pg_class where relnamespace = 'public'::regnamespace and (relname like 'chat%' or relname = 'configuracion') order by 1",
        "select table_name, column_name, data_type, column_default, is_nullable from information_schema.columns where table_schema = 'public' and table_name like 'chat%' order by 1, ordinal_position",
        "select conrelid::regclass::text, conname, pg_get_constraintdef(oid) from pg_constraint where conrelid::regclass::text like '%chat_%' order by 1, 2",
        "select tablename, policyname, cmd, roles::text, qual, with_check from pg_policies where schemaname = 'public' order by 1, 2",
        "select oid::regprocedure::text, proowner::regrole::text, proacl::text, md5(pg_get_functiondef(oid)) from pg_proc where pronamespace = 'public'::regnamespace and prokind = 'f' order by 1",
        "select clave, valor, descripcion from public.configuracion order by 1", "select * from public.chat_usuarios order by 1", "select * from public.chat_conversaciones order by 1",
        "select * from public.chat_mensajes order by id", "select * from public.chat_bitacora order by id")]


def test_0033_idempotente_y_no_pisa_lo_editado(esc):
    cn, _, a, _ = esc
    cn.execute("set local lock_timeout = '60s'")
    turno(cn, a)
    for clave, valor in (("chat_instrucciones", "PRUEBA instrucciones"), ("chat_modelo", "prueba-modelo"), ("chat_activo", "false"), ("chat_limite_diario", "7")):
        _conf(cn, clave, valor)
    antes = _huella(cn)
    for _ in range(2):
        cn.execute(SQL_0033)
        for x, y in zip(antes, _huella(cn)):
            assert x == y


def test_0034_cambia_solo_el_texto_original(esc):
    """C-05b: ajusta glosario e instrucciones, dos veces da lo mismo y no pisa lo editado."""
    cn, *_ = esc
    sql = (MIGRACIONES / "0034_c05b_ajustes_chat.sql").read_text(encoding="utf-8")
    leer = "select g.como_se_calcula, g.columnas, c.valor from analitica.glosario g, public.configuracion c where g.termino = 'Concentración' and c.clave = 'chat_instrucciones'"
    cn.execute("delete from analitica.glosario where termino = 'Concentración'")
    cn.execute("delete from public.configuracion where clave = 'chat_instrucciones'")
    cn.execute((MIGRACIONES / "0032_c05_analitica.sql").read_text(encoding="utf-8"))
    cn.execute(SQL_0033)
    original = cn.execute(leer).fetchone()
    cn.execute(sql)
    nuevo = cn.execute(leer).fetchone()
    assert all(a != b for a, b in zip(original, nuevo)) and "linea_negocio" in nuevo[0] and "renglones vacíos" in nuevo[2]
    cn.execute(sql)
    assert cn.execute(leer).fetchone() == nuevo
    for col, valor in (("como_se_calcula", "PRUEBA"), ("columnas", "PRUEBA")):
        cn.execute("update analitica.glosario set como_se_calcula = %s, columnas = %s where termino = 'Concentración'", original[:2])
        cn.execute(f"update analitica.glosario set {col} = %s where termino = 'Concentración'", (valor,))
        _conf(cn, "chat_instrucciones", "PRUEBA instrucciones")
        antes = cn.execute(leer).fetchone()
        cn.execute(sql)
        assert cn.execute(leer).fetchone() == antes


def test_0035_agrega_la_regla_una_vez(esc):
    """C-05b: dimensiones por separado; repetirla da lo mismo, conserva el resto y no pisa lo editado."""
    cn, *_ = esc
    sql = (MIGRACIONES / "0035_c05b_dimensiones_por_separado.sql").read_text(encoding="utf-8")
    leer = "select valor from public.configuracion where clave = 'chat_instrucciones'"
    cn.execute("delete from public.configuracion where clave = 'chat_instrucciones'")
    cn.execute(SQL_0033)
    cn.execute((MIGRACIONES / "0034_c05b_ajustes_chat.sql").read_text(encoding="utf-8"))
    antes = cn.execute(leer).fetchone()[0].split("\n")
    for _ in range(2):
        cn.execute(sql)
        nuevo = cn.execute(leer).fetchone()[0].split("\n")
        regla = [x for x in nuevo if "cada dimensión por separado" in x]
        assert len(regla) == 1 and [x for x in nuevo if x not in regla] == antes
        assert nuevo[nuevo.index(regla[0]) + 1].startswith("- En los seguimientos")
    _conf(cn, "chat_instrucciones", "PRUEBA instrucciones")
    cn.execute(sql)
    assert cn.execute(leer).fetchone()[0] == "PRUEBA instrucciones"


def test_0036_lineas_de_negocio(esc):
    """D-99: qué es llanta y cómo se desglosa; con los nombres de línea que hay en ventas, repetible, convive con 0032 a 0035 y no pisa lo editado."""
    cn, *_ = esc
    pasos = [(MIGRACIONES / f).read_text(encoding="utf-8") for f in ("0032_c05_analitica.sql", "0033_c05_chat.sql", "0034_c05b_ajustes_chat.sql", "0035_c05b_dimensiones_por_separado.sql")]
    sql = (MIGRACIONES / "0036_c05b_lineas_de_negocio.sql").read_text(encoding="utf-8")
    leer = "select (select jsonb_object_agg(termino, como_se_calcula) from analitica.glosario), (select valor from public.configuracion where clave = 'chat_instrucciones')"
    cn.execute("delete from analitica.glosario")
    cn.execute("delete from public.configuracion where clave = 'chat_instrucciones'")
    for x in pasos:
        cn.execute(x)
    g0, i0 = cn.execute(leer).fetchone()
    cn.execute(sql)
    g, i = cn.execute(leer).fetchone()
    assert set(g) - set(g0) == {"Llantas", "Llanta de camión", "Líneas de negocio"}
    assert {t for t in g0 if g[t] != g0[t]} == {"Unidades", "Venta"}
    assert "in ('LlantaCamion', 'LlantaAyC')" in g["Llantas"] and i != i0 and "Los totales incluyen" not in i and "cada dimensión por separado" in i
    assert i.count("solo del cierre de mes del sistema") == 1
    for x in (*pasos, sql):  # repetir cualquiera, en orden, no cambia nada
        cn.execute(x)
    assert cn.execute(leer).fetchone() == (g, i)
    lineas = [x for x, in cn.execute("select distinct linea_negocio from analitica.ventas").fetchall()]
    assert lineas and all(x in g["Líneas de negocio"] for x in lineas)
    cn.execute("update analitica.glosario set como_se_calcula = 'PRUEBA' where termino in ('Llantas', 'Unidades', 'Venta')")
    _conf(cn, "chat_instrucciones", "PRUEBA instrucciones")
    antes = cn.execute(leer).fetchone()
    cn.execute(sql)
    assert cn.execute(leer).fetchone() == antes
