"""C01-E4 — Clientes, ficha y solicitudes de corrección (D-19, D-25)."""
from __future__ import annotations

import psycopg.errors
import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    CIUDAD1, CIUDAD2, INSUF, LLAVES_SENSIBLES, RAISE, ROLES, ROLES_MARGEN, SUC1, SUC2, Z1, Z2,
    como, como_filas, como_todos, como_uno, crear_cliente, crear_usuario, crear_contacto, crear_prospecto, crear_venta,
    crear_zonas, falla, falla_su, llaves_recursivas, recalcular, rpc_json, uno, usuarios_por_rol,
)

SALDOS = {"saldo_total", "saldo_vencido", "saldo_vigente"}


@pytest.fixture()
def esc(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    crear_cliente(cn, "PRUEBA_C1", "PRUEBA_CTA1", SUC1, saldo_vencido=2500)
    crear_cliente(cn, "PRUEBA_C2", "PRUEBA_CTA2", SUC2, saldo_vencido=0)
    crear_contacto(cn, "PRUEBA_CTA1", "PRUEBA Juan Uno", "PRUEBA_F1")
    crear_contacto(cn, "PRUEBA_CTA1", "CONTACTO", "PRUEBA_F1G")
    cn.execute("update public.contactos_crm set nombre_generico = true where cont_folio = 'PRUEBA_F1G'")
    crear_prospecto(cn, "PRUEBA_PROS1", CIUDAD1)
    crear_prospecto(cn, "PRUEBA_PROS2", CIUDAD2)
    crear_venta(cn, "PRUEBA_CTA1", -40, unidades=12, venta=24000, utilidad=3600, sucursal=SUC1)
    crear_venta(cn, "PRUEBA_CTA2", -40, unidades=8, venta=16000, utilidad=2400, sucursal=SUC2)
    recalcular(cn)
    return cn, u


# ---------------------------------------------------------------- búsqueda
def _zonas_en(res):
    return {f["zona"] for f in res["filas"]}


def test_buscar_clientes_edn_solo_su_zona(esc):
    cn, u = esc
    res = rpc_json(cn, u["edn"], "select public.buscar_clientes('PRUEBA')")
    nombres = {f["nombre"] for f in res["filas"]}
    assert "PRUEBA_C1 EMPRESA" in nombres and "PRUEBA_PROS1" in nombres
    assert "PRUEBA_C2 EMPRESA" not in nombres and "PRUEBA_PROS2" not in nombres
    assert _zonas_en(res) == {Z1}


def test_buscar_clientes_edn_ignora_filtro_de_otra_zona(esc):
    cn, u = esc
    res = rpc_json(cn, u["edn"], "select public.buscar_clientes('PRUEBA', null, null, %s)", (Z2,))
    assert _zonas_en(res) <= {Z1}
    assert not any(f["nombre"].startswith("PRUEBA_C2") for f in res["filas"])


@pytest.mark.parametrize("rol", [r for r in ROLES if r != "edn"])
def test_buscar_clientes_otros_roles_ven_todo(esc, rol):
    cn, u = esc
    res = rpc_json(cn, u[rol], "select public.buscar_clientes('PRUEBA')")
    assert {Z1, Z2} <= _zonas_en(res)


@pytest.mark.parametrize("rol", ROLES)
def test_buscar_clientes_sin_saldo_ni_margen(esc, rol):
    """La lista nunca trae saldo ni margen (solo la bandera con_saldo_vencido)."""
    cn, u = esc
    res = rpc_json(cn, u[rol], "select public.buscar_clientes('PRUEBA')")
    assert res["filas"], "sin resultados"
    assert not llaves_recursivas(res) & LLAVES_SENSIBLES
    fila = next(f for f in res["filas"] if f["nombre"] == "PRUEBA_C1 EMPRESA")
    assert fila["con_saldo_vencido"] is True


def test_buscar_por_contacto_y_numero_crm(esc):
    cn, u = esc
    res = rpc_json(cn, u["direccion"], "select public.buscar_clientes('PRUEBA Juan')")
    assert [f["id_crm"] for f in res["filas"]] == ["PRUEBA_C1"]
    res = rpc_json(cn, u["direccion"], "select public.buscar_clientes('PRUEBA_C2')")
    assert "PRUEBA_C2" in {f["id_crm"] for f in res["filas"]}


def test_buscar_edn_sin_zona(tx):
    crear_zonas(tx)
    edn = crear_usuario(tx, "edn", zona=None, nombre="PRUEBA_edn_sin_zona")
    res = rpc_json(tx, edn, "select public.buscar_clientes('PRUEBA')")
    assert res["filas"] == [] and res.get("zona_sin_asignar") is True


# ---------------------------------------------------------------- ficha
def test_ficha_edn_sin_llaves_de_saldo_ni_margen(esc):
    cn, u = esc
    f = rpc_json(cn, u["edn"], "select public.ficha_cliente('PRUEBA_C1')")
    assert f["id_crm"] == "PRUEBA_C1"
    assert not SALDOS & set(f), "El EDN recibe llaves de saldo"
    assert "margen_pct" not in (f.get("compra_12m") or {}), "El EDN recibe margen_pct"
    assert not llaves_recursivas(f) & LLAVES_SENSIBLES
    assert f["con_saldo_vencido"] is True


@pytest.mark.parametrize("rol", ["negociacion", "coord_ca"])
def test_ficha_roles_sin_margen(esc, rol):
    cn, u = esc
    f = rpc_json(cn, u[rol], "select public.ficha_cliente('PRUEBA_C1')")
    assert not llaves_recursivas(f) & LLAVES_SENSIBLES


@pytest.mark.parametrize("rol", ROLES_MARGEN)
def test_ficha_roles_con_margen(esc, rol):
    cn, u = esc
    f = rpc_json(cn, u[rol], "select public.ficha_cliente('PRUEBA_C1')")
    assert SALDOS <= set(f)
    assert float(f["saldo_vencido"]) == 2500
    assert "margen_pct" in f["compra_12m"]
    assert float(f["compra_12m"]["margen_pct"]) == 15.0


def test_ficha_compra_12m(esc):
    cn, u = esc
    f = rpc_json(cn, u["direccion"], "select public.ficha_cliente('PRUEBA_C1')")
    assert float(f["compra_12m"]["piezas"]) == 12
    assert float(f["compra_12m"]["venta"]) == 24000


def test_ficha_contacto_generico_sin_nombre(esc):
    cn, u = esc
    f = rpc_json(cn, u["edn"], "select public.ficha_cliente('PRUEBA_C1')")
    nombres = [c["nombre"] for c in f["contactos"]]
    assert "PRUEBA Juan Uno" in nombres
    assert "CONTACTO" not in nombres and None in nombres


def test_ficha_edn_otra_zona_denegada(esc):
    cn, u = esc
    falla(cn, u["edn"], "select public.ficha_cliente('PRUEBA_C2')", exc=RAISE, match="No tienes acceso")
    pid = uno(cn, "select id from public.prospectos where empresa = 'PRUEBA_PROS2'")
    falla(cn, u["edn"], "select public.ficha_cliente(null, %s)", (pid,), exc=RAISE, match="No tienes acceso")


def test_ficha_prospecto_edn_su_zona(esc):
    cn, u = esc
    pid = uno(cn, "select id from public.prospectos where empresa = 'PRUEBA_PROS1'")
    f = rpc_json(cn, u["edn"], "select public.ficha_cliente(null, %s)", (pid,))
    assert f["tipo"] == "prospecto" and f["nombre"] == "PRUEBA_PROS1"
    assert not SALDOS & set(f)


# ---------------------------------------------------------------- solicitudes de corrección (D-19 → D-73)
# C03-E8 retiró el flujo: ya nadie crea ni atiende solicitudes; la tabla queda como historia, de solo lectura para
# admin. La edición y su bitácora (cambios_crm) se retiraron en C05-E2 (test_c05_e2.py).
INSERTAR_SOL = ("insert into public.solicitudes_correccion (id_crm, campo, valor_actual, valor_propuesto, comentario) "
                "values ('PRUEBA_C1', 'rfc', 'PRU0001', %s, 'PRUEBA comentario') returning id")


@pytest.fixture()
def solicitudes(esc):
    """Solicitudes históricas (insertadas como superusuario, una por rol)."""
    cn, u = esc
    ids = {}
    for r in ROLES:
        ids[r] = uno(cn, "insert into public.solicitudes_correccion (id_crm, campo, valor_actual, valor_propuesto, comentario, "
                         " solicitante_id) values ('PRUEBA_C1', 'rfc', 'PRU0001', %s, 'PRUEBA comentario', %s) returning id",
                     (f"PRUEBA_RFC_{r}", u[r]))
    return cn, u, ids


@pytest.mark.parametrize("rol", ROLES)
def test_nadie_crea_solicitudes_nuevas(esc, rol):
    cn, u = esc
    falla(cn, u[rol], INSERTAR_SOL, (f"PRUEBA_RFC_{rol}",), exc=INSUF)


def test_campo_fuera_de_lista_cerrada(esc):
    cn, u = esc
    falla_su(cn, "insert into public.solicitudes_correccion (id_crm, campo, valor_propuesto, solicitante_id) "
                 "values ('PRUEBA_C1', 'saldo_vencido', 'X', %s)", (u["admin"],), exc=psycopg.errors.CheckViolation)


@pytest.mark.parametrize("rol", ROLES)
def test_visibilidad_solicitudes(solicitudes, rol):
    """Historia de solo lectura para admin (antes cada quien veía las suyas)."""
    cn, u, ids = solicitudes
    vistas = {r[0] for r in como_todos(cn, u[rol], "select id from public.solicitudes_correccion where id = any(%s)",
                                       (list(ids.values()),))}
    assert vistas == (set(ids.values()) if rol == "admin" else set())


def test_atender_solicitud_retirada(tx):
    assert uno(tx, "select count(*) from pg_proc where proname = 'atender_solicitud'") == 0


@pytest.mark.parametrize("rol", ROLES)
def test_solicitudes_nadie_las_cambia(solicitudes, rol):
    cn, u, ids = solicitudes
    falla(cn, u[rol], "update public.solicitudes_correccion set estado = 'corregido' where id = %s", (ids[rol],), exc=INSUF)
    assert uno(cn, "select estado::text from public.solicitudes_correccion where id = %s", (ids[rol],)) == "pendiente"


@pytest.mark.parametrize("rol", ROLES)
def test_solicitudes_sin_delete(solicitudes, rol):
    cn, u, ids = solicitudes
    falla(cn, u[rol], "delete from public.solicitudes_correccion where id = %s", (ids[rol],), exc=INSUF)


def test_d33_interaccion_con_cliente_de_otra_zona_no_abre_su_ficha(esc):
    """D-33: el EDN de Z1 puede registrar con un cliente de Z2, pero eso no le da acceso a sus datos."""
    import json
    cn, u = esc
    crear_contacto(cn, "PRUEBA_CTA2", "PRUEBA Contacto Z2", "PRUEBA_FZ2")
    p = {"id_crm": "PRUEBA_C2", "tipo": "llamada", "resultado": "sin_interes_por_ahora", "nota": "PRUEBA"}
    r = rpc_json(cn, u["edn"], "select public.registrar_interaccion(%s::jsonb)", (json.dumps(p),))
    assert r["cuenta_id"]
    falla(cn, u["edn"], "select public.ficha_cliente('PRUEBA_C2')", exc=RAISE, match="No tienes acceso")
    assert como_filas(cn, u["edn"], "select 1 from public.cuentas where id_crm = 'PRUEBA_C2'") == 0
    assert como_filas(cn, u["edn"], "select 1 from public.contactos_crm where cuenta = 'PRUEBA_CTA2'") == 0
    ctx = rpc_json(cn, u["edn"], "select public.contexto_interaccion('PRUEBA_C2', null)")
    assert ctx["otra_zona"] is True and ctx["zona"] == Z2
    assert ctx["ultimo"] is None and "id" not in (ctx["expediente"] or {})


def test_d33_interaccion_con_prospecto_de_otra_zona_no_abre_su_ficha(esc):
    """D-33: el EDN de Z1 registra con un prospecto de Z2; queda en Z2 y A no lo ve. (El alta se quitó en D-87.)"""
    import json
    cn, u = esc
    pid = uno(cn, "insert into public.prospectos (empresa, ciudad, subsegmento_estimado, origen, tipo, zona) "
                  "values ('PRUEBA_Otra Z2', %s, 'GRANDES TRANSPORTISTAS', 'evergreen', 'Prospecto', %s) returning id", (CIUDAD2, Z2))
    p = {"prospecto_id": str(pid), "tipo": "llamada", "resultado": "sin_interes_por_ahora", "nota": "PRUEBA"}
    r = rpc_json(cn, u["edn"], "select public.registrar_interaccion(%s::jsonb)", (json.dumps(p),))
    assert uno(cn, "select zona from public.cuentas where id = %s", (r["cuenta_id"],)) == Z2
    falla(cn, u["edn"], "select public.ficha_cliente(null, %s)", (pid,), exc=RAISE, match="No tienes acceso")
    assert como_filas(cn, u["edn"], "select 1 from public.prospectos where id = %s", (pid,)) == 0
