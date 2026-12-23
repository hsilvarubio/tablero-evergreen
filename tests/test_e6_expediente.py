"""C01-E6 — Incorporación: expediente, entrega al Centro de Atención e incorporación automática."""
from __future__ import annotations

import json

import psycopg.errors

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    CIUDAD1, GRANDES, INSUF, RAISE, SUC1, Z1,
    como, como_todos, crear_cliente, crear_cuenta, crear_expediente, crear_prospecto, crear_venta, crear_zonas, falla,
    recalcular, rpc_json, todos, uno, usuarios_por_rol,
)

PRIMER_CONTACTO = {
    "tipo": "presencial", "resultado": "con_interlocutor_interesado",
    "contacto_nombre": "PRUEBA Ana Interlocutora", "contacto_puesto": "PRUEBA Compras",
    "contacto_medio": "5500000001", "unidades": 30, "subsegmento": GRANDES,
    "siguiente_paso": "Presentación con Héctor Real", "siguiente_fecha": "2099-01-01",  # D-54 (antes pasar_a_hr)
}

INTELIGENCIA = {"int_decide_nombre": "PRUEBA Luis Decide", "int_decide_puesto": "PRUEBA Director",
                "int_consumo_mes": 80, "int_compra_a": "PRUEBA Competidor"}
PROPUESTA = {"prop_volumen_mes": 120, "prop_precio_condiciones": "PRUEBA precio y 30 días", "prop_estatus": "ganada"}
CONEXION = {"ca_ejecutivo": "PRUEBA Ejecutiva CA", "ca_id_crm": "PRUEBA_C1", "ca_quien_pide": "PRUEBA Pide",
            "ca_quien_paga": "PRUEBA Paga"}


@pytest.fixture()
def esc(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    crear_cliente(cn, "PRUEBA_C1", "PRUEBA_CTA1", SUC1)
    pros = crear_prospecto(cn, "PRUEBA_PROS_EXP", CIUDAD1, subsegmento=GRANDES)
    recalcular(cn)
    return cn, u, str(pros)


def guardar(cn, uid, exp, campos: dict):
    with como(cn, uid):
        cn.execute("select public.guardar_expediente(%s, %s::jsonb)", (exp, json.dumps(campos)))


def accion(cn, uid, sql, *params):
    with como(cn, uid):
        return cn.execute(sql, params).fetchone()[0]


def eventos(cn, exp):
    return todos(cn, "select evento, de, a, usuario_id from public.expediente_eventos where expediente_id = %s order by id",
                 (exp,))


def etapa(cn, exp):
    return uno(cn, "select etapa::text from public.expedientes where id = %s", (exp,))


# ---------------------------------------------------------------- flujo completo (criterio de aceptación)
def test_flujo_completo_con_eventos(esc):
    cn, u, pros = esc
    edn, hr, israel = u["edn"], u["puente"], u["coord_ca"]

    # 1. EDN marca primer contacto (hace 90 días) → expediente por tomar.
    r = rpc_json(cn, edn, "select public.registrar_interaccion(%s::jsonb || jsonb_build_object('fecha', public.hoy_negocio() - 90))",
                 (json.dumps({**PRIMER_CONTACTO, "prospecto_id": pros}),))
    x = r["expediente_id"]
    assert etapa(cn, x) == "por_tomar"
    assert como_todos(cn, israel, "select id from public.expedientes where id = %s", (x,)) == []  # coord_ca aún no lo ve

    # 2. Héctor Real toma → Presentación.
    accion(cn, hr, "select public.tomar_expediente(%s)::text", x)
    assert etapa(cn, x) == "presentacion"
    assert uno(cn, "select responsable_id from public.expedientes where id = %s", (x,)) == hr

    # 3. Llena y avanza 3 etapas.
    with como(cn, hr):
        cn.execute("select public.guardar_expediente(%s, jsonb_build_object('pres_medio', 'presencial', "
                   "'pres_fecha', public.hoy_negocio() - 80, 'pres_resultado', 'realizada'))", (x,))
    assert accion(cn, hr, "select public.avanzar_expediente(%s)::text", x) == "inteligencia"
    guardar(cn, hr, x, INTELIGENCIA)
    assert accion(cn, hr, "select public.avanzar_expediente(%s)::text", x) == "propuesta"
    guardar(cn, hr, x, PROPUESTA)
    assert accion(cn, hr, "select public.avanzar_expediente(%s)::text", x) == "conexion_ca"

    # 4. Conexión CA y entrega.
    guardar(cn, hr, x, CONEXION)
    accion(cn, hr, "select public.entregar_ca(%s)::text", x)
    assert uno(cn, "select ca_validacion::text from public.expedientes where id = %s", (x,)) == "pendiente"
    assert len(como_todos(cn, israel, "select id from public.expedientes where id = %s", (x,))) == 1

    # 5. Israel regresa con motivo → sigue en Conexión CA con el motivo.
    accion(cn, israel, "select public.regresar_entrega(%s, 'PRUEBA Datos incompletos', 'PRUEBA falta RFC')::text", x)
    fila = cn.execute("select etapa::text, ca_validacion::text, ca_motivo_regreso, ca_validado_por from public.expedientes "
                      "where id = %s", (x,)).fetchone()
    assert fila == ("conexion_ca", "regresada", "PRUEBA Datos incompletos: PRUEBA falta RFC", israel)

    # 6. Héctor Real corrige y entrega de nuevo.
    guardar(cn, hr, x, {"ca_quien_paga": "PRUEBA Tesorería"})
    accion(cn, hr, "select public.entregar_ca(%s)::text", x)

    # 7. Israel acepta.
    accion(cn, israel, "select public.aceptar_entrega(%s)::text", x)
    fila = cn.execute("select etapa::text, ca_validacion::text, ca_validado_por, ca_motivo_regreso from public.expedientes "
                      "where id = %s", (x,)).fetchone()
    assert fila == ("conexion_ca", "aceptada", israel, None)  # sin compras aún: no se incorpora

    esperado = [
        ("creado", None, "por_tomar", edn),
        ("etapa", "por_tomar", "presentacion", hr),
        ("datos", "presentacion", "presentacion", hr),
        ("etapa", "presentacion", "inteligencia", hr),
        ("datos", "inteligencia", "inteligencia", hr),
        ("etapa", "inteligencia", "propuesta", hr),
        ("datos", "propuesta", "propuesta", hr),
        ("etapa", "propuesta", "conexion_ca", hr),
        ("datos", "conexion_ca", "conexion_ca", hr),
        ("entregado", "sin_entregar", "pendiente", hr),
        ("validacion", "pendiente", "regresada", israel),
        ("datos", "conexion_ca", "conexion_ca", hr),
        ("entregado", "regresada", "pendiente", hr),
        ("validacion", "pendiente", "aceptada", israel),
    ]
    assert eventos(cn, x) == esperado
    assert "PRUEBA Datos incompletos" in uno(
        cn, "select detalle from public.expediente_eventos where expediente_id = %s and evento = 'entregado' "
            "order by id desc limit 1", (x,))

    # 8. Ventas sintéticas en dos meses distintos posteriores al primer contacto → Incorporado.
    crear_venta(cn, "PRUEBA_CTA1", -60)
    crear_venta(cn, "PRUEBA_CTA1", -20)
    cn.execute("select public.actualizar_incorporacion()")
    fila = cn.execute("select etapa::text, meses_con_compra, primera_compra = public.hoy_negocio() - 60, incorporado_en is not null "
                      "from public.expedientes where id = %s", (x,)).fetchone()
    assert fila == ("incorporado", 2, True, True)
    ult = eventos(cn, x)[-2:]
    assert [e[0] for e in ult] == ["primera_compra", "etapa"]
    assert ult[1][1:3] == ("conexion_ca", "incorporado")


# ---------------------------------------------------------------- obligatorios (validación en la base)
@pytest.mark.parametrize("etapa_ini,campos", [
    ("presentacion", {}),
    ("presentacion", {"pres_medio": "presencial", "pres_resultado": "agendada"}),
    ("inteligencia", {"int_decide_nombre": "PRUEBA solo nombre"}),
    ("inteligencia", {"int_decide_nombre": "PRUEBA", "int_decide_puesto": "PRUEBA", "int_consumo_mes": 10}),
    ("propuesta", {"prop_volumen_mes": 10, "prop_precio_condiciones": "PRUEBA", "prop_estatus": "en_negociacion"}),
    ("propuesta", {"prop_estatus": "ganada"}),
])
def test_avanzar_con_obligatorios_vacios_falla(esc, etapa_ini, campos):
    cn, u, _ = esc
    k = crear_cuenta(cn, "PRUEBA_K_OBL", Z1)
    x = crear_expediente(cn, k, u["edn"], etapa_ini, responsable_id=u["puente"], **campos)
    falla(cn, u["puente"], "select public.avanzar_expediente(%s)", (x,), exc=RAISE, match="Faltan datos")
    assert etapa(cn, x) == etapa_ini


def test_avanzar_presentacion_con_fecha_nula_falla(esc):
    cn, u, _ = esc
    k = crear_cuenta(cn, "PRUEBA_K_OBL2", Z1)
    x = crear_expediente(cn, k, u["edn"], "presentacion", pres_medio="llamada", pres_resultado="realizada")
    falla(cn, u["puente"], "select public.avanzar_expediente(%s)", (x,), exc=RAISE, match="Faltan datos.*fecha")


def test_avanzar_desde_por_tomar_y_conexion_falla(esc):
    cn, u, _ = esc
    x1 = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_PT", Z1), u["edn"], "por_tomar")
    x2 = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_CA", Z1), u["edn"], "conexion_ca", **CONEXION)
    falla(cn, u["puente"], "select public.avanzar_expediente(%s)", (x1,), exc=RAISE, match="Primero toma")
    falla(cn, u["puente"], "select public.avanzar_expediente(%s)", (x2,), exc=RAISE, match="Centro de Atención acepta")


def test_entregar_con_faltantes_falla(esc):
    cn, u, _ = esc
    x = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_ENT", Z1), u["edn"], "conexion_ca", ca_ejecutivo="PRUEBA")
    falla(cn, u["puente"], "select public.entregar_ca(%s)", (x,), exc=RAISE, match="Faltan datos para entregar")


def test_guardar_campo_de_otra_etapa_falla(esc):
    cn, u, _ = esc
    x = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_OTRA", Z1), u["edn"], "presentacion")
    falla(cn, u["puente"], "select public.guardar_expediente(%s, '{\"prop_estatus\": \"ganada\"}'::jsonb)", (x,),
          exc=RAISE, match="no se edita en esta etapa")


def test_guardar_mientras_espera_validacion_falla(esc):
    cn, u, _ = esc
    x = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_PEND", Z1), u["edn"], "conexion_ca", ca_validacion="pendiente",
                         **CONEXION)
    falla(cn, u["puente"], "select public.guardar_expediente(%s, '{\"ca_quien_paga\": \"x\"}'::jsonb)", (x,),
          exc=RAISE, match="espera validación")


def test_propuesta_perdida_pasa_a_perdido(esc):
    cn, u, _ = esc
    x = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_PERD", Z1), u["edn"], "propuesta")
    guardar(cn, u["puente"], x, {"prop_estatus": "perdida"})
    assert uno(cn, "select estado::text from public.expedientes where id = %s", (x,)) == "perdido"
    assert ("estado", "activo", "perdido", u["puente"]) in eventos(cn, x)


@pytest.mark.parametrize("estado", ["pausado", "perdido"])
def test_cambiar_estado_exige_motivo(esc, estado):
    cn, u, _ = esc
    x = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_EST", Z1), u["edn"], "presentacion")
    falla(cn, u["puente"], "select public.cambiar_estado_expediente(%s, %s, '  ')", (x, estado), exc=RAISE,
          match="motivo es obligatorio")
    with como(cn, u["puente"]):
        cn.execute("select public.cambiar_estado_expediente(%s, %s, 'PRUEBA motivo')", (x, estado))
    assert ("estado", "activo", estado, u["puente"]) in eventos(cn, x)


# ---------------------------------------------------------------- permisos por rol
@pytest.mark.parametrize("rol", ["coord_ca", "edn", "direccion", "comercial", "negociacion"])
@pytest.mark.parametrize("llamada", [
    "select public.tomar_expediente(%s)",
    "select public.guardar_expediente(%s, '{}'::jsonb)",
    "select public.avanzar_expediente(%s)",
    "select public.entregar_ca(%s)",
    "select public.cambiar_estado_expediente(%s, 'pausado', 'PRUEBA')",
])
def test_solo_puente_mueve_expediente(esc, rol, llamada):
    cn, u, _ = esc
    x = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_PERM", Z1), u["edn"], "por_tomar")
    falla(cn, u[rol], llamada, (x,), exc=RAISE, match="Solo Héctor Real")


@pytest.mark.parametrize("rol", ["puente", "edn", "direccion", "comercial", "negociacion"])
def test_solo_coord_ca_valida(esc, rol):
    cn, u, _ = esc
    x = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_VAL", Z1), u["edn"], "conexion_ca", ca_validacion="pendiente",
                         **CONEXION)
    falla(cn, u[rol], "select public.aceptar_entrega(%s)", (x,), exc=RAISE, match="Centro de Atención valida")
    falla(cn, u[rol], "select public.regresar_entrega(%s, 'PRUEBA', null)", (x,), exc=RAISE, match="Centro de Atención valida")


def test_coord_ca_no_modifica_otros_campos(esc):
    cn, u, _ = esc
    x = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_CA2", Z1), u["edn"], "conexion_ca", ca_validacion="pendiente",
                         **CONEXION)
    for sql in ["update public.expedientes set ca_ejecutivo = 'PRUEBA hack' where id = %s",
                "update public.expedientes set ca_validacion = 'aceptada' where id = %s",
                "update public.expedientes set etapa = 'incorporado' where id = %s",
                "delete from public.expedientes where id = %s"]:
        falla(cn, u["coord_ca"], sql, (x,), exc=INSUF)
    falla(cn, u["coord_ca"], "insert into public.expediente_eventos (expediente_id, evento) values (%s, 'PRUEBA')", (x,),
          exc=INSUF)
    assert uno(cn, "select ca_ejecutivo from public.expedientes where id = %s", (x,)) == CONEXION["ca_ejecutivo"]


def test_regresar_sin_motivo_falla(esc):
    cn, u, _ = esc
    x = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_MOT", Z1), u["edn"], "conexion_ca", ca_validacion="pendiente",
                         **CONEXION)
    falla(cn, u["coord_ca"], "select public.regresar_entrega(%s, '  ', 'detalle')", (x,), exc=RAISE, match="motivo es obligatorio")


def test_aceptar_sin_entrega_pendiente_falla(esc):
    cn, u, _ = esc
    x = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_SP", Z1), u["edn"], "conexion_ca", **CONEXION)
    falla(cn, u["coord_ca"], "select public.aceptar_entrega(%s)", (x,), exc=RAISE, match="No hay entrega pendiente")


def test_edn_ve_su_expediente_pero_no_lo_mueve(esc):
    cn, u, _ = esc
    x = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_EDN", Z1, edn_id=u["edn"]), u["edn"], "presentacion")
    assert len(como_todos(cn, u["edn"], "select id from public.expedientes where id = %s", (x,))) == 1
    falla(cn, u["edn"], "update public.expedientes set pres_medio = 'llamada' where id = %s", (x,), exc=INSUF)


# ---------------------------------------------------------------- incorporación automática
def _exp_aceptado(cn, u, nombre="PRUEBA_K_INC", validacion="aceptada"):
    k = crear_cuenta(cn, nombre, Z1, id_crm="PRUEBA_C1")
    return crear_expediente(cn, k, u["edn"], "conexion_ca", ca_validacion=validacion, **CONEXION,
                            campos_sql={"primer_contacto_en": "public.hoy_negocio() - 90",
                                        "ca_entregado_en": "now() - interval '30 days'"})


def test_incorporacion_dos_meses(esc):
    cn, u, _ = esc
    x = _exp_aceptado(cn, u)
    crear_venta(cn, "PRUEBA_CTA1", -70)
    crear_venta(cn, "PRUEBA_CTA1", -25)
    cn.execute("select public.actualizar_incorporacion()")
    assert cn.execute("select etapa::text, meses_con_compra, primera_compra = public.hoy_negocio() - 70 from public.expedientes "
                      "where id = %s", (x,)).fetchone() == ("incorporado", 2, True)


def test_incorporacion_un_mes_no_basta(esc):
    cn, u, _ = esc
    x = _exp_aceptado(cn, u)
    crear_venta(cn, "PRUEBA_CTA1", -25)
    crear_venta(cn, "PRUEBA_CTA1", -25, unidades=4)
    cn.execute("select public.actualizar_incorporacion()")
    fila = cn.execute("select etapa::text, meses_con_compra, primera_compra is not null from public.expedientes where id = %s",
                      (x,)).fetchone()
    assert fila == ("conexion_ca", 1, True)


def test_incorporacion_ignora_compras_previas_y_venta_cero(esc):
    cn, u, _ = esc
    x = _exp_aceptado(cn, u)
    crear_venta(cn, "PRUEBA_CTA1", -120)            # antes del primer contacto
    crear_venta(cn, "PRUEBA_CTA1", -20, venta=0)    # venta 0 no cuenta
    crear_venta(cn, "PRUEBA_CTA1", -15)
    cn.execute("select public.actualizar_incorporacion()")
    fila = cn.execute("select etapa::text, meses_con_compra, primera_compra = public.hoy_negocio() - 15 from public.expedientes "
                      "where id = %s", (x,)).fetchone()
    assert fila == ("conexion_ca", 1, True)


def test_incorporacion_requiere_aceptacion_del_ca(esc):
    cn, u, _ = esc
    x = _exp_aceptado(cn, u, validacion="pendiente")
    crear_venta(cn, "PRUEBA_CTA1", -70)
    crear_venta(cn, "PRUEBA_CTA1", -25)
    cn.execute("select public.actualizar_incorporacion()")
    assert etapa(cn, x) == "conexion_ca"
    # Al aceptar, se recalcula en el momento y se incorpora.
    with como(cn, u["coord_ca"]):
        cn.execute("select public.aceptar_entrega(%s)", (x,))
    assert etapa(cn, x) == "incorporado"


def test_primera_compra_rpc(esc):
    cn, u, _ = esc
    x = _exp_aceptado(cn, u)
    crear_venta(cn, "PRUEBA_CTA1", -30)
    # primera_compra es interna (revisión de seguridad): se prueba como superusuario y se verifica que la app no la llame.
    assert uno(cn, "select public.primera_compra(%s) = public.hoy_negocio() - 30", (x,)) is True
    falla(cn, u["puente"], "select public.primera_compra(%s)", (x,), exc=psycopg.errors.InsufficientPrivilege)


@pytest.mark.parametrize("rol", ["edn", "coord_ca", "direccion", "comercial", "negociacion"])
def test_actualizar_incorporacion_permisos(esc, rol):
    cn, u, _ = esc
    falla(cn, u[rol], "select public.actualizar_incorporacion()", exc=RAISE, match="no tienes permiso")


def test_bitacora_credito_puente(esc):
    cn, u, _ = esc
    x = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_CRED", Z1), u["edn"], "propuesta")
    with como(cn, u["puente"]):
        cn.execute("insert into public.credito_bitacora (expediente_id, estatus, comentario) "
                   "values (%s, 'documentos_solicitados', 'PRUEBA')", (x,))
    assert uno(cn, "select usuario_id from public.credito_bitacora where expediente_id = %s", (x,)) == u["puente"]
    falla(cn, u["puente"], "update public.credito_bitacora set comentario = 'x' where expediente_id = %s", (x,), exc=INSUF)


def test_kanban_faltantes(esc):
    cn, u, _ = esc
    x = crear_expediente(cn, crear_cuenta(cn, "PRUEBA_K_KAN", Z1), u["edn"], "inteligencia",
                         int_decide_nombre="PRUEBA", int_decide_puesto="PRUEBA")
    filas = como_todos(cn, u["puente"], "select faltan from public.kanban_expedientes() where id = %s", (x,))
    assert filas and set(filas[0][0]) == {"consumo llantas/mes", "a quién le compran"}
