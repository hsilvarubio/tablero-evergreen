# C04-E1 — F2 solo con cuentas que vienen de un EDN (D-82, D-83)

## Pasos
1. Siembra en dev las correspondencias de D-81 (los perfiles EDN de dev pueden ser de prueba; usa los que existan o crea `PRUEBA_` para las pruebas).
2. Desde 2026-12: una cuenta nueva/recuperable de F2 (D-63, D-64) solo cuenta en F2 si tiene crédito a un EDN (D-66, T-33). Sus piezas van a F2 solo en ese caso; si no, a **Otros** con la subcategoría "Cuentas nuevas sin EDN".
   - Si una cuenta gana el crédito más tarde en el mismo mes (excepción de diciembre o interacción que se registra después en meses donde aplique), sus piezas del mes pasan a F2 al recalcular.
   - Meses anteriores a 2026-12: sin cambio (D-45).
   - F3 no cambia (D-83).
3. Ajusta todo lo que lee F2: `v_ventas_fuente` (o la función equivalente), tarjeta F2 (piezas, cuentas, cierre estimado), gráficas Mes/Año, metas, embudo, Desempeño por EDN, inicio del EDN y controles del cargador. Respeta T-29: nada recorre `ventas` completo; si hace falta, trabaja por mes.
4. Tablero: debajo de F2 o en Otros, la línea "Cuentas nuevas sin EDN: N cuentas · P piezas" que abre la lista de C03-E3 con el motivo de cada una.
5. El control del cargador sigue sumando F1 + F2 + F3 + Otros = total.

## Criterios de aceptación
- Diciembre 2026 con los datos de dev: el total no cambia (4,265); F1 y F3 no cambian; F2 = solo cuentas con crédito a EDN (hoy 0 si nadie tiene interacción) y la diferencia aparece en Otros como "Cuentas nuevas sin EDN".
- Si en dev se registra una interacción de prueba de un EDN con una de las cuentas (con su Abreviacion ligada), esa cuenta y sus piezas pasan a F2 y al Desempeño por EDN.
- Noviembre 2026 y anteriores muestran las mismas cifras que antes.
