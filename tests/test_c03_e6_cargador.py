"""C03-E6 — Protecciones del cargador (D-77).

Sin base: todo corre con --en-seco (subproceso sin credenciales) o con funciones puras del script.
Archivos sintéticos (prefijo PRUEBA_) en tmp_path; nunca se leen archivos de C:\\Datos.
"""
from __future__ import annotations

import csv
import datetime as dt
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / "scripts" / "cargar_datos.py"
sys.path.insert(0, str(RAIZ / "scripts"))
import cargar_datos as cd  # noqa: E402

COLS = ["Segmento", "Subsegmento", "Agrupador", "IdCliente", "Cliente", "LineaNegocio", "Familia", "Producto",
        "Sucursal", "Ejecutivo", "Fecha", "Anio", "Mes", "Venta", "Utilidad Bruta", "Unidades", "Margen"]
GRANDES = "GRANDES TRANSPORTISTAS"


# ---------------------------------------------------------------- utilerías
def _filas(anio: int, mes: int, n: int = 2, unidades: int = 3, id0: int = 900000):
    return [dict(Segmento="TYCMORS", Subsegmento=GRANDES, Agrupador="PRUEBA_AGR", IdCliente=id0 + i,
                 Cliente="PRUEBA_CLIENTE", LineaNegocio="LlantaCamion", Familia="PRUEBA_FAM", Producto="PRUEBA_PROD",
                 Sucursal="PRUEBA_SUC", Ejecutivo="PRUEBA_EJE", Fecha=dt.datetime(anio, mes, 1 + i), Anio=anio,
                 Mes=mes, Venta="$1,000.00", **{"Utilidad Bruta": "$100.00"}, Unidades=unidades, Margen="10%")
            for i in range(n)]


def ventas_xlsx(ruta: Path, filas) -> Path:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(COLS)
    for f in filas:
        ws.append([f.get(c) for c in COLS])
    wb.save(ruta)
    return ruta


def ventas_csv(ruta: Path, filas) -> Path:
    with open(ruta, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(COLS)
        for f in filas:
            w.writerow([f[c].strftime("%Y-%m-%d") if isinstance(f.get(c), dt.datetime) else f.get(c, "") for c in COLS])
    return ruta


def xlsx_vacio(ruta: Path, encabezados=("id", "cliente"), header_row: int = 1) -> Path:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    for _ in range(header_row - 1):
        ws.append(["PRUEBA_TITULO"])
    ws.append(list(encabezados))
    wb.save(ruta)
    return ruta


def correr(carpeta: Path, *args: str) -> subprocess.CompletedProcess:
    # Sin credenciales en el entorno del subproceso: en seco no debe necesitarlas.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("SUPABASE", "DATABASE", "PG"))}
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run([sys.executable, str(SCRIPT), "--en-seco", "--carpeta", str(carpeta), *args],
                          capture_output=True, text=True, encoding="utf-8", env=env, timeout=180)


def salida(r) -> str:
    return (r.stdout or "") + (r.stderr or "")


# ---------------------------------------------------------------- 1. dos archivos del mismo tipo
@pytest.mark.parametrize("a, b, encabezados, fila", [
    ("CRM.xlsx", "CRM_anterior.xlsx", ("id", "cliente"), 1),
    ("CONTACTOS.xlsx", "CONTACTOS_viejo.xlsx", ("sisflotafolio", "sisflotacontfolio"), 1),
    ("REGIONES.xlsx", "REGIONES_2025.xlsx", ("sucursal", "region", "zona", "plaza"), 1),
    ("Credito_Express_28112026.xlsx", "CRedito_Express_15122026.xlsx", ("no", "cliente"), 3),
])
def test_dos_archivos_del_mismo_tipo_detienen(tmp_path, a, b, encabezados, fila):
    xlsx_vacio(tmp_path / a, encabezados, fila)
    xlsx_vacio(tmp_path / b, encabezados, fila)
    r = correr(tmp_path)
    s = salida(r)
    assert r.returncode != 0, s
    assert a in s and b in s, s
    assert "Cargando" not in s, s
    assert "CRM-respaldo" in s


def test_crm_duplicado_detiene_aun_con_solo_ventas(tmp_path):
    """D-77 'nunca escoge en silencio': la revisión de duplicados es de toda la carpeta."""
    xlsx_vacio(tmp_path / "CRM.xlsx")
    xlsx_vacio(tmp_path / "CRM_anterior.xlsx")
    ventas_xlsx(tmp_path / "VENTAS_2026_12.xlsx", _filas(2026, 12))
    r = correr(tmp_path, "--solo", "ventas", "--mes", "2026-12")
    assert r.returncode != 0 and "Cargando" not in salida(r)


def test_uno_funcion(tmp_path):
    assert cd.uno(tmp_path, "CRM*.xlsx") is None
    xlsx_vacio(tmp_path / "CRM.xlsx")
    assert cd.uno(tmp_path, "CRM*.xlsx").name == "CRM.xlsx"
    (tmp_path / "~$CRM_abierto.xlsx").write_bytes(b"x")  # archivo de bloqueo de Excel: no cuenta
    assert cd.uno(tmp_path, "CRM*.xlsx").name == "CRM.xlsx"
    xlsx_vacio(tmp_path / "CRM_anterior.xlsx")
    with pytest.raises(SystemExit) as e:
        cd.uno(tmp_path, "CRM*.xlsx")
    assert "CRM.xlsx" in str(e.value.code) and "CRM_anterior.xlsx" in str(e.value.code)


# ---------------------------------------------------------------- 2. ventas: mismo mes / sin mes
def test_dos_ventas_del_mismo_mes_detienen(tmp_path):
    ventas_xlsx(tmp_path / "VENTAS_2026_12.xlsx", _filas(2026, 12))
    ventas_csv(tmp_path / "VENTAS_DIC_2026.csv", _filas(2026, 12))
    r = correr(tmp_path, "--solo", "ventas")
    s = salida(r)
    assert r.returncode != 0, s
    assert "VENTAS_2026_12.xlsx" in s and "VENTAS_DIC_2026.csv" in s
    assert "Cargando" not in s


def test_copia_de_windows_del_mismo_mes_detiene(tmp_path):
    ventas_xlsx(tmp_path / "VENTAS_2026_12.xlsx", _filas(2026, 12))
    ventas_xlsx(tmp_path / "VENTAS_2026_12 (1).xlsx", _filas(2026, 12))
    r = correr(tmp_path, "--solo", "ventas", "--mes", "2026-12")
    assert r.returncode != 0 and "VENTAS_2026_12 (1).xlsx" in salida(r)


@pytest.mark.parametrize("nombre", ["VENTAS_PRUEBA.xlsx", "VENTAS_122026.csv", "VENTAS_DICIEMBRE_2026.xlsx"])
def test_ventas_sin_mes_reconocible_detiene(tmp_path, nombre):
    ventas_xlsx(tmp_path / "VENTAS_2026_11.xlsx", _filas(2026, 11))
    (ventas_csv if nombre.endswith(".csv") else ventas_xlsx)(tmp_path / nombre, _filas(2026, 12))
    r = correr(tmp_path, "--solo", "ventas")
    s = salida(r)
    assert r.returncode != 0, s
    assert nombre in s and "Cargando" not in s


def test_ventas_sin_mes_detiene_aun_con_mes(tmp_path):
    ventas_xlsx(tmp_path / "VENTAS_2026_12.xlsx", _filas(2026, 12))
    ventas_xlsx(tmp_path / "VENTAS_PRUEBA.xlsx", _filas(2026, 12))
    r = correr(tmp_path, "--solo", "ventas", "--mes", "2026-12")
    assert r.returncode != 0 and "VENTAS_PRUEBA.xlsx" in salida(r)


# ---------------------------------------------------------------- 3. --mes
@pytest.fixture()
def varios_meses(tmp_path):
    ventas_xlsx(tmp_path / "VENTAS_2026_11.xlsx", _filas(2026, 11, n=4, unidades=5, id0=910000))
    ventas_xlsx(tmp_path / "VENTAS_2026_12.xlsx", _filas(2026, 12, n=3, unidades=7, id0=920000))
    ventas_csv(tmp_path / "VENTAS_DIC_2025.csv", _filas(2025, 12, n=5, unidades=11, id0=930000))
    # Enero que lleva "12" en otra parte del nombre (corte al día 12): no debe tomarse con --mes 2026-12.
    ventas_xlsx(tmp_path / "VENTAS_2026_01_al12.xlsx", _filas(2026, 1, n=6, unidades=13, id0=940000))
    return tmp_path


def test_mes_toma_solo_ese_archivo(varios_meses):
    r = correr(varios_meses, "--solo", "ventas", "--mes", "2026-12")
    s = salida(r)
    assert r.returncode == 0, s
    assert "Archivos que se toman:" in s
    linea = next(x for x in r.stdout.splitlines() if x.strip().startswith("ventas:"))
    assert linea.strip() == "ventas: VENTAS_2026_12.xlsx", linea
    for otro in ("VENTAS_2026_11.xlsx", "VENTAS_DIC_2025.csv", "VENTAS_2026_01_al12.xlsx"):
        assert otro not in s
    assert "ventas (archivos de esta carga): 3" in s
    assert "piezas Llanta Camión 2026-12" in s and "total 21" in s
    for otro in ("2026-11", "2025-12", "2026-01"):
        assert f"piezas Llanta Camión {otro}" not in s
    assert "VENTAS_2026_12.xlsx" in s and "Cargando ventas" in s


def test_mes_sin_archivo_de_ese_mes_detiene(varios_meses):
    r = correr(varios_meses, "--solo", "ventas", "--mes", "2026-10")
    assert r.returncode != 0 and "Cargando" not in salida(r)


def test_archivo_de_dic_con_renglones_de_nov_se_filtra(tmp_path):
    ventas_xlsx(tmp_path / "VENTAS_2026_12.xlsx",
                _filas(2026, 12, n=2, unidades=7, id0=920000) + _filas(2026, 11, n=3, unidades=5, id0=910000))
    r = correr(tmp_path, "--solo", "ventas", "--mes", "2026-12")
    s = salida(r)
    assert r.returncode == 0, s
    assert "se omiten 3 renglones de otros meses" in s
    assert "ventas (archivos de esta carga): 2" in s
    assert "piezas Llanta Camión 2026-12" in s and "piezas Llanta Camión 2026-11" not in s
    # En el resumen de renglones leídos solo cuentan los de diciembre.
    assert re.search(r"^\s+ventas\s+2\s+\(VENTAS_2026_12\.xlsx\)$", s, re.M), s


def test_archivo_de_dic_sin_renglones_de_dic_detiene(tmp_path):
    ventas_xlsx(tmp_path / "VENTAS_2026_12.xlsx", _filas(2026, 11, n=3))
    r = correr(tmp_path, "--solo", "ventas", "--mes", "2026-12")
    s = salida(r)
    assert r.returncode != 0, s
    assert "no trae renglones de 2026-12" in s


def test_ventas_funcion_filtra_mes(tmp_path):
    ruta = ventas_xlsx(tmp_path / "VENTAS_2026_12.xlsx", _filas(2026, 12, n=2) + _filas(2026, 11, n=1, id0=1))
    c = cd.Carga(cd.SinBase(), "seco")
    todas = c.ventas([ruta], (2026, 12))
    assert {(x["anio"], x["mes"]) for x in todas} == {(2026, 12)} and len(todas) == 2
    assert c.rest.renglones["ventas"] == 2
    with pytest.raises(SystemExit):
        cd.Carga(cd.SinBase(), "seco").ventas([ruta], (2026, 10))


@pytest.mark.parametrize("valor", ["2026-13", "12-2026", "2026-00", "2026-1", "202612", "dic-2026", "2026/12"])
def test_mes_con_formato_invalido_detiene(varios_meses, valor):
    r = correr(varios_meses, "--solo", "ventas", "--mes", valor)
    s = salida(r)
    assert r.returncode != 0, s
    assert "AAAA-MM" in s and "Cargando" not in s


def test_mes_y_anio_que_no_coinciden(varios_meses):
    r = correr(varios_meses, "--solo", "ventas", "--anio", "2025", "--mes", "2026-12")
    assert r.returncode != 0 and "ERROR: --anio y --mes no coinciden" in salida(r)


@pytest.mark.parametrize("valor", ["2026-13", "12-2026"])
def test_mes_invalido_lleva_prefijo_error(varios_meses, valor):
    r = correr(varios_meses, "--solo", "ventas", "--mes", valor)
    assert r.returncode != 0 and "ERROR: --mes debe ser AAAA-MM" in salida(r)


@pytest.mark.parametrize("solo", [None, "clientes", "ventas,clientes", "clientes,ventas", "hist"])
def test_mes_exige_solo_ventas(varios_meses, solo):
    """El revisor: --mes va solo con --solo ventas, y el error sale antes de leer o cargar nada."""
    xlsx_vacio(varios_meses / "CRM.xlsx", ("id", "cliente", "cuenta"))
    args = (["--solo", solo] if solo else []) + ["--mes", "2026-12"]
    r = correr(varios_meses, *args)
    s = salida(r)
    assert r.returncode != 0, s
    assert "ERROR: --mes va con --solo ventas" in s
    assert "Cargando" not in s and "Archivos que se toman:" not in s and "Ventas de" not in s


def test_mes_va_antes_que_duplicados(tmp_path):
    """Sin --solo ventas, el error de --mes sale antes de revisar la carpeta (aunque haya CRM duplicado)."""
    xlsx_vacio(tmp_path / "CRM.xlsx")
    xlsx_vacio(tmp_path / "CRM_anterior.xlsx")
    r = correr(tmp_path, "--mes", "2026-12")
    assert r.returncode != 0 and "ERROR: --mes va con --solo ventas" in salida(r)


def test_anio_sin_ventas_en_solo_no_imprime_ventas_de(varios_meses):
    xlsx_vacio(varios_meses / "CRM.xlsx", ("id", "cliente", "cuenta"))
    r = correr(varios_meses, "--solo", "clientes", "--anio", "2026")
    s = salida(r)
    assert r.returncode == 0, s
    assert "Ventas de" not in s
    assert "ventas: (ninguno)" in r.stdout
    assert "Cargando ventas" not in s and "Cargando clientes" in s


# ---------------------------------------------------------------- 4. --anio sigue funcionando
def test_anio_filtra_por_periodo_del_nombre(varios_meses):
    r = correr(varios_meses, "--solo", "ventas", "--anio", "2026")
    s = salida(r)
    assert r.returncode == 0, s
    linea = next(x for x in r.stdout.splitlines() if x.strip().startswith("ventas:"))
    assert linea.strip() == "ventas: VENTAS_2026_01_al12.xlsx, VENTAS_2026_11.xlsx, VENTAS_2026_12.xlsx", linea
    assert "VENTAS_DIC_2025.csv" not in s
    assert "Ventas de 2026: 3 archivos" in s
    for am in ("2026-01", "2026-11", "2026-12"):
        assert f"piezas Llanta Camión {am}" in s
    assert "piezas Llanta Camión 2025-12" not in s


def test_anio_2025_toma_el_csv(varios_meses):
    r = correr(varios_meses, "--solo", "ventas", "--anio", "2025")
    assert r.returncode == 0, salida(r)
    assert "ventas: VENTAS_DIC_2025.csv" in r.stdout


def test_sin_filtro_toma_todos_en_orden(varios_meses):
    assert [p.name for p in cd.archivos_ventas(varios_meses)] == [
        "VENTAS_DIC_2025.csv", "VENTAS_2026_01_al12.xlsx", "VENTAS_2026_11.xlsx", "VENTAS_2026_12.xlsx"]
    assert [p.name for p in cd.archivos_ventas(varios_meses, mes=(2026, 12))] == ["VENTAS_2026_12.xlsx"]
    assert [p.name for p in cd.archivos_ventas(varios_meses, anio=2026, mes=(2026, 1))] == ["VENTAS_2026_01_al12.xlsx"]
    assert cd.archivos_ventas(varios_meses, mes=(2026, 2)) == []


# ---------------------------------------------------------------- 5. "Archivos que se toman:"
def test_en_seco_muestra_archivo_exacto_de_cada_tipo(tmp_path):
    xlsx_vacio(tmp_path / "CRM_20261220.xlsx", ("id", "cliente", "cuenta"))
    xlsx_vacio(tmp_path / "REGIONES_PRUEBA.xlsx", ("sucursal", "region", "zona", "plaza"))
    ventas_xlsx(tmp_path / "VENTAS_2026_12.xlsx", _filas(2026, 12))
    ventas_csv(tmp_path / "VENTAS_NOV_2026.csv", _filas(2026, 11))
    r = correr(tmp_path, "--solo", "ventas")
    s = r.stdout
    assert r.returncode == 0, salida(r)
    assert "Archivos que se toman:" in s
    bloque = s.split("Archivos que se toman:")[1]
    assert "clientes (CRM): CRM_20261220.xlsx" in bloque
    assert "regiones: REGIONES_PRUEBA.xlsx" in bloque
    assert "contactos: (ninguno)" in bloque and "Crédito Express: (ninguno)" in bloque
    assert "ventas: VENTAS_NOV_2026.csv, VENTAS_2026_12.xlsx" in bloque
    # La lista va antes de cualquier carga.
    assert s.index("Archivos que se toman:") < s.index("Cargando")


# ---------------------------------------------------------------- 6. periodo_de_nombre
@pytest.mark.parametrize("nombre, esperado", [
    ("VENTAS_2026_12.xlsx", (2026, 12)),
    ("VENTAS_2026_01.csv", (2026, 1)),
    ("ventas_2026_12.xlsx", (2026, 12)),
    ("VENTAS_2026_12_al19.xlsx", (2026, 12)),
    ("VENTAS_2026_12 (1).xlsx", (2026, 12)),
    ("VENTAS_2026_01_al12.xlsx", (2026, 1)),
    ("VENTAS_DIC_2026.csv", (2026, 12)),
    ("VENTAS_ENE_2027.csv", (2027, 1)),
    ("ventas_dic_2026.csv", (2026, 12)),
    ("VENTAS_SEP_2026.xlsx", (2026, 9)),
    ("VENTAS_2026_13.xlsx", None),
    ("VENTAS_2026_00.xlsx", None),
    ("VENTAS_2026_1.xlsx", None),
    ("VENTAS_2026_123.xlsx", None),
    ("VENTAS_DIC_20261.csv", None),
    ("VENTAS_SET_2026.csv", None),
    ("VENTAS_DICIEMBRE_2026.csv", None),
    ("VENTAS_122026.csv", None),
    ("VENTAS_PRUEBA_122026.xlsx", None),
    ("VENTAS_PRUEBA.csv", None),
    ("X_VENTAS_2026_12.xlsx", None),
])
def test_periodo_de_nombre(nombre, esperado):
    assert cd.periodo_de_nombre(nombre) == esperado


# ---------------------------------------------------------------- 7. PREPARACION.md
def test_preparacion_habla_de_respaldos_fuera_de_datos():
    texto = (RAIZ / "PREPARACION.md").read_text(encoding="utf-8")
    assert r"C:\Datos\CRM-respaldo" in texto
    assert "D-77" in texto
