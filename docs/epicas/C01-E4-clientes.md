# C01-E4 — Clientes y correcciones

Mockup: `docs/mockups/Clientes.dc.html`.

## Pasos
1. **Lista** de clientes TYCMORS y prospectos (pestaña o filtro "Tipo"): búsqueda por nombre, No. CRM, RFC o contacto; filtros plaza (ciudad), subsegmento, EDN/zona y tipo. Paginada (50). EDN ve solo su zona (lo hace la base).
2. **Situación** por renglón (chip): "En incorporación · etapa n", "En negociación", "Activo · compra mensual", "Caída: x% vs año anterior", "Sin compra hace n meses", "Prospecto · sin interacción", "Con saldo vencido" (solo bandera para EDN, D-25).
3. **Ficha**: datos del CRM (subsegmento, unidades, sucursal, ciudad, EDN), contactos (los de nombre genérico se muestran como "Contacto sin nombre"), resumen de compra de los últimos 12 meses en piezas y venta (margen y saldo solo para roles permitidos), expediente y negociación si existen, últimas interacciones.
4. Botones: **Registrar interacción** (lleva a `#/interaccion` con la cuenta elegida) y **Solicitar corrección**: formulario con el campo (lista cerrada D-19), valor actual (se llena solo), valor propuesto y comentario. Crea `solicitudes_correccion`.
5. Para el admin: bandeja de solicitudes (en `#/admin`, sección "Solicitudes de corrección") con "Marcar corregido" / "Rechazar".

## Criterios de aceptación
- Búsqueda devuelve resultados en menos de 2 s con los datos reales de dev.
- e2e: EDN no ve margen ni saldo en la ficha ni en la respuesta de red (revisar con Playwright la respuesta JSON).
- e2e: una solicitud de corrección aparece en la bandeja del admin y cambia de estado.
