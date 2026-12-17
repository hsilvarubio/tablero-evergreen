"""Alta de usuarios en Supabase Auth y sus perfiles (C01-E2 §2, D-05).

Uso:
    python scripts/crear_usuarios.py --entorno dev --archivo "C:\\Datos\\CRM-beta\\usuarios.csv"
    python scripts/crear_usuarios.py --entorno dev --pruebas      (usuarios PRUEBA_ de cada rol, solo dev)

usuarios.csv: nombre,correo,rol,zona. Los renglones sin correo se omiten.
- Usuario nuevo: correo confirmado, contraseña temporal aleatoria de 14 caracteres,
  perfil con rol y zona, debe_cambiar_password = true. La contraseña se muestra UNA vez en pantalla.
- Usuario existente: solo actualiza nombre, rol y zona.
"""
from __future__ import annotations

import argparse
import re
import secrets
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from comun import RAIZ, cargar_entorno, confirmar_produccion, requerir  # noqa: E402

ROLES = {"admin", "direccion", "comercial", "puente", "negociacion", "edn", "coord_ca"}
ALFABETO = string.ascii_letters + string.digits + "#%+-=?"
DOMINIO_PRUEBAS = "pruebas.llyasa.com"


def contrasena(n: int = 14) -> str:
    while True:
        p = "".join(secrets.choice(ALFABETO) for _ in range(n))
        if any(c.islower() for c in p) and any(c.isupper() for c in p) and any(c.isdigit() for c in p):
            return p


class Admin:
    def __init__(self, url: str, llave: str):
        import requests

        base = re.sub(r"/rest/v1/?$", "", url.rstrip("/"))
        self.auth = base + "/auth/v1/admin/users"
        self.rest = base + "/rest/v1"
        self.s = requests.Session()
        self.s.headers.update({"apikey": llave, "Content-Type": "application/json"})
        if llave.startswith("eyJ"):
            self.s.headers["Authorization"] = f"Bearer {llave}"

    def _ok(self, r):
        if r.status_code >= 300:
            raise RuntimeError(f"{r.request.method} {r.url.split('?')[0]} -> {r.status_code}: {r.text[:300]}")
        return r

    def buscar_por_correo(self, correo: str):
        # El perfil guarda el correo; si no hay perfil, se recorre la lista de Auth.
        r = self._ok(self.s.get(f"{self.rest}/perfiles", params={"correo": f"eq.{correo}", "select": "id"}))
        if r.json():
            return r.json()[0]["id"]
        pagina = 1
        while True:
            r = self._ok(self.s.get(self.auth, params={"page": pagina, "per_page": 200}))
            usuarios = r.json().get("users", [])
            for u in usuarios:
                if (u.get("email") or "").lower() == correo:
                    return u["id"]
            if len(usuarios) < 200:
                return None
            pagina += 1

    def crear(self, correo: str, password: str, nombre: str) -> str:
        r = self._ok(self.s.post(self.auth, json={"email": correo, "password": password, "email_confirm": True,
                                                  "user_metadata": {"nombre": nombre}}))
        return r.json()["id"]

    def cambiar_password(self, uid: str, password: str):
        self._ok(self.s.put(f"{self.auth}/{uid}", json={"password": password}))

    def perfil(self, fila: dict, actualizar_solo: bool):
        cab = {"Prefer": "return=minimal,resolution=merge-duplicates"}
        datos = {k: v for k, v in fila.items() if not (actualizar_solo and k == "debe_cambiar_password")}
        self._ok(self.s.post(f"{self.rest}/perfiles?on_conflict=id", json=datos, headers=cab))

    def zona_existe(self, zona: str) -> bool:
        r = self._ok(self.s.get(f"{self.rest}/zonas", params={"zona": f"eq.{zona}", "select": "zona"}))
        return bool(r.json())

    def recalcular_zonas(self):
        self._ok(self.s.post(f"{self.rest}/rpc/recalcular_zonas", json={}))


def leer_csv(ruta: Path) -> list[dict]:
    import csv

    with open(ruta, encoding="utf-8-sig", newline="") as f:
        return [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


def procesar(adm: Admin, filas: list[dict], mostrar=True, password_fija: dict | None = None) -> list[tuple[str, str]]:
    temporales = []
    for f in filas:
        correo, rol, nombre, zona = f.get("correo", "").lower(), f.get("rol", ""), f.get("nombre", ""), f.get("zona") or None
        if not correo:
            print(f"  omitido (sin correo): {nombre}")
            continue
        if rol not in ROLES:
            print(f"  omitido (rol inválido '{rol}'): {correo}")
            continue
        if zona and not adm.zona_existe(zona):
            print(f"  AVISO zona '{zona}' no existe en el catálogo: {correo} queda sin zona")
            zona = None
        uid = adm.buscar_por_correo(correo)
        perfil = {"nombre": nombre, "correo": correo, "rol": rol, "zona": zona if rol == "edn" else None,
                  "activo": True, "debe_cambiar_password": True}
        if uid:
            perfil["id"] = uid
            adm.perfil(perfil, actualizar_solo=True)
            if password_fija and correo in password_fija:
                adm.cambiar_password(uid, password_fija[correo])
            print(f"  actualizado: {correo} · {rol}")
        else:
            pw = (password_fija or {}).get(correo) or contrasena()
            uid = adm.crear(correo, pw, nombre)
            perfil["id"] = uid
            adm.perfil(perfil, actualizar_solo=False)
            temporales.append((correo, pw))
            print(f"  creado: {correo} · {rol}")
    adm.recalcular_zonas()
    if temporales and mostrar:
        print("\nContraseñas temporales (se muestran UNA sola vez; entrégalas por un canal seguro):")
        for correo, pw in temporales:
            print(f"  {correo:40} {pw}")
    return temporales


ZONAS_PRUEBA = [("PRUEBA_Z1", "PRUEBA zona 1"), ("PRUEBA_Z2", "PRUEBA zona 2")]


def usuarios_prueba(adm: Admin, pw: str | None = None) -> dict[str, str]:
    """Usuarios PRUEBA_ por rol para tester y verificador (solo dev).

    La contraseña sale de PRUEBAS_PASSWORD (variable de entorno) o se genera; se fija en cada corrida.
    Devuelve {rol: correo}. Los usuarios quedan sin cambio de contraseña pendiente.
    """
    import os

    pw = pw or os.environ.get("PRUEBAS_PASSWORD") or contrasena(16)
    cab = {"Prefer": "return=minimal,resolution=merge-duplicates"}
    adm._ok(adm.s.post(f"{adm.rest}/zonas?on_conflict=zona", headers=cab,
                       json=[{"zona": z, "nombre": n} for z, n in ZONAS_PRUEBA]))
    filas = [{"nombre": f"PRUEBA_{r}", "correo": f"prueba_{r}@{DOMINIO_PRUEBAS}", "rol": r,
              "zona": "PRUEBA_Z1" if r == "edn" else ""} for r in sorted(ROLES)]
    filas.append({"nombre": "PRUEBA_edn2", "correo": f"prueba_edn2@{DOMINIO_PRUEBAS}", "rol": "edn", "zona": "PRUEBA_Z2"})
    procesar(adm, filas, mostrar=False, password_fija={f["correo"]: pw for f in filas})
    for f in filas:
        adm._ok(adm.s.patch(f"{adm.rest}/perfiles", params={"correo": f"eq.{f['correo']}"},
                            json={"debe_cambiar_password": False, "activo": True}, headers={"Prefer": "return=minimal"}))
    os.environ["PRUEBAS_PASSWORD"] = pw
    return {("edn2" if f["nombre"] == "PRUEBA_edn2" else f["rol"]): f["correo"] for f in filas}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--entorno", required=True, choices=["dev", "prod"])
    ap.add_argument("--archivo")
    ap.add_argument("--pruebas", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    env = cargar_entorno(a.entorno)
    suf = a.entorno.upper()
    adm = Admin(requerir(env, f"SUPABASE_URL_{suf}"), requerir(env, f"SUPABASE_SERVICE_KEY_{suf}"))
    if a.pruebas:
        if a.entorno != "dev":
            sys.exit("Los usuarios de prueba solo existen en desarrollo.")
        usuarios_prueba(adm)
        print("Usuarios de prueba listos. Contraseña: la de PRUEBAS_PASSWORD si la definiste; si no, se generó "
              "una nueva para esta corrida (las pruebas la fijan cada vez que corren).")
        return
    if not a.archivo:
        sys.exit("Falta --archivo usuarios.csv")
    if a.entorno == "prod":
        confirmar_produccion("CREAR USUARIOS PRODUCCION")
    procesar(adm, leer_csv(Path(a.archivo)))


if __name__ == "__main__":
    main()
