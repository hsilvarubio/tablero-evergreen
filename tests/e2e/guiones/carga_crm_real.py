"""C04-E2 · Carga el CRM real a DESARROLLO desde la pantalla de Admin y compara contra el script. Solo imprime conteos.
    python -m pytest tests/e2e/guiones/carga_crm_real.py -q -s"""
import re
import time
from pathlib import Path

from utiles_e2e import BASE_URL, entrar, filas_crm_script, sql_dev, subir_crm

CARPETA = Path("C:/Datos/CRM-beta")
HUELLA = """select count(*), count(zona), count(potencial_llantas_mes), count(no_viene_crm),
  md5(string_agg(md5((to_jsonb(c) - 'cargado_en' - 'no_viene_crm')::text), '' order by id_crm))
  from public.clientes c where id_crm not like 'PRUEBA%'"""


def test_carga_real(pagina, usuarios):
    from cargar_datos import uno

    ruta = uno(CARPETA, "CRM*.xlsx")
    antes = sql_dev(HUELLA, filas=True)[0]
    entrar(pagina, BASE_URL, usuarios["admin"])
    t0 = time.time()
    web = subir_crm(pagina, ruta)
    print("\nlectura y resumen:", round(time.time() - t0), "s · renglones", len(web))
    script = filas_crm_script(ruta)
    dif = sum(a != b for a, b in zip(web, script))
    campos = sorted({k for a, b in zip(web, script) if a != b for k in b if a.get(k) != b[k]})
    print("script:", len(script), "· renglones distintos:", dif, campos)
    # Solo los caracteres que difieren, nunca el texto completo.
    import collections
    import difflib
    casos = collections.Counter()
    for a, b in zip(web, script):
        for k in b:
            if a.get(k) != b[k]:
                s = difflib.SequenceMatcher(None, str(a.get(k)), str(b[k]), autojunk=False)
                casos.update((ascii(str(a.get(k))[i:j])[:20], ascii(str(b[k])[m:n])[:20]) for op, i, j, m, n in s.get_opcodes() if op != "equal")
    print("diferencias (página, script):", casos.most_common(8))
    for r in pagina.locator("#resumen-carga tbody tr").all_inner_texts():
        print("  ", re.sub(r"\s+", " ", r))
    assert len(web) == len(script) and dif == 0
    if pagina.locator("#crm-completo").count():
        raise AssertionError("más del 5% dejaría de venir: no se confirma")
    t0 = time.time()
    pagina.get_by_role("button", name="Confirmar carga").click()
    pagina.wait_for_selector("text=CRM cargado", timeout=600000)
    print(pagina.locator("#cargas .exito, #cargas [role=status]").first.inner_text(), "·", round(time.time() - t0), "s")
    despues = sql_dev(HUELLA, filas=True)[0]
    print("clientes, con zona, con potencial, ausentes:", antes[:4], "->", despues[:4], "· mismo contenido:", antes[4] == despues[4])
    assert not pagina.errores
