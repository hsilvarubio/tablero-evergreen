-- 0009 · Expediente de incorporación, entrega al Centro de Atención (C01-E6, D-07, D-18).
-- Toda acción deja renglón en expediente_eventos. Los obligatorios se validan aquí (y en pantalla).

create or replace function public._evento(p_exp uuid, p_evento text, p_de text, p_a text, p_detalle text)
returns void
language sql security definer
set search_path = public, pg_temp
as $$
  insert into public.expediente_eventos (expediente_id, evento, de, a, usuario_id, detalle)
  values (p_exp, p_evento, p_de, p_a, auth.uid(), p_detalle)
$$;
revoke execute on function public._evento(uuid, text, text, text, text) from public, anon, authenticated;

create or replace function public._exigir_puente()
returns void
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
begin
  if public.rol_actual() is null or public.rol_actual() not in ('puente', 'admin') then
    raise exception 'CRM: Solo Héctor Real mueve el expediente';
  end if;
end $$;
revoke execute on function public._exigir_puente() from public, anon, authenticated;

-- Lo que falta para avanzar desde la etapa actual (texto para tarjetas y validación).
create or replace function public.faltantes_expediente(e public.expedientes)
returns text[]
language plpgsql stable
set search_path = public, pg_temp
as $$
declare f text[] := '{}';
begin
  case e.etapa
    when 'presentacion' then
      if e.pres_medio is null then f := f || 'medio'::text; end if;
      if e.pres_fecha is null then f := f || 'fecha'::text; end if;
      if e.pres_resultado is distinct from 'realizada' then f := f || 'resultado: realizada'::text; end if;
    when 'inteligencia' then
      if coalesce(trim(e.int_decide_nombre), '') = '' or coalesce(trim(e.int_decide_puesto), '') = '' then f := f || 'quién decide'::text; end if;
      if e.int_consumo_mes is null then f := f || 'consumo llantas/mes'::text; end if;
      if coalesce(trim(e.int_compra_a), '') = '' then f := f || 'a quién le compran'::text; end if;
    when 'propuesta' then
      if e.prop_volumen_mes is null then f := f || 'volumen'::text; end if;
      if coalesce(trim(e.prop_precio_condiciones), '') = '' then f := f || 'precio y condiciones'::text; end if;
      if e.prop_estatus is distinct from 'ganada' then f := f || 'estatus: ganada'::text; end if;
    when 'conexion_ca' then
      if coalesce(trim(e.ca_ejecutivo), '') = '' then f := f || 'ejecutivo del CA'::text; end if;
      if coalesce(trim(e.ca_id_crm), '') = '' then f := f || 'No. de cliente CRM'::text; end if;
      if coalesce(trim(e.ca_quien_pide), '') = '' then f := f || 'quién pide'::text; end if;
      if coalesce(trim(e.ca_quien_paga), '') = '' then f := f || 'quién paga'::text; end if;
    else
      null;
  end case;
  return f;
end $$;
revoke execute on function public.faltantes_expediente(public.expedientes) from public, anon;
grant execute on function public.faltantes_expediente(public.expedientes) to authenticated;

-- Tomar (desde Por tomar): responsable = Héctor Real, pasa a Presentación.
create or replace function public.tomar_expediente(p_id uuid)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  e public.expedientes;
  v_resp uuid;
begin
  perform public._exigir_puente();
  select * into e from public.expedientes where id = p_id for update;
  if not found then raise exception 'CRM: El expediente no existe'; end if;
  if e.etapa <> 'por_tomar' or e.estado <> 'activo' then
    raise exception 'CRM: El expediente ya fue tomado';
  end if;
  v_resp := case when public.rol_actual() = 'puente' then auth.uid()
                 else (select id from public.perfiles where rol = 'puente' and activo order by creado_en limit 1) end;
  update public.expedientes set responsable_id = coalesce(v_resp, auth.uid()), etapa = 'presentacion',
    pres_resultado = coalesce(pres_resultado, 'por_agendar'), fecha_etapa = now()
  where id = p_id;
  perform public._evento(p_id, 'etapa', 'por_tomar', 'presentacion', 'Tomado por Héctor Real');
end $$;

-- Guardar sin cambiar de etapa: solo los campos de la etapa actual.
create or replace function public.guardar_expediente(p_id uuid, p jsonb)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  e public.expedientes;
  v_permitidos text[];
  v_campo text;
  v_cambios text[] := '{}';
begin
  perform public._exigir_puente();
  select * into e from public.expedientes where id = p_id for update;
  if not found then raise exception 'CRM: El expediente no existe'; end if;
  if e.estado <> 'activo' then raise exception 'CRM: El expediente no está activo'; end if;
  v_permitidos := case e.etapa
    when 'presentacion' then array['pres_medio', 'pres_fecha', 'pres_resultado']
    when 'inteligencia' then array['int_decide_nombre', 'int_decide_puesto', 'int_decide_contacto', 'int_consumo_mes', 'int_compra_a', 'int_condiciones']
    when 'propuesta' then array['prop_volumen_mes', 'prop_precio_condiciones', 'prop_credito_monto', 'prop_credito_dias', 'prop_guia', 'prop_estatus']
    when 'conexion_ca' then array['ca_ejecutivo', 'ca_id_crm', 'ca_quien_pide', 'ca_quien_paga']
    else array[]::text[] end;
  for v_campo in select jsonb_object_keys(p) loop
    if not v_campo = any (v_permitidos) then
      raise exception 'CRM: El campo % no se edita en esta etapa', v_campo;
    end if;
    v_cambios := v_cambios || v_campo;
  end loop;
  if e.etapa = 'conexion_ca' and e.ca_validacion = 'pendiente' then
    raise exception 'CRM: La entrega espera validación del Centro de Atención';
  end if;

  update public.expedientes set
    pres_medio = case when p ? 'pres_medio' then nullif(p->>'pres_medio', '')::public.tipo_interaccion else pres_medio end,
    pres_fecha = case when p ? 'pres_fecha' then nullif(p->>'pres_fecha', '')::date else pres_fecha end,
    pres_resultado = case when p ? 'pres_resultado' then nullif(p->>'pres_resultado', '')::public.resultado_presentacion else pres_resultado end,
    int_decide_nombre = case when p ? 'int_decide_nombre' then nullif(trim(p->>'int_decide_nombre'), '') else int_decide_nombre end,
    int_decide_puesto = case when p ? 'int_decide_puesto' then nullif(trim(p->>'int_decide_puesto'), '') else int_decide_puesto end,
    int_decide_contacto = case when p ? 'int_decide_contacto' then nullif(trim(p->>'int_decide_contacto'), '') else int_decide_contacto end,
    int_consumo_mes = case when p ? 'int_consumo_mes' then nullif(p->>'int_consumo_mes', '')::int else int_consumo_mes end,
    int_compra_a = case when p ? 'int_compra_a' then nullif(trim(p->>'int_compra_a'), '') else int_compra_a end,
    int_condiciones = case when p ? 'int_condiciones' then nullif(trim(p->>'int_condiciones'), '') else int_condiciones end,
    prop_volumen_mes = case when p ? 'prop_volumen_mes' then nullif(p->>'prop_volumen_mes', '')::int else prop_volumen_mes end,
    prop_precio_condiciones = case when p ? 'prop_precio_condiciones' then nullif(trim(p->>'prop_precio_condiciones'), '') else prop_precio_condiciones end,
    prop_credito_monto = case when p ? 'prop_credito_monto' then nullif(p->>'prop_credito_monto', '')::numeric else prop_credito_monto end,
    prop_credito_dias = case when p ? 'prop_credito_dias' then nullif(p->>'prop_credito_dias', '')::int else prop_credito_dias end,
    prop_guia = case when p ? 'prop_guia' then nullif(trim(p->>'prop_guia'), '') else prop_guia end,
    prop_estatus = case when p ? 'prop_estatus' then nullif(p->>'prop_estatus', '')::public.estatus_operacion else prop_estatus end,
    prop_estatus_en = case when p ? 'prop_estatus' and (p->>'prop_estatus') is distinct from prop_estatus::text then now() else prop_estatus_en end,
    ca_ejecutivo = case when p ? 'ca_ejecutivo' then nullif(trim(p->>'ca_ejecutivo'), '') else ca_ejecutivo end,
    ca_id_crm = case when p ? 'ca_id_crm' then nullif(trim(p->>'ca_id_crm'), '') else ca_id_crm end,
    ca_quien_pide = case when p ? 'ca_quien_pide' then nullif(trim(p->>'ca_quien_pide'), '') else ca_quien_pide end,
    ca_quien_paga = case when p ? 'ca_quien_paga' then nullif(trim(p->>'ca_quien_paga'), '') else ca_quien_paga end
  where id = p_id;

  if array_length(v_cambios, 1) > 0 then
    perform public._evento(p_id, 'datos', e.etapa::text, e.etapa::text, array_to_string(v_cambios, ', '));
  end if;

  -- Propuesta perdida: el expediente pasa a Perdido (E6).
  if e.etapa = 'propuesta' and p->>'prop_estatus' = 'perdida' then
    update public.expedientes set estado = 'perdido', motivo_estado = 'Propuesta perdida' where id = p_id;
    perform public._evento(p_id, 'estado', e.estado::text, 'perdido', 'Propuesta perdida');
  end if;
end $$;

-- Avanzar a la siguiente etapa (valida obligatorios en la base).
create or replace function public.avanzar_expediente(p_id uuid)
returns public.etapa_expediente
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  e public.expedientes;
  v_f text[];
  v_sig public.etapa_expediente;
begin
  perform public._exigir_puente();
  select * into e from public.expedientes where id = p_id for update;
  if not found then raise exception 'CRM: El expediente no existe'; end if;
  if e.estado <> 'activo' then raise exception 'CRM: El expediente no está activo'; end if;
  if e.etapa = 'por_tomar' then raise exception 'CRM: Primero toma el expediente'; end if;
  if e.etapa = 'conexion_ca' then raise exception 'CRM: Pasa a Incorporado solo cuando el Centro de Atención acepta y hay compras en 2 meses'; end if;
  if e.etapa = 'incorporado' then raise exception 'CRM: El expediente ya está incorporado'; end if;
  v_f := public.faltantes_expediente(e);
  if array_length(v_f, 1) > 0 then
    raise exception 'CRM: Faltan datos para avanzar: %', array_to_string(v_f, ', ');
  end if;
  v_sig := case e.etapa when 'presentacion' then 'inteligencia'::public.etapa_expediente
                        when 'inteligencia' then 'propuesta'::public.etapa_expediente
                        when 'propuesta' then 'conexion_ca'::public.etapa_expediente end;
  update public.expedientes set etapa = v_sig, fecha_etapa = now(),
    ca_id_crm = case when v_sig = 'conexion_ca' then coalesce(ca_id_crm, (select c.id_crm from public.cuentas c where c.id = e.cuenta_id)) else ca_id_crm end
  where id = p_id;
  perform public._evento(p_id, 'etapa', e.etapa::text, v_sig::text, null);
  return v_sig;
end $$;

-- Entregar al Centro de Atención.
create or replace function public.entregar_ca(p_id uuid)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  e public.expedientes;
  v_f text[];
begin
  perform public._exigir_puente();
  select * into e from public.expedientes where id = p_id for update;
  if not found then raise exception 'CRM: El expediente no existe'; end if;
  if e.etapa <> 'conexion_ca' or e.estado <> 'activo' then
    raise exception 'CRM: Solo se entrega en la etapa Conexión CA';
  end if;
  if e.ca_validacion = 'pendiente' then raise exception 'CRM: Ya está entregado y espera validación'; end if;
  if e.ca_validacion = 'aceptada' then raise exception 'CRM: El Centro de Atención ya lo aceptó'; end if;
  v_f := public.faltantes_expediente(e);
  if array_length(v_f, 1) > 0 then
    raise exception 'CRM: Faltan datos para entregar: %', array_to_string(v_f, ', ');
  end if;
  update public.expedientes set ca_entregado_en = now(), ca_validacion = 'pendiente',
    ca_validado_por = null, ca_validado_en = null
  where id = p_id;
  perform public._evento(p_id, 'entregado', coalesce(e.ca_validacion::text, 'sin_entregar'), 'pendiente',
                         case when e.ca_validacion = 'regresada' then 'Reentrega tras: ' || e.ca_motivo_regreso end);
end $$;

-- Israel acepta o regresa (únicas acciones de coord_ca, por RPC).
create or replace function public.aceptar_entrega(p_id uuid)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare e public.expedientes;
begin
  if public.rol_actual() is null or public.rol_actual() not in ('coord_ca', 'admin') then
    raise exception 'CRM: Solo el Centro de Atención valida entregas';
  end if;
  select * into e from public.expedientes where id = p_id for update;
  if not found then raise exception 'CRM: El expediente no existe'; end if;
  if e.etapa <> 'conexion_ca' or e.ca_validacion is distinct from 'pendiente' then
    raise exception 'CRM: No hay entrega pendiente';
  end if;
  update public.expedientes set ca_validacion = 'aceptada', ca_validado_por = auth.uid(), ca_validado_en = now(),
    ca_motivo_regreso = null
  where id = p_id;
  perform public._evento(p_id, 'validacion', 'pendiente', 'aceptada', null);
  perform public._recalcular_expediente(p_id);
end $$;

create or replace function public.regresar_entrega(p_id uuid, p_motivo text, p_detalle text default null)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  e public.expedientes;
  v_motivo text := nullif(trim(coalesce(p_motivo, '')), '');
begin
  if public.rol_actual() is null or public.rol_actual() not in ('coord_ca', 'admin') then
    raise exception 'CRM: Solo el Centro de Atención valida entregas';
  end if;
  if v_motivo is null then raise exception 'CRM: El motivo es obligatorio'; end if;
  select * into e from public.expedientes where id = p_id for update;
  if not found then raise exception 'CRM: El expediente no existe'; end if;
  if e.etapa <> 'conexion_ca' or e.ca_validacion is distinct from 'pendiente' then
    raise exception 'CRM: No hay entrega pendiente';
  end if;
  update public.expedientes set ca_validacion = 'regresada', ca_validado_por = auth.uid(), ca_validado_en = now(),
    ca_motivo_regreso = v_motivo || coalesce(': ' || nullif(trim(p_detalle), ''), '')
  where id = p_id;
  perform public._evento(p_id, 'validacion', 'pendiente', 'regresada',
                         v_motivo || coalesce(': ' || nullif(trim(p_detalle), ''), ''));
end $$;

-- Activo / Pausado / Perdido (motivo obligatorio para Pausado y Perdido).
create or replace function public.cambiar_estado_expediente(p_id uuid, p_estado public.estado_expediente, p_motivo text default null)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare e public.expedientes;
begin
  perform public._exigir_puente();
  select * into e from public.expedientes where id = p_id for update;
  if not found then raise exception 'CRM: El expediente no existe'; end if;
  if p_estado = e.estado then return; end if;
  if p_estado in ('pausado', 'perdido') and nullif(trim(coalesce(p_motivo, '')), '') is null then
    raise exception 'CRM: El motivo es obligatorio para Pausado y Perdido';
  end if;
  update public.expedientes set estado = p_estado,
    motivo_estado = case when p_estado = 'activo' then null else trim(p_motivo) end
  where id = p_id;
  perform public._evento(p_id, 'estado', e.estado::text, p_estado::text, nullif(trim(coalesce(p_motivo, '')), ''));
end $$;

do $$
declare f text;
begin
  foreach f in array array[
    'public.tomar_expediente(uuid)', 'public.guardar_expediente(uuid, jsonb)', 'public.avanzar_expediente(uuid)',
    'public.entregar_ca(uuid)', 'public.aceptar_entrega(uuid)', 'public.regresar_entrega(uuid, text, text)',
    'public.cambiar_estado_expediente(uuid, public.estado_expediente, text)'] loop
    execute format('revoke execute on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $$;

-- Kanban (E6 §1): tarjetas con lo que falta; filtrado por RLS del que llama (security invoker).
-- 0015 le agrega columnas: sin quitarla antes, reaplicar este archivo falla (C04-E5).
-- Si se vuelve a pegar solo este archivo, hay que correr después 0015 y 0027: aquí queda la versión de C-01.
drop function if exists public.kanban_expedientes(public.estado_expediente);
create or replace function public.kanban_expedientes(p_estado public.estado_expediente default 'activo')
returns table (
  id uuid, etapa public.etapa_expediente, estado public.estado_expediente, motivo_estado text,
  nombre text, subsegmento text, zona text, edn_id uuid, edn text, dias_etapa int, fecha_etapa timestamptz,
  pres_resultado public.resultado_presentacion, pres_fecha date, prop_estatus public.estatus_operacion,
  ca_validacion public.validacion_ca, ca_motivo_regreso text, meses_con_compra int, primera_compra date,
  credito public.estatus_credito, faltan text[])
language sql stable security invoker
set search_path = public, pg_temp
as $$
  select e.id, e.etapa, e.estado, e.motivo_estado, c.nombre, c.subsegmento, c.zona, e.edn_id,
         (select p.nombre from public.perfiles p where p.id = e.edn_id),
         (current_date - e.fecha_etapa::date), e.fecha_etapa,
         e.pres_resultado, e.pres_fecha, e.prop_estatus, e.ca_validacion, e.ca_motivo_regreso,
         e.meses_con_compra, e.primera_compra,
         (select b.estatus from public.credito_bitacora b where b.expediente_id = e.id order by b.fecha desc limit 1),
         public.faltantes_expediente(e)
  from public.expedientes e join public.cuentas c on c.id = e.cuenta_id
  where e.estado = p_estado
  order by e.fecha_etapa
$$;
revoke execute on function public.kanban_expedientes(public.estado_expediente) from public, anon;
grant execute on function public.kanban_expedientes(public.estado_expediente) to authenticated;
