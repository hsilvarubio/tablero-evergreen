"""C02-E3 — EDN: interacción v2 (D-52, D-56), expediente automático (D-54, T-19), tripartita (D-53, T-17),
contexto de la interacción (T-18), semana de campo (D-51, D-61, T-18), caída (D-58), potencial (D-50),
Crédito Express (D-57, T-16), inicio del EDN (D-48) y seguridad de la migración 0014.

Todo dato es sintético (PRUEBA_SQL_*) y vive dentro de `tx`, que siempre se revierte. Las fechas se piden a
la base (public.hoy_negocio()) para no depender del reloj de Python.
"""
from __future__ import annotations

import calendar
import datetime as dt
import json

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    CIUDAD1, CIUDAD2, GRANDES, HOMBRES, INSUF, LLAVES_SENSIBLES, PEQUENOS, ROLES, SUC1, SUC2, Z1, Z2,
    como, como_todos, como_uno, crear_cliente, crear_cuenta, crear_expediente, crear_interaccion, crear_prospecto,
    crear_usuario, crear_zonas, falla, llaves_recursivas, rpc_json, todos, uno, usuarios_por_rol,
)

PLAZA1, PLAZA2 = "PRUEBA_SQL_PLAZA1", "PRUEBA_SQL_PLAZA2"
RESULTADOS_V2 = ["con_interlocutor_interesado", "pide_propuesta", "sin_interes_por_ahora"]
PASOS = ["Enviar propuesta", "Presentación con Héctor Real", "Apoyo de cierre con Héctor Real", "Llamada tripartita"]
TIPOS_VISITA = ["Prospecto", "Seg. Prospecto", "Plan Mirage", "Recuperación > Macro y Gde",
                "Apoyo Recuperación Contacto", "Regionales"]
LLAVES_CE_SENSIBLES = {"limite", "saldo", "vencido"}

BASE = {
    "tipo": "presencial", "resultado": "con_interlocutor_interesado",
    "contacto_nombre": "PRUEBA_SQL Ana Interlocutora", "contacto_puesto": "PRUEBA_SQL Compras",
    "contacto_medio": "5500000001", "unidades": 30, "subsegmento": GRANDES, "tipo_visita": "Prospecto",
}


# ---------------------------------------------------------------- utilerías locales
def _hoy(cn) -> dt.date:
    return uno(cn, "select public.hoy_negocio()")


def _dia(cn, n: int) -> str:
    return (_hoy(cn) + dt.timedelta(days=n)).isoformat()


def payload(cn, **cambios) -> dict:
    p = {**BASE}
    if "siguiente_paso" not in cambios:
        p["siguiente_paso"], p["siguiente_fecha"] = "Enviar propuesta", _dia(cn, 2)
    p.update(cambios)
    return {k: v for k, v in p.items() if v is not None}


def registrar(cn, uid, **cambios):
    return rpc_json(cn, uid, "select public.registrar_interaccion(%s::jsonb)", (json.dumps(payload(cn, **cambios)),))


def registrar_falla(cn, uid, match: str, **cambios):
    return falla(cn, uid, "select public.registrar_interaccion(%s::jsonb)", (json.dumps(payload(cn, **cambios)),),
                 match=match)


def recalcular(cn) -> None:
    """Zona de los clientes y prospectos PRUEBA_SQL (misma regla que recalcular_zonas, sin recorrer los datos reales)."""
    cn.execute("update public.clientes c set zona = s.zona from public.sucursales s "
               "where s.sucursal = c.sucursal and c.id_crm like 'PRUEBA_SQL%%'")
    cn.execute("update public.prospectos set zona = public.zona_de_ciudad(ciudad) where empresa like 'PRUEBA_SQL%%'")


def _agenda(cn, uid):
    return rpc_json(cn, uid, "select public.agenda_edn()")


def _valores_numericos(obj) -> set[float]:
    out: set[float] = set()
    if isinstance(obj, dict):
        for v in obj.values():
            out |= _valores_numericos(v)
    elif isinstance(obj, list):
        for v in obj:
            out |= _valores_numericos(v)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.add(round(float(obj), 2))
    elif isinstance(obj, str):
        try:
            out.add(round(float(obj), 2))
        except ValueError:
            pass
    return out


@pytest.fixture()
def esc(tx):
    """Dos zonas con su EDN, plazas de REGIONES, clientes y prospectos sintéticos."""
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    u["edn2"] = crear_usuario(cn, "edn", zona=Z2, nombre="PRUEBA_SQL_edn2")
    cn.execute("update public.zonas set edn_id = %s where zona = %s", (u["edn"], Z1))
    cn.execute("update public.zonas set edn_id = %s where zona = %s", (u["edn2"], Z2))
    cn.execute("insert into public.regiones (sucursal, region, zona, plaza) values "
               "(%s, 'PRUEBA_SQL_REGION', 'PRUEBA_SQL_RZ1', %s), (%s, 'PRUEBA_SQL_REGION', 'PRUEBA_SQL_RZ2', %s)",
               (SUC1, PLAZA1, SUC2, PLAZA2))
    crear_cliente(cn, "PRUEBA_SQL_C1", "PRUEBA_SQL_CTA1", SUC1, subsegmento=GRANDES)
    crear_cliente(cn, "PRUEBA_SQL_C2", "PRUEBA_SQL_CTA2", SUC2, subsegmento=GRANDES)
    crear_cliente(cn, "PRUEBA_SQL_CHC", "PRUEBA_SQL_CTAHC", SUC1, subsegmento=HOMBRES)
    d = {
        "pros": str(crear_prospecto(cn, "PRUEBA_SQL_PROS1", CIUDAD1, subsegmento=GRANDES)),
        "pros_b": str(crear_prospecto(cn, "PRUEBA_SQL_PROS1B", CIUDAD1, subsegmento=GRANDES)),
        "pros_sin_unid": str(crear_prospecto(cn, "PRUEBA_SQL_PROS_SINU", CIUDAD1, subsegmento=GRANDES, unidades=None)),
        "pros_peq": str(crear_prospecto(cn, "PRUEBA_SQL_PROS_PEQ", CIUDAD1, subsegmento=PEQUENOS)),
    }
    recalcular(cn)
    return cn, u, d


# ================================================================ 1. registrar_interaccion v2 (D-52, D-56)
@pytest.mark.parametrize("resultado", RESULTADOS_V2)
def test_v2_acepta_los_tres_resultados(esc, resultado):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], resultado=resultado)
    assert uno(cn, "select resultado::text from public.interacciones where id = %s", (r["interaccion_id"],)) == resultado


@pytest.mark.parametrize("resultado", ["sin_contacto", "no_le_interesa", "PRUEBA_otro", None])
def test_v2_rechaza_otros_resultados(esc, resultado):
    cn, u, d = esc
    cambios = {"resultado": resultado} if resultado else {"resultado": ""}
    registrar_falla(cn, u["edn"], "Elige cómo te fue", prospecto_id=d["pros"], **cambios)
    assert uno(cn, "select count(*) from public.cuentas where prospecto_id = %s", (d["pros"],)) == 0


@pytest.mark.parametrize("tipo_visita", TIPOS_VISITA)
def test_v2_tipos_de_visita_del_catalogo(esc, tipo_visita):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], tipo_visita=tipo_visita)
    assert uno(cn, "select tipo_visita from public.interacciones where id = %s", (r["interaccion_id"],)) == tipo_visita


def test_v2_tipo_de_visita_fuera_del_catalogo(esc):
    cn, u, d = esc
    registrar_falla(cn, u["edn"], "Tipo de visita no válido", prospecto_id=d["pros"], tipo_visita="PRUEBA_SQL_visita")


@pytest.mark.parametrize("paso", PASOS)
def test_v2_siguiente_paso_del_catalogo(esc, paso):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], siguiente_paso=paso, siguiente_fecha=_dia(cn, 3))
    fila = todos(cn, "select siguiente_paso, siguiente_fecha from public.interacciones where id = %s", (r["interaccion_id"],))
    assert fila[0][0] == paso and fila[0][1] == _hoy(cn) + dt.timedelta(days=3)


def test_v2_siguiente_paso_fuera_del_catalogo(esc):
    cn, u, d = esc
    registrar_falla(cn, u["edn"], "debe ser uno del catálogo", prospecto_id=d["pros"],
                    siguiente_paso="PRUEBA_SQL llamar el martes", siguiente_fecha=_dia(cn, 1))


def test_v2_siguiente_paso_exige_fecha(esc):
    cn, u, d = esc
    registrar_falla(cn, u["edn"], "Indica la fecha del siguiente paso", prospecto_id=d["pros"],
                    siguiente_paso="Enviar propuesta", siguiente_fecha=None)


def test_v2_sin_siguiente_paso_se_guarda(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], siguiente_paso=None, siguiente_fecha=None)
    assert r["interaccion_id"] is not None and r["expediente_id"] is None


def test_v2_guarda_tipo_visita_acuerdos_y_monto(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], tipo_visita="Plan Mirage",
                  acuerdos="  PRUEBA_SQL enviar lista de precios  ", monto_potencial="12345.50")
    fila = todos(cn, "select tipo_visita, acuerdos, monto_potencial from public.interacciones where id = %s",
                 (r["interaccion_id"],))[0]
    assert fila[0] == "Plan Mirage"
    assert fila[1] == "PRUEBA_SQL enviar lista de precios"
    assert float(fila[2]) == 12345.50


@pytest.mark.parametrize("rol", ["comercial", "direccion", "coord_ca", "negociacion"])
def test_v2_roles_sin_permiso(esc, rol):
    cn, u, d = esc
    registrar_falla(cn, u[rol], "No tienes permiso", prospecto_id=d["pros"])


def test_v2_anon_no_ejecuta(esc):
    cn, _, d = esc
    falla(cn, None, "select public.registrar_interaccion(%s::jsonb)",
          (json.dumps(payload(cn, prospecto_id=d["pros"])),), exc=INSUF, rol_pg="anon")


# ================================================================ 2. D-54: expediente automático
def _eventos(cn, exp_id, evento: str) -> int:
    return uno(cn, "select count(*) from public.expediente_eventos where expediente_id = %s and evento = %s",
               (exp_id, evento))


def test_d54_abre_expediente_por_tomar_con_evento(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], acuerdos="PRUEBA_SQL acuerdo", monto_potencial=5000)
    assert r["expediente_id"] is not None and r["primer_contacto"] is True
    assert r["faltan_expediente"] is None and r["motivo_expediente"] is None
    etapa, estado, prox, monto = todos(cn, "select etapa::text, estado::text, proxima_accion, monto_potencial_mes "
                                           "from public.expedientes where id = %s", (r["expediente_id"],))[0]
    assert (etapa, estado) == ("por_tomar", "activo")
    assert prox == "Enviar propuesta" and float(monto) == 5000
    assert _eventos(cn, r["expediente_id"], "creado") == 1
    assert uno(cn, "select marca_primer_contacto from public.interacciones where id = %s", (r["interaccion_id"],)) is True


def test_d54_t19_cliente_del_crm_tambien_abre(esc):
    cn, u, _ = esc
    r = registrar(cn, u["edn"], id_crm="PRUEBA_SQL_C1", unidades=None, subsegmento=None)
    assert r["expediente_id"] is not None, r
    assert _eventos(cn, r["expediente_id"], "creado") == 1


@pytest.mark.parametrize("quitar, falta", [
    ("contacto_puesto", "el puesto del contacto"),
    ("contacto_nombre", "el nombre del contacto"),
    ("siguiente_paso", "el siguiente paso"),
])
def test_d54_si_falta_algo_no_abre_y_lo_dice(esc, quitar, falta):
    cn, u, d = esc
    cambios = {quitar: None}
    if quitar == "siguiente_paso":
        cambios["siguiente_fecha"] = None
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], **cambios)
    assert r["expediente_id"] is None and r["primer_contacto"] is False
    assert falta in r["faltan_expediente"], r["faltan_expediente"]
    assert uno(cn, "select count(*) from public.expedientes where cuenta_id = %s", (r["cuenta_id"],)) == 0


def test_d54_sin_unidades_no_abre(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros_sin_unid"], unidades=None)
    assert r["expediente_id"] is None
    assert "las unidades" in r["faltan_expediente"]


def test_d54_hombres_camion_nunca_abre(esc):
    cn, u, _ = esc
    r = registrar(cn, u["edn"], id_crm="PRUEBA_SQL_CHC", subsegmento=None)
    assert r["expediente_id"] is None
    assert r["motivo_expediente"] and HOMBRES in r["motivo_expediente"]
    assert uno(cn, "select count(*) from public.expedientes where cuenta_id = %s", (r["cuenta_id"],)) == 0


def test_d54_pequenos_nunca_abre(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros_peq"], subsegmento=None)
    assert r["expediente_id"] is None
    assert r["motivo_expediente"] and PEQUENOS in r["motivo_expediente"]


def test_d54_segunda_interaccion_no_duplica(esc):
    cn, u, d = esc
    r1 = registrar(cn, u["edn"], prospecto_id=d["pros"])
    r2 = registrar(cn, u["edn2"], prospecto_id=d["pros"], contacto_nombre="PRUEBA_SQL Otro")
    assert r1["expediente_id"] == r2["expediente_id"] and r2["primer_contacto"] is False
    assert r2["faltan_expediente"] is None
    assert _eventos(cn, r1["expediente_id"], "creado") == 1


def test_d54_perdido_se_reabre_con_evento(esc):
    cn, u, d = esc
    r0 = registrar(cn, u["edn"], prospecto_id=d["pros"], siguiente_paso=None, siguiente_fecha=None)
    exp = crear_expediente(cn, r0["cuenta_id"], u["edn"], "propuesta", estado="perdido", motivo_estado="PRUEBA_SQL")
    r = registrar(cn, u["edn"], prospecto_id=d["pros"])
    assert r["expediente_id"] == str(exp) and r["reabierto"] is True and r["primer_contacto"] is True
    etapa, estado, motivo = todos(cn, "select etapa::text, estado::text, motivo_estado from public.expedientes "
                                      "where id = %s", (exp,))[0]
    assert (etapa, estado, motivo) == ("por_tomar", "activo", None)
    ev = todos(cn, "select de, a from public.expediente_eventos where expediente_id = %s and evento = 'reabierto'", (exp,))
    assert ev == [("perdido", "por_tomar")]


def test_d54_perdido_sin_datos_no_se_reabre(esc):
    cn, u, d = esc
    r0 = registrar(cn, u["edn"], prospecto_id=d["pros"], siguiente_paso=None, siguiente_fecha=None)
    exp = crear_expediente(cn, r0["cuenta_id"], u["edn"], "propuesta", estado="perdido")
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], contacto_puesto=None)
    assert r["reabierto"] is False and "el puesto del contacto" in r["faltan_expediente"]
    assert uno(cn, "select estado::text from public.expedientes where id = %s", (exp,)) == "perdido"
    assert _eventos(cn, exp, "reabierto") == 0


# ================================================================ 3. tripartita (D-53, T-17)
def _ejecutivas(cn) -> dict[str, str]:
    return dict(todos(cn, "select clave, nombre from public.ejecutivas_negociacion"))


def _poner_ultima(cn, valor: str) -> None:
    cn.execute("insert into public.configuracion (clave, valor) values ('tripartita_ultima', %s) "
               "on conflict (clave) do update set valor = excluded.valor", (valor,))


def _ultima(cn):
    return uno(cn, "select valor from public.configuracion where clave = 'tripartita_ultima'")


def _tripartita(cn, uid, **cambios):
    return registrar(cn, uid, siguiente_paso="Llamada tripartita", siguiente_fecha=_dia(cn, 2), **cambios)


def test_tripartita_catalogo_ejecutivas(tx):
    ej = _ejecutivas(tx)
    assert {"EJECUTIVO6", "EJECUTIVO7"} <= set(ej)
    assert len(ej) == 2, "la alternancia supone exactamente dos ejecutivas"


def test_tripartita_crea_renglon_y_alterna(esc):
    cn, u, d = esc
    ej = _ejecutivas(cn)
    _poner_ultima(cn, "EJECUTIVO6")
    # Antes de guardar, el contexto ya dice quién participará (sin mover el turno).
    ctx = rpc_json(cn, u["edn"], "select public.contexto_interaccion(null, %s)", (d["pros"],))
    assert ctx["tripartita"]["ejecutiva"] == ej["EJECUTIVO7"]
    assert _ultima(cn) == "EJECUTIVO6"

    r1 = _tripartita(cn, u["edn"], prospecto_id=d["pros"])
    assert r1["tripartita_id"] is not None and r1["ejecutiva"] == ej["EJECUTIVO7"]
    fila = todos(cn, "select cuenta_id, interaccion_id, fecha, edn_id, ejecutiva, estado, creado_por "
                     "from public.tripartitas where id = %s", (r1["tripartita_id"],))[0]
    assert str(fila[0]) == r1["cuenta_id"] and str(fila[1]) == r1["interaccion_id"]
    assert fila[2] == _hoy(cn) + dt.timedelta(days=2)
    assert fila[3] == u["edn"] and fila[4] == "EJECUTIVO7" and fila[5] == "pendiente" and fila[6] == u["edn"]
    assert uno(cn, "select ejecutiva_neg from public.cuentas where id = %s", (r1["cuenta_id"],)) == "EJECUTIVO7"
    assert _ultima(cn) == "EJECUTIVO7"

    r2 = _tripartita(cn, u["edn"], prospecto_id=d["pros_b"])
    assert r2["ejecutiva"] == ej["EJECUTIVO6"]
    assert _ultima(cn) == "EJECUTIVO6"

    # La cuenta conserva su ejecutiva y no mueve el turno.
    r3 = _tripartita(cn, u["edn"], prospecto_id=d["pros"])
    assert r3["ejecutiva"] == ej["EJECUTIVO7"] and r3["tripartita_id"] != r1["tripartita_id"]
    assert _ultima(cn) == "EJECUTIVO6"


def test_tripartita_asesor_del_crm_no_mueve_turno(esc):
    cn, u, _ = esc
    ej = _ejecutivas(cn)
    cn.execute("update public.clientes set asesor = 'EJECUTIVO6' where id_crm = 'PRUEBA_SQL_C1'")
    _poner_ultima(cn, "EJECUTIVO6")
    r = _tripartita(cn, u["edn"], id_crm="PRUEBA_SQL_C1")
    assert r["ejecutiva"] == ej["EJECUTIVO6"]
    assert uno(cn, "select ejecutiva from public.tripartitas where id = %s", (r["tripartita_id"],)) == "EJECUTIVO6"
    assert _ultima(cn) == "EJECUTIVO6"
    assert uno(cn, "select ejecutiva_neg from public.cuentas where id = %s", (r["cuenta_id"],)) == "EJECUTIVO6"


def test_tripartita_sin_paso_tripartita_no_crea(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"])
    assert r["tripartita_id"] is None
    assert uno(cn, "select count(*) from public.tripartitas where cuenta_id = %s", (r["cuenta_id"],)) == 0


@pytest.fixture()
def trip(esc):
    cn, u, d = esc
    _poner_ultima(cn, "EJECUTIVO6")
    r = _tripartita(cn, u["edn"], prospecto_id=d["pros"])
    return cn, u, d, r["tripartita_id"]


@pytest.mark.parametrize("quien", ["edn", "admin", "comercial", "puente"])
def test_marcar_tripartita_participantes(trip, quien):
    cn, u, _, tid = trip
    with como(cn, u[quien]):
        cn.execute("select public.marcar_tripartita(%s, 'PRUEBA_SQL hecha')", (tid,))
    estado, nota, por = todos(cn, "select estado, nota, realizada_por from public.tripartitas where id = %s", (tid,))[0]
    assert (estado, nota, por) == ("realizada", "PRUEBA_SQL hecha", u[quien])


def test_marcar_tripartita_ejecutiva_ligada(trip):
    cn, u, _, tid = trip
    clave = uno(cn, "select ejecutiva from public.tripartitas where id = %s", (tid,))
    cn.execute("update public.ejecutivas_negociacion set perfil_id = %s where clave = %s", (u["negociacion"], clave))
    with como(cn, u["negociacion"]):
        cn.execute("select public.marcar_tripartita(%s)", (tid,))
    assert uno(cn, "select estado from public.tripartitas where id = %s", (tid,)) == "realizada"


@pytest.mark.parametrize("quien", ["edn2", "direccion", "coord_ca", "negociacion"])
def test_marcar_tripartita_ajenos_falla(trip, quien):
    cn, u, _, tid = trip
    falla(cn, u[quien], "select public.marcar_tripartita(%s)", (tid,), match="Solo los participantes")
    assert uno(cn, "select estado from public.tripartitas where id = %s", (tid,)) == "pendiente"


def test_marcar_tripartita_dos_veces_falla(trip):
    cn, u, _, tid = trip
    with como(cn, u["edn"]):
        cn.execute("select public.marcar_tripartita(%s)", (tid,))
    falla(cn, u["edn"], "select public.marcar_tripartita(%s)", (tid,), match="ya está marcada")


def test_marcar_tripartita_anon(trip):
    cn, _, _, tid = trip
    falla(cn, None, "select public.marcar_tripartita(%s)", (tid,), exc=INSUF, rol_pg="anon")


@pytest.mark.parametrize("quien, ve", [
    ("edn", True), ("edn2", False), ("admin", True), ("direccion", True), ("comercial", True), ("puente", True),
    ("coord_ca", False), ("negociacion", False),
])
def test_rls_tripartitas_lectura(trip, quien, ve):
    cn, u, _, tid = trip
    n = como_uno(cn, u[quien], "select count(*) from public.tripartitas where id = %s", (tid,))
    assert n == (1 if ve else 0)


def test_rls_tripartitas_ejecutiva_ligada_ve(trip):
    cn, u, _, tid = trip
    clave = uno(cn, "select ejecutiva from public.tripartitas where id = %s", (tid,))
    cn.execute("update public.ejecutivas_negociacion set perfil_id = %s where clave = %s", (u["negociacion"], clave))
    assert como_uno(cn, u["negociacion"], "select count(*) from public.tripartitas where id = %s", (tid,)) == 1


@pytest.mark.parametrize("rol", ROLES)
def test_rls_tripartitas_nadie_escribe_directo(trip, rol):
    cn, u, _, tid = trip
    falla(cn, u[rol], "update public.tripartitas set estado = 'realizada' where id = %s", (tid,), exc=INSUF)
    falla(cn, u[rol], "delete from public.tripartitas where id = %s", (tid,), exc=INSUF)
    falla(cn, u[rol], "insert into public.tripartitas (cuenta_id, fecha, ejecutiva) "
                      "select cuenta_id, public.hoy_negocio(), ejecutiva from public.tripartitas where id = %s", (tid,), exc=INSUF)


def test_rls_tripartitas_anon(trip):
    cn, _, _, _ = trip
    falla(cn, None, "select count(*) from public.tripartitas", exc=INSUF, rol_pg="anon")


# ================================================================ 4. contexto_interaccion (D-52, T-18)
def test_contexto_contactos_sin_genericos_y_con_interacciones(esc):
    cn, u, _ = esc
    cn.execute("insert into public.contactos_crm (sisflota_folio, cont_folio, cuenta, contacto, puesto, celular, nombre_generico) "
               "values ('PRUEBA_SQL_SF', '1', 'PRUEBA_SQL_CTA1', 'PRUEBA_SQL Juan Real', 'Gerente', '5511111111', false), "
               "       ('PRUEBA_SQL_SF', '2', 'PRUEBA_SQL_CTA1', 'PRUEBA_SQL COMPRAS', null, '5522222222', true)")
    registrar(cn, u["edn"], id_crm="PRUEBA_SQL_C1", contacto_nombre="PRUEBA_SQL Ana Previa", contacto_puesto="Dueña")
    ctx = rpc_json(cn, u["edn"], "select public.contexto_interaccion(%s, null)", ("PRUEBA_SQL_C1",))
    assert ctx["otra_zona"] is False
    nombres = {c["nombre"]: c for c in ctx["contactos"]}
    assert "PRUEBA_SQL Juan Real" in nombres and nombres["PRUEBA_SQL Juan Real"]["origen"] == "crm"
    assert "PRUEBA_SQL Ana Previa" in nombres and nombres["PRUEBA_SQL Ana Previa"]["origen"] == "interaccion"
    assert nombres["PRUEBA_SQL Ana Previa"]["puesto"] == "Dueña"
    assert "PRUEBA_SQL COMPRAS" not in nombres


def test_contexto_otra_zona_sin_contactos(esc):
    cn, u, _ = esc
    cn.execute("insert into public.contactos_crm (sisflota_folio, cont_folio, cuenta, contacto, puesto, nombre_generico) "
               "values ('PRUEBA_SQL_SF', '1', 'PRUEBA_SQL_CTA1', 'PRUEBA_SQL Juan Real', 'Gerente', false)")
    registrar(cn, u["edn"], id_crm="PRUEBA_SQL_C1")
    ctx = rpc_json(cn, u["edn2"], "select public.contexto_interaccion(%s, null)", ("PRUEBA_SQL_C1",))
    assert ctx["otra_zona"] is True
    assert ctx["contactos"] == []
    assert ctx["ultimo"] is None
    assert ctx["expediente"] is None or set(ctx["expediente"]) <= {"estado"}
    assert not (llaves_recursivas(ctx) & LLAVES_SENSIBLES)


@pytest.mark.parametrize("rol", ["comercial", "direccion", "coord_ca", "negociacion"])
def test_contexto_roles_sin_permiso(esc, rol):
    cn, u, _ = esc
    falla(cn, u[rol], "select public.contexto_interaccion('PRUEBA_SQL_C1', null)", match="No tienes permiso")


# ================================================================ 5. semana de campo (D-51, T-18)
@pytest.mark.parametrize("plaza, desde, hasta, msg", [
    ("PRUEBA_SQL_NO_EXISTE", 0, 3, "plaza del catálogo"),
    (PLAZA1, 0, 7, "máximo 7 días"),
    (PLAZA1, -10, -4, "ya pasaron"),
    (PLAZA1, 3, 1, "Revisa las fechas"),
])
def test_semana_validaciones(esc, plaza, desde, hasta, msg):
    cn, u, _ = esc
    falla(cn, u["edn"], "select public.iniciar_semana_campo(%s, public.hoy_negocio() + %s::int, public.hoy_negocio() + %s::int)",
          (plaza, desde, hasta), match=msg)
    assert uno(cn, "select count(*) from public.semanas_campo where usuario_id = %s", (u["edn"],)) == 0


def test_semana_siete_dias_y_una_activa(esc):
    cn, u, _ = esc
    s1 = como_uno(cn, u["edn"], "select public.iniciar_semana_campo(%s, public.hoy_negocio(), public.hoy_negocio() + 6)", (PLAZA1,))
    s2 = como_uno(cn, u["edn"], "select public.iniciar_semana_campo(%s, public.hoy_negocio(), public.hoy_negocio() + 2)", (PLAZA2,))
    assert s1 and s2 and s1 != s2
    activas = todos(cn, "select plaza from public.semanas_campo where usuario_id = %s and terminada_en is null", (u["edn"],))
    assert activas == [(PLAZA2,)]


@pytest.mark.parametrize("rol", [r for r in ROLES if r != "edn"])
def test_semana_solo_edn(esc, rol):
    cn, u, _ = esc
    falla(cn, u[rol], "select public.iniciar_semana_campo(%s, public.hoy_negocio(), public.hoy_negocio() + 2)", (PLAZA1,),
          match="Solo el EDN")


def test_semana_anon(esc):
    cn, _, _ = esc
    # current_date a propósito: anon tampoco ejecuta hoy_negocio() y el rechazo debe venir de iniciar_semana_campo.
    falla(cn, None, "select public.iniciar_semana_campo(%s, current_date, current_date + 2)", (PLAZA1,),
          exc=INSUF, rol_pg="anon")
    falla(cn, None, "select public.terminar_semana_campo()", exc=INSUF, rol_pg="anon")


def test_rls_semanas_campo(esc):
    cn, u, _ = esc
    sid = como_uno(cn, u["edn"], "select public.iniciar_semana_campo(%s, public.hoy_negocio(), public.hoy_negocio() + 2)", (PLAZA1,))
    q = "select count(*) from public.semanas_campo where id = %s"
    assert como_uno(cn, u["edn"], q, (sid,)) == 1
    assert como_uno(cn, u["edn2"], q, (sid,)) == 0
    for r in ("admin", "puente", "comercial"):
        assert como_uno(cn, u[r], q, (sid,)) == 1, r
    for r in ("direccion", "coord_ca", "negociacion"):
        assert como_uno(cn, u[r], q, (sid,)) == 0, r
    falla(cn, u["edn"], "update public.semanas_campo set hasta = public.hoy_negocio() + 30 where id = %s", (sid,), exc=INSUF)
    falla(cn, u["edn"], "insert into public.semanas_campo (usuario_id, plaza, desde, hasta) "
                        "values (%s, %s, public.hoy_negocio(), public.hoy_negocio())", (u["edn"], PLAZA2), exc=INSUF)
    falla(cn, None, "select count(*) from public.semanas_campo", exc=INSUF, rol_pg="anon")


@pytest.fixture()
def agenda_campo(esc):
    """EDN de Z1 con compromisos vencidos en PLAZA1 y en PLAZA2, y una tarea de Crédito Express en PLAZA1."""
    cn, u, d = esc
    k1 = crear_cuenta(cn, "PRUEBA_SQL_K_PLAZA1", Z1, edn_id=u["edn"], ciudad=CIUDAD1)
    k2 = crear_cuenta(cn, "PRUEBA_SQL_K_PLAZA2", Z1, edn_id=u["edn"], ciudad=CIUDAD2)
    for k in (k1, k2):
        crear_interaccion(cn, k, u["edn"], dias=-3, resultado="sin_interes_por_ahora",
                          contacto_nombre="PRUEBA_SQL X", siguiente_paso="Enviar propuesta", siguiente_dias=-1)
    cn.execute("insert into public.credito_express (idcliente, cliente, fecha_lista, limite, saldo, vencido) "
               "values ('PRUEBA_SQL_CTA1', 'PRUEBA_SQL_C1 EMPRESA', public.hoy_negocio() - 5, 50000, 20000, 3000)")
    return cn, u, d, str(k1), str(k2)


def test_semana_campo_solo_renglones_de_la_plaza_y_regresan(agenda_campo):
    cn, u, _, k1, k2 = agenda_campo
    antes = _agenda(cn, u["edn"])
    assert antes["semana_campo"] is None
    ids_antes = {f.get("cuenta_id") for f in antes["filas"]}
    assert {k1, k2} <= ids_antes
    fuera_antes = [f for f in antes["filas"] if f.get("plaza") != PLAZA1]
    assert any(f.get("cuenta_id") == k2 for f in fuera_antes)

    como_uno(cn, u["edn"], "select public.iniciar_semana_campo(%s, public.hoy_negocio(), public.hoy_negocio() + 4)", (PLAZA1,))
    dur = _agenda(cn, u["edn"])
    assert dur["filas"], "la agenda de campo no debe quedar vacía en este escenario"
    otras = [f for f in dur["filas"] if f.get("plaza") != PLAZA1]
    assert otras == [], otras
    ids_dur = {f.get("cuenta_id") for f in dur["filas"]}
    assert k1 in ids_dur and k2 not in ids_dur
    assert any(f["tipo"] == "credito_express" for f in dur["filas"])
    sc = dur["semana_campo"]
    assert sc["plaza"] == PLAZA1 and sc["otra_zona"] is False
    assert sc["pospuestos"] == len(fuera_antes) >= 1
    t = rpc_json(cn, u["edn"], "select public.tablero_edn()")
    assert t["semana_campo"]["plaza"] == PLAZA1

    como_uno(cn, u["edn"], "select public.terminar_semana_campo()")
    despues = _agenda(cn, u["edn"])
    assert despues["semana_campo"] is None
    assert {f.get("cuenta_id") for f in despues["filas"]} == ids_antes
    assert rpc_json(cn, u["edn"], "select public.tablero_edn()")["semana_campo"] is None


def test_semana_campo_vencida_no_aplica(agenda_campo):
    cn, u, _, k1, k2 = agenda_campo
    como_uno(cn, u["edn"], "select public.iniciar_semana_campo(%s, public.hoy_negocio(), public.hoy_negocio() + 2)", (PLAZA1,))
    cn.execute("update public.semanas_campo set desde = public.hoy_negocio() - 6, hasta = public.hoy_negocio() - 1 where usuario_id = %s",
               (u["edn"],))
    ag = _agenda(cn, u["edn"])
    assert ag["semana_campo"] is None
    assert {k1, k2} <= {f.get("cuenta_id") for f in ag["filas"]}


def test_semana_campo_otra_zona_sin_cifras_t18(agenda_campo):
    """Plaza de otra zona: las cuentas de Z2 aparecen, pero sin % de caída, participación, saldo ni ventas."""
    cn, u, _, k1, k2 = agenda_campo
    venta_ly = 98765.0
    # Cliente de Z2 en PLAZA2 con potencial alto y baja participación.
    cn.execute("update public.clientes set potencial_llantas_mes = 20, participacion = 0.123 where id_crm = 'PRUEBA_SQL_C2'")
    # Caída según _caida_clientes (histórico mensual: año de corte vs año anterior, mes 1).
    corte = uno(cn, "select max(anio) from public.ventas_hist_mensual")
    if corte is None:
        pytest.skip("Sin histórico mensual en dev")
    cn.execute("insert into public.ventas_hist_mensual (idcliente, cliente, subsegmento, linea_negocio, sucursal, anio, mes, "
               " venta, utilidad_bruta, piezas) values "
               "('PRUEBA_SQL_CTA2', 'PRUEBA cliente', %s, 'LlantaCamion', %s, %s, 1, 100, 15, 1), "
               "('PRUEBA_SQL_CTA2', 'PRUEBA cliente', %s, 'LlantaCamion', %s, %s, 1, %s, 15, 10)",
               (GRANDES, SUC2, corte, GRANDES, SUC2, corte - 1, venta_ly))
    pct = uno(cn, "select pct from public._caida_clientes() where idcliente = 'PRUEBA_SQL_CTA2'")
    assert pct is not None and pct < 60
    # Prospecto de la lista objetivo de Z2 en PLAZA2.
    crear_prospecto(cn, "PRUEBA_SQL_TOP2", CIUDAD2, subsegmento=GRANDES, en_top=True, lugar_top=1)
    recalcular(cn)

    como_uno(cn, u["edn"], "select public.iniciar_semana_campo(%s, public.hoy_negocio(), public.hoy_negocio() + 4)", (PLAZA2,))
    ag = _agenda(cn, u["edn"])
    sc = ag["semana_campo"]
    assert sc["plaza"] == PLAZA2 and sc["otra_zona"] is True
    assert all(f.get("plaza") == PLAZA2 for f in ag["filas"]), [f for f in ag["filas"] if f.get("plaza") != PLAZA2]
    tipos = {f["tipo"] for f in ag["filas"]}
    assert {"caida", "potencial", "top"} <= tipos, tipos
    assert k2 in {f.get("cuenta_id") for f in ag["filas"]}   # la propia de PLAZA2 sigue
    ajenas = [f for f in ag["filas"] if f.get("propia") is False]
    assert ajenas
    for f in ajenas:
        assert "%" not in (f.get("chip") or ""), f
        assert f.get("con_saldo_vencido") is None, f
        assert not ({"participacion", "venta_ly", "venta_ty", "pct", "caida_pct"} & set(f)), f
        assert not (llaves_recursivas(f) & LLAVES_SENSIBLES), f


@pytest.mark.parametrize("tipo", ["caida", "potencial"])
def test_semana_campo_otra_zona_no_filtra_venta_ni_participacion_derivadas(agenda_campo, tipo):
    """T-18 estricto: ningún valor del renglón ajeno deja reconstruir la venta del año anterior (caída) ni la
    participación (potencial × (1 − participación))."""
    cn, u, _, _, _ = agenda_campo
    venta_ly = 98765.0
    potencial, part = 20.0, 0.123
    cn.execute("update public.clientes set potencial_llantas_mes = %s, participacion = %s where id_crm = 'PRUEBA_SQL_C2'",
               (potencial, part))
    corte = uno(cn, "select max(anio) from public.ventas_hist_mensual")
    if corte is None:
        pytest.skip("Sin histórico mensual en dev")
    cn.execute("insert into public.ventas_hist_mensual (idcliente, cliente, subsegmento, linea_negocio, sucursal, anio, mes, "
               " venta, utilidad_bruta, piezas) values "
               "('PRUEBA_SQL_CTA2', 'PRUEBA cliente', %s, 'LlantaCamion', %s, %s, 1, 100, 15, 1), "
               "('PRUEBA_SQL_CTA2', 'PRUEBA cliente', %s, 'LlantaCamion', %s, %s, 1, %s, 15, 10)",
               (GRANDES, SUC2, corte, GRANDES, SUC2, corte - 1, venta_ly))
    recalcular(cn)
    como_uno(cn, u["edn"], "select public.iniciar_semana_campo(%s, public.hoy_negocio(), public.hoy_negocio() + 4)", (PLAZA2,))
    ag = _agenda(cn, u["edn"])
    ajenas = [f for f in ag["filas"] if f.get("propia") is False and f.get("id_crm") == "PRUEBA_SQL_C2"
              and f["tipo"] == tipo]
    assert len(ajenas) == 1
    derivados = {round(venta_ly, 2), round(potencial * (1 - part), 2)}
    assert not (_valores_numericos(ajenas[0]) & derivados), ajenas[0]


def test_contexto_en_semana_de_otra_zona(agenda_campo):
    cn, u, _, _, _ = agenda_campo
    cn.execute("insert into public.contactos_crm (sisflota_folio, cont_folio, cuenta, contacto, puesto, nombre_generico) "
               "values ('PRUEBA_SQL_SF', '9', 'PRUEBA_SQL_CTA2', 'PRUEBA_SQL Contacto Z2', 'Gerente', false)")
    como_uno(cn, u["edn"], "select public.iniciar_semana_campo(%s, public.hoy_negocio(), public.hoy_negocio() + 4)", (PLAZA2,))
    ctx = rpc_json(cn, u["edn"], "select public.contexto_interaccion('PRUEBA_SQL_C2', null)")
    assert ctx["otra_zona"] is True and ctx["contactos"] == []
    # D-33: aun así puede registrar la interacción y la cuenta sigue con el EDN de Z2.
    r = registrar(cn, u["edn"], id_crm="PRUEBA_SQL_C2", siguiente_paso=None, siguiente_fecha=None)
    assert uno(cn, "select edn_id from public.cuentas where id = %s", (r["cuenta_id"],)) == u["edn2"]


# ================================================================ 6. caída (D-58)
def _meses_caida(cn) -> list[tuple[int, int]]:
    """Últimos 3 meses completos según la última venta (calendario, independiente de la función)."""
    f = uno(cn, "select max(fecha) from public.ventas")
    if f is None:
        pytest.skip("Dev sin ventas")
    a, m = f.year, f.month
    if f.day != calendar.monthrange(a, m)[1]:
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)
    meses = []
    for _ in range(3):
        meses.append((a, m))
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)
    for a, m in meses:
        if not uno(cn, "select exists (select 1 from public.ventas where anio = %s and mes = %s)", (a, m)):
            pytest.skip(f"Dev sin ventas de {a}-{m:02d}")
    return meses


def _compra(cn, idcliente: str, anio: int, mes: int, venta: float, sucursal: str) -> None:
    """Venta de Llanta Camión en el mes: diaria si el mes vive en ventas; si no, histórico mensual."""
    if uno(cn, "select exists (select 1 from public.ventas where anio = %s and mes = %s)", (anio, mes)):
        cn.execute("insert into public.ventas (fecha, anio, mes, idcliente, cliente, segmento, subsegmento, linea_negocio, "
                   " sucursal, venta, utilidad_bruta, unidades) values (make_date(%s, %s, 1), %s, %s, %s, 'PRUEBA cliente', "
                   " 'TYCMORS', %s, 'LlantaCamion', %s, %s, %s, 1)",
                   (anio, mes, anio, mes, idcliente, GRANDES, sucursal, venta, venta * 0.15))
    else:
        cn.execute("insert into public.ventas_hist_mensual (idcliente, cliente, subsegmento, linea_negocio, sucursal, anio, "
                   " mes, venta, utilidad_bruta, piezas) values (%s, 'PRUEBA cliente', %s, 'LlantaCamion', %s, %s, %s, %s, %s, 1)",
                   (idcliente, GRANDES, sucursal, anio, mes, venta, venta * 0.15))


@pytest.fixture()
def caida(esc):
    cn, u, d = esc
    max_antes = uno(cn, "select max(fecha) from public.ventas")
    meses = _meses_caida(cn)
    crear_cliente(cn, "PRUEBA_SQL_C1OK", "PRUEBA_SQL_CTA1OK", SUC1)
    # Z1 con caída (1 %), Z1 sin caída (90 %), Z2 con caída (1 %).
    for a, m in meses:
        for cta, ty, suc in (("PRUEBA_SQL_CTA1", 100, SUC1), ("PRUEBA_SQL_CTA1OK", 9000, SUC1),
                             ("PRUEBA_SQL_CTA2", 100, SUC2)):
            _compra(cn, cta, a, m, ty, suc)
            _compra(cn, cta, a - 1, m, 10000, suc)
    recalcular(cn)
    assert uno(cn, "select max(fecha) from public.ventas") == max_antes
    return cn, u, d


def test_caida_3m_calculo(caida):
    cn, _, _ = caida
    res = {r[0]: r[1:] for r in todos(cn, "select idcliente, venta_ty, venta_ly, pct from public._caida_3m() "
                                          "where idcliente like 'PRUEBA_SQL%%'")}
    assert tuple(float(x) for x in res["PRUEBA_SQL_CTA1"]) == (300, 30000, 1)
    assert float(res["PRUEBA_SQL_CTA1OK"][2]) == 90
    assert float(res["PRUEBA_SQL_CTA2"][2]) == 1


def test_caida_edn_solo_su_zona_y_menor_60(caida):
    cn, u, _ = caida
    res = rpc_json(cn, u["edn"], "select public.buscar_clientes(p_caida => true)")
    filas = res["filas"]
    ids = {f["id_crm"] for f in filas}
    assert "PRUEBA_SQL_C1" in ids
    assert "PRUEBA_SQL_C1OK" not in ids and "PRUEBA_SQL_C2" not in ids
    for f in filas:
        assert f["tipo"] == "cliente" and f["zona"] == Z1, f
        assert f["caida_pct"] is not None and float(f["caida_pct"]) < 60, f
    # Aunque pida otra zona, la base le fuerza la suya.
    res2 = rpc_json(cn, u["edn"], "select public.buscar_clientes(p_zona => %s, p_caida => true)", (Z2,))
    assert {f["zona"] for f in res2["filas"]} <= {Z1}
    assert "PRUEBA_SQL_C2" not in {f["id_crm"] for f in res2["filas"]}


def test_caida_otros_roles_ven_todas_las_zonas(caida):
    cn, u, _ = caida
    res = rpc_json(cn, u["comercial"], "select public.buscar_clientes(p_texto => 'PRUEBA_SQL', p_caida => true)")
    ids = {f["id_crm"] for f in res["filas"]}
    assert {"PRUEBA_SQL_C1", "PRUEBA_SQL_C2"} <= ids and "PRUEBA_SQL_C1OK" not in ids
    assert all(float(f["caida_pct"]) < 60 for f in res["filas"])


def test_caida_en_ficha(caida):
    cn, u, _ = caida
    assert float(rpc_json(cn, u["edn"], "select public.ficha_cliente_v2('PRUEBA_SQL_C1', null)")["caida_3m"]) == 1


# ================================================================ 7. ficha_cliente_v2 y buscar_clientes (D-50, D-57, D-25)
@pytest.fixture()
def ficha(esc):
    cn, u, d = esc
    cn.execute("update public.clientes set potencial_llantas_mes = 33.3, participacion = 0.25 where id_crm = 'PRUEBA_SQL_C1'")
    cn.execute("insert into public.credito_express (idcliente, cliente, tipo, plazo, fecha_lista, limite, saldo, vencido) "
               "values ('PRUEBA_SQL_CTA1', 'PRUEBA_SQL_C1 EMPRESA', 'PRUEBA', '30', public.hoy_negocio() - 5, 50000, 20000, 3000)")
    return cn, u, d


def test_ficha_v2_edn_sin_llaves_sensibles(ficha):
    cn, u, _ = ficha
    f = rpc_json(cn, u["edn"], "select public.ficha_cliente_v2('PRUEBA_SQL_C1', null)")
    assert not (llaves_recursivas(f) & LLAVES_SENSIBLES), llaves_recursivas(f) & LLAVES_SENSIBLES
    assert float(f["potencial"]) == 33.3 and float(f["participacion"]) == 0.25
    ce = f["credito_express"]
    assert ce["pendiente"] is True and ce["fecha_lista"] == _dia(cn, -5)
    assert not (set(ce) & LLAVES_CE_SENSIBLES)
    assert not (_valores_numericos(f["credito_express"]) & {50000.0, 20000.0, 3000.0})
    assert f["puede_entregar_ce"] is True
    assert "compra_12m" in f


def test_ficha_v2_edn_otra_zona_sin_acceso(ficha):
    cn, u, _ = ficha
    falla(cn, u["edn2"], "select public.ficha_cliente_v2('PRUEBA_SQL_C1', null)", match="No tienes acceso")


@pytest.mark.parametrize("rol, puede", [("puente", True), ("admin", True), ("comercial", False), ("direccion", False)])
def test_ficha_v2_puede_entregar_por_rol(ficha, rol, puede):
    cn, u, _ = ficha
    f = rpc_json(cn, u[rol], "select public.ficha_cliente_v2('PRUEBA_SQL_C1', null)")
    assert f["puede_entregar_ce"] is puede
    assert not (set(f["credito_express"]) & LLAVES_CE_SENSIBLES)


def test_ficha_v2_prospecto_potencial(ficha):
    cn, u, d = ficha
    f = rpc_json(cn, u["edn"], "select public.ficha_cliente_v2(null, %s)", (d["pros"],))
    factor = float(uno(cn, "select public.config_num('llantas_por_camion_anio')") or 10)
    assert float(f["potencial"]) == round(25 * factor / 12, 1)
    assert f["participacion"] is None
    assert not (llaves_recursivas(f) & LLAVES_SENSIBLES)


def test_buscar_clientes_edn_potencial_participacion_ce(ficha):
    cn, u, _ = ficha
    res = rpc_json(cn, u["edn"], "select public.buscar_clientes(p_texto => 'PRUEBA_SQL_C1')")
    assert not (llaves_recursivas(res) & LLAVES_SENSIBLES)
    assert not (llaves_recursivas(res) & LLAVES_CE_SENSIBLES)
    fila = next(f for f in res["filas"] if f["id_crm"] == "PRUEBA_SQL_C1")
    assert float(fila["potencial"]) == 33.3 and float(fila["participacion"]) == 0.25
    assert fila["credito_express"] is True
    assert {"caida_pct", "plaza"} <= set(fila)
    assert fila["plaza"] == PLAZA1


def test_buscar_clientes_edn_no_ve_otra_zona(ficha):
    cn, u, _ = ficha
    res = rpc_json(cn, u["edn"], "select public.buscar_clientes(p_texto => 'PRUEBA_SQL')")
    assert {f["zona"] for f in res["filas"]} <= {Z1}
    assert "PRUEBA_SQL_C2" not in {f["id_crm"] for f in res["filas"]}


def test_buscar_clientes_firma_vieja_eliminada(tx):
    assert uno(tx, "select to_regprocedure('public.buscar_clientes(text, text, text, text, text, int)')") is None


# ================================================================ 8. entregar_credito_express (D-57, T-16)
def _pendiente(cn, idcliente: str) -> bool:
    return uno(cn, "select exists (select 1 from public._credito_express_pendiente() where idcliente = %s)", (idcliente,))


@pytest.mark.parametrize("quien", ["edn", "puente", "admin"])
def test_ce_entrega_permitida_y_deja_de_estar_pendiente(ficha, quien):
    cn, u, _ = ficha
    assert _pendiente(cn, "PRUEBA_SQL_CTA1") is True
    if quien == "edn":
        assert any(f["tipo"] == "credito_express" and f["id_crm"] == "PRUEBA_SQL_C1" for f in _agenda(cn, u["edn"])["filas"])
    with como(cn, u[quien]):
        cn.execute("select public.entregar_credito_express('PRUEBA_SQL_CTA1', 'PRUEBA_SQL entregado')")
    assert _pendiente(cn, "PRUEBA_SQL_CTA1") is False
    fila = todos(cn, "select usuario_id, comentario from public.credito_express_entregas where idcliente = 'PRUEBA_SQL_CTA1'")
    assert fila == [(u[quien], "PRUEBA_SQL entregado")]
    assert rpc_json(cn, u["edn"], "select public.ficha_cliente_v2('PRUEBA_SQL_C1', null)")["credito_express"] is None
    assert not any(f["tipo"] == "credito_express" and f["id_crm"] == "PRUEBA_SQL_C1"
                   for f in _agenda(cn, u["edn"])["filas"])
    res = rpc_json(cn, u["edn"], "select public.buscar_clientes(p_texto => 'PRUEBA_SQL_C1')")
    assert next(f for f in res["filas"] if f["id_crm"] == "PRUEBA_SQL_C1")["credito_express"] is False


@pytest.mark.parametrize("quien, msg", [("edn2", "no es de tu zona"), ("comercial", "No tienes permiso"),
                                         ("direccion", "No tienes permiso"), ("coord_ca", "No tienes permiso"),
                                         ("negociacion", "No tienes permiso")])
def test_ce_entrega_no_permitida(ficha, quien, msg):
    cn, u, _ = ficha
    falla(cn, u[quien], "select public.entregar_credito_express('PRUEBA_SQL_CTA1')", match=msg)
    assert _pendiente(cn, "PRUEBA_SQL_CTA1") is True


def test_ce_entrega_cliente_fuera_de_lista(ficha):
    cn, u, _ = ficha
    falla(cn, u["admin"], "select public.entregar_credito_express('PRUEBA_SQL_CTA2')", match="no está en la lista")


def test_ce_entrega_anterior_a_la_lista_no_cuenta(ficha):
    """T-16: una entrega de antes de la fecha de la lista no cierra la tarea."""
    cn, u, _ = ficha
    cn.execute("insert into public.credito_express_entregas (idcliente, usuario_id, fecha) "
               "values ('PRUEBA_SQL_CTA1', %s, now() - interval '30 days')", (u["admin"],))
    assert _pendiente(cn, "PRUEBA_SQL_CTA1") is True


def test_ce_entrega_deja_bitacora_si_hay_expediente(ficha):
    cn, u, _ = ficha
    r = registrar(cn, u["edn"], id_crm="PRUEBA_SQL_C1")
    assert r["expediente_id"]
    with como(cn, u["edn"]):
        cn.execute("select public.entregar_credito_express('PRUEBA_SQL_CTA1')")
    assert uno(cn, "select count(*) from public.credito_bitacora where expediente_id = %s "
                   "and estatus = 'documentacion_entregada_cartera'", (r["expediente_id"],)) == 1


def test_ce_anon(ficha):
    cn, _, _ = ficha
    falla(cn, None, "select public.entregar_credito_express('PRUEBA_SQL_CTA1')", exc=INSUF, rol_pg="anon")


# ================================================================ 9. tablero_edn (D-48)
def test_tablero_edn_llaves_y_cuota(esc):
    cn, u, _ = esc
    t = rpc_json(cn, u["edn"], "select public.tablero_edn()")
    assert {"cuentas_nuevas", "meta_cuentas", "piezas_nuevas", "meta_piezas", "cierre_cuentas", "cierre_piezas",
            "cuentas_anio", "cuota_anio"} <= set(t)
    assert t["cuota_anio"] == 36
    assert t["zona"] == Z1
    assert t["meta_cuentas"] == int(uno(cn, "select public.config_num('cuentas_edn_mes')"))
    assert not (llaves_recursivas(t) & LLAVES_SENSIBLES)


def test_tablero_edn_zona_real_con_metas(tx):
    cn = tx
    fila = todos(cn, "select md.clave, md.anio, md.mes, md.piezas, md.cuentas from public.metas_detalle md "
                     "where md.tipo = 'edn' and (md.anio, md.mes) = (select extract(year from max(fecha))::int, "
                     "extract(month from max(fecha))::int from public.ventas) limit 1")
    if not fila:
        pytest.skip("Sin metas_detalle del mes de la última venta en dev")
    zona, anio, mes, piezas, cuentas = fila[0]
    edn = crear_usuario(cn, "edn", zona=zona, nombre="PRUEBA_SQL_EDN_META")
    t = rpc_json(cn, edn, "select public.tablero_edn()")
    assert (t["anio"], t["mes"]) == (anio, mes)
    assert t["meta_cuentas"] == cuentas and t["meta_piezas"] == piezas
    assert t["cuota_anio"] == 36
    assert t["cierre_cuentas"] is not None and t["cierre_piezas"] is not None
    assert not (llaves_recursivas(t) & LLAVES_SENSIBLES)


def test_tablero_edn_sin_sesion(tx):
    cn = tx
    crear_zonas(cn)
    inactivo = crear_usuario(cn, "edn", zona=Z1, activo=False)
    falla(cn, inactivo, "select public.tablero_edn()", match="sesión no válida")


# ================================================================ 10. seguridad de la migración 0014
TABLAS_NUEVAS = ["tripartitas", "semanas_campo", "ejecutivas_negociacion"]
FUNCIONES_NUEVAS = [
    "public.iniciar_semana_campo(text, date, date)", "public.terminar_semana_campo()",
    "public.entregar_credito_express(text, text)", "public.marcar_tripartita(uuid, text)",
    "public.contexto_interaccion(text, uuid)", "public.registrar_interaccion(jsonb)",
    "public.buscar_clientes(text, text, text, text, text, int, boolean)", "public.filtros_clientes()",
    "public.ficha_cliente_v2(text, uuid)", "public.tablero_edn()", "public.agenda_edn(uuid)",
]
FUNCIONES_INTERNAS = ["public._caida_3m()", "public._credito_express_pendiente()",
                      "public._ejecutiva_cuenta(uuid, boolean)", "public._semana_campo(uuid)",
                      "public.plaza_de_ciudad(text)", "public.plaza_de_cuenta(uuid)"]  # revisor E3


@pytest.mark.parametrize("tabla", TABLAS_NUEVAS)
def test_tablas_nuevas_rls_y_sin_anon(tx, tabla):
    cn = tx
    assert uno(cn, "select relrowsecurity from pg_class where oid = %s::regclass", (f"public.{tabla}",)) is True
    for priv in ("select", "insert", "update", "delete", "truncate", "references", "trigger"):
        assert uno(cn, "select has_table_privilege('anon', %s, %s)", (f"public.{tabla}", priv)) is False, priv
    falla(cn, None, f"select count(*) from public.{tabla}", exc=INSUF, rol_pg="anon")
    pol_anon = uno(cn, "select count(*) from pg_policies where schemaname = 'public' and tablename = %s "
                       "and ('anon' = any(roles) or 'public' = any(roles))", (tabla,))
    assert pol_anon == 0


@pytest.mark.parametrize("tabla", ["tripartitas", "semanas_campo"])
def test_tablas_nuevas_authenticated_solo_lee(tx, tabla):
    cn = tx
    assert uno(cn, "select has_table_privilege('authenticated', %s, 'select')", (f"public.{tabla}",)) is True
    for priv in ("insert", "update", "delete"):
        assert uno(cn, "select has_table_privilege('authenticated', %s, %s)", (f"public.{tabla}", priv)) is False, priv


@pytest.mark.parametrize("rol", ROLES)
def test_rls_ejecutivas_lectura_y_escritura(esc, rol):
    cn, u, _ = esc
    assert como_uno(cn, u[rol], "select count(*) from public.ejecutivas_negociacion "
                                "where clave in ('EJECUTIVO6', 'EJECUTIVO7')") == 2
    n = len(como_todos(cn, u[rol], "update public.ejecutivas_negociacion set nombre = nombre "
                                   "where clave = 'EJECUTIVO6' returning clave"))
    assert n == (1 if rol == "admin" else 0)
    if rol != "admin":
        falla(cn, u[rol], "insert into public.ejecutivas_negociacion (clave, nombre) values ('PRUEBA_SQL_EJ', 'x')")


def test_rls_ejecutivas_inactivo_no_ve(esc):
    cn, _, _ = esc
    inactivo = crear_usuario(cn, "edn", zona=Z1, activo=False)
    assert como_uno(cn, inactivo, "select count(*) from public.ejecutivas_negociacion") == 0


@pytest.mark.parametrize("firma", FUNCIONES_NUEVAS)
def test_funciones_nuevas_sin_anon(tx, firma):
    cn = tx
    assert uno(cn, "select has_function_privilege('anon', %s, 'execute')", (firma,)) is False
    assert uno(cn, "select has_function_privilege('authenticated', %s, 'execute')", (firma,)) is True
    assert uno(cn, "select prosecdef from pg_proc where oid = %s::regprocedure", (firma,)) is True
    cfg = uno(cn, "select array_to_string(proconfig, ',') from pg_proc where oid = %s::regprocedure", (firma,))
    assert cfg and "search_path=" in cfg


@pytest.mark.parametrize("firma", FUNCIONES_INTERNAS)
def test_funciones_internas_sin_ejecucion(tx, firma):
    cn = tx
    for r in ("anon", "authenticated", "public"):
        if r == "public":
            acl = uno(cn, "select coalesce(array_to_string(proacl, ','), '') from pg_proc where oid = %s::regprocedure", (firma,))
            assert not any(a.startswith("=") for a in acl.split(",") if a), acl
        else:
            assert uno(cn, "select has_function_privilege(%s, %s, 'execute')", (r, firma)) is False, r
    cfg = uno(cn, "select array_to_string(proconfig, ',') from pg_proc where oid = %s::regprocedure", (firma,))
    assert cfg and "search_path=" in cfg


@pytest.mark.parametrize("sql", ["select * from public._caida_3m()", "select * from public._credito_express_pendiente()",
                                 "select public._semana_campo(auth.uid())",
                                 "select public._ejecutiva_cuenta(gen_random_uuid(), false)"])
def test_funciones_internas_authenticated_falla(esc, sql):
    cn, u, _ = esc
    falla(cn, u["admin"], sql, exc=INSUF)
