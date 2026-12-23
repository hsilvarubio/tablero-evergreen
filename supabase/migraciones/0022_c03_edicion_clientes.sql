-- C-03 E8 · Edición de clientes y cambios por impactar en CRM (D-73, D-74, D-75, D-80). Idempotente.
-- Decisiones técnicas del arquitecto (T-24 a T-31 en docs/reportes/C-03.md):
--  · El valor editado se escribe en clientes (la copia del CRM en la beta) y cambios_crm guarda el valor del CRM;
--    después de cada carga de CRM, conciliar_cambios_crm() vuelve a aplicar lo pendiente (D-75) o lo cierra.
--  · Los contactos editados o nuevos viven en contactos_beta (la carga de CONTACTOS no los toca).
--  · cambios_crm es bitácora: nadie la edita ni la borra; solo cambia de estado por funciones.

do $$ begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

-- ---------------------------------------------------------------- catálogo Abreviacion → EDN (D-67)
-- Se crea aquí porque el permiso de edición del EDN depende de él (D-74); lo siembra E2.
create table if not exists public.edn_abreviacion (
  abreviacion text primary key check (abreviacion = upper(trim(abreviacion)) and abreviacion <> ''),
  perfil_id   uuid not null references public.perfiles (id),
  creado_en   timestamptz not null default now()
);
create index if not exists edn_abreviacion_perfil_idx on public.edn_abreviacion (perfil_id);
alter table public.edn_abreviacion enable row level security;
revoke all on public.edn_abreviacion from anon, authenticated;
grant select on public.edn_abreviacion to authenticated;
grant insert, update, delete on public.edn_abreviacion to authenticated;
grant select, insert, update, delete on public.edn_abreviacion to service_role;
drop policy if exists edn_abreviacion_leer on public.edn_abreviacion;
create policy edn_abreviacion_leer on public.edn_abreviacion for select to authenticated
  using ((select public.rol_actual()) is not null);
drop policy if exists edn_abreviacion_admin on public.edn_abreviacion;
create policy edn_abreviacion_admin on public.edn_abreviacion for all to authenticated
  using ((select public.rol_actual()) = 'admin') with check ((select public.rol_actual()) = 'admin');

create or replace function public._validar_edn_abreviacion()
returns trigger
language plpgsql security definer
set search_path = public, pg_temp
as $$
begin
  new.abreviacion := upper(trim(new.abreviacion));
  if not exists (select 1 from public.perfiles p where p.id = new.perfil_id and p.rol = 'edn') then
    raise exception 'CRM: la Abreviacion solo se asigna a un EDN';
  end if;
  return new;
end $$;
revoke execute on function public._validar_edn_abreviacion() from public, anon, authenticated;
drop trigger if exists edn_abreviacion_validar on public.edn_abreviacion;
create trigger edn_abreviacion_validar before insert or update on public.edn_abreviacion
for each row execute function public._validar_edn_abreviacion();

-- EDN que corresponde a una Abreviacion (null = sin asignar: vacía o sin correspondencia).
create or replace function public.edn_de_abreviacion(p_abrev text)
returns uuid
language sql stable security definer
set search_path = public, pg_temp
as $$
  select a.perfil_id from public.edn_abreviacion a join public.perfiles p on p.id = a.perfil_id
  where a.abreviacion = upper(trim(p_abrev)) and p.activo
$$;
revoke execute on function public.edn_de_abreviacion(text) from public, anon;
grant execute on function public.edn_de_abreviacion(text) to authenticated, service_role;

-- ---------------------------------------------------------------- columnas de clientes
-- cargado_en: hora del servidor en que el renglón llegó de un archivo del CRM. La conciliación solo revisa campos
-- cuyo valor llegó después de la edición. La pone este disparador cuando escribe la carga (service_role, el script);
-- la carga desde Admin (E5) la pone ella misma. Nunca el reloj de la PC.
alter table public.clientes add column if not exists cargado_en timestamptz;
create or replace function public._clientes_cargado_en()
returns trigger
language plpgsql
set search_path = public, pg_temp
as $$
begin
  if current_user = 'service_role' then new.cargado_en := now(); end if;
  return new;
end $$;
revoke execute on function public._clientes_cargado_en() from public, anon, authenticated;
drop trigger if exists clientes_cargado_en on public.clientes;
create trigger clientes_cargado_en before insert or update on public.clientes
for each row execute function public._clientes_cargado_en();

-- ---------------------------------------------------------------- bitácora de cambios (D-73)
create table if not exists public.cambios_crm (
  id             uuid primary key default gen_random_uuid(),
  id_crm         text not null,
  cuenta         text,
  entidad        text not null check (entidad in ('cliente', 'contacto')),
  contacto_id    text,                  -- 'crm:<folio>:<folio contacto>' o 'beta:<uuid>'
  campo          text not null,
  valor_crm      text,                  -- lo que traía el CRM al editar (la conciliación compara contra esto)
  valor_anterior text,                  -- lo que se veía antes de esta edición
  valor_nuevo    text,
  comentario     text check (length(comentario) <= 500),
  creado_por     uuid references public.perfiles (id),
  creado_en      timestamptz not null default now(),
  estado         text not null default 'pendiente' check (estado in ('pendiente', 'enviado', 'impactado', 'sustituido')),
  enviado_en     timestamptz,
  enviado_por    uuid references public.perfiles (id),
  impactado_en   timestamptz,           -- también la fecha de 'sustituido' (D-80)
  valor_archivo  text,                  -- D-80: el valor distinto que trajo el CRM
  reaplicado_en  timestamptz,           -- D-75: última vez que se volvió a aplicar tras una carga
  origen_solicitud_id uuid unique,      -- migración de solicitudes_correccion (idempotente)
  aplicado       boolean not null default true  -- false: solicitud migrada que no se aplicó; la conciliación nunca la aplica
);
alter table public.cambios_crm add column if not exists aplicado boolean not null default true;
create index if not exists cambios_crm_estado_idx on public.cambios_crm (estado, creado_en desc);
create index if not exists cambios_crm_cliente_idx on public.cambios_crm (id_crm, campo, creado_en desc);
create index if not exists cambios_crm_contacto_idx on public.cambios_crm (contacto_id) where contacto_id is not null;
alter table public.cambios_crm enable row level security;
revoke all on public.cambios_crm from anon, authenticated;
grant select on public.cambios_crm to authenticated;
grant select, insert, update, delete on public.cambios_crm to service_role;  -- el disparador sigue impidiendo editar/borrar
drop policy if exists cambios_crm_leer on public.cambios_crm;
create policy cambios_crm_leer on public.cambios_crm for select to authenticated
  using ((select public.rol_actual()) = 'admin'
         or ((select public.rol_actual()) is not null and creado_por = (select auth.uid())));

-- Inmutable: solo cambia el estado y sus fechas, y solo hacia adelante. Nunca se borra (ni con service_role).
create or replace function public._cambios_crm_inmutable()
returns trigger
language plpgsql
set search_path = public, pg_temp
as $$
begin
  -- Única excepción: los datos sintéticos de las pruebas (PRUEBA_), que borran ellas mismas al terminar.
  if tg_op = 'DELETE' and old.id_crm like 'PRUEBA\_%' and current_user <> 'authenticated' then
    return old;
  end if;
  if tg_op in ('DELETE', 'TRUNCATE') then
    raise exception 'CRM: el registro de cambios no se borra';
  end if;
  if (new.id, new.id_crm, new.cuenta, new.entidad, new.contacto_id, new.campo, new.valor_crm, new.valor_anterior,
      new.valor_nuevo, new.comentario, new.creado_por, new.creado_en, new.origen_solicitud_id, new.aplicado)
     is distinct from
     (old.id, old.id_crm, old.cuenta, old.entidad, old.contacto_id, old.campo, old.valor_crm, old.valor_anterior,
      old.valor_nuevo, old.comentario, old.creado_por, old.creado_en, old.origen_solicitud_id, old.aplicado) then
    raise exception 'CRM: el registro de cambios no se edita';
  end if;
  if new.estado is distinct from old.estado and not (
       (old.estado = 'pendiente' and new.estado in ('enviado', 'impactado', 'sustituido'))
    or (old.estado = 'enviado' and new.estado in ('impactado', 'sustituido'))) then
    raise exception 'CRM: un cambio % no puede pasar a %', old.estado, new.estado;
  end if;
  return new;
end $$;
revoke execute on function public._cambios_crm_inmutable() from public, anon, authenticated;
drop trigger if exists cambios_crm_inmutable on public.cambios_crm;
create trigger cambios_crm_inmutable before update or delete on public.cambios_crm
for each row execute function public._cambios_crm_inmutable();
drop trigger if exists cambios_crm_sin_truncate on public.cambios_crm;
create trigger cambios_crm_sin_truncate before truncate on public.cambios_crm
for each statement execute function public._cambios_crm_inmutable();

-- ---------------------------------------------------------------- contactos editados o nuevos (D-73)
create table if not exists public.contactos_beta (
  id             uuid primary key default gen_random_uuid(),
  cuenta         text not null,
  sisflota_folio text,                  -- con folio: sobrescribe (o da de baja) un contacto del CRM
  cont_folio     text,
  nombre         text check (length(nombre) <= 120),
  puesto         text check (length(puesto) <= 120),
  telefono       text check (length(telefono) <= 20),
  celular        text check (length(celular) <= 20),
  email          text check (length(email) <= 120),
  activo         boolean not null default true,
  creado_por     uuid references public.perfiles (id),
  creado_en      timestamptz not null default now(),
  actualizado_en timestamptz not null default now(),
  check ((sisflota_folio is null) = (cont_folio is null))
);
drop index if exists public.contactos_beta_folio_uq;
create unique index if not exists contactos_beta_folio_cuenta_uq on public.contactos_beta (sisflota_folio, cont_folio, cuenta)
  where sisflota_folio is not null;
create index if not exists contactos_beta_cuenta_idx on public.contactos_beta (cuenta);
alter table public.contactos_beta enable row level security;
revoke all on public.contactos_beta from anon, authenticated;
grant select on public.contactos_beta to authenticated;
grant select, insert, update, delete on public.contactos_beta to service_role;
-- Mismo criterio que contactos_crm (0005) más los clientes cuya Abreviacion es del EDN (D-74).
drop policy if exists contactos_beta_leer on public.contactos_beta;
create policy contactos_beta_leer on public.contactos_beta for select to authenticated
  using ((select public.rol_actual()) <> 'edn' or exists (
    select 1 from public.clientes c where c.cuenta = contactos_beta.cuenta
      and (c.zona = (select public.zona_actual()) or public.edn_de_abreviacion(c.abreviacion) = (select auth.uid()))));

-- El EDN también lee sus clientes asignados por Abreviacion aunque sean de otra zona (D-74, D-66).
drop policy if exists clientes_leer on public.clientes;
create policy clientes_leer on public.clientes for select to authenticated
  using ((select public.rol_actual()) <> 'edn' or zona = (select public.zona_actual())
         or upper(trim(abreviacion)) in (select a.abreviacion from public.edn_abreviacion a where a.perfil_id = (select auth.uid())));
drop policy if exists contactos_leer on public.contactos_crm;
create policy contactos_leer on public.contactos_crm for select to authenticated
  using ((select public.rol_actual()) <> 'edn' or exists (
    select 1 from public.clientes c where c.cuenta = contactos_crm.cuenta
      and (c.zona = (select public.zona_actual())
           or upper(trim(c.abreviacion)) in (select a.abreviacion from public.edn_abreviacion a where a.perfil_id = (select auth.uid())))));

-- Contactos que se muestran de una cuenta: los del CRM (con su edición o baja) + los nuevos de la beta.
-- Un contacto editado cuyo folio ya no viene en el CRM se sigue mostrando como contacto de la beta.
create or replace function public._contactos_cliente(p_cuenta text)
returns table (id text, origen text, nombre text, puesto text, telefono text, celular text, email text, nombre_generico boolean)
language sql stable security definer
set search_path = public, pg_temp
as $$
  select 'crm:' || k.sisflota_folio || ':' || k.cont_folio,
         case when b.id is null then 'crm' else 'editado' end,
         case when b.id is not null then b.nombre when k.nombre_generico then null else k.contacto end,
         coalesce(b.puesto, case when b.id is null then k.puesto end),
         case when b.id is not null then b.telefono else k.telefono end,
         case when b.id is not null then b.celular else k.celular end,
         case when b.id is not null then b.email else k.email end,
         case when b.id is not null then false else k.nombre_generico end
  from public.contactos_crm k
  left join public.contactos_beta b on b.sisflota_folio = k.sisflota_folio and b.cont_folio = k.cont_folio and b.cuenta = k.cuenta
  where p_cuenta is not null and k.cuenta = p_cuenta and coalesce(b.activo, true)
  union all
  select 'beta:' || b.id, 'beta', b.nombre, b.puesto, b.telefono, b.celular, b.email, false
  from public.contactos_beta b
  where p_cuenta is not null and b.cuenta = p_cuenta and b.activo
    and (b.sisflota_folio is null or not exists (select 1 from public.contactos_crm k
         where k.sisflota_folio = b.sisflota_folio and k.cont_folio = b.cont_folio and k.cuenta = b.cuenta))
$$;
revoke execute on function public._contactos_cliente(text) from public, anon, authenticated;

-- ---------------------------------------------------------------- permisos de edición (D-74)
-- Por cliente y campo. 'contacto' = alta, edición y baja de contactos.
create or replace function public._puede_editar(p_uid uuid, p_id_crm text, p_campo text)
returns boolean
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_rol  public.rol_usuario;
  v_zona text;
  c      public.clientes;
  v_edn  uuid;
begin
  select p.rol, p.zona into v_rol, v_zona from public.perfiles p where p.id = p_uid and p.activo;
  if v_rol is null then return false; end if;
  select * into c from public.clientes where id_crm = p_id_crm;
  if not found then return false; end if;
  if p_campo in ('segmento', 'subsegmento') then
    return v_rol in ('comercial', 'admin');
  elsif p_campo in ('abreviacion', 'sucursal') then
    return v_rol in ('comercial', 'puente', 'admin');
  elsif p_campo in ('parque_vehicular', 'camiones', 'direccion', 'cp', 'poblacion', 'contacto') then
    if v_rol in ('comercial', 'puente', 'admin') then return true; end if;
    if v_rol = 'negociacion' then return p_campo = 'contacto'; end if;
    if v_rol = 'edn' then
      v_edn := public.edn_de_abreviacion(c.abreviacion);
      -- coalesce: un NULL aquí dejaría pasar a "if not ..." (cliente sin Abreviacion fuera de su zona).
      return coalesce(v_edn = p_uid, false) or coalesce(v_edn is null and c.zona is not null and c.zona = v_zona, false);
    end if;
  end if;
  return false;  -- nombre, RFC, cuenta, ID y cualquier otro: nadie (solo el CRM origen)
end $$;
revoke execute on function public._puede_editar(uuid, text, text) from public, anon, authenticated;

create or replace function public.puede_editar(p_id_crm text, p_campo text)
returns boolean
language sql stable security definer
set search_path = public, pg_temp
as $$ select public._puede_editar(auth.uid(), p_id_crm, p_campo) $$;
revoke execute on function public.puede_editar(text, text) from public, anon;
grant execute on function public.puede_editar(text, text) to authenticated;

-- ---------------------------------------------------------------- normalización y validación
-- Forma comparable de un valor (D-75): espacios, mayúsculas, números canónicos (25 = 25.0), CP sin ".0".
create or replace function public._valor_norm(p_campo text, p_valor text)
returns text
language sql immutable
set search_path = public, pg_temp
as $$
  select case
    when nullif(trim(p_valor), '') is null then null
    when p_campo in ('parque_vehicular', 'camiones') and trim(p_valor) ~ '^-?[0-9]+(\.[0-9]+)?$'
      then trim(to_char(trim(p_valor)::numeric, 'FM999999999990.999999'), '.')
    when p_campo = 'cp' then regexp_replace(trim(p_valor), '\.0+$', '')
    when p_campo in ('email') then lower(trim(p_valor))
    when p_campo in ('telefono', 'celular') then regexp_replace(p_valor, '[^0-9]', '', 'g')
    else upper(regexp_replace(trim(p_valor), '\s+', ' ', 'g')) end
$$;
revoke execute on function public._valor_norm(text, text) from public, anon, authenticated;

-- Valida y limpia un valor capturado. Regresa el texto a guardar (null = vacío) o lanza el motivo.
create or replace function public._valor_valido(p_campo text, p_valor text)
returns text
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare v text := nullif(regexp_replace(trim(coalesce(p_valor, '')), '\s+', ' ', 'g'), '');
begin
  if p_campo in ('parque_vehicular', 'camiones') then
    if v is null then return null; end if;
    if v !~ '^[0-9]{1,6}$' then raise exception 'CRM: % debe ser un número entero de 0 o más', replace(p_campo, '_', ' '); end if;
    return (v::int)::text;
  elsif p_campo = 'cp' then
    if v is not null and v !~ '^[0-9]{5}$' then raise exception 'CRM: el código postal lleva 5 dígitos'; end if;
    return v;
  elsif p_campo in ('direccion', 'poblacion') then
    if length(v) > 200 then raise exception 'CRM: el texto es demasiado largo'; end if;
    return v;
  elsif p_campo = 'abreviacion' then
    if length(v) > 40 then raise exception 'CRM: la Abreviacion es demasiado larga'; end if;
    return upper(v);
  elsif p_campo = 'sucursal' then
    if v is null then raise exception 'CRM: elige una sucursal'; end if;
    select s.sucursal into v from public.sucursales s where upper(s.sucursal) = upper(v);
    if v is null then raise exception 'CRM: la sucursal no existe en el catálogo'; end if;
    return v;
  elsif p_campo = 'subsegmento' then
    select s.subsegmento into v from public.subsegmentos s where s.subsegmento = upper(v);
    if v is null then raise exception 'CRM: el subsegmento no existe en el catálogo'; end if;
    return v;
  elsif p_campo = 'segmento' then
    if v is null or not exists (select 1 from public.clientes c where c.segmento = upper(v))
       and not exists (select 1 from public.subsegmentos s where s.segmento = upper(v)) then
      raise exception 'CRM: el segmento no existe';
    end if;
    return upper(v);
  elsif p_campo in ('nombre', 'puesto') then
    if length(v) > 120 then raise exception 'CRM: el texto es demasiado largo'; end if;
    return v;
  elsif p_campo = 'email' then
    if v is not null and (length(v) > 120 or v !~* '^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$') then
      raise exception 'CRM: el correo no tiene formato válido';
    end if;
    return lower(v);
  elsif p_campo in ('telefono', 'celular') then
    if v is null then return null; end if;
    v := regexp_replace(v, '[^0-9]', '', 'g');
    if length(v) not between 7 and 15 then raise exception 'CRM: el teléfono lleva de 7 a 15 dígitos'; end if;
    return v;
  end if;
  raise exception 'CRM: el campo % no se edita en el CRM beta', p_campo;
end $$;
revoke execute on function public._valor_valido(text, text) from public, anon, authenticated;

-- ---------------------------------------------------------------- efectos inmediatos
-- Potencial y participación (D-50; E4 cambia la fórmula aquí): uno (p_id_crm) o todos (null).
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
    potencial_llantas_mes = case when coalesce(c.camiones, 0) > 0 then round(c.camiones * v_factor / 12, 1) end,
    participacion = case when coalesce(c.camiones, 0) > 0
                         then round(coalesce(p.prom, 0) / (c.camiones * v_factor / 12), 3) end
  from (select c2.id_crm, p.prom from public.clientes c2 left join p on p.idcliente = c2.cuenta
        where p_id_crm is null or c2.id_crm = p_id_crm) p
  where p.id_crm = c.id_crm;
  get diagnostics n = row_count;
  return n;
end $$;
revoke execute on function public._calcular_potencial(text) from public, anon, authenticated;

create or replace function public.recalcular_potencial()
returns int
language plpgsql security definer
set search_path = public, pg_temp
as $$
begin
  if not (public.es_servicio() or coalesce(public.rol_actual() = 'admin', false)) then
    raise exception 'CRM: solo el administrador recalcula el potencial';
  end if;
  return public._calcular_potencial(null);
end $$;
revoke execute on function public.recalcular_potencial() from public, anon;
grant execute on function public.recalcular_potencial() to authenticated, service_role;

-- Zona de una cuenta del ERP (cuenta no es única: la zona de sus ventas es min(zona) de sus clientes).
-- Una sola cuenta: no necesita ir por mes. No quita EDN asignados (T-05); asigna si faltaba.
create or replace function public._recalcular_zona_cuenta(p_cuenta text)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare v_zona text;
begin
  if p_cuenta is null then return; end if;
  update public.clientes c set zona = s.zona
  from public.sucursales s
  where c.cuenta = p_cuenta and s.sucursal = c.sucursal and c.zona is distinct from s.zona;
  update public.clientes c set zona = null
  where c.cuenta = p_cuenta and c.zona is not null
    and not exists (select 1 from public.sucursales s where s.sucursal = c.sucursal and s.zona = c.zona);
  select min(zona) into v_zona from public.clientes where cuenta = p_cuenta;
  update public.ventas set zona = v_zona where idcliente = p_cuenta and zona is distinct from v_zona;
  update public.ventas_hist_mensual set zona = v_zona where idcliente = p_cuenta and zona is distinct from v_zona;
  update public.prospectos set zona = v_zona where idcliente = p_cuenta and v_zona is not null and zona is distinct from v_zona;
  update public.cuentas k set zona = c.zona
  from public.clientes c
  where c.cuenta = p_cuenta and k.id_crm = c.id_crm and c.zona is not null and k.zona is distinct from c.zona;
  update public.cuentas k set edn_id = z.edn_id
  from public.clientes c join public.zonas z on z.zona = c.zona
  where c.cuenta = p_cuenta and k.id_crm = c.id_crm and k.edn_id is null and z.edn_id is not null;
end $$;
revoke execute on function public._recalcular_zona_cuenta(text) from public, anon, authenticated;

-- ---------------------------------------------------------------- edición de clientes (D-73, D-74)
-- p_campos: {"parque_vehicular": "25", "cp": "83000", ...}. Solo los campos de la lista; cada cambio real deja su
-- renglón en cambios_crm y se ve de inmediato (potencial, filtro de parque, crédito por Abreviacion, zona).
create or replace function public.editar_cliente(p_id_crm text, p_campos jsonb, p_comentario text default null)
returns jsonb
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  v_uid  uuid := auth.uid();
  c      public.clientes;
  k      text;
  v_txt  text;
  v_nuevo text;
  v_ant  text;
  v_crm  text;
  v_com  text := nullif(trim(coalesce(p_comentario, '')), '');
  v_n    int := 0;
  v_zona boolean := false;
  v_pot  boolean := false;
  campos constant text[] := array['parque_vehicular', 'camiones', 'direccion', 'cp', 'poblacion',
                                  'abreviacion', 'sucursal', 'segmento', 'subsegmento'];
begin
  if public.rol_actual() is null then raise exception 'CRM: sesión no válida'; end if;
  if p_campos is null or jsonb_typeof(p_campos) <> 'object' or p_campos = '{}'::jsonb then
    raise exception 'CRM: no hay cambios que guardar';
  end if;
  if length(v_com) > 500 then raise exception 'CRM: el comentario es demasiado largo (máximo 500)'; end if;
  select * into c from public.clientes where id_crm = p_id_crm for update;
  if not found then raise exception 'CRM: el cliente no existe'; end if;
  for k in select jsonb_object_keys(p_campos) loop
    if not (k = any(campos)) then raise exception 'CRM: el campo % no se edita en el CRM beta', k; end if;
    if not public._puede_editar(v_uid, p_id_crm, k) then
      raise exception 'CRM: No tienes permiso para editar % de este cliente', replace(k, '_', ' ');
    end if;
  end loop;
  for k in select x from unnest(campos) x where p_campos ? x loop
    v_txt := case jsonb_typeof(p_campos -> k) when 'null' then null else p_campos ->> k end;
    v_nuevo := public._valor_valido(k, v_txt);
    execute format('select (%I)::text from public.clientes where id_crm = $1', k) into v_ant using p_id_crm;
    if public._valor_norm(k, v_ant) is not distinct from public._valor_norm(k, v_nuevo) then continue; end if;
    -- El valor del CRM es el de antes del primer cambio todavía abierto de ese campo.
    select x.valor_crm into v_crm from public.cambios_crm x
    where x.id_crm = p_id_crm and x.entidad = 'cliente' and x.campo = k and x.estado in ('pendiente', 'enviado')
    order by x.creado_en limit 1;
    if not found then v_crm := v_ant; end if;
    insert into public.cambios_crm (id_crm, cuenta, entidad, campo, valor_crm, valor_anterior, valor_nuevo, comentario, creado_por)
    values (p_id_crm, c.cuenta, 'cliente', k, v_crm, v_ant, v_nuevo, v_com, v_uid);
    if k in ('parque_vehicular', 'camiones') then
      execute format('update public.clientes set %I = $1::numeric where id_crm = $2', k) using v_nuevo, p_id_crm;
      v_pot := true;
    else
      execute format('update public.clientes set %I = $1 where id_crm = $2', k) using v_nuevo, p_id_crm;
    end if;
    if k = 'sucursal' then v_zona := true; end if;
    v_n := v_n + 1;
  end loop;
  if v_zona then perform public._recalcular_zona_cuenta(c.cuenta); end if;
  if v_pot then perform public._calcular_potencial(p_id_crm); end if;
  return jsonb_build_object('cambios', v_n, 'ficha', public.ficha_cliente_v2(p_id_crm, null));
end $$;
revoke execute on function public.editar_cliente(text, jsonb, text) from public, anon;
grant execute on function public.editar_cliente(text, jsonb, text) to authenticated;

-- ---------------------------------------------------------------- contactos (alta, edición, baja)
-- p_contacto_id: null = alta; 'crm:<folio>:<folio contacto>' = contacto del CRM; 'beta:<uuid>' = contacto de la beta.
create or replace function public.guardar_contacto(p_id_crm text, p_contacto_id text, p_datos jsonb, p_comentario text default null)
returns jsonb
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  v_uid  uuid := auth.uid();
  v_cta  text;
  v_com  text := nullif(trim(coalesce(p_comentario, '')), '');
  b      public.contactos_beta;
  k      public.contactos_crm;
  v_id   text := p_contacto_id;
  v_f1 text; v_f2 text;
  f      text;
  v_nuevo text; v_ant text; v_crm text;
  v_new  jsonb := '{}'::jsonb;
  v_n    int := 0;
begin
  if public.rol_actual() is null then raise exception 'CRM: sesión no válida'; end if;
  if not public._puede_editar(v_uid, p_id_crm, 'contacto') then
    raise exception 'CRM: No tienes permiso para editar los contactos de este cliente';
  end if;
  if length(v_com) > 500 then raise exception 'CRM: el comentario es demasiado largo (máximo 500)'; end if;
  if p_datos is null or jsonb_typeof(p_datos) <> 'object' then raise exception 'CRM: faltan los datos del contacto'; end if;
  if exists (select 1 from jsonb_object_keys(p_datos) x where x not in ('nombre', 'puesto', 'telefono', 'celular', 'email')) then
    raise exception 'CRM: dato de contacto no válido';
  end if;
  select cuenta into v_cta from public.clientes where id_crm = p_id_crm;
  if v_cta is null then raise exception 'CRM: el cliente no tiene cuenta del ERP'; end if;
  foreach f in array array['nombre', 'puesto', 'telefono', 'celular', 'email'] loop
    if p_datos ? f then v_new := v_new || jsonb_build_object(f, public._valor_valido(f, p_datos ->> f)); end if;
  end loop;

  if v_id is null then
    -- Alta
    if v_new ->> 'nombre' is null then raise exception 'CRM: escribe el nombre del contacto'; end if;
    insert into public.contactos_beta (cuenta, nombre, puesto, telefono, celular, email, creado_por)
    values (v_cta, v_new ->> 'nombre', v_new ->> 'puesto', v_new ->> 'telefono', v_new ->> 'celular', v_new ->> 'email', v_uid)
    returning * into b;
    v_id := 'beta:' || b.id;
    insert into public.cambios_crm (id_crm, cuenta, entidad, contacto_id, campo, valor_crm, valor_anterior, valor_nuevo, comentario, creado_por)
    values (p_id_crm, v_cta, 'contacto', v_id, 'alta', null, null,
            concat_ws(' · ', v_new ->> 'nombre', v_new ->> 'puesto', v_new ->> 'celular', v_new ->> 'telefono', v_new ->> 'email'),
            v_com, v_uid);
    return jsonb_build_object('contacto_id', v_id, 'cambios', 1);
  end if;

  if v_id like 'beta:%' then
    select * into b from public.contactos_beta where id::text = substr(v_id, 6) and cuenta = v_cta and activo for update;
    if not found then raise exception 'CRM: el contacto no existe'; end if;
  elsif v_id like 'crm:%' then
    v_f1 := split_part(v_id, ':', 2); v_f2 := split_part(v_id, ':', 3);
    select * into k from public.contactos_crm where sisflota_folio = v_f1 and cont_folio = v_f2 and cuenta = v_cta;
    select * into b from public.contactos_beta where sisflota_folio = v_f1 and cont_folio = v_f2 and cuenta = v_cta for update;
    if k.sisflota_folio is null and b.id is null then raise exception 'CRM: el contacto no existe'; end if;
    if b.id is not null and not b.activo then raise exception 'CRM: el contacto fue dado de baja'; end if;
    if b.id is null then
      -- Primera edición de un contacto del CRM: la sobrescritura parte de sus valores.
      insert into public.contactos_beta (cuenta, sisflota_folio, cont_folio, nombre, puesto, telefono, celular, email, creado_por)
      values (v_cta, v_f1, v_f2, case when k.nombre_generico then null else k.contacto end, k.puesto, k.telefono, k.celular, k.email, v_uid)
      returning * into b;
    end if;
  else
    raise exception 'CRM: el contacto no existe';
  end if;

  foreach f in array array['nombre', 'puesto', 'telefono', 'celular', 'email'] loop
    continue when not (v_new ? f);
    v_nuevo := v_new ->> f;
    v_ant := to_jsonb(b) ->> f;
    continue when public._valor_norm(f, v_ant) is not distinct from public._valor_norm(f, v_nuevo);
    if f = 'nombre' and v_nuevo is null then raise exception 'CRM: el contacto necesita nombre'; end if;
    select x.valor_crm into v_crm from public.cambios_crm x
    where x.contacto_id = v_id and x.campo = f and x.estado in ('pendiente', 'enviado') order by x.creado_en limit 1;
    if not found then
      v_crm := case when k.sisflota_folio is null then null
                    when f = 'nombre' then case when k.nombre_generico then null else k.contacto end
                    else to_jsonb(k) ->> f end;
    end if;
    insert into public.cambios_crm (id_crm, cuenta, entidad, contacto_id, campo, valor_crm, valor_anterior, valor_nuevo, comentario, creado_por)
    values (p_id_crm, v_cta, 'contacto', v_id, f, v_crm, v_ant, v_nuevo, v_com, v_uid);
    execute format('update public.contactos_beta set %I = $1, actualizado_en = now() where id = $2', f) using v_nuevo, b.id;
    v_n := v_n + 1;
  end loop;
  return jsonb_build_object('contacto_id', v_id, 'cambios', v_n);
end $$;
revoke execute on function public.guardar_contacto(text, text, jsonb, text) from public, anon;
grant execute on function public.guardar_contacto(text, text, jsonb, text) to authenticated;

create or replace function public.baja_contacto(p_id_crm text, p_contacto_id text, p_comentario text default null)
returns jsonb
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  v_uid uuid := auth.uid();
  v_cta text;
  v_com text := nullif(trim(coalesce(p_comentario, '')), '');
  b     public.contactos_beta;
  k     public.contactos_crm;
  v_f1 text; v_f2 text;
  v_desc text;
begin
  if public.rol_actual() is null then raise exception 'CRM: sesión no válida'; end if;
  if not public._puede_editar(v_uid, p_id_crm, 'contacto') then
    raise exception 'CRM: No tienes permiso para editar los contactos de este cliente';
  end if;
  if length(v_com) > 500 then raise exception 'CRM: el comentario es demasiado largo (máximo 500)'; end if;
  select cuenta into v_cta from public.clientes where id_crm = p_id_crm;
  if p_contacto_id like 'beta:%' then
    select * into b from public.contactos_beta where id::text = substr(p_contacto_id, 6) and cuenta = v_cta and activo for update;
    if not found then raise exception 'CRM: el contacto no existe'; end if;
    v_desc := b.nombre;
    update public.contactos_beta set activo = false, actualizado_en = now() where id = b.id;
  elsif p_contacto_id like 'crm:%' then
    v_f1 := split_part(p_contacto_id, ':', 2); v_f2 := split_part(p_contacto_id, ':', 3);
    select * into k from public.contactos_crm where sisflota_folio = v_f1 and cont_folio = v_f2 and cuenta = v_cta;
    select * into b from public.contactos_beta where sisflota_folio = v_f1 and cont_folio = v_f2 and cuenta = v_cta for update;
    if k.sisflota_folio is null and b.id is null then raise exception 'CRM: el contacto no existe'; end if;
    if b.id is not null and not b.activo then raise exception 'CRM: el contacto ya estaba dado de baja'; end if;
    v_desc := coalesce(b.nombre, k.contacto);
    if b.id is null then
      insert into public.contactos_beta (cuenta, sisflota_folio, cont_folio, nombre, puesto, telefono, celular, email, activo, creado_por)
      values (v_cta, v_f1, v_f2, case when k.nombre_generico then null else k.contacto end, k.puesto, k.telefono, k.celular, k.email, false, v_uid);
    else
      update public.contactos_beta set activo = false, actualizado_en = now() where id = b.id;
    end if;
  else
    raise exception 'CRM: el contacto no existe';
  end if;
  insert into public.cambios_crm (id_crm, cuenta, entidad, contacto_id, campo, valor_crm, valor_anterior, valor_nuevo, comentario, creado_por)
  values (p_id_crm, v_cta, 'contacto', p_contacto_id, 'baja', v_desc, v_desc, null, v_com, v_uid);
  return jsonb_build_object('contacto_id', p_contacto_id, 'cambios', 1);
end $$;
revoke execute on function public.baja_contacto(text, text, text) from public, anon;
grant execute on function public.baja_contacto(text, text, text) to authenticated;

-- ---------------------------------------------------------------- Admin: cambios por impactar
create or replace function public.cambios_por_impactar(p jsonb default '{}'::jsonb)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_estado text := nullif(p->>'estado', '');
  v_desde  date := nullif(p->>'desde', '')::date;
  v_hasta  date := nullif(p->>'hasta', '')::date;
  v_usr    uuid := nullif(p->>'usuario', '')::uuid;
  v_campo  text := nullif(p->>'campo', '');
begin
  if coalesce(public.rol_actual() <> 'admin', true) then raise exception 'CRM: solo el administrador ve los cambios por impactar'; end if;
  return (select coalesce(jsonb_agg(jsonb_build_object(
      'id', x.id, 'id_crm', x.id_crm, 'cuenta', x.cuenta, 'cliente', c.cliente, 'entidad', x.entidad,
      'contacto_id', x.contacto_id, 'contacto', case when x.entidad = 'contacto' then coalesce(
          (select b.nombre from public.contactos_beta b where 'beta:' || b.id = x.contacto_id
              or 'crm:' || b.sisflota_folio || ':' || b.cont_folio = x.contacto_id limit 1),
          (select k.contacto from public.contactos_crm k where 'crm:' || k.sisflota_folio || ':' || k.cont_folio = x.contacto_id limit 1)) end,
      'campo', x.campo, 'valor_crm', x.valor_crm, 'valor_anterior', x.valor_anterior, 'valor_nuevo', x.valor_nuevo,
      'comentario', x.comentario, 'creado_por', x.creado_por, 'quien', u.nombre, 'creado_en', x.creado_en,
      'estado', x.estado, 'enviado_en', x.enviado_en, 'impactado_en', x.impactado_en, 'valor_archivo', x.valor_archivo)
      order by x.creado_en desc), '[]'::jsonb)
    from (select * from public.cambios_crm y
          where (v_estado is null or y.estado = v_estado)
            and (v_desde is null or y.creado_en >= v_desde)
            and (v_hasta is null or y.creado_en < v_hasta + 1)
            and (v_usr is null or y.creado_por = v_usr)
            and (v_campo is null or y.campo = v_campo)
          order by y.creado_en desc limit case when v_estado = 'pendiente' then null else 2000 end) x
    left join public.clientes c on c.id_crm = x.id_crm
    left join public.perfiles u on u.id = x.creado_por);
end $$;
revoke execute on function public.cambios_por_impactar(jsonb) from public, anon;
grant execute on function public.cambios_por_impactar(jsonb) to authenticated;

create or replace function public.marcar_cambios_enviados(p_ids uuid[])
returns int
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare n int;
begin
  if coalesce(public.rol_actual() <> 'admin', true) then raise exception 'CRM: solo el administrador marca cambios como enviados'; end if;
  update public.cambios_crm set estado = 'enviado', enviado_en = now(), enviado_por = auth.uid()
  where id = any(coalesce(p_ids, '{}')) and estado = 'pendiente';
  get diagnostics n = row_count;
  return n;
end $$;
revoke execute on function public.marcar_cambios_enviados(uuid[]) from public, anon;
grant execute on function public.marcar_cambios_enviados(uuid[]) to authenticated;

-- Catálogos para los formularios de edición.
create or replace function public.catalogos_edicion()
returns jsonb
language sql stable security definer
set search_path = public, pg_temp
as $$
  select case when public.rol_actual() is null then null else jsonb_build_object(
    'sucursales', (select coalesce(jsonb_agg(s.sucursal order by s.sucursal), '[]') from public.sucursales s
                   where s.sucursal not like 'PRUEBA%' or public.rol_actual() = 'admin'
                      or exists (select 1 from public.perfiles me where me.id = auth.uid() and me.nombre like 'PRUEBA%')),
    'subsegmentos', (select coalesce(jsonb_agg(jsonb_build_object('subsegmento', s.subsegmento, 'segmento', s.segmento) order by s.orden), '[]')
                     from public.subsegmentos s),
    'segmentos', (select coalesce(jsonb_agg(x order by x), '[]') from (
                    select distinct segmento as x from public.clientes where segmento is not null
                    union select segmento from public.subsegmentos where segmento is not null) t),
    'abreviaciones', (select coalesce(jsonb_agg(jsonb_build_object('abreviacion', a.abreviacion, 'edn', p.nombre) order by a.abreviacion), '[]')
                      from public.edn_abreviacion a join public.perfiles p on p.id = a.perfil_id)) end
$$;
revoke execute on function public.catalogos_edicion() from public, anon;
grant execute on function public.catalogos_edicion() to authenticated;

-- ---------------------------------------------------------------- conciliación al cargar un CRM (D-75, D-80)
-- Clientes: revisa cada campo con cambio abierto cuyo valor llegó de un archivo cargado después de la edición
-- (clientes.cargado_en). Archivo = editado → impactado; archivo = valor del CRM → se vuelve a aplicar lo editado;
-- otro valor → gana el archivo: 'sustituido' (D-80). Contactos: compara contra contactos_crm (siempre del archivo).
-- Idempotente. La llaman el script después de cargar clientes/contactos (y al inicio de --solo recalculos) y la
-- carga desde Admin (E5). p_simular = true: cuenta lo que haría y lo deshace (resumen previo de E5).
create or replace function public.conciliar_cambios_crm(p_simular boolean default false)
returns jsonb
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  r       record;
  v_arch  text;
  v_imp int := 0; v_rea int := 0; v_sus int := 0; v_pend int;
  v_cuentas text[] := '{}'; v_pot text[] := '{}';
  v_lista jsonb := '[]'::jsonb;
begin
  if not (public.es_servicio() or coalesce(public.rol_actual() = 'admin', false)) then
    raise exception 'CRM: solo el administrador concilia los cambios';
  end if;

  -- Simulación: hace todo dentro de un bloque y lo deshace al final (las variables conservan los conteos).
  begin
  -- Clientes: último cambio abierto por (id_crm, campo).
  for r in
    select distinct on (x.id_crm, x.campo) x.*, c.cargado_en
    from public.cambios_crm x join public.clientes c on c.id_crm = x.id_crm
    where x.entidad = 'cliente' and x.estado in ('pendiente', 'enviado')
    order by x.id_crm, x.campo, x.creado_en desc
  loop
    continue when r.cargado_en is null or r.cargado_en <= greatest(r.creado_en, coalesce(r.reaplicado_en, r.creado_en));
    execute format('select (%I)::text from public.clientes where id_crm = $1', r.campo) into v_arch using r.id_crm;
    if public._valor_norm(r.campo, v_arch) is not distinct from public._valor_norm(r.campo, r.valor_nuevo) then
      v_imp := v_imp + 1;
      update public.cambios_crm set estado = 'impactado', impactado_en = now()
      where id_crm = r.id_crm and entidad = 'cliente' and campo = r.campo and estado in ('pendiente', 'enviado');
    elsif public._valor_norm(r.campo, v_arch) is not distinct from public._valor_norm(r.campo, r.valor_crm) then
      -- Solo se vuelve a aplicar lo que se aplicó al editar (no las solicitudes migradas sin aplicar ni campos fuera de D-74).
      continue when not r.aplicado or r.campo not in ('parque_vehicular', 'camiones', 'direccion', 'cp', 'poblacion',
                                                     'abreviacion', 'sucursal', 'segmento', 'subsegmento');
      v_rea := v_rea + 1;
      if r.campo in ('parque_vehicular', 'camiones') then
        execute format('update public.clientes set %I = $1::numeric where id_crm = $2', r.campo) using r.valor_nuevo, r.id_crm;
        v_pot := v_pot || r.id_crm;
      else
        execute format('update public.clientes set %I = $1 where id_crm = $2', r.campo) using r.valor_nuevo, r.id_crm;
      end if;
      if r.campo = 'sucursal' then v_cuentas := v_cuentas || r.cuenta; end if;
      update public.cambios_crm set reaplicado_en = now() where id = r.id;
    else
      v_sus := v_sus + 1;
      v_lista := v_lista || jsonb_build_object('id_crm', r.id_crm, 'campo', r.campo, 'editado', r.valor_nuevo, 'archivo', v_arch);
      update public.cambios_crm set estado = 'sustituido', impactado_en = now(), valor_archivo = v_arch
      where id_crm = r.id_crm and entidad = 'cliente' and campo = r.campo and estado in ('pendiente', 'enviado');
    end if;
  end loop;

  -- Contactos del CRM editados (con folio): compara por campo contra lo que trae contactos_crm.
  for r in
    select distinct on (x.contacto_id, x.campo) x.*, k.sisflota_folio as k_folio,
           case x.campo when 'nombre' then case when k.nombre_generico then null else k.contacto end
                        when 'puesto' then k.puesto when 'telefono' then k.telefono
                        when 'celular' then k.celular when 'email' then k.email end as k_valor
    from public.cambios_crm x
    left join public.contactos_crm k on 'crm:' || k.sisflota_folio || ':' || k.cont_folio = x.contacto_id
    where x.entidad = 'contacto' and x.contacto_id like 'crm:%' and x.estado in ('pendiente', 'enviado')
    order by x.contacto_id, x.campo, x.creado_en desc
  loop
    if r.campo = 'baja' then
      if r.k_folio is null then  -- el CRM ya no lo trae
        v_imp := v_imp + 1;
        update public.cambios_crm set estado = 'impactado', impactado_en = now()
        where contacto_id = r.contacto_id and estado in ('pendiente', 'enviado');
      end if;
      continue;
    end if;
    continue when r.k_folio is null;  -- ya no viene: se sigue mostrando como contacto de la beta
    if public._valor_norm(r.campo, r.k_valor) is not distinct from public._valor_norm(r.campo, r.valor_nuevo) then
      v_imp := v_imp + 1;
      update public.cambios_crm set estado = 'impactado', impactado_en = now()
      where contacto_id = r.contacto_id and campo = r.campo and estado in ('pendiente', 'enviado');
    elsif public._valor_norm(r.campo, r.k_valor) is distinct from public._valor_norm(r.campo, r.valor_crm) then
      v_sus := v_sus + 1;
      v_lista := v_lista || jsonb_build_object('id_crm', r.id_crm, 'campo', 'contacto · ' || r.campo, 'editado', r.valor_nuevo, 'archivo', r.k_valor);
      update public.cambios_crm set estado = 'sustituido', impactado_en = now(), valor_archivo = r.k_valor
      where contacto_id = r.contacto_id and campo = r.campo and estado in ('pendiente', 'enviado');
      execute format('update public.contactos_beta set %I = $1, actualizado_en = now() where sisflota_folio = $2 and cont_folio = $3',
                     r.campo) using r.k_valor, split_part(r.contacto_id, ':', 2), split_part(r.contacto_id, ':', 3);
    end if;  -- trae el valor del CRM: la sobrescritura se conserva
  end loop;

  -- Contactos nuevos de la beta: impactados cuando el CRM trae a alguien con el mismo nombre en esa cuenta.
  for r in
    select x.contacto_id, b.id as beta_id, b.activo
    from public.cambios_crm x join public.contactos_beta b on 'beta:' || b.id = x.contacto_id
    where x.entidad = 'contacto' and x.campo in ('alta', 'baja') and x.estado in ('pendiente', 'enviado')
      and b.sisflota_folio is null
      and (exists (select 1 from public.contactos_crm k where k.cuenta = b.cuenta and not k.nombre_generico
                   and public._valor_norm('nombre', k.contacto) = public._valor_norm('nombre', b.nombre)) = b.activo)
    group by x.contacto_id, b.id, b.activo
  loop
    v_imp := v_imp + 1;
    update public.cambios_crm set estado = 'impactado', impactado_en = now()
    where contacto_id = r.contacto_id and estado in ('pendiente', 'enviado');
    update public.contactos_beta set activo = false, actualizado_en = now() where id = r.beta_id and activo;
  end loop;

  -- Sobrescrituras que ya no difieren del CRM y sin cambios abiertos: se quitan.
  delete from public.contactos_beta b
  using public.contactos_crm k
  where b.sisflota_folio = k.sisflota_folio and b.cont_folio = k.cont_folio and b.activo
    and public._valor_norm('nombre', b.nombre) is not distinct from public._valor_norm('nombre', case when k.nombre_generico then null else k.contacto end)
    and public._valor_norm('puesto', b.puesto) is not distinct from public._valor_norm('puesto', k.puesto)
    and public._valor_norm('telefono', b.telefono) is not distinct from public._valor_norm('telefono', k.telefono)
    and public._valor_norm('celular', b.celular) is not distinct from public._valor_norm('celular', k.celular)
    and public._valor_norm('email', b.email) is not distinct from public._valor_norm('email', k.email)
    and not exists (select 1 from public.cambios_crm x where x.contacto_id = 'crm:' || b.sisflota_folio || ':' || b.cont_folio
                      and x.estado in ('pendiente', 'enviado'));
  -- Efectos de lo que se volvió a aplicar.
  perform public._recalcular_zona_cuenta(x) from unnest(v_cuentas) x;
  perform public._calcular_potencial(x) from unnest(v_pot) x;

  select count(*) into v_pend from public.cambios_crm where estado in ('pendiente', 'enviado');
  if p_simular then raise exception using errcode = 'P0099', message = 'simulación'; end if;
  exception when sqlstate 'P0099' then null;
  end;
  return jsonb_build_object('impactados', v_imp, 'reaplicados', v_rea, 'sustituidos', v_sus, 'abiertos', v_pend,
                            'sustituidos_lista', v_lista, 'simulacion', p_simular);
end $$;
revoke execute on function public.conciliar_cambios_crm(boolean) from public, anon;
grant execute on function public.conciliar_cambios_crm(boolean) to authenticated, service_role;

-- ---------------------------------------------------------------- solicitudes de corrección → cambios_crm (D-73)
-- Solo las pendientes, como cambios pendientes. El valor se aplica solo si el campo es editable (D-74), el valor es
-- válido y el solicitante lo podría editar hoy; si no, queda pendiente para TI sin aplicar. Si el CRM ya trae el
-- valor propuesto, migra como impactado. Las corregidas y rechazadas se quedan en la tabla vieja como historia.
do $$
declare
  s record; v_campo text; v_cta text; v_act text; v_crm text; v_nuevo text; v_aplica boolean; v_estado text;
  v_cuentas text[] := '{}'; v_pot text[] := '{}';
begin
  for s in select * from public.solicitudes_correccion x where x.estado = 'pendiente'
             and not exists (select 1 from public.cambios_crm y where y.origen_solicitud_id = x.id)
           order by x.creado_en
  loop
    v_campo := s.campo; v_aplica := false; v_nuevo := nullif(trim(s.valor_propuesto), '');
    select cuenta into v_cta from public.clientes where id_crm = s.id_crm;
    if v_campo like 'contacto%' then
      insert into public.cambios_crm (id_crm, cuenta, entidad, campo, valor_crm, valor_anterior, valor_nuevo, comentario,
                                      creado_por, creado_en, origen_solicitud_id, aplicado)
      values (s.id_crm, v_cta, 'contacto', replace(v_campo, 'contacto_', ''), s.valor_actual, s.valor_actual, v_nuevo,
              left(concat_ws(' · ', s.comentario, 'Migrada de solicitud de corrección'), 500), s.solicitante_id, s.creado_en, s.id, false);
      continue;
    end if;
    if v_campo = 'asesor_edn' then v_campo := 'asesor'; end if;
    v_act := null;
    if v_campo in ('subsegmento', 'segmento', 'sucursal', 'parque_vehicular', 'camiones', 'status', 'rfc', 'agrupador', 'direccion', 'asesor')
       and exists (select 1 from public.clientes where id_crm = s.id_crm) then
      execute format('select (%I)::text from public.clientes where id_crm = $1', v_campo) into v_act using s.id_crm;
    end if;
    v_estado := case when v_nuevo is not null and public._valor_norm(v_campo, v_act) = public._valor_norm(v_campo, v_nuevo)
                     then 'impactado' else 'pendiente' end;
    if v_estado = 'pendiente' and v_nuevo is not null
       and v_campo in ('subsegmento', 'segmento', 'sucursal', 'parque_vehicular', 'camiones', 'direccion')
       and public._puede_editar(s.solicitante_id, s.id_crm, v_campo) then
      begin
        v_nuevo := public._valor_valido(v_campo, v_nuevo);
        v_aplica := v_nuevo is not null;
      exception when others then v_aplica := false; v_nuevo := nullif(trim(s.valor_propuesto), '');
      end;
    end if;
    -- El valor del CRM es el de antes del primer cambio abierto de ese campo (varias solicitudes del mismo cliente).
    select x.valor_crm into v_crm from public.cambios_crm x
    where x.id_crm = s.id_crm and x.entidad = 'cliente' and x.campo = v_campo and x.estado in ('pendiente', 'enviado')
    order by x.creado_en limit 1;
    if not found then v_crm := v_act; end if;
    insert into public.cambios_crm (id_crm, cuenta, entidad, campo, valor_crm, valor_anterior, valor_nuevo, comentario,
                                    creado_por, creado_en, estado, impactado_en, origen_solicitud_id, aplicado)
    values (s.id_crm, v_cta, 'cliente', v_campo, v_crm, v_act, v_nuevo,
            left(concat_ws(' · ', s.comentario, 'Migrada de solicitud de corrección; valor que veía: ' || coalesce(s.valor_actual, '—')), 500),
            s.solicitante_id, s.creado_en, v_estado, case when v_estado = 'impactado' then now() end, s.id,
            v_aplica or v_estado = 'impactado');
    if v_aplica then
      if v_campo in ('parque_vehicular', 'camiones') then
        execute format('update public.clientes set %I = $1::numeric where id_crm = $2', v_campo) using v_nuevo, s.id_crm;
        v_pot := v_pot || s.id_crm;
      else
        execute format('update public.clientes set %I = $1 where id_crm = $2', v_campo) using v_nuevo, s.id_crm;
      end if;
      if v_campo = 'sucursal' then v_cuentas := v_cuentas || v_cta; end if;
    end if;
  end loop;
  perform public._recalcular_zona_cuenta(x) from unnest(v_cuentas) x;
  perform public._calcular_potencial(x) from unnest(v_pot) x;
end $$;

-- El flujo viejo se retira: la tabla queda de solo lectura para admin.
drop policy if exists solicitudes_crear on public.solicitudes_correccion;
drop policy if exists solicitudes_atender on public.solicitudes_correccion;
drop policy if exists solicitudes_leer on public.solicitudes_correccion;
create policy solicitudes_leer on public.solicitudes_correccion for select to authenticated
  using ((select public.rol_actual()) = 'admin');
revoke insert, update, delete on public.solicitudes_correccion from authenticated;
drop function if exists public.atender_solicitud(uuid, public.estado_solicitud);

-- ---------------------------------------------------------------- ficha, contexto y búsqueda
-- ficha_cliente (0007): el EDN también abre sus clientes asignados por Abreviacion (D-74).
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

-- Ficha v2 (0014) + datos editables, marcas "pendiente de CRM", permisos por campo y contactos de la beta (D-73).
create or replace function public.ficha_cliente_v2(p_id_crm text default null, p_prospecto uuid default null)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_base jsonb := public.ficha_cliente(p_id_crm, p_prospecto);  -- valida acceso (D-33, D-74) y omite margen/saldos (D-25)
  c      public.clientes;
  p      public.prospectos;
  v_ce   date;
  v_edn  uuid;
begin
  if v_base is null then return null; end if;
  if p_id_crm is not null then
    select * into c from public.clientes where id_crm = p_id_crm;
    select x.fecha_lista into v_ce from public._credito_express_pendiente() x where x.idcliente = c.cuenta;
    v_edn := public.edn_de_abreviacion(c.abreviacion);
    return v_base || jsonb_build_object(
      'potencial', c.potencial_llantas_mes, 'participacion', c.participacion,
      'caida_3m', (select pct from public._caida_3m() x where x.idcliente = c.cuenta),
      'credito_express', case when v_ce is not null then jsonb_build_object('pendiente', true, 'fecha_lista', v_ce) end,
      'puede_entregar_ce', v_ce is not null and coalesce(public.rol_actual() in ('puente', 'admin')
                            or (public.rol_actual() = 'edn' and c.zona = public.zona_actual()), false),
      'cp', c.cp, 'poblacion', c.poblacion, 'abreviacion', c.abreviacion,
      'edn_abreviacion', (select pf.nombre from public.perfiles pf where pf.id = v_edn),
      'editable', jsonb_build_object(
          'parque_vehicular', public._puede_editar(auth.uid(), c.id_crm, 'parque_vehicular'),
          'camiones', public._puede_editar(auth.uid(), c.id_crm, 'camiones'),
          'direccion', public._puede_editar(auth.uid(), c.id_crm, 'direccion'),
          'cp', public._puede_editar(auth.uid(), c.id_crm, 'cp'),
          'poblacion', public._puede_editar(auth.uid(), c.id_crm, 'poblacion'),
          'abreviacion', public._puede_editar(auth.uid(), c.id_crm, 'abreviacion'),
          'sucursal', public._puede_editar(auth.uid(), c.id_crm, 'sucursal'),
          'segmento', public._puede_editar(auth.uid(), c.id_crm, 'segmento'),
          'subsegmento', public._puede_editar(auth.uid(), c.id_crm, 'subsegmento'),
          'contacto', public._puede_editar(auth.uid(), c.id_crm, 'contacto')),
      'pendientes_crm', (select coalesce(jsonb_object_agg(x.campo, jsonb_build_object('valor_nuevo', x.valor_nuevo,
                             'valor_crm', x.valor_crm, 'estado', x.estado, 'desde', x.creado_en)), '{}'::jsonb)
                         from (select distinct on (y.campo) y.* from public.cambios_crm y
                               where y.id_crm = c.id_crm and y.entidad = 'cliente' and y.estado in ('pendiente', 'enviado')
                               order by y.campo, y.creado_en desc) x),
      'contactos', (select coalesce(jsonb_agg(jsonb_build_object(
                       'id', k.id, 'origen', k.origen, 'nombre', k.nombre, 'puesto', k.puesto, 'telefono', k.telefono,
                       'celular', k.celular, 'email', k.email,
                       'pendiente_crm', exists (select 1 from public.cambios_crm y where y.contacto_id = k.id
                                                  and y.estado in ('pendiente', 'enviado')))
                       order by (k.origen = 'beta'), k.nombre_generico, k.nombre), '[]'::jsonb)
                    from (select * from public._contactos_cliente(c.cuenta) limit 40) k));
  end if;
  select * into p from public.prospectos where id = p_prospecto;
  return v_base || jsonb_build_object(
    'potencial', case when p.unidades > 0 then round(p.unidades * coalesce(public.config_num('llantas_por_camion_anio'), 10) / 12, 1) end,
    'participacion', null);
end $$;
revoke execute on function public.ficha_cliente_v2(text, uuid) from public, anon;
grant execute on function public.ficha_cliente_v2(text, uuid) to authenticated;

-- contexto_interaccion (0014): contactos con ediciones y altas de la beta; el EDN ve los de sus clientes asignados.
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
    select c.cliente, c.subsegmento, coalesce(c.camiones, c.parque_vehicular), coalesce(s.ciudad, c.poblacion), c.zona, c.cuenta, c.asesor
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

-- buscar_clientes (0014): el EDN encuentra también sus clientes asignados por Abreviacion; busca contactos de la beta.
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
           coalesce(c.camiones, c.parque_vehicular) as unidades, c.con_saldo_vencido, c.rfc,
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
