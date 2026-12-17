"""Utilerías de prueba. Credenciales de dev desde .env.dev cargadas dentro del proceso (nunca se imprimen)."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
from comun import REF_DEV, problema_entorno, ref_de_db_url  # noqa: E402

PUERTO = 8080
BASE_URL = f"http://localhost:{PUERTO}"


def _cargar_env_dev() -> None:
    from dotenv import dotenv_values

    archivo = RAIZ / ".env.dev"
    if archivo.exists():
        valores = {k: v for k, v in dotenv_values(archivo).items() if v}
        # D-36: las pruebas solo corren contra desarrollo; producción nunca.
        msg = problema_entorno(valores, "dev")
        if msg:
            pytest.exit(f"Pruebas canceladas: {msg}", returncode=3)
        for k, v in valores.items():
            os.environ.setdefault(k, v)


_cargar_env_dev()


def _puerto_ocupado(puerto: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", puerto)) == 0


@pytest.fixture(scope="session")
def servidor():
    """Sirve la app con python -m http.server 8080 (si no está ya arriba)."""
    proc = None
    if not _puerto_ocupado(PUERTO):
        proc = subprocess.Popen(
            [sys.executable, "-m", "http.server", str(PUERTO), "--bind", "127.0.0.1"],
            cwd=RAIZ, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        for _ in range(50):
            if _puerto_ocupado(PUERTO):
                break
            time.sleep(0.1)
    yield BASE_URL
    if proc:
        proc.terminate()
        proc.wait(timeout=10)


def requiere_db():
    if not os.environ.get("DB_URL_DEV"):
        pytest.skip("Sin DB_URL_DEV en .env.dev")


@pytest.fixture(scope="session")
def db():
    """Conexión de superusuario a la base de desarrollo (autocommit)."""
    requiere_db()
    import psycopg

    if ref_de_db_url(os.environ["DB_URL_DEV"]) != REF_DEV:
        pytest.exit("DB_URL_DEV no apunta al proyecto de desarrollo: no se corren pruebas contra esa base.", returncode=3)
    cn = psycopg.connect(os.environ["DB_URL_DEV"], autocommit=True)
    yield cn
    cn.close()


# ---------------------------------------------------------------- utilerías SQL / RLS
import json  # noqa: E402
import uuid  # noqa: E402
from contextlib import contextmanager  # noqa: E402


@pytest.fixture()
def tx(db):
    """Transacción que SIEMPRE se revierte: los datos sintéticos PRUEBA_ no quedan en la base."""
    with db.transaction(force_rollback=True):
        yield db


def crear_usuario(cn, rol: str, zona: str | None = None, nombre: str | None = None, activo: bool = True) -> uuid.UUID:
    """Crea un usuario sintético (auth.users + perfiles) dentro de la transacción en curso."""
    uid = uuid.uuid4()
    correo = f"prueba_{uid.hex[:8]}@pruebas.llyasa.com"
    cn.execute("insert into auth.users (id, email, aud, role, instance_id) values (%s, %s, 'authenticated', 'authenticated', "
               "'00000000-0000-0000-0000-000000000000')", (uid, correo))
    cn.execute("insert into public.perfiles (id, nombre, correo, rol, zona, activo, debe_cambiar_password) "
               "values (%s, %s, %s, %s, %s, %s, false)", (uid, nombre or f"PRUEBA_{rol}", correo, rol, zona, activo))
    return uid


@contextmanager
def como(cn, uid=None, rol_pg: str = "authenticated"):
    """Ejecuta como un usuario de la app (RLS activa). uid=None con rol_pg='anon' simula visitante anónimo.

    Usa un savepoint: si algo falla adentro (p. ej. RLS rechaza), se revierte solo ese bloque.
    """
    claims = {"role": rol_pg}
    if uid:
        claims["sub"] = str(uid)
    with cn.transaction():
        cn.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps(claims),))
        cn.execute(f"set local role {rol_pg}")
        yield cn
        cn.execute("reset role")
        cn.execute("select set_config('request.jwt.claims', '', true)")
