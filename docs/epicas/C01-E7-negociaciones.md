# C01-E7 — Negociaciones

Mockup: `docs/mockups/Negociaciones.dc.html` (es la pantalla que ya usaba el equipo en Evergreen, con el estilo nuevo).

## Pasos
1. KPIs: operaciones abiertas, llantas en negociación (suma de abiertas), sin movimiento 5+ días, ganadas en el mes (con llantas).
2. Registrar operación: cliente (busca en clientes/prospectos o texto libre si no está), volumen en llantas de camión, responsable (lista de usuarios con rol `puente` o `negociacion`), contacto, No. de guía, estatus, notas.
3. Tabla con filtro (abiertas/ganadas/perdidas/todas) y búsqueda; editar estatus y notas actualiza `ultimo_movimiento`; días sin movimiento en rojo desde 5. Sin botón "Eliminar": se marca Perdida.
4. Permisos: puente, comercial y admin editan todo; negociacion solo las suyas; direccion lee.

## Criterios de aceptación
- e2e: alta, edición de estatus y filtro funcionan; un usuario `negociacion` no puede editar una operación de otro (prueba RLS).
