# C02-E1 — Cargas v2, catálogos, fuentes y metas

## Pasos
1. **Cargador acepta Excel del ERP (D-60):** `VENTAS_*.xlsx` y `VENTAS_*.csv`; descarta filas sin `idcliente` o cuyo `Segmento` empiece con "Total" o "Filtros"; montos numéricos o con `$`. Los controles se imprimen calculados (piezas por mes total y por fuente, cruce con clientes), sin "esperado" fijo. Mantén el reemplazo por meses que trae cada archivo.
2. **REGIONES (D-61):** tabla `regiones` (region, zona, plaza, sucursal PK). Las sucursales sin renglón se reportan en la carga.
3. **Crédito Express (D-57):** tabla `credito_express` (idcliente, cliente, tipo, plazo, limite, saldo, vencido, fecha_lista, archivo). Reemplazo completo por carga; guarda la fecha de la lista (tomada del nombre del archivo, p. ej. `_28112026`).
4. **Configuración:** tabla `configuracion` (clave, valor, descripción) con `margen_objetivo = 0.11`, `llantas_por_camion_anio = 10`, `fecha_corte_base = 2026-12-01`. Tabla `dias_inhabiles` (fecha, motivo) con 2026-12-25 y 2026-12-31, más los días de descanso oficiales de 2027. Función `dias_habiles(anio, mes, hasta)` (lunes a sábado menos inhábiles) (D-40).
5. **Cuentas base (D-45, D-46):** tabla `cuentas_base` congelada: idcliente con compra de Llanta Camión (piezas > 0) entre 2025-12-01 y 2026-11-30, con su promedio mensual de piezas en ese periodo. Se recalcula solo con una función explícita `congelar_base()` que corre admin; la carga NO la recalcula sola. Mientras no estén cargadas las ventas de dic 2025 – ago 2026, la base se calcula con los meses disponibles y el tablero dice "Base provisional (meses disponibles: …)".
6. **Clasificación por fuente (D-45):** función o vista `ventas_fuente` que asigna a cada renglón de Llanta Camión: F3 si la sucursal es de región ORIENTE o GUADALAJARA y el segmento es TYCMORS; si no, F1 si el cliente está en `cuentas_base`; si no, F2 si es TYCMORS de los 4 subsegmentos del Pilar 1; si no, Otros.
7. **Metas (D-39, D-47, D-48):** la base mensual de F1 y de F3 es su promedio dic 2025–nov 2026 (provisional mientras falten meses). La meta de diciembre 2026 = 7,000. Tabla `metas_fuente` (anio, mes, fuente, piezas, clientes) generada con la regla D-47; `metas_detalle` (anio, mes, tipo ['edn','subsegmento'], clave, piezas, cuentas) con la regla D-48. Ambas editables por admin.
8. **Potencial (D-50):** columnas calculadas en clientes: `potencial_llantas_mes`, `participacion` (promedio mensual de piezas de los últimos 3 meses con datos ÷ potencial). Reporte de validación del factor 10: distribución de (piezas al año ÷ camiones) en clientes TYCMORS con compra en al menos 9 de 12 meses.
9. **Mezcla (D-59):** por `familia` de la venta.

## Criterios de aceptación
- La carga de los dos Excel de prueba (noviembre y diciembre que el Orquestador ya cargó como CSV) da exactamente las mismas piezas que hoy: nov 5,026 / 2,976; dic al 16 3,463 / 2,157.
- Cada renglón de Llanta Camión cae en una sola fuente; la suma de F1+F2+F3+Otros = total del mes (prueba).
- Diciembre 2026 tiene 25 días hábiles (prueba).
- Metas de diciembre: total 7,000; F1 = su base mensual + 514; F2 = 557 piezas y 15 cuentas; F3 = su base mensual + 429.
