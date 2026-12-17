# C01-E1 — Esquema, seguridad y catálogos

## Contexto
Todo el modelo está en `docs/modelo-datos.md`. Se crea y prueba en el Supabase de **desarrollo** (D-28). En producción lo aplicará el Orquestador con el SQL que generes.

## Pasos

1. **`scripts/aplicar_migraciones.py`**: lee la conexión de `.env.dev` (variable `DB_URL_DEV`) o `.env.prod`; aplica en orden los archivos de `supabase/migraciones/` que no estén en la tabla `_migraciones` (crearla); cada archivo en una transacción. Con `--entorno prod` se niega a correr y solo imprime "Producción la aplica el Orquestador en el SQL Editor" (D-28). Nunca imprime la conexión.
2. **`0001_limpieza_evergreen.sql`**: elimina las tablas `config`, `evergreen`, `expedientes`, `negociaciones`, `ventas`, `visitas` y las funciones `ev_*` si existen (idempotente, `if exists`). En desarrollo no existirán; en producción el Orquestador ya respaldó.
3. **`0002_tipos_y_catalogos.sql`**: tipos enumerados (`rol_usuario`, `tipo_interaccion`, `resultado_interaccion`, `etapa_expediente`, `estado_expediente`, etc.), `perfiles`, `zonas`, `sucursales`, `subsegmentos` (con semilla), `productos`, `metas` (con semilla 2027).
4. **`0003_datos_erp.sql`**: `clientes`, `contactos_crm`, `ventas` (índices por `idcliente`, `(anio, mes)`, `subsegmento`, `sucursal`), `ventas_hist_mensual`, `prospectos`, `cargas`.
5. **`0004_operacion.sql`**: `cuentas`, `interacciones`, `expedientes`, `expediente_eventos`, `credito_bitacora`, `negociaciones`, `solicitudes_correccion`.
6. **`0005_seguridad.sql`**: `rol_actual()`, `zona_actual()`, RLS y políticas por rol para todas las tablas según `docs/modelo-datos.md` §1. Vistas con `security_invoker = true`. Las columnas de margen/saldo no se exponen a EDN: `ventas` y `clientes` solo se leen directo por admin/direccion/comercial/puente; EDN, negociacion y coord_ca leen por vistas `v_clientes_basico` y `v_ventas_sin_margen` limitadas a su zona cuando aplique.
7. **`0006_reglas.sql`**: funciones de negocio iniciales: `primera_compra(id_expediente)`, `actualizar_incorporacion()` (recalcula `primera_compra`, `meses_con_compra`, `incorporado_en` y pasa a etapa `incorporado` cuando corresponde; deja evento), `zona_de_sucursal()`.
8. **Auth**: documenta en el reporte que en ambos proyectos debe estar apagado "Allow new users to sign up" (lo hace el Orquestador en el panel).

## Criterios de aceptación
- Todas las migraciones corren dos veces seguidas en dev sin error (idempotentes).
- Prueba RLS por tabla y por rol: `anon` no lee ni escribe nada; un EDN no ve clientes ni ventas de otra zona; un EDN nunca recibe `utilidad_bruta`, `saldo_vencido` ni `saldo_total`; `coord_ca` solo actualiza la validación por la función RPC.
- El asesor de seguridad de Supabase (Security Advisor) de dev no reporta errores; los avisos que queden se explican en el reporte.
- El SQL de producción queda listo para copiar (los mismos archivos, en orden).
