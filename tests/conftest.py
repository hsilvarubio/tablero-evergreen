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

PUERTO = 8080
BASE_URL = f"http://localhost:{PUERTO}"


def _cargar_env_dev() -> None:
    from dotenv import dotenv_values

    archivo = RAIZ / ".env.dev"
    if archivo.exists():
        for k, v in dotenv_values(archivo).items():
            if v:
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

    cn = psycopg.connect(os.environ["DB_URL_DEV"], autocommit=True)
    yield cn
    cn.close()
