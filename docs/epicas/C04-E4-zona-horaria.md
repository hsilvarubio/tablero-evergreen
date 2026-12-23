# C04-E4 — "Hoy" en la zona horaria del negocio (D-85)

## Pasos
1. Agrega `zona_horaria` a configuración (`America/Mexico_City`) y una función `hoy_negocio()` que devuelva `(now() at time zone <zona>)::date`.
2. Sustituye `current_date` (y `now()::date`) por `hoy_negocio()` en todas las funciones que lo usan como "hoy": agenda, vencidos, compromisos, alertas, días hábiles transcurridos, cierre estimado, registrar interacción (además de la fecha que ya manda la página).
3. Prueba que simule las 23:30 UTC (17:30 en el centro de México): la agenda y las alertas usan la fecha local.

## Criterios de aceptación
- `grep` de `current_date` en `supabase/migraciones` nuevas y funciones vigentes: solo quedan usos que no significan "hoy" (documentados en el reporte).
- Registrar a las 20:00 locales un siguiente paso para "hoy" funciona y la agenda lo muestra hoy.
