"""C05-E6: la regla con la que se califica al chat (sin red ni base)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from esperados import CONSULTAS  # noqa: E402
from evaluar import cifras_ok, coincide, evaluar, formato_ok, leer_preguntas, numeros  # noqa: E402

R = {"conclusion": "Subió 1,234.5 pesos", "cifras": [{"valor": 1000}], "tabla": {"renglones": [["PRUEBA_X", 50.0, None]]},
     "grafica": {"series": [{"valores": [7, None]}]}, "como_lo_calcule": "x", "datos_al": "2026-12-21", "sin_datos": False, "sugerencias": ["a", "b"]}


def test_el_set_esta_completo():
    p = leer_preguntas()
    ids = [x["id"] for x in p]
    assert len(ids) == len(set(ids)) >= 25 and [i for i in ids if i[0] == "D"] == [f"D{i}" for i in range(1, 9)]
    assert sum(i[0] == "N" for i in ids) == 3
    assert {x["id"] for x in p if not x.get("sin_datos")} == set(CONSULTAS)
    raices = {x["id"] for x in p if not x.get("sigue_a")}
    assert all(x["sigue_a"] in raices for x in p if x.get("sigue_a"))


def test_numeros_de_toda_la_respuesta():
    assert set(numeros(R)) == {1234.5, 1000, 50, 7}


@pytest.mark.parametrize("esperado,x,ok", [(1000, 1004.9, True), (1000, 1006, False), (-1000, 1000, True), (26.93, 26.9, True), (26.93, 27.1, False), (15, 14, False)])
def test_tolerancia(esperado, x, ok):
    assert coincide(esperado, [x]) is ok


def test_basta_una_lectura_pero_completa():
    assert cifras_ok([{"a": 9}, {"a": 1000, "b": 50}], R) and not cifras_ok([{"a": 1000, "b": 9999}], R)


def test_sin_datos_y_formato():
    p = {"id": "N1", "sin_datos": True}
    assert evaluar(p, {**R, "sin_datos": True}, {}, "2026-12-21")["acierto"] and not evaluar(p, R, {}, "2026-12-21")["acierto"]
    assert formato_ok({**R, "tabla": {"renglones": []}}, "2026-12-21") == ["tabla vacía"]
    assert formato_ok(R, "2026-12-21") == [] and formato_ok({**R, "sugerencias": [], "como_lo_calcule": " "}, "x") == ["cómo lo calculé", "datos al", "sugerencias"]
