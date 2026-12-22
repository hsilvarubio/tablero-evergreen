"""Aplica en orden las migraciones de supabase/migraciones/ (C01-E1).

Uso:
    python scripts/aplicar_migraciones.py --entorno dev
    python scripts/aplicar_migraciones.py --entorno dev --todas   # vuelve a correr todas (prueba de idempotencia)

Producción NO se toca desde aquí (D-28): el Orquestador pega el SQL en el SQL Editor.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from comun import RAIZ, cargar_entorno, requerir  # noqa: E402

CARPETA = RAIZ / "supabase" / "migraciones"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--entorno", required=True, choices=["dev", "prod"])
    ap.add_argument("--todas", action="store_true", help="reaplica todas aunque ya estén registradas")
    ap.add_argument("--desde", help="reaplica desde este número (p. ej. 0012) aunque ya estén registradas")
    a = ap.parse_args()
    if a.desde:
        if not a.desde.isdigit():
            sys.exit("--desde debe ser el número de la migración, p. ej. 0012")
        a.desde = a.desde.zfill(4)
    if a.entorno == "prod":
        print("Producción la aplica el Orquestador en el SQL Editor")
        return

    import psycopg

    url = requerir(cargar_entorno("dev"), "DB_URL_DEV")
    archivos = sorted(CARPETA.glob("[0-9][0-9][0-9][0-9]_*.sql"))
    try:
        from comun import exigir_db_dev
        exigir_db_dev(url)  # candado: nunca producción
        cn = psycopg.connect(url, autocommit=True, connect_timeout=20)
    except psycopg.OperationalError:
        sys.exit("No se pudo conectar a la base de desarrollo. Revisa DB_URL_DEV en .env.dev (no se muestra).")
    with cn:
        cn.execute("""create table if not exists public._migraciones (
            archivo text primary key, aplicada_en timestamptz not null default now())""")
        cn.execute("alter table public._migraciones enable row level security")
        cn.execute("revoke all on public._migraciones from anon, authenticated")
        hechas = {r[0] for r in cn.execute("select archivo from public._migraciones")}
        for f in archivos:
            forzar = a.todas or (a.desde and f.name[:4] >= a.desde)
            if f.name in hechas and not forzar:
                continue
            sql = f.read_text(encoding="utf-8")
            try:
                with cn.transaction():
                    cn.execute(sql)
                    cn.execute("insert into public._migraciones(archivo) values (%s) on conflict (archivo) "
                               "do update set aplicada_en = now()", (f.name,))
            except Exception as e:  # noqa: BLE001
                sys.exit(f"ERROR en {f.name}: {e}")
            print(f"aplicada {f.name}")
        # Que PostgREST vea los cambios de esquema de inmediato.
        cn.execute("notify pgrst, 'reload schema'")
    print("Listo.")


if __name__ == "__main__":
    main()
