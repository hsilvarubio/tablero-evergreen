-- C03-E4 · Potencial con parque vehicular (D-68): potencial = parque vehicular × 10 ÷ 12 (sustituye a camiones de
-- D-50). "Unidades" en ficha, lista e interacción = parque vehicular. Idempotente. Pegar como UTF-8.
-- El archivo termina recalculando el potencial de todos los clientes (un update de clientes; no toca ventas): no hace
-- falta correr recalcular_potencial() aparte. Después: select public.validar_factor_camion(); (mediana para el reporte)

do $$
begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

update public.configuracion set descripcion = 'Llantas al año por unidad del parque vehicular, para el potencial (D-50, D-68)'
where clave = 'llantas_por_camion_anio';

create or replace function public._calcular_potencial(p_id_crm text default null)
returns int
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  v_factor numeric := coalesce(public.config_num('llantas_por_camion_anio'), 10);
  v_cuenta text;
  n        int;
begin
  create temp table if not exists _m3 (anio int, mes int) on commit drop;
  truncate pg_temp._m3;
  -- T-15: los 3 últimos meses que hay en ventas (en general, no por cliente).
  -- Saltos por el índice (anio, mes): no recorre ventas.
  insert into pg_temp._m3
  with recursive m(anio, mes, n) as (
    (select v.anio, v.mes, 1 from public.ventas v order by v.anio desc, v.mes desc limit 1)
    union all
    select x.anio, x.mes, m.n + 1 from m cross join lateral (
      select v.anio, v.mes from public.ventas v where (v.anio, v.mes) < (m.anio, m.mes)
      order by v.anio desc, v.mes desc limit 1) x
    where m.n < 3)
  select anio, mes from m;
  if p_id_crm is not null then
    select cuenta into v_cuenta from public.clientes where id_crm = p_id_crm;
  end if;

  with p as (
    select v.idcliente, sum(coalesce(v.unidades, 0)) / greatest((select count(*) from pg_temp._m3), 1) as prom
    from public.ventas v join pg_temp._m3 m on m.anio = v.anio and m.mes = v.mes
    where v.linea_negocio = 'LlantaCamion' and (p_id_crm is null or v.idcliente = v_cuenta)
    group by v.idcliente)
  update public.clientes c set
    potencial_llantas_mes = case when coalesce(c.parque_vehicular, 0) > 0 then round(c.parque_vehicular * v_factor / 12, 1) end,
    participacion = case when coalesce(c.parque_vehicular, 0) > 0
                         then round(coalesce(p.prom, 0) / (c.parque_vehicular * v_factor / 12), 3) end
  from (select c2.id_crm, p.prom from public.clientes c2 left join p on p.idcliente = c2.cuenta
        where p_id_crm is null or c2.id_crm = p_id_crm) p
  where p.id_crm = c.id_crm;
  get diagnostics n = row_count;
  return n;
end $$;
revoke execute on function public._calcular_potencial(text) from public, anon, authenticated;

create or replace function public.validar_factor_camion()
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_corte date := coalesce(public.config_fecha('fecha_corte_base'), date '2026-12-01');
  v_ini   date := (v_corte - interval '12 months')::date;
  v_res   jsonb;
begin
  if not (public.es_servicio() or coalesce(public.rol_actual() = 'admin', false)) then
    raise exception 'CRM: solo el administrador valida el factor';
  end if;
  with mensual as (
    select v.idcliente, v.anio, v.mes, sum(v.unidades) as piezas from public.ventas v
    where v.linea_negocio = 'LlantaCamion' and v.fecha >= v_ini and v.fecha < v_corte group by 1, 2, 3
    union all
    select h.idcliente, h.anio, h.mes, sum(h.piezas) from public.ventas_hist_mensual h
    where h.linea_negocio = 'LlantaCamion' and h.idcliente is not null
      and make_date(h.anio, h.mes, 1) >= v_ini and make_date(h.anio, h.mes, 1) < v_corte
      and not exists (select 1 from public.ventas v where v.anio = h.anio and v.mes = h.mes)
    group by 1, 2, 3),
  anual as (
    select m.idcliente, sum(m.piezas) as piezas, count(*) filter (where m.piezas > 0) as meses
    from mensual m group by 1),
  fac as (
    -- D-68: llantas al año por unidad del parque vehicular (valor editado en el CRM beta si lo hay).
    select a.idcliente, a.piezas / c.parque as factor
    from anual a join lateral (select max(c2.parque_vehicular) as parque from public.clientes c2
                               where c2.cuenta = a.idcliente and c2.segmento = 'TYCMORS') c on true
    where a.meses >= 9 and c.parque > 0 and a.piezas > 0)
  select jsonb_build_object(
    'desde', v_ini, 'hasta', (v_corte - 1), 'clientes', count(*),
    'p10', round(percentile_cont(0.10) within group (order by factor)::numeric, 1),
    'p25', round(percentile_cont(0.25) within group (order by factor)::numeric, 1),
    'mediana', round(percentile_cont(0.50) within group (order by factor)::numeric, 1),
    'p75', round(percentile_cont(0.75) within group (order by factor)::numeric, 1),
    'p90', round(percentile_cont(0.90) within group (order by factor)::numeric, 1),
    'factor_configurado', public.config_num('llantas_por_camion_anio'))
  into v_res from fac;
  return v_res;
end $$;
revoke execute on function public.validar_factor_camion() from public, anon;
grant execute on function public.validar_factor_camion() to authenticated, service_role;

-- ficha_cliente (0022): unidades = parque vehicular.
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
       and public.edn_de_abreviacion(c.abreviacion) is distinct from auth.uid()  -- D-74: sus clientes por Abreviacion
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
    'unidades', coalesce(c.parque_vehicular, k.unidades, p.unidades),  -- D-68: unidades = parque vehicular del CRM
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

-- buscar_clientes (0022): unidades = parque vehicular.
create or replace function public.buscar_clientes(
  p_texto text default null, p_plaza text default null, p_subsegmento text default null,
  p_zona text default null, p_tipo text default 'todos', p_pagina int default 0, p_caida boolean default false)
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
  if v_rol is null then raise exception 'CRM: sesión no válida'; end if;
  if v_rol = 'edn' then
    p_zona := v_zona;  -- el EDN solo ve su zona (lo hace la base)
    if v_zona is null then
      return jsonb_build_object('filas', '[]'::jsonb, 'hay_mas', false, 'zona_sin_asignar', true);
    end if;
  end if;
  if p_caida then p_tipo := 'clientes'; end if;

  with caida as (select * from public._caida_3m() where pct < 60),
  -- Plaza de cada ciudad, calculada una vez (misma regla que plaza_de_ciudad).
  pc as (
    select distinct on (nc) nc, plaza from (
      select public.normalizar(s.ciudad) as nc, r.plaza, count(*) as n,
             public.normalizar(r.plaza) = public.normalizar('plaza ' || s.ciudad) as igual
      from public.sucursales s join public.regiones r on r.sucursal = s.sucursal
      group by 1, 2, 4) x
    order by nc, igual desc, n desc, plaza),
  cli as (
    select 'cliente'::text as tipo, c.id_crm, null::uuid as prospecto_id, c.cuenta, c.cliente as nombre,
           c.subsegmento, coalesce(r.plaza, s.ciudad, c.poblacion) as plaza, c.sucursal, c.zona,
           c.parque_vehicular as unidades, c.con_saldo_vencido, c.rfc,  -- D-68
           c.potencial_llantas_mes, c.participacion
    from public.clientes c
    left join public.sucursales s on s.sucursal = c.sucursal
    left join public.regiones r on r.sucursal = c.sucursal
    where c.segmento = 'TYCMORS'
      and (p_tipo in ('todos', 'clientes'))
      and (p_zona is null or c.zona = p_zona
           or (v_rol = 'edn' and upper(trim(c.abreviacion)) in (select a.abreviacion from public.edn_abreviacion a where a.perfil_id = auth.uid())))
      and (p_subsegmento is null or c.subsegmento = p_subsegmento)
      and (p_plaza is null or r.plaza = p_plaza or public.normalizar(s.ciudad) = public.normalizar(p_plaza))
      and (not p_caida or exists (select 1 from caida cd where cd.idcliente = c.cuenta))
      and (v_texto is null
           or c.cliente ilike '%' || public.escapar_like(v_texto) || '%'
           or c.id_crm = v_texto or c.cuenta = v_texto
           or c.rfc ilike public.escapar_like(v_texto) || '%'
           or exists (select 1 from public.contactos_crm k
                      where k.cuenta = c.cuenta and k.contacto ilike '%' || public.escapar_like(v_texto) || '%' and not k.nombre_generico)
           or exists (select 1 from public.contactos_beta b
                      where b.cuenta = c.cuenta and b.activo and b.nombre ilike '%' || public.escapar_like(v_texto) || '%'))
  ), pro as (
    select 'prospecto'::text, null::text, p.id, p.idcliente, p.empresa, p.subsegmento_estimado,
           coalesce(pc.plaza, p.ciudad), null::text, p.zona, p.unidades, false, p.rfc,
           case when p.unidades > 0 then round(p.unidades * coalesce(public.config_num('llantas_por_camion_anio'), 10) / 12, 1) end,
           null::numeric
    from public.prospectos p
    left join pc on pc.nc = public.normalizar(p.ciudad)
    where p.idcliente is null
      and (p_tipo in ('todos', 'prospectos'))
      and (p_zona is null or p.zona = p_zona)
      and (p_subsegmento is null or p.subsegmento_estimado = p_subsegmento)
      and (p_plaza is null or public.normalizar(p.ciudad) = public.normalizar(p_plaza) or pc.plaza = p_plaza)
      and (v_texto is null or p.empresa ilike '%' || public.escapar_like(v_texto) || '%' or p.razon_social ilike '%' || public.escapar_like(v_texto) || '%'
           or p.rfc ilike public.escapar_like(v_texto) || '%')
  ), todo as (
    select * from cli union all select * from pro
  ), pagina as (
    select t.*, coalesce(sg.orden, 9) as orden_sub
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
           cd.pct as caida_pct,
           exists (select 1 from public._credito_express_pendiente() x where x.idcliente = p.cuenta) as credito_express
    from pagina p
    left join public.cuentas k on (p.id_crm is not null and k.id_crm = p.id_crm) or (p.prospecto_id is not null and k.prospecto_id = p.prospecto_id)
    left join public.expedientes e on e.cuenta_id = k.id
    left join caida cd on cd.idcliente = p.cuenta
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
      'potencial', potencial_llantas_mes, 'participacion', participacion, 'credito_express', credito_express,
      'ultima_compra', greatest(ultima_compra_dia, ultima_compra_mes),
      'n_interacciones', n_interacciones, 'con_saldo_vencido', con_saldo_vencido
    ) order by (tipo = 'prospecto'), orden_sub, unidades desc nulls last, nombre) filter (where rn <= 50), '[]'::jsonb))
  into v_res
  from (select enr.*, row_number() over (order by (tipo = 'prospecto'), orden_sub, unidades desc nulls last, nombre) as rn from enr) enr;
  return v_res;
end $$;
revoke execute on function public.buscar_clientes(text, text, text, text, text, int, boolean) from public, anon;
grant execute on function public.buscar_clientes(text, text, text, text, text, int, boolean) to authenticated;

-- contexto_interaccion (0022): unidades = parque vehicular.
create or replace function public.contexto_interaccion(p_id_crm text default null, p_prospecto uuid default null)
returns jsonb
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  v_cuenta public.cuentas;
  v_pid    uuid := p_prospecto;
  v_id_crm text := p_id_crm;
  v_nombre text; v_sub text; v_unid numeric; v_ciudad text; v_top boolean; v_cta_erp text; v_asesor text;
  v_rol    public.rol_usuario := public.rol_actual();
  v_zona_e text;
  v_visible boolean;
  v_ejec   text;
begin
  if v_rol is null or v_rol not in ('edn', 'puente', 'admin') then
    raise exception 'CRM: No tienes permiso para registrar interacciones';
  end if;
  if v_id_crm is null and v_pid is not null then
    select min(c.id_crm) into v_id_crm from public.prospectos p join public.clientes c on c.cuenta = p.idcliente
    where p.id = v_pid and p.idcliente is not null;
  end if;
  if v_id_crm is not null then
    select * into v_cuenta from public.cuentas where id_crm = v_id_crm;
    select c.cliente, c.subsegmento, c.parque_vehicular, coalesce(s.ciudad, c.poblacion), c.zona, c.cuenta, c.asesor
      into v_nombre, v_sub, v_unid, v_ciudad, v_zona_e, v_cta_erp, v_asesor
      from public.clientes c left join public.sucursales s on s.sucursal = c.sucursal where c.id_crm = v_id_crm;
  else
    select * into v_cuenta from public.cuentas where prospecto_id = v_pid;
    select p.empresa, p.subsegmento_estimado, p.unidades, p.ciudad, p.en_top, p.zona
      into v_nombre, v_sub, v_unid, v_ciudad, v_top, v_zona_e from public.prospectos p where p.id = v_pid;
  end if;
  if v_nombre is null then raise exception 'CRM: La empresa no existe'; end if;
  v_visible := v_rol <> 'edn'
    or coalesce(v_cuenta.zona, v_zona_e) = public.zona_actual()
    or v_cuenta.edn_id = auth.uid() or (v_cuenta.creado_por = auth.uid() and v_cuenta.zona is null)
    or (v_id_crm is not null and public.edn_de_abreviacion((select c.abreviacion from public.clientes c where c.id_crm = v_id_crm)) = auth.uid());
  -- Quién participaría en una tripartita (sin asignar todavía).
  v_ejec := coalesce(v_cuenta.ejecutiva_neg,
                     (select x.clave from public.ejecutivas_negociacion x where x.clave = v_asesor),
                     (select x.clave from public.ejecutivas_negociacion x
                      where x.clave is distinct from nullif((select valor from public.configuracion where clave = 'tripartita_ultima'), '')
                      order by x.clave limit 1));
  return jsonb_build_object(
    'id_crm', v_id_crm, 'prospecto_id', v_pid, 'es_cliente', v_id_crm is not null,
    'nombre', coalesce(v_cuenta.nombre, v_nombre), 'ciudad', coalesce(v_cuenta.ciudad, v_ciudad), 'en_top', v_top,
    'cuenta_id', v_cuenta.id,
    'subsegmento', coalesce(v_cuenta.subsegmento, (select s.subsegmento from public.subsegmentos s where s.subsegmento = v_sub)),
    'abre_expediente', coalesce((select s.abre_expediente from public.subsegmentos s
                                 where s.subsegmento = coalesce(v_cuenta.subsegmento, v_sub)), false),
    'unidades', coalesce(v_cuenta.unidades, v_unid),
    'edn', (select p.nombre from public.perfiles p where p.id = v_cuenta.edn_id),
    'zona', coalesce(v_cuenta.zona, v_zona_e),
    'otra_zona', v_rol = 'edn' and coalesce(v_cuenta.zona, v_zona_e) is not null
                 and coalesce(v_cuenta.zona, v_zona_e) is distinct from public.zona_actual(),
    'ultimo', case when coalesce(v_visible, false) then (select jsonb_build_object('id', i.id, 'contacto_nombre', i.contacto_nombre, 'contacto_puesto', i.contacto_puesto,
                 'contacto_medio', i.contacto_medio, 'fecha', i.fecha, 'usuario_id', i.usuario_id)
               from public.interacciones i where i.cuenta_id = v_cuenta.id and i.contacto_nombre is not null
               order by i.fecha desc, i.creado_en desc limit 1) end,
    'contactos', case when coalesce(v_visible, false) then (
        select coalesce(jsonb_agg(x order by x->>'origen', x->>'nombre'), '[]'::jsonb) from (
          -- D-73: contactos del CRM con sus ediciones y bajas, más los nuevos de la beta.
          select distinct on (lower(trim(k.nombre))) jsonb_build_object('nombre', k.nombre, 'puesto', k.puesto,
                   'medio', coalesce(k.celular, k.telefono, k.email), 'origen', 'crm') as x
          from public._contactos_cliente(v_cta_erp) k
          where not k.nombre_generico and nullif(trim(k.nombre), '') is not null
          union all
          select distinct on (lower(trim(i.contacto_nombre))) jsonb_build_object('nombre', i.contacto_nombre, 'puesto', i.contacto_puesto,
                   'medio', i.contacto_medio, 'origen', 'interaccion')
          from public.interacciones i
          where i.cuenta_id = v_cuenta.id and nullif(trim(i.contacto_nombre), '') is not null
          limit 40) t)
      else '[]'::jsonb end,
    'tripartita', jsonb_build_object(
        'ejecutiva', (select x.nombre from public.ejecutivas_negociacion x where x.clave = v_ejec),
        'edn', coalesce((select p.nombre from public.perfiles p where p.id = v_cuenta.edn_id),
                        case when v_rol = 'edn' then (select p.nombre from public.perfiles p where p.id = auth.uid()) end),
        'comercial', (select string_agg(p.nombre, ', ' order by p.nombre) from public.perfiles p where p.rol = 'comercial' and p.activo and p.nombre not like 'PRUEBA%'),
        'puente', (select string_agg(p.nombre, ', ' order by p.nombre) from public.perfiles p where p.rol = 'puente' and p.activo and p.nombre not like 'PRUEBA%')),
    'expediente', case when coalesce(v_visible, false) then (select jsonb_build_object('id', e.id, 'etapa', e.etapa, 'estado', e.estado)
                   from public.expedientes e where e.cuenta_id = v_cuenta.id)
                  else (select jsonb_build_object('estado', e.estado) from public.expedientes e where e.cuenta_id = v_cuenta.id) end
  );
end $$;
revoke execute on function public.contexto_interaccion(text, uuid) from public, anon;
grant execute on function public.contexto_interaccion(text, uuid) to authenticated;

select public._calcular_potencial(null);
