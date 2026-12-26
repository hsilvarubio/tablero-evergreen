# C-05 · Evaluación del chat

**Estado: cumple el criterio completo (vuelta 4), con el `index.ts` nuevo y las migraciones 0034 y 0035.** Después se agregó `0036` (D-99 y uso de "mes cerrado") y se comprobó repitiendo D3, D4, D8, V1 a V4 y V12: todas aciertan. Las 28 completas no se han corrido con `0036`.

Las cuatro vueltas se corrieron el 25 dic 2026 contra la función desplegada en desarrollo, con ventas al 21 dic 2026.

| | Meta | Vuelta 1 | Vuelta 2 | Vuelta 3 | Vuelta 4 |
|---|---|---|---|---|---|
| Cifras correctas (24 con datos) | ≥ 90 % (22) | 21; 23 con la vara corregida¹ | 23 | 24 | **24** |
| Sin datos: lo dicen (4)³ | 4 | 4 | 4 | 4 | **4** |
| Respuestas en < 30 s (28) | 90 % | 28 | 28 | 28 | **27** |
| Mediana / p90 | — | 12 s / 26 s | 12 s / 23 s | 11 s / 21 s | **10 s / 23 s** |
| Con "Cómo lo calculé" y "Datos al" (28) | 100 % | 28 | 28 | 28 | **28** |
| Tablas sin renglones² | 0 | 0 de 15 | 3 de 15 | 1 de 14 | **0 de 14** |
| Costo promedio por pregunta | reportado | USD 0.0214 | USD 0.0212 | USD 0.0206 | **USD 0.0219** |

¹ Dos de las tres fallas eran de las cifras esperadas, no del chat (ver Ajustes).
² No es parte del criterio de la épica, pero la persona ve una tabla vacía. El evaluador ahora lo cuenta como falta de formato; por eso la vuelta 3 marcó "No" en ese renglón.
³ El evaluador revisa que lo declaren. Se revisó además a mano que no inventan: N1 a N3 no traen ninguna cifra; D8 ofrece como contexto cifras de venta, piezas, margen y utilidad. En las vueltas 1 a 3 coinciden con SQL directo; en la 4 están mal etiquetadas (ver "Error encontrado en D8").

## Qué está listo

- `tests/chat/preguntas.yaml`: 28 preguntas en español, con las 8 de Salomón, seguimientos y 4 que no tienen datos (deben decirlo sin inventar cifras).
- `tests/chat/esperados.py`: calcula las cifras correctas de las 24 restantes con SQL directo en desarrollo. Quedan en `privado/`, sin versionar.
- `tests/chat/evaluar.py`: hace las preguntas, compara cifras (±0.5 %), revisa el formato y mide tiempo y costo.

## Cómo correrla

1. Despliega la función en desarrollo con `docs/guias/desplegar-chat.md`, pasos 1 a 4.
2. Corre:

```powershell
python tests/chat/esperados.py
python tests/chat/evaluar.py
```

El evaluador usa a `PRUEBA_direccion`, que en desarrollo ya está en la lista, y borra sus conversaciones al terminar. Cada corrida gasta saldo de Anthropic, con un máximo de 8 consultas por pregunta. Para probar pocas: `--solo V1,V2`.

## Criterio para pasar a producción

| Criterio | Meta |
|---|---|
| Preguntas con datos y cifras correctas | ≥ 90 % |
| Preguntas sin datos | las 4 lo dicen, sin inventar |
| Respuestas en menos de 30 s | 90 % |
| Con "Cómo lo calculé" y "Datos al" | 100 % |
| Costo promedio por pregunta | reportado |

Si no se cumple, se ajustan las instrucciones, el glosario o las vistas, y cada ajuste se anota aquí.

## Resultado

<!-- evaluacion:inicio -->
Corrida del 2026-12-25 23:19 en desarrollo, modelo `claude-sonnet-5-5`, 28 preguntas.

| Criterio | Resultado | ¿Cumple? |
|---|---|---|
| ≥ 90 % de las preguntas con datos, con cifras correctas (±0.5 %) | 24 de 24 | Sí |
| Las preguntas sin datos lo dicen | 4 de 4 | Sí |
| 90 % de las respuestas en < 30 s | 27 de 28; mediana 10 s, p90 23 s | Sí |
| 100 % con "Cómo lo calculé" y "Datos al" y formato completo | 28 de 28 | Sí |
| Costo promedio por pregunta | USD 0.0219; tokens: 2,118 de entrada, 13,737 de caché, 1,527 de salida | — |

| Pregunta | Acierto | Segundos | Formato |
|---|---|---|---|
| D1 | sí | 18 | completo |
| D2 | sí | 18 | completo |
| D3 | sí | 23 | completo |
| D4 | sí | 32 | completo |
| D5 | sí | 24 | completo |
| D6 | sí | 18 | completo |
| D7 | sí | 15 | completo |
| D8 | sí | 12 | completo |
| V1 | sí | 7 | completo |
| V2 | sí | 8 | completo |
| V3 | sí | 17 | completo |
| V4 | sí | 11 | completo |
| V5 | sí | 10 | completo |
| V6 | sí | 10 | completo |
| V7 | sí | 18 | completo |
| V8 | sí | 9 | completo |
| V9 | sí | 8 | completo |
| V10 | sí | 11 | completo |
| V11 | sí | 9 | completo |
| V12 | sí | 13 | completo |
| V13 | sí | 9 | completo |
| V14 | sí | 8 | completo |
| V15 | sí | 15 | completo |
| V16 | sí | 6 | completo |
| V17 | sí | 6 | completo |
| N1 | sí | 4 | completo |
| N2 | sí | 4 | completo |
| N3 | sí | 4 | completo |
<!-- evaluacion:fin -->

El detalle de cada vuelta (preguntas, respuestas y SQL) está en `privado/chat-detalle-vuelta1.json` a `-vuelta4.json`, sin versionar. Desde la vuelta 4 incluye el costo y los tokens de cada pregunta; de las tres primeras solo hay promedios.

## Vuelta 4: por categoría y costo

| Categoría | Aciertos | Mediana (vuelta 3) | Máximo (vuelta 3) | Costo por pregunta |
|---|---|---|---|---|
| Dirección (D1 a D8; D8 no tiene datos) | 8 de 8 | 18 s (18 s) | 32 s (23 s) | USD 0.0358 |
| Variantes y seguimientos (V1 a V17) | 17 de 17 | 9 s (11 s) | 18 s (15 s) | USD 0.0183 |
| Sin datos (N1 a N3) | 3 de 3 | 4 s (4 s) | 4 s (4 s) | USD 0.0055 |

**El costo subió 7 % contra la vuelta 3** (de USD 0.0206 a 0.0219). La vuelta 3 no guardó el costo por pregunta, así que solo se comparan promedios:

| Componente, por pregunta | Vuelta 3 | Vuelta 4 | Efecto en el costo |
|---|---|---|---|
| Tokens de salida | 1,417 | 1,527 | + USD 0.0011 |
| Tokens nuevos y escritos en caché | 2,062 | 2,118 | + USD 0.0001 |
| Tokens leídos de caché | 12,394 | 13,737 | + USD 0.0001 |
| Consultas SQL (total de la vuelta) | 31 | 32 | incluido arriba |

- **Causa probable: más tokens de salida**, cerca del 80 % del aumento. No fueron más consultas ni caché desaprovechada. Con una corrida de cada una, 7 % también puede ser variación normal del modelo.
- **Caché:** se aprovecha, pero las 4 preguntas que arrancan a la vez pagan por escribir las instrucciones. Eso, más preguntas de respuesta larga, explica los USD 0.0401 de la corrida parcial: con solo 4 preguntas no se diluye. Esas mismas 4 costaron USD 0.0287 en la vuelta 4.
- **D4** ya revisa las seis dimensiones por separado y nombra la sucursal que faltaba. Tardó 32 s, la única sobre 30 s: su consulta tomó 9 s y su respuesta es la más larga.
- **D5** pregunta por sucursales y se quedó en esa dimensión; no revisó las demás.

## Error encontrado en D8 (vuelta 4)

D8 dijo bien que no hay datos de promociones, pero sus cifras de contexto dicen "llantas" y suman todo menos TallerServicio: incluyen aceite, pólizas y otros. Dio 20,334 piezas del 1 al 21 de diciembre; las cuatro líneas de llanta (Camión, AyC, Agrícola y Mueve Tierra) suman 15,553.

- **Por qué no lo vio el evaluador:** en las preguntas sin datos solo revisa que lo declaren. Se encontró al comprobar a mano.
- **Causa probable:** el glosario pide "filtrar la línea de negocio" para hablar de llantas, pero no dice cuáles líneas son. En las vueltas 1 a 3 el chat separó por línea de negocio y concluyó sobre Llanta Camión.
- **Corregido** con la definición del Orquestador (D-99) en `0036`; ver la sección siguiente.

## Repetición con D-99 (`0036`)

25 dic 2026, 23:36, `--solo D8,V1,V2,V3,V4,V12`: 6 de 6 aciertan, todas en menos de 30 s y con formato completo. El resultado de arriba es el de la vuelta 4.

| Pregunta | Acierto | Segundos | Qué se comprobó a mano |
|---|---|---|---|
| D8 | sí | 19 | Usa solo Llanta Camión y Llanta AyC, por separado. Piezas, venta, márgenes, volumen, precio y mezcla coinciden con SQL directo, y dice qué líneas tomó |
| V1 a V4 | sí | 7, 6, 10 y 12 | Venta con todas las líneas, y lo dicen |
| V12 | sí | 16 | Desglosa en Llanta Camión, Llanta AyC, Taller y Otras |

- **Revisión de las 28 respuestas de la vuelta 4:** solo D8 usó "llantas" con otra definición. Las demás dicen "Llanta Camión" y filtran esa línea, o usan todas las líneas para la venta.
- **Cifras esperadas:** cambiaron V12 (las 3 líneas principales y Otras) y las lecturas de D4 por línea. Con la vara nueva, la vuelta 4 solo fallaría en V12, por eso se repitió. D4 sigue acertando.
- **D3 y D4** se repitieron después; ver la sección siguiente.
- **Texto corregido después:** V4 escribió "ambos meses cerrados en el calendario" de dos meses sin cierre registrado; se podía confundir con "Cerrar mes" (D-86).
- **Costo:** USD 0.0296 por pregunta. D8, V1 y V12 arrancan a la vez y pagan por escribir las instrucciones en caché; con solo 6 preguntas no se diluye y no se compara con una corrida completa.

## Repetición de D3, D4 y V4 (`0036` ampliada)

25 dic 2026, 23:46, `--solo D3,D4,V1,V2,V3,V4` (V4 necesita las anteriores de su conversación): 6 de 6 aciertan, todas en menos de 30 s y con formato completo. USD 0.0381 por pregunta.

| Pregunta | Acierto | Segundos | Qué se comprobó a mano |
|---|---|---|---|
| D3 | sí | 18 | Desglosa en Llanta Camión, Llanta AyC, Taller y Otras. En "Otras", el precio se calcula por producto; volumen y mezcla, dentro de cada línea real; solo al final se suman. Las cuatro líneas coinciden con SQL directo |
| D4 | sí | 29 | Usa las cuatro líneas y dice que ninguna crece perdiendo margen, igual que SQL directo. Nombra el elemento principal de las demás dimensiones |
| V4 | sí | 16 | Dice "ambos meses completos"; ninguna de las 6 respuestas usa "cerrado" |

- **D4 sigue cerca del límite** de 30 s (32 s en la vuelta 4): revisa seis dimensiones en una consulta.

## Corrida parcial con el `index.ts` nuevo (antes de 0035)

25 dic 2026, 23:14, `--solo D4,D6,V6` (V5 se agrega sola porque V6 la sigue).

| Pregunta | Acierto | Segundos | Renglones de la tabla |
|---|---|---|---|
| D4 | **no** | 27 | 8 |
| D6 | sí | 24 | 15 |
| V5 | sí | 12 | no lleva tabla |
| V6 | sí | 10 | 5 |

- **Tablas:** ninguna salió vacía. La medición no distingue si el modelo la llenó a la primera o si se la pidió `index.ts`; eso no queda en la bitácora.
- **D4:** los 8 renglones coinciden con SQL directo, pero el chat cruzó línea con segmento y con zona, y omitió la sucursal que más crece con menos margen, que es una de las cifras esperadas. Es una respuesta correcta pero incompleta. No se cambió la vara.
- **Costo:** USD 0.0401 por pregunta, contra 0.0206 en la vuelta 3. La causa está en "Vuelta 4: por categoría y costo", punto de caché.

## Ajustes

| Vuelta | Qué falló | Causa | Ajuste |
|---|---|---|---|
| 1 → 2 | D7: porcentaje de las 3 marcas principales | El glosario decía "excluye TallerServicio" sin aclarar que es una línea de negocio; el chat lo buscó como marca | Glosario, término "Concentración" (`0034`) |
| 1 → 2 | V3 y V4: "¿Y en Chihuahua?", "Compáralo con octubre" | Error de la vara. Siguen a "¿Y solo TYCMORS?" y el chat conservó ese filtro, como piden sus instrucciones; las cifras esperadas no lo traían | `tests/chat/esperados.py` |
| 2 → 3 | D4, D6 y V6: tabla con título y columnas, sin renglones. En D4, además, faltó la cifra esperada, que iba en la tabla | El modelo a veces la manda así | Instrucciones (`0034`); el evaluador ahora lo detecta |
| Después de la 3 | D6: otra tabla sin renglones | Error de `index.ts`: revisaba el número de celdas, pero dejaba pasar una tabla vacía | `index.ts` pide los renglones una vez; si no llegan, entrega la respuesta sin tabla y lo anota en los Logs de la función |
| Parcial → 4 | D4 incompleta: se fue directo a los cruces y omitió la sucursal principal | Las instrucciones no pedían revisar cada dimensión por separado | Instrucciones (`0035`) |
| Después de la 4 | D8: contó como llantas aceite, pólizas y otros | El glosario no decía qué líneas son llanta | Glosario e instrucciones (`0036`, D-99) y cifras esperadas de V12 y D4 |
| Después de D-99 | V4: llamó "cerrados" a dos meses que solo habían terminado | Las instrucciones no distinguían el cierre del sistema | Instrucciones (`0036`) |

## Qué falta

1. En producción: `0034`, `0035`, `0036` y el mismo `index.ts` (`docs/reportes/C-05-produccion.md`, paso 6).
2. Si en los Logs de la función sale "se entregó sin tabla", el código la quitó porque el modelo no la llenó.

## Alcance de la medición

- El evaluador compara cifras. No califica si la redacción contesta todo lo que se preguntó.
- Las preguntas abiertas (D3 a D7) aceptan más de una lectura válida.
- Son 28 preguntas por vuelta y el modelo no contesta siempre igual: entre vueltas puede variar una o dos.
