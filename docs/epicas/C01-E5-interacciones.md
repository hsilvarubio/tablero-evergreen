# C01-E5 — Interacciones y primer contacto

Mockup: `docs/mockups/Visita.dc.html` (titulado "Registrar interacción"). Pantalla de celular, una sola página (D-17).

## Pasos
1. **Elegir empresa**: buscador que encuentra clientes (CRM) y prospectos; si no existe, "Nueva empresa" con nombre, ciudad y subsegmento (origen `edn`). Al elegir, se crea o reutiliza la `cuenta` (una por empresa).
2. **Objetivo de hoy**: si la interacción viene de la agenda, muestra el objetivo de ese renglón; si no, "Conseguir a quien decide la compra y los datos básicos".
3. **Formulario**: tipo (Presencial / WhatsApp / Llamada / Reunión en línea, botones grandes), "¿Cómo te fue?" (resultado), con quién habló (nombre, puesto, celular o correo; se precargan los de la última interacción), datos básicos **solo si faltan** (unidades y subsegmento), siguiente paso y cuándo, nota opcional.
4. **"Ya tengo interlocutor: pasar a Héctor Real"** (casilla): exige nombre, puesto, celular o correo, unidades y subsegmento. Crea el expediente en etapa `por_tomar` (o lo reabre si estaba perdido, con evento) y cuenta como primer contacto. La cuenta sigue asignada al EDN (D-13).
5. **Regla D-15**: si el subsegmento es PEQUEÑOS TRANSPORTISTAS u HOMBRES CAMION y la empresa no es cliente, la casilla se deshabilita con el texto "No cuenta para la meta: canalízalo a la sucursal".
6. Mientras Héctor Real no toma el expediente, el EDN puede corregir los datos del primer contacto.

## Criterios de aceptación
- e2e en 390×844: registrar una interacción completa en menos de 1 minuto de clics, sin desplazamiento horizontal.
- Una sola cuenta y un solo expediente por empresa aunque dos EDN la registren.
- La regla D-15 se cumple también en la base (no solo en la pantalla).
