# C02-E5 — Agendas de Héctor Real y Armando, tripartitas y Crédito Express

## Pasos
1. **Avisos (D-55)** para Héctor Real (`puente`) y Armando (`comercial`), cada uno con fecha y enlace al expediente:
   - Expediente nuevo (Prospecto Nuevo).
   - Cotización enviada (informativo).
   - Cotización Enviada o En Negociación con más de 7 días sin interacción ni cambio.
   - Compromiso (siguiente paso) vencido por más de 3 días.
   - Interacción con resultado "Sin interés por ahora" en una cuenta con expediente.
2. **Llamada tripartita (D-53):** crea un pendiente con fecha para el EDN, Armando, Héctor Real y la ejecutiva de negociación del cliente (EJECUTIVO6 → Ilse, EJECUTIVO7 → Gladys; si no tiene, asignación alternada que se guarda en la cuenta). Aparece en la agenda de cada uno; cualquiera puede marcarla "Realizada" con una nota.
3. **Agenda de Héctor Real:** agrega al orden actual, después de "Tomar expedientes": (a) caída de clientes MACRO y GRANDES (mayor venta perdida primero) y (b) MACRO y GRANDES que compraron en un solo mes de los últimos 12 y no compran desde hace 60 días.
4. **Agenda de Armando:** avisos, tripartitas y un resumen por EDN (avance vs meta de cuentas y piezas). Ruta de Agenda habilitada para `comercial`.
5. **Crédito Express (D-57):** tarea "Recabar documentación de Crédito Express" en la agenda del EDN de la zona del cliente (prioridad 3, junto a compromisos), visible para Héctor Real; se cierra con el estatus "Documentación entregada a Cartera" en la bitácora de crédito o cuando una lista nueva ya no incluye al cliente. Sin zona → agenda de Héctor Real.

## Criterios de aceptación
- Pruebas SQL: un caso por cada aviso, por cada regla de agenda nueva y por la asignación alternada Ilse/Gladys.
- e2e: una tripartita aparece en las 4 agendas y desaparece de todas al marcarla realizada.
