# C03-E3 — Ver cuáles son y por qué (D-69, D-67)

## Pasos
1. En el Tablero, el número de cuentas nuevas de las tarjetas F2 y F3 y cada número de "Desempeño por EDN" (cuentas nuevas y piezas) abren una lista de clientes.
2. Columnas: cliente (con liga a su ficha), tipo (Nueva / Recuperable), subsegmento, sucursal de la venta, EDN asignado (Abreviacion), piezas del mes, primera compra del mes, última compra previa de Llanta Camión, parque vehicular, interacción que da el crédito (fecha y quién) y, si no cuenta para un EDN, el motivo en lenguaje de negocio ("Sin EDN asignado", "Sin interacción antes de la compra", "Parque vehicular de 20 o menos", etc.).
3. Agrega la lista de clientes que **no cuentan como cuenta nueva** en el mes pero compraron (por ejemplo, CUENTAS MEDIANAS con parque ≤ 20), con su motivo, como pestaña aparte.
4. Nueva vista "Clientes sin EDN asignado" (Admin y Clientes, visible para admin, direccion, comercial y puente): Abreviacion vacía o sin correspondencia, ordenada por: cuenta nueva del mes, en agenda, con venta en los últimos 12 meses, resto. Con filtro por zona.
5. Respeta D-25/D-35: margen, utilidad y saldos solo para los roles autorizados.

## Criterios de aceptación
- Desde el Tablero se llega a las 17 cuentas de diciembre y cada una dice si le cuenta a un EDN y, si no, por qué.
- Un EDN solo ve las listas de su propio desempeño; Dirección ve todas.
