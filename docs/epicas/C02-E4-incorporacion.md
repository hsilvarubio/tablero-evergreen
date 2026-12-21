# C02-E4 — Incorporación con el lenguaje de Comercial y expediente automático

## Pasos
1. **Estatus de Armando (D-56)** en kanban, expediente, tablero y filtros. Correspondencia con las etapas internas (no cambies los valores guardados si no hace falta; cambia lo que ve el usuario):

| Lo que ve el usuario | Etapa interna |
|---|---|
| Prospecto Nuevo | por_tomar |
| En Seguimiento | presentacion, inteligencia |
| Cotización Enviada | propuesta con estatus cotizacion_enviada |
| En Negociación | propuesta con estatus en_negociacion |
| OK Venta | conexion_ca (propuesta ganada, entrega pendiente o regresada) |
| OK Entregado CAV | conexion_ca con entrega aceptada por Israel |
| Incorporado | incorporado (automático) |
| Cte. Sin Interés | estado perdido |

2. **Campos del formato de Armando** en el expediente, sin duplicar lo que trae el EDN: Número de bases en el país / estado, Estados, Monto potencial de compra al mes ($), Acuerdos / Compromisos, Próxima acción y su fecha. "Entregado a Héctor R." se vuelve automático (fecha de apertura del expediente).
3. **Competencia** en Inteligencia: tabla de renglones con Competencia que lo atiende, Marcas que le surte, Aplicación, Medida, Precio antes de IVA, Otras promociones, Evidencia comprobable (Sí/No), Llamada de validación al proveedor (Sí/No), Observaciones.
4. **Expediente automático (D-54):** al guardar una interacción que cumple la regla, se crea el expediente en "Prospecto Nuevo" (o se reactiva si estaba en Cte. Sin Interés, con evento) y se generan los avisos de E5. Si la regla no se cumple, la pantalla le dice al EDN qué le falta (p. ej. "Falta el puesto del contacto").
5. Textos de ayuda y nombres de campos iguales a los del formato de Armando en todas las pantallas.

## Criterios de aceptación
- Prueba: una interacción con contacto completo + siguiente paso del catálogo abre exactamente un expediente; sin puesto, no lo abre y explica qué falta.
- Prueba: subsegmento pequeño u hombre camión nuevo nunca abre expediente (D-15).
- El kanban muestra las columnas en el orden de la tabla.
