"""Utilerías para las pruebas de SQL, RLS y reglas de negocio (C-01).

Todo dato es sintético, con prefijo PRUEBA_, y vive dentro de la transacción del fixture `tx`
(conftest.py), que siempre se revierte. Las fechas se construyen en SQL relativas a `public.hoy_negocio()`
(el día del negocio, D-85), nunca en Python.

Patrón de errores esperados: `pytest.raises` va AFUERA del bloque `como(...)`. Así el error sale del
bloque, `como` revierte su savepoint y la transacción externa sigue sana. (Si el `pytest.raises` se
pone adentro, `como` intenta `reset role` en una transacción abortada y falla.) Las utilerías
`falla()` y `falla_su()` encapsulan ese patrón.
"""
from __future__ import annotations

import atexit
import importlib.util
import json
import os
import re
import uuid
from pathlib import Path

import psycopg
import psycopg.errors
import pytest
import sys as _sys, pathlib as _pl
_sys.path.insert(0, str(_pl.Path(__file__).resolve().parents[1] / "scripts"))
from comun import ref_de_db_url, REF_DEV  # noqa: E402

# Reutiliza crear_usuario y como de conftest.py sin importarlo por nombre (tests/e2e también tiene
# un conftest.py y el nombre "conftest" puede chocar en sys.modules).
_spec = importlib.util.spec_from_file_location("_conftest_raiz_sql", Path(__file__).with_name("conftest.py"))
_cf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_cf)
crear_usuario = _cf.crear_usuario
como = _cf.como

_conexion: dict = {"cn": None, "error": None}


@pytest.fixture(scope="session")
def db():
    """Igual que `db` de conftest.py, pero si la base de dev no acepta conexión, SALTA (no da error).

    Se importa en cada módulo de prueba SQL (`from utilerias_sql import db`) y así sobreescribe al de
    conftest solo para esos módulos. El motivo del salto no incluye el mensaje del driver para no
    exponer host ni usuario. Una sola conexión por sesión.
    """
    url = os.environ.get("DB_URL_DEV")
    if not url:
        pytest.skip("Sin DB_URL_DEV en el entorno")
    if _conexion["error"]:
        pytest.skip(f"La base de dev no acepta conexión ({_conexion['error']})")
    if _conexion["cn"] is None or _conexion["cn"].closed:
        try:
            if ref_de_db_url(url) != REF_DEV:
                pytest.exit("DB_URL_DEV no apunta al proyecto de desarrollo: no se corren pruebas contra esa base.", returncode=3)
            _conexion["cn"] = psycopg.connect(url, autocommit=True, connect_timeout=15)
        except psycopg.Error as e:
            _conexion["error"] = type(e).__name__
            pytest.skip(f"La base de dev no acepta conexión ({_conexion['error']})")
        atexit.register(_conexion["cn"].close)
    yield _conexion["cn"]


RAIZ = Path(__file__).resolve().parent.parent
MIGRACIONES = RAIZ / "supabase" / "migraciones"

ROLES = ["admin", "direccion", "comercial", "puente", "negociacion", "edn", "coord_ca"]
ROLES_MARGEN = ["admin", "direccion", "comercial", "puente"]

Z1, Z2 = "PRUEBA_SQL_Z1", "PRUEBA_SQL_Z2"  # distintas de las e2e (PRUEBA_Z1/Z2), que persisten
SUC1, SUC2 = "PRUEBA_SQL_SUC1", "PRUEBA_SQL_SUC2"
CIUDAD1, CIUDAD2 = "PRUEBA_SQL_CIUDAD1", "PRUEBA_SQL_CIUDAD2"
GRANDES = "GRANDES TRANSPORTISTAS"
MACRO = "MACRO TRANSPORTISTAS"
MEDIANOS = "MEDIANOS TRANSPORTISTAS"
PEQUENOS = "PEQUEÑOS TRANSPORTISTAS"
HOMBRES = "HOMBRES CAMION"

# Llaves que un rol sin margen nunca debe recibir (D-25).
LLAVES_SENSIBLES = {"margen_pct", "saldo_total", "saldo_vencido", "saldo_vigente", "utilidad_bruta", "utilidad", "margen_objetivo"}

INSUF = psycopg.errors.InsufficientPrivilege
RAISE = psycopg.errors.RaiseException


# ---------------------------------------------------------------- consultas
def uno(cn, sql: str, params=None):
    """Primera columna del primer renglón (o None)."""
    fila = cn.execute(sql, params).fetchone()
    return None if fila is None else fila[0]


def todos(cn, sql: str, params=None) -> list[tuple]:
    return cn.execute(sql, params).fetchall()


def como_uno(cn, uid, sql: str, params=None, rol_pg: str = "authenticated"):
    """Ejecuta como usuario de la app y regresa la primera columna del primer renglón."""
    with como(cn, uid, rol_pg):
        return uno(cn, sql, params)


def como_todos(cn, uid, sql: str, params=None, rol_pg: str = "authenticated") -> list[tuple]:
    with como(cn, uid, rol_pg):
        return todos(cn, sql, params)


def como_filas(cn, uid, sql: str, params=None, rol_pg: str = "authenticated") -> int:
    """rowcount de una sentencia (UPDATE/DELETE) ejecutada como usuario de la app."""
    with como(cn, uid, rol_pg):
        return cn.execute(sql, params).rowcount


def falla(cn, uid, sql: str, params=None, exc=psycopg.Error, match: str | None = None, rol_pg: str = "authenticated"):
    """Verifica que la sentencia falle como usuario de la app (cada expectativa en su propio savepoint)."""
    with pytest.raises(exc, match=match) as info:
        with como(cn, uid, rol_pg):
            cn.execute(sql, params)
    return info.value


def falla_su(cn, sql: str, params=None, exc=psycopg.Error, match: str | None = None):
    """Verifica que la sentencia falle como superusuario, sin abortar la transacción externa."""
    with pytest.raises(exc, match=match) as info:
        with cn.transaction():
            cn.execute(sql, params)
    return info.value


def llaves_recursivas(obj) -> set[str]:
    """Todas las llaves de un JSON (dict/list anidados)."""
    if isinstance(obj, str) and obj[:1] in ("{", "["):
        obj = json.loads(obj)
    out: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(k)
            out |= llaves_recursivas(v)
    elif isinstance(obj, list):
        for v in obj:
            out |= llaves_recursivas(v)
    return out


def leer_migraciones() -> list[tuple[str, str]]:
    return [(p.name, p.read_text(encoding="utf-8")) for p in sorted(MIGRACIONES.glob("*.sql"))]


# ---------------------------------------------------------------- datos sintéticos
def crear_zonas(cn) -> None:
    cn.execute("insert into public.zonas (zona, nombre) values (%s, 'PRUEBA zona 1'), (%s, 'PRUEBA zona 2')", (Z1, Z2))
    cn.execute("insert into public.sucursales (sucursal, ciudad, en_proyecto, zona) values "
               "(%s, %s, true, %s), (%s, %s, true, %s)", (SUC1, CIUDAD1, Z1, SUC2, CIUDAD2, Z2))


def crear_cliente(cn, id_crm: str, cuenta: str, sucursal: str = SUC1, subsegmento: str = GRANDES,
                  segmento: str = "TYCMORS", saldo_vencido: float = 1500.0, camiones: int = 40) -> str:
    cn.execute(
        "insert into public.clientes (id_crm, cuenta, cliente, rfc, segmento, subsegmento, sucursal, status, "
        " poblacion, camiones, parque_vehicular, saldo_vigente, saldo_vencido, saldo_total) "
        "values (%s, %s, %s, %s, %s, %s, %s, 'ACTIVO', 'PRUEBA_POBLACION', %s, %s, 1000, %s, 1000 + %s)",
        (id_crm, cuenta, f"{id_crm} EMPRESA", f"PRU{id_crm[-4:]}", segmento, subsegmento, sucursal,
         camiones, camiones, saldo_vencido, saldo_vencido))
    return id_crm


def crear_contacto(cn, cuenta: str, nombre: str, folio: str) -> None:
    cn.execute("insert into public.contactos_crm (sisflota_folio, cont_folio, cuenta, contacto, puesto, celular) "
               "values (%s, %s, %s, %s, 'PRUEBA_PUESTO', '5500000000')", (f"PRUEBA_SF_{folio}", folio, cuenta, nombre))


def crear_prospecto(cn, empresa: str, ciudad: str = CIUDAD1, subsegmento: str = GRANDES, en_top: bool = False,
                    lugar_top: int | None = None, tipo: str = "Prospecto", idcliente: str | None = None,
                    unidades: int | None = 25) -> uuid.UUID:
    return uno(cn,
               "insert into public.prospectos (empresa, ciudad, subsegmento_estimado, en_top, lugar_top, tipo, "
               " idcliente, unidades, origen) values (%s, %s, %s, %s, %s, %s, %s, %s, 'evergreen') returning id",
               (empresa, ciudad, subsegmento, en_top, lugar_top, tipo, idcliente, unidades))


def crear_venta(cn, idcliente: str, dias: int, unidades: float = 10, venta: float = 10000, utilidad: float = 1500,
                subsegmento: str = GRANDES, segmento: str = "TYCMORS", linea: str = "LlantaCamion",
                sucursal: str = SUC1, producto: str | None = None) -> None:
    """Venta sintética en la fecha public.hoy_negocio() + dias (dias negativo = pasado)."""
    cn.execute(
        "insert into public.ventas (fecha, anio, mes, idcliente, cliente, segmento, subsegmento, linea_negocio, "
        " producto, sucursal, venta, utilidad_bruta, unidades) "
        "select d, extract(year from d)::int, extract(month from d)::int, %s, 'PRUEBA cliente', %s, %s, %s, %s, %s, "
        " %s, %s, %s from (select public.hoy_negocio() + %s::int as d) x",
        (idcliente, segmento, subsegmento, linea, producto, sucursal, venta, utilidad, unidades, dias))


def crear_venta_en(cn, idcliente: str, anio: int, mes: int, dia: int, **kw) -> None:
    """Venta sintética en una fecha fija (anio, mes, dia)."""
    unidades = kw.get("unidades", 10)
    cn.execute(
        "insert into public.ventas (fecha, anio, mes, idcliente, cliente, segmento, subsegmento, linea_negocio, "
        " sucursal, venta, utilidad_bruta, unidades) "
        "values (make_date(%s, %s, %s), %s, %s, %s, 'PRUEBA cliente', %s, %s, %s, %s, %s, %s, %s)",
        (anio, mes, dia, anio, mes, idcliente, kw.get("segmento", "TYCMORS"), kw.get("subsegmento", GRANDES),
         kw.get("linea", "LlantaCamion"), kw.get("sucursal", SUC1), kw.get("venta", 10000), kw.get("utilidad", 1500),
         unidades))


def crear_hist(cn, idcliente: str, anio_rel: int, mes: int, venta: float, subsegmento: str = GRANDES,
               sucursal: str = SUC1) -> None:
    """Renglón de ventas_hist_mensual en el año extract(year from public.hoy_negocio()) + anio_rel."""
    cn.execute(
        "insert into public.ventas_hist_mensual (idcliente, cliente, subsegmento, linea_negocio, sucursal, anio, mes, "
        " venta, utilidad_bruta, piezas) "
        "values (%s, 'PRUEBA cliente', %s, 'LlantaCamion', %s, extract(year from public.hoy_negocio())::int + %s, %s, %s, %s, 10)",
        (idcliente, subsegmento, sucursal, anio_rel, mes, venta, venta * 0.15))


def crear_cuenta(cn, nombre: str, zona: str | None = Z1, edn_id=None, subsegmento: str | None = GRANDES,
                 id_crm: str | None = None, creado_por=None, unidades: int | None = 30,
                 ciudad: str | None = CIUDAD1) -> uuid.UUID:
    """Cuenta operativa insertada como superusuario (sin pasar por registrar_interaccion)."""
    prospecto = None if id_crm else uuid.uuid4()
    return uno(cn,
               "insert into public.cuentas (id_crm, prospecto_id, nombre, subsegmento, unidades, ciudad, zona, edn_id, creado_por) "
               "values (%s, %s, %s, %s, %s, %s, %s, %s, %s) returning id",
               (id_crm, prospecto, nombre, subsegmento, unidades, ciudad, zona, edn_id, creado_por))


def crear_expediente(cn, cuenta_id, edn_id=None, etapa: str = "por_tomar", **campos) -> uuid.UUID:
    """Expediente insertado como superusuario. Los valores de `campos` son literales; usa
    `campos_sql` (dict columna -> expresión SQL fija) para fechas relativas a public.hoy_negocio()."""
    campos_sql: dict = campos.pop("campos_sql", {})
    cols = ["cuenta_id", "edn_id", "etapa"] + list(campos)
    vals = [cuenta_id, edn_id, etapa] + list(campos.values())
    marcadores = ["%s"] * len(vals)
    for c, expr in campos_sql.items():
        assert re.fullmatch(r"[a-z_]+", c)
        cols.append(c)
        marcadores.append(expr)
    return uno(cn, f"insert into public.expedientes ({', '.join(cols)}) values ({', '.join(marcadores)}) returning id",
               vals)


def crear_interaccion(cn, cuenta_id, usuario_id, dias: int = 0, resultado: str = "sin_contacto",
                      contacto_nombre: str | None = None, siguiente_paso: str | None = None,
                      siguiente_dias: int | None = None, primer_contacto: bool = False) -> uuid.UUID:
    """Interacción insertada como superusuario (fecha = public.hoy_negocio() + dias)."""
    return uno(cn,
               "insert into public.interacciones (cuenta_id, usuario_id, fecha, tipo, resultado, contacto_nombre, "
               " siguiente_paso, siguiente_fecha, marca_primer_contacto) "
               "values (%s, %s, public.hoy_negocio() + %s::int, 'presencial', %s, %s, %s, public.hoy_negocio() + %s::int, %s) returning id",
               (cuenta_id, usuario_id, dias, resultado, contacto_nombre, siguiente_paso, siguiente_dias, primer_contacto))


def recalcular(cn) -> None:
    """Llena las columnas zona (clientes, ventas, histórico, prospectos, cuentas) como superusuario."""
    cn.execute("select public.recalcular_zonas()")


def usuarios_por_rol(cn, zona_edn: str = Z1) -> dict[str, uuid.UUID]:
    """Un usuario PRUEBA_ por rol (el EDN en zona_edn). Requiere crear_zonas antes."""
    return {r: crear_usuario(cn, r, zona=zona_edn if r == "edn" else None, nombre=f"PRUEBA_{r}") for r in ROLES}


def rpc_json(cn, uid, sql: str, params=None):
    """Llama una función que devuelve jsonb como usuario de la app; regresa el objeto Python."""
    v = como_uno(cn, uid, sql, params)
    return json.loads(v) if isinstance(v, str) else v
