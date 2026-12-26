"""C05-E6: corre el set de preguntas contra la función `preguntar` de DESARROLLO y mide aciertos, formato, tiempo y costo.

    python tests/chat/esperados.py          # cifras esperadas de hoy (privado/)
    python tests/chat/evaluar.py            # todo el set; --solo V1,V2 para algunas

Usa el usuario PRUEBA_direccion: si no estaba en la lista blanca, sale al terminar; si estaba, se queda con su límite. Cada corrida cuesta dinero de la API.
Reporte sin cifras ni nombres: docs/reportes/C-05-chat-evaluacion.md. Detalle: privado/chat-detalle.json.
"""
import argparse
import concurrent.futures
import json
import math
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "scripts"))
AQUI = Path(__file__).resolve().parent
ESPERADOS, DETALLE = RAIZ / "privado" / "chat-esperados.json", RAIZ / "privado" / "chat-detalle.json"
REPORTE = RAIZ / "docs" / "reportes" / "C-05-chat-evaluacion.md"
INICIO, FIN = "<!-- evaluacion:inicio -->", "<!-- evaluacion:fin -->"
TOLERANCIA = 0.005


def leer_preguntas():
    t = (AQUI / "preguntas.yaml").read_text(encoding="utf-8")
    return json.loads("\n".join(x for x in t.splitlines() if not x.startswith("#")))


def numeros(r):
    """Todas las cifras que muestra una respuesta."""
    n = [c["valor"] for c in r["cifras"]]
    if r.get("tabla"):
        n += [x for f in r["tabla"]["renglones"] for x in f]
    if r.get("grafica"):
        n += [x for s in r["grafica"]["series"] for x in s["valores"]]
    n = [float(x) for x in n if isinstance(x, (int, float)) and not isinstance(x, bool)]
    # "Cómo lo calculé" no cuenta: trae fechas y umbrales que podrían coincidir por casualidad.
    n += [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", r["conclusion"]) if x.strip(",")]
    return n


def coincide(esperado, n):
    """±0.5 %, o medio punto de la última décima en cifras chicas (porcentajes con un decimal). El signo puede ir en palabras."""
    return any(math.isclose(abs(esperado), abs(x), rel_tol=TOLERANCIA, abs_tol=0.051 if abs(esperado) < 100 and esperado % 1 else 0) for x in n)


def cifras_ok(lecturas, r):
    n = numeros(r)
    return any(all(coincide(v, n) for v in lec.values()) for lec in lecturas)


def formato_ok(r, datos_al):
    """D-91. Devuelve la lista de faltas."""
    f = []
    if not r.get("conclusion", "").strip():
        f.append("conclusión")
    if not r.get("como_lo_calcule", "").strip():
        f.append("cómo lo calculé")
    if r.get("datos_al") != datos_al:
        f.append("datos al")
    if not 2 <= len(r.get("sugerencias", [])) <= 3:
        f.append("sugerencias")
    if not r.get("cifras") and not r.get("sin_datos"):
        f.append("cifras")
    if r.get("tabla") and not r["tabla"].get("renglones"):
        f.append("tabla vacía")
    return f


def evaluar(p, r, esperados, datos_al):
    e = {"id": p["id"], "formato": formato_ok(r, datos_al)}
    if p.get("sin_datos"):
        e["acierto"] = bool(r.get("sin_datos"))
    else:
        e["acierto"] = cifras_ok(esperados[p["id"]], r)
    return e


def percentil(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, math.ceil(q * len(v)) - 1)] if v else None


def reporte(filas, costos, modelo):
    con = [f for f in filas if not f["sin_datos"]]
    sin = [f for f in filas if f["sin_datos"]]
    t = [f["segundos"] for f in filas]
    ac, sd = sum(f["acierto"] for f in con), sum(f["acierto"] for f in sin)
    rap = sum(s < 30 for s in t)
    fmt = sum(not f["formato"] and not f["error"] for f in filas)
    completa = len(filas) == len(leer_preguntas())
    si = lambda ok: "Sí" if ok else "**No**"  # noqa: E731
    lin = [f"Corrida del {datetime.now():%Y-%m-%d %H:%M} en desarrollo, modelo `{modelo}`, {len(filas)} preguntas{'' if completa else ' (parcial: no sirve para aceptar)'}.", "",
           "| Criterio | Resultado | ¿Cumple? |", "|---|---|---|",
           f"| ≥ 90 % de las preguntas con datos, con cifras correctas (±0.5 %) | {ac} de {len(con)} | {si(con and ac >= 0.9 * len(con))} |",
           f"| Las preguntas sin datos lo dicen | {sd} de {len(sin)} | {si(sd == len(sin))} |",
           f"| 90 % de las respuestas en < 30 s | {rap} de {len(t)}; mediana {percentil(t, .5):.0f} s, p90 {percentil(t, .9):.0f} s | {si(rap >= 0.9 * len(t))} |",
           f"| 100 % con \"Cómo lo calculé\" y \"Datos al\" y formato completo | {fmt} de {len(filas)} | {si(fmt == len(filas))} |",
           f"| Costo promedio por pregunta | USD {costos['usd']:.4f}; tokens: {costos['entrada']:,.0f} de entrada, {costos['cache']:,.0f} de caché, {costos['salida']:,.0f} de salida | — |", "",
           "| Pregunta | Acierto | Segundos | Formato |", "|---|---|---|---|"]
    lin += [f"| {f['id']} | {'error' if f['error'] else 'sí' if f['acierto'] else 'no'} | {f['segundos']:.0f} | {', '.join(f['formato']) or 'completo'} |" for f in filas]
    return "\n".join(lin)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--solo", help="ids separados por coma (incluye las que van antes en su conversación)")
    a = ap.parse_args()

    import psycopg
    import requests
    from comun import cargar_entorno, exigir_db_dev, requerir
    from crear_usuarios import Admin, usuarios_prueba

    if not ESPERADOS.exists():
        sys.exit("Falta privado/chat-esperados.json: corre antes tests/chat/esperados.py")
    esp = json.loads(ESPERADOS.read_text(encoding="utf-8"))
    preguntas = leer_preguntas()
    if a.solo:
        ids = set(a.solo.split(","))
        ids |= {p["sigue_a"] for p in preguntas if p["id"] in ids and p.get("sigue_a")}
        preguntas = [p for p in preguntas if p["id"] in ids]

    env = cargar_entorno("dev")
    url, db = requerir(env, "SUPABASE_URL_DEV"), requerir(env, "DB_URL_DEV")
    exigir_db_dev(db)
    anon = re.search(r"pjitaqtizaoajezcagwy\.supabase\.co',\s*anon: '([^']+)'", (RAIZ / "js" / "config.js").read_text(encoding="utf-8")).group(1)
    url = re.match(r"https://[^/]+", url).group(0)  # puede venir con la ruta REST
    funcion = f"{url}/functions/v1/preguntar"
    if requests.options(funcion, headers={"Origin": "http://localhost:8080"}, timeout=20).status_code == 404:
        sys.exit("La función `preguntar` no está desplegada en desarrollo: sigue docs/guias/desplegar-chat.md")

    correo = usuarios_prueba(Admin(requerir(env, "SUPABASE_URL_DEV"), requerir(env, "SUPABASE_SERVICE_KEY_DEV")))["direccion"]
    r = requests.post(f"{url}/auth/v1/token?grant_type=password", headers={"apikey": anon}, json={"email": correo, "password": os.environ["PRUEBAS_PASSWORD"]}, timeout=20)
    r.raise_for_status()
    cab = {"apikey": anon, "Authorization": f"Bearer {r.json()['access_token']}", "Origin": "http://localhost:8080"}

    def conversacion(raiz):
        """Una pregunta y sus seguimientos, en orden. Cada seguimiento parte solo de la pregunta raíz y los anteriores."""
        conv, salida = None, []
        for p in [raiz] + [x for x in preguntas if x.get("sigue_a") == raiz["id"]]:
            t = time.time()
            try:
                x = requests.post(funcion, headers=cab, json={"pregunta": p["pregunta"], "conversacion_id": conv}, timeout=90)
                cuerpo = x.json()
            except (requests.RequestException, ValueError) as e:
                x, cuerpo = None, {"error": type(e).__name__}
            fila = {"id": p["id"], "sin_datos": bool(p.get("sin_datos")), "segundos": time.time() - t, "error": None, "acierto": False, "formato": []}
            if x is not None and x.status_code == 200:
                conv = cuerpo["conversacion_id"]
                fila.update(evaluar(p, cuerpo["respuesta"], esp["esperados"], esp["datos_al"]), respuesta=cuerpo["respuesta"])
            else:
                fila["error"] = cuerpo.get("error", "sin respuesta")
            print(f"  {p['id']}: {'ERROR ' + fila['error'] if fila['error'] else 'acierto' if fila['acierto'] else 'no acierta'} · {fila['segundos']:.0f} s")
            salida.append(fila)
        return salida

    with psycopg.connect(db, autocommit=True, connect_timeout=20) as cn:
        if str(cn.execute("select max(fecha) from public.ventas").fetchone()[0]) != esp["datos_al"]:
            sys.exit("Las ventas de dev cambiaron desde que se calcularon las cifras: corre otra vez tests/chat/esperados.py")
        uid = cn.execute("select id from public.perfiles where correo = %s", (correo,)).fetchone()[0]
        desde = cn.execute("select now()").fetchone()[0]
        previo = cn.execute("select activo, limite_diario from public.chat_usuarios where perfil_id = %s", (uid,)).fetchone()
        cn.execute("insert into public.chat_usuarios (perfil_id, limite_diario) values (%s, 1000) on conflict (perfil_id) do update set activo = true, limite_diario = 1000", (uid,))
        try:
            with concurrent.futures.ThreadPoolExecutor(4) as ex:
                filas = [f for g in ex.map(conversacion, [p for p in preguntas if not p.get("sigue_a")]) for f in g]
            c = cn.execute("select avg(costo_usd), avg(tokens_entrada + coalesce(tokens_cache_escritura, 0)), avg(tokens_cache_lectura), avg(tokens_salida), max(modelo),"
                           " jsonb_agg(jsonb_build_object('pregunta', pregunta, 'consultas', consultas, 'error', error, 'ms', duracion_ms, 'usd', costo_usd,"
                           " 'entrada', tokens_entrada, 'cache_escritura', tokens_cache_escritura, 'cache_lectura', tokens_cache_lectura, 'salida', tokens_salida) order by id)"
                           " from public.chat_bitacora where perfil_id = %s and creado >= %s", (uid, desde)).fetchone()
        finally:  # el usuario de prueba queda como estaba y no deja conversaciones
            cn.execute("delete from public.chat_bitacora where perfil_id = %s", (uid,))
            cn.execute("delete from public.chat_conversaciones where perfil_id = %s", (uid,))
            if previo:  # 1000 es el de una corrida que se cortó, no uno que alguien haya puesto
                previo = (previo[0], None if previo[1] == 1000 else previo[1])
                cn.execute("update public.chat_usuarios set activo = %s, limite_diario = %s where perfil_id = %s", (*previo, uid))
            else:
                cn.execute("delete from public.chat_usuarios where perfil_id = %s", (uid,))

    orden = {p["id"]: i for i, p in enumerate(preguntas)}
    filas.sort(key=lambda f: orden[f["id"]])
    costos = dict(zip(("usd", "entrada", "cache", "salida"), (float(x or 0) for x in c[:4])))
    DETALLE.write_text(json.dumps({"filas": filas, "costos": costos, "bitacora": c[5]}, ensure_ascii=False, indent=1), encoding="utf-8")
    texto = reporte(filas, costos, c[4])
    doc = REPORTE.read_text(encoding="utf-8") if REPORTE.exists() else f"# C-05 · Evaluación del chat\n\n{INICIO}\n{FIN}\n"
    antes, despues = doc.split(INICIO)[0], doc.split(FIN)[1]
    REPORTE.write_text(f"{antes}{INICIO}\n{texto}\n{FIN}{despues}", encoding="utf-8", newline="\n")
    print("\n" + texto)


if __name__ == "__main__":
    main()
