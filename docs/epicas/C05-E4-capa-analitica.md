# C05-E4 — Capa semántica `analitica` y consulta de solo lectura (D-89, D-90, D-92, D-94)

## Pasos
1. Esquema `analitica` con vistas de nombres claros en español (prefijo de negocio, sin abreviaturas crípticas), por ejemplo:
   - `ventas`: una fila por renglón de venta: fecha, año, mes, día hábil del mes, sucursal, plaza, zona, región, id del cliente, nombre del cliente, segmento, subsegmento, agrupador, línea de negocio, marca (familia), producto, unidades, venta, utilidad bruta, fuente (F1/F2/F3/Otros respetando meses cerrados).
   - `clientes`: id, cuenta, nombre, segmento, subsegmento, sucursal, plaza, zona, EDN asignado, parque vehicular, potencial, saldo y saldo vencido, si es cuenta base. Sin RFC, sin contactos.
   - `calendario`: fecha, día hábil sí/no, número de día hábil del mes, días hábiles del mes.
   - `metas` (por mes y fuente, y por EDN), `fuentes_mes`, `cuentas_nuevas_mes`, `actividad_edn` (interacciones, primeros contactos, expedientes por etapa), `cierres_mes`.
   - Evalúa si conviene una vista agregada mensual (`ventas_mes`) para que las preguntas comunes no lean el detalle diario.
2. `analitica.glosario` (término, definición, cómo se calcula, columnas): todas las métricas de D-90, más "precio/volumen/mezcla" (método de descomposición fijo: volumen = Δunidades × precio del periodo base; precio = Δprecio por producto × unidades actuales; mezcla = el resto) y "clientes que dejaron de comprar" (sin compra en los últimos 3 meses con compra promedio relevante en los 12 previos).
3. Rol `analista_ia` (NOLOGIN): `USAGE` en `analitica` y `SELECT` solo en sus vistas; nada más.
4. RPC `chat_consultar(p_sql text)` SECURITY DEFINER, ejecutable solo por `service_role`: valida un solo statement que empiece con `select` o `with` (sin `;` intermedios, sin funciones peligrosas: `pg_sleep`, `dblink`, `lo_*`, `copy`, `set`…), luego `set local transaction read only`, `set local statement_timeout = '15s'`, `set local role analista_ia`, ejecuta y devuelve JSON con columnas, renglones (máx. 2,000, con indicador de truncado) y duración.
5. Índices o vistas materializadas solo si una pregunta del set de prueba (E6) tarda más de 15 s en dev.

## Criterios de aceptación
- `analista_ia` no puede leer nada fuera de `analitica` ni escribir (pruebas: `select` a `public.contactos_crm`, `insert`, `update`, `drop`, dos statements, `pg_sleep(20)` → todas fallan).
- Las cifras de `analitica` cuadran con los controles del Tablero (diciembre por fuente, totales por mes).
