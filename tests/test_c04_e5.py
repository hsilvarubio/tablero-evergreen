"""C04-E5 — "EDN inactivo" (0029, D-81). Transacción revertida."""
from __future__ import annotations

from utilerias_sql import db  # noqa: F401
from utilerias_sql import como_uno, crear_usuario, crear_zonas, uno, usuarios_por_rol

LISTA = "select public.abreviaciones_inactivas()"


def test_inactivas_por_configuracion_y_por_baja(tx):
    crear_zonas(tx)
    u = usuarios_por_rol(tx)
    tx.execute("update public.configuracion set valor = ' prueba_x , PRUEBA_Y,' where clave = 'abreviaciones_inactivas'")
    baja, activo = crear_usuario(tx, "edn", nombre="PRUEBA_SQL baja"), crear_usuario(tx, "edn", nombre="PRUEBA_SQL activo")
    tx.execute("insert into public.edn_abreviacion (abreviacion, perfil_id) values ('PRUEBA_BAJA', %s), ('PRUEBA_Y', %s), ('PRUEBA_OK', %s)",
               (baja, activo, activo))
    tx.execute("update public.perfiles set activo = false where id = %s", (baja,))
    r = como_uno(tx, u["direccion"], LISTA)
    assert "PRUEBA_X" in r and "PRUEBA_BAJA" in r
    assert "PRUEBA_Y" not in r and "PRUEBA_OK" not in r          # ligadas a un EDN activo


def test_usuario_dado_de_baja_no_lee_la_lista(tx):
    uid = crear_usuario(tx, "edn", nombre="PRUEBA_SQL baja")
    tx.execute("update public.perfiles set activo = false where id = %s", (uid,))
    assert como_uno(tx, uid, LISTA) == []


def test_permisos(tx):
    f = "public.abreviaciones_inactivas()"
    assert uno(tx, "select has_function_privilege('anon', %s, 'execute')", (f,)) is False
    assert uno(tx, "select has_function_privilege('authenticated', %s, 'execute')", (f,)) is True


def test_motivo_en_cuentas_nuevas(tx):
    """Con datos reales de dev: toda cuenta de una Abreviacion inactiva lo dice, y el resto no."""
    filas = tx.execute("select to_jsonb(x) from public._cuentas_nuevas_mes(2026, 12) x").fetchall()
    ina = set(uno(tx, LISTA))
    for (x,) in filas:
        m = x.get("motivo_edn") or ""
        assert m.startswith("EDN inactivo") == (bool(m) and x.get("abreviacion") in ina)
