# CLAUDE.md — CRM beta Plan de Choque (Llyasa)

## Qué es

Herramienta web para ejecutar el **Pilar 1 del Plan de Choque 2027** de Llyasa (llanta de camión TYCMORS: de ~2,900 a 9,000 llantas/mes). El equipo comercial ejecuta el **proceso de incorporación de clientes** y Dirección ve el avance.

- **EDN** (5 ejecutivos de desarrollo de negocios, uno por zona): registran interacciones con prospectos y clientes, consiguen al interlocutor y pasan la cuenta a Héctor Real (primer contacto). Usan sobre todo el **celular**.
- **Héctor Real** (puente de incorporación): lleva el expediente por 5 etapas: Presentación → Inteligencia → Propuesta → Conexión con el Centro de Atención → Incorporado.
- **Israel** (coordinador del Centro de Atención): acepta o regresa las entregas.
- **Dirección y Comercial**: tablero de avance contra la meta.

Es una **beta**: lo más simple que funcione. El CRM definitivo se hará durante 2027.

## Documentos que mandan (léelos antes de cada cola)

1. `docs/decisiones.md`: registro de decisiones D-01…D-99. **Nunca contradigas una decisión registrada.** Si algo la contradice, detente y escala.
2. `docs/modelo-datos.md`: tablas, roles, reglas de negocio.
3. `docs/mockups/*.dc.html`: pantallas aprobadas por el Orquestador. Úsalas como referencia de contenido, textos y estilo (colores, tipografía, componentes). No son código para copiar tal cual: el formato `.dc.html` es del lienzo de diseño.
4. La cola en curso en `docs/colas/` y sus épicas en `docs/epicas/`.

## Stack (D-01, D-03, D-29)

- HTML + **JavaScript puro con módulos ES** + **CSS puro**. Sin frameworks, sin npm, sin compilación, sin Node.js.
- `supabase-js` v2 guardado en `vendor/` (archivo ESM fijo con su versión en el nombre). No se carga nada de CDN salvo la fuente Exo 2 / Inter de Google Fonts.
- Supabase: Postgres + Auth (correo y contraseña) + RLS.
- Publicación: GitHub Pages desde la raíz de `main`.
- Pruebas y herramientas: **Python 3** (pytest, Playwright para Python, psycopg). Servidor local: `python -m http.server 8080`.

## Estructura

```
index.html              ← shell: login + contenedor de la app
css/tokens.css          ← colores, tipografía, espacios (único lugar)
css/base.css  css/componentes.css
js/config.js            ← URL y llave pública (anon) por entorno, elegido por hostname
js/supabase.js          ← cliente único
js/auth.js  js/router.js (rutas con #)  js/ui.js (helpers DOM)
js/paginas/*.js         ← una por pantalla
vendor/supabase-js-2.x.x.mjs
supabase/migraciones/NNNN_nombre.sql   ← en orden, idempotentes
scripts/                ← Python: aplicar_migraciones.py, cargar_datos.py, crear_usuarios.py
tests/                  ← pytest (SQL y RLS) + tests/e2e (Playwright)
galeria/C-xx/           ← capturas del verificador
docs/
```

## Entornos (D-28)

| | Desarrollo | Producción |
|---|---|---|
| Supabase | proyecto de desarrollo | `tablero-evergreen` |
| Credenciales | `.env.dev` | `.env.prod` |
| Migraciones | Claude Code, con `scripts/aplicar_migraciones.py --entorno dev` | **Solo el Orquestador**, pegando el SQL en el SQL Editor |
| Cargas | Claude Code puede cargar los archivos de `C:\Datos\CRM-beta\` a dev | **Solo el Orquestador** (`--entorno prod` pide confirmación escrita) |
| Página | `http://localhost:8080` | GitHub Pages |

`js/config.js` elige el entorno por `location.hostname` (localhost → dev; github.io → prod). Las llaves **anon** son públicas por diseño y pueden ir en `config.js`. La llave **service_role** y las contraseñas de base **jamás** van al repositorio, a la página ni a la salida de consola.

## Seguridad — Zero Trust

Este proyecto opera bajo el modelo Zero Trust de Microsoft.

- ❌ No se exponen puertos al exterior
- ❌ No hay secretos en código fuente ni en el repositorio
- ✅ Toda autenticación es explícita y verificada
- ✅ Mínimo privilegio en todos los componentes
- ✅ Dependencias justificadas y superficie de ataque mínima
- ✅ Acciones relevantes auditables y trazables

Ante duda entre conveniencia y seguridad: siempre seguridad.

Reglas concretas de este proyecto:

- **La página es pública y el repositorio es público.** Toda la protección está en Auth + RLS. Cada tabla nueva nace con `enable row level security` y sus políticas por rol en la misma migración. Ninguna política permite `anon`.
- Las funciones `SECURITY DEFINER` fijan `search_path`, validan `rol_actual()` dentro y se revocan de `public` y `anon` (`revoke execute ... from public, anon; grant execute ... to authenticated`).
- Margen, utilidad y saldos solo para admin, direccion, comercial y puente (D-25). El EDN nunca recibe esas columnas, ni siquiera ocultas en el HTML.
- **Ningún dato de clientes entra a Git** (D-31): `.gitignore` incluye `.env*`, `datos/`, `*.xlsx`, `*.csv`. Las pruebas usan datos sintéticos generados en el momento.
- Nada de `innerHTML` con datos: todo texto de la base se inserta con `textContent` o con un helper que escapa.
- Registro público apagado. El alta de usuarios es solo por `scripts/crear_usuarios.py` (después, pantalla de Admin).
- Toda acción de expediente (avanzar, entregar, aceptar, regresar, cambiar estado) deja renglón en `expediente_eventos`.

## Convenciones

- Español en nombres de tablas, columnas, funciones, archivos y textos de pantalla. Código JS en `camelCase`, SQL en `snake_case`.
- Textos de pantalla como en los mockups. Fechas `16 dic`, montos `$1,234`, piezas `7,240`.
- Celular primero para EDN (390 px); escritorio para el resto. Objetivos táctiles ≥ 44 px.
- Accesible: `<button>`, `<a href>`, `<label>` reales; contraste 4.5:1.
- Una función por regla de negocio, en SQL cuando el dato vive en la base (agenda, tablero, primera compra).

## Comandos

```powershell
python -m http.server 8080                         # servir la app en local
python scripts/aplicar_migraciones.py --entorno dev
python scripts/cargar_datos.py --entorno dev --carpeta "C:\Datos\CRM-beta"
python -m pytest tests -q                          # pruebas de SQL, RLS y reglas
python -m pytest tests/e2e -q                      # pruebas de navegador (Playwright)
```

Dependencias de Python en `requirements.txt` (instalar con `pip install --user -r requirements.txt`, y `python -m playwright install chromium`).

## Flujo de trabajo (metodología v2)

- Una rama por cola: `cola/C-xx`. Commit por paso. **Nunca** push, nunca merge a `main`: eso lo hace el Orquestador.
- Ciclo por paso: implementar → probar → **tester** → **revisor** → commit. Dudas técnicas → **arquitecto**. Al cerrar épicas con pantallas → **verificador** (galería en `galeria/C-xx/`).
- Detenerse **solo** al terminar la cola o ante una decisión de negocio que no esté en `docs/decisiones.md`.
- Al terminar: escribir `docs/reportes/C-xx.md` (qué se hizo, pruebas, decisiones técnicas tomadas por el arquitecto, pendientes, y **el SQL que el Orquestador debe aplicar en producción, en orden**).

## Lo que NO se hace

- No instalar Node.js, npm, frameworks ni librerías de UI.
- No tocar el proyecto de Supabase de producción (ni con scripts ni con la CLI).
- No guardar estado importante en `localStorage` (solo preferencias de pantalla).
- No editar datos del ERP ni contactos, ni dar de alta clientes o prospectos desde la app: el CRM beta solo lee el CRM Llyasa (D-87).
- No abrir expediente a Pequeños ni Hombres camión nuevos (D-15).
- No inventar métricas: si un dato no existe en las cargas, la pantalla lo dice ("sin datos").
- **No leer secretos ni datos fuente por ningún medio (D-97):** ni `.env*` ni `C:\Datos\**`, con ninguna herramienta ni comando de consola (cat, type, Get-Content, grep, `python -c`…), ni copiarlos a otro lado. Solo los scripts y las pruebas del proyecto los abren por sí mismos, y nunca imprimen su contenido.
- **El repositorio es público:** ningún nombre de cliente, cuenta, RFC, contacto ni cifra por cliente en archivos versionados (código, pruebas, reportes, mensajes de commit). El detalle va en `privado/`, que no se versiona (D-31).
