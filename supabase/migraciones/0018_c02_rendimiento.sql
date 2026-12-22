-- 0018 · C-02: rendimiento con la serie completa de ventas (2025–2026, ~417 mil renglones en dev).
-- Con la serie completa, tablero_resumen pasó de 8 s (límite de la API) y la agenda de Héctor Real se acercó.
-- Medido con tests/test_c02_rendimiento.py. Idempotente.

-- 1) Casi todo lo del Pilar 1 lee solo Llanta Camión (~8% de los renglones) por mes. Índice parcial CUBRIENTE:
--    trae todas las columnas que usa el tablero, así que tablero_resumen lo resuelve sin leer la tabla. Los renglones
--    de Llanta Camión están dispersos entre los de taller y AyC, y leerlos de la tabla en frío tardaba segundos.
--    Con utilidad_bruta: el índice no se expone a nadie; solo lo usan las funciones (D-25 sigue en la tabla).
drop index if exists public.ventas_lc_anio_mes_idx;  -- lo creó una versión previa de esta migración en dev; en producción no existe
create index if not exists ventas_lc_cubre_idx on public.ventas (anio, mes)
  include (id, fecha, idcliente, segmento, subsegmento, sucursal, zona, familia, unidades, venta, utilidad_bruta)
  where linea_negocio = 'LlantaCamion';
create index if not exists ventas_lc_cliente_fecha_idx on public.ventas (idcliente, fecha) where linea_negocio = 'LlantaCamion';

-- 2) mezcla_familia se evalúa por renglón en v_ventas_fuente. Con `set search_path` Postgres no la puede
--    "inlinear" y la llama como función aparte cada vez. No lee tablas ni es SECURITY DEFINER, así que no
--    necesita search_path fijo; sin él queda como una expresión dentro del plan.
create or replace function public.mezcla_familia(p_familia text)
returns text
language sql immutable parallel safe
as $$
  select case when upper(coalesce(p_familia, '')) like '%HANKOOK%' then 'HANKOOK'
              when upper(coalesce(p_familia, '')) like '%GOODYEAR%' then 'GOODYEAR'
              else 'ECONOMICA' end
$$;
alter function public.mezcla_familia(text) reset search_path;
revoke execute on function public.mezcla_familia(text) from public, anon;
grant execute on function public.mezcla_familia(text) to authenticated, service_role;

-- 3) Estadísticas al día: la carga borra y vuelve a insertar meses completos y el planificador estimaba el doble
--    de renglones. Después, el autoanalyze de Supabase lo mantiene.
analyze public.ventas;
-- Nota para producción: después de la carga completa conviene `vacuum (analyze) public.ventas;` (fuera de una
-- transacción) para que el índice cubriente no tenga que revisar la tabla (mapa de visibilidad).

-- 4) periodo_datos (lo llaman el tablero y las pantallas al abrir) sacaba la lista de meses con un
--    `distinct anio, mes` sobre toda la tabla: en frío pasaba de los 8 s. Ahora usa solo índices: fecha mínima y
--    máxima (ventas_fecha_idx) y una consulta por mes (ventas_anio_mes_idx). Misma respuesta que en 0011.
create or replace function public.periodo_datos()
returns jsonb
language sql stable security definer
set search_path = public, pg_temp
as $$
  with lim as (select min(fecha) as desde, max(fecha) as hasta from public.ventas)
  select case when public.rol_actual() is null then null else
    jsonb_build_object('datos_al', lim.hasta, 'anio', extract(year from lim.hasta)::int,
                       'mes', extract(month from lim.hasta)::int,
                       'meses', (select coalesce(jsonb_agg(jsonb_build_object('anio', extract(year from m)::int, 'mes', extract(month from m)::int)
                                                  order by m desc), '[]')
                                 from generate_series(date_trunc('month', lim.desde), date_trunc('month', lim.hasta), interval '1 month') m
                                 where exists (select 1 from public.ventas v
                                               where v.anio = extract(year from m)::int and v.mes = extract(month from m)::int))) end
  from lim
$$;
revoke execute on function public.periodo_datos() from public, anon;
grant execute on function public.periodo_datos() to authenticated;
