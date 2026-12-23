-- C-03 E7 · Ajustes menores (D-70, D-71, D-78). Idempotente.
-- No cambia renglones de ventas: la zona de las ventas de LOPEZ MATEOS se reasigna después, mes por mes,
-- con recalcular_zonas_sin_ventas() y recalcular_zonas_mes(anio, mes) (ver C-03-produccion.md).

do $$ begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

-- ---------------------------------------------------------------- D-70: LOPEZ MATEOS (Celaya)
-- Región LLYASA, zona BAJ (EDN Omar). En REGIONES la zona regional que corresponde a BAJ es "ZONA BAJIO";
-- la plaza es la de las otras sucursales de Celaya.
insert into public.sucursales (sucursal, ciudad, en_proyecto, zona)
values ('LOPEZ MATEOS', 'Celaya', false, 'BAJ')
on conflict (sucursal) do update set zona = 'BAJ', ciudad = coalesce(public.sucursales.ciudad, excluded.ciudad);

insert into public.regiones (sucursal, region, zona, plaza)
values ('LOPEZ MATEOS', 'LLYASA', 'ZONA BAJIO', 'PLAZA CELAYA')
on conflict (sucursal) do update set region = excluded.region, zona = excluded.zona, plaza = excluded.plaza;

-- ---------------------------------------------------------------- D-71: saldo vencido ≥ $100 (configurable)
insert into public.configuracion (clave, valor, descripcion)
values ('saldo_vencido_minimo', '100', 'D-71: monto mínimo de saldo vencido para marcar "Con saldo vencido" (pesos)')
on conflict (clave) do nothing;

-- La marca deja de ser columna generada (> 0) y la mantiene un disparador con el umbral de configuración.
-- drop expression conserva la columna, sus permisos por columna y las vistas que la usan.
do $$ begin
  if exists (select 1 from information_schema.columns where table_schema = 'public' and table_name = 'clientes'
             and column_name = 'con_saldo_vencido' and is_generated = 'ALWAYS') then
    alter table public.clientes alter column con_saldo_vencido drop expression;
  end if;
end $$;

create or replace function public.saldo_vencido_minimo()
returns numeric
language sql stable security definer
set search_path = public, pg_temp
as $$ select coalesce(public.config_num('saldo_vencido_minimo'), 100) $$;
revoke execute on function public.saldo_vencido_minimo() from public, anon, authenticated;

create or replace function public._marcar_saldo_vencido()
returns trigger
language plpgsql security definer
set search_path = public, pg_temp
as $$
begin
  new.con_saldo_vencido := (coalesce(new.saldo_vencido, 0) > 0 and coalesce(new.saldo_vencido, 0) >= public.saldo_vencido_minimo());
  return new;
end $$;
revoke execute on function public._marcar_saldo_vencido() from public, anon, authenticated;

drop trigger if exists clientes_saldo_vencido on public.clientes;
create trigger clientes_saldo_vencido before insert or update of saldo_vencido on public.clientes
for each row execute function public._marcar_saldo_vencido();

-- Si el admin cambia el umbral, se vuelve a marcar a todos (tabla clientes, no ventas).
create or replace function public._umbral_saldo_cambio()
returns trigger
language plpgsql security definer
set search_path = public, pg_temp
as $$
begin
  if new.clave = 'saldo_vencido_minimo' then
    update public.clientes c set con_saldo_vencido = (coalesce(c.saldo_vencido, 0) > 0 and coalesce(c.saldo_vencido, 0) >= public.saldo_vencido_minimo())
    where c.con_saldo_vencido is distinct from ((coalesce(c.saldo_vencido, 0) > 0 and coalesce(c.saldo_vencido, 0) >= public.saldo_vencido_minimo()));
  end if;
  return null;
end $$;
revoke execute on function public._umbral_saldo_cambio() from public, anon, authenticated;

drop trigger if exists configuracion_saldo_vencido on public.configuracion;
create trigger configuracion_saldo_vencido after insert or update of valor on public.configuracion
for each row execute function public._umbral_saldo_cambio();

update public.clientes c set con_saldo_vencido = (coalesce(c.saldo_vencido, 0) > 0 and coalesce(c.saldo_vencido, 0) >= public.saldo_vencido_minimo())
where c.con_saldo_vencido is distinct from ((coalesce(c.saldo_vencido, 0) > 0 and coalesce(c.saldo_vencido, 0) >= public.saldo_vencido_minimo()));

-- ---------------------------------------------------------------- D-78: comparación por días hábiles
-- Fecha del n-ésimo día hábil del mes (D-40). n ≤ 0: el día anterior al mes (nada entra). n mayor que los
-- días hábiles del mes: el último día del mes.
create or replace function public.fecha_dia_habil(p_anio int, p_mes int, p_n int)
returns date
language sql stable security invoker
set search_path = public, pg_temp
as $$
  select case when coalesce(p_n, 0) <= 0 then make_date(p_anio, p_mes, 1) - 1
    else coalesce(
      (select d::date from generate_series(make_date(p_anio, p_mes, 1),
                                           (make_date(p_anio, p_mes, 1) + interval '1 month - 1 day')::date, interval '1 day') d
       where extract(isodow from d) <> 7 and not exists (select 1 from public.dias_inhabiles i where i.fecha = d::date)
       order by d offset p_n - 1 limit 1),
      (make_date(p_anio, p_mes, 1) + interval '1 month - 1 day')::date) end
$$;
revoke execute on function public.fecha_dia_habil(int, int, int) from public, anon;
grant execute on function public.fecha_dia_habil(int, int, int) to authenticated, service_role;

-- tablero_resumen (0013) con D-78: "clientes" del mes anterior y del mismo mes del año anterior cuentan hasta el
-- mismo día hábil mientras el mes no cierra; "clientes_mes" conserva el mes anterior completo (llantas por cliente).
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
                                                  and x.fecha <= v_lim_ant group by idcliente having sum(unidades) > 0) t))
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
    'comparacion_dias', case when v_abierto then v_dht end,  -- D-78: null = mes cerrado, se compara el mes completo
    'total', v_total, 'pilar', v_pilar,
    'edn', public.desempeno_edn(v_anio, null, v_mes),
    'margen_visible', v_margen, 'desglose_visible', v_desglose)
    || case when v_margen then jsonb_build_object('margen_objetivo', v_obj) else '{}'::jsonb end;  -- D-25
end $$;
revoke execute on function public.tablero_resumen(jsonb) from public, anon;
grant execute on function public.tablero_resumen(jsonb) to authenticated;
