"""C05-E3 — Cerrar mes (0031, D-86).

Todo corre dentro de `tx`, que siempre se revierte: aquí SÍ se cierra diciembre 2026, pero el cierre nunca queda en dev.
Diciembre no termina hasta enero, así que `esc` redefine `public.hoy_negocio()` (solo en la transacción) al 5 ene 2027.
Lo sintético lleva prefijo PRUEBA_SQL_. Las comparaciones de la foto incluyen el mes real completo, pero los mensajes de
error solo dicen qué llave cambió: nunca imprimen cifras ni clientes reales.
"""
from __future__ import annotations

import builtins
import json
import os
import time

import psycopg
import pytest

from test_c02_e6 import iniciar, lote
from test_c03_e2 import SUC_ORI, _ficha, _inter, _venta
from test_c03_e6_cargador import _filas, ventas_xlsx
from utilerias_sql import db  # noqa: F401
from utilerias_sql import (
    INSUF, LLAVES_SENSIBLES, MIGRACIONES, ROLES, ROLES_MARGEN, SUC1, SUC2, Z1, Z2, como_uno, crear_usuario,
    crear_zonas, falla, llaves_recursivas, rpc_json, todos, uno, usuarios_por_rol,
)

P = "PRUEBA_SQL_E3_"
NO_ADMIN = [r for r in ROLES if r != "admin"]
CERRAR = "select public.cerrar_mes(2026, 12)"
REABRIR = "select public.reabrir_mes(2026, 12, %s)"
LISTA = "select public.cierres_lista()"
PREVIO = "select public.cierre_previo(2026, 12)"
SOLO_ADMIN = "CRM: Solo el administrador"
QUIEN = "PRUEBA_SQL quien cierra"
TABLAS = ["cierres_mes", "cierres_ventas", "cierres_cuentas", "cierres_bitacora"]


def _hoy(cn, fecha: str) -> None:
    cn.execute("create or replace function public.hoy_negocio() returns date language sql stable security definer "
               f"set search_path = public, pg_temp as $$ select date '{fecha}' $$")


@pytest.fixture()
def esc(tx):
    """Diciembre 2026 con cuentas PRUEBA_: con crédito al EDN A, sin crédito, F3 y base. Hoy = 5 ene 2027."""
    cn = tx
    cn.execute("set local lock_timeout = '180s'")   # otro tester puede tener tomada la misma función
    crear_zonas(cn)
    u = usuarios_por_rol(cn)
    cn.execute("update public.perfiles set nombre = %s where id = %s", (QUIEN, u["admin"]))
    u["a"] = crear_usuario(cn, "edn", zona=Z1, nombre="PRUEBA_SQL_EDN_A")
    u["b"] = crear_usuario(cn, "edn", zona=Z2, nombre="PRUEBA_SQL_EDN_B")
    u["c"] = crear_usuario(cn, "edn", zona=Z2, nombre="PRUEBA_SQL_EDN_C")
    cn.execute("insert into public.regiones (sucursal, region, zona, plaza) values (%s, 'LLYASA', 'PRUEBA', 'PRUEBA_PLAZA1'), "
               "(%s, 'LLYASA', 'PRUEBA', 'PRUEBA_PLAZA2'), (%s, 'ORIENTE', 'PRUEBA', 'PRUEBA_PLAZA_ORI') "
               "on conflict (sucursal) do update set region = excluded.region", (SUC1, SUC2, SUC_ORI))
    cn.execute("insert into public.edn_abreviacion (abreviacion, perfil_id) values ('PRUEBA_A', %s), ('PRUEBA_B', %s), ('PRUEBA_C', %s)",
               (u["a"], u["b"], u["c"]))
    # NUEVA: del EDN A; B también la visitó, así que al cambiar la Abreviacion el crédito vivo pasa a B.
    k = _ficha(cn, P + "NUEVA", "PRUEBA_A"); _venta(cn, P + "NUEVA", "2026-12-10", 10)
    _inter(cn, k, u["a"], "2026-12-09"); _inter(cn, k, u["b"], "2026-12-08")
    # POST: interacción posterior a la venta (excepción de diciembre 2026).
    k = _ficha(cn, P + "POST", "PRUEBA_A"); _venta(cn, P + "POST", "2026-12-10", 3); _inter(cn, k, u["a"], "2026-12-15")
    # SIN: con Abreviacion pero sin interacción: va a OTROS.
    u["k_sin"] = _ficha(cn, P + "SIN", "PRUEBA_A"); _venta(cn, P + "SIN", "2026-12-11", 4)
    k = _ficha(cn, P + "ORI", "PRUEBA_A", sucursal=SUC_ORI); _venta(cn, P + "ORI", "2026-12-12", 6, sucursal=SUC_ORI)
    _inter(cn, k, u["a"], "2026-12-11")
    _ficha(cn, P + "BASE", "PRUEBA_A"); _venta(cn, P + "BASE", "2026-12-14", 7)
    cn.execute("insert into public.cuentas_base (idcliente, segmento) values (%s, 'TYCMORS')", (P + "BASE",))
    cn.execute("update public.ventas set zona = %s where idcliente like %s", (Z1, P + "%"))
    _hoy(cn, "2027-01-05")
    return cn, u


PIEZAS_A = 10 + 3 + 6


def _cerrar(cn, u):
    """Cierra. Si otra sesión tiene una escritura abierta (otras pruebas en paralelo) espera, como haría el admin."""
    for i in range(20):
        try:
            return rpc_json(cn, u["admin"], CERRAR)
        except psycopg.errors.RaiseException as e:
            if "en curso" not in str(e) or i == 19:
                raise
            time.sleep(3)


# Lo que no se congela porque no es del cierre: actividad de interacciones, embudo de expedientes y fecha de la última venta.
VIVAS = {"embudo", "interacciones", "interacciones_semana", "primeros_contactos", "primeros_contactos_semana", "datos_al", "serie"}


def _podar(x):
    if isinstance(x, dict):
        return {k: _podar(v) for k, v in x.items() if k not in VIVAS}
    return [_podar(v) for v in x] if isinstance(x, list) else x


def _dic(cn, u, edn_vivo=True) -> dict:
    """Todas las lecturas de diciembre."""
    adm, q = u["admin"], '{"anio": 2026, "mes": 12}'
    d = {
        "tablero": rpc_json(cn, u["direccion"], "select public.tablero_resumen(%s::jsonb)", (q,)),
        "tablero_zona": rpc_json(cn, adm, "select public.tablero_resumen(%s::jsonb)", (json.dumps({"anio": 2026, "mes": 12, "zona": Z1}),)),
        "desempeno": rpc_json(cn, adm, "select public.desempeno_edn(2026, 12, 12)"),
        "detalle": rpc_json(cn, adm, "select public.cuentas_nuevas_detalle(%s::jsonb)", (q,)),
        "controles": [f for f in rpc_json(cn, adm, "select public.controles_fuentes()") if (f["anio"], f["mes"]) == (2026, 12)],
        "vista": todos(cn, "select idcliente, fuente, zona, sum(unidades), sum(venta) from public.v_ventas_fuente "
                           "where anio = 2026 and mes = 12 group by 1, 2, 3 order by 1, 2, 3"),
    }
    if edn_vivo:
        d["detalle_edn"] = rpc_json(cn, u["a"], "select public.cuentas_nuevas_detalle(%s::jsonb)", (q,))
        if uno(cn, "select max(fecha) < date '2027-01-01' from public.ventas"):   # muestra el mes de la última venta
            d["tablero_edn"] = rpc_json(cn, u["a"], "select public.tablero_edn()")
    return _podar(d)


def _difs(a, b, ruta="") -> list[str]:
    """Rutas que cambiaron, sin valores."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(set(a) | set(b)) for x in _difs(a.get(k), b.get(k), f"{ruta}/{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in _difs(p, q, f"{ruta}[{i}]")]
    return [] if a == b else [ruta]


def _igual(antes, despues):
    d = _difs({k: v for k, v in antes.items() if k in despues}, despues)
    assert not d, f"cambió con el mes cerrado: {d[:15]}"


def _edn(cn, u, quien, anio, mes):
    filas = rpc_json(cn, u["admin"], "select public.desempeno_edn(%s, %s, %s)", (anio, mes, mes))
    m = next((f["mes"] for f in filas if f["id"] == str(u[quien])), None)
    return None if m is None else (m["cuentas_nuevas"], float(m["piezas"]))


def _fuentes(cn, anio, mes):
    return {k: (f, float(n)) for k, f, n in todos(
        cn, "select idcliente, fuente, sum(unidades) from public.v_ventas_fuente where anio = %s and mes = %s and idcliente like %s "
            "group by 1, 2", (anio, mes, P + "%"))}


def _abrev(cn, cuenta, valor):
    cn.execute("update public.clientes set abreviacion = %s where cuenta = %s", (valor, P + cuenta))


# ================================================================ la foto es lo que había
def test_la_foto_es_igual_al_calculo_vivo(esc):
    cn, u = esc
    vivo, previo = _dic(cn, u), rpc_json(cn, u["admin"], PREVIO)
    assert previo["impide"] is None
    r = _cerrar(cn, u)
    assert not _difs({k: previo[k] for k in r}, r)
    assert _fuentes(cn, 2026, 12) == {P + "NUEVA": ("F2", 10), P + "POST": ("F2", 3), P + "SIN": ("OTROS", 4), P + "ORI": ("F3", 6),
                                      P + "BASE": ("F1", 7)}
    assert _edn(cn, u, "a", 2026, 12) == (3, PIEZAS_A)
    # Solo cambia lo que significa "cerrado": estado, día hábil, cierre estimado = real y comparación del mes completo.
    cambia = ("cerrado_en", "cerrado", "dia_habil", "comparacion_dias", "cierre", "cierre_cuentas", "cierre_piezas", "clientes_ant",
              "clientes_ly", "clientes")
    raros = [d for d in _difs(vivo, _dic(cn, u)) if d.rsplit("/", 1)[-1] not in cambia]
    assert not raros, raros[:15]


def test_cerrado_el_cierre_estimado_es_lo_real(esc):
    cn, u = esc
    _cerrar(cn, u)
    t = _dic(cn, u)["tablero"]
    assert t["cerrado_en"] == str(uno(cn, "select public.fecha_negocio(now())"))
    assert t["dia_habil"] == t["dias_habiles"] and t["comparacion_dias"] is None
    assert t["total"]["kpi"]["cierre"] == t["total"]["kpi"]["llantas"]
    assert all(f["cierre"] == f["piezas"] for f in t["pilar"]["fuentes"])


def test_cerrado_el_tablero_del_edn_tambien_es_mes_completo(esc):
    """Igual que tablero_resumen: con el mes cerrado, el día hábil ya no depende de la última venta cargada."""
    cn, u = esc
    cn.execute("delete from public.ventas where fecha > '2026-12-15'")
    _cerrar(cn, u)
    d = rpc_json(cn, u["a"], "select public.tablero_edn()")
    assert d["dia_habil"] == d["dias_habiles"]


# ================================================================ aceptación: diciembre no cambia, enero sí
def test_cambiar_la_abreviacion_no_mueve_diciembre_pero_si_enero(esc):
    cn, u = esc
    _cerrar(cn, u)
    antes = _dic(cn, u)
    _abrev(cn, "NUEVA", "PRUEBA_B")
    _igual(antes, _dic(cn, u))
    # Enero abierto: la misma cuenta compra 5 más.
    _venta(cn, P + "NUEVA", "2027-01-04", 5)
    assert _edn(cn, u, "b", 2027, 1) == (0, 5) and _edn(cn, u, "a", 2027, 1) == (0, 0)
    assert _edn(cn, u, "a", 2026, 12) == (3, PIEZAS_A) and _edn(cn, u, "b", 2026, 12) == (0, 0)
    assert float(rpc_json(cn, u["b"], "select public.tablero_edn()")["piezas_nuevas"]) == 5
    assert float(rpc_json(cn, u["a"], "select public.tablero_edn()")["piezas_nuevas"]) == 0
    assert _fuentes(cn, 2027, 1) == {P + "NUEVA": ("F2", 5)}
    # Con la Abreviacion de alguien que nunca la visitó: enero pasa a OTROS y diciembre sigue en F2.
    _abrev(cn, "NUEVA", "PRUEBA_C")
    assert _fuentes(cn, 2027, 1) == {P + "NUEVA": ("OTROS", 5)}
    assert _fuentes(cn, 2026, 12)[P + "NUEVA"] == ("F2", 10)
    ene = rpc_json(cn, u["direccion"], "select public.tablero_resumen('{\"anio\": 2027, \"mes\": 1}'::jsonb)")
    f2 = next(f for f in ene["pilar"]["fuentes"] if f["fuente"] == "F2")
    assert float(f2["piezas"]) == 0 and float(ene["pilar"]["otros"]["piezas"]) == 5 and ene["cerrado_en"] is None
    ctl = next(f for f in rpc_json(cn, u["admin"], "select public.controles_fuentes()") if (f["anio"], f["mes"]) == (2027, 1))
    assert (float(ctl["F2"]), float(ctl["OTROS"]), ctl["cerrado"]) == (0, 5, False)
    _igual(antes, _dic(cn, u))


def test_sin_cerrar_el_mismo_cambio_si_mueve_diciembre(esc):
    """Contraprueba: el escenario distingue foto de cálculo vivo."""
    cn, u = esc
    _abrev(cn, "NUEVA", "PRUEBA_B")
    assert _edn(cn, u, "a", 2026, 12) == (2, 9) and _edn(cn, u, "b", 2026, 12) == (1, 10)


def test_el_nuevo_edn_no_ve_la_cuenta_en_diciembre(esc):
    cn, u = esc
    _cerrar(cn, u)
    _abrev(cn, "NUEVA", "PRUEBA_B")
    q = "select public.cuentas_nuevas_detalle('{\"anio\": 2026, \"mes\": 12}'::jsonb)"
    cuentas = lambda r: {f["cuenta"] for f in rpc_json(cn, u[r], q)["filas"]}  # noqa: E731
    assert P + "NUEVA" in cuentas("a") and cuentas("b") == set()


def test_baja_del_edn_no_mueve_diciembre(esc):
    cn, u = esc
    _cerrar(cn, u)
    antes = _dic(cn, u, edn_vivo=False)
    cn.execute("update public.perfiles set activo = false where id = %s", (u["a"],))
    _igual(antes, _dic(cn, u, edn_vivo=False))
    assert _edn(cn, u, "a", 2026, 12) == (3, PIEZAS_A)     # sigue apareciendo en el mes cerrado
    _venta(cn, P + "NUEVA", "2027-01-04", 5)
    assert _fuentes(cn, 2027, 1) == {P + "NUEVA": ("OTROS", 5)} and _edn(cn, u, "a", 2027, 1) is None


def test_interaccion_capturada_despues_del_cierre(esc):
    """Una interacción posterior a la compra solo cuenta si se capturó antes de cerrar: después, ni diciembre ni enero cambian."""
    cn, u = esc
    _cerrar(cn, u)
    antes = _dic(cn, u)
    cn.execute("insert into public.interacciones (cuenta_id, usuario_id, fecha, tipo, resultado, creado_en) "
               "values (%s, %s, '2026-12-28', 'presencial', 'sin_contacto', now() + interval '1 minute')", (u["k_sin"], u["a"]))
    _igual(antes, _dic(cn, u))
    _venta(cn, P + "SIN", "2027-01-04", 8)
    _venta(cn, P + "POST", "2027-01-04", 2)                # ganó su crédito por la excepción antes del cierre: lo conserva
    assert _fuentes(cn, 2027, 1) == {P + "SIN": ("OTROS", 8), P + "POST": ("F2", 2)}
    assert _edn(cn, u, "a", 2027, 1) == (0, 2) and _edn(cn, u, "a", 2026, 12) == (3, PIEZAS_A)
    assert _fuentes(cn, 2026, 12)[P + "SIN"] == ("OTROS", 4)
    # Al reabrir, la excepción vuelve a valer y la cuenta gana su crédito.
    como_uno(cn, u["admin"], REABRIR, ("PRUEBA_SQL",))
    assert _fuentes(cn, 2026, 12)[P + "SIN"] == ("F2", 4) and _fuentes(cn, 2027, 1)[P + "SIN"] == ("F2", 8)


def test_congelar_la_base_y_cambiar_zona_no_mueven_diciembre(esc):
    cn, u = esc
    _cerrar(cn, u)
    antes = _dic(cn, u)
    _venta(cn, P + "NUEVA", "2026-11-10", 2)               # venta tardía de noviembre: ahora sería cuenta base
    rpc_json(cn, u["admin"], "select public.congelar_base()")
    cn.execute("update public.ventas set zona = %s where idcliente like %s", (Z2, P + "%"))
    base = {r[0] for r in todos(cn, "select idcliente from public.cuentas_base where idcliente like %s", (P + "%",))}
    assert base == {P + "NUEVA"}                            # la base sí cambió (BASE salió, NUEVA entró)
    despues = _dic(cn, u)
    # Noviembre abierto: la comparación contra el mes anterior y las series de meses abiertos sí ven la venta tardía.
    ajenas = ("/anterior/", "/clientes_ant", "/llantas_ant", "/meses[")
    raros = [d for d in _difs(antes, despues) if not any(a in d for a in ajenas)]
    assert not raros, raros[:15]
    assert _fuentes(cn, 2026, 12)[P + "BASE"] == ("F1", 7) and _fuentes(cn, 2026, 12)[P + "NUEVA"] == ("F2", 10)


# ================================================================ qué no se puede cerrar
@pytest.mark.parametrize("hoy, anio, mes, mensaje", [
    ("2026-12-31", 2026, 12, "CRM: El mes aún no termina"),
    ("2027-01-05", 2027, 1, "CRM: El mes aún no termina"),
    ("2027-03-05", 2027, 2, "CRM: El mes no tiene ventas cargadas"),
    ("2027-01-05", 2026, 11, "CRM: Se cierra desde el inicio"),
    ("2027-01-05", 2025, 12, "CRM: Se cierra desde el inicio"),
    ("2027-01-05", 2026, 13, "CRM: Mes no válido"),
    ("2027-01-05", 2026, 0, "CRM: Mes no válido"),
    ("2027-01-05", None, 12, "CRM: Mes no válido"),
    ("2027-01-05", 2026, None, "CRM: Mes no válido"),
])
def test_no_se_cierra(esc, hoy, anio, mes, mensaje):
    cn, u = esc
    _hoy(cn, hoy)
    falla(cn, u["admin"], "select public.cerrar_mes(%s::int, %s::int)", (anio, mes), match=mensaje)
    assert uno(cn, "select count(*) from public.cierres_mes") == 0 == uno(cn, "select count(*) from public.cierres_bitacora")


def test_se_cierra_desde_el_dia_1_y_no_dos_veces(esc):
    cn, u = esc
    _hoy(cn, "2027-01-01")
    _cerrar(cn, u)
    foto = uno(cn, "select count(*) from public.cierres_ventas")
    falla(cn, u["admin"], CERRAR, match="CRM: El mes ya está cerrado")
    assert uno(cn, "select count(*) from public.cierres_ventas") == foto > 0
    assert uno(cn, "select count(*) from public.cierres_bitacora") == 1


# ================================================================ reabrir
@pytest.mark.parametrize("motivo", [None, "", "   ", "\n\t "])
def test_reabrir_sin_motivo_falla(esc, motivo):
    cn, u = esc
    _cerrar(cn, u)
    falla(cn, u["admin"], REABRIR, (motivo,), match="CRM: Escribe el motivo")
    assert uno(cn, "select public._mes_cerrado(2026, 12)") is True


def test_reabrir_limites(esc):
    cn, u = esc
    falla(cn, u["admin"], REABRIR, ("PRUEBA",), match="CRM: El mes no está cerrado")
    _cerrar(cn, u)
    falla(cn, u["admin"], REABRIR, ("x" * 501,), match="CRM: El motivo es demasiado largo")
    falla(cn, u["admin"], "select public.reabrir_mes(null, null, 'PRUEBA')", match="CRM: El mes no está cerrado")


def test_reabrir_borra_la_foto_vuelve_a_vivo_y_queda_en_bitacora(esc):
    cn, u = esc
    cierre = _cerrar(cn, u)
    _abrev(cn, "NUEVA", "PRUEBA_B")
    como_uno(cn, u["admin"], REABRIR, ("  PRUEBA_SQL motivo  ",))
    for t in ("cierres_ventas", "cierres_cuentas"):
        assert uno(cn, f"select count(*) from public.{t}") == 0
    assert _edn(cn, u, "a", 2026, 12) == (2, 9) and _edn(cn, u, "b", 2026, 12) == (1, 10)     # cálculo vivo
    bit = todos(cn, "select accion, usuario_id, motivo, resumen from public.cierres_bitacora order by id")
    assert [(b[0], b[1], b[2]) for b in bit] == [("cerrar", u["admin"], None), ("reabrir", u["admin"], "PRUEBA_SQL motivo")]
    assert not _difs(bit[1][3], cierre) and not _difs(bit[0][3], cierre)   # la cifra que vio Dirección no se pierde
    fila = next(c for c in rpc_json(cn, u["admin"], LISTA) if (c["anio"], c["mes"]) == (2026, 12))
    assert (fila["estado"], fila["reabierto_por"], fila["motivo"], fila["impide"]) == ("abierto", QUIEN, "PRUEBA_SQL motivo", None)
    # Se puede volver a cerrar, ahora con el crédito de B.
    _cerrar(cn, u)
    assert _edn(cn, u, "b", 2026, 12) == (1, 10)
    fila = next(c for c in rpc_json(cn, u["admin"], LISTA) if (c["anio"], c["mes"]) == (2026, 12))
    assert (fila["estado"], fila["cerrado_por"], fila["motivo"], fila["reabierto_en"]) == ("cerrado", QUIEN, None, None)
    assert uno(cn, "select count(*) from public.cierres_bitacora") == 3


# ================================================================ permisos
@pytest.mark.parametrize("rol", NO_ADMIN + ["admin de baja"])
def test_un_no_admin_no_cierra_ni_reabre_ni_ve_los_cierres(esc, rol):
    cn, u = esc
    uid = u.get(rol) or crear_usuario(cn, "admin", nombre="PRUEBA_SQL baja", activo=False)
    for sql in (CERRAR, PREVIO, LISTA, REABRIR.replace("%s", "'PRUEBA'")):
        falla(cn, uid, sql, match=SOLO_ADMIN)
    _cerrar(cn, u)
    for sql in (PREVIO, LISTA, REABRIR.replace("%s", "'PRUEBA'")):
        falla(cn, uid, sql, match=SOLO_ADMIN)
    assert uno(cn, "select public._mes_cerrado(2026, 12)") is True
    assert como_uno(cn, uid, "select count(*) from public.cierres_bitacora") == 0
    assert como_uno(cn, uid, "select count(anio) from public.cierres_mes") == (0 if rol == "admin de baja" else 1)
    if rol != "admin de baja":
        assert rpc_json(cn, uid, "select public.controles_fuentes()") is None


def test_nadie_lee_la_foto_directo_ni_escribe(esc):
    cn, u = esc
    _cerrar(cn, u)
    for rol in ROLES:
        for t in ("cierres_ventas", "cierres_cuentas"):
            falla(cn, u[rol], f"select 1 from public.{t} limit 1", exc=INSUF)
        for col in ("cerrado_por", "reabierto_por", "reabierto_en", "motivo", "*"):
            falla(cn, u[rol], f"select {col} from public.cierres_mes", exc=INSUF)
        for t in TABLAS:
            falla(cn, u[rol], f"insert into public.{t} (anio, mes) values (2026, 12)", exc=INSUF)
            falla(cn, u[rol], f"update public.{t} set anio = 2027", exc=INSUF)
            falla(cn, u[rol], f"delete from public.{t}", exc=INSUF)
        falla(cn, u[rol], "select 1 from public.v_ventas_fuente limit 1", exc=INSUF)
    assert como_uno(cn, u["admin"], "select count(*) from public.cierres_bitacora") == 1


def test_anon_no_alcanza_nada(esc):
    cn, u = esc
    _cerrar(cn, u)
    for t in TABLAS:
        falla(cn, None, f"select anio from public.{t} limit 1", exc=INSUF, rol_pg="anon")
        falla(cn, None, f"delete from public.{t}", exc=INSUF, rol_pg="anon")
    for sql in (CERRAR, PREVIO, LISTA, REABRIR.replace("%s", "'PRUEBA'"), "select public._mes_cerrado(2026, 12)"):
        falla(cn, None, sql, exc=INSUF, rol_pg="anon")


def test_service_role_solo_lee(esc):
    """El cargador pregunta qué meses están cerrados; no cierra, reabre ni toca la foto."""
    cn, u = esc
    _cerrar(cn, u)
    assert como_uno(cn, None, "select count(*) from public.cierres_mes where estado = 'cerrado'", rol_pg="service_role") == 1
    for t in TABLAS:
        falla(cn, None, f"delete from public.{t}", exc=INSUF, rol_pg="service_role")
    for sql in (CERRAR, REABRIR.replace("%s", "'PRUEBA'")):
        falla(cn, None, sql, rol_pg="service_role")
    assert uno(cn, "select public._mes_cerrado(2026, 12)") is True


@pytest.mark.parametrize("firma", [
    "_cuentas_nuevas_mes_vivo(int, int)", "_cuentas_nuevas_mes(int, int)", "_creditos_edn()", "_edn_asignado(int, int, text, text)",
    "_cargar_cuentas_nuevas()", "_piezas_edn(uuid, int, int)", "_resumen_cierre(int, int)", "_exigir_admin_cierre()", "_impide_cierre(int, int)"])
def test_internas_sin_acceso(tx, firma):
    for r in ("anon", "authenticated"):
        assert uno(tx, "select has_function_privilege(%s, %s::regprocedure, 'execute')", (r, f"public.{firma}")) is False, r


@pytest.mark.parametrize("rol", ROLES)
def test_el_margen_y_quien_cerro_no_se_filtran(esc, rol):
    """D-25 con el mes cerrado (la foto lleva utilidad) y después de reabrir."""
    cn, u = esc
    _cerrar(cn, u)
    q = ("'{\"anio\": 2026, \"mes\": 12}'::jsonb",)
    for paso in ("cerrado", "abierto"):
        salidas = [rpc_json(cn, u[rol], f"select public.tablero_resumen({q[0]})"), rpc_json(cn, u[rol], "select public.desempeno_edn(2026, 12, 12)"),
                   rpc_json(cn, u[rol], "select public.tablero_edn()")]
        if rol in ROLES_MARGEN + ["edn"]:
            salidas.append(rpc_json(cn, u[rol], f"select public.cuentas_nuevas_detalle({q[0]})"))
        else:
            falla(cn, u[rol], f"select public.cuentas_nuevas_detalle({q[0]})", match="CRM: no tienes acceso")
        sensibles = llaves_recursivas(salidas) & LLAVES_SENSIBLES
        assert bool(sensibles) is (rol in ROLES_MARGEN), sensibles
        txt = json.dumps(salidas, default=str)
        assert QUIEN not in txt and str(u["admin"]) not in txt and "PRUEBA_SQL secreto" not in txt
        if paso == "cerrado":
            como_uno(cn, u["admin"], REABRIR, ("PRUEBA_SQL secreto",))


# ================================================================ cargar ventas de un mes cerrado
def _fila(idc, unidades):
    return {"fecha": "2026-12-15", "anio": 2026, "mes": 12, "idcliente": idc, "cliente": "PRUEBA_SQL cliente", "segmento": "TYCMORS",
            "subsegmento": "GRANDES TRANSPORTISTAS", "linea_negocio": "LlantaCamion", "sucursal": SUC1, "venta": 1000,
            "utilidad_bruta": 100, "unidades": unidades}


def _lista_dic(cn, u):
    return next(c for c in rpc_json(cn, u["admin"], LISTA) if (c["anio"], c["mes"]) == (2026, 12))


def test_cargar_un_mes_cerrado_pide_aceptar_y_no_cambia_la_foto(esc):
    cn, u = esc
    adm = u["admin"]
    c = iniciar(cn, adm)
    lote(cn, adm, c, [_fila(P + "NUEVA", 1), _fila(P + "OTRA", 2)])
    assert rpc_json(cn, adm, "select public.carga_resumen(%s)", (c,))["meses"][0]["cerrado"] is False
    _cerrar(cn, u)
    antes, n = _dic(cn, u), uno(cn, "select count(*) from public.ventas where anio = 2026 and mes = 12")
    assert rpc_json(cn, adm, "select public.carga_resumen(%s)", (c,))["meses"][0]["cerrado"] is True
    assert _lista_dic(cn, u)["ventas_distintas"] is False
    for extra in ("", ", false", ", null"):
        falla(cn, adm, f"select public.carga_confirmar_mes(%s, 2026, 12{extra})", (c,), match="CRM: 2026-12 está cerrado")
    assert uno(cn, "select count(*) from public.ventas where anio = 2026 and mes = 12") == n
    assert como_uno(cn, adm, "select public.carga_confirmar_mes(%s, 2026, 12, true)", (c,)) == 2
    assert uno(cn, "select sum(unidades) from public.ventas where anio = 2026 and mes = 12") == 3
    despues = _dic(cn, u)
    for d in (antes, despues):
        d["tablero_edn"].pop("dia_habil")                   # tiene su propia prueba
    _igual(antes, despues)
    assert _lista_dic(cn, u)["ventas_distintas"] is True
    como_uno(cn, adm, REABRIR, ("PRUEBA_SQL recarga",))
    assert set(_fuentes(cn, 2026, 12)) == {P + "NUEVA", P + "OTRA"} and _lista_dic(cn, u)["ventas_distintas"] is False


@pytest.mark.parametrize("cambio, distintas", [
    ("venta = venta + 1", True), ("utilidad_bruta = utilidad_bruta + 1", True), ("unidades = unidades + 1", True), ("zona = zona", False)])
def test_ventas_distintas_compara_piezas_venta_y_utilidad(esc, cambio, distintas):
    cn, u = esc
    _cerrar(cn, u)
    cn.execute(f"update public.ventas set {cambio} where idcliente = %s and anio = 2026 and mes = 12", (P + "NUEVA",))
    assert _lista_dic(cn, u)["ventas_distintas"] is distintas


def test_ventas_distintas_compara_renglones(esc):
    cn, u = esc
    _cerrar(cn, u)
    cn.execute("insert into public.ventas (fecha, anio, mes, idcliente, linea_negocio, unidades, venta, utilidad_bruta) "
               "values ('2026-12-10', 2026, 12, %s, 'LlantaCamion', 0, 0, 0)", (P + "CERO",))
    assert _lista_dic(cn, u)["ventas_distintas"] is True


def test_un_mes_abierto_no_pide_aceptar(esc):
    cn, u = esc
    _cerrar(cn, u)
    c = iniciar(cn, u["admin"])
    lote(cn, u["admin"], c, [{**_fila(P + "NUEVA", 5), "fecha": "2027-01-04", "anio": 2027, "mes": 1}])
    assert como_uno(cn, u["admin"], "select public.carga_confirmar_mes(%s, 2027, 1)", (c,)) == 1


# ================================================================ dos sesiones a la vez
@pytest.fixture()
def otra(esc):
    """Segunda conexión a dev, en una transacción que siempre se revierte."""
    with psycopg.connect(os.environ["DB_URL_DEV"], connect_timeout=15) as cn2:
        cn2.execute("set local lock_timeout = '3s'")
        yield cn2
        cn2.rollback()


@pytest.mark.parametrize("tabla", ["ventas", "clientes", "interacciones", "cuentas", "cuentas_base", "edn_abreviacion", "perfiles"])
def test_con_una_captura_en_curso_no_se_cierra(esc, otra, tabla):
    """Una escritura abierta (aunque no toque renglones) detiene el cierre con un mensaje claro y sin dejar nada a medias."""
    cn, u = esc
    otra.execute(f"delete from public.{tabla} where false")
    t = time.time()
    falla(cn, u["admin"], CERRAR, match="CRM: Hay una carga o una captura en curso")
    assert 0.8 < time.time() - t < 7  # 1 s por tabla; la API corta a los 8
    assert uno(cn, "select count(*) from public.cierres_mes") == 0
    otra.rollback()
    _cerrar(cn, u)                                          # al terminar la captura ya se puede


def test_mientras_se_cierra_nadie_escribe_y_se_puede_leer(esc, otra):
    cn, u = esc
    _cerrar(cn, u)
    for sql in ("delete from public.ventas where false", "update public.clientes set zona = zona where false",
                "delete from public.interacciones where false"):
        with pytest.raises(psycopg.errors.LockNotAvailable), otra.transaction():
            otra.execute(sql)
    assert otra.execute("select count(*) from (select 1 from public.ventas limit 1) t").fetchone()[0] == 1


# ================================================================ idempotencia
def test_aplicar_0031_dos_veces_no_pierde_la_foto(esc):
    cn, u = esc
    _cerrar(cn, u)
    antes = _dic(cn, u)
    fotos = lambda: [uno(cn, f"select md5(string_agg(t::text, '|' order by t::text)) from public.{t} t") for t in TABLAS]  # noqa: E731
    f = fotos()
    sql = (MIGRACIONES / "0031_c05_cerrar_mes.sql").read_text(encoding="utf-8")
    for _ in range(2):
        cn.execute(sql)
    assert fotos() == f
    _igual(antes, _dic(cn, u))
    assert uno(cn, "select count(*) from pg_proc where proname = 'carga_confirmar_mes'") == 1
    falla(cn, u["edn"], CERRAR, match=SOLO_ADMIN)
    falla(cn, None, LISTA, exc=INSUF, rol_pg="anon")


# ================================================================ scripts/cargar_datos.py
import cargar_datos as cd  # noqa: E402  (la ruta la agrega test_c03_e6_cargador)


class _Rest:
    """REST simulado: diciembre 2026 cerrado; anota lo que se borraría o escribiría."""

    def __init__(self):
        self.hecho = []

    def _r(self, metodo, ruta, **_):
        assert (metodo, ruta) == ("GET", "cierres_mes?select=anio,mes&estado=eq.cerrado")
        return type("R", (), {"json": staticmethod(lambda: [{"anio": 2026, "mes": 12}])})()

    def insertar_uno(self, tabla, fila):
        self.hecho.append(("insertar_uno", (tabla,)))
        return {"id": 1}

    def __getattr__(self, nombre):
        return lambda *a, **k: self.hecho.append((nombre, a))


def _responde(monkeypatch, texto):
    preguntas = []

    def falso(p=""):
        preguntas.append(p)
        if texto is EOFError:
            raise EOFError
        return texto
    monkeypatch.setattr(builtins, "input", falso)
    return preguntas


DOS_MESES = [(2026, 11), (2026, 12), (2027, 1)]


def test_script_frase_correcta_sigue(monkeypatch, capsys):
    p = _responde(monkeypatch, "  CARGAR 2026-12 ")
    assert cd.Carga(_Rest(), "dev").sin_confirmar(DOS_MESES) == set()
    assert len(p) == 1 and "CARGAR 2026-12" in p[0]
    assert "el mes está cerrado; la foto no cambia hasta reabrirlo" in capsys.readouterr().out


@pytest.mark.parametrize("texto", ["", "cargar 2026-12", "CARGAR 2026-11", "si", EOFError])
def test_script_frase_incorrecta_o_eof_devuelve_el_mes(monkeypatch, capsys, texto):
    _responde(monkeypatch, texto)
    assert cd.Carga(_Rest(), "dev").sin_confirmar(DOS_MESES) == {(2026, 12)}
    assert "OMITIDO: no se tocaron las ventas de 2026-12" in capsys.readouterr().out


@pytest.mark.parametrize("texto, tocados", [("no", [1]), (EOFError, [1]), ("CARGAR 2026-12", [1, 12])])
def test_script_ventas_omite_solo_el_mes_no_confirmado(monkeypatch, tmp_path, texto, tocados):
    _responde(monkeypatch, texto)
    rest = _Rest()
    archivo = ventas_xlsx(tmp_path / "PRUEBA_VENTAS.xlsx", _filas(2026, 12) + _filas(2027, 1))
    todas = cd.Carga(rest, "dev").ventas([archivo])
    borrados = sorted(a[1] for f, a in rest.hecho if f == "borrar")
    assert borrados == sorted(f"anio=eq.{2026 if m == 12 else 2027}&mes=eq.{m}" for m in tocados)
    metidos = [x for f, a in rest.hecho if f == "insertar" and a[0] == "ventas" for x in a[1]]
    assert sorted({x["mes"] for x in metidos}) == tocados == sorted({x["mes"] for x in todas}) and len(metidos) == 2 * len(tocados)


def test_script_archivo_solo_del_mes_omitido_no_toca_nada_y_sigue(monkeypatch, tmp_path):
    _responde(monkeypatch, EOFError)
    rest = _Rest()
    a = ventas_xlsx(tmp_path / "PRUEBA_DIC.xlsx", _filas(2026, 12))
    b = ventas_xlsx(tmp_path / "PRUEBA_ENE.xlsx", _filas(2027, 1))
    cd.Carga(rest, "dev").ventas([a])
    assert rest.hecho == []
    assert {x["mes"] for x in cd.Carga(rest, "dev").ventas([a, b])} == {1}


def test_script_mes_abierto_y_en_seco_no_preguntan(monkeypatch):
    p = _responde(monkeypatch, EOFError)
    assert cd.Carga(_Rest(), "dev").sin_confirmar([(2027, 1)]) == set()
    assert cd.Carga(cd.SinBase(), "seco").sin_confirmar([(2026, 12)]) == set()
    assert p == []
