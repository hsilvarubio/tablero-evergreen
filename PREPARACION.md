# Preparación antes de lanzar la cola C-01

Tiempo estimado: 30–40 minutos. Todo en PowerShell, sin permisos de administrador.

---

## Paso 1 · Revisar herramientas

```powershell
git --version
python --version
claude --version
```

**Esperado:** las tres responden con un número de versión. Python debe ser 3.10 o mayor. Si alguna falla, avísame antes de seguir.

---

## Paso 2 · Respaldar Evergreen (producción)

En Supabase, proyecto **tablero-evergreen** → **Table Editor**. Para cada tabla (`config`, `evergreen`, `expedientes`, `negociaciones`, `ventas`, `visitas`): menú de la tabla (⋮) → **Export data** → **CSV**. Guarda los 6 archivos en `C:\Datos\Respaldo-Evergreen\`.

**Esperado:** 6 archivos CSV (algunos pueden estar vacíos).

---

## Paso 3 · Crear el proyecto de desarrollo en Supabase

1. En supabase.com, organización **Llyasa** → **New project**.
2. Nombre: `crm-beta-dev`. Región: la misma de `tablero-evergreen`. Genera la contraseña de base y **guárdala** (la vas a usar en el paso 5).
3. Espera a que termine de crearse (1–2 minutos).

---

## Paso 4 · Apagar el registro público (en los dos proyectos)

En **crm-beta-dev** y en **tablero-evergreen**: **Authentication** → **Sign In / Providers** → apaga **Allow new users to sign up** → **Save**.

**Esperado:** en ambos proyectos el interruptor queda apagado. Así nadie puede crearse una cuenta: solo las que demos de alta.

---

## Paso 5 · Clonar el repositorio y guardar una rama de respaldo

```powershell
Set-Location C:\Users\HSilva\source\repos
git clone https://github.com/hsilvarubio/tablero-evergreen.git
Set-Location .\tablero-evergreen
git switch -c respaldo-evergreen
git push -u origin respaldo-evergreen
git switch main
```

**Esperado:** en GitHub aparece la rama `respaldo-evergreen`. La página publicada no cambia (se publica desde `main`).

---

## Paso 6 · Copiar el paquete al repositorio

1. Descomprime `crm-beta-C00.zip`.
2. Copia **todo** su contenido (incluidas las carpetas ocultas `.claude` y los archivos `.gitignore` y `.env.ejemplo`) dentro de `C:\Users\HSilva\source\repos\tablero-evergreen\`. Si pregunta por reemplazar, acepta.

---

## Paso 7 · Crear los archivos de credenciales (no se suben a Git)

```powershell
Copy-Item .env.ejemplo .env.dev
Copy-Item .env.ejemplo .env.prod
notepad .env.dev
```

En `.env.dev` deja solo el bloque de desarrollo y llénalo con los datos de **crm-beta-dev**:
- `SUPABASE_URL_DEV` y `SUPABASE_ANON_KEY_DEV`: **Project Settings → API** (URL y llave *anon* / *publishable*).
- `SUPABASE_SERVICE_KEY_DEV`: misma pantalla, llave *service_role* / *secret*.
- `DB_URL_DEV`: botón **Connect** → **Session pooler** → URI. Reemplaza `[YOUR-PASSWORD]` por la contraseña del paso 3.

Guarda y repite con `notepad .env.prod`, dejando solo el bloque de producción con los datos de **tablero-evergreen** (aquí no va `DB_URL`).

```powershell
git status
```

**Esperado:** `git status` **no** muestra `.env.dev` ni `.env.prod`. Si aparecen, detente y avísame.

---

## Paso 8 · Preparar la carpeta de datos

```powershell
New-Item -ItemType Directory -Force C:\Datos\CRM-beta
```

Copia ahí: `CRM.xlsx`, `CONTACTOS.xlsx`, los tres `VENTAS_*.csv`, `CAT_Grupos_2.xlsx`, `Evergreen_Base_Clientes_TyCMORS.xlsx`, y las dos plantillas de `plantillas-datos\` (`usuarios.csv` con los correos llenos; `zonas.csv` cuando tengas la asignación de EDN).

**Un archivo por tipo y uno por mes de ventas (D-77).** Los respaldos (por ejemplo, el CRM anterior) van en otra carpeta, **fuera** de la de datos:

```powershell
New-Item -ItemType Directory -Force C:\Datos\CRM-respaldo
Move-Item C:\Datos\CRM-beta\CRM_anterior*.xlsx C:\Datos\CRM-respaldo\
```

Si dos archivos coinciden con el mismo patrón (`CRM*.xlsx`, `CONTACTOS*.xlsx`, `REGIONES*.xlsx`…) o dos archivos de ventas traen el mismo mes, `cargar_datos.py` se detiene con la lista de archivos y no carga nada. Los archivos de ventas se llaman `VENTAS_AAAA_MM.xlsx` (o `VENTAS_MMM_AAAA.csv`). Para cargar un solo mes de ventas: `--solo ventas --mes 2026-12`. La prueba en seco (`--en-seco`) muestra el archivo exacto que tomaría para cada tipo.

---

## Paso 9 · Primer commit

```powershell
git add CLAUDE.md .claude docs .gitignore .env.ejemplo PREPARACION.md plantillas-datos
git commit -m "C-00: documentación, decisiones y metodología del CRM beta"
```

**Esperado:** commit creado. **No hagas push** todavía: si lo haces, GitHub Pages publica un sitio sin `index.html`.

---

## Paso 10 · Lanzar la cola

```powershell
claude --remote-control "C-01 CRM beta"
```

1. Escribe `/model` y elige el modelo más capaz.
2. Pega el contenido de `PROMPT-ARRANQUE.md` (con tus URL y llaves *anon* llenas).
3. Déjalo trabajar. Puedes seguir el avance desde el celular.

Cuando termine, arrastra `docs/reportes/C-01.md` al chat de ARIA.
