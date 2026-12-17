# C01-E0 — Base del repositorio y sistema visual

## Contexto
El repositorio hoy tiene el tablero Evergreen (`index.html` único). El Orquestador ya dejó una copia en la rama `respaldo-evergreen`. Arrancamos en limpio (D-10).

## Pasos

1. **Estructura y limpieza**: crea la estructura de `CLAUDE.md` § Estructura. Borra el `index.html` de Evergreen (está respaldado). `.gitignore` con `.env*`, `datos/`, `*.xlsx`, `*.csv`, `galeria/**/*.png`, `__pycache__/`, `.pytest_cache/`. `requirements.txt` con versiones fijas: `pytest`, `playwright`, `psycopg[binary]`, `openpyxl`, `pandas`, `python-dotenv`, `requests`.
2. **supabase-js en vendor**: descarga una sola vez la versión ESM más reciente de `@supabase/supabase-js` v2 (build `+esm` de jsDelivr con todo incluido) a `vendor/supabase-js-2.x.x.mjs`; registra versión y SHA-256 en `vendor/LEEME.md`. No se carga de CDN en tiempo de ejecución.
3. **Sistema visual** (`css/tokens.css`, `base.css`, `componentes.css`) tomado de `docs/mockups/`: azul marino `#0F1B2D`, rojo Llyasa `#C8102E`, fondo `#F4F5F7`, bordes `#DDE2EA`, texto secundario `#5B6676`, chips (verde `#E3F3EA/#17603A`, ámbar `#FBF0D6/#7A5300`, azul `#E3EDFA/#1A4F93`, rojo `#FBE4E7/#A10D25`, gris `#EEF1F5/#4A5566`); Exo 2 para títulos, Inter para texto. Componentes: barra superior, menú, tarjeta, KPI, chip, botón (primario/secundario), tabla, formulario, barra de navegación inferior para celular, estado vacío, mensaje de error, cargando.
4. **Shell**: `index.html` con contenedor, `js/router.js` (rutas con `#/tablero`, `#/agenda`, `#/clientes`, `#/clientes/:id`, `#/interaccion`, `#/incorporacion`, `#/expediente/:id`, `#/entregas`, `#/negociaciones`, `#/admin`), `js/ui.js` (crear elementos con texto escapado), `js/config.js` (entorno por hostname; URLs y llaves anon se llenan en E1/E2).
5. **Utilerías de prueba**: `tests/conftest.py` que levanta `python -m http.server 8080` para e2e y lee credenciales de dev desde variables de entorno cargadas con `python-dotenv` dentro del proceso (sin imprimirlas).

## Criterios de aceptación
- `python -m http.server 8080` muestra la pantalla de login vacía con el estilo de los mockups, sin errores en consola.
- Ninguna dependencia de CDN en tiempo de ejecución salvo Google Fonts.
- `git status` no muestra archivos `.env*`, `.xlsx`, `.csv`.
- El revisor aprueba la ausencia de `innerHTML` con datos en `ui.js`.
