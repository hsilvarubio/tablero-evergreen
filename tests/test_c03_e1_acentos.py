"""C03-E1 · Acentos y ñ (D-79).

1. Ningún archivo del repositorio (fuera de vendor/) trae doble codificación ni BOM, y todos son UTF-8.
2. En dev, ni las funciones/vistas de public ni los textos de las tablas propias de la app la traen.
3. Simulación de producción (dentro de una transacción que se revierte): se daña una función real, un
   renglón de dias_inhabiles y una vista sintética; 0020_c03_acentos.sql los deja como estaban.
4. Candado: 0020 pegado con la codificación equivocada falla sin cambiar nada.

Los caracteres buscados se escriben SOLO como escapes (\\u00c3, \\u00c2) para que la prueba no se detecte
a sí misma.
"""
from __future__ import annotations

import re
import subprocess

import psycopg
import pytest

from utilerias_sql import MIGRACIONES, RAIZ, PEQUENOS, crear_cuenta, db, uno, todos  # noqa: F401

A_TILDE, A_CIRC = "\u00c3", "\u00c2"
PATRON_PY = re.compile("[\u00c3\u00c2].", re.S)
PATRON_PG = "[\u00c3\u00c2]."
EXTENSIONES = {".html", ".js", ".css", ".sql", ".py", ".md"}
BOM = b"\xef\xbb\xbf"

# Lista cerrada que 0020 repara (en ese orden); en todas las demás tablas solo cuenta y avisa.
REPARAR = ["subsegmentos", "zonas", "configuracion", "dias_inhabiles", "ejecutivas_negociacion", "expediente_eventos",
           "metas_detalle", "metas_fuente", "bases_mensuales"]
# Tablas con datos que vienen del ERP: en dev pueden traer nombres reales, así que la revisión de dev no las exige
# limpias (0020 tampoco las toca). Las demás tablas de la app sí deben estar limpias en dev.
ERP_ORIGEN = {"clientes", "ventas", "ventas_hist_mensual", "contactos_crm", "productos", "prospectos",
              "credito_express", "regiones", "sucursales", "cargas_staging", "cargas_pendientes", "_migraciones"}

ARCHIVO_0020 = MIGRACIONES / "0020_c03_acentos.sql"


# ------------------------------------------------------------------ utilerías
def danar_cp1252(s: str) -> str:
    """UTF-8 leído como Windows-1252; los 5 bytes que cp1252 no define pasan como chr(b) (así los deja el SQL Editor)."""
    out = []
    for b in s.encode("utf-8"):
        try:
            out.append(bytes([b]).decode("cp1252"))
        except UnicodeDecodeError:
            out.append(chr(b))
    return "".join(out)


def danar_latin1(s: str) -> str:
    """UTF-8 leído como Latin-1 (0x80–0x9F quedan como controles C1)."""
    return s.encode("utf-8").decode("latin-1")


def archivos_del_repo() -> list:
    salida = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=RAIZ,
                            capture_output=True, check=True).stdout.decode("utf-8")
    rutas = []
    for linea in salida.splitlines():
        if not linea or linea.startswith("vendor/"):
            continue
        p = RAIZ / linea
        if p.suffix.lower() in EXTENSIONES and p.is_file():
            rutas.append(p)
    return rutas


def correr_0020(cn, texto: str | None = None) -> None:
    cn.execute(texto if texto is not None else ARCHIVO_0020.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ 1. archivos
def test_utilerias_de_dano_producen_las_secuencias():
    # Si estas funciones no dañan, el resto de las pruebas no probaría nada.
    for f in (danar_cp1252, danar_latin1):
        d = f("año · qué bajó ñ Í")
        assert PATRON_PY.search(d), f.__name__
        assert d != "año · qué bajó ñ Í"


def test_archivos_del_repo_utf8_sin_bom_ni_doble_codificacion():
    rutas = archivos_del_repo()
    assert len(rutas) > 50, "git ls-files no regresó los archivos esperados"
    malos = []
    for p in rutas:
        datos = p.read_bytes()
        rel = p.relative_to(RAIZ).as_posix()
        if datos.startswith(BOM):
            malos.append(f"{rel}: empieza con BOM")
        try:
            texto = datos.decode("utf-8")
        except UnicodeDecodeError as e:
            malos.append(f"{rel}: no es UTF-8 ({e.start})")
            continue
        for n, linea in enumerate(texto.splitlines(), 1):
            m = PATRON_PY.search(linea)
            if rel == "docs/reportes/C-03-produccion.md":
                break  # explica la reparación: trae a propósito el texto dañado y la consulta que lo busca
            if m:
                malos.append(f"{rel}:{n}: {m.group(0).encode('unicode_escape').decode()}")
                break
    assert not malos, "\n".join(malos)


def test_el_buscador_de_archivos_detectaria_el_error(tmp_path):
    # Reintroducir el error en un archivo sí lo marca (no hay falsos negativos por cómo se busca).
    p = tmp_path / "x.js"
    p.write_bytes(danar_cp1252("const t = 'qué bajó · año';").encode("utf-8"))
    assert PATRON_PY.search(p.read_bytes().decode("utf-8"))


# ------------------------------------------------------------------ 2. base de dev
def test_dev_funciones_y_vistas_sin_doble_codificacion(db):
    funciones = todos(db, "select p.oid::regprocedure::text from pg_proc p join pg_namespace s on s.oid = p.pronamespace "
                          "where s.nspname = 'public' and p.prosrc ~ %s", (PATRON_PG,))
    vistas = todos(db, "select viewname from pg_views where schemaname = 'public' and definition ~ %s", (PATRON_PG,))
    assert funciones == [] and vistas == [], (funciones, vistas)


def test_dev_textos_de_tablas_de_la_app_sin_doble_codificacion(db):
    existentes = {r[0] for r in todos(db, "select table_name from information_schema.tables "
                                          "where table_schema = 'public' and table_type = 'BASE TABLE'")}
    for t in REPARAR:
        assert t in existentes, f"falta la tabla {t}"
    # 0020 solo cubre text/varchar. Aquí también se revisan jsonb/json/arreglos (más estricto que la migración):
    # si algún día aparece daño ahí, esta prueba lo marca aunque 0020 no lo repare.
    cols = todos(db, "select table_name, column_name from information_schema.columns where table_schema = 'public' "
                     "and data_type in ('text', 'character varying', 'jsonb', 'json', 'ARRAY')")
    malos = []
    for tabla, col in cols:
        if tabla not in existentes or tabla in ERP_ORIGEN:
            continue
        n = uno(db, f'select count(*) from public."{tabla}" where "{col}"::text ~ %s', (PATRON_PG,))
        if n:
            malos.append(f"{tabla}.{col}: {n}")
    assert not malos, malos


def test_dev_textos_con_acento_esperados_estan_bien(db):
    assert uno(db, "select motivo from public.dias_inhabiles where fecha = '2026-12-31'") == "Fin de año"
    src = uno(db, "select pg_get_functiondef('public.agenda_edn'::regproc)")
    assert "vs año anterior" in src and " · " in src and "por qué bajó" in src


# ------------------------------------------------------------------ 3. simulación de producción
@pytest.fixture()
def tx(db):
    with db.transaction(force_rollback=True):
        yield db


def _danar_y_reparar(cn, danar):
    original = uno(cn, "select pg_get_functiondef('public.agenda_edn'::regproc)")
    assert "año" in original and "·" in original and "qué bajó" in original
    danada = danar(original)
    assert PATRON_PY.search(danada)
    cn.execute(danada)
    assert uno(cn, "select pg_get_functiondef('public.agenda_edn'::regproc)") == danada

    motivo = "PRUEBA_ Día de prueba · año ñ"
    cn.execute("insert into public.dias_inhabiles (fecha, motivo) values ('2099-12-31', %s)", (danar(motivo),))

    literal = "PRUEBA_ qué bajó · año"
    cn.execute("create view public.prueba_c03_vista with (security_invoker=true) as select %s::text as t"
               .replace("%s", "'" + danar(literal).replace("'", "''") + "'"))
    assert PATRON_PY.search(uno(cn, "select t from public.prueba_c03_vista"))

    correr_0020(cn)

    assert uno(cn, "select pg_get_functiondef('public.agenda_edn'::regproc)") == original
    assert uno(cn, "select motivo from public.dias_inhabiles where fecha = '2099-12-31'") == motivo
    assert uno(cn, "select t from public.prueba_c03_vista") == literal
    opciones = uno(cn, "select reloptions from pg_class where oid = 'public.prueba_c03_vista'::regclass")
    assert opciones and "security_invoker=true" in opciones
    # Nada más quedó dañado en public.
    assert uno(cn, "select count(*) from pg_proc p join pg_namespace s on s.oid = p.pronamespace "
                   "where s.nspname = 'public' and p.prosrc ~ %s", (PATRON_PG,)) == 0
    assert uno(cn, "select count(*) from pg_views where schemaname = 'public' and definition ~ %s", (PATRON_PG,)) == 0


def test_0020_repara_dano_windows_1252(tx):
    _danar_y_reparar(tx, danar_cp1252)


def test_0020_repara_dano_latin1(tx):
    _danar_y_reparar(tx, danar_latin1)


def test_0020_sin_dano_no_cambia_nada(tx):
    antes = uno(tx, "select md5(string_agg(pg_get_functiondef(p.oid), '' order by p.oid)) from pg_proc p "
                    "join pg_namespace s on s.oid = p.pronamespace where s.nspname = 'public' and p.prokind = 'f' "
                    "and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e')")
    motivos = todos(tx, "select fecha, motivo from public.dias_inhabiles order by fecha")
    correr_0020(tx)
    despues = uno(tx, "select md5(string_agg(pg_get_functiondef(p.oid), '' order by p.oid)) from pg_proc p "
                      "join pg_namespace s on s.oid = p.pronamespace where s.nspname = 'public' and p.prokind = 'f' "
                      "and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e')")
    assert antes == despues
    assert todos(tx, "select fecha, motivo from public.dias_inhabiles order by fecha") == motivos


def test_0020_no_toca_datos_del_erp(tx):
    # Un nombre de cliente con esas secuencias (raro pero legítimo) no se cambia: solo se avisa.
    nombre = "PRUEBA_" + danar_cp1252("Transportes Peña")
    tx.execute("insert into public.clientes (id_crm, cuenta, cliente, segmento, subsegmento, status) "
               "values ('PRUEBA_C03E1', 'PRUEBA_C03E1', %s, 'TYCMORS', 'GRANDES TRANSPORTISTAS', 'ACTIVO')", (nombre,))
    avisos = []
    tx.add_notice_handler(lambda d: avisos.append(d.message_primary))
    correr_0020(tx)
    assert uno(tx, "select cliente from public.clientes where id_crm = 'PRUEBA_C03E1'") == nombre
    assert any("clientes.cliente" in a and "no se tocan" in a for a in avisos), avisos


def test_0020_no_toca_texto_de_tablas_fuera_de_la_lista(tx):
    # (c) Texto capturado en una tabla de la app fuera de la lista cerrada: no se toca, solo se avisa.
    texto = "PRUEBA_" + danar_cp1252("Operación de prueba · año")
    tx.execute("insert into public.negociaciones (cliente_texto, notas) values (%s, %s)", (texto, texto))
    avisos = []
    tx.add_notice_handler(lambda d: avisos.append(d.message_primary))
    correr_0020(tx)
    assert uno(tx, "select notas from public.negociaciones where cliente_texto = %s", (texto,)) == texto
    for c in ("negociaciones.cliente_texto", "negociaciones.notas"):
        assert any(c in a and "no se tocan" in a for a in avisos), (c, avisos)


def test_0020_subsegmento_solo_danado_se_repara_con_su_cuenta(tx):
    # (a) Solo existe el renglón dañado: el update de la llave primaria cascada a cuentas.
    malo = danar_cp1252(PEQUENOS)
    assert malo != PEQUENOS
    tx.execute("update public.subsegmentos set subsegmento = %s where subsegmento = %s", (malo, PEQUENOS))
    cid = crear_cuenta(tx, "PRUEBA_C03 Pequeño", zona=None, subsegmento=malo, ciudad=None)
    assert uno(tx, "select subsegmento from public.cuentas where id = %s", (cid,)) == malo
    correr_0020(tx)
    assert uno(tx, "select count(*) from public.subsegmentos where subsegmento = %s", (PEQUENOS,)) == 1
    assert uno(tx, "select count(*) from public.subsegmentos where subsegmento = %s", (malo,)) == 0
    assert uno(tx, "select subsegmento from public.cuentas where id = %s", (cid,)) == PEQUENOS


def test_0020_subsegmento_correcto_y_danado_se_unen(tx):
    # (b) Existen el correcto y el dañado: la cuenta pasa al correcto y el dañado desaparece.
    malo = danar_cp1252(PEQUENOS)
    tx.execute("insert into public.subsegmentos (subsegmento, segmento, cuenta_meta, abre_expediente, orden, corto) "
               "select %s, segmento, cuenta_meta, abre_expediente, orden, corto from public.subsegmentos "
               "where subsegmento = %s", (malo, PEQUENOS))
    antes = uno(tx, "select row_to_json(s)::jsonb - 'subsegmento' from public.subsegmentos s where subsegmento = %s",
                (PEQUENOS,))
    cid = crear_cuenta(tx, "PRUEBA_C03 Pequeño dos", zona=None, subsegmento=malo, ciudad=None)
    correr_0020(tx)
    assert uno(tx, "select count(*) from public.subsegmentos where subsegmento = %s", (malo,)) == 0
    assert uno(tx, "select row_to_json(s)::jsonb - 'subsegmento' from public.subsegmentos s where subsegmento = %s",
               (PEQUENOS,)) == antes
    assert uno(tx, "select subsegmento from public.cuentas where id = %s", (cid,)) == PEQUENOS


# ------------------------------------------------------------------ 4. candado
@pytest.mark.parametrize("danar", [danar_cp1252, danar_latin1], ids=["cp1252", "latin1"])
def test_candado_0020_pegado_mal_falla_y_no_cambia_nada(tx, danar):
    tx.execute("insert into public.dias_inhabiles (fecha, motivo) values ('2099-12-30', %s)",
               (danar("PRUEBA_ año"),))
    texto = danar(ARCHIVO_0020.read_text(encoding="utf-8"))
    assert "length('ñ')" not in texto
    with pytest.raises(psycopg.errors.RaiseException, match="codificaci.*equivocada"):
        with tx.transaction():
            correr_0020(tx, texto)
    # El savepoint se revirtió: la función temporal no se creó y el renglón dañado sigue igual.
    assert uno(tx, "select count(*) from pg_proc where proname = 'desdoblar' "
                   "and pronamespace = pg_my_temp_schema()") == 0
    assert uno(tx, "select motivo from public.dias_inhabiles where fecha = '2099-12-30'") == danar("PRUEBA_ año")
