# C02-E3 — EDN: interacción v2, agenda de campo, inicio con metas, caída y potencial

## Pasos
1. **Inicio del EDN** (celular): "Mi avance del mes" muestra **cuentas nuevas vs meta** y **piezas de mis cuentas nuevas vs meta** (D-48), con % y cierre estimado; avance anual (vs 36 cuentas). Debajo, "Hoy te toca".
2. **Agenda de campo (D-51):** botón "Semana de campo" en el inicio: elige plaza (catálogo REGIONES, cualquier zona, búsqueda por nombre) y fechas (máximo 7 días). Mientras esté activa:
   - "Hoy te toca" solo muestra cuentas (clientes y prospectos) de esa plaza, con las mismas 6 prioridades, y agrega al final los clientes de esa plaza con potencial alto y baja participación.
   - Un aviso arriba: "Semana de campo en <plaza> hasta <fecha> · <n> pendientes de otras plazas pospuestos" con botón "Terminar".
   - Al terminar o vencer, los pendientes pospuestos regresan.
   - Si la plaza es de otra zona, aplica D-33 (las cuentas siguen con su EDN, pero el EDN de campo puede registrar interacciones).
3. **Interacción v2 (D-52):**
   - "Con quién hablaste": lista de contactos guardados del cliente (CRM y de interacciones anteriores, sin genéricos) para elegir, o "Nuevo contacto".
   - "¿Cómo te fue?": solo *Interesado*, *Pide propuesta*, *Sin interés por ahora*.
   - **Tipo de visita** (catálogo de Armando, D-56) además del medio (presencial, WhatsApp, llamada, reunión en línea).
   - **Siguiente paso**: catálogo Enviar propuesta / Presentación con Héctor Real / Apoyo de cierre con Héctor Real / Llamada tripartita, con fecha. "Acuerdos / Compromisos" (texto) y "Monto potencial de compra al mes ($)" opcional.
   - Se quita la casilla "Ya tengo interlocutor". El expediente se abre solo según D-54 (épica E4).
   - Al elegir "Llamada tripartita" muestra quién participará (D-53) antes de guardar.
4. **Clientes (D-58, D-50):** filtro y chip "Caída" (estadística), columnas "Potencial llantas/mes" y "Participación %"; en la ficha, potencial, participación, compra de los últimos 12 meses y marca de Crédito Express si aplica (D-57).

## Criterios de aceptación
- e2e 390×844: registrar una interacción eligiendo un contacto guardado, con siguiente paso del catálogo, en menos de 1 minuto.
- Con semana de campo activa en una plaza, ningún renglón de "Hoy te toca" es de otra plaza (prueba SQL y e2e); al terminarla, regresan.
- El EDN ve el filtro de caída solo con clientes de su zona.
