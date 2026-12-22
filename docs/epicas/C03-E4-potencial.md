# C03-E4 — Potencial con parque vehicular (D-68)

## Pasos
1. Cambia el cálculo de potencial y participación para usar el parque vehicular (valor editado en E8 si existe; si no, el del CRM).
2. Actualiza las etiquetas en ficha y listas ("unidades" = parque vehicular).
3. Re-corre `validar_factor_camion()` con el parque vehicular y anota en el reporte la mediana de llantas por unidad al año.

## Criterios de aceptación
- La ficha de un cliente muestra el parque vehicular y el potencial = parque × 10 ÷ 12.
- El reporte incluye la nueva mediana contra el factor 10.
