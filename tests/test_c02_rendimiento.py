"""Rendimiento con la serie completa de ventas (~417 mil renglones en dev): cada función que llama la página debe
responder dentro del límite de 8 s de la API (rol authenticated), con margen.

Corre como usuario de la app y con `statement_timeout = 8s`, igual que PostgREST. La primera llamada de cada
función calienta la caché; se mide la segunda. Usuarios PRUEBA_ dentro de `tx`, que siempre se revierte.
Si dev no tiene la serie cargada, se salta.
"""
from __future__ import annotations

import time

import pytest

from utilerias_sql import db  # noqa: F401
from utilerias_sql import como, crear_usuario, uno

LIMITE_API = 8.0
OBJETIVO = 4.0  # la mitad del límite: margen para producción y para la caché fría


@pytest.fixture()
def real(tx):
    if (uno(tx, "select count(*) > 300000 from public.ventas") is not True):
        pytest.skip("Dev no tiene la serie completa de ventas")
    zona = uno(tx, "select zona from public.ventas where zona is not null group by zona order by count(*) desc limit 1")
    u = {r: crear_usuario(tx, r, nombre=f"PRUEBA_{r}") for r in ("admin", "direccion", "comercial", "puente")}
    u["edn"] = crear_usuario(tx, "edn", zona=zona, nombre="PRUEBA_edn")
    return tx, u


def _medir(cn, uid, sql, params=None) -> float:
    with como(cn, uid):
        cn.execute("set local statement_timeout = '8s'")
        cn.execute(sql, params).fetchall()          # calienta
        t0 = time.perf_counter()
        cn.execute(sql, params).fetchall()
        return time.perf_counter() - t0


CASOS = [
    ("direccion", "select public.periodo_datos()"),
    ("direccion", "select public.filtros_clientes()"),
    ("direccion", "select public.tablero_resumen('{}'::jsonb)"),
    ("edn", "select public.tablero_resumen('{}'::jsonb)"),
    ("edn", "select public.tablero_edn()"),
    ("edn", "select public.agenda_edn()"),
    ("puente", "select public.agenda_puente()"),
    ("comercial", "select public.agenda_comercial()"),
    ("edn", "select * from public.buscar_clientes(null, null, null, null, null, 0, false)"),
    ("puente", "select * from public.buscar_clientes(null, null, null, null, null, 0, true)"),
    ("puente", "select * from public.kanban_expedientes()"),
    ("admin", "select public.controles_fuentes()"),
]


@pytest.mark.parametrize("rol,sql", CASOS, ids=[f"{r}:{s.split('public.')[1].split('(')[0]}" for r, s in CASOS])
def test_responde_dentro_del_limite_de_la_api(real, rol, sql):
    cn, u = real
    t = _medir(cn, u[rol], sql)
    print(f"{rol} {sql[:60]}: {t:.2f} s")
    assert t < OBJETIVO, f"{t:.2f} s (objetivo {OBJETIVO} s, límite de la API {LIMITE_API} s)"


def test_periodo_datos_igual_que_el_calculo_directo(real):
    """0018 reescribió periodo_datos para usar solo índices: misma respuesta que el `distinct` de 0011."""
    import json
    cn, u = real
    with como(cn, u["direccion"]):
        r = cn.execute("select public.periodo_datos()").fetchone()[0]
    r = json.loads(r) if isinstance(r, str) else r
    meses = cn.execute("select anio, mes from (select distinct anio, mes from public.ventas) t order by anio desc, mes desc").fetchall()
    assert [(m["anio"], m["mes"]) for m in r["meses"]] == [tuple(x) for x in meses]
    assert r["datos_al"] == str(uno(cn, "select max(fecha) from public.ventas"))
    assert (r["anio"], r["mes"]) == meses[0]
