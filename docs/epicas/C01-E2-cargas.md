# C01-E2 — Cargas de datos y usuarios

## Contexto
Los archivos fuente están en `C:\Datos\CRM-beta\` (D-31). Claude Code no los lee con sus herramientas: solo los procesa el script. En producción el Orquestador corre el mismo script con `--entorno prod`.

Archivos esperados (nombres flexibles por patrón):

| Patrón | Contenido |
|---|---|
| `CRM*.xlsx` | Clientes (hoja 1) |
| `CONTACTOS*.xlsx` | Contactos |
| `VENTAS_*.csv` | Ventas diarias (UTF-8 con BOM; montos `$3754`, negativos `($4)`; `cliente` puede traer saltos de línea) |
| `CAT_Grupos*.xlsx` | Catálogo de productos |
| `Evergreen_Base_Clientes_TyCMORS*.xlsx` | Hojas *Mapeo Sucursales*, *Ventas*, *Top Evergreen*, *Universo Transporte*, *Universo Otros Giros* |
| `usuarios.csv` | `nombre,correo,rol,zona` (lo llena el Orquestador) |
| `zonas.csv` | `tipo,clave,valor`: renglones `zona,<clave>,<nombre>` y `sucursal,<sucursal>,<zona>` (opcional; lo llena el Orquestador). El EDN de cada zona sale de `usuarios.csv` (rol `edn` + columna `zona`) |

## Pasos

1. **`scripts/cargar_datos.py`** con `--entorno dev|prod` y `--carpeta`:
   - Usa la llave `service_role` del `.env` del entorno (`SUPABASE_URL_*`, `SUPABASE_SERVICE_KEY_*`). Nunca la imprime.
   - `--entorno prod` pide escribir `CARGAR PRODUCCION` para continuar.
   - Limpieza según `docs/modelo-datos.md` §3 (montos, "(en blanco)", "(blank)", fila "Total general", saltos de línea, teléfonos falsos, nombres genéricos).
   - Si existe `zonas.csv`, carga `zonas` y asigna `sucursales.zona`; las sucursales sin renglón quedan sin zona.
   - Catálogos (sucursales, productos) con upsert; `clientes`, `contactos_crm`, `prospectos`, `ventas_hist_mensual` con reemplazo completo; `ventas` reemplaza solo los meses que trae cada archivo.
   - Carga en lotes; al final imprime renglones por tabla y deja registro en `cargas`.
   - Al terminar llama `actualizar_incorporacion()`.
2. **`scripts/crear_usuarios.py`** con `--entorno` y `--archivo usuarios.csv`: crea usuarios en Auth con la API de administración (correo confirmado), contraseña temporal aleatoria de 14 caracteres, perfil con rol y zona, `debe_cambiar_password = true`. Muestra las contraseñas temporales **una sola vez en pantalla** (no las guarda en archivo). Si el usuario ya existe, solo actualiza rol y zona.
3. **Datos de prueba** en dev: además de cargar los archivos reales, crea usuarios `PRUEBA_` de cada rol para el tester y el verificador (contraseñas en variables de entorno de dev).

## Criterios de aceptación
- En dev, los conteos cuadran con el perfil del 16 dic: clientes 38,145 (sin "Total general"); ventas sep–19 nov 50,010 renglones; contactos 26,923; prospectos Top 1,037.
- Cruce `ventas.idcliente` ↔ `clientes.cuenta`: 100% de los idcliente de ventas encuentran cliente.
- Piezas de Llanta Camión del universo meta (D-20) en septiembre 2026 = 2,771 y en octubre = 3,144 (control contra el perfil).
- Correr la carga dos veces no duplica nada.
- Ningún archivo con datos ni credenciales queda en Git.
