# C04-E2 — Cargar el CRM (clientes) desde Admin (D-76, D-75, D-80) — viene de C03-E5

## Pasos
1. En `#/admin` → "Cargas de datos", agrega **Clientes (CRM)**: lectura en el navegador con el SheetJS que ya está en `vendor/`; escritura por RPC SECURITY DEFINER que valida `rol_actual() = 'admin'`, en lotes. Mismas reglas de limpieza y upsert sin borrar que `cargar_datos.py --solo clientes` (T-31).
2. Resumen antes de escribir: clientes en el archivo, nuevos, que ya no vienen (no se borran), cambios de segmento, subsegmento, sucursal, Abreviacion y parque vehicular, cuentas base afectadas, y la simulación de `conciliar_cambios_crm(p_simular)` (impactados, vueltos a aplicar, sustituidos por CRM).
3. Al confirmar: escribe, concilia y corre solo los recálculos necesarios (zona de las cuentas cuya sucursal cambió, por cuenta o por mes; potencial; incorporación). Nunca congela la base.
4. Marca los clientes que ya no vienen en el último CRM cargado ("No viene en el CRM del <fecha>") en ficha y listas, para que no se confundan con clientes vigentes.
5. Registro en `cargas`.

## Criterios de aceptación
- Cargar `CRM.xlsx` (19 dic) desde la pantalla da los mismos conteos que el script (45,531).
- Un usuario no admin recibe error al llamar las funciones (prueba RLS).
- Un valor editado en el CRM beta que el archivo todavía trae viejo se conserva y aparece como pendiente en el resumen.
