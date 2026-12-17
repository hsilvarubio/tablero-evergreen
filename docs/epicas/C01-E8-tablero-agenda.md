# C01-E8 — Tablero y agenda

Mockups: `Tablero.dc.html` (vista Dirección), `Main.dc.html` (inicio EDN), `AgendaHR.dc.html` (agenda de Héctor Real).

## Tablero (pantalla de entrada, D-16)

Funciones SQL que devuelven agregados ya filtrados por rol (D-25). Universo meta según D-20. Periodo por omisión: último mes con ventas cargadas; el tablero dice "Datos al <fecha de la última venta cargada>".

1. **Vista Dirección / Comercial / Puente / Admin**: filtros periodo, ciudad (plaza), sucursal, EDN/zona, subsegmento.
   - KPIs: llantas vendidas vs meta del mes (`metas`); clientes con venta; llantas por cliente; margen % (con la etiqueta "costo de facturación", D-23); cuentas nuevas ganadas acumuladas vs meta acumulada (180 al año, prorrateada).
   - Gráfica de llantas por mes (barras reales) contra la curva de `metas` (línea). Hecha a mano en SVG accesible (sin librerías). Incluye los meses de 2026 disponibles como referencia.
   - Tabla por subsegmento: clientes con venta, llantas, llantas/cliente, margen %, mezcla Hankook / Goodyear / Económicas (D-24), variación vs mes anterior; renglón total.
   - Embudo: prospectos con interacción / 500, llegaron a propuesta / 400, cuentas ganadas / 180, incorporadas.
   - Desempeño por EDN: interacciones, primeros contactos, cuentas ganadas vs cuota (3 por mes), llantas de cuentas nuevas.
2. **Vista EDN** (celular, inicio): "Mi avance del mes" (cuentas nuevas vs 3, avance anual vs 36, primeros contactos de la semana, interacciones de la semana, llantas de mis cuentas nuevas) y debajo "Hoy te toca".
3. **Vista Negociación y Coord. CA**: KPIs de su módulo (negociaciones abiertas / entregas pendientes) y el resumen general sin margen.

## Agenda (calculada, sin depender de fechas capturadas)

Funciones `agenda_edn()` y `agenda_puente()` que devuelven renglones con prioridad, tipo, cuenta, texto y objetivo. Tocar un renglón lleva a la interacción (EDN) o al expediente (Héctor Real) con el objetivo precargado.

- **EDN**, en orden: 1) confirmar presentación con Héctor Real en los próximos 3 días; 2) pasar a Héctor Real cuentas con interlocutor y resultado positivo sin primer contacto; 3) compromisos de hoy o vencidos (`siguiente_fecha`); 4) cuentas con última interacción hace más de 7 días sin siguiente paso; 5) recuperar clientes de su zona con caída (< 60% vs año anterior, mayor venta primero; bandera de saldo vencido); 6) primer acercamiento a prospectos del Top de su zona sin interacción, por subsegmento (Macro, Grandes, Cuentas Medianas o Regionales, Medianos) y lugar.
- **Héctor Real**, en orden: 1) tomar expedientes por tomar (más días esperando primero); 2) presentaciones de hoy y mañana y las pasadas sin resultado; 3) presentaciones por agendar; 4) propuestas ganadas por conectar con el CA (y entregas regresadas por Israel); 5) propuestas en negociación o enviadas (más días primero); 6) inteligencia incompleta (dice qué falta); 7) negociaciones propias con 5+ días sin movimiento; 8) incorporados sin compra 45 días después de la entrega.
- Selector "Quién" para puente y admin: ver la agenda de cualquier EDN o "Todo el equipo" (3 primeras de cada uno).
- Mientras la zona de un EDN no esté asignada (D-22), su agenda muestra solo lo que él mismo registró y un aviso "Tu zona aún no está asignada".

## Criterios de aceptación
- Con los datos reales de dev, las piezas del universo meta por mes cuadran con E2 (sep 2,771; oct 3,144).
- e2e: un EDN no recibe margen en la respuesta de red del tablero.
- Pruebas SQL para cada regla de agenda con datos sintéticos (un caso por prioridad).
- El tablero carga en menos de 3 s con los datos reales de dev.
