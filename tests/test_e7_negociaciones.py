"""C01-E7 — Negociaciones (D-08): permisos por rol y último movimiento."""
from __future__ import annotations

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    INSUF, RAISE, ROLES, como, como_filas, como_todos, como_uno, crear_usuario, crear_zonas, falla, uno,
    usuarios_por_rol,
)

INSERTAR = ("insert into public.negociaciones (cliente_texto, volumen_llantas, responsable_id, contacto, guia, estatus, notas) "
            "values (%s, %s, %s, 'PRUEBA contacto', 'PRUEBA-GUIA', 'en_negociacion', 'PRUEBA notas') returning id")


@pytest.fixture()
def esc(tx):
    cn = tx
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    u["negociacion2"] = crear_usuario(cn, "negociacion", nombre="PRUEBA_negociacion2")
    n1 = como_uno(cn, u["negociacion"], INSERTAR, ("PRUEBA_NEG_1", 40, u["negociacion"]))
    n2 = como_uno(cn, u["negociacion2"], INSERTAR, ("PRUEBA_NEG_2", 60, u["negociacion2"]))
    return cn, u, {"n1": n1, "n2": n2}


def test_negociacion_inserta_la_suya(esc):
    cn, u, ids = esc
    fila = cn.execute("select creado_por, responsable_id, estatus::text from public.negociaciones where id = %s",
                      (ids["n1"],)).fetchone()
    assert fila == (u["negociacion"], u["negociacion"], "en_negociacion")


def test_negociacion_no_inserta_a_nombre_de_otro(esc):
    cn, u, _ = esc
    falla(cn, u["negociacion"], INSERTAR, ("PRUEBA_NEG_X", 1, u["negociacion2"]), exc=INSUF)


def test_creado_por_no_se_falsifica(esc):
    """El trigger fija creado_por = auth.uid() aunque se mande otro."""
    cn, u, _ = esc
    nid = como_uno(cn, u["puente"], "insert into public.negociaciones (cliente_texto, responsable_id, creado_por) "
                                    "values ('PRUEBA_NEG_F', %s, %s) returning id", (u["puente"], u["admin"]))
    assert uno(cn, "select creado_por from public.negociaciones where id = %s", (nid,)) == u["puente"]


def test_negociacion_no_edita_la_de_otro(esc):
    cn, u, ids = esc
    n = como_filas(cn, u["negociacion2"], "update public.negociaciones set estatus = 'perdida', notas = 'PRUEBA hack' "
                                          "where id = %s", (ids["n1"],))
    assert n == 0
    assert uno(cn, "select estatus::text from public.negociaciones where id = %s", (ids["n1"],)) == "en_negociacion"


def test_negociacion_no_se_reasigna_a_otro(esc):
    """Una negociacion no puede pasarle su operación a otro responsable (with check)."""
    cn, u, ids = esc
    falla(cn, u["negociacion"], "update public.negociaciones set responsable_id = %s where id = %s",
          (u["negociacion2"], ids["n1"]), exc=INSUF)


def test_negociacion_edita_la_suya(esc):
    cn, u, ids = esc
    assert como_filas(cn, u["negociacion"], "update public.negociaciones set estatus = 'cotizacion_enviada' where id = %s",
                      (ids["n1"],)) == 1


@pytest.mark.parametrize("rol", ["puente", "comercial", "admin"])
def test_puente_comercial_admin_editan_todo(esc, rol):
    cn, u, ids = esc
    assert como_filas(cn, u[rol], "update public.negociaciones set notas = 'PRUEBA editada' where id = any(%s)",
                      ([ids["n1"], ids["n2"]],)) == 2


@pytest.mark.parametrize("rol", ["puente", "comercial", "admin"])
def test_puente_comercial_admin_insertan(esc, rol):
    cn, u, _ = esc
    nid = como_uno(cn, u[rol], INSERTAR, ("PRUEBA_NEG_R", 5, u["negociacion"]))
    assert nid is not None


def test_direccion_solo_lee(esc):
    cn, u, ids = esc
    vistas = {r[0] for r in como_todos(cn, u["direccion"], "select id from public.negociaciones where id = any(%s)",
                                       ([ids["n1"], ids["n2"]],))}
    assert vistas == {ids["n1"], ids["n2"]}
    falla(cn, u["direccion"], INSERTAR, ("PRUEBA_NEG_D", 1, u["negociacion"]), exc=INSUF)
    assert como_filas(cn, u["direccion"], "update public.negociaciones set notas = 'x' where id = %s", (ids["n1"],)) == 0


@pytest.mark.parametrize("rol", ["edn", "coord_ca"])
def test_roles_sin_negociaciones(esc, rol):
    cn, u, ids = esc
    assert como_uno(cn, u[rol], "select count(*) from public.negociaciones where id = any(%s)", ([ids["n1"], ids["n2"]],)) == 0
    falla(cn, u[rol], INSERTAR, ("PRUEBA_NEG_E", 1, u["negociacion"]), exc=INSUF)


@pytest.mark.parametrize("rol", ROLES)
def test_no_hay_delete(esc, rol):
    cn, u, ids = esc
    falla(cn, u[rol], "delete from public.negociaciones where id = %s", (ids["n1"],), exc=INSUF)


def test_responsable_debe_ser_puente_o_negociacion(esc):
    cn, u, _ = esc
    falla(cn, u["admin"], INSERTAR, ("PRUEBA_NEG_RESP", 1, u["edn"]), exc=RAISE, match="responsable")


def _envejecer(cn, nid, dias: int):
    """Mueve ultimo_movimiento al pasado (el trigger lo controla: se desactiva solo en esta transacción)."""
    cn.execute("alter table public.negociaciones disable trigger negociaciones_movimiento")
    cn.execute("update public.negociaciones set ultimo_movimiento = now() - make_interval(days => %s) where id = %s",
               (dias, nid))
    cn.execute("alter table public.negociaciones enable trigger negociaciones_movimiento")


def test_ultimo_movimiento_cambia_al_editar_estatus(esc):
    cn, u, ids = esc
    _envejecer(cn, ids["n1"], 6)
    with como(cn, u["negociacion"]):
        cn.execute("update public.negociaciones set estatus = 'ganada' where id = %s", (ids["n1"],))
    assert uno(cn, "select ultimo_movimiento = now() from public.negociaciones where id = %s", (ids["n1"],)) is True


def test_ultimo_movimiento_cambia_al_editar_notas(esc):
    cn, u, ids = esc
    _envejecer(cn, ids["n1"], 6)
    with como(cn, u["puente"]):
        cn.execute("update public.negociaciones set notas = 'PRUEBA nuevas notas' where id = %s", (ids["n1"],))
    assert uno(cn, "select ultimo_movimiento = now() from public.negociaciones where id = %s", (ids["n1"],)) is True


def test_ultimo_movimiento_no_cambia_sin_cambios_relevantes(esc):
    cn, u, ids = esc
    _envejecer(cn, ids["n1"], 6)
    with como(cn, u["puente"]):
        cn.execute("update public.negociaciones set cliente_texto = cliente_texto where id = %s", (ids["n1"],))
    assert uno(cn, "select current_date - ultimo_movimiento::date from public.negociaciones where id = %s",
               (ids["n1"],)) >= 6


def test_creado_por_no_cambia_en_update(esc):
    cn, u, ids = esc
    with como(cn, u["admin"]):
        cn.execute("update public.negociaciones set creado_por = %s where id = %s", (u["admin"], ids["n1"]))
    assert uno(cn, "select creado_por from public.negociaciones where id = %s", (ids["n1"],)) == u["negociacion"]
