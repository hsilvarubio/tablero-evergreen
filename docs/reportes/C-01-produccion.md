# C-01 — Pasos para producción (`tablero-evergreen`)

Solo el Orquestador. Claude Code nunca toca producción (D-28).

> Identificadores (D-36): **producción** `tablero-evergreen` = `evxxneqabbykdvcgqled`; desarrollo `crm-beta-dev` = `pjitaqtizaoajezcagwy`. Verifica en el panel que estás en `evxxneqabbykdvcgqled` antes de pegar nada.
>
> Estos archivos ya se aplicaron y se repitieron en desarrollo, donde pasaron su carga real y sus pruebas (ver `docs/reportes/C-01.md`). En producción **no** se ha aplicado nada.

## 0. Antes de empezar
- Supabase → Authentication → Sign In / Providers → apaga **Allow new users to sign up** (también en dev).
- El proyecto todavía tiene las tablas de Evergreen. La 0001 las borra, así que respáldalas antes (Database → Backups, o exporta `evergreen`, `expedientes`, `negociaciones`, `visitas` y `config`). Las negociaciones de Evergreen no se migran: el equipo las vuelve a dar de alta en el CRM (D-37).
- La 0005 otorga los privilegios de forma explícita, porque los proyectos nuevos de Supabase ya no los dan por omisión. Así el resultado es el mismo en los dos proyectos.

## 1. SQL Editor: pega y ejecuta cada archivo completo, uno por uno y en este orden

| # | Archivo | Qué hace |
|---|---|---|
| 1 | `supabase/migraciones/0001_limpieza_evergreen.sql` | Borra las tablas y funciones de Evergreen. Si el CRM ya existe, no hace nada |
| 2 | `supabase/migraciones/0002_tipos_y_catalogos.sql` | Tipos, zonas, perfiles, sucursales, subsegmentos, productos, metas 2027 |
| 3 | `supabase/migraciones/0003_datos_erp.sql` | Clientes, contactos, ventas, histórico mensual, prospectos, bitácora de cargas |
| 4 | `supabase/migraciones/0004_operacion.sql` | Cuentas, interacciones, expedientes, eventos, crédito, negociaciones, solicitudes |
| 5 | `supabase/migraciones/0005_seguridad.sql` | RLS, políticas por rol, columnas bloqueadas (D-35), vistas |
| 6 | `supabase/migraciones/0006_reglas.sql` | Zonas, D-15, primera compra, paso automático a Incorporado |
| 7 | `supabase/migraciones/0007_clientes.sql` | Búsqueda y ficha de clientes, solicitudes de corrección |
| 8 | `supabase/migraciones/0008_interacciones.sql` | Registro de interacciones y primer contacto |
| 9 | `supabase/migraciones/0009_expedientes.sql` | Acciones del expediente y entregas al Centro de Atención |
| 10 | `supabase/migraciones/0010_negociaciones.sql` | Reglas de negociaciones |
| 11 | `supabase/migraciones/0011_tablero_agenda.sql` | Tablero, embudo, desempeño de los EDN, agendas |

Cada archivo se puede volver a pegar sin dañar nada (son idempotentes). Si alguno marca error, detente y avísame con el mensaje exacto.

**Cambio fuera del esquema `public` (en 0006):** `alter role service_role set statement_timeout = '3min'`. La API corta toda consulta a los 8 s, y recalcular zonas con los datos reales tardó 75 s en desarrollo. Solo afecta a quien usa la llave secreta (`service_role`), es decir, a los scripts de carga. Para revertirlo: `alter role service_role reset statement_timeout;`.

**Candado de 0005:** si alguna tabla de `public` quedó sin RLS (restos de Evergreen que 0001 no conoce), la 0005 se detiene con el nombre de la tabla. Bórrala o habilítale RLS y vuelve a pegar la 0005.

Al terminar, ejecuta `notify pgrst, 'reload schema';` y revisa Advisors → Security Advisor: no debe quedar ninguna tabla sin RLS.

## 2. Carga de datos (PowerShell, en la raíz del repositorio)
```powershell
python scripts/cargar_datos.py --entorno dev --en-seco --carpeta "C:\Datos\CRM-beta"   # opcional: revisa los conteos sin conectarse
python scripts/cargar_datos.py --entorno prod --carpeta "C:\Datos\CRM-beta"
```
Te pide escribir `CARGAR PRODUCCION`. Los controles deben dar: clientes 38,145; contactos 26,923; ventas 50,010; Top Evergreen 1,037; cruce del 100%;
**Llanta Camión total (D-20) sep 5,078 y oct 5,594**; **Proyecto Pilar 1 (D-38) sep 2,771 y oct 3,144**.
La carga ya trae las 5 zonas de `zonas.csv` (NOR, NES, PEN, BAJ, NTE) y asigna zona a clientes y prospectos; tarda varios minutos por el recálculo de zonas.
En producción solo se crean usuarios reales: `crear_usuarios.py` rechaza `--pruebas` fuera de desarrollo.

## 3. Usuarios
```powershell
python scripts/crear_usuarios.py --entorno prod --archivo "C:\Datos\CRM-beta\usuarios.csv"
```
Te pide escribir `CREAR USUARIOS PRODUCCION`. Las contraseñas temporales se muestran **una sola vez**: entrégalas por un canal privado.

## 4. Página
`js/config.js` ya tiene la URL y la llave publishable de producción y el dominio `hsilvarubio.github.io`. Haz merge de `cola/C-01` a `main` y push.
