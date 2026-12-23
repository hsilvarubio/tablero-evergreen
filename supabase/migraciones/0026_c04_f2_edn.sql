-- C04-E1 · F2 solo con cuentas que vienen de un EDN (D-81, D-82, D-83). Idempotente. Pegar en el SQL Editor como UTF-8.
-- Desde f2_solo_edn_desde (2026-12) los renglones F2 de D-45 de un cliente sin crédito a un EDN (D-66) pasan a OTROS.
-- Meses anteriores, F1, F3 y el total no cambian. No escribe en ventas: el crédito se calcula en vivo, mes por mes.

do $$
begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

-- Las Abreviaciones inactivas no acreditan a nadie (0023 había ligado EDSOTO). Solo la primera vez que se aplica (aún
-- no existe la clave de configuración de abajo): si después el admin vuelve a ligar una, reaplicar no la borra.
delete from public.edn_abreviacion where abreviacion in ('EDSOTO', 'MVAZQUEZ', 'AARREDONDO', 'JFERNANDEZ', 'FROJAS')
  and not exists (select 1 from public.configuracion where clave = 'f2_solo_edn_desde');

-- ---------------------------------------------------------------- configuración
insert into public.configuracion (clave, valor, descripcion) values
  ('f2_solo_edn_desde', '2026-12', 'Mes (AAAA-MM) desde el que F2 solo cuenta cuentas con crédito a un EDN (D-82). No antes de fecha_corte_base'),
  ('abreviaciones_inactivas', 'EDSOTO,MVAZQUEZ,AARREDONDO,JFERNANDEZ,FROJAS', 'Abreviaciones de EDN inactivos, separadas por coma: sus clientes no le cuentan a nadie hasta reasignarlos (D-81). Solo es la etiqueta: el crédito lo da la liga Abreviacion → EDN')
on conflict (clave) do nothing;

-- ---------------------------------------------------------------- Abreviacion → EDN (D-81)
-- Liga solo si hay un único EDN con ese nombre; lo que ya se ligó a mano no se toca.
insert into public.edn_abreviacion (abreviacion, perfil_id)
select x.abreviacion, min(p.id::text)::uuid
from (values ('ESOTO', 'edgar soto'), ('DESARROLLONEG', 'ramiro miranda'), ('DESARROLLONEG2', 'angel theriot'),
             ('DESARROLLONEG3', 'omar grimaldo'), ('REGCOMCH', 'saul ibañez')) x (abreviacion, nombre)
join public.perfiles p on public.normalizar(p.nombre) = public.normalizar(x.nombre) and p.rol = 'edn'
group by x.abreviacion having count(*) = 1
on conflict (abreviacion) do nothing;

-- ---------------------------------------------------------------- reglas auxiliares
-- Mes desde el que aplica D-82. Si la configuración falta o está mal escrita, diciembre 2026.
create or replace function public._f2_edn_desde()
returns date
language sql stable security definer
set search_path = public, pg_temp
as $$
  select coalesce((select to_date(trim(c.valor) || '-01', 'YYYY-MM-DD') from public.configuracion c
                   where c.clave = 'f2_solo_edn_desde' and trim(c.valor) ~ '^\d{4}-(0[1-9]|1[0-2])$'), date '2026-12-01')
$$;
revoke execute on function public._f2_edn_desde() from public, anon, authenticated;
grant execute on function public._f2_edn_desde() to service_role;

-- Cuenta nueva/recuperable de F2 que cumple D-63/D-64 pero no le cuenta a un EDN: sus piezas van a OTROS (D-82).
create or replace function public._nueva_sin_edn(p_fuente text, p_cuenta boolean, p_edn uuid, p_anio int, p_mes int)
returns boolean
language sql stable security definer
set search_path = public, pg_temp
as $$
  select coalesce(p_cuenta and p_fuente = 'F2' and p_edn is null and make_date(p_anio, p_mes, 1) >= public._f2_edn_desde(), false)
$$;
revoke execute on function public._nueva_sin_edn(text, boolean, uuid, int, int) from public, anon, authenticated;

-- Créditos a EDN desde el inicio de la medición (fecha_corte_base): un renglón por cliente y mes en que lo ganó.
-- No se reinicia en enero (corrige T-33): la base está congelada todo 2027 y la cuenta ganada sigue siendo de F2.
create or replace function public._creditos_edn()
returns table (idcliente text, mes_credito date, edn_id uuid)
language sql stable security definer
set search_path = public, pg_temp
as $$
  select n.idcliente, make_date(n.anio, n.mes, 1), n.edn_id
  from public._cuentas_nuevas_rango(coalesce(public.config_fecha('fecha_corte_base'), date '2026-12-01'),
                                    (select max(v.fecha) from public.ventas v)) n
  where n.edn_id is not null
$$;
revoke execute on function public._creditos_edn() from public, anon, authenticated;
grant execute on function public._creditos_edn() to service_role;

-- ---------------------------------------------------------------- vistas
-- Clasificación D-45 sin el crédito (interna).
create or replace view public.v_ventas_fuente_d45 with (security_invoker = true) as
  select v.id, v.fecha, v.anio, v.mes, v.idcliente, v.segmento, v.subsegmento, v.sucursal, v.zona, v.familia,
         coalesce(v.unidades, 0) as unidades, coalesce(v.venta, 0) as venta,
         public.fuente_venta(v.segmento, r.region, cb.idcliente is not null, s.cuenta_meta) as fuente,
         public.mezcla_familia(v.familia) as mezcla,
         r.plaza, r.region
  from public.ventas v
  left join public.regiones r on r.sucursal = v.sucursal
  left join public.cuentas_base cb on cb.idcliente = v.idcliente
  left join public.subsegmentos s on s.subsegmento = v.subsegmento
  where v.linea_negocio = 'LlantaCamion';

-- Fuente final (D-82). El CASE solo evalúa los créditos si hay renglones F2 desde el mes de corte.
create or replace view public.v_ventas_fuente with (security_invoker = true) as
  select f.id, f.fecha, f.anio, f.mes, f.idcliente, f.segmento, f.subsegmento, f.sucursal, f.zona, f.familia,
         f.unidades, f.venta,
         case when f.fuente = 'F2' and make_date(f.anio, f.mes, 1) >= (select public._f2_edn_desde())
                   and not exists (select 1 from public._creditos_edn() c
                                   where c.idcliente = f.idcliente and c.mes_credito <= make_date(f.anio, f.mes, 1))
              then 'OTROS' else f.fuente end as fuente,
         f.mezcla, f.plaza, f.region
  from public.v_ventas_fuente_d45 f;
-- Ninguna página las lee: solo las funciones y el cargador (service_role).
revoke all on public.v_ventas_fuente_d45, public.v_ventas_fuente from public, anon, authenticated;
grant select on public.v_ventas_fuente_d45, public.v_ventas_fuente to service_role;

-- ---------------------------------------------------------------- cálculo único por llamada
-- Llena pg_temp._cnr (cuentas nuevas de cada mes desde fecha_corte_base) y pg_temp._gan (cuentas ganadas que valen
-- con D-82). tablero_resumen, embudo y desempeno_edn se llaman entre sí: si ya se llenó en esta misma sentencia
-- (statement_timestamp), no se repite. Las dos tablas y la marca duran solo la transacción.
-- Varias sentencias mandadas en un solo texto comparten statement_timestamp: en SQL a mano, una por una.
create or replace function public._cargar_cuentas_nuevas()
returns void
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  v_marca text := to_char(statement_timestamp(), 'YYYY-MM-DD HH24:MI:SS.US');
  v_f2    date := public._f2_edn_desde();
begin
  if current_setting('crm.cuentas_nuevas', true) = v_marca and to_regclass('pg_temp._cnr') is not null then return; end if;
  create temp table if not exists _cnr on commit drop as select * from public._cuentas_nuevas_mes(2000, 1) limit 0;
  truncate pg_temp._cnr;
  insert into pg_temp._cnr select * from public._cuentas_nuevas_rango(
    coalesce(public.config_fecha('fecha_corte_base'), date '2026-12-01'), (select max(v.fecha) from public.ventas v));
  create index if not exists _cnr_cliente on pg_temp._cnr (idcliente);
  create temp table if not exists _gan (expediente_id uuid, cuenta_id uuid, edn_id uuid, primera_compra date, cuenta_erp text,
    zona text, fuente text, edn_credito uuid) on commit drop;
  truncate pg_temp._gan;
  -- Ganadas (D-14, D-49): antes del corte, igual que siempre. Desde el corte, la cuenta debe ser nueva/recuperable
  -- (D-63, D-64) y, si es de F2, tener crédito a un EDN. F3 no lo exige (D-83).
  insert into pg_temp._gan
  select g.expediente_id, g.cuenta_id, g.edn_id, g.primera_compra, g.cuenta_erp, g.zona, n.fuente, n.edn_id
  from public._ganadas() g
  left join (select distinct on (c.idcliente) c.idcliente, c.fuente, c.edn_id from pg_temp._cnr c
             where c.cuenta and (c.fuente = 'F3' or c.edn_id is not null)
             order by c.idcliente, c.anio desc, c.mes desc) n
    on n.idcliente = g.cuenta_erp and g.primera_compra >= v_f2
  where g.primera_compra < v_f2 or n.idcliente is not null;
  perform set_config('crm.cuentas_nuevas', v_marca, true);
end $$;
revoke execute on function public._cargar_cuentas_nuevas() from public, anon, authenticated;

-- ---------------------------------------------------------------- piezas por EDN y compatibilidad
create or replace function public._piezas_edn(p_edn uuid, p_anio int, p_mes int)
returns numeric
language sql stable security definer
set search_path = public, pg_temp
as $$
  select coalesce(sum(f.unidades), 0) from public.v_ventas_fuente_d45 f
  where f.anio = p_anio and f.mes = p_mes and f.fuente in ('F2', 'F3')
    and f.idcliente in (select x.idcliente from (select distinct on (c.idcliente) c.idcliente, c.edn_id from public._creditos_edn() c
                                                 where c.mes_credito <= make_date(p_anio, p_mes, 1)
                                                 order by c.idcliente, c.mes_credito desc) x where x.edn_id = p_edn)
$$;
revoke execute on function public._piezas_edn(uuid, int, int) from public, anon, authenticated;

create or replace function public._f2_nuevas()
returns table (idcliente text, anio int, mes int, zona text)
language sql stable security definer
set search_path = public, pg_temp
as $$
  select n.idcliente, n.anio, n.mes, n.zona
  from public._cuentas_nuevas_rango(coalesce(public.config_fecha('fecha_corte_base'), date '2026-12-01'),
                                    (select max(fecha) from public.ventas)) n
  where n.fuente = 'F2' and n.cuenta and not public._nueva_sin_edn(n.fuente, n.cuenta, n.edn_id, n.anio, n.mes)
$$;
revoke execute on function public._f2_nuevas() from public, anon, authenticated;

-- ---------------------------------------------------------------- embudo (copia de 0013): ganadas con D-82
create or replace function public.embudo(p_zona text default null, p_edn uuid default null)
returns jsonb
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  v_rol public.rol_usuario := public.rol_actual();
begin
  if v_rol is null then raise exception 'CRM: sesión no válida'; end if;
  if v_rol = 'edn' then p_edn := auth.uid(); end if;
  perform public._cargar_cuentas_nuevas();
  create temp table if not exists _emb (id uuid primary key, zona text, edn_id uuid) on commit drop;
  truncate pg_temp._emb;
  insert into pg_temp._emb
  select k.id, k.zona, k.edn_id from public.cuentas k
  where not public._es_cuenta_base(k.id)
    and (p_zona is null or k.zona = p_zona);
  return jsonb_build_object(
    'con_interaccion', (select count(*) from pg_temp._emb k
                        where exists (select 1 from public.interacciones i where i.cuenta_id = k.id)
                          and (p_edn is null or k.edn_id = p_edn)),
    'propuesta', (select count(*) from public.expedientes e join pg_temp._emb k on k.id = e.cuenta_id
                  where (e.etapa in ('propuesta', 'conexion_ca', 'incorporado')
                         or exists (select 1 from public.expediente_eventos v where v.expediente_id = e.id and v.a = 'propuesta'))
                    and (p_edn is null or e.edn_id = p_edn)),
    'ganadas', (select count(*) from pg_temp._gan g join pg_temp._emb k on k.id = g.cuenta_id
                where (p_edn is null or (g.edn_id = p_edn and (g.fuente is distinct from 'F2' or g.edn_credito = p_edn)))),
    'incorporadas', (select count(*) from public.expedientes e join pg_temp._emb k on k.id = e.cuenta_id
                     where e.etapa = 'incorporado' and (p_edn is null or e.edn_id = p_edn)),
    'dias_promedio', (select round(avg(current_date - e.fecha_etapa::date), 1) from public.expedientes e
                      join pg_temp._emb k on k.id = e.cuenta_id
                      where e.estado = 'activo' and e.etapa <> 'incorporado' and (p_edn is null or e.edn_id = p_edn)),
    'etapa_lenta', (select jsonb_build_object('etapa', e.etapa, 'dias', round(avg(current_date - e.fecha_etapa::date), 0))
                    from public.expedientes e join pg_temp._emb k on k.id = e.cuenta_id
                    where e.estado = 'activo' and e.etapa <> 'incorporado' and (p_edn is null or e.edn_id = p_edn)
                    group by e.etapa order by avg(current_date - e.fecha_etapa::date) desc limit 1),
    'metas', jsonb_build_object('con_interaccion', 500, 'propuesta', 400, 'ganadas', 180),
    'solo_no_base', true);
end $$;
revoke execute on function public.embudo(text, uuid) from public, anon;
grant execute on function public.embudo(text, uuid) to authenticated;

-- ---------------------------------------------------------------- tablero (copia de 0023): F2 con crédito, Otros y "sin EDN"
create or replace function public.tablero_resumen(p jsonb default '{}'::jsonb)
returns jsonb
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  v_rol      public.rol_usuario := public.rol_actual();
  v_margen   boolean := public.es_rol_margen();
  v_desglose boolean := coalesce(public.rol_actual() in ('admin', 'direccion', 'comercial', 'puente'), false);
  v_anio     int := nullif(p->>'anio', '')::int;
  v_mes      int := nullif(p->>'mes', '')::int;
  v_plaza    text := nullif(p->>'plaza', '');
  v_suc      text := nullif(p->>'sucursal', '');
  v_zona     text := nullif(p->>'zona', '');
  v_sub      text := nullif(p->>'subsegmento', '');
  v_lugar    boolean;   -- hay filtro de lugar: las metas nacionales no aplican
  v_ant_a int; v_ant_m int;
  v_datos_al date;      -- última venta registrada (D-44)
  v_corte    date;      -- último día con venta dentro del periodo
  v_dh int; v_dht int;
  v_abierto  boolean;   -- D-78: el mes aún no cierra
  v_lim_ant  date;      -- D-78: clientes del mes anterior hasta el mismo día hábil
  v_lim_ly   date;      -- D-78: ídem, mismo mes del año anterior
  v_meta     numeric;
  v_obj      numeric := round(100 * coalesce(public.config_num('margen_objetivo'), 0.11), 1);
  v_ly       boolean;
  v_total    jsonb;
  v_pilar    jsonb;
  v_fuentes  jsonb;
  v_otros    jsonb;
  v_f2       date := public._f2_edn_desde();  -- D-82
  v_base_meses text := (select valor from public.configuracion where clave = 'base_meses');
begin
  if v_rol is null then raise exception 'CRM: sesión no válida'; end if;
  if v_rol = 'edn' then
    v_zona := public.zona_actual();
    if v_zona is null then return jsonb_build_object('zona_sin_asignar', true); end if;
  end if;
  v_lugar := v_plaza is not null or v_suc is not null or v_zona is not null;
  select max(fecha) into v_datos_al from public.ventas;
  if v_datos_al is null then return jsonb_build_object('sin_datos', true); end if;
  if v_anio is null or v_mes is null then
    v_anio := extract(year from v_datos_al); v_mes := extract(month from v_datos_al);
  end if;
  v_ant_a := case when v_mes = 1 then v_anio - 1 else v_anio end;
  v_ant_m := case when v_mes = 1 then 12 else v_mes - 1 end;
  v_corte := least(v_datos_al, (make_date(v_anio, v_mes, 1) + interval '1 month - 1 day')::date);
  v_dh := public.dias_habiles(v_anio, v_mes);
  v_dht := case when v_corte < make_date(v_anio, v_mes, 1) then 0 else public.dias_habiles(v_anio, v_mes, v_corte) end;
  -- D-78: a mitad de mes, "Clientes con venta" se compara contra el mismo número de días hábiles.
  -- Abierto = faltan días hábiles (si el mes termina en domingo o inhábil, con el último hábil ya cerró).
  v_abierto := v_dht < v_dh;
  v_lim_ant := case when v_abierto then public.fecha_dia_habil(v_ant_a, v_ant_m, v_dht)
                    else (make_date(v_ant_a, v_ant_m, 1) + interval '1 month - 1 day')::date end;
  v_lim_ly := case when v_abierto then public.fecha_dia_habil(v_anio - 1, v_mes, v_dht)
                   else (make_date(v_anio - 1, v_mes, 1) + interval '1 month - 1 day')::date end;
  v_meta := (select llantas_meta from public.metas where anio = v_anio and mes = v_mes);
  -- T-21: se compara contra el mismo mes del año anterior solo si ese mes está en ventas.
  v_ly := exists (select 1 from public.ventas where anio = v_anio - 1 and mes = v_mes);

  perform public._cargar_cuentas_nuevas();  -- pg_temp._cnr y _gan: un solo cálculo por llamada

  -- Llanta Camión de todos los segmentos, con filtros de lugar, fuente y mezcla por familia.
  create temporary table if not exists _t (anio int, mes int, fecha date, idcliente text, segmento text, subsegmento text,
    unidades numeric, venta numeric, utilidad numeric, mezcla text, pilar boolean, fuente text) on commit drop;
  truncate pg_temp._t;
  -- Lee ventas directo (no la vista) para que el índice parcial cubriente de 0018 resuelva todo sin tocar la tabla:
  -- los renglones de Llanta Camión están dispersos entre ~400 mil y leerlos en frío tardaba segundos.
  -- Misma regla de fuente que v_ventas_fuente (fuente_venta + D-82: F2 sin crédito a un EDN pasa a OTROS). Función SECURITY DEFINER: el EDN se filtra por v_zona.
  insert into pg_temp._t
  select v.anio, v.mes, v.fecha, v.idcliente, coalesce(v.segmento, 'SIN SEGMENTO'), v.subsegmento, coalesce(v.unidades, 0),
         coalesce(v.venta, 0), coalesce(v.utilidad_bruta, 0), public.mezcla_familia(v.familia),
         (v.segmento = 'TYCMORS' and coalesce(s.cuenta_meta, false)),
         case when fv.f = 'F2' and make_date(v.anio, v.mes, 1) >= v_f2
                   and not exists (select 1 from pg_temp._cnr c where c.idcliente = v.idcliente and c.edn_id is not null
                                     and make_date(c.anio, c.mes, 1) <= make_date(v.anio, v.mes, 1)) then 'OTROS'
              else fv.f end
  from public.ventas v
  left join public.regiones r on r.sucursal = v.sucursal
  left join public.cuentas_base cb on cb.idcliente = v.idcliente
  left join public.subsegmentos s on s.subsegmento = v.subsegmento
  left join public.sucursales su on su.sucursal = v.sucursal
  cross join lateral (select public.fuente_venta(v.segmento, r.region, cb.idcliente is not null, s.cuenta_meta) as f) fv
  where v.linea_negocio = 'LlantaCamion'
    and (v_plaza is null or public.normalizar(su.ciudad) = public.normalizar(v_plaza) or public.normalizar(r.plaza) = public.normalizar(v_plaza))
    and (v_suc is null or v.sucursal = v_suc)
    and (v_zona is null or v.zona = v_zona)
    -- Ventana: desde enero del año anterior (gráfica, mes anterior y mismo mes del año anterior).
    and (v.anio, v.mes) >= (v_anio - 1, 1);
  -- Las agregaciones de abajo filtran _t por mes y por fuente/día muchas veces: índices y estadísticas.
  create index if not exists _t_anio_mes on pg_temp._t (anio, mes);
  create index if not exists _t_fuente_fecha on pg_temp._t (fuente, fecha);
  analyze pg_temp._t;

  create temporary table if not exists _u (anio int, mes int, fecha date, idcliente text, subsegmento text, unidades numeric,
    venta numeric, utilidad numeric, mezcla text) on commit drop;
  truncate pg_temp._u;
  insert into pg_temp._u
  select anio, mes, fecha, idcliente, subsegmento, unidades, venta, utilidad, mezcla from pg_temp._t
  where pilar and (v_sub is null or subsegmento = v_sub);

  -- ===================== Nivel 1: Llanta Camión total
  v_total := jsonb_build_object(
    'meta_mes', v_meta,
    'meta_aplica', not v_lugar,
    'kpi', (select jsonb_build_object('llantas', coalesce(sum(unidades), 0), 'venta', coalesce(sum(venta), 0),
                'clientes', (select count(*) from (select idcliente from pg_temp._t x where x.anio = v_anio and x.mes = v_mes
                                                  group by idcliente having sum(unidades) > 0) t),
                'cierre', public.cierre_estimado(coalesce(sum(unidades), 0), v_anio, v_mes, v_datos_al))
              || case when v_margen then jsonb_build_object('margen_pct',
                   case when sum(venta) > 0 then round(100 * sum(utilidad) / sum(venta), 1) end) else '{}'::jsonb end
            from pg_temp._t where anio = v_anio and mes = v_mes),
    'anterior', (select jsonb_build_object('llantas', coalesce(sum(unidades), 0),
                'clientes', (select count(*) from (select idcliente from pg_temp._t x where x.anio = v_ant_a and x.mes = v_ant_m
                                                  and x.fecha <= v_lim_ant group by idcliente having sum(unidades) > 0) t),
                'clientes_mes', (select count(*) from (select idcliente from pg_temp._t x where x.anio = v_ant_a and x.mes = v_ant_m
                                                  group by idcliente having sum(unidades) > 0) t),
                'hay_dato', exists (select 1 from public.ventas where anio = v_ant_a and mes = v_ant_m))
              || case when v_margen then jsonb_build_object('margen_pct',
                   case when sum(venta) > 0 then round(100 * sum(utilidad) / sum(venta), 1) end) else '{}'::jsonb end
            from pg_temp._t where anio = v_ant_a and mes = v_ant_m),
    'anio_anterior', case when v_ly then (select jsonb_build_object('llantas', coalesce(sum(unidades), 0),
                'clientes', (select count(*) from (select idcliente from pg_temp._t x where x.anio = v_anio - 1 and x.mes = v_mes
                                                  and x.fecha <= v_lim_ly group by idcliente having sum(unidades) > 0) t))
            from pg_temp._t where anio = v_anio - 1 and mes = v_mes) end,
    'serie', (
      with diario as (select anio, mes, sum(unidades) as llantas from pg_temp._t group by anio, mes),
      meses as (
        select anio, mes, llantas, 'diario' as fuente from diario
        union all select m.anio, m.mes, null, 'meta' from public.metas m
          where not exists (select 1 from diario d where d.anio = m.anio and d.mes = m.mes))
      select coalesce(jsonb_agg(jsonb_build_object('anio', x.anio, 'mes', x.mes, 'llantas', x.llantas, 'fuente', x.fuente,
               'meta', (select mt.llantas_meta from public.metas mt where mt.anio = x.anio and mt.mes = x.mes))
               order by x.anio, x.mes), '[]')
      from meses x where (x.anio, x.mes) >= (v_anio - 1, 1)),
    'segmentos', case when v_desglose then (
      with act as (
        select segmento, sum(unidades) as llantas, sum(venta) as venta, sum(utilidad) as utilidad
        from pg_temp._t where anio = v_anio and mes = v_mes group by segmento),
      cli as (
        select segmento, count(*) as clientes from (select segmento, idcliente from pg_temp._t where anio = v_anio and mes = v_mes
          group by segmento, idcliente having sum(unidades) > 0) t group by segmento),
      ant as (select segmento, sum(unidades) as llantas from pg_temp._t where anio = v_ant_a and mes = v_ant_m group by segmento),
      segs as (select segmento from act union select segmento from ant)
      select coalesce(jsonb_agg(jsonb_build_object('segmento', g.segmento, 'llantas', coalesce(act.llantas, 0),
               'clientes', coalesce(cli.clientes, 0), 'llantas_ant', ant.llantas)
               || case when v_margen then jsonb_build_object('margen_pct',
                    case when act.venta > 0 then round(100 * act.utilidad / act.venta, 1) end) else '{}'::jsonb end
               order by coalesce(act.llantas, 0) desc), '[]')
      from segs g left join act using (segmento) left join cli using (segmento) left join ant using (segmento))
    end);

  -- ===================== Las 3 fuentes del Pilar 1 (D-45, D-47)
  create temp table if not exists _cn on commit drop as select * from public._cuentas_nuevas_mes(2000, 1) limit 0;
  truncate pg_temp._cn;
  if exists (select 1 from pg_temp._cnr c where c.anio = v_anio and c.mes = v_mes) then
    insert into pg_temp._cn select * from pg_temp._cnr c where c.anio = v_anio and c.mes = v_mes;
  else
    insert into pg_temp._cn select * from public._cuentas_nuevas_mes(v_anio, v_mes);
  end if;
  -- D-82: cuentas nuevas/recuperables de F2 que no le cuentan a un EDN; sus piezas están en OTROS.
  with sin as (
    select t.idcliente, sum(t.unidades) as piezas from pg_temp._t t
    where t.anio = v_anio and t.mes = v_mes and t.fuente = 'OTROS' and t.pilar
      and t.idcliente in (select n.idcliente from pg_temp._cn n where public._nueva_sin_edn(n.fuente, n.cuenta, n.edn_id, n.anio, n.mes))
    group by t.idcliente)
  select jsonb_build_object(
      'piezas', (select coalesce(sum(t.unidades), 0) from pg_temp._t t where t.anio = v_anio and t.mes = v_mes and t.fuente = 'OTROS'),
      'aplica', make_date(v_anio, v_mes, 1) >= v_f2, 'desde', v_f2,
      'sin_edn', jsonb_build_object('cuentas', (select count(*) from sin), 'piezas', (select coalesce(sum(piezas), 0) from sin)))
    into v_otros;
  with fu(fuente) as (values ('F1'), ('F2'), ('F3')),
  real as (
    select fuente, sum(unidades) as piezas from pg_temp._t where anio = v_anio and mes = v_mes group by fuente),
  cli as (
    select fuente, anio, mes, count(*) as clientes from (
      select fuente, anio, mes, idcliente from pg_temp._t
      where (anio, mes) = (v_anio, v_mes) or ((anio, mes) = (v_ant_a, v_ant_m) and fecha <= v_lim_ant)
         or ((anio, mes) = (v_anio - 1, v_mes) and fecha <= v_lim_ly)
      group by fuente, anio, mes, idcliente having sum(unidades) > 0) t
    group by fuente, anio, mes)
  select jsonb_agg(jsonb_build_object(
      'fuente', fu.fuente,
      'piezas', coalesce(r.piezas, 0),
      'meta', case when v_lugar then null else mf.piezas end,
      'meta_clientes', case when v_lugar then null else mf.clientes end,
      'base', mf.base, 'incremento', mf.incremento,
      'cierre', public.cierre_estimado(coalesce(r.piezas, 0), v_anio, v_mes, v_datos_al),
      'clientes', coalesce((select c.clientes from cli c where c.fuente = fu.fuente and c.anio = v_anio and c.mes = v_mes), 0),
      'clientes_ant', case when exists (select 1 from public.ventas where anio = v_ant_a and mes = v_ant_m)
                           then coalesce((select c.clientes from cli c where c.fuente = fu.fuente and c.anio = v_ant_a and c.mes = v_ant_m), 0) end,
      'clientes_ly', case when v_ly then coalesce((select c.clientes from cli c where c.fuente = fu.fuente and c.anio = v_anio - 1 and c.mes = v_mes), 0) end,
      -- D-63/D-65: cuentas nuevas y recuperables de F2 y F3 (E2); F3 no lleva meta de número de cuentas.
      'cuentas_nuevas', case when fu.fuente in ('F2', 'F3') then (select count(*) from pg_temp._cn n
                          where n.fuente = fu.fuente and n.cuenta and not public._nueva_sin_edn(n.fuente, n.cuenta, n.edn_id, n.anio, n.mes)
                            and (v_zona is null or n.zona = v_zona)) end,
      'cuentas_recuperables', case when fu.fuente in ('F2', 'F3') then (select count(*) from pg_temp._cn n
                          where n.fuente = fu.fuente and n.cuenta and not public._nueva_sin_edn(n.fuente, n.cuenta, n.edn_id, n.anio, n.mes)
                            and n.tipo = 'recuperable' and (v_zona is null or n.zona = v_zona)) end,
      'cuentas_no_cuentan', case when fu.fuente in ('F2', 'F3') then (select count(*) from pg_temp._cn n
                          where n.fuente = fu.fuente and not n.cuenta and (v_zona is null or n.zona = v_zona)) end,
      -- Mes: piezas por día (el acumulado y la meta prorrateada por día hábil se pintan en la pantalla).
      'dias', (select coalesce(jsonb_agg(jsonb_build_object('fecha', d::date,
                  'habil', extract(isodow from d) <> 7 and not exists (select 1 from public.dias_inhabiles i where i.fecha = d::date),
                  'piezas', (select coalesce(sum(t.unidades), 0) from pg_temp._t t where t.fuente = fu.fuente and t.fecha = d::date))
                  order by d), '[]')
               from generate_series(make_date(v_anio, v_mes, 1), (make_date(v_anio, v_mes, 1) + interval '1 month - 1 day')::date, interval '1 day') d),
      -- Año: piezas por mes contra la meta de cada mes (12 meses hasta el periodo).
      'meses', (select coalesce(jsonb_agg(jsonb_build_object('anio', extract(year from m)::int, 'mes', extract(month from m)::int,
                  'piezas', (select sum(t.unidades) from pg_temp._t t where t.fuente = fu.fuente
                               and t.anio = extract(year from m) and t.mes = extract(month from m)),
                  'meta', case when v_lugar then null else (select x.piezas from public.metas_fuente x where x.fuente = fu.fuente
                               and x.anio = extract(year from m) and x.mes = extract(month from m)) end)
                  order by m), '[]')
                from generate_series(make_date(v_anio, v_mes, 1) - interval '11 months', make_date(v_anio, v_mes, 1), interval '1 month') m)
    ) order by fu.fuente)
  into v_fuentes
  from fu
  left join real r on r.fuente = fu.fuente
  left join public.metas_fuente mf on mf.fuente = fu.fuente and mf.anio = v_anio and mf.mes = v_mes;

  -- ===================== Nivel 2: Proyecto Pilar 1 (sin meta de 9,000)
  v_pilar := jsonb_build_object(
    'kpi', (select jsonb_build_object('llantas', coalesce(sum(unidades), 0), 'venta', coalesce(sum(venta), 0),
                'clientes', (select count(*) from (select idcliente from pg_temp._u x where x.anio = v_anio and x.mes = v_mes
                                                  group by idcliente having sum(unidades) > 0) t))
              || case when v_margen then jsonb_build_object('margen_pct',
                   case when sum(venta) > 0 then round(100 * sum(utilidad) / sum(venta), 1) end) else '{}'::jsonb end
            from pg_temp._u where anio = v_anio and mes = v_mes),
    'anterior', (select jsonb_build_object('llantas', coalesce(sum(unidades), 0),
                'clientes', (select count(*) from (select idcliente from pg_temp._u x where x.anio = v_ant_a and x.mes = v_ant_m
                                                  and x.fecha <= v_lim_ant group by idcliente having sum(unidades) > 0) t))
              || case when v_margen then jsonb_build_object('margen_pct',
                   case when sum(venta) > 0 then round(100 * sum(utilidad) / sum(venta), 1) end) else '{}'::jsonb end
            from pg_temp._u where anio = v_ant_a and mes = v_ant_m),
    'fuentes', v_fuentes,
    'otros', v_otros,
    'base_meses', v_base_meses,
    'base_provisional', coalesce(array_length(string_to_array(v_base_meses, ','), 1), 0) < 12,
    'mezcla', (select jsonb_build_object('hankook', coalesce(sum(unidades) filter (where mezcla = 'HANKOOK'), 0),
                 'goodyear', coalesce(sum(unidades) filter (where mezcla = 'GOODYEAR'), 0),
                 'economica', coalesce(sum(unidades) filter (where mezcla = 'ECONOMICA'), 0))
               from pg_temp._u where anio = v_anio and mes = v_mes),
    'subsegmentos', (
      with act as (
        select subsegmento, sum(unidades) as llantas, sum(venta) as venta, sum(utilidad) as utilidad,
               sum(unidades) filter (where mezcla = 'HANKOOK') as hk, sum(unidades) filter (where mezcla = 'GOODYEAR') as gy,
               sum(unidades) filter (where mezcla = 'ECONOMICA') as ec
        from pg_temp._u where anio = v_anio and mes = v_mes group by subsegmento),
      cli as (
        select subsegmento, count(*) as clientes from (select subsegmento, idcliente from pg_temp._u where anio = v_anio and mes = v_mes
          group by subsegmento, idcliente having sum(unidades) > 0) t group by subsegmento),
      ant as (select subsegmento, sum(unidades) as llantas from pg_temp._u where anio = v_ant_a and mes = v_ant_m group by subsegmento)
      select coalesce(jsonb_agg(
               jsonb_build_object('subsegmento', s.subsegmento, 'corto', s.corto,
                 'clientes', coalesce(cli.clientes, 0), 'llantas', coalesce(act.llantas, 0),
                 'hankook', act.hk, 'goodyear', act.gy, 'economica', act.ec, 'sin_dato', null,
                 'llantas_ant', ant.llantas,
                 'meta', case when v_lugar then null else md.piezas end,
                 'cierre', public.cierre_estimado(coalesce(act.llantas, 0), v_anio, v_mes, v_datos_al))
               || case when v_margen then jsonb_build_object('margen_pct',
                    case when act.venta > 0 then round(100 * act.utilidad / act.venta, 1) end) else '{}'::jsonb end
               order by s.orden), '[]')
      from public.subsegmentos s
      left join act on act.subsegmento = s.subsegmento
      left join cli on cli.subsegmento = s.subsegmento
      left join ant on ant.subsegmento = s.subsegmento
      left join public.metas_detalle md on md.tipo = 'subsegmento' and md.clave = s.subsegmento and md.anio = v_anio and md.mes = v_mes
      where s.cuenta_meta and (v_sub is null or s.subsegmento = v_sub)),
    'ganadas_acum', (select count(*) from pg_temp._gan g
                     where extract(year from g.primera_compra) = v_anio and (v_zona is null or g.zona = v_zona)
                       and not public._es_cuenta_base(g.cuenta_id)),
    'meta_ganadas_acum', round(180.0 * v_mes / 12),
    'embudo', public.embudo(v_zona, null));

  return jsonb_build_object(
    'datos_al', v_datos_al, 'anio', v_anio, 'mes', v_mes, 'ant_anio', v_ant_a, 'ant_mes', v_ant_m,
    'dia_habil', v_dht, 'dias_habiles', v_dh,
    'comparacion_dias', case when v_abierto then v_dht end,  -- D-78: null = mes cerrado, se compara el mes completo
    'total', v_total, 'pilar', v_pilar,
    'edn', public.desempeno_edn(v_anio, null, v_mes),
    'margen_visible', v_margen, 'desglose_visible', v_desglose)
    || case when v_margen then jsonb_build_object('margen_objetivo', v_obj) else '{}'::jsonb end;  -- D-25
end $$;
revoke execute on function public.tablero_resumen(jsonb) from public, anon;
grant execute on function public.tablero_resumen(jsonb) to authenticated;

-- ---------------------------------------------------------------- inicio del EDN (copia de 0023)
create or replace function public.tablero_edn()
returns jsonb
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  v_hoy  date := current_date;
  v_zona text := public.zona_actual();
  v_al   date := (select max(fecha) from public.ventas);
  v_a    int; v_m int;
  v_piezas numeric;
  sc     public.semanas_campo;
begin
  if public.rol_actual() is null then raise exception 'CRM: sesión no válida'; end if;
  v_a := extract(year from coalesce(v_al, v_hoy)); v_m := extract(month from coalesce(v_al, v_hoy));
  -- D-66: cuentas y piezas acreditadas a este EDN por Abreviacion + interacción (ya no por zona).
  -- Créditos desde fecha_corte_base (no se reinician en enero): un solo cálculo, mes por mes.
  create temp table if not exists _cnx on commit drop as select * from public._cuentas_nuevas_mes(2000, 1) limit 0;
  truncate pg_temp._cnx;
  perform public._cargar_cuentas_nuevas();
  insert into pg_temp._cnx select * from pg_temp._cnr x where x.edn_id = auth.uid();
  select coalesce(sum(f.unidades), 0) into v_piezas from public.v_ventas_fuente_d45 f
  where f.anio = v_a and f.mes = v_m and f.fuente in ('F2', 'F3') and f.idcliente in (
    -- Con dos créditos (recuperable otra vez), las piezas son del EDN del más reciente.
    select x.idcliente from (select distinct on (c.idcliente) c.idcliente, c.edn_id from pg_temp._cnr c where c.edn_id is not null
                             order by c.idcliente, c.anio desc, c.mes desc) x where x.edn_id = auth.uid());
  sc := public._semana_campo(auth.uid());
  return jsonb_build_object(
    'zona', v_zona,
    'zona_nombre', (select z.nombre from public.zonas z where z.zona = v_zona),
    'datos_al', v_al, 'anio', v_a, 'mes', v_m,
    'dia_habil', case when v_al is null then null else public.dias_habiles(v_a, v_m, v_al) end,
    'dias_habiles', public.dias_habiles(v_a, v_m),
    'cuentas_nuevas', (select count(*) from pg_temp._cnx n where n.anio = v_a and n.mes = v_m),
    'meta_cuentas', coalesce((select md.cuentas from public.metas_detalle md where md.tipo = 'edn' and md.clave = v_zona
                                and md.anio = v_a and md.mes = v_m), public.config_num('cuentas_edn_mes')::int),
    'cierre_cuentas', public.cierre_estimado((select count(*) from pg_temp._cnx n where n.anio = v_a and n.mes = v_m), v_a, v_m, v_al),
    'piezas_nuevas', v_piezas,
    'meta_piezas', (select md.piezas from public.metas_detalle md where md.tipo = 'edn' and md.clave = v_zona and md.anio = v_a and md.mes = v_m),
    'cierre_piezas', public.cierre_estimado(v_piezas, v_a, v_m, v_al),
    'cuentas_anio', (select count(*) from pg_temp._cnx n where n.anio = v_a),
    'cuota_anio', coalesce(public.config_num('cuentas_edn_mes')::int, 3) * 12,
    'ganadas_mes', (select count(*) from pg_temp._gan g where g.edn_id = auth.uid() and (g.fuente is distinct from 'F2' or g.edn_credito = auth.uid()) and g.primera_compra >= date_trunc('month', v_hoy)::date),
    'primeros_contactos_semana', (select count(*) from public.interacciones i where i.usuario_id = auth.uid()
                                   and i.marca_primer_contacto and i.fecha > v_hoy - 7),
    'interacciones_semana', (select count(*) from public.interacciones i where i.usuario_id = auth.uid() and i.fecha > v_hoy - 7),
    'en_conexion', (select jsonb_agg(c.nombre) from public.expedientes e join public.cuentas c on c.id = e.cuenta_id
                    where e.edn_id = auth.uid() and e.etapa = 'conexion_ca' and e.estado = 'activo'),
    'semana_campo', case when sc.id is not null then jsonb_build_object('plaza', sc.plaza, 'desde', sc.desde, 'hasta', sc.hasta) end
  );
end $$;
revoke execute on function public.tablero_edn() from public, anon;
grant execute on function public.tablero_edn() to authenticated;

-- ---------------------------------------------------------------- Desempeño por EDN (copia de 0023)
create or replace function public.desempeno_edn(p_anio int, p_mes int default null, p_mes_meta int default null)
returns jsonb
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  v_rol public.rol_usuario := public.rol_actual();
  v_desde date; v_hasta date; v_meses int;
  v_datos_al date := (select max(fecha) from public.ventas);
begin
  if v_rol is null then raise exception 'CRM: sesión no válida'; end if;
  if p_mes is null then
    v_desde := make_date(p_anio, 1, 1); v_hasta := make_date(p_anio, 12, 31);
    v_meses := case when p_anio = extract(year from current_date) then extract(month from current_date)::int
                    when p_anio < extract(year from current_date) then 12 else 0 end;
  else
    v_desde := make_date(p_anio, p_mes, 1); v_hasta := (v_desde + interval '1 month - 1 day')::date; v_meses := 1;
  end if;
  perform public._cargar_cuentas_nuevas();
  -- D-66: cuentas nuevas/recuperables acreditadas a cada EDN (Abreviacion + interacción), desde fecha_corte_base hasta el mes meta.
  create temp table if not exists _cne on commit drop as select * from public._cuentas_nuevas_mes(2000, 1) limit 0;
  truncate pg_temp._cne;
  if p_mes_meta is not null then
    insert into pg_temp._cne select * from pg_temp._cnr x
    where x.edn_id is not null and make_date(x.anio, x.mes, 1) <= make_date(p_anio, p_mes_meta, 1);
  end if;
  -- Piezas del mes de las cuentas acreditadas a cada EDN (desde el inicio de la medición), en un solo paso.
  create temp table if not exists _pze (edn_id uuid primary key, piezas numeric) on commit drop;
  truncate pg_temp._pze;
  if p_mes_meta is not null then
    insert into pg_temp._pze
    select n.edn_id, coalesce(sum(f.unidades), 0)
    from (select distinct on (idcliente) edn_id, idcliente from pg_temp._cne order by idcliente, anio desc, mes desc) n
    join public.v_ventas_fuente_d45 f on f.idcliente = n.idcliente and f.anio = p_anio and f.mes = p_mes_meta and f.fuente in ('F2', 'F3')
    group by n.edn_id;
  end if;
  return (
    select coalesce(jsonb_agg(jsonb_build_object(
      'id', u.id, 'nombre', u.nombre, 'zona', u.zona,
      'interacciones', (select count(*) from public.interacciones i where i.usuario_id = u.id and i.fecha between v_desde and v_hasta),
      'interacciones_semana', (select count(*) from public.interacciones i where i.usuario_id = u.id and i.fecha > current_date - 7),
      'primeros_contactos', (select count(*) from public.interacciones i where i.usuario_id = u.id and i.marca_primer_contacto
                               and i.fecha between v_desde and v_hasta),
      'primeros_contactos_semana', (select count(*) from public.interacciones i where i.usuario_id = u.id and i.marca_primer_contacto
                               and i.fecha > current_date - 7),
      'ganadas', (select count(*) from pg_temp._gan g where g.edn_id = u.id and (g.fuente is distinct from 'F2' or g.edn_credito = u.id) and g.primera_compra between v_desde and v_hasta),
      'ganadas_anio', (select count(*) from pg_temp._gan g where g.edn_id = u.id and (g.fuente is distinct from 'F2' or g.edn_credito = u.id) and extract(year from g.primera_compra) = p_anio),
      'cuota', 3 * v_meses,
      'llantas_nuevas', (select coalesce(sum(v.unidades), 0) from pg_temp._gan g
                         join public.ventas v on v.idcliente = g.cuenta_erp and v.fecha >= g.primera_compra
                         where g.edn_id = u.id and (g.fuente is distinct from 'F2' or g.edn_credito = u.id) and v.linea_negocio = 'LlantaCamion' and v.fecha between v_desde and v_hasta),
      'mes', case when p_mes_meta is not null then jsonb_build_object(
          'cuentas_nuevas', (select count(*) from pg_temp._cne n where n.edn_id = u.id and n.anio = p_anio and n.mes = p_mes_meta),
          'meta_cuentas', (select md.cuentas from public.metas_detalle md where md.tipo = 'edn' and md.clave = u.zona
                             and md.anio = p_anio and md.mes = p_mes_meta),
          'piezas', coalesce((select z.piezas from pg_temp._pze z where z.edn_id = u.id), 0),
          'meta_piezas', (select md.piezas from public.metas_detalle md where md.tipo = 'edn' and md.clave = u.zona
                            and md.anio = p_anio and md.mes = p_mes_meta),
          'cierre', public.cierre_estimado(coalesce((select z.piezas from pg_temp._pze z where z.edn_id = u.id), 0), p_anio, p_mes_meta, v_datos_al),
          'cuentas_anio', (select count(*) from pg_temp._cne n where n.edn_id = u.id and n.anio = p_anio)) end
    ) order by u.zona nulls last, u.nombre), '[]')
    from public.perfiles u
    where u.rol = 'edn' and u.activo and (v_rol <> 'edn' or u.id = auth.uid())
      and (u.nombre not like 'PRUEBA%' or v_rol = 'admin' or exists (select 1 from public.perfiles me where me.id = auth.uid() and me.nombre like 'PRUEBA%'))
  );
end $$;
revoke execute on function public.desempeno_edn(int, int, int) from public, anon;
grant execute on function public.desempeno_edn(int, int, int) to authenticated;

-- ---------------------------------------------------------------- "cuáles son y por qué" (copia de 0025) con la lista sin_edn
create or replace function public.cuentas_nuevas_detalle(p jsonb default '{}'::jsonb)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_rol   public.rol_usuario := public.rol_actual();
  v_al    date := (select max(fecha) from public.ventas);
  v_anio  int := coalesce(nullif(p->>'anio', '')::int, extract(year from v_al)::int);
  v_mes   int := coalesce(nullif(p->>'mes', '')::int, extract(month from v_al)::int);
  v_fte   text := nullif(p->>'fuente', '');
  v_edn   uuid := nullif(p->>'edn', '')::uuid;
  v_lista text := coalesce(nullif(p->>'lista', ''), 'todas');
  v_cred  boolean := coalesce(nullif(p->>'credito', '')::boolean, false);
begin
  if v_rol is null then raise exception 'CRM: sesión no válida'; end if;
  if v_rol = 'edn' then
    if v_edn is not null and v_edn <> auth.uid() then raise exception 'CRM: solo puedes ver tus propias cuentas'; end if;
    v_edn := auth.uid();
  elsif v_rol not in ('admin', 'direccion', 'comercial', 'puente') then
    raise exception 'CRM: no tienes acceso a esta lista';
  end if;
  if v_fte is not null and v_fte not in ('F2', 'F3') then raise exception 'CRM: fuente no válida'; end if;
  if v_lista not in ('cuentan', 'sin_edn', 'no_cuentan', 'todas') then raise exception 'CRM: lista no válida'; end if;
  return jsonb_build_object(
    'anio', v_anio, 'mes', v_mes, 'fuente', v_fte, 'lista', v_lista, 'credito', v_cred,
    'edn', case when v_edn is not null then (select pf.nombre from public.perfiles pf where pf.id = v_edn) end,
    'filas', (select coalesce(jsonb_agg(jsonb_build_object(
        'id_crm', n.id_crm, 'cuenta', n.idcliente, 'cliente', coalesce(n.cliente, '(sin ficha en el CRM)'),
        'tipo', n.tipo, 'fuente', n.fuente, 'subsegmento', n.subsegmento, 'sucursal', n.sucursal, 'zona', n.zona,
        'abreviacion', n.abreviacion,
        'edn_asignado', (select pf.nombre from public.perfiles pf where pf.id = public.edn_de_abreviacion(n.abreviacion)),
        'piezas', n.piezas, 'primera_compra', n.primera_compra, 'ultima_previa', n.ultima_previa, 'parque', n.parque,
        'cuenta_empresa', n.cuenta and not public._nueva_sin_edn(n.fuente, n.cuenta, n.edn_id, n.anio, n.mes),
        'sin_edn', public._nueva_sin_edn(n.fuente, n.cuenta, n.edn_id, n.anio, n.mes), 'motivo', n.motivo,
        'cuenta_edn', n.edn_id is not null, 'motivo_edn', n.motivo_edn,
        'interaccion', case when n.interaccion_fecha is not null then jsonb_build_object(
            'fecha', n.interaccion_fecha, 'quien', (select pf.nombre from public.perfiles pf where pf.id = n.edn_id)) end)
        order by n.cuenta desc, n.primera_compra, n.idcliente), '[]'::jsonb)
      from public._cuentas_nuevas_mes(v_anio, v_mes) n
      where (v_fte is null or n.fuente = v_fte)
        and (v_lista = 'todas' or v_lista = case when not n.cuenta then 'no_cuentan'
                                                  when public._nueva_sin_edn(n.fuente, n.cuenta, n.edn_id, n.anio, n.mes) then 'sin_edn' else 'cuentan' end)
        and (v_edn is null or public.edn_de_abreviacion(n.abreviacion) = v_edn)
        and (not v_cred or (n.edn_id is not null and (v_edn is null or n.edn_id = v_edn))))
  );
end $$;
revoke execute on function public.cuentas_nuevas_detalle(jsonb) from public, anon;
grant execute on function public.cuentas_nuevas_detalle(jsonb) to authenticated;
