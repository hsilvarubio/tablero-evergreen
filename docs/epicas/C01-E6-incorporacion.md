# C01-E6 — Incorporación, expediente, crédito y Centro de Atención

Mockups: `Incorporacion.dc.html`, `Expediente.dc.html`, `BandejaCA.dc.html`.

## Pasos
1. **Kanban** (`#/incorporacion`): columnas Por tomar · 1. Presentación · 2. Inteligencia · 3. Propuesta · 4. Conexión CA · 5. Incorporado. Tarjeta: empresa, subsegmento, EDN, días en la etapa y **qué falta** para avanzar. KPIs arriba: prospectos con interacción / 500, llegaron a propuesta / 400, cuentas ganadas (primera compra) / 180, días promedio en etapa. Filtros: zona, EDN, subsegmento, estado (activos por omisión).
2. **Expediente** (`#/expediente/:id`):
   - Encabezado: empresa, subsegmento, unidades, ciudad, "Cuenta de <EDN>", estado (Activo/Pausado/Perdido con motivo obligatorio para Pausado y Perdido).
   - Franja de etapas con fecha y días.
   - "Lo que ya trae del EDN" (solo lectura): interlocutor, primer contacto, nota (D-18).
   - Etapa actual con **solo** sus campos (ver `docs/modelo-datos.md` §4). Obligatorios para avanzar:
     - Presentación: medio, fecha, resultado = Realizada.
     - Inteligencia: quién decide (nombre y puesto), consumo llantas/mes, a quién le compran hoy.
     - Propuesta: volumen, precio y condiciones, estatus = Ganada (si queda Perdida, el expediente pasa a Perdido con evento).
     - Conexión CA: ejecutivo del CA, No. de cliente CRM, quién pide, quién paga → botón "Entregar al Centro de Atención". Avanza a Incorporado **solo** cuando Israel aceptó.
     - Incorporado: automático por `actualizar_incorporacion()` (compra en 2+ meses).
   - Etapas anteriores resumidas en una línea cada una.
   - Botones: Guardar (sin cambiar de etapa) y Avanzar (valida obligatorios en pantalla **y** en la base).
   - **Tomar** (desde Por tomar): asigna responsable = Héctor Real y pasa a Presentación.
3. **Bitácora de crédito** (panel lateral, D-07): lista con fecha, estatus y quién; agregar estatus + comentario. No bloquea nada.
4. **Interacciones** de la cuenta (panel lateral).
5. **Entregas por validar** (`#/entregas`, rol coord_ca): tabla de expedientes entregados; Aceptar o Regresar con motivo obligatorio (lista + detalle). Funciones RPC `aceptar_entrega(id)` y `regresar_entrega(id, motivo, detalle)`; ambas dejan evento. Si se regresa, el expediente sigue en Conexión CA y muestra el motivo a Héctor Real. Sección "Validadas recientemente".
6. **Primera compra**: el expediente muestra la fecha detectada desde ventas en cuanto exista (no se captura).

## Criterios de aceptación
- e2e: flujo completo con usuarios de prueba: EDN marca primer contacto → Héctor Real toma → llena y avanza 3 etapas → entrega → Israel regresa con motivo → Héctor Real corrige y entrega → Israel acepta. Cada paso deja evento.
- No se puede avanzar con obligatorios vacíos (prueba directa contra la base).
- `coord_ca` no puede modificar otros campos del expediente (prueba RLS).
- Con ventas sintéticas en dos meses distintos, `actualizar_incorporacion()` marca Incorporado.
