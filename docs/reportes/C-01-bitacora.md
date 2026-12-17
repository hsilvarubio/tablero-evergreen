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
