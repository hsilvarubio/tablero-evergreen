-- 0014 · C02-E3 (y la base de E4/E5 que la interacción necesita): interacción v2 (D-52), expediente automático
-- (D-54), tripartita (D-53), semana de campo (D-51), inicio del EDN con metas (D-48), caída (D-58), potencial (D-50)
-- y Crédito Express en la agenda (D-57). Idempotente; toda tabla nueva con RLS y políticas aquí mismo.

-- ---------------------------------------------------------------- columnas nuevas
-- Interacción v2 (D-52, D-56).
alter table public.interacciones add column if not exists tipo_visita text;
alter table public.interacciones add column if not exists acuerdos text;
alter table public.interacciones add column if not exists monto_potencial numeric(14, 2);
do $$ begin
  if not exists (select 1 from pg_constraint where conname = 'interacciones_tipo_visita_chk') then
    alter table public.interacciones add constraint interacciones_tipo_visita_chk check (tipo_visita is null or tipo_visita in (
      'Prospecto', 'Seg. Prospecto', 'Plan Mirage', 'Recuperación > Macro y Gde', 'Apoyo Recuperación Contacto', 'Regionales'));
  end if;
end $$;

-- Campos del formato de Armando en el expediente (D-56).
alter table public.expedientes add column if not exists num_bases text;
alter table public.expedientes add column if not exists estados text;
alter table public.expedientes add column if not exists monto_potencial_mes numeric(14, 2);
alter table public.expedientes add column if not exists acuerdos text;
alter table public.expedientes add column if not exists proxima_accion text;
alter table public.expedientes add column if not exists proxima_fecha date;

-- Ejecutiva de negociación de la cuenta (D-53).
alter table public.cuentas add column if not exists ejecutiva_neg text;

-- ---------------------------------------------------------------- tablas nuevas
create table if not exists public.ejecutivas_negociacion (
  clave     text primary key,      -- como viene en clientes.asesor del CRM
  nombre    text not null,
  perfil_id uuid references public.perfiles (id) on delete set null   -- lo liga el Orquestador en producción
);
insert into public.ejecutivas_negociacion (clave, nombre) values ('EJECUTIVO6', 'Ilse R.'), ('EJECUTIVO7', 'Gladys A.')
on conflict (clave) do nothing;

create table if not exists public.tripartitas (
  id             uuid primary key default gen_random_uuid(),
  cuenta_id      uuid not null references public.cuentas (id) on delete cascade,
  interaccion_id uuid references public.interacciones (id) on delete set null,
  fecha          date not null,
  edn_id         uuid references public.perfiles (id) on delete set null,
  ejecutiva      text not null references public.ejecutivas_negociacion (clave),
  estado         text not null default 'pendiente' check (estado in ('pendiente', 'realizada')),
  nota           text,
  creado_por     uuid references public.perfiles (id) on delete set null,
  creado_en      timestamptz not null default now(),
  realizada_por  uuid references public.perfiles (id) on delete set null,
  realizada_en   timestamptz
);
create index if not exists tripartitas_estado_idx on public.tripartitas (estado, fecha);

create table if not exists public.semanas_campo (
  id           uuid primary key default gen_random_uuid(),
  usuario_id   uuid not null references public.perfiles (id) on delete cascade,
  plaza        text not null,
  desde        date not null,
  hasta        date not null,
  terminada_en timestamptz,
  creado_en    timestamptz not null default now(),
  check (hasta >= desde and hasta - desde <= 6)   -- máximo 7 días (D-51)
);
create index if not exists semanas_campo_usuario_idx on public.semanas_campo (usuario_id, hasta desc);

alter table public.ejecutivas_negociacion enable row level security;
alter table public.tripartitas            enable row level security;
alter table public.semanas_campo          enable row level security;
revoke all on public.ejecutivas_negociacion, public.tripartitas, public.semanas_campo from anon, authenticated;
grant select, insert, update, delete on public.ejecutivas_negociacion to authenticated;  -- RLS: escribe admin
grant select on public.tripartitas, public.semanas_campo to authenticated;               -- escriben solo funciones
grant all on public.ejecutivas_negociacion, public.tripartitas, public.semanas_campo to service_role;
grant select (tipo_visita, acuerdos, monto_potencial) on public.interacciones to authenticated;
grant select (num_bases, estados, monto_potencial_mes, acuerdos, proxima_accion, proxima_fecha) on public.expedientes to authenticated;
grant select (ejecutiva_neg) on public.cuentas to authenticated;

drop policy if exists ejecutivas_leer on public.ejecutivas_negociacion;
create policy ejecutivas_leer on public.ejecutivas_negociacion for select to authenticated
  using ((select public.rol_actual()) is not null);
drop policy if exists ejecutivas_admin on public.ejecutivas_negociacion;
create policy ejecutivas_admin on public.ejecutivas_negociacion for all to authenticated
  using ((select public.rol_actual()) = 'admin') with check ((select public.rol_actual()) = 'admin');

-- Tripartitas (T-17): las leen sus participantes y los roles con margen.
drop policy if exists tripartitas_leer on public.tripartitas;
create policy tripartitas_leer on public.tripartitas for select to authenticated
  using ((select public.rol_actual()) in ('admin', 'direccion', 'comercial', 'puente')
         or edn_id = auth.uid()
         or exists (select 1 from public.ejecutivas_negociacion x where x.clave = tripartitas.ejecutiva and x.perfil_id = auth.uid()));

drop policy if exists semanas_campo_leer on public.semanas_campo;
create policy semanas_campo_leer on public.semanas_campo for select to authenticated
  using (usuario_id = auth.uid() or (select public.rol_actual()) in ('admin', 'puente', 'comercial'));

-- ---------------------------------------------------------------- plazas (D-61)
-- Plaza de una ciudad: la de sus sucursales en REGIONES; si hay varias, la que se llama como la ciudad,
-- y si no, la que tiene más sucursales.
create or replace function public.plaza_de_ciudad(p_ciudad text)
returns text
language sql stable security definer
set search_path = public, pg_temp
as $$
  select r.plaza from public.sucursales s join public.regiones r on r.sucursal = s.sucursal
  where public.normalizar(s.ciudad) = public.normalizar(p_ciudad)
  group by r.plaza
  order by (public.normalizar(r.plaza) = public.normalizar('plaza ' || p_ciudad)) desc, count(*) desc, r.plaza
  limit 1
$$;

create or replace function public.plaza_de_cuenta(p_cuenta uuid)
returns text
language sql stable security definer
set search_path = public, pg_temp
as $$
  select coalesce(
    (select r.plaza from public.regiones r
      where r.sucursal = coalesce(k.sucursal, (select c.sucursal from public.clientes c where c.id_crm = k.id_crm))),
    public.plaza_de_ciudad(k.ciudad))
  from public.cuentas k where k.id = p_cuenta
$$;
-- Internas: solo las usan funciones SECURITY DEFINER (agenda_edn, buscar_clientes).
revoke execute on function public.plaza_de_ciudad(text) from public, anon, authenticated;
revoke execute on function public.plaza_de_cuenta(uuid) from public, anon, authenticated;

-- Fecha corta de pantalla: "16 dic".
create or replace function public.fecha_corta(p date)
returns text
language sql immutable
set search_path = public, pg_temp
as $$
  select extract(day from p)::int || ' ' || (array['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'])[extract(month from p)::int]
$$;
grant execute on function public.fecha_corta(date) to authenticated, service_role;
revoke execute on function public.fecha_corta(date) from public, anon;

-- ---------------------------------------------------------------- semana de campo (D-51)
create or replace function public._semana_campo(p_usuario uuid)
returns public.semanas_campo
language sql stable security definer
set search_path = public, pg_temp
as $$
  select * from public.semanas_campo
  where usuario_id = p_usuario and terminada_en is null and current_date between desde and hasta
  order by creado_en desc limit 1
$$;
revoke execute on function public._semana_campo(uuid) from public, anon, authenticated;

create or replace function public.iniciar_semana_campo(p_plaza text, p_desde date, p_hasta date)
returns uuid
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare v_id uuid;
begin
  if public.rol_actual() is distinct from 'edn' then
    raise exception 'CRM: Solo el EDN programa una semana de campo';
  end if;
  if not exists (select 1 from public.regiones where plaza = p_plaza) then
    raise exception 'CRM: Elige una plaza del catálogo';
  end if;
  if p_desde is null or p_hasta is null or p_hasta < p_desde then
    raise exception 'CRM: Revisa las fechas';
  end if;
  if p_hasta - p_desde > 6 then
    raise exception 'CRM: La semana de campo es de máximo 7 días';
  end if;
  if p_hasta < current_date then
    raise exception 'CRM: Las fechas ya pasaron';
  end if;
  update public.semanas_campo set terminada_en = now() where usuario_id = auth.uid() and terminada_en is null;
  insert into public.semanas_campo (usuario_id, plaza, desde, hasta) values (auth.uid(), p_plaza, p_desde, p_hasta)
  returning id into v_id;
  return v_id;
end $$;

create or replace function public.terminar_semana_campo()
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
begin
  if public.rol_actual() is null then raise exception 'CRM: sesión no válida'; end if;
  update public.semanas_campo set terminada_en = now() where usuario_id = auth.uid() and terminada_en is null;
end $$;
revoke execute on function public.iniciar_semana_campo(text, date, date) from public, anon;
revoke execute on function public.terminar_semana_campo() from public, anon;
grant execute on function public.iniciar_semana_campo(text, date, date) to authenticated;
grant execute on function public.terminar_semana_campo() to authenticated;

-- ---------------------------------------------------------------- caída (D-58) y Crédito Express (D-57)
-- Caída: compra de Llanta Camión ($) de los últimos 3 meses completos < 60% del mismo periodo del año anterior.
-- Mes a mes manda la venta diaria; si el mes no está en ventas, el histórico mensual (solo universo Pilar 1).
create or replace function public._caida_3m()
returns table (idcliente text, venta_ty numeric, venta_ly numeric, pct numeric)
language sql stable security definer
set search_path = public, pg_temp
as $$
  with mx as (select max(fecha) as f from public.ventas),
  -- Los 3 meses de calendario completos anteriores al mes de la última venta (o hasta él, si está completo).
  fin as (select case when mx.f = (date_trunc('month', mx.f) + interval '1 month - 1 day')::date
                      then (date_trunc('month', mx.f) + interval '1 month')::date
                      else date_trunc('month', mx.f)::date end as f from mx where mx.f is not null),
  meses as (
    select extract(year from m)::int as anio, extract(month from m)::int as mes
    from fin, generate_series(fin.f - interval '3 months', fin.f - interval '1 month', interval '1 month') m),
  objetivo as (select anio, mes, true as ty from meses union all select anio - 1, mes, false from meses),
  mensual as (
    select v.idcliente, v.anio, v.mes, sum(v.venta) as venta from public.ventas v
    join objetivo o on o.anio = v.anio and o.mes = v.mes
    where v.linea_negocio = 'LlantaCamion' group by 1, 2, 3
    union all
    select h.idcliente, h.anio, h.mes, sum(h.venta) from public.ventas_hist_mensual h
    join objetivo o on o.anio = h.anio and o.mes = h.mes
    where h.linea_negocio = 'LlantaCamion' and h.idcliente is not null
      and not exists (select 1 from public.ventas v where v.anio = h.anio and v.mes = h.mes)
    group by 1, 2, 3)
  select m.idcliente, sum(m.venta) filter (where o.ty), sum(m.venta) filter (where not o.ty),
         round(100 * coalesce(sum(m.venta) filter (where o.ty), 0) / sum(m.venta) filter (where not o.ty), 0)
  from mensual m join objetivo o on o.anio = m.anio and o.mes = m.mes
  group by m.idcliente
  having sum(m.venta) filter (where not o.ty) > 0
$$;
revoke execute on function public._caida_3m() from public, anon, authenticated;

-- Crédito Express pendiente: en la lista vigente y sin entrega registrada desde la fecha de la lista (T-16).
create or replace function public._credito_express_pendiente()
returns table (idcliente text, fecha_lista date)
language sql stable security definer
set search_path = public, pg_temp
as $$
  select ce.idcliente, ce.fecha_lista from public.credito_express ce
  where not exists (select 1 from public.credito_express_entregas x
                    where x.idcliente = ce.idcliente and x.fecha::date >= ce.fecha_lista)
$$;
revoke execute on function public._credito_express_pendiente() from public, anon, authenticated;

-- Registrar "Documentación entregada a Cartera" (D-57): EDN de la zona del cliente, puente o admin.
create or replace function public.entregar_credito_express(p_idcliente text, p_comentario text default null)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  v_rol  public.rol_usuario := public.rol_actual();
  v_exp  uuid;
begin
  if v_rol is null or v_rol not in ('edn', 'puente', 'admin') then
    raise exception 'CRM: No tienes permiso para registrar la entrega';
  end if;
  if not exists (select 1 from public.credito_express where idcliente = p_idcliente) then
    raise exception 'CRM: El cliente no está en la lista de Crédito Express';
  end if;
  if not exists (select 1 from public._credito_express_pendiente() x where x.idcliente = p_idcliente) then
    raise exception 'CRM: La entrega a Cartera ya está registrada';
  end if;
  if v_rol = 'edn' and not exists (select 1 from public.clientes c where c.cuenta = p_idcliente and c.zona = public.zona_actual()) then
    raise exception 'CRM: El cliente no es de tu zona';
  end if;
  insert into public.credito_express_entregas (idcliente, usuario_id, comentario)
  values (p_idcliente, auth.uid(), nullif(trim(coalesce(p_comentario, '')), ''));
  -- Si el cliente tiene expediente, también queda en su bitácora de crédito.
  select e.id into v_exp from public.expedientes e join public.cuentas k on k.id = e.cuenta_id
  join public.clientes c on c.id_crm = coalesce(nullif(trim(e.ca_id_crm), ''), k.id_crm)
  where c.cuenta = p_idcliente limit 1;
  if v_exp is not null then
    insert into public.credito_bitacora (expediente_id, estatus, comentario, usuario_id)
    values (v_exp, 'documentacion_entregada_cartera', coalesce(nullif(trim(coalesce(p_comentario, '')), ''), 'Crédito Express'), auth.uid());
  end if;
end $$;
revoke execute on function public.entregar_credito_express(text, text) from public, anon;
grant execute on function public.entregar_credito_express(text, text) to authenticated;

-- ---------------------------------------------------------------- tripartita (D-53, T-17)
-- Ejecutiva de la cuenta: la guardada; si no, la del CRM (EJECUTIVO6/7, no mueve el turno); si no, alterna.
-- p_asignar = false solo calcula (para mostrar quién participará antes de guardar).
create or replace function public._ejecutiva_cuenta(p_cuenta uuid, p_asignar boolean)
returns text
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  k       public.cuentas;
  v_crm   text;
  v_ult   text;
  v_nueva text;
begin
  select * into k from public.cuentas where id = p_cuenta;
  if k.ejecutiva_neg is not null then return k.ejecutiva_neg; end if;
  select c.asesor into v_crm from public.clientes c
  where c.id_crm = k.id_crm and c.asesor in (select clave from public.ejecutivas_negociacion);
  if v_crm is not null then
    if p_asignar then update public.cuentas set ejecutiva_neg = v_crm where id = p_cuenta; end if;
    return v_crm;
  end if;
  if p_asignar then
    insert into public.configuracion (clave, valor, descripcion)
    values ('tripartita_ultima', '', 'Última ejecutiva asignada por alternancia (D-53)') on conflict (clave) do nothing;
    select valor into v_ult from public.configuracion where clave = 'tripartita_ultima' for update;
  else
    select valor into v_ult from public.configuracion where clave = 'tripartita_ultima';
  end if;
  select clave into v_nueva from public.ejecutivas_negociacion
  where clave is distinct from nullif(v_ult, '') order by clave limit 1;
  v_nueva := coalesce(v_nueva, (select min(clave) from public.ejecutivas_negociacion));
  if p_asignar then
    update public.configuracion set valor = v_nueva where clave = 'tripartita_ultima';
    update public.cuentas set ejecutiva_neg = v_nueva where id = p_cuenta;
  end if;
  return v_nueva;
end $$;
revoke execute on function public._ejecutiva_cuenta(uuid, boolean) from public, anon, authenticated;

create or replace function public.marcar_tripartita(p_id uuid, p_nota text default null)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare t public.tripartitas;
begin
  select * into t from public.tripartitas where id = p_id for update;
  if not found then raise exception 'CRM: La llamada no existe'; end if;
  if not (coalesce(public.rol_actual() in ('admin', 'comercial', 'puente'), false)
          or t.edn_id = auth.uid()
          or exists (select 1 from public.ejecutivas_negociacion x where x.clave = t.ejecutiva and x.perfil_id = auth.uid())) then
    raise exception 'CRM: Solo los participantes marcan la llamada';
  end if;
  if t.estado = 'realizada' then raise exception 'CRM: La llamada ya está marcada como realizada'; end if;
  update public.tripartitas set estado = 'realizada', nota = nullif(trim(coalesce(p_nota, '')), ''),
    realizada_por = auth.uid(), realizada_en = now()
  where id = p_id;
end $$;
revoke execute on function public.marcar_tripartita(uuid, text) from public, anon;
grant execute on function public.marcar_tripartita(uuid, text) to authenticated;

-- ---------------------------------------------------------------- contexto de la interacción v2
-- Agrega los contactos guardados (CRM sin genéricos e interacciones anteriores) y quién participaría en una
-- tripartita. El EDN solo recibe contactos de empresas que puede ver (D-33, T-18).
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
    or v_cuenta.edn_id = auth.uid() or (v_cuenta.creado_por = auth.uid() and v_cuenta.zona is null);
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
          select distinct on (lower(trim(k.contacto))) jsonb_build_object('nombre', k.contacto, 'puesto', k.puesto,
                   'medio', coalesce(k.celular, k.telefono, k.email), 'origen', 'crm') as x
          from public.contactos_crm k
          where v_cta_erp is not null and k.cuenta = v_cta_erp and not k.nombre_generico and nullif(trim(k.contacto), '') is not null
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

-- ---------------------------------------------------------------- registrar interacción v2
-- D-52: resultados Interesado / Pide propuesta / Sin interés por ahora; tipo de visita; siguiente paso de catálogo.
-- D-54: el expediente se abre solo (Prospecto Nuevo) con contacto con nombre y puesto, unidades, subsegmento que
-- abre expediente (T-19: también clientes del CRM) y siguiente paso del catálogo. Si no, devuelve qué falta.
-- D-53: "Llamada tripartita" crea el pendiente para EDN, Armando, Héctor Real y la ejecutiva de negociación.
create or replace function public.registrar_interaccion(p jsonb)
returns jsonb
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  v_rol     public.rol_usuario := public.rol_actual();
  v_cuenta  uuid;
  v_pid     uuid := nullif(p->>'prospecto_id', '')::uuid;
  k         public.cuentas;
  v_int     uuid;
  v_exp     public.expedientes;
  v_faltan  text[] := '{}';
  v_motivo  text;
  v_primero boolean := false;
  v_fecha   date := coalesce(nullif(p->>'fecha', '')::date, current_date);
  v_sub     text := nullif(p->>'subsegmento', '');
  v_res     text := p->>'resultado';
  v_paso    text := nullif(trim(coalesce(p->>'siguiente_paso', '')), '');
  v_sfecha  date := nullif(p->>'siguiente_fecha', '')::date;
  v_abre    boolean;
  v_unid    numeric;
  v_trip    uuid;
  v_ejec    text;
  v_reabre  boolean := false;
begin
  if v_rol is null or v_rol not in ('edn', 'puente', 'admin') then
    raise exception 'CRM: No tienes permiso para registrar interacciones';
  end if;
  if v_fecha > current_date then raise exception 'CRM: La fecha de la interacción no puede ser futura'; end if;
  if v_res is null or v_res not in ('con_interlocutor_interesado', 'pide_propuesta', 'sin_interes_por_ahora') then
    raise exception 'CRM: Elige cómo te fue: Interesado, Pide propuesta o Sin interés por ahora';
  end if;
  if v_paso is not null and v_paso not in ('Enviar propuesta', 'Presentación con Héctor Real', 'Apoyo de cierre con Héctor Real', 'Llamada tripartita') then
    raise exception 'CRM: El siguiente paso debe ser uno del catálogo';
  end if;
  if v_paso is not null and v_sfecha is null then raise exception 'CRM: Indica la fecha del siguiente paso'; end if;
  if v_sfecha is not null and v_sfecha < v_fecha then raise exception 'CRM: La fecha del siguiente paso no puede ser anterior a la interacción'; end if;
  if v_sub is not null and not exists (select 1 from public.subsegmentos where subsegmento = v_sub) then
    raise exception 'CRM: Subsegmento no válido';
  end if;
  if nullif(p->>'tipo_visita', '') is not null and (p->>'tipo_visita') not in
     ('Prospecto', 'Seg. Prospecto', 'Plan Mirage', 'Recuperación > Macro y Gde', 'Apoyo Recuperación Contacto', 'Regionales') then
    raise exception 'CRM: Tipo de visita no válido';
  end if;

  if p ? 'nueva' and nullif(p->'nueva'->>'nombre', '') is not null then
    if v_sub is null then v_sub := nullif(p->'nueva'->>'subsegmento', ''); end if;
    insert into public.prospectos (empresa, ciudad, subsegmento_estimado, origen, tipo, zona, creado_por, unidades)
    values (trim(p->'nueva'->>'nombre'), nullif(trim(p->'nueva'->>'ciudad'), ''), v_sub, 'edn', 'Prospecto',
            public.zona_de_ciudad(p->'nueva'->>'ciudad'), auth.uid(), nullif(p->>'unidades', '')::numeric)
    returning id into v_pid;
  end if;

  v_cuenta := public._obtener_cuenta(nullif(p->>'id_crm', ''), v_pid);
  update public.cuentas set
    unidades = coalesce(unidades, nullif(p->>'unidades', '')::numeric),
    subsegmento = coalesce(subsegmento, v_sub)
  where id = v_cuenta
  returning * into k;

  insert into public.interacciones (cuenta_id, usuario_id, fecha, tipo, resultado, contacto_nombre, contacto_puesto,
    contacto_medio, siguiente_paso, siguiente_fecha, nota, tipo_visita, acuerdos, monto_potencial)
  values (v_cuenta, auth.uid(), v_fecha, (p->>'tipo')::public.tipo_interaccion, v_res::public.resultado_interaccion,
          nullif(trim(p->>'contacto_nombre'), ''), nullif(trim(p->>'contacto_puesto'), ''),
          nullif(trim(p->>'contacto_medio'), ''), v_paso, v_sfecha, nullif(trim(p->>'nota'), ''),
          nullif(p->>'tipo_visita', ''), nullif(trim(p->>'acuerdos'), ''), nullif(p->>'monto_potencial', '')::numeric)
  returning id into v_int;

  -- D-54: ¿abre expediente?
  select * into v_exp from public.expedientes where cuenta_id = v_cuenta for update;
  if v_exp.id is null or v_exp.estado = 'perdido' then
    v_abre := (select s.abre_expediente from public.subsegmentos s where s.subsegmento = k.subsegmento);
    v_unid := coalesce(k.unidades, (select coalesce(c.camiones, c.parque_vehicular) from public.clientes c where c.id_crm = k.id_crm));
    if nullif(trim(p->>'contacto_nombre'), '') is null then v_faltan := v_faltan || 'el nombre del contacto'::text; end if;
    if nullif(trim(p->>'contacto_puesto'), '') is null then v_faltan := v_faltan || 'el puesto del contacto'::text; end if;
    if v_unid is null then v_faltan := v_faltan || 'las unidades'::text; end if;
    if k.subsegmento is null then v_faltan := v_faltan || 'el subsegmento'::text; end if;
    if v_paso is null then v_faltan := v_faltan || 'el siguiente paso'::text; end if;
    if k.subsegmento is not null and not coalesce(v_abre, false) then
      v_motivo := format('El subsegmento %s no abre expediente: canalízalo a la sucursal', k.subsegmento);  -- D-15
    end if;
    if array_length(v_faltan, 1) is null and v_motivo is null then
      if k.unidades is null then update public.cuentas set unidades = v_unid where id = v_cuenta; end if;
      if v_exp.id is null then
        insert into public.expedientes (cuenta_id, edn_id, etapa, estado, primer_contacto_en, monto_potencial_mes, acuerdos,
                                        proxima_accion, proxima_fecha)
        values (v_cuenta, coalesce(k.edn_id, case when v_rol = 'edn' and k.zona is null then auth.uid() end), 'por_tomar', 'activo',
                v_fecha, nullif(p->>'monto_potencial', '')::numeric, nullif(trim(p->>'acuerdos'), ''), v_paso, v_sfecha)
        on conflict (cuenta_id) do nothing
        returning * into v_exp;
        if v_exp.id is not null then
          v_primero := true;
          insert into public.expediente_eventos (expediente_id, evento, a, usuario_id, detalle)
          values (v_exp.id, 'creado', 'por_tomar', auth.uid(), 'Automático: Prospecto Nuevo (D-54)');
        else
          select * into v_exp from public.expedientes where cuenta_id = v_cuenta;
        end if;
      else
        update public.expedientes set estado = 'activo', etapa = 'por_tomar', motivo_estado = null,
          fecha_etapa = now(), responsable_id = null, primer_contacto_en = v_fecha,
          monto_potencial_mes = coalesce(nullif(p->>'monto_potencial', '')::numeric, monto_potencial_mes),
          acuerdos = coalesce(nullif(trim(p->>'acuerdos'), ''), acuerdos), proxima_accion = v_paso, proxima_fecha = v_sfecha
        where id = v_exp.id;
        v_primero := true; v_reabre := true;
        insert into public.expediente_eventos (expediente_id, evento, de, a, usuario_id, detalle)
        values (v_exp.id, 'reabierto', 'perdido', 'por_tomar', auth.uid(), 'Automático: nueva interacción del EDN (D-54)');
      end if;
      update public.interacciones set marca_primer_contacto = true where id = v_int;
      v_faltan := '{}';
    end if;
  end if;

  -- D-53: llamada tripartita.
  if v_paso = 'Llamada tripartita' then
    v_ejec := public._ejecutiva_cuenta(v_cuenta, true);
    insert into public.tripartitas (cuenta_id, interaccion_id, fecha, edn_id, ejecutiva, creado_por)
    values (v_cuenta, v_int, v_sfecha, coalesce(k.edn_id, case when v_rol = 'edn' then auth.uid() end), v_ejec, auth.uid())
    returning id into v_trip;
  end if;

  return jsonb_build_object('cuenta_id', v_cuenta, 'interaccion_id', v_int, 'expediente_id', v_exp.id,
                            'primer_contacto', v_primero, 'reabierto', v_reabre,
                            'faltan_expediente', case when v_primero or (v_exp.id is not null and v_exp.estado <> 'perdido') then null
                                                      else to_jsonb(v_faltan) end,
                            'motivo_expediente', case when v_primero then null else v_motivo end,
                            'tripartita_id', v_trip,
                            'ejecutiva', (select x.nombre from public.ejecutivas_negociacion x where x.clave = v_ejec));
end $$;
revoke execute on function public.registrar_interaccion(jsonb) from public, anon;
grant execute on function public.registrar_interaccion(jsonb) to authenticated;

-- ---------------------------------------------------------------- búsqueda de clientes v2 (D-50, D-58, D-57)
drop function if exists public.buscar_clientes(text, text, text, text, text, int);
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
      and (p_zona is null or c.zona = p_zona)
      and (p_subsegmento is null or c.subsegmento = p_subsegmento)
      and (p_plaza is null or r.plaza = p_plaza or public.normalizar(s.ciudad) = public.normalizar(p_plaza))
      and (not p_caida or exists (select 1 from caida cd where cd.idcliente = c.cuenta))
      and (v_texto is null
           or c.cliente ilike '%' || public.escapar_like(v_texto) || '%'
           or c.id_crm = v_texto or c.cuenta = v_texto
           or c.rfc ilike public.escapar_like(v_texto) || '%'
           or exists (select 1 from public.contactos_crm k
                      where k.cuenta = c.cuenta and k.contacto ilike '%' || public.escapar_like(v_texto) || '%' and not k.nombre_generico))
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

-- Filtros: ahora las plazas son las de REGIONES (D-61).
create or replace function public.filtros_clientes()
returns jsonb
language sql stable security definer
set search_path = public, pg_temp
as $$
  select case when public.rol_actual() is null then null else jsonb_build_object(
    'plazas', (select coalesce(jsonb_agg(distinct r.plaza order by r.plaza), '[]') from public.regiones r),
    'zonas', (select coalesce(jsonb_agg(jsonb_build_object('zona', z.zona, 'nombre', z.nombre,
                'edn', (select p.nombre from public.perfiles p where p.id = z.edn_id)) order by z.zona), '[]')
              from public.zonas z where z.zona not like 'PRUEBA%' or public.rol_actual() = 'admin'),
    'subsegmentos', (select jsonb_agg(jsonb_build_object('subsegmento', subsegmento, 'corto', corto) order by orden)
                     from public.subsegmentos)) end
$$;

-- Ficha v2: la ficha de C-01 más potencial, participación, caída (3 meses) y Crédito Express (solo la bandera).
create or replace function public.ficha_cliente_v2(p_id_crm text default null, p_prospecto uuid default null)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_base jsonb := public.ficha_cliente(p_id_crm, p_prospecto);  -- valida acceso (D-33) y omite margen/saldos (D-25)
  c      public.clientes;
  p      public.prospectos;
  v_ce   date;
begin
  if v_base is null then return null; end if;
  if p_id_crm is not null then
    select * into c from public.clientes where id_crm = p_id_crm;
    select x.fecha_lista into v_ce from public._credito_express_pendiente() x where x.idcliente = c.cuenta;
    return v_base || jsonb_build_object(
      'potencial', c.potencial_llantas_mes, 'participacion', c.participacion,
      'caida_3m', (select pct from public._caida_3m() x where x.idcliente = c.cuenta),
      'credito_express', case when v_ce is not null then jsonb_build_object('pendiente', true, 'fecha_lista', v_ce) end,
      'puede_entregar_ce', v_ce is not null and coalesce(public.rol_actual() in ('puente', 'admin')
                            or (public.rol_actual() = 'edn' and c.zona = public.zona_actual()), false));
  end if;
  select * into p from public.prospectos where id = p_prospecto;
  return v_base || jsonb_build_object(
    'potencial', case when p.unidades > 0 then round(p.unidades * coalesce(public.config_num('llantas_por_camion_anio'), 10) / 12, 1) end,
    'participacion', null);
end $$;
revoke execute on function public.ficha_cliente_v2(text, uuid) from public, anon;
grant execute on function public.ficha_cliente_v2(text, uuid) to authenticated;

-- ---------------------------------------------------------------- inicio del EDN v2 (D-48)
-- Mes = el de la última venta registrada (D-44). Cuentas nuevas y piezas = F2 de su zona (T-12).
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
  select coalesce(sum(f.unidades), 0) into v_piezas from public.v_ventas_fuente f
  where f.fuente = 'F2' and f.zona = v_zona and f.anio = v_a and f.mes = v_m;
  sc := public._semana_campo(auth.uid());
  return jsonb_build_object(
    'zona', v_zona,
    'zona_nombre', (select z.nombre from public.zonas z where z.zona = v_zona),
    'datos_al', v_al, 'anio', v_a, 'mes', v_m,
    'dia_habil', case when v_al is null then null else public.dias_habiles(v_a, v_m, v_al) end,
    'dias_habiles', public.dias_habiles(v_a, v_m),
    'cuentas_nuevas', (select count(*) from public._f2_nuevas() n where n.zona = v_zona and n.anio = v_a and n.mes = v_m),
    'meta_cuentas', coalesce((select md.cuentas from public.metas_detalle md where md.tipo = 'edn' and md.clave = v_zona
                                and md.anio = v_a and md.mes = v_m), public.config_num('cuentas_edn_mes')::int),
    'cierre_cuentas', public.cierre_estimado((select count(*) from public._f2_nuevas() n where n.zona = v_zona and n.anio = v_a and n.mes = v_m), v_a, v_m, v_al),
    'piezas_nuevas', v_piezas,
    'meta_piezas', (select md.piezas from public.metas_detalle md where md.tipo = 'edn' and md.clave = v_zona and md.anio = v_a and md.mes = v_m),
    'cierre_piezas', public.cierre_estimado(v_piezas, v_a, v_m, v_al),
    'cuentas_anio', (select count(*) from public._f2_nuevas() n where n.zona = v_zona and n.anio = v_a),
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

-- ---------------------------------------------------------------- agenda del EDN v2
-- Prioridades de C-01 + Crédito Express (prioridad 3, D-57). Con semana de campo (D-51): solo cuentas de la
-- plaza, recuperación y lista objetivo de esa plaza (de cualquier zona) y, al final, clientes de la plaza con
-- potencial alto y baja participación. De otra zona no viajan cifras de ventas (T-18).
create or replace function public.agenda_edn(p_usuario uuid default null)
returns jsonb
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  v_rol  public.rol_usuario := public.rol_actual();
  v_u    uuid := coalesce(p_usuario, auth.uid());
  v_zona text;
  v_hoy  date := current_date;
  v_res  jsonb := '[]'::jsonb;
  sc     public.semanas_campo;
  v_pos  int := 0;
  v_dentro jsonb;
begin
  if v_rol is null then raise exception 'CRM: sesión no válida'; end if;
  if v_u <> auth.uid() and v_rol not in ('puente', 'admin', 'comercial') then
    raise exception 'CRM: No tienes acceso a esta agenda';
  end if;
  select zona into v_zona from public.perfiles where id = v_u;
  sc := public._semana_campo(v_u);

  with mis_cuentas as (
    select k.* from public.cuentas k where k.edn_id = v_u or k.creado_por = v_u
  ), ult as (
    select distinct on (i.cuenta_id) i.*
    from public.interacciones i
    where i.cuenta_id in (select id from mis_cuentas)
    order by i.cuenta_id, i.fecha desc, i.creado_en desc
  ), filas as (
    select 1 as prioridad, 'confirmar_presentacion' as tipo, k.id as cuenta_id, k.id_crm, k.prospecto_id, e.id as expediente_id,
           k.nombre, 'Confirmar presentación con Héctor Real' as texto,
           'Confirmar con el cliente la presentación con Héctor Real' as objetivo,
           case when e.pres_fecha = v_hoy then 'hoy' else 'en los próximos 3 días' end as chip, 'ambar' as color,
           e.pres_fecha::text as orden
    from public.expedientes e join mis_cuentas k on k.id = e.cuenta_id
    where e.estado = 'activo' and e.etapa = 'presentacion' and e.pres_resultado = 'agendada'
      and e.pres_fecha between v_hoy and v_hoy + 3
    union all
    -- 2) Completar lo que falta para abrir el expediente (D-54): interesado, sin expediente.
    select 2, 'completar_expediente', k.id, k.id_crm, k.prospecto_id, null, k.nombre, 'Completar datos para abrir expediente',
           'Conseguir nombre y puesto del contacto y acordar el siguiente paso', null, null, u.fecha::text
    from mis_cuentas k join ult u on u.cuenta_id = k.id
    left join public.subsegmentos s on s.subsegmento = k.subsegmento
    where u.resultado in ('con_interlocutor_interesado', 'pide_propuesta')
      and coalesce(s.abre_expediente, true)
      and not exists (select 1 from public.expedientes e where e.cuenta_id = k.id and e.estado <> 'perdido')
    union all
    select 3, 'compromiso', k.id, k.id_crm, k.prospecto_id, null, k.nombre,
           case when u.siguiente_fecha < v_hoy then 'Compromiso vencido' else 'Compromiso de hoy' end
             || coalesce(' · ' || u.siguiente_paso, ''),
           coalesce(u.siguiente_paso, 'Cumplir el compromiso'),
           case when u.siguiente_fecha < v_hoy then 'vencido ' || public.fecha_corta(u.siguiente_fecha) else 'hoy' end,
           case when u.siguiente_fecha < v_hoy then 'rojo' else 'ambar' end, u.siguiente_fecha::text
    from mis_cuentas k join ult u on u.cuenta_id = k.id
    where u.siguiente_fecha is not null and u.siguiente_fecha <= v_hoy
      -- La tripartita ya sale en su propio renglón: no se repite como compromiso.
      and coalesce(u.siguiente_paso, '') <> 'Llamada tripartita'
    union all
    select 4, 'sin_seguimiento', k.id, k.id_crm, k.prospecto_id, null, k.nombre, 'Sin siguiente paso desde hace ' || (v_hoy - u.fecha) || ' días',
           'Definir el siguiente paso con el cliente', null, null, u.fecha::text
    from mis_cuentas k join ult u on u.cuenta_id = k.id
    where u.fecha < v_hoy - 7 and u.siguiente_fecha is null and coalesce(trim(u.siguiente_paso), '') = ''
      and u.resultado not in ('no_le_interesa', 'sin_interes_por_ahora')
      and not exists (select 1 from public.expedientes e where e.cuenta_id = k.id and e.estado = 'activo' and e.etapa <> 'por_tomar')
  )
  select coalesce(jsonb_agg(to_jsonb(f) || jsonb_build_object('plaza', public.plaza_de_cuenta(f.cuenta_id), 'propia', true)
                  order by f.prioridad, f.orden), '[]') into v_res from filas f;

  -- 3) Tripartitas pendientes del EDN (D-53).
  v_res := v_res || coalesce((
    select jsonb_agg(jsonb_build_object('prioridad', 3, 'tipo', 'tripartita', 'tripartita_id', t.id, 'cuenta_id', k.id,
             'id_crm', k.id_crm, 'prospecto_id', k.prospecto_id, 'expediente_id', null, 'nombre', k.nombre,
             'texto', 'Llamada tripartita', 'objetivo', 'Llamada con Armando, Héctor Real y ' || x.nombre,
             'chip', case when t.fecha < v_hoy then 'vencida ' || public.fecha_corta(t.fecha) when t.fecha = v_hoy then 'hoy' else public.fecha_corta(t.fecha) end,
             'color', case when t.fecha < v_hoy then 'rojo' else 'azul' end, 'orden', t.fecha::text,
             'plaza', public.plaza_de_cuenta(k.id), 'propia', true) order by t.fecha)
    from public.tripartitas t join public.cuentas k on k.id = t.cuenta_id
    join public.ejecutivas_negociacion x on x.clave = t.ejecutiva
    where t.estado = 'pendiente' and t.edn_id = v_u and t.fecha <= v_hoy + 7), '[]'::jsonb);

  -- 3) Crédito Express de su zona (D-57).
  if v_zona is not null then
    v_res := v_res || coalesce((
      select jsonb_agg(jsonb_build_object('prioridad', 3, 'tipo', 'credito_express', 'cuenta_id', k.id, 'id_crm', c.id_crm,
               'prospecto_id', null, 'expediente_id', null, 'nombre', c.cliente,
               'texto', 'Recabar documentación de Crédito Express', 'objetivo', 'Recabar la documentación pendiente y entregarla a Cartera',
               'chip', 'lista del ' || public.fecha_corta(ce.fecha_lista), 'color', 'ambar', 'orden', ce.fecha_lista::text,
               'plaza', (select r.plaza from public.regiones r where r.sucursal = c.sucursal), 'propia', true) order by c.cliente)
      from public._credito_express_pendiente() ce
      join lateral (select * from public.clientes c2 where c2.cuenta = ce.idcliente and c2.zona = v_zona order by c2.id_crm limit 1) c on true
      left join public.cuentas k on k.id_crm = c.id_crm), '[]'::jsonb);
  end if;

  if sc.id is not null then
    -- Semana de campo: lo de otras plazas se pospone.
    select coalesce(jsonb_agg(x), '[]'::jsonb), (select count(*) from jsonb_array_elements(v_res) y where y->>'plaza' is distinct from sc.plaza)
      into v_dentro, v_pos
    from jsonb_array_elements(v_res) x where x->>'plaza' = sc.plaza;
    v_res := v_dentro;
    -- 5) Recuperar clientes de la plaza con caída.
    v_res := v_res || coalesce((
      select jsonb_agg(x order by rn) from (
        select row_number() over (order by cd.venta_ly desc) as rn,
               jsonb_build_object('prioridad', 5, 'tipo', 'caida', 'cuenta_id', k.id, 'id_crm', c.id_crm, 'prospecto_id', null,
                 'expediente_id', null, 'nombre', c.cliente, 'texto', 'Recuperar cliente con caída',
                 'objetivo', 'Entender por qué bajó su compra y recuperar el volumen',
                 'chip', case when c.zona = v_zona then 'compra ' || cd.pct || '% vs año anterior' else 'compra con caída' end,
                 'color', 'rojo', 'plaza', sc.plaza, 'propia', c.zona = v_zona,
                 'con_saldo_vencido', case when c.zona = v_zona then c.con_saldo_vencido end) as x  -- T-18: sin cifras
        from public._caida_clientes() cd
        join lateral (select c2.* from public.clientes c2 join public.regiones r on r.sucursal = c2.sucursal
                      where c2.cuenta = cd.idcliente and r.plaza = sc.plaza order by c2.id_crm limit 1) c on true
        join public.subsegmentos s on s.subsegmento = c.subsegmento and s.cuenta_meta
        left join public.cuentas k on k.id_crm = c.id_crm
        where cd.pct < 60 and not exists (select 1 from public.interacciones i where i.cuenta_id = k.id and i.fecha > v_hoy - 30)
        order by cd.venta_ly desc limit 10) t), '[]'::jsonb);
    -- 6) Lista objetivo de la plaza.
    v_res := v_res || coalesce((
      select jsonb_agg(x order by (x->>'orden_sub')::int, (x->>'lugar')::int nulls last) from (
        select jsonb_build_object('prioridad', 6, 'tipo', 'top', 'cuenta_id', k.id, 'id_crm', null, 'prospecto_id', p.id,
                 'expediente_id', null, 'nombre', p.empresa, 'texto', 'Primer acercamiento · lista objetivo',
                 'objetivo', 'Conseguir a quien decide la compra y los datos básicos',
                 'chip', s.corto, 'color', 'gris', 'orden_sub', s.orden, 'lugar', p.lugar_top, 'plaza', sc.plaza,
                 'propia', p.zona = v_zona) as x
        from public.prospectos p
        join public.subsegmentos s on s.subsegmento = p.subsegmento_estimado
        left join public.cuentas k on k.prospecto_id = p.id
        where p.en_top and coalesce(p.tipo, '') <> 'Cliente activo' and public.plaza_de_ciudad(p.ciudad) = sc.plaza
          and not exists (select 1 from public.interacciones i where i.cuenta_id = k.id)
        order by s.orden, p.lugar_top nulls last limit 10) t), '[]'::jsonb);
    -- 7) Clientes de la plaza con potencial alto y baja participación (la participación no viaja de otra zona).
    v_res := v_res || coalesce((
      select jsonb_agg(x order by rn) from (
        select row_number() over (order by c.potencial_llantas_mes * (1 - least(c.participacion, 1)) desc) as rn,
               jsonb_build_object('prioridad', 7, 'tipo', 'potencial', 'cuenta_id', k.id, 'id_crm', c.id_crm, 'prospecto_id', null,
                 'expediente_id', null, 'nombre', c.cliente, 'texto', 'Potencial alto, baja participación',
                 'objetivo', 'Ofrecer cubrir más de su consumo de llanta de camión',
                 'chip', 'potencial ' || round(c.potencial_llantas_mes) || ' llantas/mes'
                         || case when c.zona = v_zona then ' · participación ' || round(100 * c.participacion) || '%' else '' end,
                 'color', 'azul', 'plaza', sc.plaza, 'propia', c.zona = v_zona) as x  -- T-18: sin cifras derivadas
        from public.clientes c join public.regiones r on r.sucursal = c.sucursal
        left join public.cuentas k on k.id_crm = c.id_crm
        where r.plaza = sc.plaza and c.segmento = 'TYCMORS' and c.potencial_llantas_mes >= 10 and c.participacion < 0.5
          and not exists (select 1 from public.interacciones i where i.cuenta_id = k.id and i.fecha > v_hoy - 30)
        order by c.potencial_llantas_mes * (1 - least(c.participacion, 1)) desc limit 10) t), '[]'::jsonb);
  elsif v_zona is not null then
    v_res := v_res || coalesce((
      select jsonb_agg(x order by (x->>'venta_ly')::numeric desc) from (
        select jsonb_build_object('prioridad', 5, 'tipo', 'caida', 'cuenta_id', k.id, 'id_crm', c.id_crm, 'prospecto_id', null,
                 'expediente_id', null, 'nombre', c.cliente, 'texto', 'Recuperar cliente con caída',
                 'objetivo', 'Entender por qué bajó su compra y recuperar el volumen',
                 'chip', 'compra ' || cd.pct || '% vs año anterior', 'color', 'rojo',
                 'con_saldo_vencido', c.con_saldo_vencido, 'venta_ly', cd.venta_ly, 'propia', true) as x
        from public._caida_clientes() cd
        join lateral (select * from public.clientes c2 where c2.cuenta = cd.idcliente and c2.zona = v_zona
                      order by c2.id_crm limit 1) c on true
        join public.subsegmentos s on s.subsegmento = c.subsegmento and s.cuenta_meta
        left join public.cuentas k on k.id_crm = c.id_crm
        where cd.pct < 60
          and not exists (select 1 from public.interacciones i where i.cuenta_id = k.id and i.fecha > v_hoy - 30)
        order by cd.venta_ly desc limit 10) t), '[]'::jsonb);
    v_res := v_res || coalesce((
      select jsonb_agg(x order by (x->>'orden_sub')::int, (x->>'lugar')::int nulls last) from (
        select jsonb_build_object('prioridad', 6, 'tipo', 'top', 'cuenta_id', k.id, 'id_crm', null, 'prospecto_id', p.id,
                 'expediente_id', null, 'nombre', p.empresa, 'texto', 'Primer acercamiento · lista objetivo',
                 'objetivo', 'Conseguir a quien decide la compra y los datos básicos',
                 'chip', s.corto, 'color', 'gris', 'orden_sub', s.orden, 'lugar', p.lugar_top, 'propia', true) as x
        from public.prospectos p
        join public.subsegmentos s on s.subsegmento = p.subsegmento_estimado
        left join public.cuentas k on k.prospecto_id = p.id
        where p.en_top and p.zona = v_zona and coalesce(p.tipo, '') <> 'Cliente activo'
          and not exists (select 1 from public.interacciones i where i.cuenta_id = k.id)
        order by s.orden, p.lugar_top nulls last limit 10) t), '[]'::jsonb);
  end if;

  -- Orden final por prioridad.
  select coalesce(jsonb_agg(x order by (x->>'prioridad')::int, n), '[]'::jsonb) into v_res
  from jsonb_array_elements(v_res) with ordinality as t(x, n);

  return jsonb_build_object('zona_sin_asignar', v_zona is null, 'filas', v_res,
                            'usuario', (select nombre from public.perfiles where id = v_u),
                            'semana_campo', case when sc.id is not null then jsonb_build_object(
                              'plaza', sc.plaza, 'desde', sc.desde, 'hasta', sc.hasta, 'pospuestos', v_pos,
                              'otra_zona', not exists (select 1 from public.regiones r join public.sucursales s on s.sucursal = r.sucursal
                                                       where r.plaza = sc.plaza and s.zona = v_zona)) end);
end $$;
revoke execute on function public.agenda_edn(uuid) from public, anon;
grant execute on function public.agenda_edn(uuid) to authenticated;
