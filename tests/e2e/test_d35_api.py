"""D-35: margen y saldos por la API pública (PostgREST con la llave publishable y la sesión del usuario).

- Un EDN no obtiene utilidad_bruta, saldo_vencido ni saldo_total, ni pidiéndolos directo a la tabla ni por RPC.
- Dirección sí recibe el margen, solo por la función del tablero (tablero_resumen), que valida rol_actual().
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
import requests

RAIZ = Path(__file__).resolve().parents[2]
SENSIBLES = {"utilidad_bruta", "saldo_vencido", "saldo_total", "saldo_vigente", "margen_pct", "margen_objetivo"}


def _llave_publica() -> str:
    """La llave publishable de dev sale de js/config.js (es pública por diseño)."""
    txt = (RAIZ / "js" / "config.js").read_text(encoding="utf-8")
    bloque = txt[txt.index("dev:"):]
    return re.search(r"anon:\s*'([^']+)'", bloque).group(1)


def _llaves(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _llaves(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _llaves(v)


class Cliente:
    """Sesión de un usuario de la app contra la API, igual que el navegador."""

    def __init__(self, correo: str):
        base = re.sub(r"/rest/v1/?$", "", os.environ["SUPABASE_URL_DEV"].rstrip("/"))
        self.rest = base + "/rest/v1"
        self.s = requests.Session()
        llave = _llave_publica()
        self.s.headers.update({"apikey": llave, "Content-Type": "application/json"})
        r = self.s.post(f"{base}/auth/v1/token?grant_type=password",
                        json={"email": correo, "password": os.environ["PRUEBAS_PASSWORD"]}, timeout=30)
        assert r.status_code == 200, f"login {r.status_code}"
        self.s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

    def get(self, ruta):
        return self.s.get(f"{self.rest}/{ruta}", timeout=30)

    def rpc(self, fn, args=None):
        return self.s.post(f"{self.rest}/rpc/{fn}", json=args or {}, timeout=60)


@pytest.fixture(scope="module")
def edn(usuarios):
    return Cliente(usuarios["edn"])


@pytest.fixture(scope="module")
def direccion(usuarios):
    return Cliente(usuarios["direccion"])


@pytest.mark.parametrize("ruta", [
    "ventas?select=utilidad_bruta&limit=1",
    "clientes?select=saldo_vencido&limit=1",
    "clientes?select=saldo_total&limit=1",
    "clientes?select=id_crm,saldo_vigente&limit=1",
])
def test_edn_no_lee_columnas_sensibles_de_la_tabla(edn, ruta):
    r = edn.get(ruta)
    assert r.status_code in (401, 403), f"{ruta}: {r.status_code}"
    assert "permission denied" in r.text.lower()


def test_edn_select_todo_falla_en_vez_de_traer_saldos(edn):
    r = edn.get("clientes?select=*&limit=1")
    assert r.status_code in (401, 403)


@pytest.mark.parametrize("fn,args", [
    ("ficha_cliente", {"p_id_crm": "PRUEBA_1001"}),
    ("buscar_clientes", {"p_texto": "PRUEBA_"}),
    ("tablero_resumen", {"p": {}}),
    ("tablero_edn", {}),
    ("agenda_edn", {}),
])
def test_edn_no_recibe_margen_ni_saldo_por_rpc(edn, fn, args):
    r = edn.rpc(fn, args)
    assert r.status_code == 200, f"{fn}: {r.status_code} {r.text[:200]}"
    assert not set(_llaves(r.json())) & SENSIBLES, fn


def test_direccion_tampoco_lee_la_columna_directo(direccion):
    """Todos entran como 'authenticated': la tabla no da el margen ni a Dirección."""
    assert direccion.get("ventas?select=utilidad_bruta&limit=1").status_code in (401, 403)


def test_direccion_recibe_margen_por_la_funcion_del_tablero(direccion):
    r = direccion.rpc("tablero_resumen", {"p": {}})
    assert r.status_code == 200, r.text[:200]
    t = r.json()
    assert t["margen_visible"] is True
    assert "margen_pct" in t["total"]["kpi"] and "margen_pct" in t["pilar"]["kpi"]


def test_direccion_recibe_saldos_por_la_ficha(direccion):
    r = direccion.rpc("ficha_cliente", {"p_id_crm": "PRUEBA_1001"})
    assert r.status_code == 200, r.text[:200]
    assert {"saldo_vencido", "saldo_total"} <= set(_llaves(r.json()))
