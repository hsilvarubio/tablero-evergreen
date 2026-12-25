# C-05 · Evaluación del chat

**Estado: PENDIENTE.** El chat todavía no se ha evaluado con el modelo real: la función `preguntar` no está desplegada en desarrollo, y la despliega el Orquestador (D-96). No hay aciertos, tiempos ni costos medidos. Que las pruebas de C-05 pasen no dice qué tan bien contesta: usan respuestas simuladas.

## Qué está listo

- `tests/chat/preguntas.yaml`: 28 preguntas en español, con las 8 de Salomón, seguimientos y 4 que no tienen datos (deben decirlo sin inventar cifras).
- `tests/chat/esperados.py`: calcula las cifras correctas de las 24 restantes con SQL directo en desarrollo. Ya corrió, con ventas al 21 dic 2026; quedan en `privado/`, sin versionar.
- `tests/chat/evaluar.py`: hace las preguntas, compara cifras (±0.5 %), revisa el formato y mide tiempo y costo.

## Cómo correrla

1. Despliega la función en desarrollo con `docs/guias/desplegar-chat.md`, pasos 1 a 4.
2. Corre:

```powershell
python tests/chat/esperados.py
python tests/chat/evaluar.py
```

El evaluador da acceso al usuario `PRUEBA_direccion` solo mientras corre y borra sus conversaciones al terminar. Cada corrida gasta saldo de Anthropic, con un máximo de 8 consultas por pregunta. Para probar pocas: `--solo V1,V2`.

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
Sin corridas todavía.
<!-- evaluacion:fin -->

## Ajustes

Ninguno todavía.
