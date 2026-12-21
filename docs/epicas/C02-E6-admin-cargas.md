# C02-E6 — Pantalla de Admin para subir archivos

## Pasos
1. En `#/admin` → "Cargas de datos": subir **Ventas** (Excel o CSV del ERP), **Clientes CRM**, **Contactos**, **Regiones** y **Crédito Express**.
2. La lectura del Excel se hace en el navegador con una librería guardada en `vendor/` (justificarla en el reporte: SheetJS o equivalente, versión fija y SHA-256). Sin CDN.
3. La escritura va por funciones RPC SECURITY DEFINER que validan `rol_actual() = 'admin'`, en lotes, con la misma limpieza del script (comparte las reglas: documenta en el reporte cualquier diferencia). Nada de llave `service_role` en la página.
4. Antes de escribir, la pantalla muestra un resumen (meses que trae, renglones, piezas de Llanta Camión por mes, clientes sin ficha) y pide confirmar. Al final, la misma tabla de controles que el script y un registro en `cargas`.
5. El botón "Congelar cuentas base" (D-46) solo aparece para admin, con confirmación escrita.

## Criterios de aceptación
- Subir el Excel de diciembre desde la pantalla da los mismos conteos que el script.
- Un usuario que no es admin recibe error al llamar las funciones de carga (prueba RLS).
- Si no alcanza el tiempo: deja funcionando al menos Ventas y Crédito Express, y anótalo.
