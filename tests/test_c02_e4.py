"""C02-E4 — Incorporación con el lenguaje de Comercial (D-56, T-20), expediente automático (D-54, D-15),
campos del formato de Armando (guardar_datos_comercial), competencia (expediente_competencia) y kanban v2.

Todo dato es sintético (PRUEBA_SQL_*) y vive dentro de `tx`, que siempre se revierte. Las fechas se piden a
la base (public.hoy_negocio()) para no depender del reloj de Python.
"""
from __future__ import annotations

import datetime as dt
import json

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    CIUDAD1, GRANDES, HOMBRES, INSUF, PEQUENOS, ROLES, SUC1, SUC2, Z1, Z2,
    como, como_todos, como_uno, crear_cliente, crear_cuenta, crear_expediente, crear_prospecto, crear_usuario,
    crear_zonas, falla, rpc_json, todos, uno, usuarios_por_rol,
)

BASE = {
    "tipo": "presencial", "resultado": "con_interlocutor_interesado",
    "contacto_nombre": "PRUEBA_SQL Ana Interlocutora", "contacto_puesto": "PRUEBA_SQL Compras",
    "contacto_medio": "5500000001", "unidades": 30, "subsegmento": GRANDES, "tipo_visita": "Prospecto",
}
KANBAN = "select id, estatus, estado::text from public.kanban_expedientes(%s::public.estado_expediente)"
NO_PUENTE = [r for r in ROLES if r not in ("puente", "admin")]


# ---------------------------------------------------------------- utilerías locales
def _dia(cn, n: int) -> str:
    return (uno(cn, "select public.hoy_negocio()") + dt.timedelta(days=n)).isoformat()


def payload(cn, **cambios) -> dict:
    p = {**BASE, "siguiente_paso": "Enviar propuesta", "siguiente_fecha": _dia(cn, 2)}
    p.update(cambios)
    return {k: v for k, v in p.items() if v is not None}


def registrar(cn, uid, **cambios):
    return rpc_json(cn, uid, "select public.registrar_interaccion(%s::jsonb)", (json.dumps(payload(cn, **cambios)),))


def recalcular(cn) -> None:
    """Zona de los clientes y prospectos PRUEBA_SQL (misma regla que recalcular_zonas, sin recorrer los datos reales)."""
    cn.execute("update public.clientes c set zona = s.zona from public.sucursales s "
               "where s.sucursal = c.sucursal and c.id_crm like 'PRUEBA_SQL%%'")
    cn.execute("update public.prospectos set zona = public.zona_de_ciudad(ciudad) where empresa like 'PRUEBA_SQL%%'")


def eventos(cn, exp, evento: str) -> list[tuple]:
    return todos(cn, "select de, a, detalle, usuario_id from public.expediente_eventos "
                     "where expediente_id = %s and evento = %s order by id", (exp, evento))


def kanban_ids(cn, uid, estado=None) -> set[str]:
    return {str(f[0]) for f in como_todos(cn, uid, KANBAN, (estado,))}


@pytest.fixture()
def esc(tx):
    """Dos zonas con su EDN, prospectos y clientes sintéticos, y un expediente en Inteligencia en cada zona."""
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    u["edn2"] = crear_usuario(cn, "edn", zona=Z2, nombre="PRUEBA_SQL_edn2")
    cn.execute("update public.zonas set edn_id = %s where zona = %s", (u["edn"], Z1))
    cn.execute("update public.zonas set edn_id = %s where zona = %s", (u["edn2"], Z2))
    crear_cliente(cn, "PRUEBA_SQL_C1", "PRUEBA_SQL_CTA1", SUC1, subsegmento=GRANDES)
    crear_cliente(cn, "PRUEBA_SQL_CHC", "PRUEBA_SQL_CTAHC", SUC1, subsegmento=HOMBRES)
    d = {
        "pros": str(crear_prospecto(cn, "PRUEBA_SQL_PROS1", CIUDAD1, subsegmento=GRANDES)),
        "pros_peq": str(crear_prospecto(cn, "PRUEBA_SQL_PROS_PEQ", CIUDAD1, subsegmento=PEQUENOS)),
        "pros_hc": str(crear_prospecto(cn, "PRUEBA_SQL_PROS_HC", CIUDAD1, subsegmento=HOMBRES)),
    }
    recalcular(cn)
    k1 = crear_cuenta(cn, "PRUEBA_SQL_K_Z1", Z1, edn_id=u["edn"])
    k2 = crear_cuenta(cn, "PRUEBA_SQL_K_Z2", Z2, edn_id=u["edn2"])
    d["exp1"] = str(crear_expediente(cn, k1, u["edn"], "inteligencia"))
    d["exp2"] = str(crear_expediente(cn, k2, u["edn2"], "inteligencia"))
    return cn, u, d


# ================================================================ 1. estatus_comercial (D-56, T-20)
ETAPAS = ["por_tomar", "presentacion", "inteligencia", "propuesta", "conexion_ca", "incorporado"]
T20 = [
    # perdido gana sobre todo
    *[(e, "perdido", None, None, "sin_interes") for e in ETAPAS],
    ("propuesta", "perdido", "ganada", None, "sin_interes"),
    ("conexion_ca", "perdido", "ganada", "aceptada", "sin_interes"),
    ("incorporado", "activo", None, None, "incorporado"),
    ("incorporado", "activo", "ganada", "aceptada", "incorporado"),
    ("por_tomar", "activo", None, None, "nuevo"),
    ("presentacion", "activo", None, None, "seguimiento"),
    ("inteligencia", "activo", None, None, "seguimiento"),
    ("propuesta", "activo", "cotizacion_enviada", None, "cotizacion"),
    ("propuesta", "activo", "en_negociacion", None, "negociacion"),
    ("propuesta", "activo", "ganada", None, "ok_venta"),
    ("propuesta", "activo", None, None, "seguimiento"),
    ("propuesta", "activo", "perdida", None, "seguimiento"),
    ("conexion_ca", "activo", "ganada", "aceptada", "ok_cav"),
    ("conexion_ca", "activo", "ganada", "pendiente", "ok_venta"),
    ("conexion_ca", "activo", "ganada", "regresada", "ok_venta"),
    ("conexion_ca", "activo", "ganada", None, "ok_venta"),
    # los pausados conservan su columna
    ("por_tomar", "pausado", None, None, "nuevo"),
    ("inteligencia", "pausado", None, None, "seguimiento"),
    ("propuesta", "pausado", "cotizacion_enviada", None, "cotizacion"),
    ("propuesta", "pausado", "en_negociacion", None, "negociacion"),
    ("propuesta", "pausado", "ganada", None, "ok_venta"),
    ("conexion_ca", "pausado", "ganada", "aceptada", "ok_cav"),
    ("conexion_ca", "pausado", "ganada", "regresada", "ok_venta"),
    ("incorporado", "pausado", None, None, "incorporado"),
]


@pytest.mark.parametrize("etapa, estado, prop, ca, esperado", T20)
def test_estatus_comercial_t20(tx, etapa, estado, prop, ca, esperado):
    v = uno(tx, "select public.estatus_comercial(%s::public.etapa_expediente, %s::public.estado_expediente, "
                "%s::public.estatus_operacion, %s::public.validacion_ca)", (etapa, estado, prop, ca))
    assert v == esperado


def test_estatus_comercial_cubre_todas_las_etapas_y_estados(tx):
    """Ninguna combinación de los enums queda sin estatus (null)."""
    nulos = todos(tx, "select e, s, p, c from unnest(enum_range(null::public.etapa_expediente)) e, "
                      "unnest(enum_range(null::public.estado_expediente)) s, "
                      "unnest(array[null::public.estatus_operacion] || enum_range(null::public.estatus_operacion)) p, "
                      "unnest(array[null::public.validacion_ca] || enum_range(null::public.validacion_ca)) c "
                      "where public.estatus_comercial(e, s, p, c) is null")
    assert nulos == []


def test_estatus_comercial_ocho_valores(tx):
    vals = {r[0] for r in todos(tx, "select distinct public.estatus_comercial(e, s, p, c) "
                                    "from unnest(enum_range(null::public.etapa_expediente)) e, "
                                    "unnest(enum_range(null::public.estado_expediente)) s, "
                                    "unnest(array[null::public.estatus_operacion] || enum_range(null::public.estatus_operacion)) p, "
                                    "unnest(array[null::public.validacion_ca] || enum_range(null::public.validacion_ca)) c")}
    assert vals == {"nuevo", "seguimiento", "cotizacion", "negociacion", "ok_venta", "ok_cav", "incorporado",
                    "sin_interes"}


# ================================================================ 2. expediente automático (D-54, D-15)
def test_d54_abre_exactamente_uno_con_evento_creado(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"])
    assert r["expediente_id"] and r["primer_contacto"] is True and r["faltan_expediente"] is None
    assert uno(cn, "select count(*) from public.expedientes where cuenta_id = %s", (r["cuenta_id"],)) == 1
    assert uno(cn, "select etapa::text || '/' || estado::text from public.expedientes where id = %s",
               (r["expediente_id"],)) == "por_tomar/activo"
    ev = eventos(cn, r["expediente_id"], "creado")
    assert len(ev) == 1 and ev[0][1] == "por_tomar" and ev[0][3] == u["edn"]
    # En el kanban aparece como Prospecto Nuevo.
    fila = [f for f in como_todos(cn, u["puente"], KANBAN, (None,)) if str(f[0]) == r["expediente_id"]]
    assert fila and fila[0][1] == "nuevo"


def test_d54_repetir_no_abre_otro(esc):
    cn, u, d = esc
    r1 = registrar(cn, u["edn"], prospecto_id=d["pros"])
    r2 = registrar(cn, u["edn"], prospecto_id=d["pros"])
    assert r2["expediente_id"] == r1["expediente_id"]
    assert r2["primer_contacto"] is False and r2["reabierto"] is False and r2["faltan_expediente"] is None
    assert uno(cn, "select count(*) from public.expedientes where cuenta_id = %s", (r1["cuenta_id"],)) == 1
    assert len(eventos(cn, r1["expediente_id"], "creado")) == 1
    assert uno(cn, "select count(*) from public.interacciones where cuenta_id = %s", (r1["cuenta_id"],)) == 2


def test_d54_sin_puesto_no_abre_y_lo_explica(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], contacto_puesto=None)
    assert r["expediente_id"] is None and r["primer_contacto"] is False
    assert r["faltan_expediente"] == ["el puesto del contacto"], r["faltan_expediente"]
    assert r["motivo_expediente"] is None
    assert uno(cn, "select count(*) from public.expedientes where cuenta_id = %s", (r["cuenta_id"],)) == 0


def test_d54_puesto_en_blanco_cuenta_como_faltante(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], contacto_puesto="   ")
    assert r["expediente_id"] is None and "el puesto del contacto" in r["faltan_expediente"]


@pytest.mark.parametrize("pros, sub", [("pros_peq", PEQUENOS), ("pros_hc", HOMBRES)])
def test_d15_prospecto_pequenos_u_hombres_camion_nunca_abre(esc, pros, sub):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d[pros], subsegmento=None)
    assert r["expediente_id"] is None and r["primer_contacto"] is False
    assert r["motivo_expediente"] and sub in r["motivo_expediente"], r
    assert uno(cn, "select count(*) from public.expedientes where cuenta_id = %s", (r["cuenta_id"],)) == 0


@pytest.mark.parametrize("sub", [PEQUENOS, HOMBRES])
def test_d15_cuenta_nueva_pequenos_u_hombres_camion_nunca_abre(esc, sub):
    cn, u, _ = esc
    r = registrar(cn, u["edn"], subsegmento=sub, nueva={"nombre": "PRUEBA_SQL_NUEVA_" + sub[:3], "ciudad": CIUDAD1})
    assert r["expediente_id"] is None
    assert r["motivo_expediente"] and sub in r["motivo_expediente"]
    assert uno(cn, "select count(*) from public.expedientes where cuenta_id = %s", (r["cuenta_id"],)) == 0


def test_d15_cliente_hombre_camion_del_crm_no_abre(esc):
    """Cliente del CRM con subsegmento Hombres camión: la regla de D-54 tampoco abre (motivo explicado)."""
    cn, u, _ = esc
    r = registrar(cn, u["edn"], id_crm="PRUEBA_SQL_CHC", subsegmento=None)
    assert r["expediente_id"] is None
    assert r["motivo_expediente"] and HOMBRES in r["motivo_expediente"]


def test_d54_reactiva_cte_sin_interes_con_evento_reabierto(esc):
    cn, u, d = esc
    r0 = registrar(cn, u["edn"], prospecto_id=d["pros"], siguiente_paso=None, siguiente_fecha=None)
    exp = crear_expediente(cn, r0["cuenta_id"], u["edn"], "propuesta", estado="perdido",
                           motivo_estado="PRUEBA_SQL sin interés", prop_estatus="perdida")
    assert uno(cn, "select public.estatus_comercial(etapa, estado, prop_estatus, ca_validacion) "
                   "from public.expedientes where id = %s", (exp,)) == "sin_interes"
    r = registrar(cn, u["edn"], prospecto_id=d["pros"])
    assert r["expediente_id"] == str(exp) and r["reabierto"] is True and r["primer_contacto"] is True
    assert uno(cn, "select count(*) from public.expedientes where cuenta_id = %s", (r0["cuenta_id"],)) == 1
    assert uno(cn, "select etapa::text || '/' || estado::text from public.expedientes where id = %s",
               (exp,)) == "por_tomar/activo"
    ev = eventos(cn, exp, "reabierto")
    assert len(ev) == 1 and ev[0][:2] == ("perdido", "por_tomar") and ev[0][3] == u["edn"]
    assert eventos(cn, exp, "creado") == []
    fila = [f for f in como_todos(cn, u["puente"], KANBAN, (None,)) if str(f[0]) == str(exp)]
    assert fila and fila[0][1] == "nuevo"


# ================================================================ 3. kanban_expedientes v2
COLUMNAS_KANBAN = {"estatus", "estado", "monto_potencial_mes", "proxima_accion", "proxima_fecha", "entregado_hr"}


def test_kanban_trae_columnas_nuevas(esc):
    cn, u, _ = esc
    with como(cn, u["puente"]):
        cur = cn.execute("select * from public.kanban_expedientes() limit 0")
        cols = {c.name for c in cur.description}
    assert COLUMNAS_KANBAN <= cols, COLUMNAS_KANBAN - cols


@pytest.fixture()
def kan(esc):
    """Un expediente por estatus de D-56 en Z1, incluidos pausado y perdido."""
    cn, u, d = esc
    casos = {
        "nuevo": ("por_tomar", "activo", {}),
        "seguimiento": ("presentacion", "activo", {}),
        "cotizacion": ("propuesta", "activo", {"prop_estatus": "cotizacion_enviada"}),
        "negociacion": ("propuesta", "pausado", {"prop_estatus": "en_negociacion", "motivo_estado": "PRUEBA_SQL pausa"}),
        "ok_venta": ("conexion_ca", "activo", {"prop_estatus": "ganada", "ca_validacion": "regresada"}),
        "ok_cav": ("conexion_ca", "activo", {"prop_estatus": "ganada", "ca_validacion": "aceptada"}),
        "incorporado": ("incorporado", "activo", {}),
        "sin_interes": ("inteligencia", "perdido", {"motivo_estado": "PRUEBA_SQL no le interesa"}),
    }
    ids = {}
    for est, (etapa, estado, extra) in casos.items():
        k = crear_cuenta(cn, f"PRUEBA_SQL_KAN_{est}", Z1, edn_id=u["edn"])
        ids[est] = str(crear_expediente(cn, k, u["edn"], etapa, estado=estado, **extra))
    return cn, u, d, ids


def test_kanban_estatus_por_expediente(kan):
    cn, u, _, ids = kan
    filas = {str(f[0]): f[1] for f in como_todos(cn, u["puente"], KANBAN, (None,))}
    for est, x in ids.items():
        assert filas.get(x) == est, (est, filas.get(x))


def test_kanban_null_trae_activos_pausados_y_perdidos(kan):
    cn, u, _, ids = kan
    todos_ids = kanban_ids(cn, u["puente"], None)
    assert set(ids.values()) <= todos_ids
    # La llamada sin argumentos (default) equivale a null.
    assert {str(f[0]) for f in como_todos(cn, u["puente"], "select id from public.kanban_expedientes()")} == todos_ids


@pytest.mark.parametrize("estado", ["activo", "pausado", "perdido"])
def test_kanban_filtra_por_estado(kan, estado):
    cn, u, _, ids = kan
    filas = como_todos(cn, u["puente"], KANBAN, (estado,))
    assert filas and all(f[2] == estado for f in filas)
    esperados = {x for est, x in ids.items()
                 if {"negociacion": "pausado", "sin_interes": "perdido"}.get(est, "activo") == estado}
    assert {x for x in ids.values() if x in {str(f[0]) for f in filas}} == esperados


def test_kanban_entregado_hr_y_proxima_accion(esc):
    cn, u, _ = esc
    k = crear_cuenta(cn, "PRUEBA_SQL_KAN_PROX", Z1, edn_id=u["edn"])
    x = crear_expediente(cn, k, u["edn"], "presentacion", monto_potencial_mes=12345.5,
                         proxima_accion="PRUEBA_SQL Llamar al dueño", campos_sql={"proxima_fecha": "public.hoy_negocio() + 4",
                                                                                 "creado_en": "now() - interval '9 days'"})
    fila = como_todos(cn, u["puente"], "select entregado_hr, monto_potencial_mes, proxima_accion, proxima_fecha "
                                       "from public.kanban_expedientes() where id = %s", (x,))
    creado, fecha = todos(cn, "select creado_en, public.hoy_negocio() + 4 from public.expedientes where id = %s", (x,))[0]
    assert fila and fila[0][0] == creado
    assert float(fila[0][1]) == 12345.5 and fila[0][2] == "PRUEBA_SQL Llamar al dueño" and fila[0][3] == fecha


@pytest.mark.parametrize("rol", ROLES + ["edn2"])
def test_kanban_respeta_rls_de_expedientes(kan, rol):
    """Cada rol ve en el kanban exactamente los expedientes que la RLS de C-01 le deja leer."""
    cn, u, d, _ = kan
    rls = {str(f[0]) for f in como_todos(cn, u[rol], "select id from public.expedientes")}
    assert kanban_ids(cn, u[rol], None) == rls


def test_kanban_edn_solo_su_zona(kan):
    cn, u, d, ids = kan
    vis1 = kanban_ids(cn, u["edn"], None)
    vis2 = kanban_ids(cn, u["edn2"], None)
    assert d["exp1"] in vis1 and d["exp2"] not in vis1
    assert d["exp2"] in vis2 and d["exp1"] not in vis2
    assert not (set(ids.values()) & vis2)


def test_kanban_coord_ca_y_negociacion(kan):
    cn, u, _, ids = kan
    assert kanban_ids(cn, u["negociacion"], None) & set(ids.values()) == set()
    ca = kanban_ids(cn, u["coord_ca"], None) & set(ids.values())
    assert ca == {ids["ok_venta"], ids["ok_cav"], ids["incorporado"]}


def test_kanban_anon(esc):
    cn, _, _ = esc
    falla(cn, None, "select * from public.kanban_expedientes()", exc=INSUF, rol_pg="anon")


# ================================================================ 4. guardar_datos_comercial (D-56)
DATOS = {"num_bases": "3", "estados": "PRUEBA_SQL Jalisco, Sonora", "monto_potencial_mes": 250000,
         "acuerdos": "PRUEBA_SQL Enviar cotización", "proxima_accion": "PRUEBA_SQL Visita", "proxima_fecha": "2099-02-03"}


def guardar_datos(cn, uid, exp, p):
    with como(cn, uid):
        cn.execute("select public.guardar_datos_comercial(%s, %s::jsonb)", (exp, json.dumps(p)))


@pytest.mark.parametrize("rol", ["puente", "admin"])
def test_datos_comercial_puente_y_admin(esc, rol):
    cn, u, d = esc
    guardar_datos(cn, u[rol], d["exp1"], DATOS)
    fila = todos(cn, "select num_bases, estados, monto_potencial_mes, acuerdos, proxima_accion, proxima_fecha "
                     "from public.expedientes where id = %s", (d["exp1"],))[0]
    assert fila[:2] == ("3", "PRUEBA_SQL Jalisco, Sonora") and float(fila[2]) == 250000
    assert fila[3:5] == ("PRUEBA_SQL Enviar cotización", "PRUEBA_SQL Visita") and fila[5] == dt.date(2099, 2, 3)
    ev = eventos(cn, d["exp1"], "datos")
    assert len(ev) == 1 and ev[0][3] == u[rol]
    assert set(ev[0][2].split(", ")) == set(DATOS)
    assert ev[0][0] == ev[0][1] == "inteligencia"


@pytest.mark.parametrize("rol", NO_PUENTE + ["edn2"])
def test_datos_comercial_otros_roles_no(esc, rol):
    cn, u, d = esc
    falla(cn, u[rol], "select public.guardar_datos_comercial(%s, %s::jsonb)", (d["exp1"], json.dumps(DATOS)),
          match="Solo Héctor Real")
    assert uno(cn, "select num_bases from public.expedientes where id = %s", (d["exp1"],)) is None
    assert eventos(cn, d["exp1"], "datos") == []


def test_datos_comercial_anon(esc):
    cn, _, d = esc
    falla(cn, None, "select public.guardar_datos_comercial(%s, %s::jsonb)", (d["exp1"], json.dumps(DATOS)),
          exc=INSUF, rol_pg="anon")


@pytest.mark.parametrize("campo", ["etapa", "estado", "edn_id", "prop_estatus", "ca_validacion", "PRUEBA_SQL_x"])
def test_datos_comercial_rechaza_campos_no_permitidos(esc, campo):
    cn, u, d = esc
    falla(cn, u["puente"], "select public.guardar_datos_comercial(%s, %s::jsonb)",
          (d["exp1"], json.dumps({"num_bases": "2", campo: "incorporado"})), match="no se edita aquí")
    fila = todos(cn, "select etapa::text, num_bases from public.expedientes where id = %s", (d["exp1"],))[0]
    assert fila == ("inteligencia", None)


def test_datos_comercial_rechaza_monto_negativo(esc):
    cn, u, d = esc
    falla(cn, u["puente"], "select public.guardar_datos_comercial(%s, %s::jsonb)",
          (d["exp1"], json.dumps({"monto_potencial_mes": -1})), match="no puede ser negativo")
    assert uno(cn, "select monto_potencial_mes from public.expedientes where id = %s", (d["exp1"],)) is None


def test_datos_comercial_rechaza_perdido(esc):
    cn, u, d = esc
    cn.execute("update public.expedientes set estado = 'perdido', motivo_estado = 'PRUEBA_SQL' where id = %s",
               (d["exp1"],))
    falla(cn, u["puente"], "select public.guardar_datos_comercial(%s, %s::jsonb)",
          (d["exp1"], json.dumps({"acuerdos": "x"})), match="Cte. Sin Interés")
    assert eventos(cn, d["exp1"], "datos") == []


def test_datos_comercial_solo_toca_lo_enviado(esc):
    cn, u, d = esc
    guardar_datos(cn, u["puente"], d["exp1"], DATOS)
    guardar_datos(cn, u["puente"], d["exp1"], {"acuerdos": "PRUEBA_SQL nuevo acuerdo", "num_bases": ""})
    fila = todos(cn, "select num_bases, estados, acuerdos from public.expedientes where id = %s", (d["exp1"],))[0]
    assert fila == (None, "PRUEBA_SQL Jalisco, Sonora", "PRUEBA_SQL nuevo acuerdo")
    ev = eventos(cn, d["exp1"], "datos")
    assert len(ev) == 2 and set(ev[1][2].split(", ")) == {"acuerdos", "num_bases"}


def test_datos_comercial_expediente_inexistente(esc):
    cn, u, _ = esc
    falla(cn, u["puente"], "select public.guardar_datos_comercial(gen_random_uuid(), '{}'::jsonb)",
          match="no existe")


# ================================================================ 5. competencia (D-56)
COMP = {"competencia": "PRUEBA_SQL Llantera X", "marcas": "PRUEBA_SQL Marca A", "aplicacion": "Tracción",
        "medida": "11R22.5", "precio": 5432.10, "promociones": "PRUEBA_SQL 3x2", "evidencia": True,
        "llamada_validacion": False, "observaciones": "PRUEBA_SQL obs"}


def guardar_comp(cn, uid, exp, p, cid=None):
    return como_uno(cn, uid, "select public.guardar_competencia(%s, %s::jsonb, %s)", (exp, json.dumps(p), cid))


@pytest.fixture()
def comp(esc):
    cn, u, d = esc
    cid = guardar_comp(cn, u["puente"], d["exp1"], COMP)
    return cn, u, d, cid


@pytest.mark.parametrize("rol", ["puente", "admin"])
def test_competencia_inserta_edita_y_borra(esc, rol):
    cn, u, d = esc
    cid = guardar_comp(cn, u[rol], d["exp1"], COMP)
    fila = todos(cn, "select expediente_id, competencia, marcas, aplicacion, medida, precio, promociones, evidencia, "
                     "llamada_validacion, observaciones, creado_por from public.expediente_competencia where id = %s",
                 (cid,))[0]
    assert str(fila[0]) == d["exp1"] and fila[1:5] == ("PRUEBA_SQL Llantera X", "PRUEBA_SQL Marca A", "Tracción", "11R22.5")
    assert float(fila[5]) == 5432.10 and fila[6:10] == ("PRUEBA_SQL 3x2", True, False, "PRUEBA_SQL obs")
    assert fila[10] == u[rol]
    assert len(eventos(cn, d["exp1"], "competencia")) == 1

    cid2 = guardar_comp(cn, u[rol], d["exp1"], {"competencia": " PRUEBA_SQL Llantera Y ", "precio": ""}, cid)
    assert cid2 == cid
    fila = todos(cn, "select competencia, marcas, precio from public.expediente_competencia where id = %s", (cid,))[0]
    assert fila == ("PRUEBA_SQL Llantera Y", None, None)
    assert uno(cn, "select count(*) from public.expediente_competencia where expediente_id = %s", (d["exp1"],)) == 1
    assert len(eventos(cn, d["exp1"], "competencia")) == 2

    with como(cn, u[rol]):
        cn.execute("select public.borrar_competencia(%s)", (cid,))
    assert uno(cn, "select count(*) from public.expediente_competencia where id = %s", (cid,)) == 0
    ev = eventos(cn, d["exp1"], "competencia")
    assert len(ev) == 3 and all(e[3] == u[rol] for e in ev)
    assert "PRUEBA_SQL Llantera Y" in ev[2][2]


@pytest.mark.parametrize("rol", NO_PUENTE + ["edn2"])
def test_competencia_otros_roles_no_escriben(comp, rol):
    cn, u, d, cid = comp
    falla(cn, u[rol], "select public.guardar_competencia(%s, %s::jsonb)", (d["exp1"], json.dumps(COMP)),
          match="Solo Héctor Real")
    falla(cn, u[rol], "select public.guardar_competencia(%s, %s::jsonb, %s)",
          (d["exp1"], json.dumps({"competencia": "PRUEBA_SQL hack"}), cid), match="Solo Héctor Real")
    falla(cn, u[rol], "select public.borrar_competencia(%s)", (cid,), match="Solo Héctor Real")
    assert todos(cn, "select competencia from public.expediente_competencia where expediente_id = %s",
                 (d["exp1"],)) == [("PRUEBA_SQL Llantera X",)]
    assert len(eventos(cn, d["exp1"], "competencia")) == 1


@pytest.mark.parametrize("p", [{}, {"competencia": ""}, {"competencia": "   "}, {"marcas": "PRUEBA_SQL sin nombre"}])
def test_competencia_exige_nombre(esc, p):
    cn, u, d = esc
    falla(cn, u["puente"], "select public.guardar_competencia(%s, %s::jsonb)", (d["exp1"], json.dumps(p)),
          match="Indica la competencia")
    assert uno(cn, "select count(*) from public.expediente_competencia where expediente_id = %s", (d["exp1"],)) == 0


def test_competencia_editar_exige_nombre(comp):
    cn, u, d, cid = comp
    falla(cn, u["puente"], "select public.guardar_competencia(%s, %s::jsonb, %s)",
          (d["exp1"], json.dumps({"competencia": ""}), cid), match="Indica la competencia")


def test_competencia_precio_negativo(esc):
    cn, u, d = esc
    falla(cn, u["puente"], "select public.guardar_competencia(%s, %s::jsonb)",
          (d["exp1"], json.dumps({**COMP, "precio": -5})))


def test_competencia_renglon_de_otro_expediente(comp):
    cn, u, d, cid = comp
    falla(cn, u["puente"], "select public.guardar_competencia(%s, %s::jsonb, %s)",
          (d["exp2"], json.dumps(COMP), cid), match="El renglón no existe")
    assert uno(cn, "select expediente_id::text from public.expediente_competencia where id = %s", (cid,)) == d["exp1"]


def test_competencia_expediente_o_renglon_inexistente(esc):
    cn, u, _ = esc
    falla(cn, u["puente"], "select public.guardar_competencia(gen_random_uuid(), %s::jsonb)", (json.dumps(COMP),),
          match="no existe")
    falla(cn, u["puente"], "select public.borrar_competencia(gen_random_uuid())", match="no existe")


@pytest.mark.parametrize("quien, ve", [
    ("admin", True), ("direccion", True), ("comercial", True), ("puente", True), ("edn", True),
    ("edn2", False), ("coord_ca", False), ("negociacion", False),
])
def test_rls_competencia_lectura(comp, quien, ve):
    """La lee quien puede leer el expediente (expediente en Inteligencia de Z1)."""
    cn, u, d, cid = comp
    lee_exp = como_uno(cn, u[quien], "select count(*) from public.expedientes where id = %s", (d["exp1"],))
    n = como_uno(cn, u[quien], "select count(*) from public.expediente_competencia where id = %s", (cid,))
    assert n == lee_exp == (1 if ve else 0)


def test_rls_competencia_coord_ca_en_conexion(comp):
    cn, u, d, cid = comp
    cn.execute("update public.expedientes set etapa = 'conexion_ca' where id = %s", (d["exp1"],))
    assert como_uno(cn, u["coord_ca"], "select count(*) from public.expediente_competencia where id = %s", (cid,)) == 1


def test_rls_competencia_inactivo_no_ve(comp):
    cn, _, _, cid = comp
    inactivo = crear_usuario(cn, "admin", activo=False)
    assert como_uno(cn, inactivo, "select count(*) from public.expediente_competencia where id = %s", (cid,)) == 0


@pytest.mark.parametrize("rol", ROLES)
def test_rls_competencia_nadie_escribe_directo(comp, rol):
    cn, u, d, cid = comp
    falla(cn, u[rol], "insert into public.expediente_competencia (expediente_id, competencia) values (%s, 'PRUEBA_SQL')",
          (d["exp1"],), exc=INSUF)
    falla(cn, u[rol], "update public.expediente_competencia set competencia = 'PRUEBA_SQL' where id = %s", (cid,),
          exc=INSUF)
    falla(cn, u[rol], "delete from public.expediente_competencia where id = %s", (cid,), exc=INSUF)
    assert uno(cn, "select competencia from public.expediente_competencia where id = %s", (cid,)) == "PRUEBA_SQL Llantera X"


def test_competencia_anon(comp):
    cn, _, d, cid = comp
    for priv in ("select", "insert", "update", "delete", "truncate", "references", "trigger"):
        assert uno(cn, "select has_table_privilege('anon', 'public.expediente_competencia', %s)", (priv,)) is False, priv
    falla(cn, None, "select count(*) from public.expediente_competencia", exc=INSUF, rol_pg="anon")
    falla(cn, None, "select public.guardar_competencia(%s, %s::jsonb)", (d["exp1"], json.dumps(COMP)),
          exc=INSUF, rol_pg="anon")
    falla(cn, None, "select public.borrar_competencia(%s)", (cid,), exc=INSUF, rol_pg="anon")


def test_competencia_se_borra_con_el_expediente(comp):
    cn, _, d, cid = comp
    cn.execute("delete from public.expedientes where id = %s", (d["exp1"],))
    assert uno(cn, "select count(*) from public.expediente_competencia where id = %s", (cid,)) == 0


# ================================================================ 6. seguridad de la migración 0015
FUNCIONES_DEFINER = ["public.guardar_competencia(uuid, jsonb, uuid)", "public.borrar_competencia(uuid)",
                     "public.guardar_datos_comercial(uuid, jsonb)"]
FUNCIONES_NUEVAS = FUNCIONES_DEFINER + [
    "public.kanban_expedientes(public.estado_expediente)",
    "public.estatus_comercial(public.etapa_expediente, public.estado_expediente, public.estatus_operacion, "
    "public.validacion_ca)",
]


@pytest.mark.parametrize("firma", FUNCIONES_NUEVAS)
def test_funciones_nuevas_sin_anon_y_search_path(tx, firma):
    cn = tx
    assert uno(cn, "select has_function_privilege('anon', %s, 'execute')", (firma,)) is False
    assert uno(cn, "select has_function_privilege('authenticated', %s, 'execute')", (firma,)) is True
    acl = uno(cn, "select coalesce(array_to_string(proacl, ','), '') from pg_proc where oid = %s::regprocedure", (firma,))
    assert acl, "sin ACL explícita: PUBLIC conserva execute por omisión"
    assert not any(a.startswith("=") for a in acl.split(",") if a), acl
    cfg = uno(cn, "select array_to_string(proconfig, ',') from pg_proc where oid = %s::regprocedure", (firma,))
    assert cfg and "search_path=" in cfg


@pytest.mark.parametrize("firma", FUNCIONES_DEFINER)
def test_funciones_escritura_son_security_definer(tx, firma):
    assert uno(tx, "select prosecdef from pg_proc where oid = %s::regprocedure", (firma,)) is True


def test_kanban_es_security_invoker(tx):
    """El kanban hereda la RLS de expedientes: no debe ser SECURITY DEFINER."""
    assert uno(tx, "select prosecdef from pg_proc where oid = 'public.kanban_expedientes(public.estado_expediente)'"
                   "::regprocedure") is False


def test_kanban_firma_unica(tx):
    assert uno(tx, "select count(*) from pg_proc where proname = 'kanban_expedientes' "
                   "and pronamespace = 'public'::regnamespace") == 1


def test_tabla_competencia_rls_y_politicas(tx):
    cn = tx
    assert uno(cn, "select relrowsecurity from pg_class where oid = 'public.expediente_competencia'::regclass") is True
    pols = todos(cn, "select cmd, roles::text[] from pg_policies where schemaname = 'public' "
                     "and tablename = 'expediente_competencia'")
    assert pols and all(cmd == "SELECT" for cmd, _ in pols), pols
    assert all(r == ["authenticated"] for _, r in pols), pols
    assert uno(cn, "select has_table_privilege('authenticated', 'public.expediente_competencia', 'select')") is True
    for priv in ("insert", "update", "delete", "truncate"):
        assert uno(cn, "select has_table_privilege('authenticated', 'public.expediente_competencia', %s)",
                   (priv,)) is False, priv
