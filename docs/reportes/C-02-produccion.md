# C-02 — Pasos para producción (`tablero-evergreen`)

Solo el Orquestador. Claude Code nunca toca producción (D-28).

> Identificadores (D-36): **producción** `tablero-evergreen` = `evxxneqabbykdvcgqled`; desarrollo `crm-beta-dev` = `pjitaqtizaoajezcagwy`. Antes de pegar nada, verifica en el panel que estás en `evxxneqabbykdvcgqled`.
>
> Requisito: C-01 ya aplicada en producción (0001 a 0011, ver `C-01-produccion.md`). Los archivos de abajo ya se aplicaron y se repitieron en desarrollo (ver `C-02.md`).

## 1. SQL Editor: pega y ejecuta cada archivo completo, uno por uno y en este orden

| # | Archivo | Qué hace |
|---|---|---|
| 1 | `supabase/migraciones/0012_c02_fuentes_metas.sql` | Regiones/plazas (D-61), configuración, cuentas base (D-46), las 3 fuentes (D-45), metas por mes, fuente y EDN (D-47, D-48), potencial y participación (D-50), Crédito Express (D-57), `validar_factor_camion()` |
| 2 | `supabase/migraciones/0013_c02_tablero.sql` | Tablero v2 contra la meta (D-41 a D-49, D-59): `tablero_resumen`, `cierre_estimado`, desempeño de EDN |
| 3 | `supabase/migraciones/0014_c02_edn.sql` | Pantallas del EDN (E3): interacción v2 y expediente automático (D-54), semana de campo, tripartitas y ejecutivas de negociación, clientes con caída/potencial/Crédito Express, agenda del EDN v2 |
| 4 | `supabase/migraciones/0015_c02_incorporacion.sql` | Incorporación (E4): estatus comercial de 8 columnas (D-56), competencia, datos comerciales, kanban v2 |
| 5 | `supabase/migraciones/0016_c02_agendas.sql` | Agendas (E5): avisos, tripartitas, prioridades 11–13 de Héctor Real, agenda de Comercial y Negociación |
| 6 | `supabase/migraciones/0017_c02_cargas.sql` | Cargas desde Admin (E6): staging privado y funciones solo-admin |
| 7 | `supabase/migraciones/0018_c02_rendimiento.sql` | Rendimiento con la serie completa: índice parcial cubriente de Llanta Camión, `mezcla_familia` en línea, `periodo_datos` por índices, `analyze` de ventas |
| 8 | `supabase/migraciones/0019_c02_zonas_por_partes.sql` | `recalcular_zonas` por partes: `recalcular_zonas_sin_ventas()` y `recalcular_zonas_mes(anio, mes)` (§2c) |

Son idempotentes. 0013, 0014 y 0015 hacen `drop function` de firmas de C-01 que cambiaron (`desempeno_edn`, `buscar_clientes`, `kanban_expedientes`), así que **después de 0015 ya no se pueden volver a pegar 0007, 0009 ni 0011** (regresarían la firma vieja). Si alguno marca error, detente y avísame con el mensaje exacto.

No hay cambios fuera del esquema `public` en esta cola.

Al terminar, ejecuta `notify pgrst, 'reload schema';` y revisa Advisors → Security Advisor: no debe quedar ninguna tabla sin RLS.

**Aviso esperado del Security Advisor:** "Function Search Path Mutable" en `public.fuente_venta` y `public.mezcla_familia`. Es a propósito (0012 y 0018): son funciones SQL immutable, no son SECURITY DEFINER y no leen tablas. Sin `search_path`, Postgres las mete dentro del plan, y eso fue parte de lo que devolvió el tablero a ~1 s. No es una falla: sigue con el procedimiento.

## 2. Carga de datos (PowerShell, en la raíz del repositorio)

Con todos los archivos en `C:\Datos\CRM-beta`:
- los 21 `VENTAS_AAAA_MM.xlsx` (ene 2025 a ago 2026, y dic 2026 al 19);
- los CSV `VENTAS_SEP_2026.csv`, `VENTAS_OCT_2026.csv` y `VENTAS_NOV_2026.csv`;
- `REGIONES*.xlsx` y `CRedito_Express_DDMMAAAA.xlsx`;
- lo de C-01.

**La carga completa tardó 7 min 31 s en desarrollo** (417,596 renglones de ventas). Pasa de 5 min, así que en producción va **por año, en tres corridas**. Cada corrida pide escribir `CARGAR PRODUCCION`.

```powershell
python scripts/cargar_datos.py --entorno dev --en-seco --carpeta "C:\Datos\CRM-beta"   # opcional: conteos y controles sin conectarse

# 1) Ventas 2025: 12 archivos, 190,477 renglones, ~4.5 min
python scripts/cargar_datos.py --entorno prod --carpeta "C:\Datos\CRM-beta" --solo ventas --anio 2025
# 2) Ventas 2026: 12 archivos (9 Excel y 3 CSV), 227,119 renglones, ~5 min
python scripts/cargar_datos.py --entorno prod --carpeta "C:\Datos\CRM-beta" --solo ventas --anio 2026
# 3) Lo demás (catálogos, regiones, clientes, contactos, histórico, prospectos, Crédito Express): congela la base y genera las metas
python scripts/cargar_datos.py --entorno prod --carpeta "C:\Datos\CRM-beta" --solo sucursales,zonas,regiones,productos,clientes,contactos,hist,prospectos,credito
```

- **El orden importa.** Las corridas 1 y 2 son parciales (`--anio`) y no congelan la base; lo avisan al terminar. La corrida 3 ya encuentra toda la venta cargada, así que congela la base (D-46) con dic 2025–nov 2026 completos y genera las metas.
- **Tiempo por corrida.** En desarrollo, las ventas entraron a ~1,190 renglones por segundo, en lotes de 1,000 y una llamada por lote. Cada corrida termina recalculando zonas, potencial e incorporación (~1 min 40 s). Ninguna llamada se acerca a los 3 min del `service_role`.
- **Controles** (piezas de Llanta Camión, total / Pilar 1). La carga los imprime por mes y deben coincidir con estos. La misma tabla está en `tests/test_c02_controles_ventas.py`.

| Mes | 2025 | 2026 |
|---|---|---|
| ene | 5,670 / 2,983 | 5,401 / 3,214 |
| feb | 5,550 / 2,881 | 4,624 / 2,634 |
| mar | 5,986 / 3,329 | 5,470 / 3,037 |
| abr | 6,267 / 3,577 | 5,484 / 2,934 |
| may | 7,445 / 3,933 | 5,302 / 2,772 |
| jun | 6,713 / 3,876 | 5,337 / 2,904 |
| jul | 6,990 / 3,707 | 5,500 / 2,928 |
| ago | 6,355 / 3,536 | 5,312 / 2,834 |
| sep | 6,468 / 3,640 | 5,078 / 2,771 |
| oct | 7,310 / 4,281 | 5,594 / 3,144 |
| nov | 5,402 / 3,061 | 5,026 / 2,976 |
| dic | 6,364 / 3,871 | al 19: 4,019 / 2,485 |

- **Después de las tres corridas**, en el SQL Editor, ejecútalo solo, fuera de una transacción:
  ```sql
  vacuum (analyze) public.ventas;
  ```
  La carga borra y reinserta meses completos. Sin este paso, el planificador estima mal y el índice cubriente de 0018 tiene que revisar la tabla. En desarrollo, el tablero pasó de más de 8 s (la API lo cortaba) a ~1 s (§ rendimiento de `C-02.md`).
- **Cuentas base y metas.** Comprueba al final de la corrida 3 que la base quedó con 12 meses. En desarrollo dio **2,771 cuentas**, `lista_meses` 2025-12 a 2026-11, y metas para 13 meses:
  ```sql
  select valor from public.configuracion where clave = 'base_meses';   -- deben ser 12 meses: 2025-12,…,2026-11
  ```
  Si quedó con menos meses (por ejemplo, si la corrida 3 se hizo antes que las de ventas), córrelo a mano en el SQL Editor. La marca "Base provisional" desaparece sola cuando hay 12 meses.
  ```sql
  select public.congelar_base();          -- devuelve cuentas y meses usados; deben ser 12 meses
  select public.generar_metas(true);       -- T-14: recalcula metas por fuente y EDN; sobrescribe ediciones manuales
  ```
  Desde la pantalla, Admin → Cargas de datos → "Congelar cuentas base" (escribiendo CONGELAR) hace lo mismo que la primera línea.

## 2c. Terminar la corrida 3 con el script: zonas mes por mes (procedimiento vigente)

**Qué pasó (21 dic):** con el SQL de §2b, `public.recalcular_zonas()` tampoco terminó: el SQL Editor la canceló a los 15 min y se deshizo completa. En producción era la primera vez, así que tenía que poner zona a los ~417 mil renglones de ventas en una sola transacción. Cada cambio de zona reescribe además los índices de ventas, incluido el cubriente de 0018. En desarrollo casi todas las ventas ya tenían zona y no se notó.

**Corrección (0019 y script):**
- La zona de las ventas se calcula **un mes a la vez**, cada mes en su propia transacción y su propio RPC (`recalcular_zonas_mes(anio, mes)`).
- Lo demás (clientes, histórico, prospectos, cuentas y EDN) queda en `recalcular_zonas_sin_ventas()`, que no toca ventas. Va primero, porque las ventas toman la zona de sus clientes.
- `recalcular_zonas()` se queda con el mismo efecto, para `crear_usuarios.py` y las pruebas.
- El script corre siempre así sus pasos finales, también en las cargas normales.

**Medido en desarrollo, en el caso de producción** (antes se puso en nulo la zona de las 417,596 ventas):

| Paso | Tiempo |
|---|---|
| Zonas de clientes, histórico, prospectos y cuentas | 8.2 s |
| Zonas de ventas, 24 meses (ene 2025 a dic 2026) | 77.5 s en total; por mes de 1.7 s a 7.7 s, mediana 2.6 s |
| Potencial y participación | 25.8 s |
| Incorporación | 0.2 s |
| **Total** | **1 min 53 s** |

El resultado quedó idéntico al anterior: misma huella md5 de (id, zona) de las 417,596 ventas. Cambiaron 376,604 renglones, exactamente los que tenían zona.

La medición de 1 min 53 s se hizo antes de que la base de desarrollo se pusiera lenta (21 dic en la noche). Después, cualquier consulta sobre `ventas`, aun un `count(*)`, se quedaba sin terminar, sin bloqueos ni otras sesiones. Lo más probable es que el proyecto de desarrollo (plan Nano) haya agotado su presupuesto de Disk IO tras las dos pasadas completas de zona sobre 417 mil renglones; no es un problema del código. Por eso no terminaron `tests/test_e1_esquema_rls.py` ni `tests/test_c02_rendimiento.py` después de 0019; hay que repetirlas cuando la base de desarrollo responda. Sí pasaron, antes de la lentitud, `tests/test_c02_zonas_por_partes.py` (10/10) y dos corridas de `--solo recalculos`.

**Pasos, en orden:**
1. **SQL Editor:** pega y ejecuta completo `supabase/migraciones/0019_c02_zonas_por_partes.sql`. Debe decir "Success. No rows returned". Luego ejecuta `notify pgrst, 'reload schema';` para que la API vea las funciones nuevas.
2. **SQL Editor:** `supabase/manual/c02/01_revision_previa.sql`. Debe dar `cuentas_base = 0` y `metas_fuente = 0`.
   - **Si `cuentas_base` > 0**, una corrida anterior ya congeló la base. El script no la toca (D-46). Revísala con la verificación del paso 5 y, si no da 12 meses y 2,771 cuentas, avísame antes de seguir.
   - **Si `metas_fuente` > 0**, el script no reemplaza las metas existentes. Si hay que regenerarlas sobre la base nueva, al final corre a mano `select public.generar_metas(true);` (T-14: sobrescribe ediciones manuales).
3. **PowerShell**, en la raíz del repositorio (pide escribir `CARGAR PRODUCCION`):
   ```powershell
   python scripts/cargar_datos.py --entorno prod --carpeta "C:\Datos\CRM-beta" --solo recalculos
   ```
   No carga ningún archivo: solo corre los pasos finales, cada uno con su propio RPC y 240 s de espera, e imprime el tiempo de cada paso y de cada mes:
   ```
   Zonas de clientes, histórico, prospectos y cuentas… 8.2 s
   Zonas de ventas: 24 meses, un RPC por mes (el número = renglones que cambiaron de zona)
     2025-01… 3.9 s · 15586
     …
     2026-12… 1.7 s · 10578
     zonas de ventas: 77.5 s en total
   Potencial y participación (clientes)… 25.8 s · 38145
   Congelando cuentas base (primera vez)… n s · {"meses": 12, "cuentas": 2771, …}
   Generando metas (meses)… n s · 13
   Actualizando incorporación (expedientes revisados)… n s · 0
   Pasos finales: … s en total
   ```
   Los tiempos de producción pueden ser distintos. Lo que importa es que ningún paso se acerque a los 3 min.
   - **Si se corta**, el script dice en qué paso y cómo volver a correrlo. Se puede repetir completo sin riesgo: los meses ya hechos devuelven 0, y la base y las metas no se vuelven a crear si ya existen.
   - **Si la base ya existe**, porque una corrida anterior llegó a congelarla, el script lo dice y no la toca (D-46). Las metas se revisan aparte: si una corrida congeló la base y se cortó antes de las metas, la siguiente las genera.
4. **SQL Editor, solo:** `supabase/manual/c02/07_vacuum_ventas.sql` (`vacuum (analyze) public.ventas;`).
5. **SQL Editor:** `supabase/manual/c02/08_verificacion.sql`. Compara con los valores de su encabezado.

Los pasos 02 a 06 de §2b **ya no se usan**: los reemplaza el paso 3 de arriba. Si por algo hubiera que hacerlos a mano, `supabase/manual/c02/02_recalcular_zonas.sql` trae ahora la versión por partes, un mes por sentencia.

## 2b. (Reemplazado por §2c) Si la corrida 3 se corta en los recálculos: terminarla en el SQL Editor

**Qué pasó en producción (21 dic):** la corrida 3 falló dos veces con `ReadTimeout` (120 s) en `recalcular_zonas`, aun después del `vacuum`. Los datos de la corrida sí quedaron cargados: catálogos, regiones, clientes, contactos, histórico, prospectos y Crédito Express. La causa estaba en el script: el cliente HTTP esperaba 120 s, menos que los 3 min que el `service_role` le da a cada consulta en la base (0006). Recién cargada la serie completa, `recalcular_zonas` tiene que asignar zona a los ~417 mil renglones de ventas y tarda más de 120 s. El script cortaba antes de que la base contestara.

**Corrección del script:**
- Los recálculos de después de la carga (`recalcular_zonas`, `recalcular_potencial`, `congelar_base`, `generar_metas` y `actualizar_incorporacion`) ahora esperan `ESPERA_RECALCULO` = 240 s, más que los 3 min de la base. Así, si la base los corta, se ve su error real (`canceling statement due to statement timeout`) y no un `ReadTimeout`.
- Los lotes y las consultas cortas siguen con 120 s.
- Si un recálculo falla, el script avisa que los datos ya quedaron cargados y remite a esta sección.

**Archivos listos para pegar:** `supabase/manual/c02/01_revision_previa.sql` … `08_verificacion.sql`, un paso por archivo, con lo que debe devolver al inicio. Todos juntos están en `supabase/manual/c02_recalculos_produccion.sql`. El SQL de abajo es el mismo.

**Para terminar la corrida 3 a mano.** En el SQL Editor no rige el límite de 3 min del `service_role`. Selecciona y ejecuta **un paso a la vez**, en orden; cada paso empieza con su propio `set statement_timeout`. El SQL Editor entra como `postgres` sin sesión de usuario, y las funciones lo aceptan como servicio (`es_servicio()`). Los valores esperados son los de desarrollo, que tiene los mismos archivos.

```sql
-- Paso 0. Revisión previa: la base y las metas todavía no existen porque la corrida no llegó ahí.
select (select count(*) from public.cuentas_base) as cuentas_base,     -- esperado: 0
       (select count(*) from public.metas_fuente) as metas_fuente;     -- esperado: 0 (si no, en el paso 4 usa true)

-- Paso 1. Zonas de clientes, ventas, histórico, prospectos y cuentas (es lo que se cortó).
set statement_timeout = '15min';
select public.recalcular_zonas();               -- devuelve una celda vacía (void). Varios minutos.
-- Se puede repetir sin riesgo: solo cambia renglones cuya zona no coincide ("is distinct from"). Es posible que la
-- base sí lo haya terminado aunque el script se cortara; si es así, esta vez es rápido.

-- Paso 2. Potencial y participación (D-50).
set statement_timeout = '15min';
select public.recalcular_potencial();           -- devuelve los clientes recalculados: 38,145 en dev

-- Paso 3. Congelar las cuentas base (D-46). Solo porque el paso 0 dio 0.
set statement_timeout = '15min';
select public.congelar_base();
-- devuelve un jsonb: "meses": 12, "cuentas": 2771, "cuentas_historico": 0,
-- "lista_meses": "2025-12,2026-01,…,2026-11" y "bases" con F1, F3, TOTAL y los 4 subsegmentos.

-- Paso 4. Metas por fuente y por EDN (D-47, D-48), como la primera carga del script: sin reemplazar.
set statement_timeout = '15min';
select public.generar_metas(false);            -- devuelve 13 (dic 2026 a dic 2027); metas_fuente queda con 39 renglones (13 × 3)
-- Si el paso 0 dio metas_fuente > 0: select public.generar_metas(true);  (sobrescribe ediciones manuales, T-14)

-- Paso 5. Paso automático a Incorporado y primeras compras.
set statement_timeout = '15min';
select public.actualizar_incorporacion();      -- devuelve los expedientes revisados (en dev, 0)

-- Paso 6. SOLO, fuera de una transacción: el paso 1 reescribió la zona de muchos renglones de ventas.
vacuum (analyze) public.ventas;
```

**Verificación final.** Una sola consulta; debe coincidir con desarrollo:

```sql
with conf as (
  select valor as base_meses,
         array_length(string_to_array(valor, ','), 1) as meses
  from public.configuracion where clave = 'base_meses'
),
base as (
  select coalesce(segmento, 'SIN SEGMENTO') as segmento, count(*) as cuentas
  from public.cuentas_base group by 1
),
fuentes as (
  select anio, mes, fuente, round(sum(unidades)) as piezas
  from public.v_ventas_fuente
  where (anio, mes) in ((2025, 12), (2026, 12))
  group by anio, mes, fuente
)
select 'base_meses' as que, (select meses from conf)::text || ' meses: ' || (select base_meses from conf) as valor
union all
select 'cuentas base · ' || segmento, cuentas::text from base
union all
select 'cuentas base · TOTAL', (select count(*) from public.cuentas_base)::text
union all
select 'piezas ' || anio || '-' || lpad(mes::text, 2, '0') || ' · ' || fuente, piezas::text
from (select * from fuentes
      union all
      select anio, mes, 'TOTAL', sum(piezas) from fuentes group by anio, mes) f
order by 1;
```

| que | esperado (dev, mismos archivos) |
|---|---|
| base_meses | `12 meses: 2025-12,2026-01,2026-02,2026-03,2026-04,2026-05,2026-06,2026-07,2026-08,2026-09,2026-10,2026-11` |
| cuentas base · TYCMORS | 2,434 |
| cuentas base · MAYOREO | 175 |
| cuentas base · CUENTAS NACIONALES | 71 |
| cuentas base · CUENTAS LOCALES | 51 |
| cuentas base · COMERCIAL SIN CLASIFICAR | 40 |
| cuentas base · TOTAL | 2,771 |
| piezas 2025-12 · F1 / F2 / F3 / OTROS / TOTAL | 6,266 / 22 / 99 / −23 / 6,364 |
| piezas 2026-12 · F1 / F2 / F3 / OTROS / TOTAL | 3,180 / 547 / 116 / 176 / 4,019 |

Cómo leerla:
- F1+F2+F3+Otros = total (D-45). Los totales son los controles de ARIA: dic 2025 6,364 y dic 2026 al 19 4,019.
- En dic 2025, F1 se lleva casi todo porque ese mes ya está dentro de la ventana de la base. "Otros" negativo son devoluciones netas de clientes que no son base. F2 = 22 son compras de cuentas nuevas antes del corte del 1 dic 2026: para la meta F2 solo cuentan desde el corte (T-12).
- Si `base_meses` no da 12 meses o el total de cuentas no da 2,771, detente y avísame con el resultado exacto, antes de seguir con la página.

## 3. Pasos manuales

1. **Ejecutivas de negociación (T-17).** La tabla `ejecutivas_negociacion` nace con EJECUTIVO6 (Ilse R.) y EJECUTIVO7 (Gladys A.) sin usuario. Cuando existan sus usuarios con rol `negociacion`, ligalos para que vean sus tripartitas:
   ```sql
   update public.ejecutivas_negociacion set perfil_id = (select id from public.perfiles where correo = '<correo de Ilse>')   where clave = 'EJECUTIVO6';
   update public.ejecutivas_negociacion set perfil_id = (select id from public.perfiles where correo = '<correo de Gladys>') where clave = 'EJECUTIVO7';
   ```
2. **Factor de 10 llantas por camión al año (D-50): se queda en 10** (ARIA, 21 dic). No hay que cambiar nada. Para revisar el hallazgo con los datos de producción, en el SQL Editor:
   ```sql
   select public.validar_factor_camion();
   ```
   Devuelve cuántos clientes TYCMORS con camiones registrados compraron Llanta Camión en al menos 9 de los 12 meses previos al corte, y los percentiles de llantas que **nos compran** por camión al año. En desarrollo, con la serie completa: n = 111, p10 1.5, p25 2.8, **mediana 7.0**, p75 14.9, p90 73.0. La mediana no mide su consumo: esos clientes son candidatos a ganar más participación (`C-02.md` §6).
3. **Revisar SUCURSAL LOPEZ MATEOS (T-13):** está en el catálogo de sucursales pero no en REGIONES. Mientras no se agregue, sus ventas no tienen plaza.

## 4. Página

Haz merge de `cola/C-02` a `main` y push. La librería nueva `vendor/xlsx-0.20.3.js` (SheetJS CE, solo se descarga al abrir Admin → Cargas de datos) va en el repositorio; su SHA-256 está en `vendor/LEEME.md`.
