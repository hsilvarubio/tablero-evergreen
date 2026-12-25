# Modelo de datos — CRM beta Plan de Choque

Base: Postgres de Supabase, esquema `public`. Toda tabla tiene **RLS activado**. Nombres en español, minúsculas y con guion bajo.

## 1. Roles (`rol_usuario`)

| Rol | Quién | Ve | Escribe |
|---|---|---|---|
| `admin` | Héctor Silva | Todo | Todo (catálogos, usuarios, correcciones) |
| `direccion` | Salomón Sabag, José Gándara | Todo, con margen | Nada operativo |
| `comercial` | Armando Villanueva | Todo, con margen | Negociaciones |
| `puente` | Héctor Real | Todo, con margen | Expedientes, bitácora de crédito, negociaciones, interacciones |
| `negociacion` | Ilse R., Gladys A. | Clientes, negociaciones | Sus negociaciones |
| `edn` | 5 EDN | Clientes, ventas (sin margen) e interacciones **de su zona**; sus expedientes | Sus interacciones; datos del primer contacto mientras Héctor Real no toma el expediente |
| `coord_ca` | Israel | Clientes; expedientes en Conexión CA | Solo aceptar o regresar entregas (por función RPC) |

Funciones auxiliares (SECURITY DEFINER, `search_path` fijo, **solo ejecutables por `authenticated`**, nunca por `anon`): `rol_actual()`, `zona_actual()`.

## 2. Catálogos (los carga el script; los edita admin)

- **`sucursales`**: `sucursal` (PK, texto como viene del ERP), `ciudad`, `en_proyecto` (bool), `zona` (FK a `zonas`, nulo hasta que el Orquestador asigne). Fuente: hoja *Mapeo Sucursales* de `Evergreen_Base_Clientes_TyCMORS.xlsx` (68 sucursales).
- **`zonas`**: `zona` (PK: CDJ, CEN, MTY, VER, GDA…), `nombre`, `edn_id` (FK a `perfiles`, nulo).
- **`subsegmentos`**: `subsegmento` (PK, texto del ERP), `segmento`, `cuenta_meta` (bool), `abre_expediente` (bool), `orden`. Semilla:
  - MACRO TRANSPORTISTAS, GRANDES TRANSPORTISTAS, MEDIANOS TRANSPORTISTAS, CUENTAS MEDIANAS O REGIONALES → `cuenta_meta = true`, `abre_expediente = true`
  - PEQUEÑOS TRANSPORTISTAS, HOMBRES CAMION → `false`, `false`
- **`productos`**: `prod_abrev` (PK), `grupo`, `descripcion`, `linea` (LLTAC/LLTCM), `tier` (PREM/VMED/ECON…), `medida`, `posicion`, `servicio`, `tipo`, `marca`, `mezcla` (generada: `HANKOOK`, `GOODYEAR` o `ECONOMICA`, D-24). Fuente: `CAT_Grupos_2.xlsx`.
- **`metas`**: `anio`, `mes`, `llantas_meta`. Semilla 2027 (D-20): ene–mar 7,000; abr 7,500; may 8,000; jun 8,500; jul–dic 9,000. Editable.

## 3. Datos cargados del ERP (reemplazo completo en cada carga)

- **`clientes`** ← `CRM.xlsx`. `id_crm` (PK ← `ID`), `cuenta` (← `Cuenta`, **no único**: 27 repetidas), `cliente`, `rfc`, `agrupador`, `segmento`, `subsegmento`, `sucursal`, `asesor`, `abreviacion`, `status`, `direccion`, `colonia`, `cp`, `poblacion`, `parque_vehicular`, `camiones`, `potencial_mensual` (← `Suma de PotImpMensual`), `venta_ult_mes`, `venta_u365`, `saldo_vigente`, `saldo_vencido`, `saldo_total`. Limpieza: quitar la fila "Total general", convertir "(en blanco)" a nulo, quitar saltos de línea en nombres.
- **`contactos_crm`** ← `CONTACTOS.xlsx`. PK (`sisflota_folio`, `cont_folio`). `cuenta` (← `Cuenta_Mizar`), `ciudad`, `contacto`, `puesto`, `email`, `telefono`, `celular`. "(blank)" → nulo; teléfono 1111111111 → nulo; nombres "CONTACTO" y "PENDIENTE" se guardan pero se marcan `nombre_generico = true`.
- **`ventas`** ← `VENTAS_*.xlsx` o `VENTAS_*.csv` (D-60; detalle diario por cliente y producto). `fecha`, `anio`, `mes`, `idcliente`, `cliente`, `segmento`, `subsegmento`, `agrupador`, `linea_negocio`, `familia`, `producto`, `sucursal`, `ejecutivo`, `venta`, `utilidad_bruta`, `unidades`, `carga_id`. Montos vienen como `$3754` y negativos como `($4)`; el margen % se recalcula, no se carga. Una carga reemplaza los meses que trae el archivo.
- **`ventas_hist_mensual`** ← hoja *Ventas* de Evergreen (2024–2026 mensual, 4 subsegmentos meta). Desde C-02 es solo respaldo: toda regla usa `ventas` y cae al histórico únicamente para los meses que `ventas` no tiene.
- **`prospectos`** ← hojas *Top Evergreen*, *Universo Transporte* y *Universo Otros Giros*. `id` (uuid), `empresa`, `razon_social`, `rfc` (nulo por ahora), `ciudad`, `subsegmento_estimado`, `lugar_top` (nulo si no está en el Top), `en_top` (bool), `tipo` (Prospecto / Recuperación / Cliente activo), `idcliente` (si cruza con CRM), `giro`, `actividad`, `personal_ciudad`, `estados_presencia`, `municipio`, `direccion`, `telefono`, `correo`, `web`, `fuente`, `confianza_cruce`, `nota`, `origen` (`evergreen` / `salomon` / `edn`). Lista objetivo inicial = `en_top = true`.
- **`cargas`**: bitácora de cada carga: `tabla`, `archivo`, `renglones`, `usuario`, `entorno`, `fecha`.

### Agregado en C-02 (0012–0017)

- **`regiones`** ← `REGIONES*.xlsx` (D-61): `sucursal` (PK), `region`, `zona`, `plaza`. La plaza agrupa sucursales para filtros y semana de campo.
- **`configuracion`**: `clave`, `valor` (texto). Entre otras: `fecha_corte_base`, `base_meses`, `llantas_por_camion_anio` (D-50, 10), `cuentas_edn_mes`, `margen_objetivo` (solo roles con margen), `tripartita_ultima`.
- **`cuentas_base`** (D-46): clientes con compra de Llanta Camión en los 12 meses previos al corte; se congela con `congelar_base()` (admin). `origen` = `ventas` o `historico`.
- **`v_ventas_fuente`** (vista, security invoker): cada renglón de Llanta Camión con su `fuente` (D-45): F1 cuentas base, F2 cuentas nuevas, F3 recuperación, OTROS.
- **`metas_fuente`**, **`metas_detalle`** (D-47, D-48): piezas y cuentas nuevas por mes y fuente, y su reparto por zona/EDN; `generar_metas(p_reemplazar)` con `reparto_f1..f3`, `edn_reparto`, `cuentas_f2_mes`.
- **`credito_express`** ← `CRedito_Express_DDMMAAAA.xlsx` (D-57; reemplazo completo): `idcliente`, `cliente`, `tipo`, `plazo`, `limite`, `saldo`, `vencido` (sensibles, D-25), `fecha_lista`. **`credito_express_entregas`** sobrevive a las cargas.
- Clientes: `potencial_llantas_mes` = camiones × factor / 12 y `participacion` (T-15: nulo sin camiones).
- **`interacciones`** v2: `resultado` solo `con_interlocutor_interesado`, `pide_propuesta`, `sin_interes_por_ahora`; `tipo_visita` (catálogo), `acuerdos`, `monto_potencial`; `siguiente_paso` del catálogo con fecha obligatoria.
- **`expedientes`** v2: `num_bases`, `estados`, `monto_potencial_mes`, `acuerdos`, `proxima_accion`, `proxima_fecha`. Se abre solo al registrar una interacción completa (D-54) y se reabre desde *perdido*. Estatus comercial de 8 columnas = `estatus_comercial(etapa, estado, prop_estatus, ca_validacion)` (D-56, T-20).
- **`expediente_competencia`**: competidores por expediente (marca, precio, condiciones…); escriben puente/admin por función, con evento `competencia`.
- **`ejecutivas_negociacion`** (EJECUTIVO6 Ilse R., EJECUTIVO7 Gladys A.; `perfil_id` lo liga el Orquestador) y **`tripartitas`**: llamada EDN + Héctor Real + ejecutiva (alternada) + Comercial; aparece en las 4 agendas.
- **`semanas_campo`**: el EDN declara una semana (≤ 7 días) en una plaza; su agenda se filtra a esa plaza.
- **`cargas_pendientes`**, **`cargas_staging`** (E6): staging privado de las cargas desde Admin; sin políticas ni grants a `authenticated`, solo funciones `carga_*` que exigen admin.

### Agregado en C-04 (0026–0029)

- **F2 solo con EDN** (D-82): desde `configuracion.f2_solo_edn_desde` (2026-12), `v_ventas_fuente` manda a OTROS lo de F2 sin crédito a un EDN. `v_ventas_fuente_d45` conserva la clasificación de D-45. Las dos son internas (sin grant a `authenticated`). El crédito se calcula en vivo con la Abreviacion y el EDN vigentes (`_creditos_edn()`).
- **`hoy_negocio()`** y **`fecha_negocio(timestamptz)`** (D-85): el día en `configuracion.zona_horaria`. Toda función nueva usa estas y nunca `current_date`.
- **`clientes.no_viene_crm`**: fecha del último CRM cargado si el cliente no vino en él; nulo = vigente. Nunca se borra a nadie (T-31).
- **`cargas_recalculo`**: zonas (por cuenta) y potenciales (por cliente) pendientes tras cargar clientes desde Admin; si una carga se corta, la siguiente los termina. Sin acceso directo.
- **`abreviaciones_inactivas()`** (D-81): las de `configuracion.abreviaciones_inactivas` y las ligadas a un EDN dado de baja. Solo cambia el texto a "EDN inactivo".

## 4. Operación

- **`perfiles`**: `id` (PK = `auth.users.id`), `nombre`, `correo`, `rol`, `zona` (para EDN), `activo`, `debe_cambiar_password`.
- **`cuentas`**: la empresa que se trabaja, sea cliente o prospecto. `id` (uuid), `id_crm` (nulo), `prospecto_id` (nulo), `nombre`, `subsegmento`, `unidades`, `ciudad`, `sucursal`, `zona`, `edn_id`, `creado_por`, `creado_en`. Único por `id_crm` y por `prospecto_id`. Se crea en la primera interacción.
- **`interacciones`**: `id`, `cuenta_id`, `usuario_id`, `fecha`, `tipo` (`presencial`, `whatsapp`, `llamada`, `reunion_linea`), `resultado` (`con_interlocutor_interesado`, `sin_contacto`, `sin_interes_por_ahora`, `pide_propuesta`, `no_le_interesa`), `contacto_nombre`, `contacto_puesto`, `contacto_medio`, `siguiente_paso`, `siguiente_fecha`, `nota`, `marca_primer_contacto`, `creado_en`.
- **`expedientes`** (uno por cuenta): `id`, `cuenta_id` (único), `edn_id`, `responsable_id`, `etapa` (`por_tomar`, `presentacion`, `inteligencia`, `propuesta`, `conexion_ca`, `incorporado`), `estado` (`activo`, `pausado`, `perdido`), `motivo_estado`, `fecha_etapa` (entrada a la etapa actual) y campos por etapa:
  - Presentación: `pres_medio`, `pres_fecha`, `pres_resultado` (`por_agendar`, `agendada`, `realizada`, `reagendar`).
  - Inteligencia: `int_decide_nombre`, `int_decide_puesto`, `int_decide_contacto`, `int_consumo_mes`, `int_compra_a`, `int_condiciones`.
  - Propuesta: `prop_volumen_mes`, `prop_precio_condiciones`, `prop_credito_monto`, `prop_credito_dias`, `prop_guia`, `prop_estatus` (`cotizacion_enviada`, `en_negociacion`, `ganada`, `perdida`).
  - Conexión CA: `ca_ejecutivo`, `ca_id_crm`, `ca_quien_pide`, `ca_quien_paga`, `ca_entregado_en`, `ca_validacion` (`pendiente`, `aceptada`, `regresada`), `ca_validado_por`, `ca_validado_en`, `ca_motivo_regreso`.
  - Calculados: `primera_compra` (fecha), `meses_con_compra`, `incorporado_en`.
- **`expediente_eventos`**: auditoría de todo cambio de etapa, estado, entrega y validación: `expediente_id`, `evento`, `de`, `a`, `usuario_id`, `fecha`, `detalle`.
- **`credito_bitacora`**: `expediente_id`, `estatus` (`no_aplica_contado`, `documentos_solicitados`, `documentos_completos`, `en_revision`, `autorizado`, `rechazado`), `comentario`, `usuario_id`, `fecha`.
- **`negociaciones`**: `id`, `cuenta_id` (nulo), `cliente_texto`, `volumen_llantas`, `responsable_id`, `contacto`, `guia`, `estatus` (`cotizacion_enviada`, `en_negociacion`, `ganada`, `perdida`), `notas`, `ultimo_movimiento`, `creado_por`, `creado_en`.
- **`solicitudes_correccion`**: `id`, `id_crm`, `campo` (lista cerrada abajo), `valor_actual`, `valor_propuesto`, `comentario`, `solicitante_id`, `estado` (`pendiente`, `corregido`, `rechazado`), `atendido_por`, `atendido_en`, `creado_en`.

### Campos que se pueden reportar para corrección (D-19)

Cliente: `subsegmento`, `segmento`, `sucursal`, `parque_vehicular`, `camiones`, `status`, `rfc`, `agrupador`, `direccion`, `asesor/EDN`.
Contacto: `nombre`, `puesto`, `celular`, `telefono`, `email`, `contacto nuevo`.

## 5. Reglas de negocio que vive en la base

- **Universo meta (D-20)**: `ventas` con `segmento = 'TYCMORS'`, `linea_negocio = 'LlantaCamion'` y `subsegmento` con `cuenta_meta = true`. Piezas = suma de `unidades` (netas de devoluciones).
- **Clientes con venta**: `idcliente` distintos con piezas > 0 en el mes dentro del universo meta.
- **Primera compra de un expediente**: primera fecha con venta > 0 en `ventas` para la `cuenta` del cliente (`ca_id_crm` → `clientes.cuenta`), posterior a la fecha del primer contacto.
- **Incorporado (automático)**: compras en 2 meses calendario distintos o más desde la primera compra.
- **Caída**: agenda (C-01, `_caida_clientes`) = venta del año en curso < 60% del mismo periodo del año anterior. Pantalla de clientes y agenda de Héctor Real (D-58, `_caida_3m`): últimos 3 meses calendario completos contra los mismos del año anterior. Ambas leen `ventas` y caen al histórico solo para meses que falten.
- **Agenda**: se calcula con funciones SQL (`agenda_edn()`, `agenda_puente()`, `agenda_comercial()`) que devuelven la lista priorizada del usuario que llama.
- **Tablero**: funciones SQL (`tablero_resumen(filtros)`, etc.) que devuelven agregados. Las columnas de margen solo se llenan si `rol_actual()` está en (admin, direccion, comercial, puente) (D-25).

## Agregado en C-05

**Solo lectura (0030, D-87).** Quedan sin permiso de ejecución `editar_cliente`, `guardar_contacto`, `baja_contacto`, `marcar_cambios_enviados`, `conciliar_cambios_crm`, `catalogos_edicion` y `puede_editar`. `cambios_crm` y `contactos_beta` se conservan como historia. `registrar_interaccion` ya no crea empresas.

**Cierre de mes (0031, D-86).**

| Tabla | Qué guarda | Quién la lee |
|---|---|---|
| `cierres_mes` | Un renglón por mes que se ha cerrado: estado, quién y cuándo cerró o reabrió, motivo | Todos: mes, estado y fecha. Lo demás, por `cierres_lista()` (admin) |
| `cierres_ventas` | Foto de los renglones de Llanta Camión del mes, con su fuente y el EDN que suma esas piezas | Solo funciones (lleva utilidad) |
| `cierres_cuentas` | Foto de las cuentas nuevas del mes: tipo, piezas, EDN acreditado, motivo | Solo funciones |
| `cierres_bitacora` | Cada cierre y reapertura, con el resumen de cifras | Admin |

- `cerrar_mes(anio, mes)` y `reabrir_mes(anio, mes, motivo)`: solo admin. Reabrir exige motivo y borra la foto.
- Mes cerrado = se lee la foto; mes abierto = se calcula en vivo. Lo resuelven `_cuentas_nuevas_mes`, `v_ventas_fuente`, `tablero_resumen`, `tablero_edn` y `desempeno_edn`.
- El crédito que vale en un mes abierto se calcula siempre en vivo, también el ganado en un mes ya cerrado.
- Cargar ventas de un mes cerrado pide confirmar y no cambia la foto.

**Capa `analitica` (0032, D-90).** Vistas `ventas`, `clientes`, `calendario`, `metas`, `fuentes_mes`, `cuentas_nuevas_mes`, `actividad_edn`, `expedientes_edn` y `cierres_mes`, más la tabla `glosario`. Sin RFC, contactos ni notas. Solo las lee el rol `analista_ia` (sin inicio de sesión), dueño de `chat_consultar(sql)`, que ejecuta una consulta de lectura con tope de 15 s y 2,000 renglones, y que solo puede llamar `service_role`.

**Chat (0033, D-88 a D-93).** `chat_usuarios` (lista blanca), `chat_conversaciones` y `chat_mensajes` (solo su dueño), `chat_bitacora` (solo admin). La página usa `chat_acceso`, `chat_lista`, `chat_crear`, `chat_renombrar` y `chat_leer`; la función `preguntar` usa `chat_iniciar`, `chat_consultar` y `chat_terminar`. La configuración `chat_*` solo la lee admin.
