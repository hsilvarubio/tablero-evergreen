"""C01-E5 — Interacciones y primer contacto (D-13, D-15, D-17), adaptadas a C-02: tres resultados (D-52) y
expediente automático (D-54, T-19) en lugar de la casilla "pasar a Héctor Real"."""
from __future__ import annotations

import json

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    CIUDAD1, GRANDES, HOMBRES, PEQUENOS, RAISE, SUC1, Z1, Z2,
    como, crear_cliente, crear_cuenta, crear_prospecto, crear_usuario, crear_zonas, falla, falla_su, recalcular,
    rpc_json, todos, uno, usuarios_por_rol,
)

BASE = {
    "tipo": "presencial", "resultado": "con_interlocutor_interesado",
    "contacto_nombre": "PRUEBA Ana Interlocutora", "contacto_puesto": "PRUEBA Compras",
    "contacto_medio": "5500000001", "unidades": 30, "subsegmento": GRANDES,
    "nota": "PRUEBA nota",
}
# Con siguiente paso del catálogo y los datos completos, el expediente se abre solo (D-54).
PASA = {"siguiente_paso": "Presentación con Héctor Real", "siguiente_fecha": "2099-01-01"}
# Sin siguiente paso no se abre.
NO_PASA = {"resultado": "sin_interes_por_ahora"}


def registrar(cn, uid, **cambios):
    p = {**BASE, **cambios}
    return rpc_json(cn, uid, "select public.registrar_interaccion(%s::jsonb)", (json.dumps(p),))


def registrar_sql(**cambios):
    return "select public.registrar_interaccion(%s::jsonb)", (json.dumps({**BASE, **cambios}),)


@pytest.fixture()
def esc(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    u["edn2"] = crear_usuario(cn, "edn", zona=Z2, nombre="PRUEBA_edn2")
    crear_cliente(cn, "PRUEBA_C1", "PRUEBA_CTA1", SUC1)
    crear_cliente(cn, "PRUEBA_CHC", "PRUEBA_CTAHC", SUC1, subsegmento=HOMBRES)
    pros = crear_prospecto(cn, "PRUEBA_PROS1", CIUDAD1, subsegmento=GRANDES)
    pros_peq = crear_prospecto(cn, "PRUEBA_PROS_PEQ", CIUDAD1, subsegmento=PEQUENOS)
    recalcular(cn)
    return cn, u, {"pros": str(pros), "pros_peq": str(pros_peq)}


# ---------------------------------------------------------------- una cuenta y un expediente por empresa
def test_dos_edn_mismo_prospecto_una_cuenta_un_expediente(esc):
    cn, u, d = esc
    r1 = registrar(cn, u["edn"], prospecto_id=d["pros"], **PASA)
    r2 = registrar(cn, u["edn2"], prospecto_id=d["pros"], **PASA,
                   contacto_nombre="PRUEBA Otro", contacto_puesto="PRUEBA Dueño")
    assert r1["cuenta_id"] == r2["cuenta_id"]
    assert r1["expediente_id"] == r2["expediente_id"] and r1["expediente_id"] is not None
    assert r1["primer_contacto"] is True and r2["primer_contacto"] is False
    assert uno(cn, "select count(*) from public.cuentas where prospecto_id = %s", (d["pros"],)) == 1
    assert uno(cn, "select count(*) from public.expedientes where cuenta_id = %s", (r1["cuenta_id"],)) == 1
    assert uno(cn, "select count(*) from public.interacciones where cuenta_id = %s", (r1["cuenta_id"],)) == 2
    assert uno(cn, "select count(*) from public.interacciones where cuenta_id = %s and marca_primer_contacto",
               (r1["cuenta_id"],)) == 1
    assert uno(cn, "select count(*) from public.expediente_eventos where expediente_id = %s and evento = 'creado'",
               (r1["expediente_id"],)) == 1


def test_dos_edn_mismo_cliente_una_cuenta(esc):
    cn, u, _ = esc
    r1 = registrar(cn, u["edn"], id_crm="PRUEBA_C1", **PASA)
    r2 = registrar(cn, u["edn2"], id_crm="PRUEBA_C1", **PASA)
    assert r1["cuenta_id"] == r2["cuenta_id"] and r1["expediente_id"] == r2["expediente_id"]
    assert uno(cn, "select count(*) from public.cuentas where id_crm = 'PRUEBA_C1'") == 1


def test_sin_pasar_no_crea_expediente_y_reutiliza_cuenta(esc):
    cn, u, d = esc
    r1 = registrar(cn, u["edn"], prospecto_id=d["pros"], **NO_PASA)
    r2 = registrar(cn, u["edn"], prospecto_id=d["pros"], **NO_PASA)
    assert r1["cuenta_id"] == r2["cuenta_id"]
    assert r1["expediente_id"] is None and r1["primer_contacto"] is False
    assert uno(cn, "select count(*) from public.expedientes where cuenta_id = %s", (r1["cuenta_id"],)) == 0


def test_expediente_por_tomar_y_cuenta_del_edn(esc):
    """D-13: la cuenta y el expediente quedan con el EDN (de la zona)."""
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], **PASA)
    etapa, estado, edn_id, pc = cn.execute(
        "select etapa::text, estado::text, edn_id, primer_contacto_en = public.hoy_negocio() from public.expedientes where id = %s",
        (r["expediente_id"],)).fetchone()
    assert (etapa, estado, edn_id, pc) == ("por_tomar", "activo", u["edn"], True)
    assert uno(cn, "select edn_id from public.cuentas where id = %s", (r["cuenta_id"],)) == u["edn"]
    assert uno(cn, "select zona from public.cuentas where id = %s", (r["cuenta_id"],)) == Z1


def test_empresa_nueva_ya_no_se_da_de_alta(esc):
    """D-87: ni con todos los datos; no deja prospecto, cuenta ni interacción."""
    cn, u, _ = esc
    sql, params = registrar_sql(nueva={"nombre": "PRUEBA_NUEVA SA", "ciudad": CIUDAD1, "subsegmento": GRANDES}, **PASA)
    falla(cn, u["edn"], sql, params, exc=RAISE, match="no se dan de alta empresas")
    assert uno(cn, "select count(*) from public.prospectos where empresa = 'PRUEBA_NUEVA SA'") == 0
    assert uno(cn, "select count(*) from public.interacciones where usuario_id = %s", (u["edn"],)) == 0


def test_datos_basicos_solo_si_faltan(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], **NO_PASA, unidades=30)
    registrar(cn, u["edn"], prospecto_id=d["pros"], **NO_PASA, unidades=999, subsegmento="MACRO TRANSPORTISTAS")
    unidades, sub = cn.execute("select unidades, subsegmento from public.cuentas where id = %s", (r["cuenta_id"],)).fetchone()
    assert float(unidades) == 25 and sub == GRANDES  # ya venían del prospecto: no se sobreescriben


# ---------------------------------------------------------------- D-15 en la base
def test_d15_prospecto_nuevo_hombres_camion(esc):
    """D-15/D-54: la interacción se registra, pero nunca abre expediente y dice por qué."""
    cn, u, _ = esc
    pid = crear_prospecto(cn, "PRUEBA_HC", CIUDAD1, subsegmento=HOMBRES)
    r = registrar(cn, u["edn"], prospecto_id=str(pid), subsegmento=HOMBRES, **PASA)
    assert r["expediente_id"] is None and r["primer_contacto"] is False
    assert "no abre expediente" in r["motivo_expediente"]
    assert uno(cn, "select count(*) from public.expedientes e join public.cuentas k on k.id = e.cuenta_id "
                   "join public.prospectos p on p.id = k.prospecto_id where p.empresa = 'PRUEBA_HC'") == 0


def test_d15_prospecto_pequenos(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros_peq"], subsegmento=PEQUENOS, **PASA)
    assert r["expediente_id"] is None and "no abre expediente" in r["motivo_expediente"]
    assert uno(cn, "select count(*) from public.expedientes where cuenta_id = %s", (r["cuenta_id"],)) == 0


def test_d15_sin_pasar_si_registra(esc):
    """Sin siguiente paso, la interacción con un Pequeño se registra y no abre expediente."""
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros_peq"], subsegmento=PEQUENOS)
    assert r["expediente_id"] is None


def test_d15_cliente_hombres_camion_no_abre(esc):
    """T-19 (C-02): D-54 es literal: abre_expediente también aplica a clientes del CRM."""
    cn, u, _ = esc
    r = registrar(cn, u["edn"], id_crm="PRUEBA_CHC", subsegmento=HOMBRES, **PASA)
    assert r["expediente_id"] is None and "no abre expediente" in r["motivo_expediente"]
    assert uno(cn, "select count(*) from public.expedientes where cuenta_id = %s", (r["cuenta_id"],)) == 0


@pytest.mark.parametrize("sub", [PEQUENOS, HOMBRES, None])
def test_d15_trigger_insert_directo(esc, sub):
    cn, u, _ = esc
    k = crear_cuenta(cn, "PRUEBA_K_D15", Z1, subsegmento=sub)
    falla_su(cn, "insert into public.expedientes (cuenta_id, etapa, estado) values (%s, 'por_tomar', 'activo')", (k,),
             exc=RAISE, match="No cuenta para la meta")


def test_d15_trigger_reactivar(esc):
    """Un expediente perdido de un Pequeño nuevo no se puede reactivar (trigger en update de estado)."""
    cn, u, _ = esc
    k = crear_cuenta(cn, "PRUEBA_K_D15b", Z1, subsegmento=PEQUENOS)
    x = uno(cn, "insert into public.expedientes (cuenta_id, etapa, estado) values (%s, 'por_tomar', 'perdido') returning id", (k,))
    falla_su(cn, "update public.expedientes set estado = 'activo' where id = %s", (x,), exc=RAISE, match="No cuenta para la meta")


# ---------------------------------------------------------------- reabrir, faltantes, permisos
def test_reabrir_desde_perdido(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], **PASA)
    with como(cn, u["puente"]):
        cn.execute("select public.cambiar_estado_expediente(%s, 'perdido', 'PRUEBA sin interés')", (r["expediente_id"],))
    assert uno(cn, "select estado::text from public.expedientes where id = %s", (r["expediente_id"],)) == "perdido"
    r2 = registrar(cn, u["edn"], prospecto_id=d["pros"], **PASA)
    assert r2["expediente_id"] == r["expediente_id"] and r2["primer_contacto"] is True
    fila = cn.execute("select etapa::text, estado::text, motivo_estado, responsable_id from public.expedientes where id = %s",
                      (r["expediente_id"],)).fetchone()
    assert fila == ("por_tomar", "activo", None, None)
    ev = todos(cn, "select evento, de, a from public.expediente_eventos where expediente_id = %s order by id",
               (r["expediente_id"],))
    assert ev[-1] == ("reabierto", "perdido", "por_tomar")


@pytest.mark.parametrize("quita,texto", [
    ("contacto_nombre", "el nombre del contacto"), ("contacto_puesto", "el puesto del contacto"),
])
def test_faltan_datos_no_abre_y_explica(esc, quita, texto):
    """D-54: sin nombre o puesto la interacción se registra, no abre expediente y dice qué falta."""
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], **PASA, **{quita: ""})
    assert r["expediente_id"] is None and texto in r["faltan_expediente"]
    assert uno(cn, "select count(*) from public.expedientes where cuenta_id = %s", (r["cuenta_id"],)) == 0


def test_medio_de_contacto_no_es_obligatorio(esc):
    """D-54 pide nombre y puesto; el celular o correo es opcional."""
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], contacto_medio="", **PASA)
    assert r["expediente_id"] is not None


def test_faltan_unidades_y_subsegmento(esc):
    cn, u, _ = esc
    pid = crear_prospecto(cn, "PRUEBA_SIN_DATOS", CIUDAD1, subsegmento=None, unidades=None)
    r = registrar(cn, u["edn"], prospecto_id=str(pid), unidades=None, subsegmento=None, **PASA)
    assert r["expediente_id"] is None
    assert {"las unidades", "el subsegmento"} <= set(r["faltan_expediente"])


def test_sin_siguiente_paso_no_abre(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"])
    assert r["expediente_id"] is None and r["faltan_expediente"] == ["el siguiente paso"]


@pytest.mark.parametrize("resultado", ["sin_contacto", "no_le_interesa", "otro"])
def test_solo_tres_resultados(esc, resultado):
    """D-52: Interesado, Pide propuesta, Sin interés por ahora."""
    cn, u, d = esc
    sql, params = registrar_sql(prospecto_id=d["pros"], resultado=resultado)
    falla(cn, u["edn"], sql, params, exc=RAISE, match="Elige cómo te fue")


def test_siguiente_paso_fuera_de_catalogo(esc):
    cn, u, d = esc
    sql, params = registrar_sql(prospecto_id=d["pros"], siguiente_paso="PRUEBA llamar", siguiente_fecha="2099-01-01")
    falla(cn, u["edn"], sql, params, exc=RAISE, match="catálogo")


def test_fecha_futura_rechazada(esc):
    cn, u, d = esc
    falla(cn, u["edn"], "select public.registrar_interaccion(%s::jsonb || jsonb_build_object('fecha', public.hoy_negocio() + 1))",
          (json.dumps({**BASE, "prospecto_id": d["pros"]}),), exc=RAISE, match="futura")


@pytest.mark.parametrize("rol", ["coord_ca", "direccion", "comercial", "negociacion"])
def test_roles_que_no_registran(esc, rol):
    cn, u, d = esc
    sql, params = registrar_sql(prospecto_id=d["pros"])
    falla(cn, u[rol], sql, params, exc=RAISE, match="No tienes permiso")


@pytest.mark.parametrize("rol", ["edn", "puente", "admin"])
def test_roles_que_si_registran(esc, rol):
    cn, u, d = esc
    r = registrar(cn, u[rol], prospecto_id=d["pros"])
    assert uno(cn, "select usuario_id from public.interacciones where id = %s", (r["interaccion_id"],)) == u[rol]


# ---------------------------------------------------------------- corregir primer contacto (E5 §6)
def test_corregir_mientras_por_tomar(esc):
    cn, u, d = esc
    r = registrar(cn, u["edn"], prospecto_id=d["pros"], **PASA)
    with como(cn, u["edn"]):
        cn.execute("select public.corregir_interaccion(%s, %s::jsonb)",
                   (r["interaccion_id"], json.dumps({"contacto_puesto": "PRUEBA Director", "unidades": 45})))
    assert uno(cn, "select contacto_puesto from public.interacciones where id = %s", (r["interaccion_id"],)) == "PRUEBA Director"
    assert float(uno(cn, "select unidades from public.cuentas where id = %s", (r["cuenta_id"],))) == 45
    # Otro EDN no la corrige.
    falla(cn, u["edn2"], "select public.corregir_interaccion(%s, '{\"nota\": \"x\"}'::jsonb)", (r["interaccion_id"],),
          exc=RAISE, match="Solo quien registró")
    # Tomado por Héctor Real: ya no se corrige.
    with como(cn, u["puente"]):
        cn.execute("select public.tomar_expediente(%s)", (r["expediente_id"],))
    falla(cn, u["edn"], "select public.corregir_interaccion(%s, '{\"nota\": \"x\"}'::jsonb)", (r["interaccion_id"],),
          exc=RAISE, match="ya tomó")


def test_contexto_precarga_ultimo_contacto(esc):
    cn, u, d = esc
    registrar(cn, u["edn"], prospecto_id=d["pros"])
    ctx = rpc_json(cn, u["edn"], "select public.contexto_interaccion(null, %s)", (d["pros"],))
    assert ctx["ultimo"]["contacto_nombre"] == BASE["contacto_nombre"]
    assert ctx["es_cliente"] is False



# ---------------------------------------------------------------- buscador y contexto: solo roles que registran
@pytest.mark.parametrize("llamada", [
    "select public.buscar_empresas('PRUEBA')",
    "select public.contexto_interaccion('PRUEBA_C1', null)",
])
def test_usuario_inactivo_no_busca_ni_precarga(esc, llamada):
    """Un usuario desactivado (rol_actual() nulo) no debe poder usar el buscador ni la precarga."""
    cn, _, _ = esc
    inactivo = crear_usuario(cn, "edn", zona=Z1, nombre="PRUEBA_edn_inactivo", activo=False)
    falla(cn, inactivo, llamada, exc=RAISE)


@pytest.mark.parametrize("rol", ["coord_ca", "direccion"])
def test_buscar_empresas_roles_sin_permiso(esc, rol):
    cn, u, _ = esc
    falla(cn, u[rol], "select public.buscar_empresas('PRUEBA')", exc=RAISE, match="No tienes permiso")


def test_buscar_empresas_sin_datos_sensibles(esc):
    cn, u, _ = esc
    res = rpc_json(cn, u["edn"], "select public.buscar_empresas('PRUEBA_')")
    assert res and not {"saldo_total", "saldo_vencido", "saldo_vigente", "margen_pct"} & {k for x in res for k in x}
