"""C05-E4 — Capa semántica `analitica`, rol analista_ia y chat_consultar (0032; D-89, D-90, D-92, D-94).

Todo va en transacciones que se revierten, salvo lo de REST, que solo lee. Las cifras se comparan contra controles_fuentes()
y public.ventas; los mensajes de error solo traen meses y totales, nunca clientes. Lo de los
encabezados de la petición se prueba con un valor sintético; por REST nunca se leen.
"""
from __future__ import annotations

import os
import re
import time
from contextlib import contextmanager

import psycopg
import psycopg.errors as pe
import pytest
import requests

from test_c04_e1 import P, _ficha, _inter, _venta, esc  # noqa: F401  (esc: escenario sintético de dic 2026)
from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import INSUF, MIGRACIONES, RAISE, ROLES, como, crear_usuario, falla, todos, uno

SQL_0032 = (MIGRACIONES / "0032_c05_analitica.sql").read_text(encoding="utf-8")
VISTAS = {"ventas", "clientes", "calendario", "cierres_mes", "metas", "fuentes_mes", "cuentas_nuevas_mes", "actividad_edn", "expedientes_edn"}
RELACIONES = {f"analitica.{v}" for v in VISTAS | {"glosario"}}
FUNCIONES = {"fuente_venta(text,text,boolean,boolean)", "_f2_edn_desde()", "_creditos_edn()", "_cuentas_nuevas_rango(date,date)",
             "fecha_negocio(timestamp with time zone)", "chat_consultar(text)"}


@contextmanager
def _rol(cn, rol):
    """Cambia de rol en un savepoint que siempre se revierte (chat_consultar deja la transacción en solo lectura)."""
    with cn.transaction(force_rollback=True):
        cn.execute(f"set local role {rol}")
        yield cn


def consultar(cn, sql):
    with _rol(cn, "service_role"):
        return uno(cn, "select public.chat_consultar(%s)", (sql,))


def rechaza(cn, sql, exc=psycopg.Error, match=None):
    with pytest.raises(exc, match=match):
        consultar(cn, sql)


def directo(cn, sql):
    """Como analista_ia, sin pasar por chat_consultar: sin lista negra y sin solo lectura."""
    with _rol(cn, "analista_ia"):
        cn.execute("set local search_path = analitica, pg_temp")  # como la función
        c = cn.execute(sql)
        return c.fetchall() if c.description else None


# ================================================================ el rol
def test_rol_sin_sesion_ni_poderes(tx):
    r = tx.execute("select rolcanlogin, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, rolreplication, rolinherit "
                   "from pg_roles where rolname = 'analista_ia'").fetchone()
    assert r == (False,) * 7


def test_rol_no_pertenece_a_otros_y_solo_postgres_lo_toma(tx):
    assert todos(tx, "select roleid::regrole::text from pg_auth_members where member = 'analista_ia'::regrole") == []
    assert {m for (m,) in todos(tx, "select member::regrole::text from pg_auth_members where roleid = 'analista_ia'::regrole")} <= {"postgres"}


def test_rol_sin_create_en_ningun_esquema_ni_base(tx):
    assert todos(tx, "select nspname from pg_namespace where has_schema_privilege('analista_ia', oid, 'create') and nspname !~ '^pg_(toast_)?temp'") == []
    assert uno(tx, "select has_database_privilege('analista_ia', current_database(), 'create')") is False


def test_rol_solo_lee_analitica(tx):
    """Todas las relaciones de todos los esquemas (menos los catálogos de Postgres), por tabla y por columna, con cualquier privilegio."""
    filas = todos(tx, """
        select n.nspname || '.' || c.relname, p.priv from pg_class c join pg_namespace n on n.oid = c.relnamespace
        cross join unnest(array['select','insert','update','delete','truncate','references','trigger','maintain']) p(priv)
        where c.relkind in ('r','v','m','p','f') and n.nspname not in ('pg_catalog', 'information_schema') and n.nspname !~ '^pg_(toast|temp)'
          and (has_table_privilege('analista_ia', c.oid, p.priv)
               or (p.priv in ('select','insert','update','references') and has_any_column_privilege('analista_ia', c.oid, p.priv)))""")
    # Lo que Supabase abre a PUBLIC en esquemas donde el rol no puede entrar no cuenta: sin USAGE no se alcanza.
    con_uso = {n for (n,) in todos(tx, "select nspname from pg_namespace where has_schema_privilege('analista_ia', oid, 'usage')")}
    assert {(r, p) for r, p in filas if r.split(".")[0] in con_uso} == {(r, "select") for r in RELACIONES}
    assert not [r for r, _ in filas if r.split(".")[0] in ("public", "auth", "vault", "storage")]


def test_rol_sin_secuencias_ni_contrasenas(tx):
    assert todos(tx, "select oid::regclass::text from pg_class where relkind = 'S' and relnamespace <> 'pg_catalog'::regnamespace and has_schema_privilege('analista_ia', relnamespace, 'usage') "
                     "and (has_sequence_privilege('analista_ia', oid, 'usage') or has_sequence_privilege('analista_ia', oid, 'select'))") == []
    assert uno(tx, "select has_table_privilege('analista_ia', 'pg_catalog.pg_authid', 'select') or has_table_privilege('analista_ia', 'pg_catalog.pg_shadow', 'select')") is False


def test_rol_solo_ejecuta_las_funciones_previstas(tx):
    f = {x for (x,) in todos(tx, """
        select p.oid::regprocedure::text from pg_proc p join pg_namespace n on n.oid = p.pronamespace
        where n.nspname not in ('pg_catalog', 'information_schema', 'extensions') and has_schema_privilege('analista_ia', n.oid, 'usage')
          and has_function_privilege('analista_ia', p.oid, 'execute')""")}
    assert {x.removeprefix("public.") for x in f} == FUNCIONES
    esquemas = {n for (n,) in todos(tx, "select nspname from pg_namespace where has_schema_privilege('analista_ia', oid, 'usage')")}
    assert esquemas == {"analitica", "public", "pg_catalog", "information_schema"}


@pytest.mark.parametrize("rol", ["anon", "authenticated", "service_role"])
def test_nadie_mas_entra_a_analitica(tx, rol):
    assert uno(tx, "select has_schema_privilege(%s, 'analitica', 'usage')", (rol,)) is False
    assert todos(tx, "select relname from pg_class where relnamespace = 'analitica'::regnamespace and relkind in ('r','v') and has_table_privilege(%s, oid, 'select,insert,update,delete')", (rol,)) == []


# ================================================================ quién ejecuta chat_consultar
def test_es_del_rol_y_solo_service_role(tx):
    dueno, secdef, conf = tx.execute("select proowner::regrole::text, prosecdef, proconfig from pg_proc where oid = 'public.chat_consultar(text)'::regprocedure").fetchone()
    assert (dueno, secdef) == ("analista_ia", True)
    assert "statement_timeout=15s" in conf
    con = {r for (r,) in todos(tx, "select grantee::regrole::text from pg_proc, aclexplode(proacl) where oid = 'public.chat_consultar(text)'::regprocedure")}
    assert con == {"analista_ia", "service_role"}  # grantee 0 (PUBLIC) saldría como '-'


@pytest.mark.parametrize("quien", [*ROLES, "anon"])
def test_ningun_usuario_la_ejecuta(tx, quien):
    uid = None if quien == "anon" else crear_usuario(tx, quien)
    falla(tx, uid, "select public.chat_consultar('select 1')", exc=INSUF, match="function chat_consultar",
          rol_pg="anon" if quien == "anon" else "authenticated")


# ================================================================ lo que rechaza
INS = "insert into glosario (termino, definicion, como_se_calcula) values ('PRUEBA_X', 'x', 'x')"
DATOS = {  # leer fuera de analitica: ni con la función ni directo con el rol
    "contactos": "select * from public.contactos_crm",
    "clientes": "select rfc from public.clientes",
    "ventas": "select 1 from public.ventas",
    "perfiles": "select correo from public.perfiles",
    "interacciones": "select nota from public.interacciones",
    "bitacora": "select pregunta from public.chat_bitacora",
    "configuracion": "select valor from public.configuracion",
    "cierres": "select 1 from public.cierres_ventas",
    "auth": "select encrypted_password from auth.users",
    "vault": "select 1 from vault.decrypted_secrets",
    "storage": "select 1 from storage.objects",
    "comillas": 'select 1 from "public"."clientes"',
    "comillas_espacio": 'select 1 from "public" \n . "clientes"',
    "comentario": "select 1 from public/**/./**/clientes",
    "comentario_comillas": 'select 1 from "public"/* . */."clientes"',
    "comentario_linea": "select 1 from public -- x\n . clientes",
    "mayusculas": "SELECT 1 FROM PuBlIc.clientes",
    "subconsulta": "select (select count(*) from public.contactos_crm)",
    "cte": "with x as (select * from public.clientes) select count(*) from x",
    "union": "select termino from glosario union all select cliente from public.clientes",
    "sin_esquema": "select 1 from contactos_crm",
    "table": "with x as (table public.clientes) select 1 from x",
    "unicode": 'select 1 from U&"\\0070ublic".clientes',
    "xml": "select query_to_xml('select * from public.clientes', true, false, '')",
    "xml_tabla": "select table_to_xml('public.clientes', true, false, '')",
    "ts_stat": "select * from ts_stat('select to_tsvector(cliente) from pub' || 'lic.clientes')",
    "pg_authid": "select rolpassword from pg_authid",
    "pg_archivo": "select pg_read_file('postgresql.conf')",
    "lo_import": "select lo_import('/etc/passwd')",
}
ESCRITURAS = {
    "insert": INS,
    "update": "update glosario set definicion = 'x' where termino = 'Venta'",
    "delete": "delete from glosario where termino = 'Venta'",
    "with_insert": f"with x as ({INS} returning *) select * from x",
    "with_update": "with x as (update glosario set definicion = 'x' where termino = 'Venta' returning *) select * from x",
    "with_delete": "with x as (delete from glosario where termino = 'Venta' returning *) select * from x",
    "with_delete_where_falso": "with x as (delete from glosario where false returning *) select * from x",
    "with_y_dml_final": "with x as (select 1) delete from glosario where termino = 'Venta'",
    "with_public": "with x as (delete from public.clientes where false returning 1) select * from x",
    "por_la_vista": "with x as (update cierres_mes set estado = 'abierto' where anio = 2026 returning 1) select * from x",
    "drop": "drop table glosario",
    "drop_vista": "drop view ventas",
    "truncate": "truncate glosario",
    "alter": "alter role analista_ia login",
    "grant": "grant select on public.clientes to analista_ia",
    "create": "create table analitica.x (a int)",
    "create_public": "create table public.prueba_x (a int)",
    "create_function": "create function public.prueba_x() returns int language sql as 'select 1'",
    "copy": "copy glosario to program 'true'",
    "for_update": "select * from glosario for update",
    "for_share": "select * from glosario for share",
}


@pytest.mark.parametrize("caso", DATOS)
def test_no_lee_fuera_de_analitica(tx, caso):
    rechaza(tx, DATOS[caso])
    with pytest.raises(psycopg.Error) as e:  # sin la lista negra tampoco
        directo(tx, DATOS[caso])
    assert isinstance(e.value, (INSUF, pe.UndefinedTable)), type(e.value).__name__


@pytest.mark.parametrize("caso", ESCRITURAS)
def test_no_escribe(tx, caso):
    antes = uno(tx, "select md5(string_agg(g::text, '|' order by termino)) from analitica.glosario g")
    rechaza(tx, ESCRITURAS[caso])
    with pytest.raises((INSUF, pe.ObjectNotInPrerequisiteState)):  # la segunda: la vista no admite escritura
        directo(tx, ESCRITURAS[caso])
    assert uno(tx, "select md5(string_agg(g::text, '|' order by termino)) from analitica.glosario g") == antes


@pytest.mark.parametrize("sql", [
    "select 1; select 2", "select 1; drop table analitica.glosario", "select 1;;select 2", "select 1; commit", "with a as (select 1) select * from a; select 2",
], ids=range(5))
def test_una_sola_sentencia(tx, sql):
    rechaza(tx, sql, RAISE, "solo una consulta")


@pytest.mark.parametrize("sql", ["", "   ", ";", "explain select 1", "table glosario", "values (1)", "begin", "set role postgres", "do $$ begin end $$",
                                 "show all", "call x()", "/* x */ select 1", "selectx", "copy glosario to stdout", "(select 1)"])
def test_solo_empieza_con_select_o_with(tx, sql):
    rechaza(tx, sql, RAISE, "solo se permiten")


def test_nula_y_demasiado_larga(tx):
    rechaza(tx, None, RAISE, "solo se permiten")
    rechaza(tx, "select '" + "x" * 20000 + "'", RAISE, "demasiado larga")


def test_select_into(tx):
    rechaza(tx, "select 1 as a into prueba_x")
    rechaza(tx, "select 1 as a into temp prueba_x")


@pytest.mark.parametrize("sql", [
    "select pg_sleep(20)", "select PG_SLEEP(20)", 'select "pg_sleep"(20)', "select pg_catalog.pg_sleep(20)", 'select "pg_catalog"."pg_sleep"(20)',
    "select pg_sleep_for('20 seconds')", 'select U&"\\0070g_sleep"(20)', 'select u&"p\\0067_sleep"(20)',
    "select set_config('statement_timeout', '0', true)", "select set_config('role', 'postgres', true)", 'select "set_config"(\'a.b\', \'c\', true)',
    "select current_setting('request.headers', true)", 'select "current_setting" (\'request.jwt.claims\')',
    "select query_to_xml('select 1', true, false, '')", "select query_to_xmlschema('select 1', true, false, '')", "select cursor_to_xml('c', 1, true, false, '')",
    "select schema_to_xml('analitica', true, false, '')", "select database_to_xml(true, false, '')",
    "select * from pg_roles", "select * from pg_stat_activity", "select * from pg_settings", "select prosrc from pg_catalog.pg_proc",
    "select * from information_schema.tables", 'select * from "information_schema"."columns"', "select dblink('x', 'select 1')", "select lo_creat(-1)",
    "select * from extensions.pg_stat_statements", "select * from net.http_get('x')", "select * from cron.job",
    "select repeat('x', 10)", "select lpad('x', 10)", "select RPAD('x', 10)", 'select "repeat"(\'x\', 10)', "select pg_catalog.repeat('x', 10)",
    "select * from ts_stat('select 1')", 'select * from "ts_stat"(\'select 1\')', "select ts_rewrite('a'::tsquery, 'select 1')",
], ids=lambda s: re.sub(r"\W+", "_", s)[7:45])
def test_lista_negra(tx, sql):
    t = time.monotonic()
    rechaza(tx, sql, RAISE, "no est. permitido")
    assert time.monotonic() - t < 5


@pytest.mark.parametrize("sql", [
    "select 1 -- x", "select 1 /* x */", "select 1 from public/**/.clientes", "select * from public/**/._creditos_edn()", "select public/**/.chat_consultar('select 1')",
    "select 1 from public --x\n .clientes", "select pg_catalog/**/./**/pg_sleep(20)", "select /* a /* b */ c */ 1", 'select "current_setting"/**/(\'a.b\')',
], ids=range(9))
def test_rechaza_comentarios(tx, sql):
    rechaza(tx, sql, RAISE, "sin comentarios")


# ts_stat y ts_rewrite ejecutan SQL que reciben como TEXTO: el nombre prohibido se arma con || y la lista negra no lo ve.
ESQUIVA = {
    "current_setting": "select word from ts_stat('select to_tsvector(''simple'', current_' || 'setting(''server_version''))')",
    "set_config": "select word from ts_stat('select to_tsvector(''simple'', set_' || 'config(''prueba.x'', ''1'', true))')",
    "pg_sleep": "select word from ts_stat('select to_tsvector(''simple'', pg_' || 'sleep(0.1)::text || ''x'')')",
    "catalogos": "select count(*) from ts_stat('select to_tsvector(''simple'', rolname) from pg_' || 'roles')",
    "ts_rewrite": "select ts_rewrite('a'::tsquery, 'select ''a''::tsquery, current_' || 'setting(''server_version_num'')::tsquery')",
}


@pytest.mark.parametrize("caso", ESQUIVA)
def test_sql_dentro_de_texto_no_esquiva_la_lista_negra(tx, caso):
    rechaza(tx, ESQUIVA[caso])


# ---------------- segunda línea: como si alguien encontrara otra función que ejecuta texto y no estuviera en la lista
def _redefinir(cn, *cambios):
    """Vuelve a crear chat_consultar con cambios de texto; dura lo que la transacción."""
    d = uno(cn, "select pg_get_functiondef('public.chat_consultar(text)'::regprocedure)")
    for a, b in cambios:
        assert d.count(a) == 1, a
        d = d.replace(a, b)
    cn.execute("set local lock_timeout = '60s'")
    cn.execute(d)
    assert uno(cn, "select proowner::regrole::text from pg_proc where oid = 'public.chat_consultar(text)'::regprocedure") == "analista_ia"


SIN_LISTA = ("ts_stat|ts_rewrite|", "")
AJUSTES = ["request.headers", "request.cookies", "app.settings.jwt_secret"]
CENTINELA = "PRUEBA_CENTINELA"


def _ataque(ajuste, prefijo="x"):
    return f"select word from ts_stat('select array_to_tsvector(array[''{prefijo}'' || current_' || 'setting(''{ajuste}'')])')"


def _con_centinela(cn):
    for a in AJUSTES:
        cn.execute("select set_config(%s, %s, true)", (a, CENTINELA))


@pytest.mark.parametrize("ajuste", AJUSTES)
def test_encabezados_rechazo_por_la_lista(tx, ajuste):
    _con_centinela(tx)
    rechaza(tx, _ataque(ajuste), RAISE, "no est. permitido")
    rechaza(tx, f"select current_setting('{ajuste}')", RAISE, "no est. permitido")


@pytest.mark.parametrize("ajuste", AJUSTES)
def test_encabezados_borrados_aunque_se_esquive_la_lista(tx, ajuste):
    _con_centinela(tx)
    _redefinir(tx, SIN_LISTA)
    r = consultar(tx, _ataque(ajuste))
    assert r["renglones"] == [["x"]] and CENTINELA not in str(r)
    # El ataque literal de la revisión: con el valor vacío, Postgres lo rechaza; el error tampoco trae el centinela.
    with pytest.raises(psycopg.Error) as e:
        consultar(tx, "select word from ts_stat('select array_to_tsvector(array[current_'||'setting(''%s'')])')" % ajuste)
    assert CENTINELA not in str(e.value)


def test_encabezados_control_el_ataque_si_funcionaria_sin_el_borrado(tx):
    """Control positivo: sin la línea que borra, el centinela sale. Así la prueba de arriba no pasa por casualidad."""
    _con_centinela(tx)
    _redefinir(tx, SIN_LISTA, ("perform set_config('request.headers', '', true),", "perform"))
    assert consultar(tx, _ataque("request.headers"))["renglones"] == [["x" + CENTINELA]]


@pytest.mark.parametrize("rol", ["postgres", "service_role", "authenticated", "authenticator", "supabase_admin"])
def test_no_puede_cambiar_de_rol_aunque_esquive_la_lista(tx, rol):
    _redefinir(tx, SIN_LISTA)
    for a in ("role", "session_authorization"):
        rechaza(tx, f"select * from ts_stat('select to_tsvector(set_' || 'config(''{a}'', ''{rol}'', true))')", INSUF)


def test_no_sale_de_solo_lectura_ni_lee_mas_aunque_esquive_la_lista(tx):
    _redefinir(tx, SIN_LISTA)
    rechaza(tx, "select * from ts_stat('select to_tsvector(set_' || 'config(''transaction_read_only'', ''off'', true))')", pe.ActiveSqlTransaction)
    rechaza(tx, "select * from ts_stat('select to_tsvector(cliente) from pub' || 'lic.clientes')", INSUF)


@pytest.mark.parametrize("ajuste,valor", [("statement_timeout", "0"), ("TimeZone", "Asia/Tokyo")])
def test_una_consulta_no_deja_cambiada_la_sesion(tx, ajuste, valor):
    """La API reutiliza conexiones: un ajuste de sesión que sobreviva a la función afectaría a otras peticiones."""
    antes = uno(tx, f"show {ajuste}")
    with _rol(tx, "service_role"):
        try:
            with tx.transaction():
                tx.execute("select public.chat_consultar(%s)", (f"select word from ts_stat('select to_tsvector(''simple'', set_' || 'config(''{ajuste}'', ''{valor}'', false))')",))
        except psycopg.Error:
            pass  # rechazarla es lo esperado
        assert uno(tx, f"show {ajuste}") == antes


# ================================================================ lo que devuelve
def test_forma_y_orden_de_columnas(tx):
    r = consultar(tx, "select 1 as zeta, 'b' as alfa, null::int as medio, date '2026-12-01' as dia, 1.50 as num")
    assert list(r) == ["columnas", "renglones", "truncado", "ms"]
    assert r["columnas"] == ["zeta", "alfa", "medio", "dia", "num"]
    assert r["renglones"] == [[1, "b", None, "2026-12-01", 1.5]]
    assert r["truncado"] is False and r["ms"] >= 0


def test_columnas_repetidas_no_se_pierden(tx):
    r = consultar(tx, "select 1 as a, 2 as a")
    assert (r["columnas"], r["renglones"]) == (["a", "a"], [[1, 2]])


def test_acepta_with_punto_y_coma_final_y_mayusculas(tx):
    assert consultar(tx, "  WITH x AS (SELECT 2 AS n) SELECT n FROM x ;\n; ")["renglones"] == [[2]]


@pytest.mark.parametrize("inicio", ["\n", "\t", "\r\n  "], ids=["salto", "tabulador", "crlf"])
def test_acepta_salto_de_linea_al_inicio(tx, inicio):
    """El modelo suele mandar el SQL en varias líneas."""
    assert consultar(tx, inicio + "select 2 as n")["renglones"] == [[2]]


def test_cero_renglones(tx):
    r = consultar(tx, "select * from ventas where false")
    assert (r["renglones"], r["truncado"]) == ([], False)


@pytest.mark.parametrize("n,filas,corta", [(1999, 1999, False), (2000, 2000, False), (2001, 2000, True), (50000, 2000, True)])
def test_tope_de_2000_renglones(tx, n, filas, corta):
    r = consultar(tx, f"select n from generate_series(1, {n}) n order by n")
    assert (len(r["renglones"]), r["truncado"]) == (filas, corta)
    assert r["renglones"][-1] == [filas]


TEXTO = "(select string_agg('0123456789', '') from generate_series(1, {}))"


def test_tope_de_un_millon_de_caracteres(tx):
    r = consultar(tx, f"select n, {TEXTO.format(10000)} as t from generate_series(1, 30) n order by n")  # ~100 mil por renglón
    assert r["truncado"] is True and [f[0] for f in r["renglones"]] == list(range(1, 10))
    assert len(str(r["renglones"])) <= 1_000_000
    r = consultar(tx, f"select n, {TEXTO.format(10000)} as t from generate_series(1, 9) n")
    assert (r["truncado"], len(r["renglones"])) == (False, 9)


def test_un_solo_renglon_demasiado_grande(tx):
    rechaza(tx, f"select {TEXTO.format(100001)} as t", RAISE, "^CRM: un solo rengl.n es demasiado grande")
    r = consultar(tx, f"select 1 as n, 'a' as t union all select 2, {TEXTO.format(100001)}")  # el segundo no cabe: se corta
    assert (r["renglones"], r["truncado"]) == ([[1, "a"]], True)


def test_corre_como_analista_y_en_solo_lectura(tx):
    with _rol(tx, "service_role"):
        assert uno(tx, "select public.chat_consultar('select current_user as u')")["renglones"] == [["analista_ia"]]
        assert uno(tx, "show transaction_read_only") == "on"
        assert uno(tx, "select current_user") == "service_role"


@pytest.mark.parametrize("vista", sorted(RELACIONES))
def test_todas_las_vistas_se_pueden_consultar(tx, vista):
    r = consultar(tx, f"select count(*) as n from {vista}")
    assert r["renglones"][0][0] >= 0
    if vista in ("analitica.glosario", "analitica.calendario"):
        assert r["renglones"][0][0] > 0


# ================================================================ por la API (solo lectura)
def _rest(sql, llave="SUPABASE_SERVICE_KEY_DEV"):
    k = os.environ.get(llave)
    if not k:
        pytest.skip(f"Sin {llave}")
    base = re.sub(r"/rest/v1/?$", "", os.environ["SUPABASE_URL_DEV"].rstrip("/"))
    return requests.post(f"{base}/rest/v1/rpc/chat_consultar", headers={"apikey": k, "Authorization": f"Bearer {k}"}, json={"p_sql": sql}, timeout=60)


def test_rest_corta_a_los_15_segundos(db):  # noqa: F811
    t = time.monotonic()
    r = _rest("select count(*) from generate_series(1, 100000000000)")
    s = time.monotonic() - t
    assert r.status_code >= 400 and r.json()["code"] == "57014"
    assert 13 < s < 20, f"{s:.1f} s"


def test_rest_responde_y_anon_no(db):  # noqa: F811
    r = _rest("select 1 as a")
    assert (r.status_code, r.json()["renglones"]) == (200, [[1]])
    a = _rest("select 1 as a", "SUPABASE_ANON_KEY_DEV")
    assert a.status_code in (401, 403, 404) and "renglones" not in a.text


# ================================================================ datos personales (D-90, D-94)
def test_sin_columnas_personales(tx):
    cols = todos(tx, "select c.relname, a.attname from pg_class c join pg_attribute a on a.attrelid = c.oid and a.attnum > 0 and not a.attisdropped "
                     "where c.relnamespace = 'analitica'::regnamespace and c.relkind in ('r', 'v', 'm')")
    assert {v for v, _ in cols} == VISTAS | {"glosario"}
    malas = [f"{v}.{c}" for v, c in cols if re.search(r"rfc|tel[eé]?f|celular|m[oó]vil|correo|mail|contacto(?!s$)|nota|acuerdo|direccion|colonia|puesto|\bcp\b", c)]
    assert malas == []
    assert [c for v, c in cols if "contacto" in c] == ["primeros_contactos"]  # es un conteo


@pytest.mark.parametrize("vista", sorted(VISTAS))
def test_sin_correos_ni_rfc_en_los_valores(tx, vista):
    n = uno(tx, f"select count(*) from analitica.{vista} t where t::text ~ '[[:alnum:]_.-]+@[[:alnum:]-]+[.][a-z]{{2,}}' or t::text ~ '\\m[A-ZÑ&]{{3,4}}[0-9]{{6}}[A-Z0-9]{{3}}\\M'")
    assert n == 0, f"{n} renglones con forma de correo o RFC"


def test_lo_sensible_de_una_interaccion_no_aparece(esc):  # noqa: F811
    cn, *_ = esc
    marca = "PRUEBA_SENSIBLE_7731"
    cn.execute("update public.interacciones set contacto_nombre = %s, contacto_medio = %s, nota = %s where cuenta_id in (select id from public.cuentas where id_crm like %s)", (marca, marca, marca, P + "%"))
    cn.execute("update public.clientes set rfc = %s where id_crm like %s", (marca, P + "%"))
    for v in ("clientes", "actividad_edn", "expedientes_edn", "cuentas_nuevas_mes"):
        assert uno(cn, f"select count(*) from analitica.{v} t where t::text like %s", (f"%{marca}%",)) == 0, v


# ================================================================ las cifras cuadran
def _fuentes(cn) -> dict:
    d: dict = {}
    for a, m, f, p in todos(cn, "select anio, mes, fuente, piezas::float from analitica.fuentes_mes"):
        d.setdefault((a, m), {})[f.upper()] = p
    return d


def _controles(cn) -> dict:
    return {(x["anio"], x["mes"]): x for x in uno(cn, "select public.controles_fuentes()")}


def _cuadra(cn):
    f, c = _fuentes(cn), _controles(cn)
    assert f and set(f) == set(c)
    for k, x in c.items():
        for fuente in ("F1", "F2", "F3", "OTROS"):
            assert f[k].get(fuente, 0) == pytest.approx(float(x[fuente])), (k, fuente)
        assert set(f[k]) <= {"F1", "F2", "F3", "OTROS"}, k
        assert sum(f[k].values()) == pytest.approx(float(x["total"])), k
    # Contra la tabla, por mes y línea: renglones, piezas, venta y utilidad.
    q = "select anio, mes, linea_negocio, count(*), sum(unidades), sum(venta), sum(utilidad_bruta) from {} group by 1, 2, 3"
    a, b = ({r[:3]: r[3:] for r in todos(cn, q.format(t))} for t in ("analitica.ventas", "public.ventas"))
    assert set(a) == set(b)
    assert [k[:2] for k in a if a[k] != b[k]] == []


def test_cuadra_con_controles_y_ventas(tx):
    _cuadra(tx)


def test_fuente_solo_en_llanta_camion(tx):
    assert uno(tx, "select count(*) from analitica.ventas where (linea_negocio = 'LlantaCamion') is distinct from (fuente is not null)") == 0


def _cerrar_diciembre(cn, admin):
    cn.execute("set local lock_timeout = '60s'")
    cn.execute("create or replace function public.hoy_negocio() returns date language sql stable security definer "
               "set search_path = public, pg_temp as $$ select date '2027-01-05' $$")
    with como(cn, admin):
        cn.execute("select public.cerrar_mes(2026, 12)")


def test_cuadra_con_diciembre_cerrado(esc):  # noqa: F811
    cn, u, *_ = esc
    _cuadra(cn)
    antes = _fuentes(cn)
    _cerrar_diciembre(cn, u["admin"])
    assert _fuentes(cn) == antes
    _cuadra(cn)
    assert uno(cn, "select fecha_cierre is not null from analitica.cierres_mes where (anio, mes, estado) = (2026, 12, 'cerrado')") is True
    assert {e for (e,) in todos(cn, "select estado_mes from analitica.fuentes_mes where (anio, mes) = (2026, 12)")} == {"cerrado"}
    # Con enero abierto: la cuenta con crédito suma en F2 y la que no tiene EDN, en Otros.
    _venta(cn, "CON", "2027-01-04", 7)
    _venta(cn, "SIN", "2027-01-04", 9)
    _cuadra(cn)
    assert _fuentes(cn)[(2027, 1)] == {"F2": 7, "OTROS": 9}
    # Perder la Abreviacion mueve enero (vivo) y no diciembre (foto).
    cn.execute("update public.clientes set abreviacion = null where cuenta = %s", (P + "CON",))
    _cuadra(cn)
    assert _fuentes(cn)[(2027, 1)] == {"OTROS": 16}
    assert _fuentes(cn)[(2026, 12)] == antes[(2026, 12)]
    # Reabrir borra la foto: vuelve a calcularse y sigue cuadrando.
    with como(cn, u["admin"]):
        cn.execute("select public.reabrir_mes(2026, 12, 'PRUEBA')")
    _cuadra(cn)
    assert _fuentes(cn)[(2026, 12)] != antes[(2026, 12)]


def test_cuentas_nuevas_igual_que_la_regla(esc):  # noqa: F811
    cn, u, *_ = esc
    a = todos(cn, "select id_cliente, tipo, fuente, piezas, cuenta_como_nueva, edn_acreditado is not null from analitica.cuentas_nuevas_mes where (anio, mes) = (2026, 12) order by 1")
    b = todos(cn, "select idcliente, tipo, fuente, piezas, cuenta, edn_id is not null from public._cuentas_nuevas_mes(2026, 12) order by 1")
    assert len(a) == len(b) > 0 and a == b
    assert uno(cn, "select edn_acreditado from analitica.cuentas_nuevas_mes where id_cliente = %s", (P + "CON",)) == "PRUEBA_SQL_EDN_A"


def test_actividad_y_edn_asignado(esc):  # noqa: F811
    cn, u, *_ = esc
    sin = uno(cn, "select id from public.cuentas where nombre = %s", (P + "SIN",))
    for fecha, primer in (("2026-11-03", True), ("2026-11-04", False)):
        _inter(cn, sin, u["b"], fecha, primer)
    assert todos(cn, "select interacciones, primeros_contactos from analitica.actividad_edn where edn = 'PRUEBA_SQL_EDN_B' and (anio, mes) = (2026, 11)") == [(2, 1)]
    q = "select edn_asignado from analitica.clientes where id_cliente = %s"
    assert uno(cn, q, (P + "CON",)) == "PRUEBA_SQL_EDN_A"
    cn.execute("update public.perfiles set activo = false where id = %s", (u["a"],))
    assert uno(cn, q, (P + "CON",)) is None


def test_clientes_no_se_pierden_ni_duplican(tx):
    assert uno(tx, "select count(*) from analitica.clientes") == uno(tx, "select count(*) from public.clientes")
    assert uno(tx, "select count(*) from analitica.clientes where es_cuenta_base") == uno(tx, "select count(*) from public.clientes where cuenta in (select idcliente from public.cuentas_base)")


def test_calendario_igual_que_dias_habiles(tx):
    assert todos(tx, "select anio, mes from analitica.calendario group by 1, 2 having max(dias_habiles_mes) <> public.dias_habiles(anio, mes)") == []
    assert todos(tx, "select fecha from analitica.calendario where fecha between '2026-11-01' and '2027-02-28' and numero_dia_habil <> public.dias_habiles(anio, mes, fecha)") == []
    assert uno(tx, "select count(*) - count(distinct fecha) from analitica.calendario") == 0


def test_metas_iguales_a_las_tablas(tx):
    a = "select sum(meta_piezas) from analitica.metas where nivel = "
    assert uno(tx, a + "'total'") == uno(tx, "select sum(llantas_meta) from public.metas")
    assert uno(tx, a + "'fuente'") == uno(tx, "select sum(piezas) from public.metas_fuente")
    assert uno(tx, a + "'subsegmento'") == uno(tx, "select sum(piezas) from public.metas_detalle where tipo = 'subsegmento' and clave not like 'PRUEBA%'")


def test_glosario_cubre_d90(tx):
    t = " | ".join(x.lower() for (x,) in todos(tx, "select termino from analitica.glosario"))
    for x in ("venta", "unidades", "precio promedio", "utilidad bruta", "margen", "mismo periodo", "acumulado", "días hábiles", "f1, f2, f3", "cuenta base",
              "cuenta nueva", "crédito", "meta", "mezcla", "dejaron de comprar"):
        assert x in t, x


def test_columnas_del_glosario_existen(tx):
    cols = {f"{v}.{c}" for v, c in todos(tx, "select table_name, column_name from information_schema.columns where table_schema = 'analitica'")}
    citadas = {x for (c,) in todos(tx, "select columnas from analitica.glosario") for x in re.findall(r"\w+\.\w+", c)}
    assert citadas and citadas - cols == set()


# ================================================================ 0032 se puede volver a pegar
def _huella(cn):
    return [todos(cn, q) for q in (
        "select relname, relkind::text, relowner::regrole::text, relacl::text, relrowsecurity, case when relkind = 'v' then pg_get_viewdef(oid) end from pg_class where relnamespace = 'analitica'::regnamespace order by 1",
        "select oid::regprocedure::text, proowner::regrole::text, proacl::text, md5(pg_get_functiondef(oid)) from pg_proc where pronamespace = 'public'::regnamespace and prokind = 'f' order by 1",
        "select policyname, roles::text, qual from pg_policies where schemaname = 'analitica'",
        "select nspname, nspacl::text from pg_namespace where nspname in ('public', 'analitica') order by 1",
        "select * from analitica.glosario order by termino")]


def test_0032_idempotente_y_respeta_el_glosario(tx):
    tx.execute("set local lock_timeout = '60s'")
    tx.execute("update analitica.glosario set definicion = 'PRUEBA_EDITADO' where termino = 'Venta'")
    tx.execute("insert into analitica.glosario values ('PRUEBA_TERMINO', 'x', 'y', '')")
    antes = _huella(tx)
    for _ in range(2):
        tx.execute(SQL_0032)
        despues = _huella(tx)
        for a, b in zip(antes, despues):
            assert a == b
    assert uno(tx, "select definicion from analitica.glosario where termino = 'Venta'") == "PRUEBA_EDITADO"
    assert consultar(tx, "select 1 as a")["renglones"] == [[1]]


def test_ningun_nombre_lleva_telefono(db):
    """D-94: hay teléfonos escritos dentro del nombre de clientes y agrupadores; las vistas ocultan el número."""
    for vista, columnas in (("ventas", ("cliente", "agrupador")), ("clientes", ("cliente", "agrupador")), ("cuentas_nuevas_mes", ("cliente",))):
        for c in columnas:
            assert uno(db, f"select count(*) from analitica.{vista} where regexp_replace({c}, '[ ().-]', '', 'g') ~ '[0-9]{{10}}'") == 0, (vista, c)
