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
