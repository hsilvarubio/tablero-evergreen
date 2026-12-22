# C03-E5 — Cargar el CRM (clientes) desde Admin (D-76, D-75)

## Pasos
1. En `#/admin` → "Cargas de datos", agrega **Clientes (CRM)** con la misma lectura en el navegador (SheetJS ya en `vendor/`) y escritura por RPC SECURITY DEFINER que valida `rol_actual() = 'admin'`, en lotes. Mismas reglas de limpieza que `cargar_datos.py --solo clientes`.
2. Resumen antes de escribir: clientes en el archivo, nuevos, que ya no vienen (no se borran), cambios de segmento, subsegmento, sucursal y Abreviacion, cuentas base afectadas, parque vehicular cambiado, y conciliación con `cambios_crm` (D-75): cuántos pasarían a impactados y cuántos siguen pendientes.
3. Al confirmar: escribe, concilia, y corre solo los recálculos necesarios (zonas sin ventas y por mes en lotes si cambió sucursal, potencial, incorporación). Nunca congela la base.
4. Registro en `cargas`.

## Criterios de aceptación
- Cargar `CRM.xlsx` (19 dic) desde la pantalla da los mismos conteos que el script (45,531).
- Un usuario no admin recibe error al llamar las funciones (prueba RLS).
- Un valor editado en E8 que el archivo todavía trae viejo se conserva y aparece como pendiente en el resumen.
