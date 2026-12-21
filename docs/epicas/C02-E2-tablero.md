# C02-E2 — Tablero v2: contra la meta y las 3 fuentes

Todo con las funciones SQL que respetan roles (D-25, D-35). Periodo por omisión: mes de la última venta registrada.

## Encabezado
- Visible siempre: **"Ventas registradas al <fecha de la última venta>"** y "Día hábil X de Y" (D-44, D-40).

## Nivel 1 · Llanta Camión total
1. **Llantas vendidas:** real vs meta del mes (diciembre 2026 = 7,000), % de cumplimiento, y **cierre estimado** del mes con su % contra la meta (D-41). Barra de avance con una marca del "ritmo esperado" (días hábiles transcurridos ÷ días hábiles del mes).
2. **Clientes con venta:** real vs mismo mes del año anterior y vs mes anterior, con variación (D-43). Si no hay datos del año anterior, dice "sin dato de <mes año>".
3. **Llantas por cliente:** se queda como está.
4. **Margen bruto:** real vs objetivo 11%, con diferencia en puntos (D-42). Etiqueta "costo de facturación" (D-23).
5. **Gráfica llantas por mes contra la curva:** se queda.
6. **Tabla por segmento:** se queda; la columna de margen se compara contra 11% (verde si cumple, ámbar si no).

## Nivel 2 · Proyecto Pilar 1 — De dónde salen las 3,500 llantas
7. Bloque de encabezado que explica las 3 fuentes en una línea cada una, con su meta del mes (igual que la tabla del plan):
   - F1 Más venta en cuentas base · meta = base + incremento
   - F2 Cuentas nuevas TYCMOR · meta en piezas y en cuentas
   - F3 Plazas nuevas (Oriente y Guadalajara) · meta = base + incremento
8. **Tres gráficas, una por fuente**, cada una con dos vistas (pestañas):
   - **Mes:** piezas acumuladas por día hábil contra la línea de meta prorrateada.
   - **Año:** piezas por mes contra la meta de cada mes.
   - Debajo de cada gráfica: piezas real / meta / % / cierre estimado; clientes con venta vs mismo mes año anterior y mes anterior (F1, F3) o cuentas nuevas vs 15 (F2).
9. **Embudo:** solo cuentas que no son base (F2 y nuevas de F3) (D-49). Verifica con prueba que una cuenta base nunca entra al embudo.
10. **Tabla por subsegmento** (Pilar 1) y **Desempeño por EDN**: se quedan, agregando columnas de meta, % de cumplimiento y cierre estimado (D-48).
11. **Mezcla** Hankook / Goodyear / Económicas por marca de la venta (D-59).

## Criterios de aceptación
- Con datos de dic al 16: real 3,463, meta 7,000, día hábil 14 de 25 (1–16 dic sin domingos), cierre estimado = 3,463 ÷ 14 × 25 (prueba exacta).
- La suma de las 3 fuentes + Otros = total en el mes (prueba).
- EDN sigue sin recibir margen (prueba de red).
- Gráficas en SVG accesible, sin librerías.
- El verificador captura el tablero completo en 1440 px y la vista EDN en 390 px.
