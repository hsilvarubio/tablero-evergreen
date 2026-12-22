-- 0015 · C02-E4: incorporación en el lenguaje del formato de Comercial (D-56), campos de Armando y competencia.
-- El expediente automático (D-54) vive en registrar_interaccion (0014). Idempotente.

-- ---------------------------------------------------------------- estatus comercial (D-56, T-20)
-- Lo que ve el usuario; no cambia las etapas internas.
create or replace function public.estatus_comercial(p_etapa public.etapa_expediente, p_estado public.estado_expediente,
                                                    p_prop public.estatus_operacion, p_ca public.validacion_ca)
returns text
language sql immutable
set search_path = public, pg_temp
as $$
  select case
    when p_estado = 'perdido' then 'sin_interes'
    when p_etapa = 'incorporado' then 'incorporado'
    when p_etapa = 'por_tomar' then 'nuevo'
    when p_etapa in ('presentacion', 'inteligencia') then 'seguimiento'
    when p_etapa = 'propuesta' and p_prop = 'cotizacion_enviada' then 'cotizacion'
    when p_etapa = 'propuesta' and p_prop = 'en_negociacion' then 'negociacion'
    when p_etapa = 'propuesta' and p_prop = 'ganada' then 'ok_venta'
    when p_etapa = 'propuesta' then 'seguimiento'
    when p_etapa = 'conexion_ca' and p_ca = 'aceptada' then 'ok_cav'
    when p_etapa = 'conexion_ca' then 'ok_venta'
  end
$$;
grant execute on function public.estatus_comercial(public.etapa_expediente, public.estado_expediente, public.estatus_operacion, public.validacion_ca) to authenticated, service_role;
revoke execute on function public.estatus_comercial(public.etapa_expediente, public.estado_expediente, public.estatus_operacion, public.validacion_ca) from public, anon;

-- ---------------------------------------------------------------- competencia (D-56)
create table if not exists public.expediente_competencia (
  id                 uuid primary key default gen_random_uuid(),
  expediente_id      uuid not null references public.expedientes (id) on delete cascade,
  competencia        text not null,
  marcas             text,
  aplicacion         text,
  medida             text,
  precio             numeric(14, 2) check (precio is null or precio >= 0),
  promociones        text,
  evidencia          boolean,
  llamada_validacion boolean,
  observaciones      text,
  creado_por         uuid references public.perfiles (id) on delete set null,
  creado_en          timestamptz not null default now()
);
create index if not exists expediente_competencia_exp_idx on public.expediente_competencia (expediente_id);
alter table public.expediente_competencia enable row level security;
revoke all on public.expediente_competencia from anon, authenticated;
grant select on public.expediente_competencia to authenticated;     -- escriben solo funciones
grant all on public.expediente_competencia to service_role;
-- La lee quien puede leer el expediente (la RLS de expedientes aplica dentro del exists).
drop policy if exists competencia_leer on public.expediente_competencia;
create policy competencia_leer on public.expediente_competencia for select to authenticated
  using ((select public.rol_actual()) is not null
         and exists (select 1 from public.expedientes e where e.id = expediente_competencia.expediente_id));

create or replace function public.guardar_competencia(p_expediente uuid, p jsonb, p_id uuid default null)
returns uuid
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare v_id uuid;
begin
  perform public._exigir_puente();
  if not exists (select 1 from public.expedientes where id = p_expediente) then raise exception 'CRM: El expediente no existe'; end if;
  if nullif(trim(coalesce(p->>'competencia', '')), '') is null then raise exception 'CRM: Indica la competencia que lo atiende'; end if;
  if p_id is null then
    insert into public.expediente_competencia (expediente_id, competencia, marcas, aplicacion, medida, precio, promociones,
                                               evidencia, llamada_validacion, observaciones, creado_por)
    values (p_expediente, trim(p->>'competencia'), nullif(trim(p->>'marcas'), ''), nullif(trim(p->>'aplicacion'), ''),
            nullif(trim(p->>'medida'), ''), nullif(p->>'precio', '')::numeric, nullif(trim(p->>'promociones'), ''),
            nullif(p->>'evidencia', '')::boolean, nullif(p->>'llamada_validacion', '')::boolean, nullif(trim(p->>'observaciones'), ''),
            auth.uid())
    returning id into v_id;
    perform public._evento(p_expediente, 'competencia', null, null, 'Agregó: ' || trim(p->>'competencia'));
  else
    update public.expediente_competencia set competencia = trim(p->>'competencia'), marcas = nullif(trim(p->>'marcas'), ''),
      aplicacion = nullif(trim(p->>'aplicacion'), ''), medida = nullif(trim(p->>'medida'), ''), precio = nullif(p->>'precio', '')::numeric,
      promociones = nullif(trim(p->>'promociones'), ''), evidencia = nullif(p->>'evidencia', '')::boolean,
      llamada_validacion = nullif(p->>'llamada_validacion', '')::boolean, observaciones = nullif(trim(p->>'observaciones'), '')
    where id = p_id and expediente_id = p_expediente
    returning id into v_id;
    if v_id is null then raise exception 'CRM: El renglón no existe'; end if;
    perform public._evento(p_expediente, 'competencia', null, null, 'Editó: ' || trim(p->>'competencia'));
  end if;
  return v_id;
end $$;

create or replace function public.borrar_competencia(p_id uuid)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare r public.expediente_competencia;
begin
  perform public._exigir_puente();
  delete from public.expediente_competencia where id = p_id returning * into r;
  if r.id is null then raise exception 'CRM: El renglón no existe'; end if;
  perform public._evento(r.expediente_id, 'competencia', null, null, 'Quitó: ' || r.competencia);
end $$;
revoke execute on function public.guardar_competencia(uuid, jsonb, uuid) from public, anon;
revoke execute on function public.borrar_competencia(uuid) from public, anon;
grant execute on function public.guardar_competencia(uuid, jsonb, uuid) to authenticated;
grant execute on function public.borrar_competencia(uuid) to authenticated;

-- ---------------------------------------------------------------- campos del formato de Armando (D-56)
-- Se editan en cualquier etapa mientras el expediente no esté perdido.
create or replace function public.guardar_datos_comercial(p_id uuid, p jsonb)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  e public.expedientes;
  v_campo text;
  v_cambios text[] := '{}';
begin
  perform public._exigir_puente();
  select * into e from public.expedientes where id = p_id for update;
  if not found then raise exception 'CRM: El expediente no existe'; end if;
  if e.estado = 'perdido' then raise exception 'CRM: El expediente está en Cte. Sin Interés'; end if;
  for v_campo in select jsonb_object_keys(p) loop
    if not v_campo = any (array['num_bases', 'estados', 'monto_potencial_mes', 'acuerdos', 'proxima_accion', 'proxima_fecha']) then
      raise exception 'CRM: El campo % no se edita aquí', v_campo;
    end if;
    v_cambios := v_cambios || v_campo;
  end loop;
  if nullif(p->>'monto_potencial_mes', '')::numeric < 0 then raise exception 'CRM: El monto potencial no puede ser negativo'; end if;
  update public.expedientes set
    num_bases = case when p ? 'num_bases' then nullif(trim(p->>'num_bases'), '') else num_bases end,
    estados = case when p ? 'estados' then nullif(trim(p->>'estados'), '') else estados end,
    monto_potencial_mes = case when p ? 'monto_potencial_mes' then nullif(p->>'monto_potencial_mes', '')::numeric else monto_potencial_mes end,
    acuerdos = case when p ? 'acuerdos' then nullif(trim(p->>'acuerdos'), '') else acuerdos end,
    proxima_accion = case when p ? 'proxima_accion' then nullif(trim(p->>'proxima_accion'), '') else proxima_accion end,
    proxima_fecha = case when p ? 'proxima_fecha' then nullif(p->>'proxima_fecha', '')::date else proxima_fecha end
  where id = p_id;
  if array_length(v_cambios, 1) > 0 then
    perform public._evento(p_id, 'datos', e.etapa::text, e.etapa::text, array_to_string(v_cambios, ', '));
  end if;
end $$;
revoke execute on function public.guardar_datos_comercial(uuid, jsonb) from public, anon;
grant execute on function public.guardar_datos_comercial(uuid, jsonb) to authenticated;

-- ---------------------------------------------------------------- kanban v2 (8 columnas de D-56)
-- p_estado null = todos (activos, pausados marcados y Cte. Sin Interés).
drop function if exists public.kanban_expedientes(public.estado_expediente);
create or replace function public.kanban_expedientes(p_estado public.estado_expediente default null)
returns table (
  id uuid, etapa public.etapa_expediente, estado public.estado_expediente, motivo_estado text, estatus text,
  nombre text, subsegmento text, zona text, edn_id uuid, edn text, dias_etapa int, fecha_etapa timestamptz,
  pres_resultado public.resultado_presentacion, pres_fecha date, prop_estatus public.estatus_operacion,
  ca_validacion public.validacion_ca, ca_motivo_regreso text, meses_con_compra int, primera_compra date,
  credito public.estatus_credito, faltan text[], monto_potencial_mes numeric, proxima_accion text, proxima_fecha date,
  entregado_hr timestamptz)
language sql stable security invoker
set search_path = public, pg_temp
as $$
  select e.id, e.etapa, e.estado, e.motivo_estado, public.estatus_comercial(e.etapa, e.estado, e.prop_estatus, e.ca_validacion),
         c.nombre, c.subsegmento, c.zona, e.edn_id,
         (select p.nombre from public.perfiles p where p.id = e.edn_id),
         (current_date - e.fecha_etapa::date), e.fecha_etapa,
         e.pres_resultado, e.pres_fecha, e.prop_estatus, e.ca_validacion, e.ca_motivo_regreso,
         e.meses_con_compra, e.primera_compra,
         (select b.estatus from public.credito_bitacora b where b.expediente_id = e.id order by b.fecha desc limit 1),
         public.faltantes_expediente(e), e.monto_potencial_mes, e.proxima_accion, e.proxima_fecha, e.creado_en
  from public.expedientes e join public.cuentas c on c.id = e.cuenta_id
  where p_estado is null or e.estado = p_estado
  order by e.fecha_etapa
$$;
revoke execute on function public.kanban_expedientes(public.estado_expediente) from public, anon;
grant execute on function public.kanban_expedientes(public.estado_expediente) to authenticated;
