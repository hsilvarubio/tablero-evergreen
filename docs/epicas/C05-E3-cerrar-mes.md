# C05-E3 — Cerrar mes (D-86)

## Pasos
1. Tablas: `cierres_mes` (anio, mes, estado cerrado/abierto, cerrado_por, cerrado_en, reabierto_por, reabierto_en, motivo) y fotos del cierre: piezas por fuente y mes (F1/F2/F3/Otros, total, clientes con venta) y cuentas nuevas del mes con su tipo, piezas, EDN acreditado y motivo.
2. `cerrar_mes(anio, mes)`: solo admin; toma la foto con las reglas vigentes en ese momento (incluida la excepción de diciembre 2026). `reabrir_mes(anio, mes, motivo)`: solo admin, motivo obligatorio; borra la foto y lo deja en bitácora.
3. Todas las lecturas (Tablero, fuentes, Desempeño por EDN, listas de cuentas nuevas, controles del cargador, capa `analitica` del chat) usan la foto si el mes está cerrado y el cálculo vivo si está abierto.
4. Cargar ventas de un mes cerrado: el script y Admin avisan y piden confirmar ("el mes está cerrado; la foto no cambia hasta reabrirlo").
5. Admin → "Cierre de mes": lista de meses con su estado, botón "Cerrar mes" con resumen previo (piezas por fuente, cuentas nuevas con y sin EDN) y confirmación escrita del mes ("CERRAR 2026-12"). En el Tablero, un mes cerrado muestra "Mes cerrado el <fecha>".
6. Respeta T-29: nada recorre `ventas` completo; la foto es de un mes.

## Criterios de aceptación
- Cerrar diciembre en dev y luego cambiar la Abreviacion de un cliente acreditado no cambia diciembre, pero sí enero.
- Reabrir pide motivo y queda registrado.
- Un no admin no puede cerrar ni reabrir (prueba por API).
