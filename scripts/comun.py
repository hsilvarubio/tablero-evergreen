"""Utilerías compartidas por los scripts: lectura de credenciales sin imprimirlas (D-30)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def cargar_entorno(entorno: str) -> dict[str, str]:
    """Lee .env.<entorno> y devuelve sus valores. Nunca imprime los valores."""
    from dotenv import dotenv_values

    if entorno not in ("dev", "prod"):
        sys.exit("El entorno debe ser dev o prod.")
    archivo = RAIZ / f".env.{entorno}"
    if not archivo.exists():
        sys.exit(f"No existe {archivo.name}. Cópialo de .env.ejemplo y llénalo (ver PREPARACION.md).")
    valores = {k: v for k, v in dotenv_values(archivo).items() if v}
    exigir_entorno(valores, entorno)  # D-36: candado antes de exportar o conectar
    # También se exportan al proceso actual para que los use quien lo necesite (pruebas).
    for k, v in valores.items():
        os.environ.setdefault(k, v)
    return valores


def requerir(valores: dict[str, str], clave: str) -> str:
    if clave not in valores:
        sys.exit(f"Falta {clave} en el archivo .env del entorno.")
    return valores[clave]


def confirmar_produccion(frase: str) -> None:
    print("Vas a escribir en PRODUCCIÓN.")
    escrito = input(f"Escribe {frase} para continuar: ").strip()
    if escrito != frase:
        sys.exit("Cancelado.")


# ------------------------------------------------------------------ candado de entorno (D-36)
# Identificadores verificados por el Orquestador en el panel de Supabase el 17 dic 2026.
REF_DEV = "pjitaqtizaoajezcagwy"    # crm-beta-dev
REF_PROD = "evxxneqabbykdvcgqled"   # tablero-evergreen


def ref_de_db_url(db_url: str) -> str | None:
    """Ref del proyecto en una URI de Postgres de Supabase (usuario postgres.<ref> o host db.<ref>.supabase.co)."""
    import re
    from urllib.parse import unquote, urlsplit

    d = urlsplit(db_url or "")
    m = re.search(r"\.([a-z0-9]{20})$", unquote(d.username or "")) or re.match(r"db\.([a-z0-9]{20})\.", d.hostname or "")
    return m.group(1) if m else None


def ref_de_api_url(url: str) -> str | None:
    """Ref del proyecto en https://<ref>.supabase.co[/rest/v1]."""
    import re

    m = re.match(r"https://([a-z0-9]{20})\.supabase\.co", (url or "").strip())
    return m.group(1) if m else None


def _nombre(ref):
    return "PRODUCCIÓN" if ref == REF_PROD else "desarrollo" if ref == REF_DEV else (ref or "un proyecto desconocido")


def problema_entorno(valores: dict[str, str], entorno: str) -> str | None:
    """Devuelve un mensaje si alguna URL del .env no corresponde al entorno; None si todo cuadra."""
    esperado = REF_DEV if entorno == "dev" else REF_PROD
    suf = entorno.upper()
    for clave, fn in ((f"SUPABASE_URL_{suf}", ref_de_api_url), (f"DB_URL_{suf}", ref_de_db_url)):
        if clave in valores:
            ref = fn(valores[clave])
            if ref != esperado:
                return f"{clave} no apunta al proyecto de {_nombre(esperado)} ({esperado}); apunta a {_nombre(ref)}. No se conecta."
    return None


def exigir_entorno(valores: dict[str, str], entorno: str) -> None:
    msg = problema_entorno(valores, entorno)
    if msg:
        raise SystemExit(msg)


def exigir_db_dev(db_url: str) -> None:
    """Las migraciones de este script solo van a desarrollo (D-28, D-36)."""
    exigir_entorno({"DB_URL_DEV": db_url}, "dev")
