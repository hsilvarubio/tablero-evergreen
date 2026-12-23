# C-03 — Pasos para producción (`tablero-evergreen`), para publicar hoy

Solo el Orquestador. Claude Code nunca toca producción (D-28). Todo lo de abajo ya se aplicó y se probó en desarrollo (ver `C-03.md`).

> Identificadores (D-36): **producción** `tablero-evergreen` = `evxxneqabbykdvcgqled`; desarrollo `crm-beta-dev` = `pjitaqtizaoajezcagwy`. Antes de pegar nada, verifica en el panel que estás en `evxxneqabbykdvcgqled`.
>
> Requisito: C-02 aplicada en producción (0012 a 0019).

**Orden completo (≈ 30 min):** paso 1 revisión previa → paso 2 seis migraciones → paso 3 cargas con el script → paso 4 verificación SQL → paso 5 página → paso 6 prueba en la página → paso 7 pasos manuales.

**E5 (cargar el CRM desde Admin) no está en esta cola:** pasa a C-04. El CRM se sigue cargando con el script (paso 3).

---

## Paso 0. Cómo pegar sin dañar los acentos (incidente de C-02, E1)

Los cuerpos de varias funciones de C-02 llegaron a producción con la codificación equivocada ("aÃ±o" en lugar de "año"). Para que no se repita:

- Copia cada archivo **como UTF-8**. En PowerShell, desde la raíz del repositorio:
  ```powershell
  Get-Content -Raw -Encoding UTF8 supabase\migraciones\0020_c03_acentos.sql | Set-Clipboard
  ```
  y pega en el SQL Editor (o ábrelo en VS Code y copia de ahí).
- Cada migración de C-03 empieza con un **guardia**: si la ñ llegó dañada, se detiene **antes de cambiar nada** con "Este archivo se pegó con la codificación equivocada…". Si ves ese mensaje, vuelve a copiar como se indica arriba y pega otra vez.

## Paso 1. Revisión previa (solo lectura)

0020 repara textos dañados en catálogos. Si una llave dañada y su versión correcta conviven, la reparación chocaría con la llave primaria. Esta consulta **debe devolver 0 renglones**:

```sql
select 'zonas' as tabla, zona as llave from public.zonas where zona ~ '[ÃÂ]'
union all
select 'metas_detalle', clave from public.metas_detalle where clave ~ '[ÃÂ]'
union all
select 'bases_mensuales', clave from public.bases_mensuales where clave ~ '[ÃÂ]';
```

Si devuelve algo, detente y mándame el resultado antes de seguir. (`subsegmentos` no hace falta revisarla: 0020 resuelve sola ese caso.)

## Paso 2. SQL Editor: pega y ejecuta cada archivo completo, uno por uno y en este orden

| # | Archivo | Qué hace | Tiempo en dev |
|---|---|---|---|
| 1 | `supabase/migraciones/0020_c03_acentos.sql` | E1: repara en el lugar funciones y vistas con mojibake y los catálogos de una lista cerrada. Las demás tablas solo se cuentan: si sale el aviso "revísalos a mano", mándamelo (no detiene nada) | ~12 s |
| 2 | `supabase/migraciones/0021_c03_ajustes.sql` | E7: sucursal LOPEZ MATEOS (D-70), saldo vencido ≥ $100 configurable (D-71), "Clientes con venta" a los mismos días hábiles (D-78) | < 2 s |
| 3 | `supabase/migraciones/0022_c03_edicion_clientes.sql` | E8: edición en el CRM beta (D-73, D-74), cambios por impactar, contactos, conciliación (D-75, D-80). Migra las solicitudes de corrección **pendientes** y retira el flujo viejo | < 3 s |
| 4 | `supabase/migraciones/0023_c03_cuentas_nuevas.sql` | E2: cuenta nueva/recuperable, filtro de parque, F2/F3, crédito al EDN por Abreviacion + interacción (D-62 a D-67). Siembra solo EDSOTO → Edgar Soto | < 2 s |
| 5 | `supabase/migraciones/0024_c03_potencial_parque.sql` | E4: potencial = parque vehicular × 10 ÷ 12 (D-68). Termina recalculando el potencial de todos los clientes (un update de `clientes`; no toca ventas) | ~5 s |
| 6 | `supabase/migraciones/0025_c03_detalle_cuentas.sql` | E3: "cuáles son y por qué" y "Clientes sin EDN asignado" (solo lectura) | < 1 s |

Ninguna recorre `ventas` completo. Cada una es idempotente: si una se corta, vuelve a pegarla completa.

Después de pegar las seis, confirma que no quedó texto dañado en funciones:

```sql
select count(*) as funciones_con_mojibake
from pg_proc p join pg_namespace n on n.oid = p.pronamespace
where n.nspname = 'public' and p.prokind in ('f', 'p') and pg_get_functiondef(p.oid) ~ '(Ã|Â)';
```
**Esperado: 0.**

> **Mientras tanto la página publicada falla en "Solicitar corrección" y en la bandeja de Admin** (el flujo viejo ya no existe). Sigue sin pausa hasta el paso 5.

## Paso 3. Cargas con el script (PowerShell, en la raíz del repositorio)

Los archivos van en `C:\Datos\CRM-beta`, **uno por tipo** (el script se detiene si dos archivos coinciden: incidente del 22 dic). Los anteriores van en `C:\Datos\CRM-respaldo`.

Primero en seco, para ver exactamente qué archivos toma (no se conecta a nada):

```powershell
python scripts/cargar_datos.py --en-seco --carpeta "C:\Datos\CRM-beta" --solo sucursales,regiones,clientes,contactos
python scripts/cargar_datos.py --en-seco --carpeta "C:\Datos\CRM-beta" --solo ventas --mes 2026-12
```

Revisa la lista "Archivos que se toman": debe ser el CRM del 19 dic (45,531 clientes) y `VENTAS_2026_12` (al 21 dic). Luego, en producción (cada comando pide la confirmación escrita `CARGAR PRODUCCION`):

```powershell
# 3a) Catálogos y CRM: sucursales y regiones (agrega LOPEZ MATEOS), clientes (ahora upsert: no borra) y contactos.
python scripts/cargar_datos.py --entorno prod --carpeta "C:\Datos\CRM-beta" --solo sucursales,regiones,clientes,contactos
# 3b) Ventas de diciembre (solo ese mes; no toca los demás).
python scripts/cargar_datos.py --entorno prod --carpeta "C:\Datos\CRM-beta" --solo ventas --mes 2026-12
```

Cada carga termina sola con los pasos finales: conciliación (D-75), zonas de clientes y de ventas mes por mes (ene 2025 a dic 2026, así LOPEZ MATEOS toma zona), potencial e incorporación. La base **no** se recongela (D-62). En dev cada vez tarda ~3 min.

Qué esperar en los pasos finales:
- "Conciliando cambios por impactar en CRM": la primera vez, `impactados 0 · vueltos a aplicar 0 · sustituidos por el CRM 0` (salvo solicitudes migradas que el CRM ya traiga). Si lista algún "SUSTITUIDO (D-80)", es informativo: ganó el archivo.
- "Cuentas base: ya existen, no se tocan".
- En dev: zonas de ventas ~1.5 min (24 meses) y el resto < 1 min.

Si los pasos finales se cortan por tiempo (los datos ya quedaron cargados), termina con esto; es idempotente:

```powershell
python scripts/cargar_datos.py --entorno prod --carpeta "C:\Datos\CRM-beta" --solo recalculos
```

## Paso 4. Verificación (SQL Editor, solo lectura)

```sql
-- a) Objetos nuevos y correspondencias Abreviacion → EDN.
select to_regclass('public.cambios_crm') is not null as cambios_crm,
       to_regclass('public.contactos_beta') is not null as contactos_beta,
       to_regclass('public.edn_abreviacion') is not null as edn_abreviacion,
       (select string_agg(a.abreviacion || ' → ' || p.nombre, ', ') from public.edn_abreviacion a
          join public.perfiles p on p.id = a.perfil_id) as abreviaciones_ligadas,
       (select count(*) from public.clientes) as clientes,
       (select max(fecha) from public.ventas) as ventas_al;

-- b) Piezas de diciembre por fuente: las migraciones NO las mueven (D-45).
select fuente, sum(unidades) as piezas from public.v_ventas_fuente where anio = 2026 and mes = 12
group by 1 union all
select 'TOTAL', sum(unidades) from public.v_ventas_fuente where anio = 2026 and mes = 12 order by 1;

-- c) Las cuentas de diciembre por etiqueta.
select fuente, tipo, case when cuenta then 'cuenta' else 'no cuenta' end as para_la_empresa, count(*)
from public._cuentas_nuevas_mes(2026, 12) group by 1, 2, 3 order by 1, 3, 2;

-- d) Crédito a EDN de las que cuentan.
select coalesce(p.nombre, regexp_replace(n.motivo_edn, ' \(Abreviacion .*\)', ' (Abreviacion sin EDN)')) as credito, count(*)
from public._cuentas_nuevas_mes(2026, 12) n left join public.perfiles p on p.id = n.edn_id
where n.cuenta group by 1 order by 2 desc;

-- e) Por qué no cuentan las que no cuentan.
select regexp_replace(motivo, ' \(\d+\)$', '') as motivo, count(*) from public._cuentas_nuevas_mes(2026, 12)
where not cuenta group by 1 order by 2 desc;

-- f) Potencial con parque vehicular (D-68).
select count(*) filter (where potencial_llantas_mes is not null) as con_potencial,
       count(*) filter (where parque_vehicular > 0) as con_parque from public.clientes;

-- g) Solicitudes viejas migradas.
select estado, count(*) from public.cambios_crm group by 1;
```

### Cifras esperadas (dev, mismos archivos: CRM del 19 dic con 45,531 clientes, ventas al 21 dic)

| Consulta | Esperado |
|---|---|
| a | las tres tablas `true`; `abreviaciones_ligadas` = `EDSOTO → Edgar Soto` si su perfil existe con rol `edn` (en dev no hay EDN reales: vacío); clientes 45,531; ventas_al 2026-12-21 |
| b | F1 **3,385** · F2 **558** · F3 **122** · OTROS **200** · TOTAL **4,265** |
| c | **17 cuentas en F2, 0 en F3**: cuentan 8 nuevas + 3 recuperables = **11**; no cuentan 5 nuevas + 1 recuperable = **6** |
| d | De las 11 que cuentan: **0 con crédito a un EDN**; 8 "Sin EDN asignado (Abreviacion sin EDN)" y 3 "Sin EDN asignado" |
| e | 6 "Parque vehicular de 20 o menos" (todas CUENTAS MEDIANAS O REGIONALES) |
| f | con_potencial = con_parque = **12,974** |
| g | lo que hubiera pendiente en `solicitudes_correccion` (en dev, ninguna) |

Cómo leerlas:
- **c coincide con la validación del 22 dic:** de las 17, 4 tienen su última compra de Llanta Camión en 2025 (recuperables; una de ellas no cuenta por parque) y 2 solo tenían compras en el histórico de 2024 (ahora son nuevas). La MACRO de 500 piezas del 14 dic **cuenta para F2**.
- **d en 0 es lo esperado hoy:** ninguna de las 11 tiene una Abreviacion ligada a un EDN (la única sembrada, EDSOTO, no aparece en diciembre). Por eso **"Desempeño por EDN" y el inicio del EDN mostrarán 0 cuentas** hasta que confirmes las correspondencias (paso 7.1) y el EDN tenga su interacción registrada. Las 11 sí suman a F2 de la empresa.
- Si producción tiene otros archivos, b, c y d pueden cambiar. Lo que **no debe pasar** es que b cambie entre antes y después de pegar las migraciones: si lo hace, detente y avísame.
- Si `ventas_al` es 2026-12-19 (no cargaste el paso 3b), b es F1 3,180 · F2 547 · F3 116 · OTROS 176 · TOTAL 4,019, y c/d cambian.

## Paso 5. Página

Haz merge de `cola/C-03` a `main` y push. No hay librerías nuevas: el Excel de "Cambios por impactar" usa el SheetJS que ya está en `vendor/`.

## Paso 6. Prueba rápida en la página publicada (5 min)

Con tu usuario admin:
1. **Tablero:** las tarjetas F1, F2 y F3 alineadas; F2 dice "Cuentas nuevas 11 / meta" con "8 nuevas · 3 recuperables". Toca el 11: abre la lista con las 11 y su crédito; pestaña "No cuentan" con 6 y su motivo.
2. **Clientes → una ficha:** tarjeta "Datos del CRM" con Editar por sección y la tarjeta Contactos. No aparece "Solicitar corrección".
3. **Admin:** sección "Cambios por impactar en CRM" (vacía o con las solicitudes migradas) y botón "Clientes sin EDN asignado".
4. **Acentos:** el inicio del EDN y la agenda dicen "año", "qué", "bajó" y "·" bien escritos.
5. **Interacción después de las 18:00:** con un usuario EDN, registra una interacción de prueba con siguiente paso "hoy". Debe guardarse sin el error "no puede ser anterior a la interacción". La página nueva manda la fecha local. Si usaste un prospecto real, márcalo como perdido o avísale al EDN.

## Paso 7. Pasos manuales

1. **Abreviacion → EDN (D-67): necesario para que los EDN vean crédito mañana.** Valores del CRM con su número de clientes en `C-03.md` §4. Por cada uno que confirmes:
   ```sql
   insert into public.edn_abreviacion (abreviacion, perfil_id)
   select 'ABREVIACION', id from public.perfiles where correo = '<correo del EDN>' and rol = 'edn'
   on conflict (abreviacion) do update set perfil_id = excluded.perfil_id;
   ```
   El crédito se recalcula solo al abrir el tablero (no hay que recalcular nada). Los clientes que quedan sin EDN están en Clientes → "Clientes sin EDN asignado".
2. **Factor de potencial (D-68).** Con el parque vehicular, la mediana es 2.9 llantas por unidad al año (dev, n = 113; con camiones era 7.0). El factor se queda en 10 mientras no decidas otra cosa. Para verlo en producción: `select public.validar_factor_camion();`
3. **Excepción de diciembre (D-66).** Está en configuración (`credito_edn_interaccion_posterior = '2026-12'`): en diciembre también vale una interacción registrada después de la venta. En enero no hay que hacer nada.
4. **Saldo vencido mínimo (D-71):** `saldo_vencido_minimo = 100` en configuración; si lo cambias, las marcas se actualizan solas.
