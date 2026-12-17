-- 0011 · Tablero (D-16, D-20, D-23, D-24, D-25) y agenda calculada (C01-E8).
-- Funciones SECURITY DEFINER: filtran por rol/zona dentro y omiten las llaves de margen si el rol no
-- está permitido.

-- Cuentas ganadas (D-14 + P-02): expediente con primera compra y cuenta nueva. Interna.
create or replace function public._ganadas()
returns table (expediente_id uuid, cuenta_id uuid, edn_id uuid, primera_compra date, cuenta_erp text, zona text)
language sql stable security definer
set search_path = public, pg_temp
as $$
  select e.id, e.cuenta_id, e.edn_id, e.primera_compra, public.cuenta_erp_expediente(e.id), c.zona
  from public.expedientes e join public.cuentas c on c.id = e.cuenta_id
  where e.primera_compra is not null and public.es_cuenta_nueva(e.id)
$$;
revoke execute on function public._ganadas() from public, anon, authenticated;

-- Embudo de cuentas nuevas (E6 KPIs y E8). p_zona/p_edn opcionales.
create or replace function public.embudo(p_zona text default null, p_edn uuid default null)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_rol public.rol_usuario := public.rol_actual();
  v_res jsonb;
begin
  if v_rol is null then raise exception 'CRM: sesión no válida'; end if;
  if v_rol = 'edn' then p_edn := auth.uid(); end if;
  select jsonb_build_object(
    'con_interaccion', (select count(distinct k.id) from public.cuentas k
                        where exists (select 1 from public.interacciones i where i.cuenta_id = k.id)
                          and (k.id_crm is null or not exists (
                                select 1 from public.expedientes e where e.cuenta_id = k.id and not public.es_cuenta_nueva(e.id)))
                          and (p_zona is null or k.zona = p_zona) and (p_edn is null or k.edn_id = p_edn)),
    'propuesta', (select count(*) from public.expedientes e join public.cuentas k on k.id = e.cuenta_id
                  where (e.etapa in ('propuesta', 'conexion_ca', 'incorporado')
                         or exists (select 1 from public.expediente_eventos v where v.expediente_id = e.id and v.a = 'propuesta'))
                    and (p_zona is null or k.zona = p_zona) and (p_edn is null or e.edn_id = p_edn)),
    'ganadas', (select count(*) from public._ganadas() g
                where (p_zona is null or g.zona = p_zona) and (p_edn is null or g.edn_id = p_edn)),
    'incorporadas', (select count(*) from public.expedientes e join public.cuentas k on k.id = e.cuenta_id
                     where e.etapa = 'incorporado' and (p_zona is null or k.zona = p_zona) and (p_edn is null or e.edn_id = p_edn)),
    'dias_promedio', (select round(avg(current_date - e.fecha_etapa::date), 1) from public.expedientes e
                      join public.cuentas k on k.id = e.cuenta_id
                      where e.estado = 'activo' and e.etapa <> 'incorporado'
                        and (p_zona is null or k.zona = p_zona) and (p_edn is null or e.edn_id = p_edn)),
    'etapa_lenta', (select jsonb_build_object('etapa', e.etapa, 'dias', round(avg(current_date - e.fecha_etapa::date), 0))
                    from public.expedientes e join public.cuentas k on k.id = e.cuenta_id
                    where e.estado = 'activo' and e.etapa not in ('incorporado')
                      and (p_zona is null or k.zona = p_zona) and (p_edn is null or e.edn_id = p_edn)
                    group by e.etapa order by avg(current_date - e.fecha_etapa::date) desc limit 1),
    'metas', jsonb_build_object('con_interaccion', 500, 'propuesta', 400, 'ganadas', 180)
  ) into v_res;
  return v_res;
end $$;
revoke execute on function public.embudo(text, uuid) from public, anon;
grant execute on function public.embudo(text, uuid) to authenticated;

-- Último mes con ventas cargadas.
create or replace function public.periodo_datos()
returns jsonb
language sql stable security definer
set search_path = public, pg_temp
as $$
  select case when public.rol_actual() is null then null else
    jsonb_build_object('datos_al', max(fecha), 'anio', extract(year from max(fecha))::int,
                       'mes', extract(month from max(fecha))::int,
                       'meses', (select coalesce(jsonb_agg(jsonb_build_object('anio', anio, 'mes', mes) order by anio desc, mes desc), '[]')
                                 from (select distinct anio, mes from public.ventas) m)) end
  from public.ventas
$$;
revoke execute on function public.periodo_datos() from public, anon;
grant execute on function public.periodo_datos() to authenticated;

-- Tablero general (D-38). p: {anio, mes, plaza, sucursal, zona, subsegmento}
-- Dos niveles:
--   total: Llanta Camión de TODOS los segmentos contra la meta (D-20). No filtra por segmento ni subsegmento.
--   pilar: Proyecto Pilar 1 = TYCMORS en subsegmentos con cuenta_meta. No se compara contra la meta de 9,000.
-- Margen solo para roles con margen (D-25); desglose por segmento solo para admin, direccion, comercial y puente.
create or replace function public.tablero_resumen(p jsonb default '{}'::jsonb)
returns jsonb
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  v_rol     public.rol_usuario := public.rol_actual();
  v_margen  boolean := public.es_rol_margen();
  v_desglose boolean := coalesce(public.rol_actual() in ('admin', 'direccion', 'comercial', 'puente'), false);
  v_anio    int := nullif(p->>'anio', '')::int;
  v_mes     int := nullif(p->>'mes', '')::int;
  v_plaza   text := nullif(p->>'plaza', '');
  v_suc     text := nullif(p->>'sucursal', '');
  v_zona    text := nullif(p->>'zona', '');
  v_sub     text := nullif(p->>'subsegmento', '');
  v_ant_a   int; v_ant_m int;
  v_datos_al date;
  v_total   jsonb;
  v_pilar   jsonb;
begin
  if v_rol is null then raise exception 'CRM: sesión no válida'; end if;
  if v_rol = 'edn' then
    v_zona := public.zona_actual();
    if v_zona is null then
      return jsonb_build_object('zona_sin_asignar', true);
    end if;
  end if;
  select max(fecha) into v_datos_al from public.ventas;
  if v_datos_al is null then
    return jsonb_build_object('sin_datos', true);
  end if;
  if v_anio is null or v_mes is null then
    v_anio := extract(year from v_datos_al); v_mes := extract(month from v_datos_al);
  end if;
  v_ant_a := case when v_mes = 1 then v_anio - 1 else v_anio end;
  v_ant_m := case when v_mes = 1 then 12 else v_mes - 1 end;

  -- Llanta Camión de todos los segmentos, con filtros de lugar (plaza, sucursal, zona).
  create temporary table if not exists _t (anio int, mes int, idcliente text, segmento text, subsegmento text,
    unidades numeric, venta numeric, utilidad numeric, mezcla text, pilar boolean) on commit drop;
  truncate pg_temp._t;
  insert into pg_temp._t
  select v.anio, v.mes, v.idcliente, coalesce(v.segmento, 'SIN SEGMENTO'), v.subsegmento, coalesce(v.unidades, 0),
         coalesce(v.venta, 0), coalesce(v.utilidad_bruta, 0), coalesce(pr.mezcla, 'SIN_DATO'),
         (v.segmento = 'TYCMORS' and coalesce(s.cuenta_meta, false))
  from public.ventas v
  left join public.subsegmentos s on s.subsegmento = v.subsegmento
  left join public.sucursales su on su.sucursal = v.sucursal
  left join public.productos pr on pr.prod_abrev = v.producto
  where v.linea_negocio = 'LlantaCamion'
    and (v_plaza is null or public.normalizar(su.ciudad) = public.normalizar(v_plaza))
    and (v_suc is null or v.sucursal = v_suc)
    and (v_zona is null or v.zona = v_zona);

  -- Proyecto Pilar 1 (con el filtro de subsegmento).
  create temporary table if not exists _u (anio int, mes int, idcliente text, subsegmento text, unidades numeric,
    venta numeric, utilidad numeric, mezcla text) on commit drop;
  truncate pg_temp._u;
  insert into pg_temp._u
  select anio, mes, idcliente, subsegmento, unidades, venta, utilidad, mezcla from pg_temp._t
  where pilar and (v_sub is null or subsegmento = v_sub);

  -- ===================== Nivel 1: Llanta Camión total
  v_total := jsonb_build_object(
    'meta_mes', (select llantas_meta from public.metas where anio = v_anio and mes = v_mes),
    'kpi', (select jsonb_build_object('llantas', coalesce(sum(unidades), 0), 'venta', coalesce(sum(venta), 0),
                'clientes', (select count(*) from (select idcliente from pg_temp._t x where x.anio = v_anio and x.mes = v_mes
                                                  group by idcliente having sum(unidades) > 0) t))
              || case when v_margen then jsonb_build_object('margen_pct',
                   case when sum(venta) > 0 then round(100 * sum(utilidad) / sum(venta), 1) end) else '{}'::jsonb end
            from pg_temp._t where anio = v_anio and mes = v_mes),
    'anterior', (select jsonb_build_object('llantas', coalesce(sum(unidades), 0),
                'clientes', (select count(*) from (select idcliente from pg_temp._t x where x.anio = v_ant_a and x.mes = v_ant_m
                                                  group by idcliente having sum(unidades) > 0) t))
              || case when v_margen then jsonb_build_object('margen_pct',
                   case when sum(venta) > 0 then round(100 * sum(utilidad) / sum(venta), 1) end) else '{}'::jsonb end
            from pg_temp._t where anio = v_ant_a and mes = v_ant_m),
    -- El histórico mensual (ventas_hist_mensual) solo trae el universo del Pilar 1, así que el total usa
    -- únicamente los meses con venta detallada; los demás meses no se inventan (salen sin dato).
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
    'serie', (
      with diario as (select anio, mes, sum(unidades) as llantas from pg_temp._u group by anio, mes),
      hist as (
        select h.anio, h.mes, sum(coalesce(h.piezas, 0)) as llantas
        from public.ventas_hist_mensual h
        join public.subsegmentos s on s.subsegmento = h.subsegmento and s.cuenta_meta
        left join public.sucursales su on su.sucursal = h.sucursal
        where h.linea_negocio = 'LlantaCamion' and h.anio >= v_anio - 1
          and not exists (select 1 from diario d where d.anio = h.anio and d.mes = h.mes)
          and (v_plaza is null or public.normalizar(su.ciudad) = public.normalizar(v_plaza))
          and (v_suc is null or h.sucursal = v_suc)
          and (v_zona is null or h.zona = v_zona)
          and (v_sub is null or h.subsegmento = v_sub)
        group by h.anio, h.mes),
      meses as (select anio, mes, llantas, 'diario' as fuente from diario
                union all select anio, mes, llantas, 'mensual' from hist)
      select coalesce(jsonb_agg(jsonb_build_object('anio', x.anio, 'mes', x.mes, 'llantas', x.llantas, 'fuente', x.fuente)
               order by x.anio, x.mes), '[]')
      from meses x where (x.anio, x.mes) >= (v_anio - 1, 1)),
    'subsegmentos', (
      with act as (
        select subsegmento, sum(unidades) as llantas, sum(venta) as venta, sum(utilidad) as utilidad,
               sum(unidades) filter (where mezcla = 'HANKOOK') as hk, sum(unidades) filter (where mezcla = 'GOODYEAR') as gy,
               sum(unidades) filter (where mezcla = 'ECONOMICA') as ec, sum(unidades) filter (where mezcla = 'SIN_DATO') as sd
        from pg_temp._u where anio = v_anio and mes = v_mes group by subsegmento),
      cli as (
        select subsegmento, count(*) as clientes from (select subsegmento, idcliente from pg_temp._u where anio = v_anio and mes = v_mes
          group by subsegmento, idcliente having sum(unidades) > 0) t group by subsegmento),
      ant as (select subsegmento, sum(unidades) as llantas from pg_temp._u where anio = v_ant_a and mes = v_ant_m group by subsegmento)
      select coalesce(jsonb_agg(
               jsonb_build_object('subsegmento', s.subsegmento, 'corto', s.corto,
                 'clientes', coalesce(cli.clientes, 0), 'llantas', coalesce(act.llantas, 0),
                 'hankook', act.hk, 'goodyear', act.gy, 'economica', act.ec, 'sin_dato', act.sd,
                 'llantas_ant', ant.llantas)
               || case when v_margen then jsonb_build_object('margen_pct',
                    case when act.venta > 0 then round(100 * act.utilidad / act.venta, 1) end) else '{}'::jsonb end
               order by s.orden), '[]')
      from public.subsegmentos s
      left join act on act.subsegmento = s.subsegmento
      left join cli on cli.subsegmento = s.subsegmento
      left join ant on ant.subsegmento = s.subsegmento
      where s.cuenta_meta and (v_sub is null or s.subsegmento = v_sub)),
    'ganadas_acum', (select count(*) from public._ganadas() g
                     where extract(year from g.primera_compra) = v_anio and (v_zona is null or g.zona = v_zona)),
    'meta_ganadas_acum', round(180.0 * v_mes / 12),
    'embudo', public.embudo(v_zona, null));

  return jsonb_build_object(
    'datos_al', v_datos_al, 'anio', v_anio, 'mes', v_mes, 'ant_anio', v_ant_a, 'ant_mes', v_ant_m,
    'total', v_total, 'pilar', v_pilar,
    'edn', public.desempeno_edn(v_anio, null),
    'margen_visible', v_margen, 'desglose_visible', v_desglose);
end $$;

-- Desempeño por EDN en el año (o en el mes si p_mes): interacciones, primeros contactos, cuentas ganadas,
-- cuota (3 por mes) y llantas de cuentas nuevas. El EDN solo recibe su renglón.
create or replace function public.desempeno_edn(p_anio int, p_mes int default null)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_rol public.rol_usuario := public.rol_actual();
  v_desde date; v_hasta date; v_meses int;
begin
  if v_rol is null then raise exception 'CRM: sesión no válida'; end if;
  if p_mes is null then
    v_desde := make_date(p_anio, 1, 1); v_hasta := make_date(p_anio, 12, 31);
    v_meses := case when p_anio = extract(year from current_date) then extract(month from current_date)::int
                    when p_anio < extract(year from current_date) then 12 else 0 end;
  else
    v_desde := make_date(p_anio, p_mes, 1); v_hasta := (v_desde + interval '1 month - 1 day')::date; v_meses := 1;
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
                         where g.edn_id = u.id and v.linea_negocio = 'LlantaCamion' and v.fecha between v_desde and v_hasta)
    ) order by u.zona nulls last, u.nombre), '[]')
    from public.perfiles u
    where u.rol = 'edn' and u.activo and (v_rol <> 'edn' or u.id = auth.uid())
      and (u.nombre not like 'PRUEBA%' or v_rol = 'admin' or exists (select 1 from public.perfiles me where me.id = auth.uid() and me.nombre like 'PRUEBA%'))
  );
end $$;
revoke execute on function public.desempeno_edn(int, int) from public, anon;
grant execute on function public.desempeno_edn(int, int) to authenticated;
revoke execute on function public.tablero_resumen(jsonb) from public, anon;
grant execute on function public.tablero_resumen(jsonb) to authenticated;

-- Inicio del EDN (E8 §2): mi avance del mes.
create or replace function public.tablero_edn()
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_hoy date := current_date;
  v_mes date := date_trunc('month', current_date)::date;
begin
  if public.rol_actual() is null then raise exception 'CRM: sesión no válida'; end if;
  return jsonb_build_object(
    'zona', public.zona_actual(),
    'zona_nombre', (select z.nombre from public.zonas z where z.zona = public.zona_actual()),
    'ganadas_mes', (select count(*) from public._ganadas() g where g.edn_id = auth.uid() and g.primera_compra >= v_mes),
    'ganadas_anio', (select count(*) from public._ganadas() g where g.edn_id = auth.uid()
                      and extract(year from g.primera_compra) = extract(year from v_hoy)),
    'primeros_contactos_semana', (select count(*) from public.interacciones i where i.usuario_id = auth.uid()
                                   and i.marca_primer_contacto and i.fecha > v_hoy - 7),
    'interacciones_semana', (select count(*) from public.interacciones i where i.usuario_id = auth.uid() and i.fecha > v_hoy - 7),
    'llantas_nuevas_mes', (select coalesce(sum(v.unidades), 0) from public._ganadas() g
                           join public.ventas v on v.idcliente = g.cuenta_erp and v.fecha >= g.primera_compra
                           where g.edn_id = auth.uid() and v.linea_negocio = 'LlantaCamion' and v.fecha >= v_mes),
    'en_conexion', (select jsonb_agg(c.nombre) from public.expedientes e join public.cuentas c on c.id = e.cuenta_id
                    where e.edn_id = auth.uid() and e.etapa = 'conexion_ca' and e.estado = 'activo'),
    'cuota_mes', 3, 'cuota_anio', 36
  );
end $$;
revoke execute on function public.tablero_edn() from public, anon;
grant execute on function public.tablero_edn() to authenticated;

-- ---------------------------------------------------------------- agenda
-- Agenda del EDN (E8). p_usuario: para puente/admin que ven la agenda de un EDN.
create or replace function public.agenda_edn(p_usuario uuid default null)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_rol  public.rol_usuario := public.rol_actual();
  v_u    uuid := coalesce(p_usuario, auth.uid());
  v_zona text;
  v_hoy  date := current_date;
  v_res  jsonb := '[]'::jsonb;
begin
  if v_rol is null then raise exception 'CRM: sesión no válida'; end if;
  if v_u <> auth.uid() and v_rol not in ('puente', 'admin') then
    raise exception 'CRM: No tienes acceso a esta agenda';
  end if;
  select zona into v_zona from public.perfiles where id = v_u;

  with mis_cuentas as (
    select k.* from public.cuentas k
    where k.edn_id = v_u or k.creado_por = v_u
  ), ult as (  -- última interacción por cuenta
    select distinct on (i.cuenta_id) i.*
    from public.interacciones i
    where i.cuenta_id in (select id from mis_cuentas)
    order by i.cuenta_id, i.fecha desc, i.creado_en desc
  ), filas as (
    -- 1) Confirmar presentación con Héctor Real en los próximos 3 días.
    select 1 as prioridad, 'confirmar_presentacion' as tipo, k.id as cuenta_id, k.id_crm, k.prospecto_id, e.id as expediente_id,
           k.nombre, 'Confirmar presentación con Héctor Real' as texto,
           'Confirmar con el cliente la presentación con Héctor Real' as objetivo,
           case when e.pres_fecha = v_hoy then 'hoy' else 'en los próximos 3 días' end as chip, 'ambar' as color,
           e.pres_fecha::text as orden
    from public.expedientes e join mis_cuentas k on k.id = e.cuenta_id
    where e.estado = 'activo' and e.etapa = 'presentacion' and e.pres_resultado = 'agendada'
      and e.pres_fecha between v_hoy and v_hoy + 3
    union all
    -- 2) Pasar a Héctor Real: hay interlocutor y resultado positivo, sin primer contacto.
    select 2, 'pasar_a_hr', k.id, k.id_crm, k.prospecto_id, null, k.nombre, 'Pasar a Héctor Real (ya hay interlocutor)',
           'Marcar "Ya tengo interlocutor: pasar a Héctor Real"', null, null, u.fecha::text
    from mis_cuentas k join ult u on u.cuenta_id = k.id
    left join public.subsegmentos s on s.subsegmento = k.subsegmento
    where u.resultado in ('con_interlocutor_interesado', 'pide_propuesta') and u.contacto_nombre is not null
      and (k.id_crm is not null or coalesce(s.abre_expediente, true))
      and not exists (select 1 from public.expedientes e where e.cuenta_id = k.id and e.estado <> 'perdido')
    union all
    -- 3) Compromisos de hoy o vencidos.
    select 3, 'compromiso', k.id, k.id_crm, k.prospecto_id, null, k.nombre,
           case when u.siguiente_fecha < v_hoy then 'Compromiso vencido' else 'Compromiso de hoy' end
             || coalesce(' · ' || u.siguiente_paso, ''),
           coalesce(u.siguiente_paso, 'Cumplir el compromiso'),
           case when u.siguiente_fecha < v_hoy then 'vencido ' || to_char(u.siguiente_fecha, 'DD/MM') else 'hoy' end,
           case when u.siguiente_fecha < v_hoy then 'rojo' else 'ambar' end, u.siguiente_fecha::text
    from mis_cuentas k join ult u on u.cuenta_id = k.id
    where u.siguiente_fecha is not null and u.siguiente_fecha <= v_hoy
    union all
    -- 4) Sin siguiente paso y última interacción hace más de 7 días.
    select 4, 'sin_seguimiento', k.id, k.id_crm, k.prospecto_id, null, k.nombre, 'Sin siguiente paso desde hace ' || (v_hoy - u.fecha) || ' días',
           'Definir el siguiente paso con el cliente', null, null, u.fecha::text
    from mis_cuentas k join ult u on u.cuenta_id = k.id
    where u.fecha < v_hoy - 7 and u.siguiente_fecha is null and coalesce(trim(u.siguiente_paso), '') = ''
      and u.resultado <> 'no_le_interesa'
      and not exists (select 1 from public.expedientes e where e.cuenta_id = k.id and e.estado = 'activo' and e.etapa <> 'por_tomar')
  )
  select coalesce(jsonb_agg(to_jsonb(f) order by f.prioridad, f.orden), '[]') into v_res from filas f;

  if v_zona is not null then
    -- 5) Recuperar clientes de su zona con caída (< 60% vs año anterior), mayor venta primero.
    v_res := v_res || coalesce((
      select jsonb_agg(x order by (x->>'venta_ly')::numeric desc) from (
        select jsonb_build_object('prioridad', 5, 'tipo', 'caida', 'cuenta_id', k.id, 'id_crm', c.id_crm, 'prospecto_id', null,
                 'expediente_id', null, 'nombre', c.cliente, 'texto', 'Recuperar cliente con caída',
                 'objetivo', 'Entender por qué bajó su compra y recuperar el volumen',
                 'chip', 'compra ' || cd.pct || '% vs año anterior', 'color', 'rojo',
                 'con_saldo_vencido', c.con_saldo_vencido, 'venta_ly', cd.venta_ly) as x
        from public._caida_clientes() cd
        join lateral (select * from public.clientes c2 where c2.cuenta = cd.idcliente and c2.zona = v_zona
                      order by c2.id_crm limit 1) c on true
        join public.subsegmentos s on s.subsegmento = c.subsegmento and s.cuenta_meta
        left join public.cuentas k on k.id_crm = c.id_crm
        where cd.pct < 60
          and not exists (select 1 from public.interacciones i where i.cuenta_id = k.id and i.fecha > v_hoy - 30)
        order by cd.venta_ly desc limit 10) t), '[]'::jsonb);
    -- 6) Primer acercamiento a prospectos del Top de su zona sin interacción.
    v_res := v_res || coalesce((
      select jsonb_agg(x order by (x->>'orden_sub')::int, (x->>'lugar')::int nulls last) from (
        select jsonb_build_object('prioridad', 6, 'tipo', 'top', 'cuenta_id', k.id, 'id_crm', null, 'prospecto_id', p.id,
                 'expediente_id', null, 'nombre', p.empresa, 'texto', 'Primer acercamiento · lista objetivo',
                 'objetivo', 'Conseguir a quien decide la compra y los datos básicos',
                 'chip', s.corto, 'color', 'gris', 'orden_sub', s.orden, 'lugar', p.lugar_top) as x
        from public.prospectos p
        join public.subsegmentos s on s.subsegmento = p.subsegmento_estimado
        left join public.cuentas k on k.prospecto_id = p.id
        where p.en_top and p.zona = v_zona and coalesce(p.tipo, '') <> 'Cliente activo'
          and not exists (select 1 from public.interacciones i where i.cuenta_id = k.id)
        order by s.orden, p.lugar_top nulls last limit 10) t), '[]'::jsonb);
  end if;

  return jsonb_build_object('zona_sin_asignar', v_zona is null, 'filas', v_res,
                            'usuario', (select nombre from public.perfiles where id = v_u));
end $$;
revoke execute on function public.agenda_edn(uuid) from public, anon;
grant execute on function public.agenda_edn(uuid) to authenticated;

-- Agenda de Héctor Real (E8).
create or replace function public.agenda_puente()
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_hoy date := current_date;
  v_res jsonb;
begin
  if public.rol_actual() is null or public.rol_actual() not in ('puente', 'admin') then
    raise exception 'CRM: No tienes acceso a esta agenda';
  end if;
  with ex as (
    select e.*, c.nombre, c.subsegmento, s.corto, (select p.nombre from public.perfiles p where p.id = e.edn_id) as edn,
           (current_date - e.fecha_etapa::date) as dias,
           public.faltantes_expediente(e) as faltan_arr
    from public.expedientes e join public.cuentas c on c.id = e.cuenta_id
    left join public.subsegmentos s on s.subsegmento = c.subsegmento
    where e.estado = 'activo'
  ), filas as (
    select 1 as prioridad, 'tomar' as tipo, id as expediente_id, nombre, corto, edn,
           case when dias = 0 then 'desde hoy' when dias = 1 then 'esperando 1 día' else 'esperando ' || dias || ' días' end as detalle, 'Tomar' as accion, dias as orden, null::text as faltan
    from ex where etapa = 'por_tomar'
    union all
    select 2, 'presentacion', id, nombre, corto, edn,
           case when pres_fecha < v_hoy then 'resultado sin registrar · ' || to_char(pres_fecha, 'DD/MM')
                when pres_fecha = v_hoy then 'hoy' else 'mañana' end || coalesce(' · ' || case pres_medio when 'presencial' then 'Presencial' when 'whatsapp' then 'WhatsApp' when 'llamada' then 'Llamada' when 'reunion_linea' then 'Reunión en línea' end, ''),
           'Abrir', -(v_hoy - pres_fecha), null
    from ex where etapa = 'presentacion' and pres_resultado = 'agendada' and pres_fecha <= v_hoy + 1
    union all
    select 3, 'agendar', id, nombre, corto, edn, case pres_resultado when 'reagendar' then 'Reagendar' when 'agendada' then 'Agendada' else 'Por agendar' end, 'Agendar', dias, null
    from ex where etapa = 'presentacion' and coalesce(pres_resultado, 'por_agendar') in ('por_agendar', 'reagendar')
    union all
    select 4, 'conectar', id, nombre, corto, edn,
           case when ca_validacion = 'regresada' then 'regresada por el CA: ' || coalesce(ca_motivo_regreso, '')
                else 'ganada · ' || coalesce(prop_volumen_mes::text || ' llantas/mes', '') end,
           'Preparar entrega', dias, null
    from ex where (etapa = 'conexion_ca' and (ca_validacion is null or ca_validacion = 'regresada'))
               or (etapa = 'propuesta' and prop_estatus = 'ganada')
    union all
    select 5, 'propuesta', id, nombre, corto, edn,
           case prop_estatus when 'en_negociacion' then 'En negociación' when 'cotizacion_enviada' then 'Cotización enviada' else 'Sin estatus' end
             || coalesce(' · ' || prop_volumen_mes || ' llantas', '') || ' · ' || (current_date - coalesce(prop_estatus_en, fecha_etapa)::date) || ' días',
           'Abrir', (current_date - coalesce(prop_estatus_en, fecha_etapa)::date), null
    from ex where etapa = 'propuesta' and coalesce(prop_estatus::text, '') <> 'ganada'
    union all
    select 6, 'inteligencia', id, nombre, corto, edn, 'falta: ' || array_to_string(faltan_arr, ', '),
           'Completar', dias, array_to_string(faltan_arr, ', ')
    from ex where etapa = 'inteligencia' and array_length(faltan_arr, 1) > 0
    union all
    select 8, 'sin_compra', id, nombre, corto, edn, 'entregado ' || to_char(ca_entregado_en, 'DD/MM') || ' · sin compra', 'Abrir',
           (current_date - ca_entregado_en::date), null
    from ex where ca_validacion = 'aceptada' and primera_compra is null and ca_entregado_en < now() - interval '45 days'
  )
  select jsonb_build_object(
    'filas', coalesce((select jsonb_agg(to_jsonb(f) order by f.prioridad, f.orden desc) from filas f), '[]'),
    'negociaciones', coalesce((select jsonb_agg(jsonb_build_object('id', n.id, 'cliente', n.cliente_texto,
                       'volumen', n.volumen_llantas, 'estatus', n.estatus, 'dias', current_date - n.ultimo_movimiento::date,
                       'responsable', (select p.nombre from public.perfiles p where p.id = n.responsable_id))
                       order by n.ultimo_movimiento)
                     from public.negociaciones n
                     where n.estatus in ('cotizacion_enviada', 'en_negociacion')
                       and n.ultimo_movimiento < now() - interval '5 days'
                       and (n.responsable_id = auth.uid() or public.rol_actual() = 'admin'
                            or n.responsable_id in (select id from public.perfiles where rol = 'puente'))), '[]')
  ) into v_res;
  return v_res;
end $$;
revoke execute on function public.agenda_puente() from public, anon;
grant execute on function public.agenda_puente() to authenticated;

-- "Todo el equipo": 3 primeras tareas de cada EDN (puente y admin).
create or replace function public.agenda_equipo()
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
begin
  if public.rol_actual() is null or public.rol_actual() not in ('puente', 'admin') then
    raise exception 'CRM: No tienes acceso a esta agenda';
  end if;
  return (select coalesce(jsonb_agg(jsonb_build_object('id', p.id, 'nombre', p.nombre, 'zona', p.zona,
            'filas', (select coalesce(jsonb_agg(f), '[]') from (
                        select f from jsonb_array_elements(public.agenda_edn(p.id)->'filas') f limit 3) t))
            order by p.zona nulls last, p.nombre), '[]')
          from public.perfiles p where p.rol = 'edn' and p.activo
            -- Los EDN PRUEBA_ solo los ven admin y los usuarios de prueba (mismo criterio que desempeno_edn).
            and (p.nombre not like 'PRUEBA%' or public.rol_actual() = 'admin'
                 or exists (select 1 from public.perfiles me where me.id = auth.uid() and me.nombre like 'PRUEBA%')));
end $$;
revoke execute on function public.agenda_equipo() from public, anon;
grant execute on function public.agenda_equipo() to authenticated;
