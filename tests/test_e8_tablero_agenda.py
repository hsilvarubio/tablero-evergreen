"""C01-E8 — Tablero (D-16, D-20 corregida, D-23, D-24, D-25, D-38) y agenda calculada (un caso por prioridad)."""
from __future__ import annotations

import json

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    CIUDAD1, GRANDES, LLAVES_SENSIBLES, MACRO, PEQUENOS, RAISE, ROLES, ROLES_MARGEN, SUC1, SUC2, Z1, Z2,
    crear_cliente, crear_cuenta, crear_expediente, crear_hist, crear_interaccion, crear_prospecto, crear_usuario,
    crear_venta_en, crear_zonas, falla, llaves_recursivas, recalcular, rpc_json, uno, usuarios_por_rol,
)

ROLES_SIN_MARGEN = [r for r in ROLES if r not in ROLES_MARGEN]


# ---------------------------------------------------------------- tablero
@pytest.fixture()
def tablero(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    anio, mes = cn.execute("select extract(year from d)::int, extract(month from d)::int "
                           "from (select (date_trunc('month', public.hoy_negocio()) - interval '1 month')::date as d) x").fetchone()
    crear_cliente(cn, "PRUEBA_C1", "PRUEBA_CTA1", SUC1, subsegmento=GRANDES)
    crear_cliente(cn, "PRUEBA_C1M", "PRUEBA_CTA1M", SUC1, subsegmento=MACRO)
    crear_cliente(cn, "PRUEBA_C1P", "PRUEBA_CTA1P", SUC1, subsegmento=PEQUENOS)
    crear_cliente(cn, "PRUEBA_C2", "PRUEBA_CTA2", SUC2, subsegmento=GRANDES)
    # Universo meta (cuentan): 10 + 5 en Z1.
    crear_venta_en(cn, "PRUEBA_CTA1", anio, mes, 5, unidades=10, venta=10000, utilidad=1500, subsegmento=GRANDES)
    crear_venta_en(cn, "PRUEBA_CTA1M", anio, mes, 6, unidades=5, venta=5000, utilidad=1000, subsegmento=MACRO)
    # Fuera del universo meta (no cuentan).
    crear_venta_en(cn, "PRUEBA_CTA1P", anio, mes, 7, unidades=100, subsegmento=PEQUENOS)
    crear_venta_en(cn, "PRUEBA_CTA1", anio, mes, 8, unidades=50, linea="Rin")
    crear_venta_en(cn, "PRUEBA_CTA1", anio, mes, 9, unidades=70, segmento="PRUEBA_OTRO")
    # Otra zona.
    crear_venta_en(cn, "PRUEBA_CTA2", anio, mes, 5, unidades=20, venta=20000, utilidad=2000, sucursal=SUC2)
    recalcular(cn)
    return cn, u, {"anio": anio, "mes": mes}


def _tablero(cn, uid, filtros: dict):
    return rpc_json(cn, uid, "select public.tablero_resumen(%s::jsonb)", (json.dumps(filtros),))


def test_total_llanta_camion_todos_los_segmentos(tablero):
    """D-20 corregida: el total es Llanta Camión de todos los segmentos y subsegmentos (no cuenta el Rin)."""
    cn, u, p = tablero
    t = _tablero(cn, u["direccion"], {**p, "zona": Z1})
    assert float(t["total"]["kpi"]["llantas"]) == 10 + 5 + 100 + 70
    assert t["total"]["kpi"]["clientes"] == 3
    segs = {s["segmento"]: float(s["llantas"]) for s in t["total"]["segmentos"]}
    assert segs == {"TYCMORS": 115, "PRUEBA_OTRO": 70}


def test_pilar_1_solo_tycmors_meta(tablero):
    """D-38: Proyecto Pilar 1 = TYCMORS en subsegmentos con cuenta_meta."""
    cn, u, p = tablero
    t = _tablero(cn, u["direccion"], {**p, "zona": Z1})
    k = t["pilar"]["kpi"]
    assert float(k["llantas"]) == 15 and k["clientes"] == 2
    assert float(k["margen_pct"]) == round(100 * 2500 / 15000, 1)
    por_sub = {s["subsegmento"]: s for s in t["pilar"]["subsegmentos"]}
    assert float(por_sub[GRANDES]["llantas"]) == 10 and float(por_sub[MACRO]["llantas"]) == 5
    assert PEQUENOS not in por_sub


def test_pilar_no_se_compara_contra_la_meta(tablero):
    cn, u, p = tablero
    t = _tablero(cn, u["direccion"], p)
    assert "meta_mes" not in t["pilar"]
    assert "meta_mes" in t["total"]
    # C-02 (D-46): las metas del Pilar van por fuente, no como un total del Pilar.
    assert all("meta" in f for f in t["pilar"]["fuentes"])


def test_filtro_subsegmento_solo_afecta_al_pilar(tablero):
    cn, u, p = tablero
    t = _tablero(cn, u["direccion"], {**p, "zona": Z1, "subsegmento": MACRO})
    assert float(t["pilar"]["kpi"]["llantas"]) == 5
    assert [s["subsegmento"] for s in t["pilar"]["subsegmentos"]] == [MACRO]
    assert float(t["total"]["kpi"]["llantas"]) == 185   # el total no filtra por subsegmento


def test_filtro_sucursal(tablero):
    cn, u, p = tablero
    t = _tablero(cn, u["direccion"], {**p, "sucursal": SUC2})
    assert float(t["pilar"]["kpi"]["llantas"]) == 20
    assert float(t["total"]["kpi"]["llantas"]) == 20


def test_edn_solo_su_zona(tablero):
    cn, u, p = tablero
    t = _tablero(cn, u["edn"], {**p, "zona": Z2})   # el filtro de otra zona se ignora
    assert float(t["pilar"]["kpi"]["llantas"]) == 15
    assert float(t["total"]["kpi"]["llantas"]) == 185


def test_edn_sin_margen_ni_desglose(tablero):
    cn, u, p = tablero
    t = _tablero(cn, u["edn"], p)
    assert "margen_pct" not in t["total"]["kpi"] and "margen_pct" not in t["pilar"]["kpi"]
    assert all("margen_pct" not in s for s in t["pilar"]["subsegmentos"])
    assert t["total"]["segmentos"] is None and t["desglose_visible"] is False
    assert t["margen_visible"] is False
    assert not llaves_recursivas(t) & LLAVES_SENSIBLES


@pytest.mark.parametrize("rol", ROLES_SIN_MARGEN)
def test_roles_sin_margen_no_reciben_margen(tablero, rol):
    cn, u, p = tablero
    t = _tablero(cn, u[rol], p)
    assert not llaves_recursivas(t) & LLAVES_SENSIBLES
    assert t["total"]["segmentos"] is None   # desglose por segmento solo para admin, direccion, comercial y puente


@pytest.mark.parametrize("rol", ROLES_MARGEN)
def test_roles_con_margen_y_desglose(tablero, rol):
    cn, u, p = tablero
    t = _tablero(cn, u[rol], {**p, "zona": Z1})
    assert "margen_pct" in t["total"]["kpi"] and "margen_pct" in t["pilar"]["kpi"]
    assert all("margen_pct" in s for s in t["pilar"]["subsegmentos"])
    assert all("margen_pct" in s for s in t["total"]["segmentos"])
    assert t["margen_visible"] is True and t["desglose_visible"] is True


def test_tablero_edn_inicio_sin_margen(tablero):
    cn, u, _ = tablero
    t = rpc_json(cn, u["edn"], "select public.tablero_edn()")
    # C-02 (D-48): la cuota del mes es la meta de cuentas nuevas F2 de la zona.
    assert t["zona"] == Z1 and t["meta_cuentas"] == 3 and t["cuota_anio"] == 36
    assert not llaves_recursivas(t) & LLAVES_SENSIBLES


def test_tablero_edn_sin_zona(tablero):
    cn, _, p = tablero
    e = crear_usuario(cn, "edn", zona=None, nombre="PRUEBA_edn_sin_zona")
    assert _tablero(cn, e, p) == {"zona_sin_asignar": True}


def test_tablero_meta_mes_2027(tablero):
    cn, u, _ = tablero
    t = _tablero(cn, u["direccion"], {"anio": 2027, "mes": 4, "zona": Z1})
    assert t["total"]["meta_mes"] == 7500


@pytest.fixture()
def con_datos_reales(tx):
    if uno(tx, "select count(*) from public.ventas where anio = 2026 and mes in (9, 10)") == 0:
        pytest.skip("Sin ventas reales de sep–oct 2026 en dev")
    return tx, crear_usuario(tx, "direccion", nombre="PRUEBA_direccion")


@pytest.mark.parametrize("mes,esperado", [(9, 5078), (10, 5594)])
def test_control_real_total_llanta_camion(con_datos_reales, mes, esperado):
    """D-20 corregida: Llanta Camión de todos los segmentos, sep 5,078 y oct 5,594."""
    tx, d = con_datos_reales
    assert float(_tablero(tx, d, {"anio": 2026, "mes": mes})["total"]["kpi"]["llantas"]) == esperado


@pytest.mark.parametrize("mes,esperado", [(9, 2771), (10, 3144)])
def test_control_real_proyecto_pilar_1(con_datos_reales, mes, esperado):
    """D-38: Proyecto Pilar 1, sep 2,771 y oct 3,144."""
    tx, d = con_datos_reales
    assert float(_tablero(tx, d, {"anio": 2026, "mes": mes})["pilar"]["kpi"]["llantas"]) == esperado


# ---------------------------------------------------------------- agenda EDN
@pytest.fixture()
def agenda(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    u["edn2"] = crear_usuario(cn, "edn", zona=Z2, nombre="PRUEBA_edn2")
    crear_cliente(cn, "PRUEBA_CCAI", "PRUEBA_CTACAI", SUC1, subsegmento=GRANDES)
    crear_hist(cn, "PRUEBA_CTACAI", 0, 1, 100)      # año en curso: 100
    crear_hist(cn, "PRUEBA_CTACAI", -1, 1, 1000)    # año anterior: 1,000 → 10 %
    top = crear_prospecto(cn, "PRUEBA_TOP", CIUDAD1, subsegmento=MACRO, en_top=True, lugar_top=1)
    recalcular(cn)
    e = u["edn"]
    k = {}
    # 1) confirmar presentación (Héctor Real la agendó para mañana)
    k[1] = crear_cuenta(cn, "PRUEBA_AG1", Z1, edn_id=e)
    crear_expediente(cn, k[1], e, "presentacion", pres_resultado="agendada", campos_sql={"pres_fecha": "public.hoy_negocio() + 1"})
    # 2) pasar a Héctor Real: interlocutor interesado, sin expediente
    k[2] = crear_cuenta(cn, "PRUEBA_AG2", Z1, edn_id=e)
    crear_interaccion(cn, k[2], e, 0, "con_interlocutor_interesado", contacto_nombre="PRUEBA Interlocutor",
                      siguiente_paso="PRUEBA seguir", siguiente_dias=5)
    # 3) compromiso vencido
    k[3] = crear_cuenta(cn, "PRUEBA_AG3", Z1, edn_id=e)
    crear_interaccion(cn, k[3], e, -2, "sin_contacto", siguiente_paso="PRUEBA llamar", siguiente_dias=-1)
    # 4) sin siguiente paso desde hace 10 días
    k[4] = crear_cuenta(cn, "PRUEBA_AG4", Z1, edn_id=e)
    crear_interaccion(cn, k[4], e, -10, "sin_contacto")
    # Cuenta de otro EDN con compromiso vencido: no debe aparecer en la agenda de e.
    k["otro"] = crear_cuenta(cn, "PRUEBA_AGX", Z2, edn_id=u["edn2"])
    crear_interaccion(cn, k["otro"], u["edn2"], -2, "sin_contacto", siguiente_paso="PRUEBA otro", siguiente_dias=-1)
    return cn, u, k, str(top)


def _filas_edn(cn, uid, usuario=None):
    if usuario is None:
        return rpc_json(cn, uid, "select public.agenda_edn()")
    return rpc_json(cn, uid, "select public.agenda_edn(%s)", (usuario,))


@pytest.mark.parametrize("prioridad,tipo", [
    (1, "confirmar_presentacion"), (2, "completar_expediente"),  # C-02 (D-54): sin "pasar a HR"
    (3, "compromiso"), (4, "sin_seguimiento"),
])
def test_agenda_edn_prioridades_1_a_4(agenda, prioridad, tipo):
    cn, u, k, _ = agenda
    filas = _filas_edn(cn, u["edn"])["filas"]
    mias = [f for f in filas if f["cuenta_id"] == str(k[prioridad])]
    assert mias, f"La cuenta del caso {prioridad} no aparece"
    assert (mias[0]["prioridad"], mias[0]["tipo"]) == (prioridad, tipo)


def test_agenda_edn_prioridad_5_caida(agenda):
    cn, u, _, _ = agenda
    filas = _filas_edn(cn, u["edn"])["filas"]
    caida = [f for f in filas if f["tipo"] == "caida" and f["id_crm"] == "PRUEBA_CCAI"]
    assert caida, "No aparece el cliente con caída"
    assert caida[0]["prioridad"] == 5 and "10%" in caida[0]["chip"]
    assert "con_saldo_vencido" in caida[0] and isinstance(caida[0]["con_saldo_vencido"], bool)  # bandera, no monto
    assert "saldo_vencido" not in caida[0]


def test_agenda_edn_prioridad_6_top(agenda):
    cn, u, _, top = agenda
    filas = _filas_edn(cn, u["edn"])["filas"]
    t = [f for f in filas if f["tipo"] == "top" and f["prospecto_id"] == top]
    assert t and t[0]["prioridad"] == 6


def test_agenda_edn_orden_por_prioridad(agenda):
    cn, u, _, _ = agenda
    prios = [f["prioridad"] for f in _filas_edn(cn, u["edn"])["filas"]]
    assert prios == sorted(prios)
    assert {1, 2, 3, 4, 5, 6} <= set(prios)


def test_agenda_edn_no_trae_cuentas_de_otro(agenda):
    cn, u, k, _ = agenda
    filas = _filas_edn(cn, u["edn"])["filas"]
    assert not [f for f in filas if f["cuenta_id"] == str(k["otro"])]
    assert not llaves_recursivas(filas) & LLAVES_SENSIBLES


def test_agenda_edn_caida_no_si_hubo_interaccion_reciente(agenda):
    cn, u, _, _ = agenda
    kc = crear_cuenta(cn, "PRUEBA_CCAI EMPRESA", Z1, edn_id=u["edn"], id_crm="PRUEBA_CCAI")
    crear_interaccion(cn, kc, u["edn"], -3, "sin_interes_por_ahora", siguiente_paso="PRUEBA", siguiente_dias=10)
    filas = _filas_edn(cn, u["edn"])["filas"]
    assert not [f for f in filas if f["tipo"] == "caida" and f["id_crm"] == "PRUEBA_CCAI"]


def test_agenda_edn_sin_zona(agenda):
    cn, _, _, _ = agenda
    e = crear_usuario(cn, "edn", zona=None, nombre="PRUEBA_edn_sin_zona")
    k = crear_cuenta(cn, "PRUEBA_AG_SZ", None, edn_id=e, ciudad="PRUEBA_SIN_CIUDAD")
    crear_interaccion(cn, k, e, -2, "sin_contacto", siguiente_paso="PRUEBA", siguiente_dias=-1)
    a = _filas_edn(cn, e)
    assert a["zona_sin_asignar"] is True
    assert {f["tipo"] for f in a["filas"]} == {"compromiso"}   # solo lo que él registró; sin caída ni Top


def test_agenda_edn_de_otro_solo_puente_admin(agenda):
    cn, u, k, _ = agenda
    for rol in ("puente", "admin"):
        filas = _filas_edn(cn, u[rol], u["edn"])["filas"]
        assert [f for f in filas if f["cuenta_id"] == str(k[3])]
    falla(cn, u["edn2"], "select public.agenda_edn(%s)", (u["edn"],), exc=RAISE, match="No tienes acceso")
    falla(cn, u["direccion"], "select public.agenda_edn(%s)", (u["edn"],), exc=RAISE, match="No tienes acceso")


# ---------------------------------------------------------------- agenda de Héctor Real
@pytest.fixture()
def agenda_hr(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    e, hr = u["edn"], u["puente"]

    def exp(nombre, etapa, **campos):
        return crear_expediente(cn, crear_cuenta(cn, nombre, Z1, edn_id=e), e, etapa, **campos)

    x = {
        "tomar": exp("PRUEBA_HR1", "por_tomar"),
        "presentacion": exp("PRUEBA_HR2", "presentacion", responsable_id=hr, pres_resultado="agendada",
                            pres_medio="presencial", campos_sql={"pres_fecha": "public.hoy_negocio()"}),
        "agendar": exp("PRUEBA_HR3", "presentacion", responsable_id=hr, pres_resultado="por_agendar"),
        "conectar": exp("PRUEBA_HR4", "propuesta", responsable_id=hr, prop_estatus="ganada", prop_volumen_mes=50,
                        prop_precio_condiciones="PRUEBA"),
        "conectar_regresada": exp("PRUEBA_HR4b", "conexion_ca", responsable_id=hr, ca_validacion="regresada",
                                  ca_motivo_regreso="PRUEBA falta RFC"),
        "propuesta": exp("PRUEBA_HR5", "propuesta", responsable_id=hr, prop_estatus="en_negociacion",
                         campos_sql={"prop_estatus_en": "now() - interval '4 days'"}),
        "inteligencia": exp("PRUEBA_HR6", "inteligencia", responsable_id=hr, int_decide_nombre="PRUEBA Decide",
                            int_decide_puesto="PRUEBA Dueño"),
        "sin_compra": exp("PRUEBA_HR8", "conexion_ca", responsable_id=hr, ca_validacion="aceptada",
                          campos_sql={"ca_entregado_en": "now() - interval '50 days'"}),
        "con_compra_reciente": exp("PRUEBA_HR8b", "conexion_ca", responsable_id=hr, ca_validacion="aceptada",
                                   campos_sql={"ca_entregado_en": "now() - interval '20 days'"}),
    }
    # Negociaciones propias: una con 6 días sin movimiento (aparece) y otra con 2 (no aparece).
    cn.execute("alter table public.negociaciones disable trigger negociaciones_movimiento")
    neg_vieja = uno(cn, "insert into public.negociaciones (cliente_texto, volumen_llantas, responsable_id, estatus, "
                        "ultimo_movimiento) values ('PRUEBA_NEG_VIEJA', 30, %s, 'en_negociacion', now() - interval '6 days') "
                        "returning id", (hr,))
    neg_nueva = uno(cn, "insert into public.negociaciones (cliente_texto, volumen_llantas, responsable_id, estatus, "
                        "ultimo_movimiento) values ('PRUEBA_NEG_NUEVA', 30, %s, 'en_negociacion', now() - interval '2 days') "
                        "returning id", (hr,))
    neg_ganada = uno(cn, "insert into public.negociaciones (cliente_texto, volumen_llantas, responsable_id, estatus, "
                         "ultimo_movimiento) values ('PRUEBA_NEG_GANADA', 30, %s, 'ganada', now() - interval '9 days') "
                         "returning id", (hr,))
    cn.execute("alter table public.negociaciones enable trigger negociaciones_movimiento")
    return cn, u, x, {"vieja": neg_vieja, "nueva": neg_nueva, "ganada": neg_ganada}


ESPERADO_HR = [
    ("tomar", 1, "tomar"), ("presentacion", 2, "presentacion"), ("agendar", 3, "agendar"),
    ("conectar", 4, "conectar"), ("conectar_regresada", 4, "conectar"), ("propuesta", 5, "propuesta"),
    ("inteligencia", 6, "inteligencia"), ("sin_compra", 8, "sin_compra"),
]


@pytest.mark.parametrize("caso,prioridad,tipo", ESPERADO_HR)
def test_agenda_puente_por_prioridad(agenda_hr, caso, prioridad, tipo):
    cn, u, x, _ = agenda_hr
    filas = rpc_json(cn, u["puente"], "select public.agenda_puente()")["filas"]
    mias = [f for f in filas if f["expediente_id"] == str(x[caso])]
    assert mias, f"El expediente del caso {caso} no aparece"
    assert (mias[0]["prioridad"], mias[0]["tipo"]) == (prioridad, tipo)


def test_agenda_puente_detalles(agenda_hr):
    cn, u, x, _ = agenda_hr
    filas = {f["expediente_id"]: f for f in rpc_json(cn, u["puente"], "select public.agenda_puente()")["filas"]}
    assert "falta:" in filas[str(x["inteligencia"])]["detalle"]
    assert "consumo llantas/mes" in filas[str(x["inteligencia"])]["faltan"]
    assert "PRUEBA falta RFC" in filas[str(x["conectar_regresada"])]["detalle"]
    assert filas[str(x["presentacion"])]["detalle"].startswith("hoy")
    assert str(x["con_compra_reciente"]) not in filas   # menos de 45 días desde la entrega


def test_agenda_puente_orden(agenda_hr):
    cn, u, _, _ = agenda_hr
    prios = [f["prioridad"] for f in rpc_json(cn, u["puente"], "select public.agenda_puente()")["filas"]]
    assert prios == sorted(prios)


def test_agenda_puente_negociaciones_5_dias(agenda_hr):
    cn, u, _, n = agenda_hr
    negs = {g["id"]: g for g in rpc_json(cn, u["puente"], "select public.agenda_puente()")["negociaciones"]}
    assert str(n["vieja"]) in negs and negs[str(n["vieja"])]["dias"] >= 6
    assert str(n["nueva"]) not in negs
    assert str(n["ganada"]) not in negs


@pytest.mark.parametrize("rol", ["edn", "coord_ca", "direccion", "comercial", "negociacion"])
def test_agenda_puente_solo_puente_admin(agenda_hr, rol):
    cn, u, _, _ = agenda_hr
    falla(cn, u[rol], "select public.agenda_puente()", exc=RAISE, match="No tienes acceso")


def test_agenda_equipo_puente(agenda):
    cn, u, k, _ = agenda
    eq = rpc_json(cn, u["admin"], "select public.agenda_equipo()")
    mio = [p for p in eq if p["id"] == str(u["edn"])]
    assert mio and len(mio[0]["filas"]) <= 3
    falla(cn, u["edn"], "select public.agenda_equipo()", exc=RAISE, match="No tienes acceso")
