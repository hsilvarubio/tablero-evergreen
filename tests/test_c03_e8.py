"""C03-E8 — Edición de clientes y cambios por impactar en CRM (D-73, D-74, D-75, D-80).

Todo lo sintético vive dentro de `tx` (siempre se revierte) y lleva prefijo PRUEBA_SQL_. Los permisos se prueban
en la base (RPC y RLS), no en la pantalla.

Escenario (zonas PRUEBA_SQL_Z1/Z2):
  C1  Z1, sin Abreviacion            → el EDN de Z1 lo edita (su zona sin asignar)
  C2  Z2, Abreviacion del EDN de Z1  → el EDN de Z1 lo ve y lo edita (asignado por Abreviacion)
  C3  Z2, sin Abreviacion            → el EDN de Z1 no lo edita (otra zona)
  C4  Z1, Abreviacion de otro EDN    → el EDN de Z1 no lo edita (ya asignado a otro EDN)

Nota de tiempo: dentro de una transacción now() es fijo, así que "el archivo llegó después de la edición" se simula
con clientes.cargado_en = now() + 1 minuto, y "antes" con now() - 1 hora (como postgres; el disparador solo la pone
cuando escribe service_role).

C05-E2 (D-87): el CRM beta es de solo lectura y estas funciones ya no se pueden llamar desde la app (lo prueba
test_c05_e2.py). Quedan guardadas para la integración, así que aquí se siguen probando: `esc` devuelve el permiso
DENTRO de la transacción, que siempre se revierte.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import psycopg.errors
import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import (
    GRANDES, INSUF, LLAVES_SENSIBLES, MEDIANOS, RAISE, ROLES, SUC1, SUC2, Z1, Z2, como, como_todos, como_uno,
    crear_cliente, crear_contacto, crear_usuario, crear_venta, crear_zonas, falla, falla_su, llaves_recursivas,
    rpc_json, todos, uno, usuarios_por_rol,
)

RAIZ = Path(__file__).resolve().parents[1]
MIGRACION = RAIZ / "supabase" / "migraciones" / "0022_c03_edicion_clientes.sql"

C1, C2, C3, C4 = "PRUEBA_SQL_E8_C1", "PRUEBA_SQL_E8_C2", "PRUEBA_SQL_E8_C3", "PRUEBA_SQL_E8_C4"
CTA = {C1: "PRUEBA_SQL_E8_CTA1", C2: "PRUEBA_SQL_E8_CTA2", C3: "PRUEBA_SQL_E8_CTA3", C4: "PRUEBA_SQL_E8_CTA4"}
ABR_EDN, ABR_EDN3 = "PRUEBA_SQL_ABR_EDN", "PRUEBA_SQL_ABR_EDN3"
K1 = "crm:PRUEBA_SF_E8F1:E8F1"  # contacto del CRM de C1
K2 = "crm:PRUEBA_SF_E8F2:E8F2"  # de C2
K3 = "crm:PRUEBA_SF_E8F3:E8F3"  # de C3

GRUPO_A = ["parque_vehicular", "camiones", "direccion", "cp", "poblacion"]
CAMPOS = GRUPO_A + ["contacto", "abreviacion", "sucursal", "segmento", "subsegmento"]
NADIE = ["cliente", "nombre", "rfc", "cuenta", "id_crm", "saldo_vencido"]

# D-74 sobre C1 (zona del EDN, sin asignar): rol → campos que sí edita.
PERMISOS = {
    "admin": set(CAMPOS),
    "comercial": set(CAMPOS),
    "puente": set(GRUPO_A) | {"contacto", "abreviacion", "sucursal"},
    "edn": set(GRUPO_A) | {"contacto"},
    "negociacion": {"contacto"},
    "direccion": set(),
    "coord_ca": set(),
}
VALOR_VALIDO = {
    "parque_vehicular": "55", "camiones": "60", "direccion": "PRUEBA CALLE NUEVA 10", "cp": "83010",
    "poblacion": "PRUEBA_POBLACION NUEVA", "abreviacion": ABR_EDN3, "sucursal": SUC2, "segmento": "MAYOREO",
    "subsegmento": MEDIANOS,
}


REVOCADAS = ["editar_cliente(text, jsonb, text)", "guardar_contacto(text, text, jsonb, text)", "baja_contacto(text, text, text)",
             "marcar_cambios_enviados(uuid[])", "conciliar_cambios_crm(boolean)", "catalogos_edicion()", "puede_editar(text, text)"]


# ---------------------------------------------------------------- utilerías locales
def _editar(cn, uid, id_crm, campos: dict, comentario=None):
    return rpc_json(cn, uid, "select public.editar_cliente(%s, %s::jsonb, %s)", (id_crm, json.dumps(campos), comentario))


def _contacto(cn, uid, id_crm, contacto_id, datos: dict, comentario=None):
    return rpc_json(cn, uid, "select public.guardar_contacto(%s, %s, %s::jsonb, %s)",
                    (id_crm, contacto_id, json.dumps(datos), comentario))


def _baja(cn, uid, id_crm, contacto_id, comentario=None):
    return rpc_json(cn, uid, "select public.baja_contacto(%s, %s, %s)", (id_crm, contacto_id, comentario))


def _ficha(cn, uid, id_crm):
    return rpc_json(cn, uid, "select public.ficha_cliente_v2(%s, null)", (id_crm,))


def _cambios(cn, id_crm, **filtro):
    extra = "".join(f" and {k} = %s" for k in filtro)
    filas = cn.execute("select id, campo, valor_crm, valor_anterior, valor_nuevo, estado, creado_por, entidad, contacto_id, "
                       " comentario, valor_archivo, reaplicado_en, impactado_en, aplicado "
                       f"from public.cambios_crm where id_crm = %s{extra} order by creado_en, campo",
                       (id_crm, *filtro.values())).fetchall()
    cols = ["id", "campo", "valor_crm", "valor_anterior", "valor_nuevo", "estado", "creado_por", "entidad", "contacto_id",
            "comentario", "valor_archivo", "reaplicado_en", "impactado_en", "aplicado"]
    return [dict(zip(cols, f)) for f in filas]


def _col(cn, id_crm, col):
    assert re.fullmatch(r"[a-z_]+", col)
    return uno(cn, f"select ({col})::text from public.clientes where id_crm = %s", (id_crm,))


def _archivo(cn, id_crm, despues: bool = True, **valores):
    """Simula que la carga del CRM escribió estos valores (después o antes de la edición)."""
    sets = ", ".join(f"{k} = %s" for k in valores)
    momento = "now() + interval '1 minute'" if despues else "now() - interval '1 hour'"
    cn.execute(f"update public.clientes set {sets}{', ' if sets else ''}cargado_en = {momento} where id_crm = %s",
               (*valores.values(), id_crm))


def _conciliar(cn, simular: bool = False):
    v = uno(cn, "select public.conciliar_cambios_crm(%s)", (simular,))
    return json.loads(v) if isinstance(v, str) else v


def _num(v):
    return None if v is None else float(v)


@pytest.fixture()
def esc(tx):
    cn = tx
    for f in REVOCADAS:  # solo en esta transacción (D-87)
        cn.execute(f"grant execute on function public.{f} to authenticated")
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    u["edn2"] = crear_usuario(cn, "edn", zona=Z2, nombre="PRUEBA_SQL_edn2")
    u["edn3"] = crear_usuario(cn, "edn", zona=Z1, nombre="PRUEBA_SQL_edn3")
    crear_cliente(cn, C1, CTA[C1], SUC1)
    crear_cliente(cn, C2, CTA[C2], SUC2)
    crear_cliente(cn, C3, CTA[C3], SUC2)
    crear_cliente(cn, C4, CTA[C4], SUC1)
    cn.execute("insert into public.edn_abreviacion (abreviacion, perfil_id) values (%s, %s), (%s, %s)",
               (ABR_EDN, u["edn"], ABR_EDN3, u["edn3"]))
    cn.execute("update public.clientes set abreviacion = %s where id_crm = %s", (ABR_EDN, C2))
    cn.execute("update public.clientes set abreviacion = %s where id_crm = %s", (ABR_EDN3, C4))
    cn.execute("update public.clientes set direccion = 'PRUEBA CALLE 1', cp = '83000' where id_crm like 'PRUEBA\\_SQL\\_E8\\_%%'")
    cn.execute("update public.clientes c set zona = s.zona from public.sucursales s "
               "where s.sucursal = c.sucursal and c.id_crm like 'PRUEBA\\_SQL\\_E8\\_%%'")
    crear_contacto(cn, CTA[C1], "PRUEBA Juan Uno", "E8F1")
    crear_contacto(cn, CTA[C2], "PRUEBA Beto Dos", "E8F2")
    crear_contacto(cn, CTA[C3], "PRUEBA Ana Tres", "E8F3")
    return cn, u


# ================================================================ esquema y retiro del flujo viejo
def test_tablas_nuevas_con_rls(tx):
    filas = todos(tx, "select relname, relrowsecurity from pg_class where relnamespace = 'public'::regnamespace "
                      "and relname in ('cambios_crm', 'contactos_beta', 'edn_abreviacion')")
    assert dict(filas) == {"cambios_crm": True, "contactos_beta": True, "edn_abreviacion": True}


def test_atender_solicitud_ya_no_existe(tx):
    assert uno(tx, "select count(*) from pg_proc where proname = 'atender_solicitud' "
                   "and pronamespace = 'public'::regnamespace") == 0


def test_solicitudes_correccion_solo_lectura_para_admin(esc):
    cn, u = esc
    cn.execute("insert into public.solicitudes_correccion (id_crm, campo, valor_propuesto, solicitante_id) "
               "values (%s, 'rfc', 'PRUEBA_RFC', %s)", (C1, u["edn"]))
    for rol in ROLES:
        n = como_uno(cn, u[rol], "select count(*) from public.solicitudes_correccion where id_crm = %s", (C1,))
        assert n == (1 if rol == "admin" else 0), rol
        falla(cn, u[rol], "insert into public.solicitudes_correccion (id_crm, campo, valor_propuesto) "
                          "values (%s, 'rfc', 'X')", (C1,), exc=INSUF)
    assert uno(cn, "select count(*) from pg_policies where tablename = 'solicitudes_correccion' and cmd <> 'SELECT'") == 0


def test_service_role_puede_limpiar_y_leer_tablas_nuevas(tx):
    """Las tablas viejas dan SELECT/INSERT/DELETE a service_role (scripts, carga y limpieza de pruebas e2e)."""
    sin = [t for t in ("cambios_crm", "contactos_beta", "edn_abreviacion")
           if not uno(tx, "select has_table_privilege('service_role', %s, 'SELECT,DELETE')", (f"public.{t}",))]
    assert sin == [], f"service_role sin SELECT/DELETE en: {sin}"


# ================================================================ D-74 · matriz de permisos
def _matriz(cn, uid, id_crm, campos):
    sql = "select " + ", ".join("public.puede_editar(%s, %s)" for _ in campos)
    params = [x for c in campos for x in (id_crm, c)]
    with como(cn, uid):
        fila = cn.execute(sql, params).fetchone()
    return dict(zip(campos, fila))


@pytest.mark.parametrize("rol", ROLES)
def test_matriz_d74_por_rol_y_campo(esc, rol):
    cn, u = esc
    m = _matriz(cn, u[rol], C1, CAMPOS + NADIE)
    esperado = {c: c in PERMISOS[rol] for c in CAMPOS + NADIE}
    assert m == esperado


@pytest.mark.parametrize("quien, cliente, puede", [
    ("edn", C1, True),    # su zona, sin asignar
    ("edn", C2, True),    # otra zona, asignado a él por Abreviacion
    ("edn", C3, False),   # otra zona, sin asignar
    ("edn", C4, False),   # su zona, asignado a otro EDN
    ("edn3", C4, True),
    ("edn3", C1, True),
    ("edn3", C2, False),
    ("edn2", C3, True),   # zona 2 sin asignar
    ("edn2", C2, False),  # zona 2 pero asignado al EDN de Z1
    ("edn2", C1, False),
])
def test_matriz_edn_por_cliente(esc, quien, cliente, puede):
    cn, u = esc
    m = _matriz(cn, u[quien], cliente, CAMPOS)
    assert m == {c: (puede if c in set(GRUPO_A) | {"contacto"} else False) for c in CAMPOS}, (quien, cliente)


@pytest.mark.parametrize("rol", ROLES)
def test_editar_cliente_respeta_d74(esc, rol):
    """Llamando al RPC directo (como la API): cada campo, permitido o no."""
    cn, u = esc
    for campo in CAMPOS:
        if campo == "contacto":
            continue
        if campo in PERMISOS[rol]:
            r = _editar(cn, u[rol], C1, {campo: VALOR_VALIDO[campo]})
            assert r["cambios"] == 1, (rol, campo)
        else:
            falla(cn, u[rol], "select public.editar_cliente(%s, %s::jsonb)", (C1, json.dumps({campo: VALOR_VALIDO[campo]})),
                  exc=RAISE, match="No tienes permiso")


@pytest.mark.parametrize("campo", NADIE)
def test_campos_que_nadie_edita(esc, campo):
    cn, u = esc
    falla(cn, u["admin"], "select public.editar_cliente(%s, %s::jsonb)", (C1, json.dumps({campo: "PRUEBA_X"})),
          exc=RAISE, match="no se edita")
    assert _col(cn, C1, "cliente") == f"{C1} EMPRESA"


def test_edn_no_cambia_abreviacion_segmento_ni_otra_zona(esc):
    """Criterio: prueba RLS llamando a la API directamente."""
    cn, u = esc
    falla(cn, u["edn"], "select public.editar_cliente(%s, %s::jsonb)", (C1, json.dumps({"abreviacion": ABR_EDN})),
          exc=RAISE, match="No tienes permiso")
    falla(cn, u["edn"], "select public.editar_cliente(%s, %s::jsonb)", (C1, json.dumps({"segmento": "MAYOREO"})),
          exc=RAISE, match="No tienes permiso")
    falla(cn, u["edn"], "select public.editar_cliente(%s, %s::jsonb)", (C4, json.dumps({"parque_vehicular": "5"})),
          exc=RAISE, match="No tienes permiso")
    falla(cn, u["edn"], "select public.editar_cliente(%s, %s::jsonb)", (C3, json.dumps({"parque_vehicular": "5"})),
          exc=RAISE)
    # Mezclar un campo permitido con uno prohibido no guarda nada.
    falla(cn, u["edn"], "select public.editar_cliente(%s, %s::jsonb)",
          (C1, json.dumps({"parque_vehicular": "5", "sucursal": SUC2})), exc=RAISE, match="No tienes permiso")
    assert _cambios(cn, C1) == [] and _col(cn, C1, "parque_vehicular") == "40"


def test_edn_no_escribe_clientes_directo(esc):
    cn, u = esc
    for rol in ("edn", "admin", "comercial"):
        falla(cn, u[rol], "update public.clientes set parque_vehicular = 1 where id_crm = %s", (C1,), exc=INSUF)


def test_usuario_inactivo_no_edita(esc):
    cn, u = esc
    cn.execute("update public.perfiles set activo = false where id = %s", (u["comercial"],))
    falla(cn, u["comercial"], "select public.editar_cliente(%s, %s::jsonb)", (C1, json.dumps({"camiones": "9"})), exc=RAISE)


# ================================================================ efecto inmediato y registro
def test_edn_cambia_parque_se_ve_de_inmediato_y_queda_pendiente(esc):
    """Criterio: el EDN cambia el parque de un cliente de su zona; se ve y aparece en 'Cambios por impactar'."""
    cn, u = esc
    r = _editar(cn, u["edn"], C1, {"parque_vehicular": "55"}, "PRUEBA visita")
    assert r["cambios"] == 1
    assert _num(r["ficha"]["parque_vehicular"]) == 55
    assert _col(cn, C1, "parque_vehicular") == "55"
    (c,) = _cambios(cn, C1)
    assert (c["campo"], c["valor_crm"], c["valor_anterior"], c["valor_nuevo"], c["estado"], c["creado_por"], c["entidad"],
            c["comentario"], c["aplicado"]) == \
        ("parque_vehicular", "40", "40", "55", "pendiente", u["edn"], "cliente", "PRUEBA visita", True)
    lista = rpc_json(cn, u["admin"], "select public.cambios_por_impactar('{\"estado\": \"pendiente\"}'::jsonb)")
    assert any(x["id_crm"] == C1 and x["campo"] == "parque_vehicular" and x["valor_nuevo"] == "55" and x["quien"] == "PRUEBA_edn"
               for x in lista)


def test_varios_campos_un_renglon_por_campo(esc):
    cn, u = esc
    r = _editar(cn, u["admin"], C1, {"camiones": "60", "cp": "83010", "poblacion": "prueba  nueva", "segmento": "mayoreo"})
    assert r["cambios"] == 4
    assert {c["campo"] for c in _cambios(cn, C1)} == {"camiones", "cp", "poblacion", "segmento"}
    assert _col(cn, C1, "segmento") == "MAYOREO"
    assert _col(cn, C1, "poblacion") == "prueba nueva"  # espacios colapsados


def test_sin_cambio_no_deja_renglon(esc):
    cn, u = esc
    r = _editar(cn, u["admin"], C1, {"parque_vehicular": "040", "direccion": "  prueba   calle 1 ", "cp": "83000",
                                     "sucursal": SUC1.lower(), "subsegmento": GRANDES})
    assert r["cambios"] == 0
    assert _cambios(cn, C1) == []
    assert _col(cn, C1, "direccion") == "PRUEBA CALLE 1"


def test_valor_crm_es_el_de_antes_del_primer_cambio_abierto(esc):
    cn, u = esc
    _editar(cn, u["edn"], C1, {"camiones": "50"})
    _editar(cn, u["puente"], C1, {"camiones": "70"})
    filas = _cambios(cn, C1)
    assert sorted((c["valor_anterior"], c["valor_nuevo"], c["valor_crm"]) for c in filas) == [("40", "50", "40"), ("50", "70", "40")]
    # Enviado sigue abierto: el valor del CRM no cambia.
    with como(cn, u["admin"]):
        cn.execute("select public.marcar_cambios_enviados(%s)", ([f["id"] for f in filas],))
    _editar(cn, u["admin"], C1, {"camiones": "80"})
    assert {c["valor_crm"] for c in _cambios(cn, C1)} == {"40"}


def test_valor_crm_nuevo_si_el_anterior_ya_se_cerro(esc):
    cn, u = esc
    _editar(cn, u["edn"], C1, {"camiones": "50"})
    cn.execute("update public.cambios_crm set estado = 'impactado' where id_crm = %s", (C1,))
    _editar(cn, u["edn"], C1, {"camiones": "65"})
    nuevo = [c for c in _cambios(cn, C1) if c["estado"] == "pendiente"]
    assert [(c["valor_crm"], c["valor_anterior"], c["valor_nuevo"]) for c in nuevo] == [("50", "50", "65")]


# ================================================================ validaciones
@pytest.mark.parametrize("campos, motivo", [
    ({"parque_vehicular": "-1"}, "entero"),
    ({"parque_vehicular": "2.5"}, "entero"),
    ({"parque_vehicular": "abc"}, "entero"),
    ({"camiones": "1234567"}, "entero"),
    ({"cp": "8300"}, "5 dígitos"),
    ({"cp": "8300A"}, "5 dígitos"),
    ({"direccion": "X" * 201}, "largo"),
    ({"poblacion": "X" * 201}, "largo"),
    ({"abreviacion": "X" * 41}, "larga"),
    ({"sucursal": "PRUEBA_NO_EXISTE"}, "catálogo"),
    ({"sucursal": None}, "elige"),
    ({"subsegmento": "PRUEBA_NO_EXISTE"}, "catálogo"),
    ({"segmento": "PRUEBA_NO_EXISTE"}, "segmento no existe"),
    ({}, "no hay cambios"),
])
def test_validaciones(esc, campos, motivo):
    cn, u = esc
    falla(cn, u["admin"], "select public.editar_cliente(%s, %s::jsonb)", (C1, json.dumps(campos)), exc=RAISE, match=motivo)
    assert _cambios(cn, C1) == []


def test_validacion_falla_no_guarda_nada_de_la_llamada(esc):
    cn, u = esc
    falla(cn, u["admin"], "select public.editar_cliente(%s, %s::jsonb)",
          (C1, json.dumps({"camiones": "70", "cp": "12"})), exc=RAISE, match="5 dígitos")
    assert _col(cn, C1, "camiones") == "40" and _cambios(cn, C1) == []


def test_comentario_largo_y_cliente_inexistente(esc):
    cn, u = esc
    falla(cn, u["admin"], "select public.editar_cliente(%s, %s::jsonb, %s)", (C1, '{"camiones": "7"}', "x" * 501),
          exc=RAISE, match="comentario")
    falla(cn, u["admin"], "select public.editar_cliente(%s, %s::jsonb)", ("PRUEBA_SQL_NO_EXISTE", '{"camiones": "7"}'), exc=RAISE)


def test_normaliza_valores(esc):
    cn, u = esc
    _editar(cn, u["admin"], C1, {"parque_vehicular": " 007 ", "abreviacion": " prueba_sql_abr_edn3 ", "sucursal": SUC2.lower()})
    assert _col(cn, C1, "parque_vehicular") == "7"
    assert _col(cn, C1, "abreviacion") == ABR_EDN3
    assert _col(cn, C1, "sucursal") == SUC2


def test_vaciar_parque_se_permite(esc):
    cn, u = esc
    r = _editar(cn, u["edn"], C1, {"parque_vehicular": None})
    assert r["cambios"] == 1 and _col(cn, C1, "parque_vehicular") is None
    assert _cambios(cn, C1)[0]["valor_nuevo"] is None


# ================================================================ efectos (zona, potencial, crédito por Abreviacion)
def test_parque_recalcula_potencial(esc):
    """D-68 (E4, 0024): potencial = parque vehicular × 10 ÷ 12; el parque editado lo cambia de inmediato."""
    cn, u = esc
    pot = lambda: _num(uno(cn, "select potencial_llantas_mes from public.clientes where id_crm = %s", (C1,)))  # noqa: E731
    cn.execute("select public._calcular_potencial(%s)", (C1,))
    assert pot() == pytest.approx(33.3)
    r = _editar(cn, u["edn"], C1, {"parque_vehicular": "60"})
    assert pot() == 50.0 and _num(r["ficha"]["potencial"]) == 50.0
    _editar(cn, u["edn"], C1, {"camiones": "90"})  # camiones ya no mueve el potencial
    assert pot() == 50.0
    _editar(cn, u["edn"], C1, {"parque_vehicular": None})
    assert pot() is None


def test_sucursal_recalcula_zona_de_la_cuenta(esc):
    cn, u = esc
    crear_venta(cn, CTA[C1], -10, sucursal=SUC1)
    cn.execute("update public.ventas set zona = %s where idcliente = %s", (Z1, CTA[C1]))
    _editar(cn, u["puente"], C1, {"sucursal": SUC2})
    assert _col(cn, C1, "zona") == Z2
    assert uno(cn, "select distinct zona from public.ventas where idcliente = %s", (CTA[C1],)) == Z2
    # Ahora es de Z2 sin asignar: el EDN de Z1 deja de editarlo y el de Z2 lo edita.
    assert _matriz(cn, u["edn"], C1, ["camiones"]) == {"camiones": False}
    assert _matriz(cn, u["edn2"], C1, ["camiones"]) == {"camiones": True}


def test_abreviacion_asigna_al_edn_de_inmediato(esc):
    cn, u = esc
    assert como_uno(cn, u["edn"], "select count(*) from public.clientes where id_crm = %s", (C3,)) == 0
    _editar(cn, u["comercial"], C3, {"abreviacion": ABR_EDN})
    assert como_uno(cn, u["edn"], "select count(*) from public.clientes where id_crm = %s", (C3,)) == 1
    f = _ficha(cn, u["edn"], C3)
    assert f["edn_abreviacion"] == "PRUEBA_edn"


# ================================================================ EDN por Abreviacion y D-25
def test_edn_de_abreviacion(esc):
    cn, u = esc
    assert como_uno(cn, u["edn"], "select public.edn_de_abreviacion(%s)", (" prueba_sql_abr_edn ",)) == u["edn"]
    assert como_uno(cn, u["edn"], "select public.edn_de_abreviacion('PRUEBA_SQL_NADIE')") is None
    cn.execute("update public.perfiles set activo = false where id = %s", (u["edn3"],))
    assert como_uno(cn, u["edn"], "select public.edn_de_abreviacion(%s)", (ABR_EDN3,)) is None


def test_edn_abreviacion_solo_edn_y_solo_admin_escribe(esc):
    cn, u = esc
    falla_su(cn, "insert into public.edn_abreviacion (abreviacion, perfil_id) values ('PRUEBA_SQL_ABR_X', %s)",
             (u["comercial"],), exc=RAISE, match="solo se asigna a un EDN")
    for rol in ("comercial", "puente", "edn"):
        falla(cn, u[rol], "insert into public.edn_abreviacion (abreviacion, perfil_id) values ('PRUEBA_SQL_ABR_X', %s)",
              (u["edn"],), exc=psycopg.Error)
    with como(cn, u["admin"]):
        cn.execute("insert into public.edn_abreviacion (abreviacion, perfil_id) values ('PRUEBA_SQL_ABR_X', %s)", (u["edn2"],))


def test_edn_ve_y_abre_sus_clientes_por_abreviacion(esc):
    cn, u = esc
    vistos = {r[0] for r in como_todos(cn, u["edn"], "select id_crm from public.clientes where id_crm like 'PRUEBA\\_SQL\\_E8\\_%%'")}
    assert vistos == {C1, C2, C4}  # C3: otra zona sin asignar
    assert como_uno(cn, u["edn"], "select count(*) from public.contactos_crm where cuenta = %s", (CTA[C2],)) == 1
    assert como_uno(cn, u["edn"], "select count(*) from public.contactos_crm where cuenta = %s", (CTA[C3],)) == 0
    f = _ficha(cn, u["edn"], C2)
    assert f["id_crm"] == C2 and f["abreviacion"] == ABR_EDN and f["edn_abreviacion"] == "PRUEBA_edn"
    falla(cn, u["edn"], "select public.ficha_cliente_v2(%s, null)", (C3,), exc=RAISE, match="No tienes acceso")
    res = rpc_json(cn, u["edn"], "select public.buscar_clientes('PRUEBA_SQL_E8')")
    assert {x["id_crm"] for x in res["filas"]} == {C1, C2, C4}
    # El otro EDN de Z1 no ve C2 (asignado a otro y de otra zona).
    assert como_uno(cn, u["edn3"], "select count(*) from public.clientes where id_crm = %s", (C2,)) == 0


@pytest.mark.parametrize("cliente", [C1, C2])
def test_edn_sin_saldos_ni_margen_d25(esc, cliente):
    cn, u = esc
    crear_venta(cn, CTA[cliente], -20)
    f = _ficha(cn, u["edn"], cliente)
    assert not llaves_recursivas(f) & LLAVES_SENSIBLES
    r = _editar(cn, u["edn"], cliente, {"parque_vehicular": "33"})
    assert not llaves_recursivas(r) & LLAVES_SENSIBLES
    # Los roles con margen sí los reciben.
    assert {"saldo_vencido", "saldo_total"} <= set(_ficha(cn, u["admin"], cliente))


def test_ficha_v2_trae_campos_de_edicion(esc):
    cn, u = esc
    _editar(cn, u["admin"], C1, {"cp": "83010"})
    f = _ficha(cn, u["puente"], C1)
    assert "editable" not in f and "pendientes_crm" not in f  # D-87
    for k in ("cp", "poblacion", "abreviacion", "edn_abreviacion", "contactos"):
        assert k in f, k
    assert f["cp"] == "83010"
    (k,) = f["contactos"]
    assert (k["id"], k["origen"]) == (K1, "crm") and "pendiente_crm" not in k


# ================================================================ bitácora: lectura e inmutabilidad
def test_cambios_crm_solo_los_lee_admin(esc):
    """D-87: antes cada quien veía los suyos; ahora es historia y solo la lee admin."""
    cn, u = esc
    _editar(cn, u["edn"], C1, {"camiones": "41"})
    _editar(cn, u["puente"], C1, {"cp": "83011"})
    for rol in ROLES:
        vistos = {r[0] for r in como_todos(cn, u[rol], "select campo from public.cambios_crm where id_crm = %s", (C1,))}
        assert vistos == ({"camiones", "cp"} if rol == "admin" else set()), rol


@pytest.mark.parametrize("rol", ROLES)
def test_cambios_crm_nadie_escribe_directo(esc, rol):
    cn, u = esc
    _editar(cn, u["admin"], C1, {"camiones": "41"})
    falla(cn, u[rol], "update public.cambios_crm set estado = 'impactado' where id_crm = %s", (C1,), exc=INSUF)
    falla(cn, u[rol], "delete from public.cambios_crm where id_crm = %s", (C1,), exc=INSUF)
    falla(cn, u[rol], "insert into public.cambios_crm (id_crm, entidad, campo) values (%s, 'cliente', 'camiones')", (C1,), exc=INSUF)
    falla(cn, u[rol], "insert into public.contactos_beta (cuenta, nombre) values (%s, 'X')", (CTA[C1],), exc=INSUF)


def test_cambios_crm_inmutable_salvo_estado_hacia_adelante(esc):
    cn, u = esc
    _editar(cn, u["admin"], C1, {"camiones": "41"})
    cid = _cambios(cn, C1)[0]["id"]
    for col, val in [("valor_nuevo", "99"), ("valor_crm", "1"), ("comentario", "x"), ("creado_por", None),
                     ("campo", "cp"), ("aplicado", False), ("creado_en", "2020-01-01")]:
        falla_su(cn, f"update public.cambios_crm set {col} = %s where id = %s", (val, cid), exc=RAISE, match="no se edita")
    for desde, hacia, ok in [("pendiente", "enviado", True), ("enviado", "pendiente", False), ("enviado", "impactado", True),
                             ("impactado", "pendiente", False), ("impactado", "enviado", False), ("impactado", "sustituido", False)]:
        if ok:
            cn.execute("update public.cambios_crm set estado = %s where id = %s", (hacia, cid))
        else:
            falla_su(cn, "update public.cambios_crm set estado = %s where id = %s", (hacia, cid), exc=RAISE, match="no puede pasar")
        assert uno(cn, "select estado from public.cambios_crm where id = %s", (cid,)) == (hacia if ok else desde)
    cn.execute("update public.cambios_crm set estado = 'impactado' where id = %s", (cid,))  # mismo estado: sin error


def test_sustituido_es_final(esc):
    cn, u = esc
    _editar(cn, u["admin"], C1, {"camiones": "41"})
    cid = _cambios(cn, C1)[0]["id"]
    cn.execute("update public.cambios_crm set estado = 'sustituido' where id = %s", (cid,))
    for hacia in ("pendiente", "enviado", "impactado"):
        falla_su(cn, "update public.cambios_crm set estado = %s where id = %s", (hacia, cid), exc=RAISE)


def test_cambios_crm_no_se_borra_salvo_prueba(esc):
    cn, u = esc
    cn.execute("insert into public.cambios_crm (id_crm, entidad, campo, valor_nuevo) values ('E8_REAL_NO_BORRAR', 'cliente', 'camiones', '1')")
    falla_su(cn, "delete from public.cambios_crm where id_crm = 'E8_REAL_NO_BORRAR'", exc=RAISE, match="no se borra")
    falla_su(cn, "truncate public.cambios_crm", exc=psycopg.Error)
    _editar(cn, u["admin"], C1, {"camiones": "41"})
    with cn.transaction():
        n = cn.execute("delete from public.cambios_crm where id_crm = %s", (C1,)).rowcount
    assert n == 1


# ================================================================ Admin: lista y marcar enviados
@pytest.mark.parametrize("rol", [r for r in ROLES if r != "admin"])
def test_lista_y_marcar_solo_admin(esc, rol):
    cn, u = esc
    _editar(cn, u["admin"], C1, {"camiones": "41"})
    cid = _cambios(cn, C1)[0]["id"]
    falla(cn, u[rol], "select public.cambios_por_impactar('{}'::jsonb)", exc=RAISE, match="administrador")
    falla(cn, u[rol], "select public.marcar_cambios_enviados(%s)", ([cid],), exc=RAISE, match="administrador")
    falla(cn, u[rol], "select public.conciliar_cambios_crm(false)", exc=RAISE, match="administrador")
    assert uno(cn, "select estado from public.cambios_crm where id = %s", (cid,)) == "pendiente"


def test_lista_filtros(esc):
    cn, u = esc
    _editar(cn, u["edn"], C1, {"camiones": "41"})
    _editar(cn, u["puente"], C2, {"cp": "83011"})
    _contacto(cn, u["negociacion"], C1, None, {"nombre": "PRUEBA Nuevo"})
    nuestros = lambda lst: [x for x in lst if x["id_crm"].startswith("PRUEBA_SQL_E8_")]  # noqa: E731
    lst = lambda p: nuestros(rpc_json(cn, u["admin"], "select public.cambios_por_impactar(%s::jsonb)", (json.dumps(p),)))  # noqa: E731
    assert len(lst({})) == 3
    assert [x["campo"] for x in lst({"usuario": str(u["edn"])})] == ["camiones"]
    assert [x["id_crm"] for x in lst({"campo": "cp"})] == [C2]
    assert lst({"estado": "enviado"}) == []
    assert len(lst({"desde": "2000-01-01", "hasta": "2999-12-31"})) == 3
    assert lst({"hasta": "2000-01-01"}) == []
    alta = lst({"campo": "alta"})[0]
    assert alta["entidad"] == "contacto" and alta["contacto"] == "PRUEBA Nuevo" and alta["cliente"] == f"{C1} EMPRESA"
    for k in ("id", "id_crm", "cuenta", "cliente", "entidad", "campo", "valor_anterior", "valor_nuevo", "comentario", "quien", "creado_en", "estado"):
        assert k in alta, k


def test_marcar_enviados(esc):
    cn, u = esc
    _editar(cn, u["edn"], C1, {"camiones": "41", "cp": "83011"})
    ids = [c["id"] for c in _cambios(cn, C1)]
    assert como_uno(cn, u["admin"], "select public.marcar_cambios_enviados(%s)", (ids[:1],)) == 1
    fila = cn.execute("select estado, enviado_por, enviado_en is not null from public.cambios_crm where id = %s", (ids[0],)).fetchone()
    assert fila == ("enviado", u["admin"], True)
    # Ya enviados no cuentan; los demás sí.
    assert como_uno(cn, u["admin"], "select public.marcar_cambios_enviados(%s)", (ids,)) == 1
    assert como_uno(cn, u["admin"], "select public.marcar_cambios_enviados(%s)", (ids,)) == 0
    assert como_uno(cn, u["admin"], "select public.marcar_cambios_enviados(null)") == 0
    pend = [x for x in rpc_json(cn, u["admin"], "select public.cambios_por_impactar('{\"estado\": \"pendiente\"}'::jsonb)")
            if x["id_crm"] == C1]
    assert pend == []


# ================================================================ anon
FUNCIONES_APP = [
    "editar_cliente(text, jsonb, text)", "guardar_contacto(text, text, jsonb, text)", "baja_contacto(text, text, text)",
    "cambios_por_impactar(jsonb)", "marcar_cambios_enviados(uuid[])", "conciliar_cambios_crm(boolean)",
    "catalogos_edicion()", "puede_editar(text, text)", "edn_de_abreviacion(text)", "ficha_cliente_v2(text, uuid)",
]
INTERNAS = ["_puede_editar(uuid, text, text)", "_valor_valido(text, text)", "_valor_norm(text, text)",
            "_calcular_potencial(text)", "_recalcular_zona_cuenta(text)", "_contactos_cliente(text)",
            "_cambios_crm_inmutable()", "_clientes_cargado_en()"]


@pytest.mark.parametrize("fn", FUNCIONES_APP + INTERNAS)
def test_anon_no_ejecuta(tx, fn):
    assert uno(tx, "select has_function_privilege('anon', %s, 'EXECUTE')", (f"public.{fn}",)) is False


@pytest.mark.parametrize("fn", INTERNAS)
def test_internas_no_las_ejecuta_authenticated(tx, fn):
    assert uno(tx, "select has_function_privilege('authenticated', %s, 'EXECUTE')", (f"public.{fn}",)) is False


@pytest.mark.parametrize("tabla", ["cambios_crm", "contactos_beta", "edn_abreviacion"])
def test_anon_no_lee_tablas(esc, tabla):
    cn, _ = esc
    falla(cn, None, f"select count(*) from public.{tabla}", exc=INSUF, rol_pg="anon")


def test_anon_no_llama_rpc(esc):
    cn, _ = esc
    falla(cn, None, "select public.editar_cliente(%s, '{\"camiones\": \"1\"}'::jsonb)", (C1,), exc=INSUF, rol_pg="anon")
    falla(cn, None, "select public.cambios_por_impactar('{}'::jsonb)", exc=INSUF, rol_pg="anon")


def test_catalogos_edicion(esc):
    cn, u = esc
    c = rpc_json(cn, u["edn"], "select public.catalogos_edicion()")
    assert SUC1 in c["sucursales"] and "MAYOREO" in c["segmentos"]
    assert {"abreviacion": ABR_EDN, "edn": "PRUEBA_edn"} in c["abreviaciones"]
    assert any(x["subsegmento"] == GRANDES for x in c["subsegmentos"])


# ================================================================ contactos
def test_alta_de_contacto(esc):
    cn, u = esc
    r = _contacto(cn, u["edn"], C1, None, {"nombre": "PRUEBA Nueva Persona", "puesto": "Jefa de flota",
                                           "celular": "55 1234-5678", "email": "Nueva@Prueba.COM"}, "PRUEBA alta")
    assert r["contacto_id"].startswith("beta:") and r["cambios"] == 1
    fila = cn.execute("select cuenta, nombre, celular, email, activo, creado_por from public.contactos_beta where id::text = %s",
                      (r["contacto_id"][5:],)).fetchone()
    assert fila == (CTA[C1], "PRUEBA Nueva Persona", "5512345678", "nueva@prueba.com", True, u["edn"])
    (c,) = _cambios(cn, C1)
    assert (c["entidad"], c["campo"], c["contacto_id"], c["comentario"]) == ("contacto", "alta", r["contacto_id"], "PRUEBA alta")
    assert [k["id"] for k in _ficha(cn, u["edn"], C1)["contactos"]] == [K1]  # D-87: la ficha solo trae los del CRM
    assert como_uno(cn, u["edn"], "select count(*) from public.contactos_beta where cuenta = %s", (CTA[C1],)) == 1


@pytest.mark.parametrize("datos, motivo", [
    ({"puesto": "X"}, "nombre"),
    ({"nombre": "PRUEBA X", "email": "no-es-correo"}, "correo"),
    ({"nombre": "PRUEBA X", "telefono": "123"}, "teléfono"),
    ({"nombre": "PRUEBA X", "celular": "1" * 16}, "teléfono"),
    ({"nombre": "X" * 121}, "largo"),
    ({"nombre": "PRUEBA X", "saldo": "1"}, "no válido"),
])
def test_alta_de_contacto_valida(esc, datos, motivo):
    cn, u = esc
    falla(cn, u["edn"], "select public.guardar_contacto(%s, null, %s::jsonb)", (C1, json.dumps(datos)), exc=RAISE, match=motivo)
    assert _cambios(cn, C1) == []


def test_edicion_de_contacto_del_crm(esc):
    cn, u = esc
    r = _contacto(cn, u["edn"], C1, K1, {"puesto": "PRUEBA_Gerente", "email": "juan@prueba.com", "nombre": "PRUEBA Juan Uno"})
    assert r == {"contacto_id": K1, "cambios": 2}  # el nombre no cambió
    filas = {c["campo"]: c for c in _cambios(cn, C1)}
    assert set(filas) == {"puesto", "email"}
    assert (filas["puesto"]["valor_crm"], filas["puesto"]["valor_nuevo"]) == ("PRUEBA_PUESTO", "PRUEBA_Gerente")
    assert filas["email"]["valor_crm"] is None and filas["email"]["contacto_id"] == K1
    # El CRM no se toca; la sobrescritura vive en contactos_beta.
    assert uno(cn, "select puesto from public.contactos_crm where cont_folio = 'E8F1'") == "PRUEBA_PUESTO"
    assert uno(cn, "select puesto from public.contactos_beta where sisflota_folio = 'PRUEBA_SF_E8F1'") == "PRUEBA_Gerente"
    (k,) = _ficha(cn, u["edn"], C1)["contactos"]  # D-87: la ficha muestra el contacto como viene del CRM
    assert (k["id"], k["origen"], k["puesto"], k["email"], k["celular"]) == (K1, "crm", "PRUEBA_PUESTO", None, "5500000000")
    # Sin cambio real: sin renglón.
    assert _contacto(cn, u["edn"], C1, K1, {"puesto": "prueba_gerente"})["cambios"] == 0
    falla(cn, u["edn"], "select public.guardar_contacto(%s, %s, %s::jsonb)", (C1, K1, '{"nombre": null}'), exc=RAISE, match="nombre")


def test_edicion_de_contacto_beta(esc):
    cn, u = esc
    cid = _contacto(cn, u["puente"], C1, None, {"nombre": "PRUEBA Beta"})["contacto_id"]
    r = _contacto(cn, u["puente"], C1, cid, {"telefono": "6621234567"})
    assert r["cambios"] == 1
    assert uno(cn, "select telefono from public.contactos_beta where id::text = %s", (cid[5:],)) == "6621234567"


def test_baja_de_contacto_del_crm_y_beta(esc):
    cn, u = esc
    r = _baja(cn, u["edn"], C1, K1, "PRUEBA ya no trabaja ahí")
    assert r["cambios"] == 1
    assert [k["id"] for k in _ficha(cn, u["edn"], C1)["contactos"]] == [K1]  # D-87: la baja de la beta ya no lo oculta
    assert uno(cn, "select activo from public.contactos_beta where sisflota_folio = 'PRUEBA_SF_E8F1'") is False
    assert uno(cn, "select count(*) from public.contactos_crm where cont_folio = 'E8F1'") == 1  # el CRM no se toca
    (c,) = _cambios(cn, C1)
    assert (c["campo"], c["contacto_id"], c["valor_anterior"], c["valor_nuevo"]) == ("baja", K1, "PRUEBA Juan Uno", None)
    falla(cn, u["edn"], "select public.baja_contacto(%s, %s)", (C1, K1), exc=RAISE, match="ya estaba")
    falla(cn, u["edn"], "select public.guardar_contacto(%s, %s, '{\"puesto\": \"x\"}'::jsonb)", (C1, K1), exc=RAISE)
    cid = _contacto(cn, u["edn"], C1, None, {"nombre": "PRUEBA Temporal"})["contacto_id"]
    _baja(cn, u["edn"], C1, cid)
    assert uno(cn, "select activo from public.contactos_beta where id::text = %s", (cid[5:],)) is False
    falla(cn, u["edn"], "select public.baja_contacto(%s, %s)", (C1, cid), exc=RAISE, match="no existe")


@pytest.mark.parametrize("rol, puede", [("admin", True), ("comercial", True), ("puente", True), ("negociacion", True),
                                        ("edn", True), ("direccion", False), ("coord_ca", False)])
def test_contactos_permisos_por_rol(esc, rol, puede):
    cn, u = esc
    sqls = [("select public.guardar_contacto(%s, null, '{\"nombre\": \"PRUEBA R\"}'::jsonb)", (C1,)),
            ("select public.guardar_contacto(%s, %s, '{\"puesto\": \"PRUEBA_P\"}'::jsonb)", (C1, K1)),
            ("select public.baja_contacto(%s, %s)", (C1, K1))]
    for sql, p in sqls:
        if puede:
            with como(cn, u[rol]):
                cn.execute(sql, p)
        else:
            falla(cn, u[rol], sql, p, exc=RAISE, match="No tienes permiso")


@pytest.mark.parametrize("cliente, contacto", [(C3, K3), (C4, None)])
def test_edn_no_toca_contactos_de_clientes_ajenos(esc, cliente, contacto):
    """C3: otra zona sin asignar. C4: su zona pero asignado a otro EDN."""
    cn, u = esc
    falla(cn, u["edn"], "select public.guardar_contacto(%s, null, '{\"nombre\": \"PRUEBA Intruso\"}'::jsonb)", (cliente,),
          exc=RAISE, match="No tienes permiso")
    if contacto:
        falla(cn, u["edn"], "select public.baja_contacto(%s, %s)", (cliente, contacto), exc=RAISE, match="No tienes permiso")
    assert uno(cn, "select count(*) from public.contactos_beta where cuenta = %s", (CTA[cliente],)) == 0


def test_edn_no_da_de_baja_contacto_de_otra_cuenta_desde_su_cliente(esc):
    """Con su cliente C1 (permitido) intenta dar de baja el contacto del CRM de C3, que ya tiene sobrescritura."""
    cn, u = esc
    _contacto(cn, u["admin"], C3, K3, {"puesto": "PRUEBA_Editado por admin"})
    falla(cn, u["edn"], "select public.baja_contacto(%s, %s)", (C1, K3), exc=RAISE, match="no existe")
    falla(cn, u["edn"], "select public.guardar_contacto(%s, %s, '{\"puesto\": \"x\"}'::jsonb)", (C1, K3), exc=RAISE)
    assert uno(cn, "select activo from public.contactos_beta where sisflota_folio = 'PRUEBA_SF_E8F3'") is True
    assert [k["id"] for k in _ficha(cn, u["admin"], C3)["contactos"]] == [K3]
    assert _cambios(cn, C1) == []
    # Tampoco un contacto beta de otra cuenta.
    cid = _contacto(cn, u["admin"], C3, None, {"nombre": "PRUEBA Ajeno"})["contacto_id"]
    falla(cn, u["edn"], "select public.baja_contacto(%s, %s)", (C1, cid), exc=RAISE, match="no existe")


def test_contactos_beta_rls_edn(esc):
    cn, u = esc
    _contacto(cn, u["admin"], C1, None, {"nombre": "PRUEBA En C1"})
    _contacto(cn, u["admin"], C2, None, {"nombre": "PRUEBA En C2"})
    _contacto(cn, u["admin"], C3, None, {"nombre": "PRUEBA En C3"})
    vistos = {r[0] for r in como_todos(cn, u["edn"], "select nombre from public.contactos_beta where cuenta like 'PRUEBA\\_SQL\\_E8%%'")}
    assert vistos == {"PRUEBA En C1", "PRUEBA En C2"}
    assert len(como_todos(cn, u["direccion"], "select 1 from public.contactos_beta where cuenta like 'PRUEBA\\_SQL\\_E8%%'")) == 3


# ================================================================ conciliación (D-75, D-80)
def test_conciliar_archivo_trae_lo_editado_impactado(esc):
    """Criterio: cargar un CRM que ya trae el valor nuevo marca el cambio como 'impactado'."""
    cn, u = esc
    _editar(cn, u["edn"], C1, {"parque_vehicular": "55"})
    with como(cn, u["admin"]):
        cn.execute("select public.marcar_cambios_enviados(%s)", ([c["id"] for c in _cambios(cn, C1)],))
    _archivo(cn, C1, parque_vehicular=55)
    r = _conciliar(cn)
    assert (r["impactados"], r["reaplicados"], r["sustituidos"]) == (1, 0, 0)
    (c,) = _cambios(cn, C1)
    assert c["estado"] == "impactado" and c["impactado_en"] is not None


def test_conciliar_archivo_trae_valor_anterior_se_vuelve_a_aplicar(esc):
    cn, u = esc
    _editar(cn, u["edn"], C1, {"parque_vehicular": "60"})
    _archivo(cn, C1, parque_vehicular=40, potencial_llantas_mes=33.3)
    r = _conciliar(cn)
    assert (r["impactados"], r["reaplicados"], r["sustituidos"]) == (0, 1, 0)
    assert r["abiertos"] >= 1
    assert _col(cn, C1, "parque_vehicular") == "60"
    assert _num(uno(cn, "select potencial_llantas_mes from public.clientes where id_crm = %s", (C1,))) == 50.0
    (c,) = _cambios(cn, C1)
    assert c["estado"] == "pendiente" and c["reaplicado_en"] is not None


def test_conciliar_sucursal_reaplicada_recalcula_zona(esc):
    cn, u = esc
    _editar(cn, u["comercial"], C1, {"sucursal": SUC2})
    _archivo(cn, C1, sucursal=SUC1, zona=Z1)
    assert _conciliar(cn)["reaplicados"] == 1
    assert (_col(cn, C1, "sucursal"), _col(cn, C1, "zona")) == (SUC2, Z2)


def test_conciliar_tercer_valor_sustituido_d80(esc):
    cn, u = esc
    _editar(cn, u["edn"], C1, {"parque_vehicular": "55"})
    _archivo(cn, C1, parque_vehicular=70)
    r = _conciliar(cn)
    assert (r["impactados"], r["reaplicados"], r["sustituidos"]) == (0, 0, 1)
    assert {"id_crm": C1, "campo": "parque_vehicular", "editado": "55", "archivo": "70"} in r["sustituidos_lista"]
    (c,) = _cambios(cn, C1)
    assert (c["estado"], c["valor_archivo"], c["valor_nuevo"]) == ("sustituido", "70", "55")  # el historial conserva lo editado
    assert _col(cn, C1, "parque_vehicular") == "70"  # gana el archivo


def test_conciliar_solo_si_el_archivo_llego_despues(esc):
    cn, u = esc
    _editar(cn, u["edn"], C1, {"parque_vehicular": "55"})
    _archivo(cn, C1, despues=False, parque_vehicular=70)
    r = _conciliar(cn)
    assert (r["impactados"], r["reaplicados"], r["sustituidos"]) == (0, 0, 0)
    assert _cambios(cn, C1)[0]["estado"] == "pendiente"
    cn.execute("update public.clientes set cargado_en = null where id_crm = %s", (C1,))
    assert _conciliar(cn)["sustituidos"] == 0


def test_conciliar_es_idempotente(esc):
    """Tres casos a la vez; la segunda corrida (sin carga nueva) no cambia nada."""
    cn, u = esc
    # Cambios hechos hace 2 horas (insertados como postgres) y archivo cargado hace 1 hora.
    for id_crm, nuevo in [(C1, "55"), (C2, "56"), (C4, "57")]:
        cn.execute("insert into public.cambios_crm (id_crm, cuenta, entidad, campo, valor_crm, valor_anterior, valor_nuevo, "
                   " creado_por, creado_en) values (%s, %s, 'cliente', 'parque_vehicular', '40', '40', %s, %s, now() - interval '2 hours')",
                   (id_crm, CTA[id_crm], nuevo, u["admin"]))
    cn.execute("update public.clientes set parque_vehicular = 55, cargado_en = now() - interval '1 hour' where id_crm = %s", (C1,))
    cn.execute("update public.clientes set parque_vehicular = 40, cargado_en = now() - interval '1 hour' where id_crm = %s", (C2,))
    cn.execute("update public.clientes set parque_vehicular = 99, cargado_en = now() - interval '1 hour' where id_crm = %s", (C4,))
    r1 = _conciliar(cn)
    assert (r1["impactados"], r1["reaplicados"], r1["sustituidos"]) == (1, 1, 1)
    antes = {k: _cambios(cn, k) for k in (C1, C2, C4)}
    valores = {k: _col(cn, k, "parque_vehicular") for k in (C1, C2, C4)}
    assert valores == {C1: "55", C2: "56", C4: "99"}
    r2 = _conciliar(cn)
    assert (r2["impactados"], r2["reaplicados"], r2["sustituidos"]) == (0, 0, 0)
    assert r2["abiertos"] == r1["abiertos"]
    assert {k: _cambios(cn, k) for k in (C1, C2, C4)} == antes
    assert {k: _col(cn, k, "parque_vehicular") for k in (C1, C2, C4)} == valores


def test_conciliar_simulacion_no_cambia_nada(esc):
    cn, u = esc
    _editar(cn, u["edn"], C1, {"camiones": "60"})
    _editar(cn, u["edn"], C2, {"parque_vehicular": "55"})
    _editar(cn, u["edn"], C1, {"cp": "83010"})
    _archivo(cn, C1, camiones=40, cp="83099")      # camiones: reaplicar; cp: sustituido
    _archivo(cn, C2, parque_vehicular=55)          # impactado
    foto = lambda: ({k: _cambios(cn, k) for k in (C1, C2)},  # noqa: E731
                    [(_col(cn, C1, "camiones"), _col(cn, C1, "cp"), _col(cn, C2, "parque_vehicular"))])
    antes = foto()
    s = _conciliar(cn, simular=True)
    assert s["simulacion"] is True
    assert (s["impactados"], s["reaplicados"], s["sustituidos"]) == (1, 1, 1)
    assert foto() == antes
    r = _conciliar(cn)
    assert {k: r[k] for k in ("impactados", "reaplicados", "sustituidos", "abiertos")} == \
        {k: s[k] for k in ("impactados", "reaplicados", "sustituidos", "abiertos")}


def test_conciliar_como_admin_y_no_como_otro(esc):
    cn, u = esc
    r = rpc_json(cn, u["admin"], "select public.conciliar_cambios_crm(true)")
    assert r["simulacion"] is True


def test_conciliar_contacto_editado_impactado_y_sustituido(esc):
    cn, u = esc
    _contacto(cn, u["edn"], C1, K1, {"puesto": "PRUEBA_Gerente", "email": "juan@prueba.com"})
    # El CRM nuevo trae el puesto editado y otro correo.
    cn.execute("update public.contactos_crm set puesto = 'PRUEBA_GERENTE', email = 'otro@prueba.com' where cont_folio = 'E8F1'")
    r = _conciliar(cn)
    assert r["impactados"] >= 1 and r["sustituidos"] >= 1
    est = {c["campo"]: c for c in _cambios(cn, C1)}
    assert est["puesto"]["estado"] == "impactado"
    assert (est["email"]["estado"], est["email"]["valor_archivo"]) == ("sustituido", "otro@prueba.com")
    # Ya no difiere del CRM y no tiene cambios abiertos: la sobrescritura se quita y la ficha muestra el CRM.
    assert uno(cn, "select count(*) from public.contactos_beta where sisflota_folio = 'PRUEBA_SF_E8F1'") == 0
    (k,) = _ficha(cn, u["edn"], C1)["contactos"]
    assert (k["origen"], k["email"]) == ("crm", "otro@prueba.com")


def test_conciliar_alta_de_contacto_impactada(esc):
    cn, u = esc
    cid = _contacto(cn, u["edn"], C1, None, {"nombre": "PRUEBA Nueva Persona"})["contacto_id"]
    cn.execute("insert into public.contactos_crm (sisflota_folio, cont_folio, cuenta, contacto) "
               "values ('PRUEBA_SF_E8N', 'E8N', %s, 'prueba nueva persona')", (CTA[C1],))
    assert _conciliar(cn)["impactados"] >= 1
    assert _cambios(cn, C1)[0]["estado"] == "impactado"
    assert uno(cn, "select activo from public.contactos_beta where id::text = %s", (cid[5:],)) is False
    nombres = [k["nombre"] for k in _ficha(cn, u["edn"], C1)["contactos"]]
    assert nombres.count("prueba nueva persona") == 1 and "PRUEBA Nueva Persona" not in nombres


# ================================================================ cargado_en (disparador)
def test_cargado_en_lo_pone_el_servidor_solo_para_service_role(esc):
    cn, _ = esc
    cn.execute("update public.clientes set cargado_en = null where id_crm = %s", (C1,))
    cn.execute("update public.clientes set camiones = 41 where id_crm = %s", (C1,))
    assert uno(cn, "select cargado_en from public.clientes where id_crm = %s", (C1,)) is None
    with cn.transaction():
        cn.execute("set local role service_role")
        cn.execute("update public.clientes set camiones = 42, cargado_en = '2000-01-01' where id_crm = %s", (C1,))
        cn.execute("reset role")
    assert uno(cn, "select cargado_en = now() from public.clientes where id_crm = %s", (C1,)) is True


def test_cargador_no_manda_cargado_en_ni_concilia():
    txt = (RAIZ / "scripts" / "cargar_datos.py").read_text(encoding="utf-8")
    assert '"cargado_en":' not in txt
    assert 'upsert_en="id_crm"' in txt
    assert "conciliar_cambios_crm" not in txt  # D-87: ya no hay ediciones que conciliar
    assert txt.index('"recalcular_zonas_sin_ventas"') < txt.index('"recalcular_potencial"')


# ================================================================ migración de solicitudes → cambios_crm
def _bloque_migracion() -> str:
    sql = MIGRACION.read_text(encoding="utf-8")
    ini = sql.index("-- ---------------------------------------------------------------- solicitudes de corrección → cambios_crm")
    fin = sql.index("-- El flujo viejo se retira")
    bloque = sql[ini:fin]
    return bloque[bloque.index("do $$"):]


def _solicitud(cn, id_crm, campo, propuesto, quien, horas, estado="pendiente", actual=None):
    return uno(cn, "insert into public.solicitudes_correccion (id_crm, campo, valor_actual, valor_propuesto, comentario, "
                   " solicitante_id, estado, creado_en) values (%s, %s, %s, %s, 'PRUEBA sol', %s, %s, now() - make_interval(hours => %s)) "
                   "returning id", (id_crm, campo, actual, propuesto, quien, estado, horas))


def test_migracion_de_solicitudes(esc):
    cn, u = esc
    s = {
        "parque": _solicitud(cn, C1, "parque_vehicular", "55", u["edn"], 50),
        "rfc": _solicitud(cn, C1, "rfc", "PRUEBA_RFC_NUEVO", u["edn"], 49),
        "seg_sin_permiso": _solicitud(cn, C1, "segmento", "MAYOREO", u["edn"], 48),
        "camiones_invalido": _solicitud(cn, C2, "camiones", "abc", u["puente"], 47),
        "contacto": _solicitud(cn, C1, "contacto_nombre", "PRUEBA Otro", u["edn"], 46, actual="PRUEBA Juan Uno"),
        "ya_en_crm": _solicitud(cn, C4, "camiones", "40", u["puente"], 45),
        "corregida": _solicitud(cn, C3, "camiones", "77", u["puente"], 44, estado="corregido"),
        "dir1": _solicitud(cn, C3, "direccion", "PRUEBA CALLE A", u["puente"], 43),
        "dir2": _solicitud(cn, C3, "direccion", "PRUEBA CALLE B", u["puente"], 42),
    }
    bloque = _bloque_migracion()
    cn.execute(bloque)
    por = {r[0]: r[1:] for r in todos(cn, "select origen_solicitud_id, entidad, campo, estado, aplicado, valor_crm, valor_anterior, "
                                          " valor_nuevo from public.cambios_crm where origen_solicitud_id = any(%s)",
                                      (list(s.values()),))}
    assert s["corregida"] not in por  # solo las pendientes
    assert por[s["parque"]] == ("cliente", "parque_vehicular", "pendiente", True, "40", "40", "55")
    assert _col(cn, C1, "parque_vehicular") == "55"
    assert por[s["rfc"]][:4] == ("cliente", "rfc", "pendiente", False)
    assert _col(cn, C1, "rfc") != "PRUEBA_RFC_NUEVO"
    assert por[s["seg_sin_permiso"]][2:4] == ("pendiente", False) and _col(cn, C1, "segmento") == "TYCMORS"
    assert por[s["camiones_invalido"]][2:4] == ("pendiente", False) and por[s["camiones_invalido"]][6] == "abc"
    assert _col(cn, C2, "camiones") == "40"
    assert por[s["contacto"]][:4] == ("contacto", "nombre", "pendiente", False)
    assert por[s["ya_en_crm"]][2] == "impactado"
    # Dos del mismo cliente y campo: valor_crm del primer cambio abierto.
    assert por[s["dir1"]][4:] == ("PRUEBA CALLE 1", "PRUEBA CALLE 1", "PRUEBA CALLE A")
    assert por[s["dir2"]][4:] == ("PRUEBA CALLE 1", "PRUEBA CALLE A", "PRUEBA CALLE B")
    assert _col(cn, C3, "direccion") == "PRUEBA CALLE B"
    # Idempotente.
    n = uno(cn, "select count(*) from public.cambios_crm")
    cn.execute(bloque)
    assert uno(cn, "select count(*) from public.cambios_crm") == n
    # La conciliación no reaplica lo no aplicado ni campos fuera de D-74: siguen abiertos.
    _archivo(cn, C1, rfc=_col(cn, C1, "rfc"))
    _conciliar(cn)
    assert por[s["rfc"]][4] == _col(cn, C1, "rfc")  # el archivo trae valor_crm
    est = dict(todos(cn, "select origen_solicitud_id, estado from public.cambios_crm where origen_solicitud_id = any(%s)",
                     ([s["rfc"], s["seg_sin_permiso"]],)))
    assert est == {s["rfc"]: "pendiente", s["seg_sin_permiso"]: "pendiente"}
    assert _col(cn, C1, "rfc") != "PRUEBA_RFC_NUEVO" and _col(cn, C1, "segmento") == "TYCMORS"


def test_migracion_dev_sin_solicitudes_pendientes_huerfanas(tx):
    """En dev: toda solicitud pendiente tiene su renglón en cambios_crm."""
    assert uno(tx, "select count(*) from public.solicitudes_correccion s where s.estado = 'pendiente' "
                   "and not exists (select 1 from public.cambios_crm c where c.origen_solicitud_id = s.id)") == 0
