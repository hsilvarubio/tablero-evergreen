-- C-02 · Terminar en el SQL Editor de producción la corrida 3 de la carga (recálculos de después de la carga).
-- Lo corre SOLO el Orquestador. Contexto: docs/reportes/C-02-produccion.md §2c (vigente) y §2b.
-- VIGENTE (21 dic): pega 0019, corre 01, luego `cargar_datos.py --solo recalculos` (reemplaza 02 a 06), y 07 y 08.
-- Uso: selecciona y ejecuta UN paso a la vez, en orden; cada uno dice al inicio lo que debe devolver.
-- Los mismos pasos, uno por archivo: supabase/manual/c02/01_… a 08_….
-- El SQL Editor entra como postgres sin sesión de usuario; las funciones lo aceptan como servicio (es_servicio()).


-- ====================================================================================================
-- 01_revision_previa.sql
-- C-02 · Paso 1 de 8 · Revisión previa (solo lectura)
-- DEBE DEVOLVER: un renglón con cuentas_base = 0 y metas_fuente = 0.
--   La corrida 3 se cortó antes de congelar la base y generar las metas.
--   Si cuentas_base > 0: NO corras el paso 4 (la base ya existe; recongelar es decisión del admin, D-46).
--   Si metas_fuente > 0: en el paso 5 usa generar_metas(true) en lugar de false.

select (select count(*) from public.cuentas_base) as cuentas_base,
       (select count(*) from public.metas_fuente) as metas_fuente;


-- ====================================================================================================
-- 02_recalcular_zonas.sql
-- C-02 · Paso 2 de 8 · Zonas POR PARTES (0019). Requiere haber pegado 0019_c02_zonas_por_partes.sql.
-- PREFERIDO: no uses este archivo; corre `python scripts/cargar_datos.py --entorno prod --carpeta … --solo recalculos`
--   (C-02-produccion.md §2c), que hace estos mismos pasos y después los 3 a 6.
-- Si hay que hacerlo a mano: selecciona y ejecuta UNA sentencia a la vez, en orden (cada una es su propia transacción).
-- DEBE DEVOLVER:
--   recalcular_zonas_sin_ventas(): una celda vacía (void), ~10 s.
--   recalcular_zonas_mes(a, m): renglones que cambiaron de zona en ese mes (10 mil a 32 mil la primera vez; 0 si ya
--   estaba). Cada una tarda segundos (en dev, de 1.7 s a 7.7 s con todas las zonas vacías).
-- NO uses `select public.recalcular_zonas();` de una sola vez: en producción no terminó en 15 min.

-- Antes: confirma que los meses de ventas son ene 2025 a dic 2026 (24 renglones). Si sale otro mes, agrégalo abajo.
select anio, mes, count(*) from public.ventas group by 1, 2 order by 1, 2;

select public.recalcular_zonas_sin_ventas();

select public.recalcular_zonas_mes(2025, 1);
select public.recalcular_zonas_mes(2025, 2);
select public.recalcular_zonas_mes(2025, 3);
select public.recalcular_zonas_mes(2025, 4);
select public.recalcular_zonas_mes(2025, 5);
select public.recalcular_zonas_mes(2025, 6);
select public.recalcular_zonas_mes(2025, 7);
select public.recalcular_zonas_mes(2025, 8);
select public.recalcular_zonas_mes(2025, 9);
select public.recalcular_zonas_mes(2025, 10);
select public.recalcular_zonas_mes(2025, 11);
select public.recalcular_zonas_mes(2025, 12);
select public.recalcular_zonas_mes(2026, 1);
select public.recalcular_zonas_mes(2026, 2);
select public.recalcular_zonas_mes(2026, 3);
select public.recalcular_zonas_mes(2026, 4);
select public.recalcular_zonas_mes(2026, 5);
select public.recalcular_zonas_mes(2026, 6);
select public.recalcular_zonas_mes(2026, 7);
select public.recalcular_zonas_mes(2026, 8);
select public.recalcular_zonas_mes(2026, 9);
select public.recalcular_zonas_mes(2026, 10);
select public.recalcular_zonas_mes(2026, 11);
select public.recalcular_zonas_mes(2026, 12);


-- ====================================================================================================
-- 03_recalcular_potencial.sql
-- C-02 · Paso 3 de 8 · Potencial y participación (D-50)
-- DEBE DEVOLVER: un número entero, los clientes recalculados (38,145 en desarrollo con los mismos archivos).

set statement_timeout = '15min';
select public.recalcular_potencial();


-- ====================================================================================================
-- 04_congelar_base.sql
-- C-02 · Paso 4 de 8 · Congelar las cuentas base (D-46). SOLO si el paso 1 dio cuentas_base = 0.
-- DEBE DEVOLVER: un jsonb con
--   "meses": 12, "cuentas": 2771, "cuentas_historico": 0,
--   "lista_meses": "2025-12,2026-01,2026-02,2026-03,2026-04,2026-05,2026-06,2026-07,2026-08,2026-09,2026-10,2026-11",
--   "bases": con las claves F1, F3, TOTAL y SUB:CUENTAS MEDIANAS O REGIONALES, SUB:GRANDES TRANSPORTISTAS,
--            SUB:MACRO TRANSPORTISTAS, SUB:MEDIANOS TRANSPORTISTAS.
--   Si "meses" no es 12 o "cuentas" no es 2771, detente y avisa con el resultado exacto.

set statement_timeout = '15min';
select public.congelar_base();


-- ====================================================================================================
-- 05_generar_metas.sql
-- C-02 · Paso 5 de 8 · Metas por fuente, por EDN y por subsegmento (D-47, D-48)
-- DEBE DEVOLVER: 13 (meses de dic 2026 a dic 2027). metas_fuente queda con 39 renglones (13 meses x 3 fuentes).
--   Con false no sobrescribe metas existentes, igual que la primera carga del script.
--   Si el paso 1 dio metas_fuente > 0, cambia false por true (sobrescribe ediciones manuales, T-14).

set statement_timeout = '15min';
select public.generar_metas(false);


-- ====================================================================================================
-- 06_actualizar_incorporacion.sql
-- C-02 · Paso 6 de 8 · Paso automático a Incorporado y primeras compras
-- DEBE DEVOLVER: un número entero, los expedientes revisados (0 en desarrollo).

set statement_timeout = '15min';
select public.actualizar_incorporacion();


-- ====================================================================================================
-- 07_vacuum_ventas.sql
-- C-02 · Paso 7 de 8 · Mantenimiento de ventas. EJECÚTALO SOLO, fuera de una transacción.
-- DEBE DEVOLVER: "Success. No rows returned".
--   El paso 2 reescribió la zona de muchos renglones de ventas. Sin esto el planificador estima mal y el índice
--   cubriente de 0018 tiene que revisar la tabla (el tablero vuelve a tardar).

vacuum (analyze) public.ventas;


-- ====================================================================================================
-- 08_verificacion.sql
-- C-02 · Paso 8 de 8 · Verificación final (solo lectura)
-- DEBE DEVOLVER (valores de desarrollo, mismos archivos; columnas que | valor):
--   base_meses                               12 meses: 2025-12,2026-01,…,2026-11
--   cuentas base · COMERCIAL SIN CLASIFICAR  40
--   cuentas base · CUENTAS LOCALES           51
--   cuentas base · CUENTAS NACIONALES        71
--   cuentas base · MAYOREO                   175
--   cuentas base · TOTAL                     2771
--   cuentas base · TYCMORS                   2434
--   piezas 2025-12 · F1 / F2 / F3 / OTROS / TOTAL   6266 / 22 / 99 / -23 / 6364
--   piezas 2026-12 · F1 / F2 / F3 / OTROS / TOTAL   3180 / 547 / 116 / 176 / 4019   (diciembre al 19)
--   F1+F2+F3+Otros = TOTAL (D-45); los totales son los controles de ARIA. "Otros" negativo en dic 2025 son
--   devoluciones netas de clientes que no son base. Si base_meses no da 12 meses o el total de cuentas no da
--   2771, detente y avisa con el resultado exacto.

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
