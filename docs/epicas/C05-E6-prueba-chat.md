# C05-E6 — Set de prueba del chat y criterio de éxito

## Pasos
1. `tests/chat/preguntas.yaml` (versionado, sin datos de clientes): ~25 preguntas en español como las diría Dirección, incluidas las 8 de Salomón:
   1. ¿Cómo vamos contra presupuesto y contra el año pasado, en el mes y en el acumulado?
   2. Al ritmo actual, ¿cómo cerramos el mes y el año, y cuánto nos falta vender por día para llegar?
   3. ¿Por qué bajó la venta este mes: fue volumen, precio o mezcla de producto?
   4. ¿Dónde estamos creciendo en venta pero perdiendo margen?
   5. ¿Qué sucursales explican la mayor parte de la desviación contra el presupuesto, y es algo puntual o ya es tendencia?
   6. ¿Qué clientes importantes dejaron de comprar o bajaron fuerte en los últimos 3 meses, y cuánto representan?
   7. ¿Qué tanto dependemos de nuestros 10 clientes y nuestras 3 marcas principales, y ha subido ese riesgo?
   8. ¿Funcionó el último ajuste de precios o promoción? ¿Ganamos volumen suficiente para compensar el margen que cedimos?
   Más variantes y seguimientos ("¿y en Chihuahua?", "¿y solo TYCMORS?", "compáralo con noviembre"), y 3 preguntas sin datos (inventario, presupuesto de gastos, competencia) para verificar que dice que no los tiene.
2. Respuestas esperadas calculadas con SQL directo en dev, guardadas en `privado/chat-esperados.json` (no versionado).
3. `tests/chat/evaluar.py`: corre el set contra la función de **dev** con un usuario de prueba de la lista blanca, compara cifras clave (tolerancia ±0.5 %), revisa formato (D-91) y mide tiempos. Reporte en `docs/reportes/C-05-chat-evaluacion.md` con solo conteos, aciertos y tiempos; el detalle por pregunta en `privado/`.
4. Ajusta instrucciones, glosario o vistas (no el código de la función, salvo error) hasta cumplir el criterio. Cada ajuste queda en el reporte.
5. Requiere que el Orquestador haya desplegado la función en dev con su secreto (ver guía de E5). Si no está desplegada, deja todo listo, anótalo y continúa con lo demás; no te detengas.

## Criterio de éxito (aceptación del MVP)
- ≥ 90 % de las preguntas con datos responden con cifras correctas.
- Las 3 preguntas sin datos dicen que no hay datos y no inventan.
- 90 % de las respuestas en < 30 s.
- 100 % con "Cómo lo calculé" y "Datos al".
- Costo promedio por pregunta reportado (tokens y USD estimados).
