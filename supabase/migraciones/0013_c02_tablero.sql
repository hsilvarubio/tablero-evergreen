-- 0013 · C02-E2: tablero v2 contra la meta y las 3 fuentes (D-38, D-41 a D-49, D-59).
-- Funciones SECURITY DEFINER: filtran por rol y zona dentro y omiten las llaves de margen si el rol no está permitido.

-- Cierre estimado del mes (D-41): real ÷ días hábiles transcurridos con venta × días hábiles del mes.
-- Mes completo: el real. Mes sin ventas aún: null.
create or replace function public.cierre_estimado(p_real numeric, p_anio int, p_mes int, p_datos_al date)
returns numeric
language plpgsql stable security invoker
set search_path = public, pg_temp
as $$
declare
  v_ini date := make_date(p_anio, p_mes, 1);
  v_fin date := (make_date(p_anio, p_mes, 1) + interval '1 month - 1 day')::date;
  v_t int;
begin
  if p_real is null or p_datos_al is null or p_datos_al < v_ini then return null; end if;
  if p_datos_al >= v_fin then return p_real; end if;
  v_t := public.dias_habiles(p_anio, p_mes, p_datos_al);
  if v_t = 0 then return null; end if;
  return round(p_real / v_t * public.dias_habiles(p_anio, p_mes));
end $$;
revoke execute on function public.cierre_estimado(numeric, int, int, date) from public, anon;
grant execute on function public.cierre_estimado(numeric, int, int, date) to authenticated, service_role;

-- ¿La cuenta operativa es de un cliente base? (D-49: el embudo solo mide captación). Interna.
create or replace function public._es_cuenta_base(p_cuenta uuid)
returns boolean
language sql stable security definer
set search_path = public, pg_temp
as $$
  select exists (select 1 from public.cuentas k
                 join public.clientes c on c.id_crm = k.id_crm
                 join public.cuentas_base b on b.idcliente = c.cuenta
                 where k.id = p_cuenta)
$$;
revoke execute on function public._es_cuenta_base(uuid) from public, anon, authenticated;

-- Cuentas nuevas F2 (T-12): cliente cuyo PRIMER MES desde fecha_corte_base con piezas F2 netas > 0 es ese mes.
-- Sirve para la meta de 15 al mes, la de 3 por EDN (por zona) y el tablero. Interna.
create or replace function public._f2_nuevas()
returns table (idcliente text, anio int, mes int, zona text)
language sql stable security definer
set search_path = public, pg_temp
as $$
  with m as (
    select f.idcliente, f.anio, f.mes, min(f.zona) as zona
    from public.v_ventas_fuente f
    where f.fuente = 'F2' and f.fecha >= coalesce(public.config_fecha('fecha_corte_base'), date '2026-12-01')
    group by f.idcliente, f.anio, f.mes
    having sum(f.unidades) > 0)
  select distinct on (idcliente) idcliente, anio, mes, zona from m order by idcliente, anio, mes
$$;
revoke execute on function public._f2_nuevas() from public, anon, authenticated;

-- Embudo de cuentas nuevas (D-49): solo cuentas que no son base (F2 y nuevas de F3).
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
    'ganadas', (select count(*) from public._ganadas() g join pg_temp._emb k on k.id = g.cuenta_id
                where (p_edn is null or g.edn_id = p_edn)),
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

-- ---------------------------------------------------------------- tablero v2
-- p: {anio, mes, plaza, sucursal, zona, subsegmento}. Periodo por omisión: mes de la última venta registrada.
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
  v_meta     numeric;
  v_obj      numeric := round(100 * coalesce(public.config_num('margen_objetivo'), 0.11), 1);
  v_ly       boolean;
  v_total    jsonb;
  v_pilar    jsonb;
  v_fuentes  jsonb;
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
  v_meta := (select llantas_meta from public.metas where anio = v_anio and mes = v_mes);
  -- T-21: se compara contra el mismo mes del año anterior solo si ese mes está en ventas.
  v_ly := exists (select 1 from public.ventas where anio = v_anio - 1 and mes = v_mes);

  -- Llanta Camión de todos los segmentos, con filtros de lugar, fuente y mezcla por familia.
  create temporary table if not exists _t (anio int, mes int, fecha date, idcliente text, segmento text, subsegmento text,
    unidades numeric, venta numeric, utilidad numeric, mezcla text, pilar boolean, fuente text) on commit drop;
  truncate pg_temp._t;
  -- Lee ventas directo (no la vista) para que el índice parcial cubriente de 0018 resuelva todo sin tocar la tabla:
  -- los renglones de Llanta Camión están dispersos entre ~400 mil y leerlos en frío tardaba segundos.
  -- Misma regla de fuente que v_ventas_fuente (fuente_venta). Función SECURITY DEFINER: el EDN se filtra por v_zona.
  insert into pg_temp._t
  select v.anio, v.mes, v.fecha, v.idcliente, coalesce(v.segmento, 'SIN SEGMENTO'), v.subsegmento, coalesce(v.unidades, 0),
         coalesce(v.venta, 0), coalesce(v.utilidad_bruta, 0), public.mezcla_familia(v.familia),
         (v.segmento = 'TYCMORS' and coalesce(s.cuenta_meta, false)),
         public.fuente_venta(v.segmento, r.region, cb.idcliente is not null, s.cuenta_meta)
  from public.ventas v
  left join public.regiones r on r.sucursal = v.sucursal
  left join public.cuentas_base cb on cb.idcliente = v.idcliente
  left join public.subsegmentos s on s.subsegmento = v.subsegmento
  left join public.sucursales su on su.sucursal = v.sucursal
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

  create temporary table if not exists _u (anio int, mes int, idcliente text, subsegmento text, unidades numeric,
    venta numeric, utilidad numeric, mezcla text) on commit drop;
  truncate pg_temp._u;
  insert into pg_temp._u
  select anio, mes, idcliente, subsegmento, unidades, venta, utilidad, mezcla from pg_temp._t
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
                                                  group by idcliente having sum(unidades) > 0) t),
                'hay_dato', exists (select 1 from public.ventas where anio = v_ant_a and mes = v_ant_m))
              || case when v_margen then jsonb_build_object('margen_pct',
                   case when sum(venta) > 0 then round(100 * sum(utilidad) / sum(venta), 1) end) else '{}'::jsonb end
            from pg_temp._t where anio = v_ant_a and mes = v_ant_m),
    'anio_anterior', case when v_ly then (select jsonb_build_object('llantas', coalesce(sum(unidades), 0),
                'clientes', (select count(*) from (select idcliente from pg_temp._t x where x.anio = v_anio - 1 and x.mes = v_mes
                                                  group by idcliente having sum(unidades) > 0) t))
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
  with fu(fuente) as (values ('F1'), ('F2'), ('F3')),
  real as (
    select fuente, sum(unidades) as piezas from pg_temp._t where anio = v_anio and mes = v_mes group by fuente),
  cli as (
    select fuente, anio, mes, count(*) as clientes from (
      select fuente, anio, mes, idcliente from pg_temp._t group by fuente, anio, mes, idcliente having sum(unidades) > 0) t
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
      'cuentas_nuevas', case when fu.fuente = 'F2' then (select count(*) from public._f2_nuevas() n
                          where n.anio = v_anio and n.mes = v_mes and (v_zona is null or n.zona = v_zona)) end,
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
                                                  group by idcliente having sum(unidades) > 0) t))
              || case when v_margen then jsonb_build_object('margen_pct',
                   case when sum(venta) > 0 then round(100 * sum(utilidad) / sum(venta), 1) end) else '{}'::jsonb end
            from pg_temp._u where anio = v_ant_a and mes = v_ant_m),
    'fuentes', v_fuentes,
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
    'ganadas_acum', (select count(*) from public._ganadas() g
                     where extract(year from g.primera_compra) = v_anio and (v_zona is null or g.zona = v_zona)
                       and not public._es_cuenta_base(g.cuenta_id)),
    'meta_ganadas_acum', round(180.0 * v_mes / 12),
    'embudo', public.embudo(v_zona, null));

  return jsonb_build_object(
    'datos_al', v_datos_al, 'anio', v_anio, 'mes', v_mes, 'ant_anio', v_ant_a, 'ant_mes', v_ant_m,
    'dia_habil', v_dht, 'dias_habiles', v_dh,
    'total', v_total, 'pilar', v_pilar,
    'edn', public.desempeno_edn(v_anio, null, v_mes),
    'margen_visible', v_margen, 'desglose_visible', v_desglose)
    || case when v_margen then jsonb_build_object('margen_objetivo', v_obj) else '{}'::jsonb end;  -- D-25
end $$;
revoke execute on function public.tablero_resumen(jsonb) from public, anon;
grant execute on function public.tablero_resumen(jsonb) to authenticated;

-- Desempeño por EDN (D-48): acumulado del año y, si se da p_mes_meta, el mes contra su meta
-- (cuentas nuevas F2 de su zona vs 3, piezas F2 de su zona vs una quinta parte de la meta F2). El EDN solo recibe su renglón.
drop function if exists public.desempeno_edn(int, int);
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
  create temp table if not exists _f2n (idcliente text, anio int, mes int, zona text) on commit drop;
  truncate pg_temp._f2n;
  insert into pg_temp._f2n select * from public._f2_nuevas();
  return (
    select coalesce(jsonb_agg(jsonb_build_object(
      'id', u.id, 'nombre', u.nombre, 'zona', u.zona,
      'interacciones', (select count(*) from public.interacciones i where i.usuario_id = u.id and i.fecha between v_desde and v_hasta),
      'interacciones_semana', (select count(*) from public.interacciones i where i.usuario_id = u.id and i.fecha > current_date - 7),
      'primeros_contactos', (select count(*) from public.interacciones i where i.usuario_id = u.id and i.marca_primer_contacto
                               and i.fecha between v_desde and v_hasta),
      'primeros_contactos_semana', (select count(*) from public.interacciones i where i.usuario_id = u.id and i.marca_primer_contacto
                               and i.fecha > current_date - 7),
      'ganadas', (select count(*) from public._ganadas() g where g.edn_id = u.id and g.primera_compra between v_desde and v_hasta),
      'ganadas_anio', (select count(*) from public._ganadas() g where g.edn_id = u.id and extract(year from g.primera_compra) = p_anio),
      'cuota', 3 * v_meses,
      'llantas_nuevas', (select coalesce(sum(v.unidades), 0) from public._ganadas() g
                         join public.ventas v on v.idcliente = g.cuenta_erp and v.fecha >= g.primera_compra
                         where g.edn_id = u.id and v.linea_negocio = 'LlantaCamion' and v.fecha between v_desde and v_hasta),
      'mes', case when p_mes_meta is not null then jsonb_build_object(
          'cuentas_nuevas', (select count(*) from pg_temp._f2n n where n.zona = u.zona and n.anio = p_anio and n.mes = p_mes_meta),
          'meta_cuentas', (select md.cuentas from public.metas_detalle md where md.tipo = 'edn' and md.clave = u.zona
                             and md.anio = p_anio and md.mes = p_mes_meta),
          'piezas', (select coalesce(sum(f.unidades), 0) from public.v_ventas_fuente f
                     where f.fuente = 'F2' and f.zona = u.zona and f.anio = p_anio and f.mes = p_mes_meta),
          'meta_piezas', (select md.piezas from public.metas_detalle md where md.tipo = 'edn' and md.clave = u.zona
                            and md.anio = p_anio and md.mes = p_mes_meta),
          'cierre', public.cierre_estimado((select coalesce(sum(f.unidades), 0) from public.v_ventas_fuente f
                     where f.fuente = 'F2' and f.zona = u.zona and f.anio = p_anio and f.mes = p_mes_meta), p_anio, p_mes_meta, v_datos_al),
          'cuentas_anio', (select count(*) from pg_temp._f2n n where n.zona = u.zona and n.anio = p_anio)) end
    ) order by u.zona nulls last, u.nombre), '[]')
    from public.perfiles u
    where u.rol = 'edn' and u.activo and (v_rol <> 'edn' or u.id = auth.uid())
      and (u.nombre not like 'PRUEBA%' or v_rol = 'admin' or exists (select 1 from public.perfiles me where me.id = auth.uid() and me.nombre like 'PRUEBA%'))
  );
end $$;
revoke execute on function public.desempeno_edn(int, int, int) from public, anon;
grant execute on function public.desempeno_edn(int, int, int) to authenticated;
