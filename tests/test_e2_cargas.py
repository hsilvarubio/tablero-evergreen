"""C01-E2 — Cargas de datos: controles contra el perfil del 16 dic sobre los datos REALES de dev.

Solo lectura (agregados, sin imprimir datos de clientes). Si la base de dev aún no tiene datos
cargados, todo el módulo se salta.
"""
from __future__ import annotations

import pytest

from utilerias_sql import db  # noqa: F401  (salta si dev no acepta conexión)
from utilerias_sql import todos, uno

UNIVERSO_META = """
    select coalesce(sum(v.unidades), 0)
    from public.ventas v join public.subsegmentos s on s.subsegmento = v.subsegmento and s.cuenta_meta
    where v.segmento = 'TYCMORS' and v.linea_negocio = 'LlantaCamion' and v.anio = %s and v.mes = %s
"""


@pytest.fixture()
def real(tx):
    if uno(tx, "select count(*) from public.clientes where id_crm not like 'PRUEBA%'") == 0:
        pytest.skip("Sin datos reales cargados en dev")
    return tx


def test_conteo_clientes(real):
    """Los vigentes son los renglones de la última carga del CRM, sin cifra fija (C04-E5)."""
    ultima = uno(real, "select renglones from public.cargas where tabla = 'clientes' order by id desc limit 1")
    assert ultima >= 38145 and uno(real, "select count(*) from public.clientes where no_viene_crm is null and id_crm not like 'PRUEBA%%'") == ultima


def test_sin_fila_total_general(real):
    assert uno(real, "select count(*) from public.clientes where cliente ilike '%total general%' "
                     "or id_crm ilike '%total general%'") == 0


def test_conteo_ventas_sep_oct(real):
    # Noviembre se volvió a cargar en C-02 con el archivo mensual; sus piezas las vigila test_c02_controles_ventas.
    assert uno(real, "select count(*) from public.ventas where fecha between '2026-09-01' and '2026-10-31'") == 14081 + 16406


def test_conteo_contactos(real):
    assert uno(real, "select count(*) from public.contactos_crm") == 26923


def test_conteo_prospectos_top(real):
    assert uno(real, "select count(*) from public.prospectos where en_top") == 1037


def test_cruce_ventas_clientes_100(real):
    """Meses cerrados. El mes en curso trae clientes dados de alta después del último CRM."""
    huerfanos = uno(real, """
        select count(distinct v.idcliente) from public.ventas v
        where v.fecha < date '2026-12-01' and not exists (select 1 from public.clientes c where c.cuenta = v.idcliente)""")
    assert huerfanos == 0


@pytest.mark.parametrize("anio,mes,piezas", [(2026, 9, 2771), (2026, 10, 3144)])
def test_piezas_universo_meta(real, anio, mes, piezas):
    assert float(uno(real, UNIVERSO_META, (anio, mes))) == piezas


def test_sin_duplicados_clientes(real):
    assert uno(real, "select count(*) - count(distinct id_crm) from public.clientes") == 0


def test_sin_duplicados_contactos(real):
    assert uno(real, "select count(*) - count(distinct (sisflota_folio, cont_folio)) from public.contactos_crm") == 0


def test_sin_duplicados_top(real):
    """El Top Evergreen no se duplica entre cargas (ids estables, T-04).

    'Lugar' en el archivo no es único (va de 1 a 34), así que no sirve como llave. La fuente trae
    un renglón repetido idéntico (bitácora 17 dic); la carga lo conserva para cuadrar con 1,037.
    """
    assert uno(real, "select count(*) - count(distinct id) from public.prospectos") == 0
    assert uno(real, "select count(*) from public.prospectos where en_top") == 1037
    assert uno(real, "select count(*) - count(distinct (empresa, ciudad, coalesce(razon_social, ''))) "
                     "from public.prospectos where en_top") <= 1


def test_sin_duplicados_hist_mensual(real):
    dup = uno(real, """
        select count(*) from (
          select idcliente, subsegmento, linea_negocio, sucursal, anio, mes, count(*) from public.ventas_hist_mensual
          group by 1, 2, 3, 4, 5, 6 having count(*) > 1) t""")
    assert dup == 0


def test_ventas_un_solo_lote_por_mes(real):
    """Una carga reemplaza los meses que trae: cada mes viene de una sola carga (no se duplica al recargar)."""
    meses = todos(real, """
        select anio, mes from public.ventas group by anio, mes
        having count(distinct coalesce(carga_id, -1)) > 1""")
    assert meses == []


def test_cargas_registradas(real):
    tablas = {r[0] for r in todos(real, "select distinct tabla from public.cargas")}
    assert {"clientes", "contactos_crm", "ventas", "prospectos"} <= tablas


def test_nombres_genericos_marcados(real):
    assert uno(real, """select count(*) from public.contactos_crm
                        where upper(trim(contacto)) in ('CONTACTO', 'PENDIENTE') and not nombre_generico""") == 0


def test_telefono_falso_es_nulo(real):
    assert uno(real, "select count(*) from public.contactos_crm where telefono = '1111111111' or celular = '1111111111'") == 0


def test_textos_en_blanco_son_nulos(real):
    assert uno(real, "select count(*) from public.clientes where subsegmento in ('(en blanco)', '(blank)') "
                     "or sucursal in ('(en blanco)', '(blank)')") == 0
    assert uno(real, "select count(*) from public.contactos_crm where contacto = '(blank)' or email = '(blank)'") == 0


def test_sin_saltos_de_linea_en_nombres(real):
    assert uno(real, "select count(*) from public.clientes where cliente ~ '[\\r\\n]'") == 0
    assert uno(real, "select count(*) from public.ventas where cliente ~ '[\\r\\n]'") == 0


def test_sucursales_mapeo(real):
    assert uno(real, "select count(*) from public.sucursales where sucursal not like 'PRUEBA%'") >= 68
