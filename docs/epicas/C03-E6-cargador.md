# C03-E6 — Protecciones del cargador (D-77)

## Pasos
1. `cargar_datos.py`: si un patrón (`CRM*.xlsx`, `CONTACTOS*.xlsx`, `VENTAS_*`, etc.) coincide con más de un archivo del mismo tipo/periodo, termina con error claro listando los archivos. Nunca escoge uno en silencio.
2. Agrega `--mes AAAA-MM` para cargar un solo mes de ventas (sin tomar otros archivos que contengan el número del mes).
3. La prueba en seco muestra siempre el archivo exacto que tomaría para cada tipo.
4. Actualiza `PREPARACION.md`: los respaldos van en `C:\Datos\CRM-respaldo`, fuera de la carpeta de datos.

## Criterios de aceptación
- Con `CRM.xlsx` y `CRM_anterior.xlsx` en la carpeta, el cargador se detiene con error.
- `--solo ventas --mes 2026-12` carga solo diciembre 2026.
