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
