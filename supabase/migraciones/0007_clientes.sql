-- 0007 · Clientes y prospectos (C01-E4): búsqueda, situación y ficha.
-- Funciones SECURITY DEFINER: aplican dentro el filtro por rol y zona (igual que RLS) y omiten
-- las llaves de margen y saldo si el rol no está permitido (D-25, T-02).

-- Escapa % y _ para búsquedas con LIKE/ILIKE: "PRUEBA_" busca el guion bajo literal (galería C-01).
create or replace function public.escapar_like(t text)
returns text language sql immutable set search_path = public, pg_temp
as $$ select replace(replace(replace(t, '\', '\\'), '%', '\%'), '_', '\_') $$;
revoke execute on function public.escapar_like(text) from public, anon;
grant execute on function public.escapar_like(text) to authenticated, service_role;

create or replace function public.es_rol_margen()
returns boolean
language sql stable security definer
set search_path = public, pg_temp
as $$
  select coalesce(public.rol_actual() in ('admin', 'direccion', 'comercial', 'puente'), false)
$$;
revoke execute on function public.es_rol_margen() from public, anon;
grant execute on function public.es_rol_margen() to authenticated;

-- Caída por cliente: venta enero–corte del año en curso vs mismo periodo del año anterior.
-- Corte = último mes con datos en ventas_hist_mensual del año en curso.
create or replace function public._caida_clientes()
returns table (idcliente text, venta_ty numeric, venta_ly numeric, pct numeric)
language sql stable security definer
set search_path = public, pg_temp
as $$
  with corte as (
    select max(anio) as anio from public.ventas_hist_mensual
  ), mes_corte as (
    select max(h.mes) as mes from public.ventas_hist_mensual h, corte where h.anio = corte.anio
  ), base as (
    select h.idcliente,
           sum(case when h.anio = c.anio then h.venta else 0 end) as ty,
           sum(case when h.anio = c.anio - 1 then h.venta else 0 end) as ly
    from public.ventas_hist_mensual h, corte c, mes_corte m
    where h.anio in (c.anio, c.anio - 1) and h.mes <= m.mes and h.idcliente is not null
    group by h.idcliente
  )
  select idcliente, ty, ly, case when ly > 0 then round(100 * ty / ly, 0) end
  from base where ly > 0
$$;
revoke execute on function public._caida_clientes() from public, anon, authenticated;

-- Lista de clientes TYCMORS y prospectos con su situación (E4 §1–2).
-- p_tipo: 'todos' | 'clientes' | 'prospectos'. Paginada de 50.
create or replace function public.buscar_clientes(
  p_texto text default null, p_plaza text default null, p_subsegmento text default null,
  p_zona text default null, p_tipo text default 'todos', p_pagina int default 0)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_rol   public.rol_usuario := public.rol_actual();
  v_zona  text := public.zona_actual();
  v_texto text := nullif(trim(coalesce(p_texto, '')), '');
  v_res   jsonb;
begin
  if v_rol is null then
    raise exception 'CRM: sesión no válida';
  end if;
  if v_rol = 'edn' then
    p_zona := v_zona;  -- el EDN solo ve su zona (lo hace la base)
    if v_zona is null then
      return jsonb_build_object('filas', '[]'::jsonb, 'hay_mas', false, 'zona_sin_asignar', true);
    end if;
  end if;

  with cli as (
    select 'cliente'::text as tipo, c.id_crm, null::uuid as prospecto_id, c.cuenta, c.cliente as nombre,
           c.subsegmento, coalesce(s.ciudad, c.poblacion) as plaza, c.sucursal, c.zona,
           coalesce(c.camiones, c.parque_vehicular) as unidades, c.con_saldo_vencido, c.rfc
    from public.clientes c
    left join public.sucursales s on s.sucursal = c.sucursal
    where c.segmento = 'TYCMORS'
      and (p_tipo in ('todos', 'clientes'))
      and (p_zona is null or c.zona = p_zona)
      and (p_subsegmento is null or c.subsegmento = p_subsegmento)
      and (p_plaza is null or public.normalizar(s.ciudad) = public.normalizar(p_plaza))
      and (v_texto is null
           or c.cliente ilike '%' || public.escapar_like(v_texto) || '%'
           or c.id_crm = v_texto or c.cuenta = v_texto
           or c.rfc ilike public.escapar_like(v_texto) || '%'
           or exists (select 1 from public.contactos_crm k
                      where k.cuenta = c.cuenta and k.contacto ilike '%' || public.escapar_like(v_texto) || '%' and not k.nombre_generico))
  ), pro as (
    select 'prospecto'::text, null::text, p.id, p.idcliente, p.empresa, p.subsegmento_estimado, p.ciudad,
           null::text, p.zona, p.unidades, false, p.rfc
    from public.prospectos p
    where p.idcliente is null  -- los que cruzan con CRM ya aparecen como clientes (T-04)
      and (p_tipo in ('todos', 'prospectos'))
      and (p_zona is null or p.zona = p_zona)
      and (p_subsegmento is null or p.subsegmento_estimado = p_subsegmento)
      and (p_plaza is null or public.normalizar(p.ciudad) = public.normalizar(p_plaza))
      and (v_texto is null or p.empresa ilike '%' || public.escapar_like(v_texto) || '%' or p.razon_social ilike '%' || public.escapar_like(v_texto) || '%'
           or p.rfc ilike public.escapar_like(v_texto) || '%')
  ), todo as (
    select * from cli union all select * from pro
  ), pagina as (
    select t.*,
           coalesce(sg.orden, 9) as orden_sub
    from todo t left join public.subsegmentos sg on sg.subsegmento = t.subsegmento
    order by (t.tipo = 'prospecto'), coalesce(sg.orden, 9), t.unidades desc nulls last, t.nombre
    limit 51 offset greatest(p_pagina, 0) * 50
  ), enr as (
    select p.*,
           k.id as cuenta_id, k.edn_id,
           e.id as expediente_id, e.etapa, e.estado,
           (select n.volumen_llantas from public.negociaciones n
             where n.estatus in ('cotizacion_enviada', 'en_negociacion')
               and (n.cuenta_id = k.id or (p.id_crm is not null and n.id_crm = p.id_crm)
                    or (p.prospecto_id is not null and n.prospecto_id = p.prospecto_id))
             order by n.ultimo_movimiento desc limit 1) as neg_llantas,
           (select max(v.fecha) from public.ventas v where p.cuenta is not null and v.idcliente = p.cuenta and v.venta > 0) as ultima_compra_dia,
           (select max(make_date(h.anio, h.mes, 1)) from public.ventas_hist_mensual h
             where p.cuenta is not null and h.idcliente = p.cuenta and h.venta > 0) as ultima_compra_mes,
           (select count(*) from public.interacciones i where i.cuenta_id = k.id) as n_interacciones,
           cd.pct as caida_pct
    from pagina p
    left join public.cuentas k on (p.id_crm is not null and k.id_crm = p.id_crm) or (p.prospecto_id is not null and k.prospecto_id = p.prospecto_id)
    left join public.expedientes e on e.cuenta_id = k.id
    left join public._caida_clientes() cd on cd.idcliente = p.cuenta
  )
  select jsonb_build_object(
    'hay_mas', (select count(*) from pagina) > 50,
    'filas', coalesce(jsonb_agg(jsonb_build_object(
      'tipo', tipo, 'id_crm', id_crm, 'prospecto_id', prospecto_id, 'cuenta_id', cuenta_id,
      'nombre', nombre, 'subsegmento', subsegmento, 'plaza', plaza, 'zona', zona, 'unidades', unidades,
      'edn', (select pf.nombre from public.perfiles pf where pf.id = coalesce(enr.edn_id,
                (select z.edn_id from public.zonas z where z.zona = enr.zona))),
      'expediente_id', expediente_id, 'etapa', etapa, 'estado', estado,
      'neg_llantas', neg_llantas, 'caida_pct', caida_pct,
      'ultima_compra', greatest(ultima_compra_dia, ultima_compra_mes),
      'n_interacciones', n_interacciones, 'con_saldo_vencido', con_saldo_vencido
    ) order by (tipo = 'prospecto'), orden_sub, unidades desc nulls last, nombre) filter (where rn <= 50), '[]'::jsonb))
  into v_res
  from (select enr.*, row_number() over (order by (tipo = 'prospecto'), orden_sub, unidades desc nulls last, nombre) as rn from enr) enr;
  return v_res;
end $$;
revoke execute on function public.buscar_clientes(text, text, text, text, text, int) from public, anon;
grant execute on function public.buscar_clientes(text, text, text, text, text, int) to authenticated;

-- Opciones de filtros (plazas y zonas con EDN).
create or replace function public.filtros_clientes()
returns jsonb
language sql stable security definer
set search_path = public, pg_temp
as $$
  select case when public.rol_actual() is null then null else jsonb_build_object(
    'plazas', (select coalesce(jsonb_agg(distinct s.ciudad order by s.ciudad), '[]') from public.sucursales s where s.ciudad is not null),
    'zonas', (select coalesce(jsonb_agg(jsonb_build_object('zona', z.zona, 'nombre', z.nombre,
                'edn', (select p.nombre from public.perfiles p where p.id = z.edn_id)) order by z.zona), '[]')
              from public.zonas z where z.zona not like 'PRUEBA%' or public.rol_actual() = 'admin'),
    'subsegmentos', (select jsonb_agg(jsonb_build_object('subsegmento', subsegmento, 'corto', corto) order by orden)
                     from public.subsegmentos)) end
$$;
revoke execute on function public.filtros_clientes() from public, anon;
grant execute on function public.filtros_clientes() to authenticated;

-- Ficha del cliente (E4 §3). Margen y saldo solo para roles permitidos (la llave no viaja si no).
create or replace function public.ficha_cliente(p_id_crm text default null, p_prospecto uuid default null)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_rol    public.rol_usuario := public.rol_actual();
  v_margen boolean := public.es_rol_margen();
  c        public.clientes;
  p        public.prospectos;
  k        public.cuentas;
  v_res    jsonb;
  v_compra jsonb;
begin
  if v_rol is null then
    raise exception 'CRM: sesión no válida';
  end if;
  if p_id_crm is not null then
    select * into c from public.clientes where id_crm = p_id_crm;
    if not found then return null; end if;
    if v_rol = 'edn' and c.zona is distinct from public.zona_actual()
       and not exists (select 1 from public.cuentas x where x.id_crm = c.id_crm
                       and (x.edn_id = auth.uid() or (x.creado_por = auth.uid() and x.zona is null))) then  -- D-33
      raise exception 'CRM: No tienes acceso a este cliente';
    end if;
    select * into k from public.cuentas where id_crm = c.id_crm;
  else
    select * into p from public.prospectos where id = p_prospecto;
    if not found then return null; end if;
    if v_rol = 'edn' and p.zona is distinct from public.zona_actual() and not coalesce(p.creado_por = auth.uid() and p.zona is null, false)  -- D-33
       and not exists (select 1 from public.cuentas x where x.prospecto_id = p.id
                       and (x.edn_id = auth.uid() or (x.creado_por = auth.uid() and x.zona is null))) then  -- D-33
      raise exception 'CRM: No tienes acceso a este prospecto';
    end if;
    select * into k from public.cuentas where prospecto_id = p.id;
  end if;

  -- Compra de los últimos 12 meses: histórico mensual + ventas diarias (las diarias mandan en su mes).
  if c.cuenta is not null then
    with mensual as (
      select v.anio, v.mes, sum(v.unidades) filter (where v.linea_negocio = 'LlantaCamion') as piezas,
             sum(v.venta) as venta, sum(v.utilidad_bruta) as utilidad
      from public.ventas v where v.idcliente = c.cuenta group by v.anio, v.mes
      union all
      select h.anio, h.mes, sum(h.piezas) filter (where h.linea_negocio = 'LlantaCamion'), sum(h.venta), sum(h.utilidad_bruta)
      from public.ventas_hist_mensual h
      where h.idcliente = c.cuenta
        and not exists (select 1 from public.ventas v where v.anio = h.anio and v.mes = h.mes)
      group by h.anio, h.mes
    ), ult as (
      select * from mensual
      where make_date(anio, mes, 1) > (date_trunc('month', current_date) - interval '12 months')::date
    )
    select jsonb_build_object(
      'piezas', coalesce(sum(piezas), 0), 'venta', coalesce(sum(venta), 0),
      'meses_con_compra', count(*) filter (where venta > 0),
      'ultima', (select max(make_date(anio, mes, 1)) from mensual where venta > 0))
      || case when v_margen then jsonb_build_object('margen_pct',
             case when sum(venta) > 0 then round(100 * sum(utilidad) / sum(venta), 1) end) else '{}'::jsonb end
    into v_compra from ult;
  end if;

  v_res := jsonb_build_object(
    'tipo', case when p_id_crm is not null then 'cliente' else 'prospecto' end,
    'id_crm', c.id_crm, 'prospecto_id', p.id, 'cuenta', c.cuenta,
    'nombre', coalesce(c.cliente, p.empresa), 'rfc', coalesce(c.rfc, p.rfc),
    'subsegmento', coalesce(k.subsegmento, c.subsegmento, p.subsegmento_estimado),
    'unidades', coalesce(k.unidades, c.camiones, c.parque_vehicular, p.unidades),
    'sucursal', c.sucursal, 'ciudad', coalesce((select s.ciudad from public.sucursales s where s.sucursal = c.sucursal), c.poblacion, p.ciudad, k.ciudad),
    'zona', coalesce(k.zona, c.zona, p.zona), 'status', c.status, 'agrupador', c.agrupador, 'segmento', c.segmento,
    'parque_vehicular', c.parque_vehicular, 'camiones', c.camiones, 'direccion', coalesce(c.direccion, p.direccion),
    'asesor', c.asesor, 'giro', p.giro, 'en_top', p.en_top, 'lugar_top', p.lugar_top,
    'telefono', p.telefono, 'correo', p.correo, 'web', p.web,
    'cuenta_id', k.id,
    'edn', (select pf.nombre from public.perfiles pf where pf.id = coalesce(k.edn_id,
              (select z.edn_id from public.zonas z where z.zona = coalesce(k.zona, c.zona, p.zona)))),
    'con_saldo_vencido', coalesce(c.con_saldo_vencido, false),
    'compra_12m', v_compra,
    'contactos', (select coalesce(jsonb_agg(jsonb_build_object(
                    'nombre', case when x.nombre_generico then null else x.contacto end,
                    'puesto', x.puesto, 'telefono', x.telefono, 'celular', x.celular, 'email', x.email)
                    order by x.nombre_generico, x.contacto), '[]')
                  from (select * from public.contactos_crm where c.cuenta is not null and cuenta = c.cuenta limit 30) x),
    'expediente', (select jsonb_build_object('id', e.id, 'etapa', e.etapa, 'estado', e.estado,
                     'primera_compra', e.primera_compra,
                     'credito', (select b.estatus from public.credito_bitacora b where b.expediente_id = e.id order by b.fecha desc limit 1))
                   from public.expedientes e where e.cuenta_id = k.id),
    'negociacion', (select jsonb_build_object('id', n.id, 'estatus', n.estatus, 'volumen_llantas', n.volumen_llantas,
                      'ultimo_movimiento', n.ultimo_movimiento)
                    from public.negociaciones n
                    where (n.cuenta_id = k.id or (c.id_crm is not null and n.id_crm = c.id_crm)
                           or (p.id is not null and n.prospecto_id = p.id))
                    order by n.ultimo_movimiento desc limit 1),
    'interacciones', (select coalesce(jsonb_agg(jsonb_build_object('fecha', i.fecha, 'tipo', i.tipo, 'resultado', i.resultado,
                        'usuario', (select pf.nombre from public.perfiles pf where pf.id = i.usuario_id),
                        'contacto', i.contacto_nombre, 'primer_contacto', i.marca_primer_contacto, 'nota', i.nota)
                        order by i.fecha desc, i.creado_en desc), '[]')
                      from (select * from public.interacciones where cuenta_id = k.id order by fecha desc, creado_en desc limit 10) i)
  );
  if v_margen and c.id_crm is not null then
    v_res := v_res || jsonb_build_object('saldo_vigente', c.saldo_vigente, 'saldo_vencido', c.saldo_vencido,
                                         'saldo_total', c.saldo_total);
  end if;
  return v_res;
end $$;
revoke execute on function public.ficha_cliente(text, uuid) from public, anon;
grant execute on function public.ficha_cliente(text, uuid) to authenticated;

-- Atender una solicitud de corrección (admin).
create or replace function public.atender_solicitud(p_id uuid, p_estado public.estado_solicitud)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
begin
  if public.rol_actual() is distinct from 'admin' then
    raise exception 'CRM: solo el administrador atiende solicitudes';
  end if;
  if p_estado = 'pendiente' then
    raise exception 'CRM: estado no válido';
  end if;
  update public.solicitudes_correccion
    set estado = p_estado, atendido_por = auth.uid(), atendido_en = now()
    where id = p_id and estado = 'pendiente';
  if not found then
    raise exception 'CRM: la solicitud ya fue atendida';
  end if;
end $$;
revoke execute on function public.atender_solicitud(uuid, public.estado_solicitud) from public, anon;
grant execute on function public.atender_solicitud(uuid, public.estado_solicitud) to authenticated;
