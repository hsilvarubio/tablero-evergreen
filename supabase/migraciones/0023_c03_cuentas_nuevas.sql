-- C03-E2 · Cuentas nuevas y recuperables, filtro de parque, F2/F3 y crédito al EDN por Abreviacion (D-62 a D-67).
-- Sustituye la regla de cuenta nueva de C-02 (T-12, _f2_nuevas por zona). Las piezas no cambian de fuente (D-45):
-- solo cambia qué clientes cuentan como cuenta nueva/recuperable y a qué EDN se le acreditan.
-- Idempotente. No recorre ventas completo: cada cálculo es de un mes (índice ventas_lc_cubre_idx) y la última
-- compra previa se busca por cliente (ventas_lc_cliente_fecha_idx). Pegar en el SQL Editor como UTF-8.

do $$
begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

-- ---------------------------------------------------------------- configuración
insert into public.configuracion (clave, valor, descripcion) values
  ('parque_minimo_cuentas_medianas', '20', 'CUENTAS MEDIANAS O REGIONALES cuentan como cuenta nueva solo con parque vehicular mayor a esto (D-64)'),
  ('meses_recuperable', '13', 'Meses desde la última compra de Llanta Camión para que un cliente sea recuperable (D-63)'),
  ('credito_edn_interaccion_posterior', '2026-12', 'Meses (AAAA-MM, separados por coma) en que vale una interacción del EDN posterior a la venta dentro del mismo mes (D-66)')
on conflict (clave) do nothing;

-- ---------------------------------------------------------------- Abreviacion → EDN (D-67)
-- Siembra solo lo que coincide sin ambigüedad con un EDN de usuarios.csv. En desarrollo no hay EDN reales y no
-- inserta nada; en producción liga EDSOTO con Edgar Soto. ESOTO y los demás quedan para que el Orquestador los
-- confirme en Admin (ve docs/reportes/C-03.md).
insert into public.edn_abreviacion (abreviacion, perfil_id)
select x.abreviacion, p.id
from (values ('EDSOTO', 'edgar soto')) x (abreviacion, nombre)
join public.perfiles p on public.normalizar(p.nombre) = public.normalizar(x.nombre) and p.rol = 'edn'
where (select count(*) from public.perfiles q where public.normalizar(q.nombre) = public.normalizar(x.nombre) and q.rol = 'edn') = 1
on conflict (abreviacion) do nothing;

-- ---------------------------------------------------------------- regla de un mes
-- Un renglón por cliente (idcliente del ERP) que no es base y compró en el mes Llanta Camión TYCMORS de un
-- subsegmento de la meta con piezas netas > 0. cuenta = cuenta para F2/F3 de la empresa; edn_id = EDN al que se
-- le acredita (null con motivo_edn si no). Los que no cuentan traen motivo (para "no cuentan", E3).
create or replace function public._cuentas_nuevas_mes(p_anio int, p_mes int)
returns table (
  anio int, mes int, idcliente text, tipo text, fuente text, sucursal text, zona text, subsegmento text,
  piezas numeric, primera_compra date, ultima_previa date, parque numeric, id_crm text, cliente text,
  abreviacion text, edn_id uuid, interaccion_fecha date, cuenta boolean, motivo text, motivo_edn text)
language sql stable security definer
set search_path = public, pg_temp
as $$
  with par as (
    select make_date(p_anio, p_mes, 1) as ini,
           coalesce(public.config_num('parque_minimo_cuentas_medianas'), 20) as parque_min,
           coalesce(public.config_num('meses_recuperable'), 13)::int as meses_rec,
           exists (select 1 from public.configuracion c, unnest(string_to_array(c.valor, ',')) m
                   where c.clave = 'credito_edn_interaccion_posterior' and trim(m) = to_char(make_date(p_anio, p_mes, 1), 'YYYY-MM')) as posterior
  ),
  v as (
    select v.idcliente, v.fecha, v.sucursal, v.subsegmento, coalesce(v.unidades, 0) as u,
           upper(trim(r.region)) in ('ORIENTE', 'GUADALAJARA') as f3
    from public.ventas v
    join public.subsegmentos s on s.subsegmento = v.subsegmento and s.cuenta_meta
    left join public.regiones r on r.sucursal = v.sucursal
    where v.linea_negocio = 'LlantaCamion' and v.anio = p_anio and v.mes = p_mes and v.segmento = 'TYCMORS'
      and not exists (select 1 from public.cuentas_base b where b.idcliente = v.idcliente)
  ),
  cand as (
    select v.idcliente, sum(v.u) as piezas_total,
           sum(v.u) filter (where v.subsegmento <> 'CUENTAS MEDIANAS O REGIONALES') as piezas_no_cmr,
           min(v.fecha) filter (where v.u > 0) as primera
    from v group by v.idcliente having sum(v.u) > 0
  ),
  c1 as (
    select c.*, pv.sucursal as suc, pv.subsegmento as subseg, pv.f3 as es_f3,
           (select sum(w.u) from v w where w.idcliente = c.idcliente and w.f3 is not distinct from pv.f3) as piezas,
           (select max(make_date(x.anio, x.mes, 1)) from (
              select w.anio, w.mes from public.ventas w
              where w.idcliente = c.idcliente and w.linea_negocio = 'LlantaCamion' and w.fecha < (select ini from par)
              group by w.anio, w.mes having sum(coalesce(w.unidades, 0)) > 0) x) as ultima,
           (select max(k.parque_vehicular) from public.clientes k where k.cuenta = c.idcliente) as parque,
           (select min(k.zona) from public.clientes k where k.cuenta = c.idcliente) as zona,
           -- Ficha del CRM: la que tiene Abreviacion con EDN; si ninguna, la que tiene Abreviacion; si no, la menor.
           (select k.id_crm from public.clientes k where k.cuenta = c.idcliente
            order by (public.edn_de_abreviacion(k.abreviacion) is null), (nullif(trim(k.abreviacion), '') is null), k.id_crm
            limit 1) as id_crm
    from cand c
    -- La venta de la primera compra decide sucursal, subsegmento y fuente (D-65).
    cross join lateral (select v.sucursal, v.subsegmento, v.f3 from v where v.idcliente = c.idcliente and v.u > 0
                        order by v.fecha, v.u desc, v.sucursal limit 1) pv
  ),
  c2 as (
    select c.*, k.cliente, nullif(upper(trim(k.abreviacion)), '') as abrev, public.edn_de_abreviacion(k.abreviacion) as edn,
           case when c.ultima is null then 'nueva'
                when (p_anio * 12 + p_mes) - (extract(year from c.ultima) * 12 + extract(month from c.ultima)) >= (select meses_rec from par)
                  then 'recuperable' end as tipo
    from c1 c left join public.clientes k on k.id_crm = c.id_crm
  ),
  c3 as (
    select c.*,
           -- Motivos en lenguaje de negocio (D-69).
           case when c.tipo is null then 'Compró Llanta Camión en los últimos ' || (select meses_rec from par) - 1 || ' meses'
                when coalesce(c.piezas_no_cmr, 0) <= 0 and coalesce(c.parque, 0) <= (select parque_min from par)
                  then case when coalesce(c.parque, 0) = 0 then 'Cuenta mediana sin dato de parque vehicular'
                            else 'Parque vehicular de ' || trim(to_char((select parque_min from par), 'FM999990')) || ' o menos ('
                                 || trim(to_char(c.parque, 'FM999990')) || ')' end end as motivo,
           (select max(i.fecha) from public.interacciones i
            join public.cuentas q on q.id = i.cuenta_id
            join public.clientes k on k.id_crm = q.id_crm and k.cuenta = c.idcliente
            where i.usuario_id = c.edn and c.edn is not null
              and (i.fecha <= c.primera
                   or ((select posterior from par) and i.fecha >= (select ini from par)
                       and i.fecha < ((select ini from par) + interval '1 month')))) as inter
    from c2 c
  )
  select p_anio, p_mes, c.idcliente, coalesce(c.tipo, 'no_cuenta'), case when coalesce(c.es_f3, false) then 'F3' else 'F2' end,
         c.suc, c.zona, c.subseg, c.piezas, c.primera, c.ultima, c.parque, c.id_crm, c.cliente,
         c.abrev,
         case when c.motivo is null and c.inter is not null then c.edn end,
         case when c.motivo is null then c.inter end,
         c.motivo is null, c.motivo,
         case when c.motivo is not null then null
              when c.abrev is null then 'Sin EDN asignado'
              when c.edn is null then 'Sin EDN asignado (Abreviacion ' || c.abrev || ' sin EDN)'
              when c.inter is null then 'Sin interacción del EDN antes de la compra' ||
                   case when (select posterior from par) then ' ni dentro del mes' else '' end end
  from c3 c
$$;
revoke execute on function public._cuentas_nuevas_mes(int, int) from public, anon, authenticated;


-- Varios meses (Año): mes por mes, solo los que tienen ventas.
-- Al reaplicar en desarrollo: las vistas de analitica (0032) dependen de estas funciones. 0032 las rehace.
drop view if exists analitica.fuentes_mes, analitica.cuentas_nuevas_mes, analitica.ventas;
drop function if exists public._cuentas_nuevas_rango(date, date);
create or replace function public._cuentas_nuevas_rango(p_desde date, p_hasta date)
returns table (
  anio int, mes int, idcliente text, tipo text, fuente text, sucursal text, zona text, subsegmento text,
  piezas numeric, primera_compra date, ultima_previa date, parque numeric, id_crm text, cliente text,
  abreviacion text, edn_id uuid, interaccion_fecha date, cuenta boolean, motivo text, motivo_edn text)
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare m date;
begin
  -- returns table: las columnas de salida no chocan con los alias porque todo va calificado.
  for m in select g::date from generate_series(date_trunc('month', p_desde), date_trunc('month', p_hasta), interval '1 month') g
  loop
    continue when not exists (select 1 from public.ventas v where v.anio = extract(year from m)::int and v.mes = extract(month from m)::int);
    return query select * from public._cuentas_nuevas_mes(extract(year from m)::int, extract(month from m)::int);
  end loop;
end $$;
revoke execute on function public._cuentas_nuevas_rango(date, date) from public, anon, authenticated;

-- Inicio de la medición de cuentas nuevas en un año: enero o fecha_corte_base si es posterior (dic 2026).
create or replace function public._inicio_cuentas(p_anio int)
returns date
language sql stable security definer
set search_path = public, pg_temp
as $$ select greatest(coalesce(public.config_fecha('fecha_corte_base'), date '2026-12-01'), make_date(p_anio, 1, 1)) $$;
revoke execute on function public._inicio_cuentas(int) from public, anon, authenticated;

-- Piezas de un EDN en el mes (D-66): las de F2 y F3 de los clientes que se le acreditaron como cuenta nueva o
-- recuperable desde el inicio de la medición (fecha_corte_base) hasta ese mes.
create or replace function public._piezas_edn(p_edn uuid, p_anio int, p_mes int)
returns numeric
language sql stable security definer
set search_path = public, pg_temp
as $$
  select coalesce(sum(f.unidades), 0) from public.v_ventas_fuente f
  where f.anio = p_anio and f.mes = p_mes and f.fuente in ('F2', 'F3')
    and f.idcliente in (select n.idcliente from public._cuentas_nuevas_rango(public._inicio_cuentas(p_anio), make_date(p_anio, p_mes, 1)) n
                        where n.edn_id = p_edn)
$$;
revoke execute on function public._piezas_edn(uuid, int, int) from public, anon, authenticated;

-- Compatibilidad: cuentas F2 que cuentan, desde fecha_corte_base (ya no se usa en el tablero; queda para consultas).
create or replace function public._f2_nuevas()
returns table (idcliente text, anio int, mes int, zona text)
language sql stable security definer
set search_path = public, pg_temp
as $$
  select n.idcliente, n.anio, n.mes, n.zona
  from public._cuentas_nuevas_rango(coalesce(public.config_fecha('fecha_corte_base'), date '2026-12-01'),
                                    (select max(fecha) from public.ventas)) n
  where n.fuente = 'F2' and n.cuenta
$$;
revoke execute on function public._f2_nuevas() from public, anon, authenticated;

-- ---------------------------------------------------------------- tablero (copia de 0021 con cuentas nuevas F2/F3 de E2)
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
  create temp table if not exists _cn on commit drop as select * from public._cuentas_nuevas_mes(2000, 1) limit 0;
  truncate pg_temp._cn;
  insert into pg_temp._cn select * from public._cuentas_nuevas_mes(v_anio, v_mes);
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
                          where n.fuente = fu.fuente and n.cuenta and (v_zona is null or n.zona = v_zona)) end,
      'cuentas_recuperables', case when fu.fuente in ('F2', 'F3') then (select count(*) from pg_temp._cn n
                          where n.fuente = fu.fuente and n.cuenta and n.tipo = 'recuperable' and (v_zona is null or n.zona = v_zona)) end,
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

-- ---------------------------------------------------------------- inicio del EDN (copia de 0014): cuentas y piezas acreditadas (D-66)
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
  -- Un solo cálculo del año (mes por mes) para cuentas del mes, del año y piezas.
  create temp table if not exists _cnx on commit drop as select * from public._cuentas_nuevas_mes(2000, 1) limit 0;
  truncate pg_temp._cnx;
  insert into pg_temp._cnx select * from public._cuentas_nuevas_rango(public._inicio_cuentas(v_a), make_date(v_a, v_m, 1)) x
  where x.edn_id = auth.uid();
  select coalesce(sum(f.unidades), 0) into v_piezas from public.v_ventas_fuente f
  where f.anio = v_a and f.mes = v_m and f.fuente in ('F2', 'F3') and f.idcliente in (select idcliente from pg_temp._cnx);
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
    'cuentas_anio', (select count(*) from pg_temp._cnx),
    'cuota_anio', coalesce(public.config_num('cuentas_edn_mes')::int, 3) * 12,
    'ganadas_mes', (select count(*) from public._ganadas() g where g.edn_id = auth.uid() and g.primera_compra >= date_trunc('month', v_hoy)::date),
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

-- ---------------------------------------------------------------- Desempeño por EDN (copia de 0013): acreditadas por EDN (D-66)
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
  -- D-66: cuentas nuevas/recuperables acreditadas a cada EDN (Abreviacion + interacción), del año hasta el mes meta.
  create temp table if not exists _cne on commit drop as select * from public._cuentas_nuevas_mes(2000, 1) limit 0;
  truncate pg_temp._cne;
  if p_mes_meta is not null then
    insert into pg_temp._cne select * from public._cuentas_nuevas_rango(public._inicio_cuentas(p_anio), make_date(p_anio, p_mes_meta, 1)) x
    where x.edn_id is not null;
  end if;
  -- Piezas del mes de las cuentas acreditadas a cada EDN (desde el inicio de la medición), en un solo paso.
  create temp table if not exists _pze (edn_id uuid primary key, piezas numeric) on commit drop;
  truncate pg_temp._pze;
  if p_mes_meta is not null then
    insert into pg_temp._pze
    select n.edn_id, coalesce(sum(f.unidades), 0)
    from (select distinct edn_id, idcliente from pg_temp._cne) n
    join public.v_ventas_fuente f on f.idcliente = n.idcliente and f.anio = p_anio and f.mes = p_mes_meta and f.fuente in ('F2', 'F3')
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
      'ganadas', (select count(*) from public._ganadas() g where g.edn_id = u.id and g.primera_compra between v_desde and v_hasta),
      'ganadas_anio', (select count(*) from public._ganadas() g where g.edn_id = u.id and extract(year from g.primera_compra) = p_anio),
      'cuota', 3 * v_meses,
      'llantas_nuevas', (select coalesce(sum(v.unidades), 0) from public._ganadas() g
                         join public.ventas v on v.idcliente = g.cuenta_erp and v.fecha >= g.primera_compra
                         where g.edn_id = u.id and v.linea_negocio = 'LlantaCamion' and v.fecha between v_desde and v_hasta),
      'mes', case when p_mes_meta is not null then jsonb_build_object(
          'cuentas_nuevas', (select count(*) from pg_temp._cne n where n.edn_id = u.id and n.anio = p_anio and n.mes = p_mes_meta),
          'meta_cuentas', (select md.cuentas from public.metas_detalle md where md.tipo = 'edn' and md.clave = u.zona
                             and md.anio = p_anio and md.mes = p_mes_meta),
          'piezas', coalesce((select z.piezas from pg_temp._pze z where z.edn_id = u.id), 0),
          'meta_piezas', (select md.piezas from public.metas_detalle md where md.tipo = 'edn' and md.clave = u.zona
                            and md.anio = p_anio and md.mes = p_mes_meta),
          'cierre', public.cierre_estimado(coalesce((select z.piezas from pg_temp._pze z where z.edn_id = u.id), 0), p_anio, p_mes_meta, v_datos_al),
          'cuentas_anio', (select count(*) from pg_temp._cne n where n.edn_id = u.id)) end
    ) order by u.zona nulls last, u.nombre), '[]')
    from public.perfiles u
    where u.rol = 'edn' and u.activo and (v_rol <> 'edn' or u.id = auth.uid())
      and (u.nombre not like 'PRUEBA%' or v_rol = 'admin' or exists (select 1 from public.perfiles me where me.id = auth.uid() and me.nombre like 'PRUEBA%'))
  );
end $$;
revoke execute on function public.desempeno_edn(int, int, int) from public, anon;
grant execute on function public.desempeno_edn(int, int, int) to authenticated;
