"""Controles de la serie completa de ventas en desarrollo (pedido del Orquestador, 21 dic 2026).

Piezas de Llanta Camión por mes, total y Pilar 1 (TYCMORS en subsegmentos que cuentan para la meta), de ene 2025 a
nov 2026. Diciembre sigue abierto y se compara contra controles_fuentes(), sin fecha fija (C04-E5). Solo lectura: valida lo que cargó scripts/cargar_datos.py; no crea datos. Si la base de
desarrollo no tiene un mes cargado, la prueba de ese mes se salta (no falla), para no depender de la carga.
"""
from __future__ import annotations

import pytest

from utilerias_sql import db  # noqa: F401

CONTROLES = {
    (2025, 1): (5670, 2983), (2025, 2): (5550, 2881), (2025, 3): (5986, 3329), (2025, 4): (6267, 3577),
    (2025, 5): (7445, 3933), (2025, 6): (6713, 3876), (2025, 7): (6990, 3707), (2025, 8): (6355, 3536),
    (2025, 9): (6468, 3640), (2025, 10): (7310, 4281), (2025, 11): (5402, 3061), (2025, 12): (6364, 3871),
    (2026, 1): (5401, 3214), (2026, 2): (4624, 2634), (2026, 3): (5470, 3037), (2026, 4): (5484, 2934),
    (2026, 5): (5302, 2772), (2026, 6): (5337, 2904), (2026, 7): (5500, 2928), (2026, 8): (5312, 2834),
    (2026, 9): (5078, 2771), (2026, 10): (5594, 3144), (2026, 11): (5026, 2976),
}

SQL = """
select coalesce(round(sum(v.unidades)), 0),
       coalesce(round(sum(v.unidades) filter (where v.segmento = 'TYCMORS' and coalesce(s.cuenta_meta, false))), 0),
       count(*)
from public.ventas v left join public.subsegmentos s on s.subsegmento = v.subsegmento
where v.anio = %s and v.mes = %s and v.linea_negocio = 'LlantaCamion' and v.idcliente not like 'PRUEBA%%'
"""


@pytest.mark.parametrize("anio,mes", sorted(CONTROLES), ids=[f"{a}-{m:02d}" for a, m in sorted(CONTROLES)])
def test_piezas_llanta_camion_por_mes(tx, anio, mes):
    total, pilar, n = tx.execute(SQL, (anio, mes)).fetchone()
    if n == 0:
        pytest.skip(f"{anio}-{mes:02d} no está cargado en desarrollo")
    assert (int(total), int(pilar)) == CONTROLES[(anio, mes)]


def test_diciembre_2026_igual_que_los_controles(tx):
    total, pilar, n = tx.execute(SQL, (2026, 12)).fetchone()
    if n == 0:
        pytest.skip("dic 2026 no está cargado")
    m = [x for x in tx.execute("select public.controles_fuentes()").fetchone()[0] if (x["anio"], x["mes"]) == (2026, 12)]
    assert [(round(x["total"]), round(x["pilar"])) for x in m] == [(int(total), int(pilar))]
