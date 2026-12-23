"""C01-E1 — Esquema, seguridad (RLS por tabla y por rol) y catálogos.

Corre contra el Supabase de desarrollo dentro de una transacción que siempre se revierte (fixture `tx`).
"""
from __future__ import annotations

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    CIUDAD1, CIUDAD2, INSUF, RAISE, ROLES, SUC1, SUC2, Z1, Z2,
    como, como_filas, como_todos, como_uno, crear_cliente, crear_contacto, crear_cuenta, crear_expediente,
    crear_hist, crear_interaccion, crear_prospecto, crear_usuario, crear_venta, crear_zonas, falla, leer_migraciones,
    recalcular, todos, uno, usuarios_por_rol,
)

TABLAS_SQL = """
    select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relkind in ('r', 'p') and c.relname <> '_migraciones'
    order by 1
"""

TABLAS_ESPERADAS = {
    "perfiles", "zonas", "sucursales", "subsegmentos", "productos", "metas",
    "clientes", "contactos_crm", "ventas", "ventas_hist_mensual", "prospectos", "cargas",
    "cuentas", "interacciones", "expedientes", "expediente_eventos", "credito_bitacora", "negociaciones",
    "solicitudes_correccion",
    "cambios_crm", "contactos_beta", "edn_abreviacion",  # C03-E8 (D-73)
}

# Tablas de datos de carga y de operación que ningún rol escribe directo (solo script o RPC).
SOLO_RPC_O_CARGA = ["clientes", "contactos_crm", "ventas", "ventas_hist_mensual", "prospectos", "cargas",
                    "cuentas", "interacciones", "expedientes", "expediente_eventos"]


# ---------------------------------------------------------------- escenario común
@pytest.fixture()
def esc(tx):
    """Dos zonas con datos sintéticos y un usuario por rol (EDN en Z1, otro EDN en Z2)."""
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    u["edn2"] = crear_usuario(cn, "edn", zona=Z2, nombre="PRUEBA_edn2")
    u["inactivo"] = crear_usuario(cn, "direccion", nombre="PRUEBA_inactivo", activo=False)

    crear_cliente(cn, "PRUEBA_C1", "PRUEBA_CTA1", SUC1)
    crear_cliente(cn, "PRUEBA_C2", "PRUEBA_CTA2", SUC2)
    crear_contacto(cn, "PRUEBA_CTA1", "PRUEBA Contacto Uno", "PRUEBA_F1")
    crear_contacto(cn, "PRUEBA_CTA2", "PRUEBA Contacto Dos", "PRUEBA_F2")
    crear_prospecto(cn, "PRUEBA_PROS1", CIUDAD1)
    crear_prospecto(cn, "PRUEBA_PROS2", CIUDAD2)
    crear_venta(cn, "PRUEBA_CTA1", -20, sucursal=SUC1)
    crear_venta(cn, "PRUEBA_CTA2", -20, sucursal=SUC2)
    crear_hist(cn, "PRUEBA_CTA1", 0, 1, 1000, sucursal=SUC1)
    crear_hist(cn, "PRUEBA_CTA2", 0, 1, 1000, sucursal=SUC2)
    cn.execute("insert into public.cargas (tabla, archivo, renglones, usuario, entorno) "
               "values ('PRUEBA_tabla', 'PRUEBA.csv', 1, 'PRUEBA', 'dev')")

    k1 = crear_cuenta(cn, "PRUEBA_K1", Z1, id_crm="PRUEBA_C1", ciudad=CIUDAD1)
    k2 = crear_cuenta(cn, "PRUEBA_K2", Z2, id_crm="PRUEBA_C2", ciudad=CIUDAD2)
    x1 = crear_expediente(cn, k1, u["edn"], "por_tomar")
    x2 = crear_expediente(cn, k2, u["edn2"], "conexion_ca")
    cn.execute("insert into public.expediente_eventos (expediente_id, evento, a) values (%s, 'PRUEBA', 'x'), (%s, 'PRUEBA', 'x')",
               (x1, x2))
    crear_interaccion(cn, k1, u["edn"], -1)
    crear_interaccion(cn, k2, u["edn2"], -1)
    cn.execute("insert into public.credito_bitacora (expediente_id, estatus, usuario_id) values (%s, 'en_revision', %s)",
               (x1, u["puente"]))
    # Solicitud histórica (el flujo se retiró en C03-E8; solo como superusuario) y su sucesor, cambios_crm.
    cn.execute("insert into public.solicitudes_correccion (id_crm, campo, valor_propuesto, solicitante_id) "
               "values ('PRUEBA_C1', 'rfc', 'PRUEBA_RFC', %s)", (u["edn"],))
    cn.execute("insert into public.cambios_crm (id_crm, cuenta, entidad, campo, valor_crm, valor_nuevo, creado_por) "
               "values ('PRUEBA_C1', 'PRUEBA_CTA1', 'cliente', 'camiones', '40', '41', %s)", (u["inactivo"],))
    cn.execute("insert into public.contactos_beta (cuenta, nombre) values ('PRUEBA_CTA1', 'PRUEBA Contacto beta')")
    recalcular(cn)
    # La negociación se inserta con el trigger activo: creado_por = auth.uid() (null como superusuario).
    cn.execute("insert into public.negociaciones (cliente_texto, volumen_llantas, responsable_id) "
               "values ('PRUEBA_NEG_E1', 10, %s)", (u["negociacion"],))
    return cn, u, {"k1": k1, "k2": k2, "x1": x1, "x2": x2}


# ---------------------------------------------------------------- esquema
def test_existen_todas_las_tablas_del_modelo(tx):
    tablas = {r[0] for r in todos(tx, TABLAS_SQL)}
    faltan = TABLAS_ESPERADAS - tablas
    assert not faltan, f"Faltan tablas del modelo: {faltan}"


def test_todas_las_tablas_tienen_rls(tx):
    sin_rls = todos(tx, """
        select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and c.relkind in ('r', 'p') and c.relname <> '_migraciones'
          and not c.relrowsecurity""")
    assert sin_rls == [], f"Tablas sin RLS: {sin_rls}"


def test_ninguna_politica_permite_anon_ni_public(tx):
    malas = todos(tx, """
        select tablename, policyname, roles::text from pg_policies
        where schemaname = 'public' and (roles @> array['anon']::name[] or roles @> array['public']::name[])""")
    assert malas == [], f"Políticas abiertas a anon/public: {malas}"


def test_vistas_son_security_invoker(tx):
    vistas = todos(tx, """
        select c.relname, coalesce(array_to_string(c.reloptions, ','), '')
        from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and c.relkind = 'v'""")
    nombres = {v[0] for v in vistas}
    assert {"v_clientes_basico", "v_ventas_sin_margen"} <= nombres
    for nombre, opts in vistas:
        assert "security_invoker=true" in opts.replace(" ", "").lower(), f"Vista {nombre} sin security_invoker"


def test_semilla_subsegmentos(tx):
    filas = dict((r[0], (r[1], r[2])) for r in todos(tx, "select subsegmento, cuenta_meta, abre_expediente from public.subsegmentos"))
    for s in ["MACRO TRANSPORTISTAS", "GRANDES TRANSPORTISTAS", "MEDIANOS TRANSPORTISTAS", "CUENTAS MEDIANAS O REGIONALES"]:
        assert filas.get(s) == (True, True), s
    for s in ["PEQUEÑOS TRANSPORTISTAS", "HOMBRES CAMION"]:
        assert filas.get(s) == (False, False), s


def test_semilla_metas_2027(tx):
    metas = dict(todos(tx, "select mes, llantas_meta from public.metas where anio = 2027"))
    assert metas == {1: 7000, 2: 7000, 3: 7000, 4: 7500, 5: 8000, 6: 8500,
                     7: 9000, 8: 9000, 9: 9000, 10: 9000, 11: 9000, 12: 9000}


def test_migraciones_idempotentes(tx):
    """Volver a ejecutar cada archivo, en orden, no falla (se revierte con la transacción)."""
    for nombre, sql in leer_migraciones():
        try:
            with tx.transaction():
                tx.execute(sql)
        except Exception as e:  # noqa: BLE001
            pytest.fail(f"{nombre} no es idempotente: {type(e).__name__}: {e}")


def test_migraciones_no_otorgan_a_anon_tras_reaplicar(tx):
    for _nombre, sql in leer_migraciones():
        tx.execute(sql)
    con_grant = todos(tx, """
        select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and c.relkind in ('r', 'p', 'v', 'm')
          and has_table_privilege('anon', c.oid, 'SELECT,INSERT,UPDATE,DELETE')""")
    assert con_grant == [], f"anon tiene privilegios tras reaplicar: {con_grant}"


# ---------------------------------------------------------------- funciones
def test_security_definer_con_search_path_fijo(tx):
    malas = todos(tx, """
        select p.oid::regprocedure::text from pg_proc p
        where p.pronamespace = 'public'::regnamespace and p.prosecdef
          and not exists (select 1 from unnest(coalesce(p.proconfig, '{}')) c where c like 'search_path=%')""")
    assert malas == [], f"SECURITY DEFINER sin search_path: {malas}"


def test_ninguna_funcion_ejecutable_por_anon(tx):
    malas = todos(tx, """
        select p.oid::regprocedure::text from pg_proc p
        where p.pronamespace = 'public'::regnamespace
          and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e')
          and has_function_privilege('anon', p.oid, 'EXECUTE')""")
    assert malas == [], f"Funciones ejecutables por anon: {malas}"


def test_security_definer_no_ejecutables_por_public(tx):
    malas = todos(tx, """
        select p.oid::regprocedure::text from pg_proc p
        where p.pronamespace = 'public'::regnamespace and p.prosecdef
          and exists (select 1 from aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a
                      where a.grantee = 0 and a.privilege_type = 'EXECUTE')""")
    assert malas == [], f"SECURITY DEFINER ejecutables por PUBLIC: {malas}"


def test_funciones_internas_no_ejecutables_por_authenticated(tx):
    internas = ["_recalcular_expediente(uuid)", "_caida_clientes()", "_obtener_cuenta(text,uuid)",
                "_evento(uuid,text,text,text,text)", "_exigir_puente()", "_ganadas()",
                "cuenta_erp_expediente(uuid)", "fecha_primer_contacto(uuid)", "es_cuenta_nueva(uuid,integer)"]
    for f in internas:
        assert uno(tx, "select has_function_privilege('authenticated', %s::regprocedure, 'EXECUTE')",
                   (f"public.{f}",)) is False, f


@pytest.mark.parametrize("llamada", [
    "select public.rol_actual()",
    "select public.zona_actual()",
    "select public.buscar_clientes('PRUEBA')",
    "select public.ficha_cliente('PRUEBA_C1')",
    "select public.registrar_interaccion('{}'::jsonb)",
    "select public.tablero_resumen('{}'::jsonb)",
    "select public.agenda_edn()",
    "select public.agenda_puente()",
    "select public.actualizar_incorporacion()",
    "select public.recalcular_zonas()",
    "select public.aceptar_entrega(gen_random_uuid())",
])
def test_anon_no_ejecuta_rpc(tx, llamada):
    falla(tx, None, llamada, exc=INSUF, rol_pg="anon")


# ---------------------------------------------------------------- anon
@pytest.mark.parametrize("tabla", sorted(TABLAS_ESPERADAS) + ["v_clientes_basico", "v_ventas_sin_margen"])
def test_anon_no_lee(tx, tabla):
    falla(tx, None, f"select 1 from public.{tabla} limit 1", exc=INSUF, rol_pg="anon")


@pytest.mark.parametrize("tabla", sorted(TABLAS_ESPERADAS))
def test_anon_no_escribe(tx, tabla):
    falla(tx, None, f"insert into public.{tabla} default values", exc=INSUF, rol_pg="anon")
    falla(tx, None, f"delete from public.{tabla}", exc=INSUF, rol_pg="anon")


# ---------------------------------------------------------------- columnas sensibles (D-25)
@pytest.mark.parametrize("rol", ROLES)
@pytest.mark.parametrize("consulta", [
    "select utilidad_bruta from public.ventas limit 1",
    "select * from public.ventas limit 1",
    "select saldo_vencido from public.clientes limit 1",
    "select saldo_total from public.clientes limit 1",
    "select saldo_vigente from public.clientes limit 1",
    "select * from public.clientes limit 1",
    "select utilidad_bruta from public.ventas_hist_mensual limit 1",
])
def test_columnas_sensibles_denegadas_a_todo_rol(esc, rol, consulta):
    cn, u, _ = esc
    falla(cn, u[rol], consulta, exc=INSUF)


def test_vistas_sin_columnas_sensibles(tx):
    cols = {r[0] for r in todos(tx, """
        select column_name from information_schema.columns
        where table_schema = 'public' and table_name in ('v_clientes_basico', 'v_ventas_sin_margen')""")}
    assert not cols & {"saldo_vencido", "saldo_total", "saldo_vigente", "utilidad_bruta"}


def test_edn_lee_bandera_con_saldo_vencido(esc):
    cn, u, _ = esc
    assert como_uno(cn, u["edn"], "select con_saldo_vencido from public.clientes where id_crm = 'PRUEBA_C1'") is True


# ---------------------------------------------------------------- lectura por rol y zona
LECTURAS = {
    "clientes": "select count(*) from public.clientes where id_crm like 'PRUEBA_C%'",
    "ventas": "select count(*) from public.ventas where idcliente like 'PRUEBA_CTA%'",
    "ventas_hist_mensual": "select count(*) from public.ventas_hist_mensual where idcliente like 'PRUEBA_CTA%'",
    "contactos_crm": "select count(*) from public.contactos_crm where cuenta like 'PRUEBA_CTA%'",
    "prospectos": "select count(*) from public.prospectos where empresa like 'PRUEBA_PROS%'",
    "cuentas": "select count(*) from public.cuentas where nombre like 'PRUEBA_K%'",
    "v_clientes_basico": "select count(*) from public.v_clientes_basico where id_crm like 'PRUEBA_C%'",
    "v_ventas_sin_margen": "select count(*) from public.v_ventas_sin_margen where idcliente like 'PRUEBA_CTA%'",
}


@pytest.mark.parametrize("tabla", list(LECTURAS))
@pytest.mark.parametrize("rol", ROLES)
def test_lectura_datos_por_zona(esc, tabla, rol):
    """EDN: solo su zona (1 de 2). Resto de roles: ambas zonas."""
    cn, u, _ = esc
    n = como_uno(cn, u[rol], LECTURAS[tabla])
    assert n == (1 if rol == "edn" else 2), f"{rol} ve {n} renglones de {tabla}"


@pytest.mark.parametrize("tabla,filtro,esperado", [
    ("clientes", "id_crm = 'PRUEBA_C2'", 0),
    ("ventas", "idcliente = 'PRUEBA_CTA2'", 0),
    ("contactos_crm", "cuenta = 'PRUEBA_CTA2'", 0),
    ("prospectos", "empresa = 'PRUEBA_PROS2'", 0),
    ("clientes", "id_crm = 'PRUEBA_C1'", 1),
])
def test_edn_no_ve_otra_zona(esc, tabla, filtro, esperado):
    cn, u, _ = esc
    assert como_uno(cn, u["edn"], f"select count(*) from public.{tabla} where {filtro}") == esperado
    # y el EDN de Z2 ve lo suyo y no lo de Z1
    inverso = filtro.replace("2'", "X'").replace("1'", "2'").replace("X'", "1'")
    assert como_uno(cn, u["edn2"], f"select count(*) from public.{tabla} where {inverso}") == esperado


@pytest.mark.parametrize("rol,esperado", [
    ("admin", 2), ("direccion", 2), ("comercial", 2), ("puente", 2),
    ("negociacion", 0), ("edn", 1), ("coord_ca", 1),
])
def test_lectura_expedientes_por_rol(esc, rol, esperado):
    """coord_ca solo ve el de Conexión CA (x2); EDN solo el de su cuenta; negociacion ninguno."""
    cn, u, ids = esc
    filas = como_todos(cn, u[rol], "select id from public.expedientes where id = any(%s)", ([ids["x1"], ids["x2"]],))
    assert len(filas) == esperado
    if rol == "coord_ca":
        assert filas[0][0] == ids["x2"]
    if rol == "edn":
        assert filas[0][0] == ids["x1"]


@pytest.mark.parametrize("rol,esperado", [
    ("admin", 2), ("direccion", 2), ("comercial", 2), ("puente", 2),
    ("negociacion", 0), ("edn", 1), ("coord_ca", 1),
])
def test_lectura_eventos_sigue_a_expedientes(esc, rol, esperado):
    cn, u, ids = esc
    n = como_uno(cn, u[rol], "select count(*) from public.expediente_eventos where evento = 'PRUEBA'")
    assert n == esperado


@pytest.mark.parametrize("rol,esperado", [
    ("admin", 2), ("direccion", 2), ("comercial", 2), ("puente", 2),
    ("negociacion", 2), ("edn", 1), ("coord_ca", 2),
])
def test_lectura_interacciones(esc, rol, esperado):
    cn, u, ids = esc
    n = como_uno(cn, u[rol], "select count(*) from public.interacciones where cuenta_id = any(%s)", ([ids["k1"], ids["k2"]],))
    assert n == esperado


@pytest.mark.parametrize("rol,esperado", [
    ("admin", 1), ("direccion", 1), ("comercial", 1), ("puente", 1), ("negociacion", 1), ("edn", 0), ("coord_ca", 0),
])
def test_lectura_negociaciones(esc, rol, esperado):
    cn, u, _ = esc
    assert como_uno(cn, u[rol], "select count(*) from public.negociaciones where cliente_texto = 'PRUEBA_NEG_E1'") == esperado


@pytest.mark.parametrize("rol", ROLES)
def test_cargas_solo_admin(esc, rol):
    cn, u, _ = esc
    n = como_uno(cn, u[rol], "select count(*) from public.cargas where tabla = 'PRUEBA_tabla'")
    assert n == (1 if rol == "admin" else 0)


@pytest.mark.parametrize("rol", ROLES)
def test_catalogos_legibles_por_usuario_activo(esc, rol):
    cn, u, _ = esc
    assert como_uno(cn, u[rol], "select count(*) from public.zonas where zona like 'PRUEBA\\_SQL\\_Z%'") == 2
    assert como_uno(cn, u[rol], "select count(*) from public.subsegmentos") >= 6
    assert como_uno(cn, u[rol], "select count(*) from public.metas where anio = 2027") == 12


# ---------------------------------------------------------------- escritura por rol
@pytest.mark.parametrize("tabla", SOLO_RPC_O_CARGA)
@pytest.mark.parametrize("rol", ROLES)
def test_tablas_de_carga_y_rpc_sin_escritura_directa(esc, tabla, rol):
    cn, u, _ = esc
    falla(cn, u[rol], f"insert into public.{tabla} default values", exc=INSUF)


@pytest.mark.parametrize("rol", ROLES)
def test_sin_update_directo_de_expedientes(esc, rol):
    """Nadie (ni coord_ca) cambia el expediente directo: solo por RPC."""
    cn, u, ids = esc
    falla(cn, u[rol], "update public.expedientes set ca_validacion = 'aceptada' where id = %s", (ids["x2"],), exc=INSUF)


@pytest.mark.parametrize("rol", ROLES)
def test_catalogos_solo_admin_escribe(esc, rol):
    cn, u, _ = esc
    sql = "insert into public.zonas (zona, nombre) values ('PRUEBA_Z9', 'PRUEBA')"
    if rol == "admin":
        with como(cn, u[rol]):
            cn.execute(sql)
    else:
        falla(cn, u[rol], sql, exc=INSUF)
        assert como_filas(cn, u[rol], "update public.metas set llantas_meta = 1 where anio = 2027 and mes = 1") == 0


@pytest.mark.parametrize("rol", ROLES)
def test_perfiles_solo_admin_actualiza(esc, rol):
    cn, u, _ = esc
    n = como_filas(cn, u[rol], "update public.perfiles set nombre = 'PRUEBA_cambiado' where id = %s", (u["edn2"],))
    assert n == (1 if rol == "admin" else 0)


@pytest.mark.parametrize("rol", ROLES)
def test_credito_bitacora_solo_puente_y_admin(esc, rol):
    cn, u, ids = esc
    sql = "insert into public.credito_bitacora (expediente_id, estatus, usuario_id) values (%s, 'autorizado', %s)"
    if rol in ("puente", "admin"):
        with como(cn, u[rol]):
            cn.execute(sql, (ids["x1"], u[rol]))
    else:
        falla(cn, u[rol], sql, (ids["x1"], u[rol]), exc=INSUF)


def test_credito_bitacora_no_suplanta_usuario(esc):
    cn, u, ids = esc
    falla(cn, u["puente"], "insert into public.credito_bitacora (expediente_id, estatus, usuario_id) values (%s, 'autorizado', %s)",
          (ids["x1"], u["admin"]), exc=INSUF)


# ---------------------------------------------------------------- usuario inactivo
@pytest.mark.parametrize("consulta", [
    "select count(*) from public.clientes where id_crm like 'PRUEBA_C%'",
    "select count(*) from public.ventas where idcliente like 'PRUEBA_CTA%'",
    "select count(*) from public.contactos_crm where cuenta like 'PRUEBA_CTA%'",
    "select count(*) from public.prospectos where empresa like 'PRUEBA_PROS%'",
    "select count(*) from public.cuentas where nombre like 'PRUEBA_K%'",
    "select count(*) from public.expedientes",
    "select count(*) from public.interacciones",
    "select count(*) from public.negociaciones",
    "select count(*) from public.zonas",
    "select count(*) from public.sucursales",
    "select count(*) from public.metas",
    "select count(*) from public.solicitudes_correccion",
    "select count(*) from public.cambios_crm where id_crm like 'PRUEBA_C%'",
    "select count(*) from public.contactos_beta where cuenta like 'PRUEBA_CTA%'",
    "select count(*) from public.edn_abreviacion",
])
def test_usuario_inactivo_no_ve_nada(esc, consulta):
    cn, u, _ = esc
    assert como_uno(cn, u["inactivo"], consulta) == 0


def test_usuario_inactivo_solo_ve_su_perfil(esc):
    cn, u, _ = esc
    ids = [r[0] for r in como_todos(cn, u["inactivo"], "select id from public.perfiles")]
    assert ids in ([], [u["inactivo"]])


@pytest.mark.parametrize("llamada", [
    "select public.buscar_clientes('PRUEBA')",
    "select public.tablero_resumen('{}'::jsonb)",
    "select public.agenda_edn()",
])
def test_usuario_inactivo_no_usa_rpc(esc, llamada):
    cn, u, _ = esc
    falla(cn, u["inactivo"], llamada, exc=RAISE)


def test_rol_actual_y_zona_actual(esc):
    cn, u, _ = esc
    assert como_uno(cn, u["edn"], "select public.rol_actual()::text") == "edn"
    assert como_uno(cn, u["edn"], "select public.zona_actual()") == Z1
    assert como_uno(cn, u["inactivo"], "select public.rol_actual()") is None


def test_recalcular_zonas_llena_zonas(esc):
    cn, _u, ids = esc
    assert uno(cn, "select zona from public.clientes where id_crm = 'PRUEBA_C2'") == Z2
    assert uno(cn, "select zona from public.ventas where idcliente = 'PRUEBA_CTA1' limit 1") == Z1
    assert uno(cn, "select zona from public.prospectos where empresa = 'PRUEBA_PROS2'") == Z2
    assert uno(cn, "select edn_id from public.zonas where zona = %s", (Z1,)) == _u["edn"]
    assert uno(cn, "select edn_id from public.cuentas where id = %s", (ids["k2"],)) == _u["edn2"]


def test_recalcular_zonas_solo_admin(esc):
    cn, u, _ = esc
    falla(cn, u["direccion"], "select public.recalcular_zonas()", exc=RAISE)
    with como(cn, u["admin"]):
        cn.execute("select public.recalcular_zonas()")


def test_marcar_password_cambiada_solo_propio(esc):
    cn, u, _ = esc
    cn.execute("update public.perfiles set debe_cambiar_password = true where id in (%s, %s)", (u["edn"], u["edn2"]))
    with como(cn, u["edn"]):
        cn.execute("select public.marcar_password_cambiada()")
    assert uno(cn, "select debe_cambiar_password from public.perfiles where id = %s", (u["edn"],)) is False
    assert uno(cn, "select debe_cambiar_password from public.perfiles where id = %s", (u["edn2"],)) is True

