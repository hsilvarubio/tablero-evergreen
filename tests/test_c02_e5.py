"""C02-E5 — Agendas de Héctor Real (agenda_puente v2) y Armando (agenda_comercial), avisos de incorporación
(D-55), tripartitas en las agendas (D-53, T-17), caída y "un solo mes" para MACRO y GRANDES (D-55, D-58, T-23),
Crédito Express con cierre por bitácora (D-57, T-16) y seguridad de la migración 0016.

Todo dato es sintético (PRUEBA_SQL_*) y vive dentro de `tx`, que siempre se revierte. Las fechas se piden a
la base (public.hoy_negocio() / now() / última venta) para no depender del reloj de Python. Dentro de `tx`, now() es
constante (inicio de la transacción), así que los bordes de 7 días con timestamptz son exactos.
"""
from __future__ import annotations

import calendar
import datetime as dt
import json

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    CIUDAD1, GRANDES, INSUF, LLAVES_SENSIBLES, MACRO, MEDIANOS, ROLES, SUC1, Z1, Z2,
    como, como_todos, crear_cliente, crear_cuenta, crear_expediente, crear_interaccion, crear_prospecto,
    crear_usuario, crear_zonas, falla, llaves_recursivas, rpc_json, todos, uno, usuarios_por_rol,
)

SENSIBLES = LLAVES_SENSIBLES | {"limite", "saldo", "vencido", "venta_ly", "venta_ty", "utilidad_bruta"}
SIN_ZONA_SUC = "PRUEBA_SQL_SUC_SINZONA"   # sucursal que no existe en el catálogo: el cliente queda sin zona
VIAS = [("puente", "agenda_puente"), ("comercial", "agenda_comercial"), ("admin", "agenda_puente"),
        ("admin", "agenda_comercial")]

BASE = {
    "tipo": "presencial", "resultado": "con_interlocutor_interesado",
    "contacto_nombre": "PRUEBA_SQL Ana Interlocutora", "contacto_puesto": "PRUEBA_SQL Compras",
    "contacto_medio": "5500000001", "unidades": 30, "subsegmento": GRANDES, "tipo_visita": "Prospecto",
}


# ---------------------------------------------------------------- utilerías locales
def _hoy(cn) -> dt.date:
    return uno(cn, "select public.hoy_negocio()")


def recalcular(cn) -> None:
    """Zona de los clientes y prospectos PRUEBA_SQL (misma regla que recalcular_zonas, sin recorrer los datos reales)."""
    cn.execute("update public.clientes c set zona = s.zona from public.sucursales s "
               "where s.sucursal = c.sucursal and c.id_crm like 'PRUEBA_SQL%%'")
    cn.execute("update public.prospectos set zona = public.zona_de_ciudad(ciudad) where empresa like 'PRUEBA_SQL%%'")


def agenda(cn, uid, fn: str) -> dict:
    return rpc_json(cn, uid, f"select public.{fn}()")


def avisos_por_exp(cn, uid, fn: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for a in agenda(cn, uid, fn)["avisos"]:
        out.setdefault(a["expediente_id"], []).append(a)
    return out


@pytest.fixture()
def esc(tx):
    """Dos zonas con su EDN, un usuario por rol y un cliente MACRO/GRANDES en Z1."""
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    u["edn2"] = crear_usuario(cn, "edn", zona=Z2, nombre="PRUEBA_SQL_edn2")
    u["neg2"] = crear_usuario(cn, "negociacion", nombre="PRUEBA_SQL_neg2")
    u["inactivo"] = crear_usuario(cn, "admin", nombre="PRUEBA_SQL_inactivo", activo=False)
    cn.execute("update public.zonas set edn_id = %s where zona = %s", (u["edn"], Z1))
    cn.execute("update public.zonas set edn_id = %s where zona = %s", (u["edn2"], Z2))
    crear_cliente(cn, "PRUEBA_SQL_C1", "PRUEBA_SQL_CTA1", SUC1, subsegmento=GRANDES)
    recalcular(cn)
    return cn, u


# ================================================================ 1. avisos de incorporación (D-55)
# caso -> (etapa, estado, campos del expediente, campos_sql, interacciones [(dias, resultado, siguiente_dias)],
#          eventos [dias atrás], tipos de aviso esperados)
CASOS_AVISO = {
    # 1) Expediente nuevo
    "nuevo_si": ("por_tomar", "activo", {}, {}, [], [], {"nuevo"}),
    "nuevo_pausado_no": ("por_tomar", "pausado", {"motivo_estado": "PRUEBA_SQL pausa"}, {}, [], [], set()),
    "nuevo_presentacion_no": ("presentacion", "activo", {}, {}, [], [], set()),
    # 2) Cotización enviada en los últimos 7 días (borde inclusivo: exactamente 7 días)
    "cot_si_7d": ("propuesta", "activo", {"prop_estatus": "cotizacion_enviada"},
                  {"prop_estatus_en": "now() - interval '7 days'"}, [], [], {"cotizacion"}),
    "cot_no_7d_1s": ("propuesta", "activo", {"prop_estatus": "cotizacion_enviada"},
                     {"prop_estatus_en": "now() - interval '7 days 1 second'"}, [], [], set()),
    "cot_en_negociacion_no": ("propuesta", "activo", {"prop_estatus": "en_negociacion"},
                              {"prop_estatus_en": "now() - interval '1 day'"}, [], [], set()),
    # 3) Cotización Enviada / En Negociación con más de 7 días sin interacción ni cambio
    "sin_cot_8d": ("propuesta", "activo", {"prop_estatus": "cotizacion_enviada"},
                   {"prop_estatus_en": "now() - interval '8 days'"}, [], [], {"sin_seguimiento"}),
    "sin_neg_8d": ("propuesta", "activo", {"prop_estatus": "en_negociacion"},
                   {"prop_estatus_en": "now() - interval '8 days'"}, [], [], {"sin_seguimiento"}),
    "sin_neg_7d_no": ("propuesta", "activo", {"prop_estatus": "en_negociacion"},
                      {"prop_estatus_en": "now() - interval '7 days'"}, [], [], set()),
    "sin_con_interaccion_no": ("propuesta", "activo", {"prop_estatus": "en_negociacion"},
                               {"prop_estatus_en": "now() - interval '20 days'"},
                               [(-2, "con_interlocutor_interesado", None)], [], set()),
    "sin_con_evento_no": ("propuesta", "activo", {"prop_estatus": "en_negociacion"},
                          {"prop_estatus_en": "now() - interval '20 days'"}, [], [1], set()),
    "sin_ganada_no": ("propuesta", "activo", {"prop_estatus": "ganada"},
                      {"prop_estatus_en": "now() - interval '20 days'"}, [], [], set()),
    # 4) Compromiso vencido por más de 3 días (borde: 3 días no)
    "comp_4d": ("inteligencia", "activo", {}, {}, [(-10, "con_interlocutor_interesado", -4)], [],
                {"compromiso_vencido"}),
    "comp_3d_no": ("inteligencia", "activo", {}, {}, [(-10, "con_interlocutor_interesado", -3)], [], set()),
    "comp_incorporado_no": ("incorporado", "activo", {}, {}, [(-20, "con_interlocutor_interesado", -10)], [], set()),
    "comp_no_es_la_ultima_no": ("inteligencia", "activo", {}, {},
                                [(-20, "con_interlocutor_interesado", -10), (-1, "con_interlocutor_interesado", None)],
                                [], set()),
    # 5) "Sin interés por ahora" en los últimos 30 días (borde: 30 sí, 31 no)
    "sinint_30d": ("inteligencia", "activo", {}, {}, [(-30, "sin_interes_por_ahora", None)], [], {"sin_interes"}),
    "sinint_31d_no": ("inteligencia", "activo", {}, {}, [(-31, "sin_interes_por_ahora", None)], [], set()),
    "sinint_perdido_no": ("inteligencia", "perdido", {"motivo_estado": "PRUEBA_SQL sin interés"}, {},
                          [(-1, "sin_interes_por_ahora", None)], [], set()),
    "sinint_no_es_la_ultima_no": ("inteligencia", "activo", {}, {},
                                  [(-5, "sin_interes_por_ahora", None), (-1, "con_interlocutor_interesado", None)],
                                  [], set()),
}


@pytest.fixture()
def avisos_esc(esc):
    cn, u = esc
    ids: dict[str, str] = {}
    for caso, (etapa, estado, campos, campos_sql, ints, evs, _) in CASOS_AVISO.items():
        k = crear_cuenta(cn, f"PRUEBA_SQL_AV_{caso}", Z1, edn_id=u["edn"])
        x = crear_expediente(cn, k, u["edn"], etapa, estado=estado, campos_sql=dict(campos_sql), **campos)
        for dias, res, sig in ints:
            crear_interaccion(cn, k, u["edn"], dias=dias, resultado=res, contacto_nombre="PRUEBA_SQL X",
                              siguiente_paso="PRUEBA_SQL Llamar" if sig is not None else None, siguiente_dias=sig)
            # creado_en ordena empates; las interacciones se crean en orden cronológico.
        for d_atras in evs:
            cn.execute("insert into public.expediente_eventos (expediente_id, evento, de, a, usuario_id, fecha, detalle) "
                       "values (%s, 'datos', %s, %s, %s, now() - make_interval(days => %s), 'PRUEBA_SQL')",
                       (x, etapa, etapa, u["puente"], d_atras))
        ids[caso] = str(x)
    return cn, u, ids


@pytest.mark.parametrize("quien, fn", VIAS)
def test_avisos_un_caso_por_tipo_y_sus_bordes(avisos_esc, quien, fn):
    cn, u, ids = avisos_esc
    por_exp = avisos_por_exp(cn, u[quien], fn)
    errores = {}
    for caso, x in ids.items():
        tipos = {a["tipo"] for a in por_exp.get(x, [])}
        if tipos != CASOS_AVISO[caso][-1]:
            errores[caso] = tipos
    assert not errores, errores


def test_avisos_fecha_enlace_y_texto(avisos_esc):
    cn, u, ids = avisos_esc
    hoy = _hoy(cn)
    hace7 = uno(cn, "select public.fecha_negocio(now() - interval '7 days')")
    por_exp = avisos_por_exp(cn, u["puente"], "agenda_puente")
    esperado = {
        "nuevo_si": ("nuevo", hoy, "Expediente nuevo"),
        "cot_si_7d": ("cotizacion", hace7, "Cotización enviada"),
        "sin_cot_8d": ("sin_seguimiento", hoy - dt.timedelta(days=8), "Cotización Enviada sin seguimiento desde hace 8 días"),
        "sin_neg_8d": ("sin_seguimiento", hoy - dt.timedelta(days=8), "En Negociación sin seguimiento desde hace 8 días"),
        "comp_4d": ("compromiso_vencido", hoy - dt.timedelta(days=4), "Compromiso vencido: PRUEBA_SQL Llamar (4 días)"),
        "sinint_30d": ("sin_interes", hoy - dt.timedelta(days=30), "Sin interés por ahora"),
    }
    for caso, (tipo, fecha, texto) in esperado.items():
        (a,) = por_exp[ids[caso]]
        assert a["tipo"] == tipo and a["fecha"] == fecha.isoformat(), (caso, a)
        assert texto in a["texto"], (caso, a["texto"])
        assert a["expediente_id"] == ids[caso] and a["cuenta_id"], a
        assert a["nombre"] == f"PRUEBA_SQL_AV_{caso}" and a["edn"] == "PRUEBA_edn", a
    # Orden: por tipo (1..5) y dentro de cada tipo la fecha más reciente primero.
    av = agenda(cn, u["puente"], "agenda_puente")["avisos"]
    clave = [(a["orden"], -dt.date.fromisoformat(a["fecha"]).toordinal()) for a in av]
    assert clave == sorted(clave)


def test_avisos_sin_seguimiento_reinicia_con_interaccion_reciente(avisos_esc):
    """Una interacción nueva en la cuenta apaga el aviso de 'sin seguimiento'."""
    cn, u, ids = avisos_esc
    k = uno(cn, "select cuenta_id from public.expedientes where id = %s", (ids["sin_neg_8d"],))
    assert "sin_seguimiento" in {a["tipo"] for a in avisos_por_exp(cn, u["puente"], "agenda_puente")[ids["sin_neg_8d"]]}
    crear_interaccion(cn, k, u["edn"], dias=0, resultado="con_interlocutor_interesado", contacto_nombre="PRUEBA_SQL X")
    assert ids["sin_neg_8d"] not in avisos_por_exp(cn, u["puente"], "agenda_puente")


# ================================================================ 2. tripartitas en las agendas (D-53, T-17)
def _ejecutivas(cn) -> dict[str, str]:
    return dict(todos(cn, "select clave, nombre from public.ejecutivas_negociacion"))


def _poner_ultima(cn, valor: str) -> None:
    cn.execute("insert into public.configuracion (clave, valor) values ('tripartita_ultima', %s) "
               "on conflict (clave) do update set valor = excluded.valor", (valor,))


def _ultima(cn):
    return uno(cn, "select valor from public.configuracion where clave = 'tripartita_ultima'")


def _ejec(cn, cuenta, asignar: bool):
    return uno(cn, "select public._ejecutiva_cuenta(%s, %s)", (cuenta, asignar))


def test_alternancia_ilse_gladys(esc):
    cn, u = esc
    ej = _ejecutivas(cn)
    assert ej.get("EJECUTIVO6", "").startswith("Ilse") and ej.get("EJECUTIVO7", "").startswith("Gladys"), ej
    ka = crear_cuenta(cn, "PRUEBA_SQL_ALT_A", Z1, edn_id=u["edn"])
    kb = crear_cuenta(cn, "PRUEBA_SQL_ALT_B", Z1, edn_id=u["edn"])
    kc = crear_cuenta(cn, "PRUEBA_SQL_ALT_C", Z1, edn_id=u["edn"])
    _poner_ultima(cn, "EJECUTIVO6")
    # Solo calcular no mueve el turno ni guarda en la cuenta.
    assert _ejec(cn, ka, False) == "EJECUTIVO7"
    assert _ultima(cn) == "EJECUTIVO6"
    assert uno(cn, "select ejecutiva_neg from public.cuentas where id = %s", (ka,)) is None
    # Alterna Gladys -> Ilse -> Gladys y lo guarda en la cuenta.
    assert _ejec(cn, ka, True) == "EJECUTIVO7" and _ultima(cn) == "EJECUTIVO7"
    assert _ejec(cn, kb, True) == "EJECUTIVO6" and _ultima(cn) == "EJECUTIVO6"
    assert _ejec(cn, kc, True) == "EJECUTIVO7" and _ultima(cn) == "EJECUTIVO7"
    assert dict(todos(cn, "select nombre, ejecutiva_neg from public.cuentas where id in (%s, %s, %s)", (ka, kb, kc))) == {
        "PRUEBA_SQL_ALT_A": "EJECUTIVO7", "PRUEBA_SQL_ALT_B": "EJECUTIVO6", "PRUEBA_SQL_ALT_C": "EJECUTIVO7"}
    # La cuenta conserva su ejecutiva y no mueve el turno.
    assert _ejec(cn, ka, True) == "EJECUTIVO7" and _ultima(cn) == "EJECUTIVO7"


def test_alternancia_sin_configuracion_empieza_por_ilse(esc):
    cn, u = esc
    cn.execute("delete from public.configuracion where clave = 'tripartita_ultima'")
    k = crear_cuenta(cn, "PRUEBA_SQL_ALT_0", Z1, edn_id=u["edn"])
    assert _ejec(cn, k, False) == "EJECUTIVO6" and _ultima(cn) is None
    assert _ejec(cn, k, True) == "EJECUTIVO6" and _ultima(cn) == "EJECUTIVO6"


def test_alternancia_asesor_del_crm_manda_y_no_mueve_turno(esc):
    cn, u = esc
    cn.execute("update public.clientes set asesor = 'EJECUTIVO7' where id_crm = 'PRUEBA_SQL_C1'")
    k = crear_cuenta(cn, "PRUEBA_SQL_ALT_CRM", Z1, edn_id=u["edn"], id_crm="PRUEBA_SQL_C1")
    _poner_ultima(cn, "EJECUTIVO6")
    assert _ejec(cn, k, True) == "EJECUTIVO7"
    assert _ultima(cn) == "EJECUTIVO6"
    assert uno(cn, "select ejecutiva_neg from public.cuentas where id = %s", (k,)) == "EJECUTIVO7"


@pytest.fixture()
def trip(esc):
    """Tripartita creada por el EDN con registrar_interaccion; la ejecutiva queda ligada al usuario negociacion."""
    cn, u = esc
    pros = crear_prospecto(cn, "PRUEBA_SQL_PROS_TRIP", CIUDAD1, subsegmento=GRANDES)
    recalcular(cn)
    _poner_ultima(cn, "EJECUTIVO7")  # le toca a Ilse
    p = {**BASE, "prospecto_id": str(pros), "siguiente_paso": "Llamada tripartita",
         "siguiente_fecha": (_hoy(cn) + dt.timedelta(days=2)).isoformat()}
    r = rpc_json(cn, u["edn"], "select public.registrar_interaccion(%s::jsonb)", (json.dumps(p),))
    assert r["tripartita_id"] and r["expediente_id"], r
    clave = uno(cn, "select ejecutiva from public.tripartitas where id = %s", (r["tripartita_id"],))
    assert clave == "EJECUTIVO6"
    cn.execute("update public.ejecutivas_negociacion set perfil_id = %s where clave = %s", (u["negociacion"], clave))
    return cn, u, r


def _trip_ids_en(cn, u, quien: str) -> dict[str, set[str]]:
    """Ids de tripartitas visibles para `quien` en cada agenda que puede abrir."""
    uid = u[quien]
    rol = uno(cn, "select rol::text from public.perfiles where id = %s", (uid,))
    out = {"agenda_tripartitas": {t["id"] for t in agenda(cn, uid, "agenda_tripartitas")}}
    if rol in ("puente", "admin"):
        out["agenda_puente"] = {t["id"] for t in agenda(cn, uid, "agenda_puente")["tripartitas"]}
    if rol in ("comercial", "admin", "negociacion"):
        out["agenda_comercial"] = {t["id"] for t in agenda(cn, uid, "agenda_comercial")["tripartitas"]}
    if rol == "edn":
        out["agenda_edn"] = {f["tripartita_id"] for f in agenda(cn, uid, "agenda_edn")["filas"]
                             if f.get("tipo") == "tripartita"}
    return out


PARTICIPANTES = ["edn", "puente", "comercial", "negociacion", "admin"]
AJENOS = ["edn2", "direccion", "coord_ca", "neg2"]


@pytest.mark.parametrize("quien", PARTICIPANTES)
def test_tripartita_aparece_en_la_agenda_de_cada_participante(trip, quien):
    cn, u, r = trip
    vis = _trip_ids_en(cn, u, quien)
    faltan = [a for a, ids in vis.items() if r["tripartita_id"] not in ids]
    assert not faltan, (quien, faltan)


@pytest.mark.parametrize("quien", AJENOS)
def test_tripartita_no_aparece_a_ajenos(trip, quien):
    cn, u, r = trip
    vis = _trip_ids_en(cn, u, quien)
    sobran = [a for a, ids in vis.items() if r["tripartita_id"] in ids]
    assert not sobran, (quien, sobran)


def test_tripartita_contenido_del_renglon(trip):
    cn, u, r = trip
    (t,) = [t for t in agenda(cn, u["comercial"], "agenda_comercial")["tripartitas"] if t["id"] == r["tripartita_id"]]
    assert t["cuenta_id"] == r["cuenta_id"] and t["expediente_id"] == r["expediente_id"]
    assert t["nombre"] == "PRUEBA_SQL_PROS_TRIP" and t["edn"] == "PRUEBA_edn" and t["ejecutiva"].startswith("Ilse")
    assert t["fecha"] == (_hoy(cn) + dt.timedelta(days=2)).isoformat() and t["vencida"] is False
    cn.execute("update public.tripartitas set fecha = public.hoy_negocio() - 1 where id = %s", (r["tripartita_id"],))
    (t,) = [t for t in agenda(cn, u["comercial"], "agenda_comercial")["tripartitas"] if t["id"] == r["tripartita_id"]]
    assert t["vencida"] is True


def test_tripartita_de_hoy_no_se_repite_como_compromiso(trip):
    """Verificador C-02 #8: el siguiente paso "Llamada tripartita" sale una sola vez en "Hoy te toca"."""
    cn, u, r = trip
    cn.execute("update public.interacciones set siguiente_fecha = public.hoy_negocio() where cuenta_id = %s", (r["cuenta_id"],))
    cn.execute("update public.tripartitas set fecha = public.hoy_negocio() where id = %s", (r["tripartita_id"],))
    tipos = [f["tipo"] for f in agenda(cn, u["edn"], "agenda_edn")["filas"] if f.get("cuenta_id") == r["cuenta_id"]]
    assert tipos.count("tripartita") == 1 and "compromiso" not in tipos, tipos


@pytest.mark.parametrize("marca", PARTICIPANTES)
def test_tripartita_marcada_desaparece_de_todas(trip, marca):
    cn, u, r = trip
    with como(cn, u[marca]):
        cn.execute("select public.marcar_tripartita(%s, '  PRUEBA_SQL hecha  ')", (r["tripartita_id"],))
    fila = todos(cn, "select estado, nota, realizada_por, realizada_en is not null from public.tripartitas where id = %s",
                 (r["tripartita_id"],))[0]
    assert fila == ("realizada", "PRUEBA_SQL hecha", u[marca], True)
    for quien in PARTICIPANTES:
        vis = _trip_ids_en(cn, u, quien)
        assert not [a for a, ids in vis.items() if r["tripartita_id"] in ids], (quien, vis)


@pytest.mark.parametrize("quien", AJENOS + ["inactivo"])
def test_tripartita_ajenos_no_la_marcan(trip, quien):
    cn, u, r = trip
    falla(cn, u[quien], "select public.marcar_tripartita(%s)", (r["tripartita_id"],), match="Solo los participantes")
    assert uno(cn, "select estado from public.tripartitas where id = %s", (r["tripartita_id"],)) == "pendiente"


def test_tripartita_anon_no_la_marca(trip):
    cn, _, r = trip
    falla(cn, None, "select public.marcar_tripartita(%s)", (r["tripartita_id"],), exc=INSUF, rol_pg="anon")
    falla(cn, None, "select public.agenda_tripartitas()", exc=INSUF, rol_pg="anon")


# ================================================================ 3. agenda_puente v2: caída (11), un solo mes (12)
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


def _compra(cn, idcliente: str, anio: int, mes: int, venta: float, sucursal: str = SUC1) -> None:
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


def _filas(cn, uid, prioridad: int) -> list[dict]:
    return [f for f in agenda(cn, uid, "agenda_puente")["filas"] if f["prioridad"] == prioridad]


@pytest.fixture()
def caida(esc):
    """Ventas perdidas enormes para quedar dentro del límite de 15 aun con los datos de dev."""
    cn, u = esc
    max_antes = uno(cn, "select max(fecha) from public.ventas")
    meses = _meses_caida(cn)
    casos = {  # id_crm: (subsegmento, segmento, venta mensual este año, venta mensual año anterior)
        "PRUEBA_SQL_CM_MACRO": (MACRO, "TYCMORS", 100, 10_000_000),
        "PRUEBA_SQL_CM_GDE": (GRANDES, "TYCMORS", 100, 20_000_000),
        "PRUEBA_SQL_CM_59": (GRANDES, "TYCMORS", 5_900_000, 10_000_000),
        "PRUEBA_SQL_CM_60": (GRANDES, "TYCMORS", 6_000_000, 10_000_000),
        "PRUEBA_SQL_CM_MED": (MEDIANOS, "TYCMORS", 100, 30_000_000),
        "PRUEBA_SQL_CM_OTRO": (GRANDES, "OTRO", 100, 30_000_000),
    }
    for idc, (sub, seg, ty, ly) in casos.items():
        crear_cliente(cn, idc, idc.replace("_CM_", "_CTA_CM_"), SUC1, subsegmento=sub, segmento=seg)
        for a, m in meses:
            _compra(cn, idc.replace("_CM_", "_CTA_CM_"), a, m, ty)
            _compra(cn, idc.replace("_CM_", "_CTA_CM_"), a - 1, m, ly)
    recalcular(cn)
    assert uno(cn, "select max(fecha) from public.ventas") == max_antes
    return cn, u


def test_puente_caida_macro_y_grandes(caida):
    cn, u = caida
    filas = _filas(cn, u["puente"], 11)
    mias = [f for f in filas if (f["id_crm"] or "").startswith("PRUEBA_SQL_CM_")]
    assert [f["id_crm"] for f in mias] == ["PRUEBA_SQL_CM_GDE", "PRUEBA_SQL_CM_MACRO", "PRUEBA_SQL_CM_59"], mias
    gde = mias[0]
    assert gde["tipo"] == "caida_macro" and gde["edn"] == "PRUEBA_edn" and gde["accion"] == "Ver cliente"
    assert float(gde["orden"]) == 3 * (20_000_000 - 100)
    assert "compra 0% vs año anterior" in gde["detalle"] and "venta perdida $59,999,700" in gde["detalle"], gde
    assert "59%" in mias[2]["detalle"]
    # Mayor venta perdida primero y como mucho 15 renglones.
    assert [float(f["orden"]) for f in filas] == sorted((float(f["orden"]) for f in filas), reverse=True)
    assert len(filas) <= 15


def test_puente_caida_trae_expediente_si_hay(caida):
    cn, u = caida
    k = crear_cuenta(cn, "PRUEBA_SQL_K_CM", Z1, edn_id=u["edn"], id_crm="PRUEBA_SQL_CM_MACRO")
    x = crear_expediente(cn, k, u["edn"], "inteligencia")
    (f,) = [f for f in _filas(cn, u["puente"], 11) if f["id_crm"] == "PRUEBA_SQL_CM_MACRO"]
    assert f["expediente_id"] == str(x)


def test_puente_prioridades_nuevas_despues_de_tomar(caida):
    """Orden de la agenda: prioridad ascendente; 11, 12 y 13 van al final (después de 'Tomar' = 1)."""
    cn, u = caida
    filas = agenda(cn, u["puente"], "agenda_puente")["filas"]
    pr = [f["prioridad"] for f in filas]
    assert pr == sorted(pr)


def _mes_mas(a: int, m: int, n: int) -> tuple[int, int]:
    t = a * 12 + (m - 1) + n
    return t // 12, t % 12 + 1


@pytest.fixture()
def un_mes(esc):
    """Clientes con compra en un solo mes de los últimos 12 (T-23), medido desde la última venta (v_al)."""
    cn, u = esc
    v_al = uno(cn, "select max(fecha) from public.ventas")
    if v_al is None:
        pytest.skip("Dev sin ventas")
    m1 = _mes_mas(v_al.year - 1, v_al.month, 1)   # primer mes completo dentro de la ventana
    m2 = _mes_mas(*m1, 1)
    for a, m in (m1, m2):
        if uno(cn, "select exists (select 1 from public.ventas where anio = %s and mes = %s)", (a, m)):
            pytest.skip(f"El mes {a}-{m:02d} ya vive en ventas; el escenario necesita histórico")

    def cli(sufijo, sub=GRANDES, seg="TYCMORS"):
        crear_cliente(cn, f"PRUEBA_SQL_UM_{sufijo}", f"PRUEBA_SQL_CTA_UM_{sufijo}", SUC1, subsegmento=sub, segmento=seg)
        return f"PRUEBA_SQL_CTA_UM_{sufijo}"

    def hist(idc, a, m, piezas=5):
        cn.execute("insert into public.ventas_hist_mensual (idcliente, cliente, subsegmento, linea_negocio, sucursal, anio, "
                   " mes, venta, utilidad_bruta, piezas) values (%s, 'PRUEBA cliente', %s, 'LlantaCamion', %s, %s, %s, 1000, 150, %s)",
                   (idc, GRANDES, SUC1, a, m, piezas))

    def venta(idc, fecha_sql):
        cn.execute("insert into public.ventas (fecha, anio, mes, idcliente, cliente, segmento, subsegmento, linea_negocio, "
                   " sucursal, venta, utilidad_bruta, unidades) "
                   f"select d, extract(year from d)::int, extract(month from d)::int, %s, 'PRUEBA cliente', 'TYCMORS', %s, "
                   f" 'LlantaCamion', %s, 1000, 150, 4 from (select ({fecha_sql})::date as d) x", (idc, GRANDES, SUC1))

    hist(cli("SI_MACRO", MACRO), *m1)                       # sí: un mes, hace > 60 días
    hist(cli("SI_GDE"), *m1)                                # sí
    c = cli("BORDE12")                                      # sí: la venta de hace 12 meses exactos no cuenta
    venta(c, "(select max(fecha) from public.ventas) - interval '12 months'")
    hist(c, *m1)
    c = cli("DOS_MESES")                                    # no: dos meses
    hist(c, *m1)
    hist(c, *m2)
    c = cli("DENTRO_12")                                    # no: el día siguiente al borde ya cuenta como otro mes
    venta(c, "(select max(fecha) from public.ventas) - interval '12 months' + interval '1 day'")
    hist(c, *m1)
    venta(cli("BORDE60"), "(select max(fecha) from public.ventas) - 60")   # no: 60 días no es "más de 60"
    hist(cli("MEDIANO", MEDIANOS), *m1)                     # no: no es MACRO ni GRANDES
    hist(cli("OTRO_SEG", seg="OTRO"), *m1)                  # no: no es TYCMORS
    hist(cli("CERO"), *m1, piezas=0)                        # no: sin piezas no es compra
    recalcular(cn)
    assert uno(cn, "select max(fecha) from public.ventas") == v_al
    return cn, u, v_al, m1


def test_puente_un_solo_mes_y_bordes(un_mes):
    cn, u, v_al, m1 = un_mes
    filas = _filas(cn, u["puente"], 12)
    mias = {f["id_crm"]: f for f in filas if (f["id_crm"] or "").startswith("PRUEBA_SQL_UM_")}
    assert set(mias) == {"PRUEBA_SQL_UM_SI_MACRO", "PRUEBA_SQL_UM_SI_GDE", "PRUEBA_SQL_UM_BORDE12"}, sorted(mias)
    ult = dt.date(m1[0], m1[1], calendar.monthrange(*m1)[1])
    nom = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"][m1[1] - 1]
    f = mias["PRUEBA_SQL_UM_SI_MACRO"]
    assert f["tipo"] == "un_mes" and f["edn"] == "PRUEBA_edn" and f["accion"] == "Ver cliente"
    corta = uno(cn, "select public.fecha_corta(%s)", (ult,))   # "31 ene" (fechas como en los mockups)
    assert f["detalle"] == f"compró solo en {nom} {m1[0]} · sin compra desde {corta}", f["detalle"]
    assert float(f["orden"]) == (v_al - ult).days
    assert [float(x["orden"]) for x in filas] == sorted((float(x["orden"]) for x in filas), reverse=True)
    assert len(filas) <= 15


# ================================================================ 4. Crédito Express (13) (D-57, T-16)
@pytest.fixture()
def ce(esc):
    cn, u = esc
    crear_cliente(cn, "PRUEBA_SQL_CE_SZ", "PRUEBA_SQL_CTA_CE_SZ", SIN_ZONA_SUC, subsegmento=GRANDES)
    recalcular(cn)
    cn.execute("insert into public.credito_express (idcliente, cliente, fecha_lista, limite, saldo, vencido) values "
               "('PRUEBA_SQL_CTA1', 'PRUEBA_SQL_C1 EMPRESA', public.hoy_negocio() - 5, 50000, 20000, 3000), "
               "('PRUEBA_SQL_CTA_CE_SZ', 'PRUEBA_SQL_CE_SZ EMPRESA', public.hoy_negocio() - 5, 40000, 10000, 0)")
    k = crear_cuenta(cn, "PRUEBA_SQL_K_CE", Z1, edn_id=u["edn"], id_crm="PRUEBA_SQL_C1")
    x = crear_expediente(cn, k, u["edn"], "inteligencia")
    return cn, u, x


def _ce_puente(cn, u) -> dict[str, dict]:
    return {f["id_crm"]: f for f in _filas(cn, u["puente"], 13) if (f["id_crm"] or "").startswith("PRUEBA_SQL")}


def _ce_edn(cn, uid) -> set[str]:
    return {f["id_crm"] for f in agenda(cn, uid, "agenda_edn")["filas"] if f.get("tipo") == "credito_express"}


def _bitacora(cn, exp, estatus: str, fecha_sql: str, uid) -> None:
    cn.execute(f"insert into public.credito_bitacora (expediente_id, estatus, comentario, usuario_id, fecha) "
               f"values (%s, %s, 'PRUEBA_SQL', %s, {fecha_sql})", (exp, estatus, uid))


def test_ce_visible_para_puente_y_sin_zona_es_suyo(ce):
    cn, u, _ = ce
    filas = _ce_puente(cn, u)
    assert set(filas) == {"PRUEBA_SQL_C1", "PRUEBA_SQL_CE_SZ"}
    lista = uno(cn, "select public.fecha_corta(public.hoy_negocio() - 5)")
    c1, sz = filas["PRUEBA_SQL_C1"], filas["PRUEBA_SQL_CE_SZ"]
    assert c1["tipo"] == sz["tipo"] == "credito_express"
    assert c1["detalle"] == f"Recabar documentación de Crédito Express · lista del {lista}"
    assert c1["edn"] == "PRUEBA_edn" and float(c1["orden"]) == 0
    assert sz["edn"] == "sin zona: te toca" and float(sz["orden"]) == 1
    # El expediente de la cuenta viaja en el renglón (para abrirlo desde la agenda).
    assert c1["expediente_id"] == str(_)


def test_ce_zona_sin_edn_es_de_hector(ce):
    cn, u, _ = ce
    cn.execute("update public.zonas set edn_id = null where zona = %s", (Z1,))
    c1 = _ce_puente(cn, u)["PRUEBA_SQL_C1"]
    assert c1["edn"] == "zona sin EDN: te toca" and float(c1["orden"]) == 1
    # Agenda del EDN: solo la de su zona, en prioridad 3; la de sin zona no le llega a nadie más que a Héctor Real.
    assert _ce_edn(cn, u["edn"]) >= {"PRUEBA_SQL_C1"} and "PRUEBA_SQL_CE_SZ" not in _ce_edn(cn, u["edn"])
    assert not ({"PRUEBA_SQL_C1", "PRUEBA_SQL_CE_SZ"} & _ce_edn(cn, u["edn2"]))
    (f,) = [f for f in agenda(cn, u["edn"], "agenda_edn")["filas"]
            if f.get("tipo") == "credito_express" and f["id_crm"] == "PRUEBA_SQL_C1"]
    assert f["prioridad"] == 3


def test_ce_se_cierra_con_bitacora_entregada_a_cartera(ce):
    cn, u, x = ce
    _bitacora(cn, x, "documentacion_entregada_cartera", "now()", u["puente"])
    assert "PRUEBA_SQL_C1" not in _ce_puente(cn, u)
    assert "PRUEBA_SQL_C1" not in _ce_edn(cn, u["edn"])
    assert "PRUEBA_SQL_CE_SZ" in _ce_puente(cn, u)


def test_ce_bitacora_del_mismo_dia_de_la_lista_cierra(ce):
    cn, u, x = ce
    _bitacora(cn, x, "documentacion_entregada_cartera", "((public.hoy_negocio() - 5) + time '01:00') at time zone 'America/Mexico_City'", u["puente"])
    assert "PRUEBA_SQL_C1" not in _ce_puente(cn, u)


def test_ce_bitacora_anterior_a_la_lista_no_cierra(ce):
    cn, u, x = ce
    _bitacora(cn, x, "documentacion_entregada_cartera", "now() - interval '10 days'", u["puente"])
    assert "PRUEBA_SQL_C1" in _ce_puente(cn, u)
    assert "PRUEBA_SQL_C1" in _ce_edn(cn, u["edn"])


def test_ce_otro_estatus_de_bitacora_no_cierra(ce):
    cn, u, x = ce
    _bitacora(cn, x, "documentos_completos", "now()", u["puente"])
    assert "PRUEBA_SQL_C1" in _ce_puente(cn, u)


def test_ce_bitacora_por_no_crm_de_conexion_ca(ce):
    """El expediente se liga al cliente por ca_id_crm aunque la cuenta no tenga id_crm (cuenta nueva)."""
    cn, u, _ = ce
    crear_cliente(cn, "PRUEBA_SQL_CE_CA", "PRUEBA_SQL_CTA_CE_CA", SUC1, subsegmento=GRANDES)
    recalcular(cn)
    cn.execute("insert into public.credito_express (idcliente, cliente, fecha_lista) "
               "values ('PRUEBA_SQL_CTA_CE_CA', 'PRUEBA_SQL', public.hoy_negocio() - 2)")
    k = crear_cuenta(cn, "PRUEBA_SQL_K_CE_CA", Z1, edn_id=u["edn"])
    x = crear_expediente(cn, k, u["edn"], "conexion_ca", ca_id_crm="PRUEBA_SQL_CE_CA", prop_estatus="ganada")
    assert "PRUEBA_SQL_CE_CA" in _ce_puente(cn, u)
    _bitacora(cn, x, "documentacion_entregada_cartera", "now()", u["puente"])
    assert "PRUEBA_SQL_CE_CA" not in _ce_puente(cn, u)


@pytest.mark.parametrize("quien", ["puente", "edn"])
def test_ce_entregar_lo_cierra_y_deja_bitacora(ce, quien):
    cn, u, x = ce
    with como(cn, u[quien]):
        cn.execute("select public.entregar_credito_express('PRUEBA_SQL_CTA1', 'PRUEBA_SQL entregado')")
    assert "PRUEBA_SQL_C1" not in _ce_puente(cn, u)
    assert "PRUEBA_SQL_C1" not in _ce_edn(cn, u["edn"])
    assert uno(cn, "select count(*) from public.credito_bitacora where expediente_id = %s "
                   "and estatus = 'documentacion_entregada_cartera'", (x,)) == 1


def test_ce_lista_nueva_sin_el_cliente_lo_quita(ce):
    cn, u, _ = ce
    cn.execute("delete from public.credito_express where idcliente = 'PRUEBA_SQL_CTA1'")
    assert "PRUEBA_SQL_C1" not in _ce_puente(cn, u)


def test_ce_lista_nueva_posterior_a_la_entrega_reabre(ce):
    cn, u, x = ce
    _bitacora(cn, x, "documentacion_entregada_cartera", "now() - interval '1 day'", u["puente"])
    assert "PRUEBA_SQL_C1" not in _ce_puente(cn, u)
    cn.execute("update public.credito_express set fecha_lista = public.hoy_negocio() where idcliente = 'PRUEBA_SQL_CTA1'")
    assert "PRUEBA_SQL_C1" in _ce_puente(cn, u)


# ================================================================ 5. agenda de Armando (comercial)
def test_agenda_comercial_estructura_y_resumen_por_edn(esc):
    cn, u = esc
    r = agenda(cn, u["comercial"], "agenda_comercial")
    assert set(r) == {"datos_al", "avisos", "tripartitas", "edn"}
    assert r["datos_al"] == uno(cn, "select coalesce(max(fecha), public.hoy_negocio()) from public.ventas").isoformat()
    edns = {e["nombre"]: e for e in r["edn"]}
    assert {"PRUEBA_edn", "PRUEBA_SQL_edn2"} <= set(edns), sorted(edns)
    mes = edns["PRUEBA_edn"]["mes"]
    assert {"cuentas_nuevas", "meta_cuentas", "piezas", "meta_piezas"} <= set(mes), mes


def test_agenda_comercial_negociacion_solo_tripartitas(trip):
    cn, u, r = trip
    a = agenda(cn, u["negociacion"], "agenda_comercial")
    assert set(a) == {"tripartitas", "avisos", "edn"}
    assert a["avisos"] == [] and a["edn"] == []
    assert [t["id"] for t in a["tripartitas"]] == [r["tripartita_id"]]
    # La ejecutiva no ligada no ve nada.
    assert agenda(cn, u["neg2"], "agenda_comercial")["tripartitas"] == []


# ================================================================ 6. permisos
@pytest.mark.parametrize("quien", ["comercial", "admin", "negociacion"])
def test_agenda_comercial_permitida(esc, quien):
    cn, u = esc
    assert isinstance(agenda(cn, u[quien], "agenda_comercial"), dict)


@pytest.mark.parametrize("quien", ["edn", "puente", "direccion", "coord_ca", "inactivo"])
def test_agenda_comercial_rechazada(esc, quien):
    cn, u = esc
    falla(cn, u[quien], "select public.agenda_comercial()", match="No tienes acceso a esta agenda")


@pytest.mark.parametrize("quien", ["puente", "admin"])
def test_agenda_puente_permitida(esc, quien):
    cn, u = esc
    assert set(agenda(cn, u[quien], "agenda_puente")) == {"filas", "avisos", "tripartitas", "negociaciones"}


@pytest.mark.parametrize("quien", ["direccion", "comercial", "negociacion", "edn", "coord_ca", "inactivo"])
def test_agenda_puente_rechazada(esc, quien):
    cn, u = esc
    falla(cn, u[quien], "select public.agenda_puente()", match="No tienes acceso a esta agenda")


@pytest.mark.parametrize("quien", ROLES)
def test_agenda_tripartitas_cualquier_rol_activo(esc, quien):
    cn, u = esc
    assert isinstance(agenda(cn, u[quien], "agenda_tripartitas"), list)


def test_agenda_tripartitas_inactivo(esc):
    cn, u = esc
    falla(cn, u["inactivo"], "select public.agenda_tripartitas()", match="sesión no válida")


@pytest.mark.parametrize("fn", ["agenda_puente", "agenda_comercial", "agenda_tripartitas"])
def test_agendas_anon(esc, fn):
    cn, _ = esc
    falla(cn, None, f"select public.{fn}()", exc=INSUF, rol_pg="anon")


PUBLICAS = ["public.agenda_tripartitas()", "public.agenda_puente()", "public.agenda_comercial()"]
INTERNAS = ["public._avisos_incorporacion()", "public._tripartitas_mias()", "public._credito_express_pendiente()",
            "public._ejecutiva_cuenta(uuid, boolean)", "public._caida_3m()"]


def _acl(cn, firma):
    return uno(cn, "select coalesce(array_to_string(proacl, ','), '') from pg_proc where oid = %s::regprocedure", (firma,))


@pytest.mark.parametrize("firma", PUBLICAS + INTERNAS)
def test_funciones_0016_sin_anon_ni_public_y_search_path(tx, firma):
    cn = tx
    assert uno(cn, "select has_function_privilege('anon', %s, 'execute')", (firma,)) is False
    acl = _acl(cn, firma)
    assert acl, "sin ACL explícita: PUBLIC conserva execute por omisión"
    assert not any(a.startswith("=") for a in acl.split(",") if a), acl
    cfg = uno(cn, "select array_to_string(proconfig, ',') from pg_proc where oid = %s::regprocedure", (firma,))
    assert cfg and "search_path=public" in cfg.replace(" ", ""), cfg
    assert uno(cn, "select prosecdef from pg_proc where oid = %s::regprocedure", (firma,)) is True


@pytest.mark.parametrize("firma", PUBLICAS)
def test_publicas_ejecutables_por_authenticated(tx, firma):
    assert uno(tx, "select has_function_privilege('authenticated', %s, 'execute')", (firma,)) is True


@pytest.mark.parametrize("firma", INTERNAS)
def test_internas_sin_execute_para_authenticated(tx, firma):
    assert uno(tx, "select has_function_privilege('authenticated', %s, 'execute')", (firma,)) is False


@pytest.mark.parametrize("sql", ["select * from public._avisos_incorporacion()", "select public._tripartitas_mias()",
                                 "select * from public._credito_express_pendiente()"])
def test_internas_rechazan_llamada_directa(esc, sql):
    cn, u = esc
    falla(cn, u["admin"], sql, exc=INSUF)


def test_firma_unica_de_las_agendas(tx):
    for nombre in ("agenda_puente", "agenda_comercial", "agenda_tripartitas", "_avisos_incorporacion",
                   "_tripartitas_mias", "_credito_express_pendiente"):
        assert uno(tx, "select count(*) from pg_proc where proname = %s and pronamespace = 'public'::regnamespace",
                   (nombre,)) == 1, nombre


# ================================================================ 7. D-25: sin margen, utilidad ni saldos
@pytest.fixture()
def todo(trip):
    """Tripartita + avisos + Crédito Express con límite/saldo/vencido cargados."""
    cn, u, r = trip
    cn.execute("insert into public.credito_express (idcliente, cliente, fecha_lista, limite, saldo, vencido) "
               "values ('PRUEBA_SQL_CTA1', 'PRUEBA_SQL_C1 EMPRESA', public.hoy_negocio() - 5, 50000, 20000, 3000)")
    k = crear_cuenta(cn, "PRUEBA_SQL_K_D25", Z1, edn_id=u["edn"])
    crear_expediente(cn, k, u["edn"], "por_tomar")
    return cn, u, r


@pytest.mark.parametrize("quien, fn", [
    ("negociacion", "agenda_comercial"), ("negociacion", "agenda_tripartitas"), ("edn", "agenda_tripartitas"),
    ("coord_ca", "agenda_tripartitas"), ("edn", "agenda_edn"),
])
def test_d25_roles_sin_margen(todo, quien, fn):
    cn, u, _ = todo
    res = agenda(cn, u[quien], fn)
    assert not (llaves_recursivas(res) & SENSIBLES), llaves_recursivas(res) & SENSIBLES


@pytest.mark.parametrize("quien, fn", [("puente", "agenda_puente"), ("comercial", "agenda_comercial")])
def test_d25_agendas_con_margen_tampoco_traen_saldos_de_credito(todo, quien, fn):
    cn, u, _ = todo
    res = agenda(cn, u[quien], fn)
    assert not (llaves_recursivas(res) & {"limite", "saldo", "vencido", "saldo_vencido", "saldo_total"})
