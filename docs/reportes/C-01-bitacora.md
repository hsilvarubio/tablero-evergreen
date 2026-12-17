# Bitácora de la cola C-01 (decisiones técnicas del arquitecto)

Se resume en `docs/reportes/C-01.md`.

| # | Tema | Decisión técnica del arquitecto |
|---|---|---|
| T-01 | supabase-js | Build UMD 2.120.1 envuelto como módulo ES (el `+esm` de jsDelivr no es autocontenido). Extensión `.js`: `python -m http.server` en Windows sirve `.mjs` como `text/plain`. |
| T-02 | Margen y saldos (D-25) | Privilegios por columna: `authenticated` no recibe `saldo_*` ni `utilidad_bruta`. Los roles con margen los reciben solo por funciones SECURITY DEFINER que validan `rol_actual()` y **omiten la llave** del JSON si el rol no está permitido. Columna generada `con_saldo_vencido` para el EDN. Vistas `v_clientes_basico` y `v_ventas_sin_margen` con `security_invoker`. |
| T-03 | Zona de prospectos | Zona = la de las sucursales de su ciudad (normalizada con función propia, sin la extensión `unaccent`); si la ciudad tiene sucursales en zonas distintas, queda sin zona. Se recalcula en cada carga. |
| T-04 | Prospectos sin duplicados | Top Evergreen completo (`en_top = true`) + hojas Universo con En Top = No. Control: Universo con En Top = Sí debe sumar lo mismo que Top. Prospectos con `idcliente` abren la cuenta con el `id_crm` del cliente (el menor si la Cuenta se repite) y guardan también `prospecto_id`. |
| T-05 | Dueño de la cuenta (D-13) | `edn_id` = EDN de la zona; si no hay, el EDN que registró; si registra alguien que no es EDN y no hay EDN de zona, null. Al cargar zonas solo se llena `edn_id` donde está en null. |
| T-06 | Método | Tester y revisor al cierre de cada épica; commits intermedios pasan `pytest tests -q`; `0005_seguridad.sql` y toda función SECURITY DEFINER o cambio de RLS pasan por el revisor antes de su commit. |
| T-07 | D-15 en la base | Trigger en `expedientes` (insert y cambios de etapa/estado) que rechaza cuentas sin `id_crm` con subsegmento nulo o `abre_expediente = false`. |
| T-08 | Primera compra | Corte = primera interacción con `marca_primer_contacto`; cuenta ERP = `coalesce(ca_id_crm, cuentas.id_crm)` → `clientes.cuenta`; venta con `fecha > corte`. Ventana de "cuenta nueva" como parámetro (12 meses por omisión) mientras se decide la pregunta P-02. |
| T-09 | Contraseña temporal | `marcar_password_cambiada()` SECURITY DEFINER solo sobre `auth.uid()`; en `perfiles` solo admin actualiza. |

## Preguntas de negocio para el Orquestador (no detienen la cola)

- **P-01.** Cuando se asignen las zonas, ¿las cuentas que abrió un EDN en una zona que resulta ser de otro se reasignan? A) Se quedan con quien las abrió (recomendada). B) Pasan al EDN de la zona.
- **P-02.** ¿Qué cuenta como "cuenta nueva ganada" (D-14)? A) Solo cuentas sin compra en los 12 meses previos al primer contacto: prospectos y recuperaciones (recomendada). B) Cualquier cuenta con expediente y compra posterior. Implementado A con ventana configurable.

## Revisión de seguridad del SQL (revisor, 16 dic) — aplicada

- Validaciones de rol con `coalesce(...)`: un usuario inactivo o sin perfil (`rol_actual()` null) ya no pasa en `recalcular_zonas`, `actualizar_incorporacion`, `buscar_empresas`, `contexto_interaccion` ni `corregir_interaccion`.
- `contexto_interaccion`: el EDN solo recibe último contacto y expediente (id, etapa) de empresas que puede ver (mismo criterio que `cuentas_leer`); de las demás solo nombre, ciudad, subsegmento, unidades y si hay expediente.
- `corregir_interaccion`: aplica D-15 al cambiar subsegmento con expediente activo y deja evento `datos` en `expediente_eventos`.
- `primera_compra(uuid)` ya no se concede a `authenticated` (el front no la usa).
- `agenda_edn` devuelve la bandera como `con_saldo_vencido` (no la confunde con la columna sensible).
- 0001: protección extra si ya existen `perfiles` o `cuentas`.
- **T-10 (aceptada):** `buscar_clientes` y `ficha_cliente` muestran al EDN el chip "En negociación · N llantas" (estatus y volumen) aunque la RLS de `negociaciones` no le deja leer la tabla; lo pide el mockup de Clientes y no es margen ni saldo.
- Negociaciones: el rol `negociacion` solo edita las que tiene como responsable (antes también las que creó, lo que le permitía reasignarse una que puente pasó a otro).

## Observaciones del tester (16 dic) para revisar con datos
- `buscar_empresas` deja al EDN ver nombre/ciudad/subsegmento/unidades de empresas de cualquier zona (aceptado por el revisor: hace falta para registrar interacciones antes de que D-22 asigne zonas; sin contactos, saldos ni ventas).
- `clientes` y `ventas`: todo `authenticated` lee directo las columnas no sensibles (EDN filtrado por zona); saldos y utilidad siguen negados por privilegios de columna (T-02). Difiere de E1 §6, que pedía vistas para los demás roles: mismo efecto de seguridad.
- `negociacion` y `coord_ca` leen ventas, prospectos, cuentas e interacciones de todas las zonas (no tienen zona); no ven margen ni saldos.
- La prioridad 7 de la agenda de Héctor Real (negociaciones 5+ días) viene en la llave `negociaciones`, no en `filas`.

## Decisiones registradas por ARIA (16 dic)
D-33 (el EDN busca empresas de cualquier zona; aviso "Esta empresa es de la zona X"; la cuenta es del EDN de la zona), D-34 (negociacion y coord_ca son nacionales) y D-35 (columnas bloqueadas; el margen y los saldos llegan solo por funciones que validan el rol) ya están en `docs/decisiones.md`. Implementación: `contexto_interaccion` devuelve `zona` y `otra_zona`; `interaccion.js` muestra el aviso. Pruebas de D-35 por la API pública: `tests/e2e/test_d35_api.py`. Las cuentas nuevas ya se asignaban a `zonas.edn_id` de la zona de la empresa, y al EDN que registra solo si la zona no tiene EDN.

## Carga en seco (16 dic, `cargar_datos.py --en-seco`, sin conexión)
| Control | Resultado | Esperado |
|---|---|---|
| clientes | 38,145 | 38,145 ✔ |
| contactos | 26,923 | 26,923 ✔ |
| ventas sep–19 nov | 50,010 (sep 14,081 · oct 16,406 · nov 19,523) | 50,010 ✔ |
| Top Evergreen | 1,037 (Universo con En Top = Sí: 1,037) | 1,037 ✔ |
| piezas universo meta sep 2026 | 2,771 | 2,771 ✔ |
| piezas universo meta oct 2026 | 3,144 | 3,144 ✔ |
| piezas universo meta nov 2026 (al 19) | 1,893 | — |
| cruce ventas.idcliente → clientes.cuenta | 5,326/5,326 (100%) | 100% ✔ |
| productos de ventas en el catálogo | 1,094/1,781 (61%) | — ⚠ |

Otros renglones: sucursales 68, zonas.csv 6, productos 4,903, histórico mensual 38,376, prospectos 12,323.
⚠ El 39% de las claves de producto de ventas no está en `CAT_Grupos`. No afecta la meta (se filtra por segmento y línea de ventas), pero la mezcla Hankook/Goodyear/Económicas (D-24) toma la marca del catálogo: lo que no está ahí se muestra como "sin dato" (no se adivina). Hay que medir con datos en dev cuántas piezas del universo meta caen ahí; si son muchas, pedir el catálogo completo.

## Incidente de identificadores (17 dic) — resuelto, sin daño
Los identificadores de Supabase del prompt de arranque y de los `.env` estaban cruzados. Al ver que `DB_URL_DEV` tenía el identificador `pjitaqtizaoajezcagwy`, que el prompt marcaba como producción, me detuve y avisé que creía haber migrado producción. El Orquestador lo revisó en el panel: `pjitaqtizaoajezcagwy` es **crm-beta-dev** y `evxxneqabbykdvcgqled` es **tablero-evergreen** (producción). Lo que estaba cruzado era `SUPABASE_URL_*` y sus llaves entre `.env.dev` y `.env.prod`.
- Las migraciones cayeron en **desarrollo**, que era lo correcto. **Producción no se modificó.**
- La carga falló contra la API de producción (las tablas no existen ahí) y **no escribió nada**.
- Corregido: `.env.*` (Orquestador), `js/config.js` (dev = pjitaq…, prod = evxxne…), D-36, y un candado en `scripts/comun.py` y `tests/conftest.py` que valida el identificador de `DB_URL_*` y `SUPABASE_URL_*` antes de conectar.

## Carga real en desarrollo (17 dic)
- Migraciones 0001–0011: aplicadas y repetidas 3 veces con `--todas`, sin error.
- Corrección encontrada: los proyectos nuevos de Supabase no dan privilegios por omisión a las tablas de `public`. Ahora 0005 los otorga explícitos, y 0006 da `service_role` a `recalcular_zonas` y `actualizar_incorporacion`.
- Carga corrida dos veces. Conteos idénticos y sin duplicados: clientes 38,145; contactos 26,923; ventas 50,010 (sep 14,081 · oct 16,406 · nov 19,523); histórico 38,376; prospectos 12,323 (Top 1,037); productos 4,903; sucursales 68. Cruce del 100%. Universo meta: sep 2,771 y oct 3,144 ✔.
- Zonas: `zonas.csv` trae 5 zonas sin EDN y sin sucursales asignadas, así que todos los clientes y prospectos quedan "sin zona" (D-22, pendiente del Orquestador).

### Cobertura del catálogo, solo Llanta Camión
| Universo | Renglones en catálogo | Piezas en catálogo |
|---|---|---|
| Toda la Llanta Camión (sep–19 nov) | 3,352 / 3,360 (99.8%) | 13,549 / 13,572 (99.8%) |
| Universo meta sep 2026 | 629 / 630 | 2,767 / 2,771 (4 sin dato) |
| Universo meta oct 2026 | 697 / 700 | 3,137 / 3,144 (7 sin dato) |
| Universo meta nov 2026 (al 19) | 403 / 405 | 1,885 / 1,893 (8 sin dato) |

El 61% que reporté el 16 dic incluía taller, pólizas, aceites y otras líneas que no van en el catálogo de llantas.
Mezcla del universo meta, sep–19 nov: Económicas 6,278 · Hankook 1,511 · Goodyear 0 · sin dato 19 piezas. Goodyear sí está en el catálogo (434 productos), pero no tuvo venta de Llanta Camión en el universo meta en esos meses. El catálogo trae 65 productos con marca "(Predeterminada)" que cuentan como Económicas.

## Revisión del front (revisor, 17 dic) — aplicada
- **D-33 (bloqueante, en SQL):** antes, registrar una interacción con un cliente de otra zona dejaba la cuenta con `creado_por` = EDN, y eso le abría sus contactos, ventas, interacciones y expediente. Ahora `creado_por` solo da visibilidad mientras la cuenta no tenga zona. Se corrigió en la política `cuentas_leer`, en `ficha_cliente` y en `contexto_interaccion`.
- Negociaciones de prospectos ligadas por `prospecto_id` en `buscar_clientes` y `ficha_cliente`.
- Front:
  - La página ya no queda en blanco en un dominio sin entorno.
  - Objetivos táctiles ≥ 44 px en el celular.
  - Fecha local (no UTC) en el kanban.
  - Etiquetas legibles: estatus de negociación, estado del expediente y detalle de la agenda de Héctor Real.
  - Ruta con hash malformado.
  - Respuestas viejas del buscador se descartan.
  - Doble clic protegido con `unaVez()`.
  - `NO_META` sale del catálogo.

## Zonas reales en desarrollo (17 dic, `zonas.csv` del Orquestador)
Zonas: BAJ, NES, NOR, NTE, PEN. Hay 66 sucursales asignadas; VENTAS CENTRALIZADAS y VENTAS CENTRALIZADAS FRONTERA quedan sin zona a propósito.

| Zona | Clientes TYCMORS | de ellos, en el Proyecto Pilar 1 | Prospectos |
|---|---|---|---|
| NOR | 7,414 | 1,820 | 3,341 |
| NTE | 1,390 | 357 | 1,392 |
| NES | 324 | 143 | 3,072 |
| BAJ | 233 | 60 | 3,016 |
| PEN | 45 | 37 | 1,502 |
| **Sin zona** | **226** (194 sin sucursal en el CRM, 32 en VENTAS CENTRALIZADAS) | 150 | 0 |
| Total | 9,632 | 2,567 | 12,323 |

Correcciones que salieron al cargar las zonas:
- El filtro de la API iba con comillas (`eq."X"`) y PostgREST las toma como parte del valor, así que ninguna sucursal recibía zona. Ya va sin comillas.
- La API corta toda consulta a los 8 s y `recalcular_zonas` tarda más con datos reales. En 0006, `service_role` (solo lo usa el script de carga) tiene `statement_timeout = 10min`.
- Las zonas que ya no vienen en `zonas.csv` se quitan si ningún usuario las tiene. Quedaban CDJ, CEN, GDA, MTY y VER de una versión anterior del archivo.
- En la recalculación, la cuenta de una empresa con zona es del EDN de esa zona aunque la zona aún no tenga EDN (D-13/D-33). Solo una empresa sin zona queda con el EDN que la registra. Cuando la zona recibe EDN, la cuenta y su expediente pasan a ese EDN.
- No se crearon usuarios reales en desarrollo: solo los PRUEBA_. `usuarios.csv` no se usó.

## Revisión de seguridad del SQL (revisor, 17 dic, 3ª ronda) — aplicada
- 0005: antes de otorgar privilegios a `authenticated`, un candado detiene la migración si alguna tabla de `public` está sin RLS (por ejemplo, restos de un esquema anterior en producción).
- D-33 con prospectos: `creado_por` solo da acceso mientras el prospecto no tenga zona, en `prospectos_leer` y en `ficha_cliente`. Lleva prueba.
- `service_role`: `statement_timeout` bajó a 3 min y quedó documentado en `C-01-produccion.md`, con la forma de revertirlo.
- Cuando la zona recibe EDN y el expediente pasa a ese EDN, queda un renglón `asignado` en `expediente_eventos`.

## D-38 en el tablero — hallazgo de datos
`ventas_hist_mensual` (hoja Ventas de Evergreen) **solo trae el universo del Pilar 1**. Sus totales de Llanta Camión coinciden exactos con los controles del Pilar: sep 2,771 y oct 3,144, contra 5,078 y 5,594 del total.
- La tendencia del **Proyecto Pilar 1** usa el histórico para los meses anteriores a septiembre 2026.
- La curva del **Llanta Camión total** solo muestra los meses con venta detallada (sep–nov 2026) y no rellena los anteriores con el histórico, porque sería un total falso (CLAUDE.md: no inventar métricas). Para ver la tendencia del total antes de septiembre hace falta un histórico mensual con todos los segmentos.

## Galería (verificador, 17 dic) y correcciones
32 capturas en `galeria/C-01/` (índice `LEEME.md`), solo con usuarios PRUEBA_ en dev, sin errores de consola ni respuestas HTTP ≥ 400. Corregido después:
- **Búsquedas con `_` o `%`:** se escapan con `escapar_like()` en `buscar_clientes` y `buscar_empresas`. Antes, "PRUEBA_" también encontraba clientes reales.
- **`limpiar()` de las e2e:** filtra `like.PRUEBA\_*` con el guion bajo literal, para que nunca borre registros reales que empiecen con "PRUEBA".
- **Pruebas SQL:** usan zonas y sucursales `PRUEBA_SQL_*`, separadas de las de las e2e, que persisten.
- **Textos:**
  - "El EDN pasó esta cuenta hoy" (antes decía "hoy atrás");
  - "Entregado al Centro de Atención el…" (sin el nombre fijo);
  - el mes en curso aparece como "(parcial)" en el selector de periodo;
  - el filtro dice "Subsegmento (Pilar 1)".
- **Desbordes:** la columna lateral se amplió a 440 px, las tablas anchas se desplazan dentro de su tarjeta y los chips del kanban se parten en dos renglones.

Quedan como observación, sin cambio:
- Las etiquetas del eje de la gráfica crecen cuando ocupa todo el ancho (coord_ca y negociacion).
- Hay franjas en blanco en Interacción.
- El aviso de D-33 muestra la clave de la zona (NOR) y no su nombre.
- La ficha del EDN en el celular no tiene margen lateral.
