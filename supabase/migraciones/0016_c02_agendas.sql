-- 0016 · C02-E5: avisos de incorporación (D-55), tripartitas en las agendas (D-53), agenda de Héctor Real v2,
-- agenda de Armando y cierre de Crédito Express por bitácora (D-57). Idempotente.

-- ---------------------------------------------------------------- Crédito Express (D-57, T-16)
-- Pendiente = en la lista vigente y sin "Documentación entregada a Cartera" desde la fecha de la lista: ya sea por
-- entregar_credito_express o por la bitácora de crédito del expediente del cliente.
create or replace function public._credito_express_pendiente()
returns table (idcliente text, fecha_lista date)
language sql stable security definer
set search_path = public, pg_temp
as $$
  select ce.idcliente, ce.fecha_lista from public.credito_express ce
  where not exists (select 1 from public.credito_express_entregas x
                    where x.idcliente = ce.idcliente and x.fecha::date >= ce.fecha_lista)
    and not exists (select 1 from public.credito_bitacora b
                    join public.expedientes e on e.id = b.expediente_id
                    join public.cuentas k on k.id = e.cuenta_id
                    join public.clientes c on c.id_crm = coalesce(nullif(trim(e.ca_id_crm), ''), k.id_crm)
                    where c.cuenta = ce.idcliente and b.estatus = 'documentacion_entregada_cartera'
                      and b.fecha::date >= ce.fecha_lista)
$$;
revoke execute on function public._credito_express_pendiente() from public, anon, authenticated;

-- ---------------------------------------------------------------- avisos (D-55)
-- Para puente, comercial y admin. Cada aviso con fecha y expediente.
create or replace function public._avisos_incorporacion()
returns table (tipo text, expediente_id uuid, cuenta_id uuid, nombre text, edn text, fecha date, texto text, orden int)
language sql stable security definer
set search_path = public, pg_temp
as $$
  with ex as (
    select e.*, k.nombre, (select p.nombre from public.perfiles p where p.id = e.edn_id) as edn,
           (select max(i.fecha) from public.interacciones i where i.cuenta_id = e.cuenta_id) as ult_int,
           (select max(v.fecha) from public.expediente_eventos v where v.expediente_id = e.id) as ult_ev
    from public.expedientes e join public.cuentas k on k.id = e.cuenta_id
  ), ult as (
    select distinct on (i.cuenta_id) i.* from public.interacciones i
    where i.cuenta_id in (select cuenta_id from ex)
    order by i.cuenta_id, i.fecha desc, i.creado_en desc
  )
  -- 1) Expediente nuevo.
  select 'nuevo', ex.id, ex.cuenta_id, ex.nombre, ex.edn, greatest(ex.creado_en, ex.fecha_etapa)::date,  -- reactivado: fecha de la reactivación
         'Expediente nuevo (Prospecto Nuevo)', 1
  from ex where ex.estado = 'activo' and ex.etapa = 'por_tomar'
  union all
  -- 2) Cotización enviada (informativo).
  select 'cotizacion', ex.id, ex.cuenta_id, ex.nombre, ex.edn, coalesce(ex.prop_estatus_en, ex.fecha_etapa)::date,
         'Cotización enviada', 2
  from ex where ex.estado = 'activo' and ex.etapa = 'propuesta' and ex.prop_estatus = 'cotizacion_enviada'
    and coalesce(ex.prop_estatus_en, ex.fecha_etapa) >= now() - interval '7 days'
  union all
  -- 3) Cotización Enviada o En Negociación con más de 7 días sin interacción ni cambio.
  select 'sin_seguimiento', ex.id, ex.cuenta_id, ex.nombre, ex.edn,
         greatest(coalesce(ex.prop_estatus_en, ex.fecha_etapa)::date, ex.ult_int, ex.ult_ev::date),
         case ex.prop_estatus when 'cotizacion_enviada' then 'Cotización Enviada' else 'En Negociación' end || ' sin seguimiento desde hace '
           || (current_date - greatest(coalesce(ex.prop_estatus_en, ex.fecha_etapa)::date, ex.ult_int, ex.ult_ev::date)) || ' días', 3
  from ex where ex.estado = 'activo' and ex.etapa = 'propuesta' and ex.prop_estatus in ('cotizacion_enviada', 'en_negociacion')
    and greatest(coalesce(ex.prop_estatus_en, ex.fecha_etapa)::date, ex.ult_int, ex.ult_ev::date) < current_date - 7
  union all
  -- 4) Compromiso (siguiente paso de la última interacción) vencido por más de 3 días.
  select 'compromiso_vencido', ex.id, ex.cuenta_id, ex.nombre, ex.edn, u.siguiente_fecha,
         'Compromiso vencido: ' || coalesce(u.siguiente_paso, 'siguiente paso') || ' (' || (current_date - u.siguiente_fecha) || ' días)', 4
  from ex join ult u on u.cuenta_id = ex.cuenta_id
  where ex.estado = 'activo' and ex.etapa <> 'incorporado' and u.siguiente_fecha < current_date - 3
  union all
  -- 5) "Sin interés por ahora" en una cuenta con expediente (últimos 30 días).
  select 'sin_interes', ex.id, ex.cuenta_id, ex.nombre, ex.edn, u.fecha,
         'El EDN registró "Sin interés por ahora"', 5
  from ex join ult u on u.cuenta_id = ex.cuenta_id
  where ex.estado <> 'perdido' and u.resultado = 'sin_interes_por_ahora' and u.fecha >= current_date - 30
$$;
revoke execute on function public._avisos_incorporacion() from public, anon, authenticated;

-- Tripartitas pendientes que le tocan a quien llama (T-17).
create or replace function public._tripartitas_mias()
returns jsonb
language sql stable security definer
set search_path = public, pg_temp
as $$
  select coalesce(jsonb_agg(jsonb_build_object('id', t.id, 'fecha', t.fecha, 'nombre', k.nombre, 'cuenta_id', k.id,
           'expediente_id', (select e.id from public.expedientes e where e.cuenta_id = k.id),
           'edn', (select p.nombre from public.perfiles p where p.id = t.edn_id), 'ejecutiva', x.nombre,
           'vencida', t.fecha < current_date) order by t.fecha), '[]'::jsonb)
  from public.tripartitas t join public.cuentas k on k.id = t.cuenta_id
  join public.ejecutivas_negociacion x on x.clave = t.ejecutiva
  where t.estado = 'pendiente'
    and (public.rol_actual() in ('admin', 'comercial', 'puente') or t.edn_id = auth.uid() or x.perfil_id = auth.uid())
$$;
revoke execute on function public._tripartitas_mias() from public, anon, authenticated;

create or replace function public.agenda_tripartitas()
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
begin
  if public.rol_actual() is null then raise exception 'CRM: sesión no válida'; end if;
  return public._tripartitas_mias();
end $$;
revoke execute on function public.agenda_tripartitas() from public, anon;
grant execute on function public.agenda_tripartitas() to authenticated;

-- ---------------------------------------------------------------- agenda de Héctor Real v2 (D-55, T-23)
-- Igual que C-01 y, después de "Tomar": 11) caída de MACRO y GRANDES (mayor venta perdida primero) y
-- 12) MACRO y GRANDES con compra en un solo mes de los últimos 12 y sin compra en 60 días (medido desde la última
-- venta registrada). 13) Crédito Express (todo; los de sin zona son suyos). Más avisos y tripartitas.
create or replace function public.agenda_puente()
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_hoy date := current_date;
  v_al  date := coalesce((select max(fecha) from public.ventas), current_date);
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
    select 1 as prioridad, 'tomar' as tipo, id as expediente_id, null::text as id_crm, nombre, corto, edn,
           case when dias = 0 then 'desde hoy' when dias = 1 then 'esperando 1 día' else 'esperando ' || dias || ' días' end as detalle, 'Tomar' as accion, dias::numeric as orden, null::text as faltan
    from ex where etapa = 'por_tomar'
    union all
    select 2, 'presentacion', id, null, nombre, corto, edn,
           case when pres_fecha < v_hoy then 'resultado sin registrar · ' || public.fecha_corta(pres_fecha::date)
                when pres_fecha = v_hoy then 'hoy' else 'mañana' end || coalesce(' · ' || case pres_medio when 'presencial' then 'Presencial' when 'whatsapp' then 'WhatsApp' when 'llamada' then 'Llamada' when 'reunion_linea' then 'Reunión en línea' end, ''),
           'Abrir', -(v_hoy - pres_fecha), null
    from ex where etapa = 'presentacion' and pres_resultado = 'agendada' and pres_fecha <= v_hoy + 1
    union all
    select 3, 'agendar', id, null, nombre, corto, edn, case pres_resultado when 'reagendar' then 'Reagendar' when 'agendada' then 'Agendada' else 'Por agendar' end, 'Agendar', dias, null
    from ex where etapa = 'presentacion' and coalesce(pres_resultado, 'por_agendar') in ('por_agendar', 'reagendar')
    union all
    select 4, 'conectar', id, null, nombre, corto, edn,
           case when ca_validacion = 'regresada' then 'regresada por el CA: ' || coalesce(ca_motivo_regreso, '')
                else 'ganada · ' || coalesce(prop_volumen_mes::text || ' llantas/mes', '') end,
           'Preparar entrega', dias, null
    from ex where (etapa = 'conexion_ca' and (ca_validacion is null or ca_validacion = 'regresada'))
               or (etapa = 'propuesta' and prop_estatus = 'ganada')
    union all
    select 5, 'propuesta', id, null, nombre, corto, edn,
           case prop_estatus when 'en_negociacion' then 'En Negociación' when 'cotizacion_enviada' then 'Cotización Enviada' else 'Sin estatus' end
             || coalesce(' · ' || prop_volumen_mes || ' llantas', '') || ' · ' || (current_date - coalesce(prop_estatus_en, fecha_etapa)::date) || ' días',
           'Abrir', (current_date - coalesce(prop_estatus_en, fecha_etapa)::date), null
    from ex where etapa = 'propuesta' and coalesce(prop_estatus::text, '') <> 'ganada'
    union all
    select 6, 'inteligencia', id, null, nombre, corto, edn, 'falta: ' || array_to_string(faltan_arr, ', '),
           'Completar', dias, array_to_string(faltan_arr, ', ')
    from ex where etapa = 'inteligencia' and array_length(faltan_arr, 1) > 0
    union all
    select 8, 'sin_compra', id, null, nombre, corto, edn, 'entregado ' || public.fecha_corta(ca_entregado_en::date) || ' · sin compra', 'Abrir',
           (current_date - ca_entregado_en::date), null
    from ex where ca_validacion = 'aceptada' and primera_compra is null and ca_entregado_en < now() - interval '45 days'
    union all
    -- 11) Caída de MACRO y GRANDES: mayor venta perdida primero (D-55, D-58).
    select 11, 'caida_macro', (select e.id from public.expedientes e join public.cuentas k on k.id = e.cuenta_id where k.id_crm = c.id_crm),
           c.id_crm, c.cliente, s.corto, (select p.nombre from public.zonas z join public.perfiles p on p.id = z.edn_id where z.zona = c.zona),
           'compra ' || cd.pct || '% vs año anterior · venta perdida $' || to_char(cd.venta_ly - coalesce(cd.venta_ty, 0), 'FM999,999,999'),
           'Ver cliente', cd.venta_ly - coalesce(cd.venta_ty, 0), null
    from public._caida_3m() cd
    join lateral (select * from public.clientes c2 where c2.cuenta = cd.idcliente order by c2.id_crm limit 1) c on true
    join public.subsegmentos s on s.subsegmento = c.subsegmento
    where cd.pct < 60 and c.segmento = 'TYCMORS' and c.subsegmento in ('MACRO TRANSPORTISTAS', 'GRANDES TRANSPORTISTAS')
    union all
    -- 12) MACRO y GRANDES con compra en un solo mes de los últimos 12 y sin compra en 60 días (T-23).
    select 12, 'un_mes', (select e.id from public.expedientes e join public.cuentas k on k.id = e.cuenta_id where k.id_crm = c.id_crm), c.id_crm, c.cliente, s.corto,
           (select p.nombre from public.zonas z join public.perfiles p on p.id = z.edn_id where z.zona = c.zona),
           'compró solo en ' || (array['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'])[extract(month from u.mes_unico)::int] || ' ' || extract(year from u.mes_unico)::int || ' · sin compra desde ' || public.fecha_corta(u.ultima),
           'Ver cliente', (v_al - u.ultima), null
    from (
      select m.idcliente, min(m.mes) as mes_unico, max(m.ultima) as ultima
      from (
        select v.idcliente, date_trunc('month', v.fecha)::date as mes, max(v.fecha) as ultima
        from public.ventas v where v.linea_negocio = 'LlantaCamion' and v.fecha > (v_al - interval '12 months')
        group by 1, 2 having sum(v.unidades) > 0
        union all
        select h.idcliente, make_date(h.anio, h.mes, 1), (make_date(h.anio, h.mes, 1) + interval '1 month - 1 day')::date
        from public.ventas_hist_mensual h
        where h.linea_negocio = 'LlantaCamion' and h.idcliente is not null
          and make_date(h.anio, h.mes, 1) > (v_al - interval '12 months')
          and not exists (select 1 from public.ventas v where v.anio = h.anio and v.mes = h.mes)
        group by 1, 2, 3 having sum(h.piezas) > 0) m
      group by m.idcliente having count(distinct m.mes) = 1) u
    join lateral (select * from public.clientes c2 where c2.cuenta = u.idcliente order by c2.id_crm limit 1) c on true
    join public.subsegmentos s on s.subsegmento = c.subsegmento
    where u.ultima < v_al - 60 and c.segmento = 'TYCMORS' and c.subsegmento in ('MACRO TRANSPORTISTAS', 'GRANDES TRANSPORTISTAS')
    union all
    -- 13) Crédito Express (D-57): visibles todas; las de clientes sin zona son de Héctor Real.
    select 13, 'credito_express', (select e.id from public.expedientes e join public.cuentas k on k.id = e.cuenta_id where k.id_crm = c.id_crm),
           c.id_crm, c.cliente, s.corto,
           case when c.zona is null then 'sin zona: te toca'
                else coalesce((select p.nombre from public.zonas z join public.perfiles p on p.id = z.edn_id where z.zona = c.zona), 'zona sin EDN: te toca') end,
           'Recabar documentación de Crédito Express · lista del ' || public.fecha_corta(ce.fecha_lista),
           'Ver cliente', case when c.zona is null or not exists (select 1 from public.zonas z where z.zona = c.zona and z.edn_id is not null) then 1 else 0 end, null
    from public._credito_express_pendiente() ce
    join lateral (select * from public.clientes c2 where c2.cuenta = ce.idcliente order by c2.id_crm limit 1) c on true
    left join public.subsegmentos s on s.subsegmento = c.subsegmento
  )
  select jsonb_build_object(
    'filas', coalesce((select jsonb_agg(to_jsonb(f) order by f.prioridad, f.orden desc) from
                        (select * from filas where prioridad < 11
                         union all (select * from filas where prioridad = 11 order by orden desc limit 15)
                         union all (select * from filas where prioridad = 12 order by orden desc limit 15)
                         union all select * from filas where prioridad = 13) f), '[]'),
    'avisos', coalesce((select jsonb_agg(to_jsonb(a) order by a.orden, a.fecha desc) from public._avisos_incorporacion() a), '[]'),
    'tripartitas', public._tripartitas_mias(),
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

-- ---------------------------------------------------------------- agenda de Armando (comercial) y de las ejecutivas
-- Avisos, tripartitas y resumen por EDN del mes de la última venta (avance vs meta de cuentas y piezas, D-48).
create or replace function public.agenda_comercial()
returns jsonb
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  v_rol public.rol_usuario := public.rol_actual();
  v_al  date := coalesce((select max(fecha) from public.ventas), current_date);
begin
  if v_rol is null or v_rol not in ('comercial', 'admin', 'negociacion') then
    raise exception 'CRM: No tienes acceso a esta agenda';
  end if;
  if v_rol = 'negociacion' then
    -- Las ejecutivas de negociación solo ven sus llamadas tripartitas.
    return jsonb_build_object('tripartitas', public._tripartitas_mias(), 'avisos', '[]'::jsonb, 'edn', '[]'::jsonb);
  end if;
  return jsonb_build_object(
    'datos_al', v_al,
    'avisos', coalesce((select jsonb_agg(to_jsonb(a) order by a.orden, a.fecha desc) from public._avisos_incorporacion() a), '[]'),
    'tripartitas', public._tripartitas_mias(),
    'edn', public.desempeno_edn(extract(year from v_al)::int, null, extract(month from v_al)::int));
end $$;
revoke execute on function public.agenda_comercial() from public, anon;
grant execute on function public.agenda_comercial() to authenticated;
