"""C04-E4 — "Hoy" en la zona horaria del negocio (D-85, migración 0027).

Todo dato es sintético (PRUEBA_SQL_*) y vive dentro de `tx`, que siempre se revierte. Para simular las 20:00 del
centro (02:00 UTC del día siguiente) se reemplaza hoy_negocio() DENTRO de la transacción por una fecha fija, un día
antes que current_date: si una función usara la fecha del servidor, el resultado sería distinto a cualquier hora.
"""
from __future__ import annotations

import datetime as dt
import json

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    CIUDAD1, GRANDES, INSUF, MIGRACIONES, RAISE, SUC1, Z1,
    como_filas, como_todos, como_uno, crear_cliente, crear_cuenta, crear_expediente, crear_interaccion,
    crear_prospecto, crear_zonas, falla, falla_su, rpc_json, todos, uno, usuarios_por_rol,
)

MIGRACION = "0027_c04_hoy_negocio.sql"
CAMBIADAS = ["_avisos_incorporacion", "_credito_express_pendiente", "_semana_campo", "_tripartitas_mias",
             "agenda_comercial", "agenda_edn", "agenda_puente", "clientes_sin_edn", "desempeno_edn", "embudo",
             "es_cuenta_nueva", "ficha_cliente", "iniciar_semana_campo", "kanban_expedientes",
             "registrar_interaccion", "tablero_edn"]
PLAZA = "select plaza from public.regiones order by plaza limit 1"
UN_DIA = dt.timedelta(days=1)

BASE = {
    "tipo": "presencial", "resultado": "con_interlocutor_interesado",
    "contacto_nombre": "PRUEBA_SQL Ana Interlocutora", "contacto_puesto": "PRUEBA_SQL Compras",
    "contacto_medio": "5500000001", "unidades": 30, "subsegmento": GRANDES, "tipo_visita": "Prospecto",
}


def fecha_negocio(cn, momento: str) -> str:
    return uno(cn, "select public.fecha_negocio(%s::timestamptz)::text", (momento,))


def poner_zona(cn, zona) -> None:
    cn.execute("update public.configuracion set valor = %s where clave = 'zona_horaria'", (zona,))


def registrar(cn, uid, **cambios):
    p = {k: (v.isoformat() if isinstance(v, dt.date) else v) for k, v in {**BASE, **cambios}.items()}
    return rpc_json(cn, uid, "select public.registrar_interaccion(%s::jsonb)", (json.dumps(p),))


def filas_edn(cn, uid, cuenta_id, tipo: str) -> list[dict]:
    return [f for f in rpc_json(cn, uid, "select public.agenda_edn()")["filas"]
            if f.get("cuenta_id") == str(cuenta_id) and f["tipo"] == tipo]


@pytest.fixture()
def esc(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    cn.execute("update public.zonas set edn_id = %s where zona = %s", (u["edn"], Z1))
    return cn, u


@pytest.fixture()
def noche(esc):
    """Las 20:00 del centro: el servidor ya está en el día siguiente. Regresa (cn, usuarios, día del negocio)."""
    cn, u = esc
    servidor = uno(cn, "select current_date")
    h = uno(cn, "select public.fecha_negocio((current_date + time '02:00') at time zone 'UTC')")
    assert h == servidor - UN_DIA
    cn.execute("create or replace function public.hoy_negocio() returns date language sql stable security definer "
               f"set search_path = public, pg_temp as $$ select date '{h.isoformat()}' $$")
    assert como_uno(cn, u["edn"], "select public.hoy_negocio()") == h
    return cn, u, h


# ================================================================ 1. fecha_negocio, hoy_negocio y la zona
@pytest.mark.parametrize("momento,esperado", [
    ("2026-12-23 05:59:59+00", "2026-12-22"),   # 23:59 del centro
    ("2026-12-23 06:00:00+00", "2026-12-23"),   # 00:00 del centro
    ("2026-12-23 23:30:00+00", "2026-12-23"),   # 17:30 del centro
    ("2026-12-24 00:00:00+00", "2026-12-23"),   # 18:00 del centro: el servidor ya cambió de día
    ("2026-07-15 05:59:59+00", "2026-07-14"),   # sin horario de verano
    ("2026-07-15 06:00:00+00", "2026-07-15"),
    ("2027-01-01 05:59:59+00", "2026-12-31"),   # cambio de año
])
def test_fecha_negocio_bordes(tx, momento, esperado):
    poner_zona(tx, "America/Mexico_City")
    assert fecha_negocio(tx, momento) == esperado


@pytest.mark.parametrize("sesion", ["UTC", "Asia/Tokyo", "America/Mexico_City"])
def test_no_depende_de_la_zona_de_la_sesion(tx, sesion):
    tx.execute("select set_config('TimeZone', %s, true)", (sesion,))
    assert fecha_negocio(tx, "2026-12-23 05:59:59+00") == "2026-12-22"
    assert uno(tx, "select public.hoy_negocio() = (now() at time zone 'America/Mexico_City')::date") is True


def test_zona_configurada_por_defecto(tx):
    assert uno(tx, "select valor from public.configuracion where clave = 'zona_horaria'") == "America/Mexico_City"


def test_cambio_de_zona_se_respeta(tx):
    poner_zona(tx, "Pacific/Kiritimati")   # UTC+14
    assert fecha_negocio(tx, "2026-12-23 09:59:59+00") == "2026-12-23"
    assert fecha_negocio(tx, "2026-12-23 10:00:00+00") == "2026-12-24"
    assert uno(tx, "select public.hoy_negocio() = (now() at time zone 'Pacific/Kiritimati')::date") is True


def test_sin_renglon_de_zona_usa_el_centro(tx):
    tx.execute("delete from public.configuracion where clave = 'zona_horaria'")
    assert fecha_negocio(tx, "2026-12-23 05:59:59+00") == "2026-12-22"
    falla_su(tx, "insert into public.configuracion (clave, valor) values ('zona_horaria', 'PRUEBA_ZONA')",
             exc=RAISE, match="no es una zona horaria válida")


@pytest.mark.parametrize("zona", ["America/Mexico", "PRUEBA_ZONA", "", " America/Mexico_City"])
def test_zona_invalida_se_rechaza(tx, zona):
    falla_su(tx, "update public.configuracion set valor = %s where clave = 'zona_horaria'", (zona,),
             exc=RAISE, match="no es una zona horaria válida")
    assert uno(tx, "select valor from public.configuracion where clave = 'zona_horaria'") == "America/Mexico_City"


def test_la_validacion_no_estorba_a_otras_claves(tx):
    tx.execute("insert into public.configuracion (clave, valor) values ('PRUEBA_SQL_CLAVE', 'no es una zona')")


def test_admin_edita_la_zona_y_el_edn_no(esc):
    cn, u = esc
    sql = "update public.configuracion set valor = 'America/Tijuana' where clave = 'zona_horaria'"
    try:
        assert como_filas(cn, u["edn"], sql) == 0
    except INSUF:
        pass
    assert uno(cn, "select valor from public.configuracion where clave = 'zona_horaria'") == "America/Mexico_City"
    assert como_filas(cn, u["admin"], sql) == 1
    falla(cn, u["admin"], "update public.configuracion set valor = 'PRUEBA' where clave = 'zona_horaria'",
          exc=RAISE, match="no es una zona horaria válida")


# ================================================================ 2. catálogo y permisos
def test_ninguna_funcion_conserva_la_fecha_del_servidor(tx):
    quedan = todos(tx, r"select proname from pg_proc where pronamespace = 'public'::regnamespace and prokind in ('f', 'p') "
                       r"and prosrc ~* '\mcurrent_date\M|\mnow\(\)\s*::\s*date|\mcurrent_timestamp\s*::\s*date|\mlocaltimestamp\M'")
    assert quedan == []


def test_ni_vistas_ni_politicas_ni_valores_por_omision(tx):
    assert uno(tx, "select count(*) from pg_views where schemaname = 'public' and definition ~* 'current_date'") == 0
    assert uno(tx, "select count(*) from pg_policies where schemaname = 'public' "
                   "and coalesce(qual, '') || coalesce(with_check, '') ~* 'current_date'") == 0
    assert uno(tx, "select count(*) from information_schema.columns where table_schema = 'public' "
                   "and column_default ~* 'current_date'") == 0


def test_las_16_funciones_usan_hoy_o_fecha_negocio(tx):
    usan = {f[0] for f in todos(tx, "select proname from pg_proc where pronamespace = 'public'::regnamespace "
                                    "and prosrc ~ 'public\\.(hoy|fecha)_negocio\\('")}
    assert set(CAMBIADAS) <= usan, set(CAMBIADAS) - usan


def test_anon_no_ejecuta_ninguna(tx):
    fns = CAMBIADAS + ["hoy_negocio", "fecha_negocio", "_validar_zona_horaria"]
    filas = todos(tx, "select proname, has_function_privilege('anon', oid, 'execute') from pg_proc "
                      "where pronamespace = 'public'::regnamespace and proname = any(%s)", (fns,))
    assert {f[0] for f in filas} == set(fns)
    assert [f[0] for f in filas if f[1]] == []
    falla(tx, None, "select public.hoy_negocio()", exc=INSUF, rol_pg="anon")
    falla(tx, None, "select public.fecha_negocio(now())", exc=INSUF, rol_pg="anon")


def test_permisos_de_la_app(esc):
    cn, u = esc
    assert como_uno(cn, u["edn"], "select public.hoy_negocio()") == uno(cn, "select public.hoy_negocio()")
    internas = ["_avisos_incorporacion", "_credito_express_pendiente", "_semana_campo", "_tripartitas_mias",
                "es_cuenta_nueva", "_validar_zona_horaria"]
    abiertas = todos(cn, "select proname from pg_proc where pronamespace = 'public'::regnamespace and proname = any(%s) "
                         "and has_function_privilege('authenticated', oid, 'execute')", (internas,))
    assert abiertas == []


# ================================================================ 3. reaplicar
def test_reaplicar_0027_no_cambia_nada(tx):
    """Si falla con nombres de funciones, dev no tiene la versión vigente del archivo: hay que reaplicarlo."""
    foto = ("select p.proname || '#' || p.oid, pg_get_functiondef(p.oid), p.proacl::text, p.proowner from pg_proc p "
            "where p.pronamespace = 'public'::regnamespace and p.prokind = 'f' order by p.oid")
    poner_zona(tx, "America/Tijuana")   # editada por el admin: no se pisa
    antes = {f[0]: f[1:] for f in todos(tx, foto)}
    sql = (MIGRACIONES / MIGRACION).read_text(encoding="utf-8")
    tx.execute(sql)
    tx.execute(sql)
    despues = {f[0]: f[1:] for f in todos(tx, foto)}
    assert set(despues) == set(antes)
    assert [o for o in antes if antes[o] != despues[o]] == []
    assert uno(tx, "select valor from public.configuracion where clave = 'zona_horaria'") == "America/Tijuana"
    assert uno(tx, "select count(*) from pg_trigger where tgname = 'configuracion_zona_horaria'") == 1


# ================================================================ 4. a las 20:00 del centro manda el día del negocio
def test_default_de_interacciones(noche):
    cn, u, h = noche
    k = crear_cuenta(cn, "PRUEBA_SQL_DEF", Z1, edn_id=u["edn"])
    f = uno(cn, "insert into public.interacciones (cuenta_id, usuario_id, tipo, resultado) "
                "values (%s, %s, 'presencial', 'con_interlocutor_interesado') returning fecha", (k, u["edn"]))
    assert f == h


def test_registrar_para_hoy_y_verlo_en_la_agenda(noche):
    """Criterio de aceptación: a las 20:00, un siguiente paso para "hoy" se registra y la agenda lo muestra hoy."""
    cn, u, h = noche
    pros = crear_prospecto(cn, "PRUEBA_SQL_NOCHE", CIUDAD1)
    r = registrar(cn, u["edn"], prospecto_id=str(pros), siguiente_paso="Enviar propuesta", siguiente_fecha=h)
    assert uno(cn, "select fecha from public.interacciones where id = %s", (r["interaccion_id"],)) == h
    assert uno(cn, "select primer_contacto_en from public.expedientes where id = %s", (r["expediente_id"],)) == h
    (f,) = filas_edn(cn, u["edn"], r["cuenta_id"], "compromiso")
    assert f["chip"] == "hoy" and f["texto"].startswith("Compromiso de hoy"), f


def test_registrar_no_puede_ser_futura(noche):
    cn, u, h = noche
    pros = str(crear_prospecto(cn, "PRUEBA_SQL_FUTURA", CIUDAD1))
    paso = {"prospecto_id": pros, "siguiente_paso": "Enviar propuesta", "siguiente_fecha": (h + 3 * UN_DIA).isoformat()}
    # h + 1 es el current_date del servidor: para el negocio es mañana.
    falla(cn, u["edn"], "select public.registrar_interaccion(%s::jsonb)",
          (json.dumps({**BASE, **paso, "fecha": (h + UN_DIA).isoformat()}),), exc=RAISE, match="no puede ser futura")
    assert registrar(cn, u["edn"], **{**paso, "fecha": h})["interaccion_id"]


@pytest.mark.parametrize("dias,chip,color", [(-1, "vencido", "rojo"), (0, "hoy", "ambar"), (1, None, None)])
def test_agenda_edn_compromisos(noche, dias, chip, color):
    cn, u, h = noche
    k = crear_cuenta(cn, "PRUEBA_SQL_COMP", Z1, edn_id=u["edn"])
    crear_interaccion(cn, k, u["edn"], -5, "con_interlocutor_interesado", siguiente_paso="Enviar propuesta",
                      siguiente_dias=dias)
    filas = filas_edn(cn, u["edn"], k, "compromiso")
    if chip is None:
        assert filas == []
    else:
        assert len(filas) == 1 and filas[0]["chip"].startswith(chip) and filas[0]["color"] == color, filas


@pytest.mark.parametrize("dias,chip", [(-1, None), (0, "hoy"), (3, "en los próximos 3 días"), (4, None)])
def test_agenda_edn_confirmar_presentacion(noche, dias, chip):
    cn, u, h = noche
    k = crear_cuenta(cn, "PRUEBA_SQL_PRES", Z1, edn_id=u["edn"])
    x = crear_expediente(cn, k, u["edn"], "presentacion", pres_resultado="agendada", pres_fecha=h + dias * UN_DIA)
    assert x
    assert [f["chip"] for f in filas_edn(cn, u["edn"], k, "confirmar_presentacion")] == ([chip] if chip else [])


@pytest.mark.parametrize("dias,vencida", [(0, False), (-1, True)])
def test_tripartita_vencida(noche, dias, vencida):
    cn, u, h = noche
    pros = crear_prospecto(cn, "PRUEBA_SQL_TRIP", CIUDAD1)
    r = registrar(cn, u["edn"], prospecto_id=str(pros), siguiente_paso="Llamada tripartita", siguiente_fecha=h)
    cn.execute("update public.tripartitas set fecha = %s where id = %s", (h + dias * UN_DIA, r["tripartita_id"]))
    for quien, fn in (("comercial", "agenda_comercial"), ("puente", "agenda_puente")):
        (t,) = [t for t in rpc_json(cn, u[quien], f"select public.{fn}()")["tripartitas"] if t["id"] == r["tripartita_id"]]
        assert t["vencida"] is vencida, (fn, t)
    (f,) = filas_edn(cn, u["edn"], r["cuenta_id"], "tripartita")
    assert f["chip"].startswith("vencida" if vencida else "hoy") and f["color"] == ("rojo" if vencida else "azul"), f


@pytest.mark.parametrize("dias,sale", [(-3, False), (-4, True)])
def test_aviso_compromiso_vencido_mas_de_3_dias(noche, dias, sale):
    cn, u, h = noche
    k = crear_cuenta(cn, "PRUEBA_SQL_AVISO", Z1, edn_id=u["edn"])
    x = crear_expediente(cn, k, u["edn"], "inteligencia")
    crear_interaccion(cn, k, u["edn"], -10, "con_interlocutor_interesado", siguiente_paso="Enviar propuesta",
                      siguiente_dias=dias)
    avisos = [a for a in rpc_json(cn, u["puente"], "select public.agenda_puente()")["avisos"]
              if a["expediente_id"] == str(x) and a["tipo"] == "compromiso_vencido"]
    assert len(avisos) == int(sale)
    assert not sale or "(4 días)" in avisos[0]["texto"]


@pytest.mark.parametrize("hora,dias_atras", [("09:00", 0), ("20:00", 0), ("09:00", 3), ("20:00", 3), ("23:59", 3)])
def test_dias_en_la_etapa(noche, hora, dias_atras):
    """A las 20:00 del centro ya es otro día en UTC: no salen días de más, de menos ni negativos."""
    cn, u, h = noche
    k = crear_cuenta(cn, "PRUEBA_SQL_ETAPA", Z1, edn_id=u["edn"])
    x = crear_expediente(cn, k, u["edn"], "inteligencia")
    cn.execute("update public.expedientes set fecha_etapa = (%s::date + %s::time) at time zone 'America/Mexico_City' "
               "where id = %s", (h - dias_atras * UN_DIA, hora, x))
    (fila,) = como_todos(cn, u["puente"], "select dias_etapa from public.kanban_expedientes() where id = %s", (x,))
    assert fila[0] == dias_atras


def test_semana_de_campo(noche):
    cn, u, h = noche
    plaza = uno(cn, PLAZA)
    sql = "select public.iniciar_semana_campo(%s, %s, %s)"
    falla(cn, u["edn"], sql, (plaza, h - 3 * UN_DIA, h - UN_DIA), exc=RAISE, match="Las fechas ya pasaron")
    # Termina hoy para el negocio (ayer para el servidor): se acepta y sigue activa en la agenda.
    assert como_uno(cn, u["edn"], sql, (plaza, h - 3 * UN_DIA, h))
    assert rpc_json(cn, u["edn"], "select public.agenda_edn()")["semana_campo"]["plaza"] == plaza


# ================================================================ 5. fechas con hora (sin simular)
@pytest.mark.parametrize("dia,hora,pendiente", [(-1, "20:00", True), (0, "00:00", False), (0, "20:00", False)])
def test_credito_express_entrega_por_dia_del_negocio(esc, dia, hora, pendiente):
    """Una entrega a las 20:00 del día anterior a la lista no cierra la lista nueva (en UTC ya sería el mismo día)."""
    cn, u = esc
    crear_cliente(cn, "PRUEBA_SQL_CE", "PRUEBA_SQL_CTA_CE", SUC1)
    lista = uno(cn, "select public.hoy_negocio() - 5")
    cn.execute("insert into public.credito_express (idcliente, cliente, fecha_lista) values ('PRUEBA_SQL_CTA_CE', 'PRUEBA_SQL', %s)",
               (lista,))
    cn.execute("insert into public.credito_express_entregas (idcliente, usuario_id, fecha) "
               "values ('PRUEBA_SQL_CTA_CE', %s, (%s::date + %s::time) at time zone 'America/Mexico_City')",
               (u["puente"], lista + dia * UN_DIA, hora))
    n = uno(cn, "select count(*) from public._credito_express_pendiente() where idcliente = 'PRUEBA_SQL_CTA_CE'")
    assert n == int(pendiente)


def test_filtro_de_cambios_por_impactar_usa_dias_del_negocio(esc):
    """Admin filtra desde/hasta el día 22: entra lo editado a las 20:00 del 22 (ya 23 en UTC) y no lo de las 20:00 del 21.

    Aplica el archivo dentro de la transacción: prueba la versión del repositorio aunque dev tenga una anterior.
    """
    cn, u = esc
    cn.execute((MIGRACIONES / MIGRACION).read_text(encoding="utf-8"))
    for campo, momento in (("PRUEBA_21", "2026-12-21 20:00"), ("PRUEBA_22A", "2026-12-22 00:00"),
                           ("PRUEBA_22B", "2026-12-22 20:00"), ("PRUEBA_23", "2026-12-23 00:00")):
        cn.execute("insert into public.cambios_crm (id_crm, entidad, campo, creado_por, creado_en) "
                   "values ('PRUEBA_SQL_CI', 'cliente', %s, %s, %s::timestamp at time zone 'America/Mexico_City')",
                   (campo, u["edn"], momento))
    r = rpc_json(cn, u["admin"], "select public.cambios_por_impactar(%s::jsonb)",
                 (json.dumps({"desde": "2026-12-22", "hasta": "2026-12-22", "usuario": str(u["edn"])}),))
    assert {c["campo"] for c in r} == {"PRUEBA_22A", "PRUEBA_22B"}
