"""Carga de datos del ERP y de Evergreen a Supabase (C01-E2).

Uso:
    python scripts/cargar_datos.py --entorno dev --carpeta "C:\\Datos\\CRM-beta"
    python scripts/cargar_datos.py --entorno prod --carpeta "C:\\Datos\\CRM-beta"   (pide confirmación escrita)
    python scripts/cargar_datos.py --entorno dev --carpeta "C:\\Datos\\CRM-beta" --perfil

Usa la API REST de Supabase con la llave service_role del .env del entorno (nunca la imprime).
--perfil no escribe nada: imprime archivos, hojas, encabezados, conteos y valores de catálogo; nunca
nombres de clientes ni contactos.
"""
from __future__ import annotations

import time
import argparse
import getpass
import math
import re
import sys
import unicodedata
import uuid
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from comun import cargar_entorno, confirmar_produccion, requerir  # noqa: E402

LOTE = 1000
# Tiempos de espera del cliente HTTP (s). Los lotes y consultas cortas usan ESPERA. Los recálculos de después de la
# carga (zonas, potencial, base, metas, incorporación) corren en la base con el statement_timeout del service_role
# (3 min, 0006_reglas.sql): el cliente debe esperar MÁS que eso, o corta antes de que la base conteste (C-02 en
# producción: ReadTimeout a los 120 s en recalcular_zonas). Si la base los corta a los 3 min, se ve su error real.
ESPERA = 120
ESPERA_RECALCULO = 240
CAMPOS_CONTROL = ("idcliente", "anio", "mes", "fecha", "linea_negocio", "unidades", "segmento", "subsegmento", "producto")
NS_PROSPECTOS = uuid.UUID("6f1c1d1e-2b1a-4c55-9a0e-0c4d1f3a8b01")  # para ids estables de prospectos
SUBSEG_META = {"MACRO TRANSPORTISTAS", "GRANDES TRANSPORTISTAS", "MEDIANOS TRANSPORTISTAS",
               "CUENTAS MEDIANAS O REGIONALES"}

PERSONALES = ("cliente", "nombre", "contacto", "rfc", "mail", "correo", "tel", "cel", "direcc", "razon",
              "empresa", "colonia", "calle", "web", "nota", "puesto", "agrupador", "folio", "id", "cuenta", "cp",
              "descripcion")


# ------------------------------------------------------------------ limpieza
def norm_col(c) -> str:
    s = unicodedata.normalize("NFKD", str(c)).encode("ascii", "ignore").decode().lower().strip()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def texto(v):
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    # _x000D_ es el retorno de carro escapado de Excel; openpyxl lo deja escrito.
    s = re.sub(r"\s*[\r\n]+\s*", " ", str(v).replace("_x000D_", "\r")).strip()
    if s == "" or s.lower() in ("nan", "none", "(en blanco)", "(blank)", "(vacío)", "(vacio)", "nat"):
        return None
    return s


def clave(v):
    """IDs numéricos que Excel pudo leer como '12345.0'."""
    s = texto(v)
    if s is None:
        return None
    if re.fullmatch(r"-?\d+\.0+", s):
        s = s.split(".")[0]
    return s


def numero(v):
    """'$3754' -> 3754 ; '($4)' -> -4 ; '1,234.5' -> 1234.5 ; '12%' -> 12."""
    s = texto(v)
    if s is None:
        return None
    neg = s.startswith("(") and s.endswith(")") or s.startswith("-")
    s = re.sub(r"[^\d.]", "", s)
    if s in ("", "."):
        return None
    try:
        n = float(s)
    except ValueError:
        return None
    return -n if neg else n


def entero(v):
    n = numero(v)
    return None if n is None else int(round(n))


def booleano(v):
    s = texto(v)
    if s is None:
        return None
    return norm_col(s) in ("si", "s", "true", "1", "yes", "x")


def fecha(v):
    s = texto(v)
    if s is None:
        return None
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return None


def telefono(v):
    s = texto(v)
    if s is None:
        return None
    digitos = re.sub(r"\D", "", s)
    if digitos and (set(digitos) == {"1"} or set(digitos) == {"0"}):
        return None  # teléfonos falsos tipo 1111111111
    return s


# ------------------------------------------------------------------ lectura
def leer_excel(ruta: Path, hoja=0):
    import pandas as pd

    df = pd.read_excel(ruta, sheet_name=hoja, dtype=str)
    df.columns = [norm_col(c) for c in df.columns]
    return df


def buscar(carpeta: Path, patron: str) -> list[Path]:
    return sorted(p for p in carpeta.glob(patron) if p.is_file() and not p.name.startswith("~$"))


RESPALDOS = r"C:\Datos\CRM-respaldo"


def uno(carpeta: Path, patron: str) -> Path | None:
    """El único archivo que coincide con el patrón. D-77: si hay más de uno, se detiene; nunca escoge en silencio."""
    r = buscar(carpeta, patron)
    if len(r) > 1:
        sys.exit(f"ERROR: {len(r)} archivos coinciden con {patron} en {carpeta}:\n"
                 + "".join(f"  - {x.name}\n" for x in r)
                 + f"Deja solo el que se va a cargar; los respaldos van en {RESPALDOS}, fuera de la carpeta de datos (D-77).")
    return r[0] if r else None


MESES_CORTOS = ("ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC")


def periodo_de_nombre(nombre: str) -> tuple[int, int] | None:
    """Periodo de un archivo de ventas por su nombre: VENTAS_AAAA_MM.* o VENTAS_MMM_AAAA.* (D-60, D-77)."""
    stem = Path(nombre).stem.upper()
    m = re.match(r"VENTAS_(\d{4})_(\d{2})(?!\d)", stem)
    if m and 1 <= int(m.group(2)) <= 12:
        return int(m.group(1)), int(m.group(2))
    m = re.match(r"VENTAS_([A-Z]{3})_(\d{4})(?!\d)", stem)
    if m and m.group(1) in MESES_CORTOS:
        return int(m.group(2)), MESES_CORTOS.index(m.group(1)) + 1
    return None


def archivos_ventas(carpeta: Path, anio: int | None = None, mes: tuple[int, int] | None = None) -> list[Path]:
    """Archivos de ventas a cargar, uno por mes. D-77: se detiene si un archivo no dice su mes en el nombre o si dos
    archivos traen el mismo mes. Con --anio o --mes filtra por el periodo del nombre (no por números sueltos)."""
    todos = buscar(carpeta, "VENTAS_*.csv") + buscar(carpeta, "VENTAS_*.xlsx")
    sin = [p.name for p in todos if periodo_de_nombre(p.name) is None]
    if sin:
        sys.exit("ERROR: no reconozco el mes de estos archivos de ventas: " + ", ".join(sin)
                 + ".\nNómbralos VENTAS_AAAA_MM.xlsx (o VENTAS_MMM_AAAA.csv) o muévelos a " + RESPALDOS + " (D-77).")
    por_mes: dict[tuple[int, int], list[Path]] = {}
    for p in todos:
        por_mes.setdefault(periodo_de_nombre(p.name), []).append(p)
    dobles = {k: v for k, v in por_mes.items() if len(v) > 1}
    if dobles:
        sys.exit("ERROR: más de un archivo de ventas para el mismo mes:\n"
                 + "".join(f"  {a}-{m:02d}: {', '.join(x.name for x in v)}\n" for (a, m), v in sorted(dobles.items()))
                 + f"Deja uno por mes; los respaldos van en {RESPALDOS}, fuera de la carpeta de datos (D-77).")
    elegidos = sorted(por_mes.items())
    if anio:
        elegidos = [(k, v) for k, v in elegidos if k[0] == anio]
    if mes:
        elegidos = [(k, v) for k, v in elegidos if k == mes]
    return [v[0] for _, v in elegidos]


def col(df, *opciones):
    for o in opciones:
        if o in df.columns:
            return o
    return None


def valor(fila, df, *opciones):
    c = col(df, *opciones)
    return fila.get(c) if c else None


# ------------------------------------------------------------------ lectura de archivos del ERP (D-60)
def _df_archivo(ruta: Path, header=0):
    import pandas as pd

    if ruta.suffix.lower() == ".csv":
        df = pd.read_csv(ruta, dtype=str, encoding="utf-8-sig")
    else:
        df = pd.read_excel(ruta, dtype=str, header=header)
    df.columns = [norm_col(c) for c in df.columns]
    return df


def fila_ventas(f) -> dict | None:
    """Limpia un renglón de ventas del ERP. None si se descarta (sin idcliente, Total o Filtros)."""
    seg = texto(f.get("segmento"))
    if seg and re.match(r"(?i)^(total|filtros)", seg):
        return None
    idc = clave(f.get("idcliente"))
    fe = fecha(f.get("fecha"))
    if not idc or not fe:
        return None
    return {
        "fecha": fe, "anio": entero(f.get("anio")) or int(fe[:4]), "mes": entero(f.get("mes")) or int(fe[5:7]),
        "idcliente": idc, "cliente": texto(f.get("cliente")), "segmento": seg,
        "subsegmento": texto(f.get("subsegmento")), "agrupador": texto(f.get("agrupador")),
        "linea_negocio": texto(f.get("lineanegocio")), "familia": texto(f.get("familia")),
        "producto": texto(f.get("producto")), "sucursal": texto(f.get("sucursal")),
        "ejecutivo": texto(f.get("ejecutivo")), "venta": numero(f.get("venta")),
        "utilidad_bruta": numero(f.get("utilidad_bruta")), "unidades": numero(f.get("unidades")),
    }


def leer_ventas(ruta: Path) -> tuple[list[dict], int]:
    df = _df_archivo(ruta)
    filas, descartadas = [], 0
    for f in df.to_dict("records"):
        x = fila_ventas(f)
        if x is None:
            descartadas += 1
        else:
            filas.append(x)
    return filas, descartadas


# D-70: sucursales que REGIONES*.xlsx todavía no trae. Se agregan si el archivo no las tiene (el archivo manda si las trae).
REGIONES_COMPLEMENTO = (
    {"sucursal": "LOPEZ MATEOS", "region": "LLYASA", "zona": "ZONA BAJIO", "plaza": "PLAZA CELAYA"},
)


def leer_regiones(ruta: Path) -> list[dict]:
    df = _df_archivo(ruta)
    filas, vistos = [], set()
    for f in df.to_dict("records"):
        suc = texto(f.get("sucursal"))
        if not suc or suc in vistos:
            continue
        vistos.add(suc)
        filas.append({"sucursal": suc, "region": (texto(f.get("region")) or "").upper(), "zona": texto(f.get("zona")),
                      "plaza": texto(f.get("plaza")) or suc})
    filas += [dict(x) for x in REGIONES_COMPLEMENTO if x["sucursal"] not in vistos]
    return filas


def fecha_de_nombre(nombre: str) -> str | None:
    """'CRedito_Express_28112026.xlsx' -> '2026-11-28'."""
    m = re.search(r"_(\d{2})(\d{2})(\d{4})(?:\D|$)", nombre)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


def leer_credito_express(ruta: Path) -> list[dict]:
    """Lista de Cartera: encabezados en la fila 3."""
    df = _df_archivo(ruta, header=2)
    fl = fecha_de_nombre(ruta.name)
    if not fl:
        sys.exit(f"No encuentro la fecha de la lista en el nombre {ruta.name} (se espera _DDMMAAAA).")
    filas, vistos = [], set()
    for f in df.to_dict("records"):
        idc = clave(valor(f, df, "no", "no_", "numero"))
        if not idc or not re.fullmatch(r"\d+", idc) or idc in vistos:
            continue  # renglones de totales o vacíos
        vistos.add(idc)
        filas.append({"idcliente": idc, "cliente": texto(f.get("cliente")), "tipo": texto(f.get("tipocliente")),
                      "plazo": texto(f.get("plazo")), "limite": numero(f.get("limitecredito")),
                      "saldo": numero(valor(f, df, "saldo", "total")), "vencido": numero(f.get("vencido")),
                      "fecha_lista": fl, "archivo": ruta.name})
    return filas


# ------------------------------------------------------------------ REST
class Rest:
    def __init__(self, url: str, llave: str):
        import requests

        self.base = re.sub(r"/rest/v1/?$", "", url.rstrip("/")) + "/rest/v1"
        self.s = requests.Session()
        self.s.headers.update({"apikey": llave, "Content-Type": "application/json"})
        if llave.startswith("eyJ"):  # llave JWT clásica
            self.s.headers["Authorization"] = f"Bearer {llave}"

    def _r(self, metodo, ruta, espera=ESPERA, **kw):
        r = self.s.request(metodo, f"{self.base}/{ruta}", timeout=espera, **kw)
        if r.status_code >= 300:
            raise RuntimeError(f"{metodo} {ruta.split('?')[0]} -> {r.status_code}: {r.text[:400]}")
        return r

    def insertar(self, tabla, filas, upsert_en: str | None = None):
        cab = {"Prefer": "return=minimal"}
        ruta = tabla
        if upsert_en:
            cab["Prefer"] += ",resolution=merge-duplicates"
            ruta += f"?on_conflict={upsert_en}"
        for i in range(0, len(filas), LOTE):
            self._r("POST", ruta, json=filas[i:i + LOTE], headers=cab)

    def insertar_uno(self, tabla, fila):
        return self._r("POST", tabla, json=fila, headers={"Prefer": "return=representation"}).json()[0]

    def borrar(self, tabla, filtro):
        self._r("DELETE", f"{tabla}?{filtro}", headers={"Prefer": "return=minimal"})

    def actualizar(self, tabla, filtro, datos):
        self._r("PATCH", f"{tabla}?{filtro}", json=datos, headers={"Prefer": "return=minimal"})

    def contar(self, tabla, filtro=""):
        r = self._r("GET", f"{tabla}?select=*&limit=1{('&' + filtro) if filtro else ''}",
                    headers={"Prefer": "count=exact", "Range": "0-0"})
        return int(r.headers.get("Content-Range", "*/0").split("/")[-1])

    def rpc(self, fn, args=None, espera=ESPERA):
        r = self._r("POST", f"rpc/{fn}", espera=espera, json=args or {})
        return r.json() if r.content else None  # las funciones void devuelven cuerpo vacío


class SinBase:
    """Sustituto de Rest para --en-seco: no abre ninguna conexión; solo cuenta lo que se escribiría."""

    def __init__(self):
        self.renglones: dict[str, int] = {}

    def insertar(self, tabla, filas, upsert_en=None):
        self.renglones[tabla] = self.renglones.get(tabla, 0) + len(filas)

    def insertar_uno(self, tabla, fila):
        return {"id": 0}

    def borrar(self, tabla, filtro):
        pass

    def actualizar(self, tabla, filtro, datos):
        pass

    def contar(self, tabla, filtro=""):
        return 1  # en seco no se valida contra el catálogo existente

    def rpc(self, fn, args=None, espera=ESPERA):
        return None


def limpiar_nans(filas):
    return [{k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in f.items()} for f in filas]


# ------------------------------------------------------------------ cargas por tabla
class Carga:
    def __init__(self, rest: Rest, entorno: str):
        self.rest = rest
        self.entorno = entorno
        self.usuario = getpass.getuser()
        self.resumen: list[tuple[str, str, int]] = []

    def bitacora(self, tabla, archivo, renglones) -> int:
        fila = self.rest.insertar_uno("cargas", {"tabla": tabla, "archivo": archivo, "renglones": renglones,
                                                  "usuario": self.usuario, "entorno": self.entorno})
        self.resumen.append((tabla, archivo, renglones))
        return fila["id"]

    # --- sucursales (Mapeo Sucursales) ---
    def sucursales(self, evergreen: Path):
        df = leer_excel(evergreen, "Mapeo Sucursales")
        filas, vistos = [], set()
        for f in df.to_dict("records"):
            s = texto(f.get("sucursal"))
            if not s or s in vistos:
                continue
            vistos.add(s)
            filas.append({"sucursal": s, "ciudad": texto(f.get("ciudad")), "en_proyecto": bool(booleano(f.get("en_proyecto")))})
        self.rest.insertar("sucursales", filas, upsert_en="sucursal")
        self.bitacora("sucursales", evergreen.name, len(filas))

    # --- zonas.csv (opcional) ---
    def zonas(self, archivo: Path):
        import pandas as pd

        df = pd.read_csv(archivo, dtype=str, encoding="utf-8-sig")
        df.columns = [norm_col(c) for c in df.columns]
        zonas = [{"zona": texto(f["clave"]), "nombre": texto(f["valor"])}
                 for f in df.to_dict("records") if norm_col(f["tipo"]) == "zona" and texto(f["clave"])]
        asign = [(texto(f["clave"]), texto(f["valor"]))
                 for f in df.to_dict("records") if norm_col(f["tipo"]) == "sucursal" and texto(f["clave"])]
        if zonas:
            self.rest.insertar("zonas", zonas, upsert_en="zona")
        # Las sucursales sin renglón quedan sin zona.
        self.rest.actualizar("sucursales", "zona=not.is.null", {"zona": None})
        # Zonas que ya no vienen en el archivo: se quitan si nadie las usa (las PRUEBA_ son de las pruebas).
        if zonas and not isinstance(self.rest, SinBase):
            vigentes = ",".join(requests_quote(z["zona"]) for z in zonas)
            usadas = {p["zona"] for p in self.rest._r("GET", "perfiles?select=zona&zona=not.is.null").json()}
            viejas = [z["zona"] for z in self.rest._r("GET", f"zonas?select=zona&zona=not.in.({vigentes})&zona=not.like.PRUEBA_*").json()
                      if z["zona"] not in usadas]
            for z in viejas:
                self.rest.borrar("zonas", f"zona=eq.{requests_quote(z)}")
            if viejas:
                print(f"  zonas quitadas (ya no vienen en zonas.csv): {viejas}")
        sin = []
        for suc, zona in asign:
            if self.rest.contar("sucursales", f"sucursal=eq.{requests_quote(suc)}") == 0:
                sin.append(suc)
                continue
            self.rest.actualizar("sucursales", f"sucursal=eq.{requests_quote(suc)}", {"zona": zona})
        if sin:
            print(f"  AVISO zonas.csv: {len(sin)} sucursales no existen en el catálogo: {sin}")
        self.bitacora("zonas", archivo.name, len(zonas) + len(asign))

    # --- productos (CAT_Grupos) ---
    def productos(self, archivo: Path):
        df = leer_excel(archivo)
        filas, vistos = [], set()
        for f in df.to_dict("records"):
            k = clave(f.get("prodabrev"))
            if not k or k in vistos:
                continue
            vistos.add(k)
            filas.append({"prod_abrev": k, "grupo": texto(f.get("grupoproducto")), "descripcion": texto(f.get("proddesc")),
                          "linea": texto(f.get("lnabrev")), "tier": texto(f.get("segmento")), "medida": texto(f.get("medida")),
                          "posicion": texto(f.get("posabrev")), "servicio": texto(f.get("servabrev")),
                          "tipo": texto(f.get("tipoabrev")), "marca": texto(f.get("marca"))})
        self.rest.insertar("productos", filas, upsert_en="prod_abrev")
        self.bitacora("productos", archivo.name, len(filas))
        return vistos

    # --- clientes (CRM) ---
    def clientes(self, archivo: Path):
        df = leer_excel(archivo)
        filas, vistos, dup = [], set(), 0
        for f in df.to_dict("records"):
            idc = clave(f.get("id"))
            nombre = texto(f.get("cliente"))
            if any((texto(v) or "").lower().startswith("total general") for v in f.values()):
                continue
            if not idc:
                continue
            if idc in vistos:
                dup += 1
                continue
            vistos.add(idc)
            filas.append({
                "id_crm": idc, "cuenta": clave(f.get("cuenta")), "cliente": nombre or "(sin nombre)",
                "rfc": texto(f.get("rfc")), "agrupador": texto(f.get("agrupador")), "segmento": texto(f.get("segmento")),
                "subsegmento": texto(f.get("subsegmento")), "sucursal": texto(f.get("sucursal")),
                "asesor": texto(f.get("asesor")), "abreviacion": texto(f.get("abreviacion")), "status": texto(f.get("status")),
                "direccion": texto(f.get("direccion")), "colonia": texto(f.get("colonia")), "cp": clave(f.get("cp")),
                "poblacion": texto(f.get("poblacion")),
                "parque_vehicular": numero(f.get("suma_de_parque_vehicular")), "camiones": numero(f.get("suma_de_camiones")),
                "potencial_mensual": numero(f.get("suma_de_potimpmensual")), "venta_ult_mes": numero(f.get("suma_de_vtaultmes")),
                "venta_u365": numero(valor(f, df, "suma_de_vtau365", "suma_de_venta_u365")),
                "saldo_vigente": numero(f.get("suma_de_saldovig")), "saldo_vencido": numero(f.get("suma_de_saldo_venc")),
                "saldo_total": numero(f.get("suma_de_saldotot")),
            })
        # T-31: upsert sin borrar. clientes.cargado_en la pone el servidor (disparador de 0022). Los clientes que ya no vienen se quedan (E5) y nunca hay un momento con la tabla vacía. Manda lo que trae el archivo (D-87).
        self.rest.insertar("clientes", filas, upsert_en="id_crm")
        if dup:
            print(f"  AVISO clientes: {dup} ID repetidos ignorados")
        self.bitacora("clientes", archivo.name, len(filas))
        # C04-E2: los que ya no vienen se quedan, marcados ("No viene en el CRM del ...").
        if filas and not isinstance(self.rest, SinBase):
            # Si falla se avisa y se sigue: los pasos finales tienen que correr.
            try:
                n = self.rest.rpc("marcar_ausentes_crm", {"p_id_crm": filas[0]["id_crm"]}, espera=ESPERA_RECALCULO)
                print("  AVISO clientes: más del 5% de los vigentes no viene en el archivo; parece parcial y no se marcó a nadie"
                      if n == -1 else f"  clientes que dejaron de venir en este CRM (marcados): {n}")
            except Exception as e:  # noqa: BLE001
                print(f"  AVISO clientes: no se marcaron los que ya no vienen ({type(e).__name__}: {str(e)[:200]})")
        return filas

    # --- contactos ---
    def contactos(self, archivo: Path):
        df = leer_excel(archivo)
        filas, vistos = [], set()
        for f in df.to_dict("records"):
            k = (clave(f.get("sisflotafolio")), clave(f.get("sisflotacontfolio")))
            if not k[0] or not k[1] or k in vistos:
                continue
            vistos.add(k)
            nombre = texto(f.get("contacto"))
            filas.append({
                "sisflota_folio": k[0], "cont_folio": k[1], "cuenta": clave(f.get("cuenta_mizar")),
                "ciudad": texto(f.get("ciudad")), "descripcion": texto(f.get("descripcion")), "contacto": nombre,
                "puesto": texto(f.get("puesto")), "email": texto(f.get("email")), "telefono": telefono(f.get("telefono")),
                "celular": telefono(f.get("celular")),
                "nombre_generico": (nombre or "").strip().upper() in ("CONTACTO", "PENDIENTE", ""),
            })
        self.rest.borrar("contactos_crm", "sisflota_folio=not.is.null")
        self.rest.insertar("contactos_crm", filas)
        self.bitacora("contactos_crm", archivo.name, len(filas))
        return filas

    def sin_confirmar(self, meses: list[tuple[int, int]]) -> set[tuple[int, int]]:
        """D-86: avisa de los meses cerrados y pide confirmar. Devuelve los que no se confirmaron: se omiten y la carga sigue,
        para que los recálculos del final siempre corran."""
        if isinstance(self.rest, SinBase):
            return set()
        omitir = set()
        cerrados = {(x["anio"], x["mes"]) for x in self.rest._r("GET", "cierres_mes?select=anio,mes&estado=eq.cerrado").json()}
        for a, m in meses:
            if (a, m) not in cerrados:
                continue
            frase = f"CARGAR {a}-{m:02d}"
            print(f"  AVISO: {a}-{m:02d}: el mes está cerrado; la foto no cambia hasta reabrirlo.")
            try:
                escrito = input(f"  Escribe {frase} para cargarlo de todos modos: ").strip()
            except EOFError:
                escrito = ""
            if escrito != frase:
                print(f"  OMITIDO: no se tocaron las ventas de {a}-{m:02d}.")
                omitir.add((a, m))
        return omitir

    # --- ventas (reemplaza los meses de cada archivo) ---
    def ventas(self, archivos: list[Path], solo_mes: tuple[int, int] | None = None):
        t0 = time.time()
        todas, vistos = [], {}
        for archivo in archivos:
            filas, descartadas = leer_ventas(archivo)
            if solo_mes:
                # --mes: solo los renglones de ese mes, aunque el archivo traiga otros.
                otros = sum(1 for x in filas if (x["anio"], x["mes"]) != solo_mes)
                filas = [x for x in filas if (x["anio"], x["mes"]) == solo_mes]
                if otros:
                    print(f"  AVISO {archivo.name}: se omiten {otros} renglones de otros meses (--mes)")
                if not filas:
                    sys.exit(f"ERROR: {archivo.name} no trae renglones de {solo_mes[0]}-{solo_mes[1]:02d}; no se borró nada.")
            meses = sorted({(x["anio"], x["mes"]) for x in filas})
            for am in meses:
                if am in vistos:
                    print(f"  AVISO {archivo.name} trae {am[0]}-{am[1]:02d}, que ya venía en {vistos[am]}: queda el último archivo")
                vistos[am] = archivo.name
            omitir = self.sin_confirmar(meses)
            if omitir:
                filas = [x for x in filas if (x["anio"], x["mes"]) not in omitir]
                meses = [am for am in meses if am not in omitir]
                if not filas:
                    continue
            for a, m in meses:
                self.rest.borrar("ventas", f"anio=eq.{a}&mes=eq.{m}")
            todas = [x for x in todas if (x["anio"], x["mes"]) not in set(meses)]
            n = len(filas)
            carga_id = self.bitacora("ventas", archivo.name, n)
            for x in filas:
                x["carga_id"] = carga_id
            self.rest.insertar("ventas", filas)
            # Para los controles basta una proyección ligera (con ~370,000 renglones la memoria importa).
            todas.extend({k: x[k] for k in CAMPOS_CONTROL} for x in filas)
            del filas
            print(f"  ventas {archivo.name}: {n} renglones, meses {meses} ({time.time() - t0:,.0f} s acumulados)"
                  + (f"; descartadas {descartadas} filas sin idcliente o de Total/Filtros" if descartadas else ""))
        return todas

    # --- REGIONES (D-61) ---
    def regiones(self, archivo: Path):
        filas = leer_regiones(archivo)
        self.rest.borrar("regiones", "sucursal=not.is.null")
        self.rest.insertar("regiones", filas)
        self.bitacora("regiones", archivo.name, len(filas))
        if not isinstance(self.rest, SinBase):
            en_regiones = {f["sucursal"] for f in filas}
            sucs = {x["sucursal"] for x in self.rest._r("GET", "sucursales?select=sucursal").json()}
            sin = sorted(s for s in sucs - en_regiones if not s.startswith("PRUEBA"))
            print(f"  regiones: {len(filas)} sucursales; plazas {len({f['plaza'] for f in filas})}; "
                  f"regiones {sorted({f['region'] for f in filas})}")
            if sin:
                print(f"  AVISO sucursales del catálogo sin renglón en REGIONES: {len(sin)} {sin}")
        return filas

    # --- Crédito Express (D-57): reemplazo completo ---
    def credito_express(self, archivo: Path):
        filas = leer_credito_express(archivo)
        self.rest.borrar("credito_express", "idcliente=not.is.null")
        self.rest.insertar("credito_express", filas)
        self.bitacora("credito_express", archivo.name, len(filas))
        print(f"  crédito express: {len(filas)} clientes, lista del {filas[0]['fecha_lista'] if filas else '—'}")
        return filas

    # --- histórico mensual (hoja Ventas de Evergreen) ---
    def ventas_hist(self, evergreen: Path):
        df = leer_excel(evergreen, "Ventas")
        filas = []
        for f in df.to_dict("records"):
            a, m = entero(f.get("anio")), entero(f.get("mes"))
            if not a or not m:
                continue
            filas.append({
                "idcliente": clave(f.get("idcliente")), "cliente": texto(f.get("cliente")), "agrupador": texto(f.get("agrupador")),
                "subsegmento": texto(f.get("subsegmento")), "linea_negocio": texto(f.get("lineanegocio")),
                "sucursal": texto(f.get("sucursal")), "ejecutivo": texto(f.get("ejecutivo")), "anio": a, "mes": m,
                "venta": numero(f.get("venta")), "utilidad_bruta": numero(f.get("utilidad_bruta")),
                "piezas": numero(f.get("piezas_vendidas")), "ciudad": texto(f.get("ciudad")),
                "en_proyecto": booleano(f.get("en_proyecto")),
            })
        self.rest.borrar("ventas_hist_mensual", "id=gt.0")
        self.rest.insertar("ventas_hist_mensual", filas)
        self.bitacora("ventas_hist_mensual", evergreen.name, len(filas))

    # --- prospectos (T-04) ---
    def prospectos(self, evergreen: Path):
        filas, usados = [], set()
        control_si = 0
        hojas = [("Top Evergreen", True), ("Universo Transporte", False), ("Universo Otros Giros", False)]
        for hoja, es_top in hojas:
            df = leer_excel(evergreen, hoja)
            for f in df.to_dict("records"):
                empresa = texto(valor(f, df, "empresa_denue_crm", "empresa"))
                if not empresa:
                    continue
                if not es_top:
                    if booleano(f.get("en_top")):
                        control_si += 1
                        continue
                ciudad = texto(f.get("ciudad"))
                base = f"{norm_col(empresa)}|{norm_col(ciudad or '')}|{norm_col(texto(valor(f, df, 'razon_social')) or '')}"
                k, n = base, 1
                while k in usados:
                    n += 1
                    k = f"{base}|{n}"
                usados.add(k)
                filas.append({
                    "id": str(uuid.uuid5(NS_PROSPECTOS, k)), "empresa": empresa,
                    "razon_social": texto(f.get("razon_social")), "ciudad": ciudad,
                    "subsegmento_estimado": texto(f.get("subsegmento_evergreen")),
                    "lugar_top": entero(f.get("lugar")) if es_top else None, "en_top": es_top,
                    "tipo": texto(f.get("tipo")), "idcliente": clave(f.get("idcliente_cuenta")),
                    "giro": texto(f.get("giro")), "actividad": texto(f.get("actividad_scian")),
                    "unidades": numero(f.get("flota_crm")), "personal_ciudad": texto(f.get("personal_est_en_ciudad")),
                    "estados_presencia": texto(f.get("estados_con_presencia")), "municipio": texto(f.get("municipio")),
                    "direccion": texto(f.get("direccion")), "telefono": telefono(f.get("telefono")),
                    "correo": texto(f.get("correo")), "web": texto(f.get("web")), "fuente": texto(f.get("fuente")),
                    "confianza_cruce": texto(f.get("confianza_cruce")), "nota": texto(f.get("nota")), "origen": "evergreen",
                })
        self.rest.borrar("prospectos", "origen=eq.evergreen")
        self.rest.insertar("prospectos", filas)
        top = sum(1 for x in filas if x["en_top"])
        print(f"  prospectos: {len(filas)} (Top {top}); Universo con En Top = Sí: {control_si}"
              + ("" if control_si == top else f"  AVISO diferencia {control_si - top}"))
        self.bitacora("prospectos", evergreen.name, len(filas))
        return filas


def requests_quote(s: str) -> str:
    from urllib.parse import quote

    # PostgREST toma literal lo que sigue a eq.: sin comillas, solo codificado para la URL.
    return quote(s, safe="")


# ------------------------------------------------------------------ controles
def controles(c: Carga, clientes, ventas, productos, prospectos, en_seco=False):
    """Controles calculados, sin cifras "esperadas" fijas (D-60)."""
    print("\n== Controles ==")
    if clientes:
        print(f"clientes: {len(clientes):,}")
    if en_seco and c.rest.renglones.get("contactos_crm"):
        print(f"contactos: {c.rest.renglones['contactos_crm']:,}")
    if prospectos:
        print(f"prospectos Top Evergreen: {sum(1 for x in prospectos if x['en_top']):,}")
    if ventas:
        print(f"ventas (archivos de esta carga): {len(ventas):,}")
        if clientes:
            cuentas = {x["cuenta"] for x in clientes if x["cuenta"]}
            ids = {v["idcliente"] for v in ventas}
            sin = ids - cuentas
            print(f"cruce ventas.idcliente -> clientes.cuenta: {len(ids) - len(sin)}/{len(ids)} "
                  f"({100 * (len(ids) - len(sin)) / max(len(ids), 1):.1f}%)" + (f"  AVISO {len(sin)} sin cliente" if sin else ""))
        total: dict[tuple[int, int], float] = {}
        pilar: dict[tuple[int, int], float] = {}
        ult: dict[tuple[int, int], str] = {}
        for v in ventas:
            am = (v["anio"], v["mes"])
            ult[am] = max(ult.get(am, ""), v["fecha"])
            if v["linea_negocio"] == "LlantaCamion":
                total[am] = total.get(am, 0) + (v["unidades"] or 0)
                if v["segmento"] == "TYCMORS" and v["subsegmento"] in SUBSEG_META:
                    pilar[am] = pilar.get(am, 0) + (v["unidades"] or 0)
        for am in sorted(total):
            print(f"piezas Llanta Camión {am[0]}-{am[1]:02d} (al {ult[am]}): total {total[am]:,.0f} · Pilar 1 {pilar.get(am, 0):,.0f}")
        if productos:
            prods = {v["producto"] for v in ventas if v["producto"]}
            print(f"productos de ventas encontrados en catálogo: {len(prods & productos)}/{len(prods)}")
    if not en_seco:
        try:
            filas = c.rest.rpc("controles_fuentes") or []
            print("piezas por fuente (D-45; F1+F2+F3+Otros = total):")
            for f in filas:
                suma = f["F1"] + f["F2"] + f["F3"] + f["OTROS"]
                print(f"  {f['anio']}-{f['mes']:02d}: total {f['total']:,.0f} · F1 {f['F1']:,.0f} · F2 {f['F2']:,.0f} · "
                      f"F3 {f['F3']:,.0f} · Otros {f['OTROS']:,.0f}" + (" · mes cerrado" if f.get("cerrado") else "") + ("" if abs(suma - f["total"]) < 0.01 else "  AVISO no cuadra"))
        except RuntimeError as e:
            print(f"  (controles por fuente no disponibles: {str(e)[:120]})")
    if prospectos and not en_seco:
        ciudades = {x["ciudad"] for x in prospectos if x["ciudad"]}
        sin_zona = c.rest.contar("prospectos", "zona=is.null")
        print(f"prospectos: {len(prospectos)}; ciudades {len(ciudades)}; prospectos sin zona: {sin_zona}")
        try:
            sucs = c.rest._r("GET", "sucursales?select=ciudad").json()
            norm = {norm_col(s["ciudad"] or "") for s in sucs}
            sin_suc = sorted(ci for ci in ciudades if norm_col(ci) not in norm)
            print(f"ciudades de prospectos sin sucursal: {len(sin_suc)} {sin_suc[:15]}")
        except RuntimeError:
            pass


# ------------------------------------------------------------------ perfil (sin escribir)
def perfil(carpeta: Path) -> None:
    import pandas as pd

    archivos = sorted(p for p in carpeta.iterdir() if p.is_file())
    print("Archivos:", [p.name for p in archivos])
    for p in archivos:
        if p.suffix.lower() == ".xlsx":
            hojas = pd.read_excel(p, sheet_name=None, header=None, nrows=1, dtype=str)
            print(f"\n=== {p.name}: hojas {list(hojas)}")
            for hoja, df in hojas.items():
                # Solo la primera fila (encabezados); nunca renglones de datos.
                print(f"  -- hoja {hoja!r}: fila 0 = {[str(x) for x in df.iloc[0].tolist()] if len(df) else []}")
        elif p.suffix.lower() == ".csv":
            df = pd.read_csv(p, dtype=str, encoding="utf-8-sig", nrows=200000)
            print(f"\n=== {p.name}: {len(df)} renglones, columnas {list(df.columns)}")
            describir(df)


def describir(df) -> None:
    for c in df.columns:
        n = df[c].nunique(dropna=True)
        txt = f"    {c}: {df[c].notna().sum()} no nulos, {n} distintos"
        if n <= 40 and not any(p in norm_col(c) for p in PERSONALES):
            txt += f" -> {sorted(map(str, df[c].dropna().unique()))}"
        print(txt)


# ------------------------------------------------------------------ main
def _meses_de_ventas(rest) -> list[tuple[int, int]]:
    """Meses (anio, mes) de la primera a la última venta cargada, por las mismas columnas que filtra
    recalcular_zonas_mes (índice ventas_anio_mes_idx: dos consultas). Incluye los meses intermedios sin ventas."""
    def extremo(orden):
        filas = rest._r("GET", f"ventas?select=anio,mes&order=anio.{orden},mes.{orden}&limit=1").json()
        return (int(filas[0]["anio"]), int(filas[0]["mes"])) if filas else None
    desde, hasta = extremo("asc"), extremo("desc")
    if not desde:
        return []
    meses, (y, m) = [], desde
    while (y, m) <= hasta:
        meses.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return meses


def recalculos(c, congelar: bool = True) -> None:
    """Pasos finales de toda carga: un RPC por paso y uno por mes de ventas (0019).

    En producción, recalcular_zonas() de una sola vez no terminó ni con 15 min con la serie completa
    (C-02-produccion.md §2c). Orden: primero la zona de los clientes (las ventas la toman de ahí), luego las
    ventas mes por mes, luego potencial, base, metas e incorporación.
    """
    import requests  # solo con base (en seco no se usa)

    t_total = time.perf_counter()

    def paso(texto, fn, args=None):
        t0 = time.perf_counter()
        print(f"{texto}…", end=" ", flush=True)
        try:
            r = c.rest.rpc(fn, args, espera=ESPERA_RECALCULO)
        except (RuntimeError, requests.exceptions.Timeout) as e:
            print()
            sys.exit(f"El paso {fn} no terminó ({type(e).__name__}: {str(e)[:300]}).\n"
                     "Los datos cargados se quedan. Revisa y vuelve a correr solo los pasos finales:\n"
                     "  python scripts/cargar_datos.py --entorno <dev|prod> --carpeta <carpeta> --solo recalculos")
        print(f"{time.perf_counter() - t0:.1f} s" + (f" · {r}" if r not in (None, "") and not isinstance(r, dict) else ""), flush=True)
        return r

    # D-87: ya no hay ediciones en el CRM beta que conciliar; manda lo que trae el archivo.
    paso("Zonas de clientes, histórico, prospectos y cuentas", "recalcular_zonas_sin_ventas")
    try:
        meses = _meses_de_ventas(c.rest)
    except (RuntimeError, requests.exceptions.RequestException) as e:
        sys.exit(f"No se pudieron leer los meses de ventas ({type(e).__name__}: {str(e)[:300]}).\n"
                 "Vuelve a correr: python scripts/cargar_datos.py --entorno <dev|prod> --carpeta <carpeta> --solo recalculos")
    print(f"Zonas de ventas: {len(meses)} meses, un RPC por mes (el número = renglones que cambiaron de zona)")
    t_z = time.perf_counter()
    for y, m in meses:
        paso(f"  {y}-{m:02d}", "recalcular_zonas_mes", {"p_anio": y, "p_mes": m})
    print(f"  zonas de ventas: {time.perf_counter() - t_z:.1f} s en total", flush=True)
    paso("Potencial y participación (clientes)", "recalcular_potencial")
    # D-46: la base se congela una sola vez; la carga solo la crea si aún no existe. Recongelar = admin.
    # T-14: las metas no se regeneran solas después; con base nueva, el admin corre generar_metas(true).
    if not congelar:
        print("  Carga parcial (--anio): la base no se congela. Termina los demás años y luego corre la carga sin"
              " --anio, que la congela si aún no existe. No la congeles a mano entre corridas.")
    elif c.rest.contar("ventas") > 0:
        if c.rest.contar("cuentas_base") == 0:
            paso("Congelando cuentas base (primera vez)", "congelar_base")
        else:
            print("Cuentas base: ya existen, no se tocan (recongelar = admin, D-46)")
        # Por separado de la base: si una corrida congeló y se cortó en las metas, la siguiente las genera.
        # generar_metas(false) no sobrescribe (on conflict do nothing); reemplazarlas es del admin (T-14).
        if c.rest.contar("metas_fuente") == 0:
            paso("Generando metas (meses)", "generar_metas", {"p_reemplazar": False})
        else:
            print("Metas: ya existen, no se tocan (regenerarlas = admin: select public.generar_metas(true), T-14)")
    paso("Actualizando incorporación (expedientes revisados)", "actualizar_incorporacion")
    print(f"Pasos finales: {time.perf_counter() - t_total:.1f} s en total", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--entorno", choices=["dev", "prod"], help="obligatorio salvo con --en-seco")
    ap.add_argument("--en-seco", action="store_true",
                    help="lee y limpia los archivos sin conectarse a ninguna base; imprime conteos y controles")
    ap.add_argument("--carpeta", required=True)
    ap.add_argument("--perfil", action="store_true")
    ap.add_argument("--anio", type=int, help="solo los archivos de ventas de ese año (VENTAS_AAAA_MM.xlsx o VENTAS_MMM_AAAA.csv); carga parcial: no congela la base")
    ap.add_argument("--mes", help="solo el archivo de ventas de ese mes, AAAA-MM (D-77); carga parcial: no congela la base")
    ap.add_argument("--solo", help="tablas a cargar separadas por coma (sucursales,zonas,regiones,productos,clientes,"
                                   "contactos,ventas,hist,prospectos,credito), o 'recalculos': no carga nada y solo corre"
                                   " los pasos finales (zonas mes por mes, potencial, base, metas, incorporación)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    mes = None
    if a.mes:
        m = re.fullmatch(r"(\d{4})-(\d{2})", a.mes.strip())
        if not m or not 1 <= int(m.group(2)) <= 12:
            sys.exit("ERROR: --mes debe ser AAAA-MM, p. ej. 2026-12")
        mes = (int(m.group(1)), int(m.group(2)))
        if a.anio and a.anio != mes[0]:
            sys.exit("ERROR: --anio y --mes no coinciden")
    parcial = bool(a.anio or mes)
    carpeta = Path(a.carpeta)
    if not carpeta.is_dir():
        sys.exit(f"No existe la carpeta {carpeta}")
    if a.perfil:
        perfil(carpeta)
        return

    if a.en_seco:
        # No se leen credenciales ni se abre conexión alguna.
        c = Carga(SinBase(), "seco")
        print("EN SECO: no se conecta a ninguna base.")
    else:
        if not a.entorno:
            sys.exit("Falta --entorno dev|prod (o usa --en-seco)")
        env = cargar_entorno(a.entorno)
        sufijo = a.entorno.upper()
        url = requerir(env, f"SUPABASE_URL_{sufijo}")
        llave = requerir(env, f"SUPABASE_SERVICE_KEY_{sufijo}")
        if a.entorno == "prod":
            confirmar_produccion("CARGAR PRODUCCION")
        c = Carga(Rest(url, llave), a.entorno)
    solo = set((a.solo or "sucursales,zonas,regiones,productos,clientes,contactos,ventas,hist,prospectos,credito").split(","))
    if mes and solo != {"ventas"}:
        # D-77: --mes solo recarga ventas; así un error del archivo ocurre antes de reemplazar cualquier tabla.
        sys.exit("ERROR: --mes va con --solo ventas (p. ej. --solo ventas --mes 2026-12)")
    if "recalculos" in solo:
        if len(solo) > 1:
            sys.exit("--solo recalculos va solo, sin otras tablas")
        if a.en_seco:
            sys.exit("--solo recalculos necesita --entorno dev|prod (no hay nada que leer en seco)")
        recalculos(c, congelar=not parcial)
        return

    evergreen = uno(carpeta, "Evergreen_Base_Clientes_TyCMORS*.xlsx")
    crm, cont, cat = uno(carpeta, "CRM*.xlsx"), uno(carpeta, "CONTACTOS*.xlsx"), uno(carpeta, "CAT_Grupos*.xlsx")
    zonas, regiones = uno(carpeta, "zonas.csv"), uno(carpeta, "REGIONES*.xlsx")
    # D-60: Excel del ERP o CSV, uno por mes (D-77: dos archivos del mismo mes detienen la carga).
    ventas = archivos_ventas(carpeta, a.anio, mes) if "ventas" in solo else []
    if a.anio and "ventas" in solo:
        print(f"Ventas de {a.anio}: {len(ventas)} archivos")
    if mes:
        print(f"Ventas de {mes[0]}-{mes[1]:02d}: {len(ventas)} archivo(s)")
        if not ventas:
            sys.exit(f"ERROR: no hay archivo de ventas de {mes[0]}-{mes[1]:02d} en {carpeta}")
    credito = uno(carpeta, "C[Rr]edito_Express_*.xlsx")

    # D-77: el archivo exacto que se toma para cada tipo (también en seco).
    print("Archivos que se toman:")
    for et, x in (("sucursales/histórico/prospectos", evergreen), ("clientes (CRM)", crm), ("contactos", cont),
                  ("productos", cat), ("zonas", zonas), ("regiones", regiones), ("Crédito Express", credito)):
        print(f"  {et}: {x.name if x else '(ninguno)'}")
    print(f"  ventas: {', '.join(v.name for v in ventas) if ventas else '(ninguno)'}")

    clientes_f, ventas_f, productos_f, prospectos_f = [], [], set(), []
    if evergreen and "sucursales" in solo:
        print("Cargando sucursales…"); c.sucursales(evergreen)
    if zonas and "zonas" in solo:
        print("Cargando zonas…"); c.zonas(zonas)
    if regiones and "regiones" in solo:
        print("Cargando regiones…"); c.regiones(regiones)
    if cat and "productos" in solo:
        print("Cargando productos…"); productos_f = c.productos(cat)
    if crm and "clientes" in solo:
        print("Cargando clientes…"); clientes_f = c.clientes(crm)
    if cont and "contactos" in solo:
        print("Cargando contactos…"); c.contactos(cont)
    if ventas and "ventas" in solo:
        print("Cargando ventas…"); ventas_f = c.ventas(ventas, mes)
    if evergreen and "hist" in solo:
        print("Cargando histórico mensual…"); c.ventas_hist(evergreen)
    if evergreen and "prospectos" in solo:
        print("Cargando prospectos…"); prospectos_f = c.prospectos(evergreen)
    if credito and "credito" in solo:
        print("Cargando Crédito Express…"); c.credito_express(credito)

    if not a.en_seco:
        recalculos(c, congelar=not parcial)

    print("\n== Renglones " + ("leídos (en seco) ==" if a.en_seco else "cargados =="))
    for tabla, archivo, n in c.resumen:
        print(f"  {tabla:22} {n:>8,}  ({archivo})")
    if clientes_f or ventas_f or not a.en_seco:
        controles(c, clientes_f, ventas_f, productos_f, prospectos_f, a.en_seco)


if __name__ == "__main__":
    main()
