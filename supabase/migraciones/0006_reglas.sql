-- 0006 · Reglas de negocio iniciales (docs/modelo-datos.md §5).
-- zonas (D-22), regla D-15 en la base, primera compra (D-14, D-18) e incorporación automática.

-- ¿Quién llama es un proceso de servidor (script de carga con service_role o conexión directa)?
create or replace function public.es_servicio()
returns boolean
language sql stable
set search_path = public, pg_temp
as $$
  -- service_role por la API (script de carga) o conexión directa sin JWT (migraciones, pruebas de superusuario).
  select coalesce(auth.role(), '') = 'service_role'
      or (auth.role() is null and session_user in ('postgres', 'supabase_admin'))
$$;
revoke execute on function public.es_servicio() from public, anon;
grant execute on function public.es_servicio() to authenticated;

-- ---------------------------------------------------------------- zonas (D-22)
create or replace function public.zona_de_sucursal(p_sucursal text)
returns text
language sql stable security definer
set search_path = public, pg_temp
as $$
  select s.zona from public.sucursales s where s.sucursal = p_sucursal
$$;

-- Zona de una ciudad: la única zona de sus sucursales; si hay más de una, sin zona (T-03).
create or replace function public.zona_de_ciudad(p_ciudad text)
returns text
language sql stable security definer
set search_path = public, pg_temp
as $$
  select case when count(distinct s.zona) = 1 then min(s.zona) end
  from public.sucursales s
  where s.zona is not null and public.normalizar(s.ciudad) = public.normalizar(p_ciudad)
$$;

revoke execute on function public.zona_de_sucursal(text) from public, anon;
revoke execute on function public.zona_de_ciudad(text) from public, anon;
grant execute on function public.zona_de_sucursal(text) to authenticated;
grant execute on function public.zona_de_ciudad(text) to authenticated;

-- Recalcula la columna zona de los datos cargados y de las cuentas. La llama la carga.
create or replace function public.recalcular_zonas()
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
begin
  if not (public.es_servicio() or coalesce(public.rol_actual() = 'admin', false)) then
    raise exception 'CRM: solo el administrador recalcula zonas';
  end if;

  update public.clientes c set zona = s.zona
  from public.sucursales s
  where s.sucursal = c.sucursal and c.zona is distinct from s.zona;
  update public.clientes c set zona = null
  where c.zona is not null and not exists (
    select 1 from public.sucursales s where s.sucursal = c.sucursal and s.zona = c.zona);

  with z as (select cuenta, min(zona) as zona from public.clientes where cuenta is not null group by cuenta)
  update public.ventas v set zona = z.zona
  from z where z.cuenta = v.idcliente and v.zona is distinct from z.zona;
  update public.ventas v set zona = null
  where v.zona is not null and not exists (
    select 1 from public.clientes c where c.cuenta = v.idcliente and c.zona = v.zona);

  with z as (select cuenta, min(zona) as zona from public.clientes where cuenta is not null group by cuenta)
  update public.ventas_hist_mensual v set zona = z.zona
  from z where z.cuenta = v.idcliente and v.zona is distinct from z.zona;
  update public.ventas_hist_mensual v set zona = null
  where v.zona is not null and not exists (
    select 1 from public.clientes c where c.cuenta = v.idcliente and c.zona = v.zona);

  -- Mapa ciudad normalizada -> zona, calculado una sola vez (T-03: ciudad con más de una zona = sin zona).
  create temp table if not exists _zc (n text primary key, zona text) on commit drop;
  truncate pg_temp._zc;
  insert into pg_temp._zc
  select public.normalizar(s.ciudad), case when count(distinct s.zona) = 1 then min(s.zona) end
  from public.sucursales s
  where s.zona is not null and s.ciudad is not null
  group by 1;
  create temp table if not exists _zcli (cuenta text primary key, zona text) on commit drop;
  truncate pg_temp._zcli;
  insert into pg_temp._zcli select cuenta, min(zona) from public.clientes where cuenta is not null group by cuenta;

  -- Prospectos: zona del cliente si cruza con CRM; si no, la de su ciudad.
  with n as (
    select p.id, coalesce(c.zona, zc.zona) as zona
    from public.prospectos p
    left join pg_temp._zcli c on c.cuenta = p.idcliente
    left join pg_temp._zc zc on zc.n = public.normalizar(p.ciudad))
  update public.prospectos p set zona = n.zona
  from n where n.id = p.id and p.zona is distinct from n.zona;

  -- Cuentas: misma regla. El EDN solo se llena donde está vacío (T-05: no se quitan cuentas).
  with n as (
    select k.id, coalesce(c.zona, p.zona, zc.zona) as zona
    from public.cuentas k
    left join public.clientes c on c.id_crm = k.id_crm
    left join public.prospectos p on p.id = k.prospecto_id
    left join pg_temp._zc zc on zc.n = public.normalizar(k.ciudad))
  update public.cuentas k set zona = n.zona
  from n where n.id = k.id and k.zona is distinct from n.zona;

  update public.zonas z set edn_id = (
      select p.id from public.perfiles p
      where p.rol = 'edn' and p.activo and p.zona = z.zona order by p.creado_en limit 1)
  where z.edn_id is null;

  update public.cuentas k set edn_id = z.edn_id
  from public.zonas z
  where k.zona = z.zona and k.edn_id is null and z.edn_id is not null;

  -- El expediente sigue al dueño de la cuenta cuando la zona recibe EDN (D-13), con renglón en expediente_eventos.
  with asignados as (
    update public.expedientes e set edn_id = k.edn_id
    from public.cuentas k
    where k.id = e.cuenta_id and e.edn_id is null and k.edn_id is not null
    returning e.id, e.etapa)
  insert into public.expediente_eventos (expediente_id, evento, de, a, usuario_id, detalle)
  select id, 'asignado', etapa::text, etapa::text, null, 'Automático: la zona recibió EDN' from asignados;
end $$;
revoke execute on function public.recalcular_zonas() from public, anon;
grant execute on function public.recalcular_zonas() to authenticated, service_role;  -- service_role: script de carga
-- La API corta toda consulta a los 8 s (rol authenticator). Recalcular zonas sobre ~38 mil clientes y ~50 mil ventas
-- tardó 75 s en dev la primera vez, así que service_role (solo lo usan los scripts de carga con la llave secreta)
-- tiene su propio límite. PostgREST aplica la configuración del rol que suplanta.
-- Para revertir: alter role service_role reset statement_timeout;
alter role service_role set statement_timeout = '3min';
notify pgrst, 'reload config';

-- ---------------------------------------------------------------- D-15 en la base (T-07)
create or replace function public.validar_d15()
returns trigger
language plpgsql
set search_path = public, pg_temp
as $$
declare
  v_id_crm text;
  v_abre   boolean;
begin
  if new.estado <> 'activo' then
    return new;
  end if;
  select c.id_crm, s.abre_expediente into v_id_crm, v_abre
  from public.cuentas c left join public.subsegmentos s on s.subsegmento = c.subsegmento
  where c.id = new.cuenta_id;
  if v_id_crm is null and coalesce(v_abre, false) = false then
    raise exception 'CRM: No cuenta para la meta: canalízalo a la sucursal';
  end if;
  return new;
end $$;

drop trigger if exists expedientes_d15 on public.expedientes;
create trigger expedientes_d15
  before insert or update of estado, etapa on public.expedientes
  for each row execute function public.validar_d15();

create or replace function public.tocar_actualizado()
returns trigger
language plpgsql
set search_path = public, pg_temp
as $$
begin
  new.actualizado_en := now();
  return new;
end $$;
drop trigger if exists expedientes_tocar on public.expedientes;
create trigger expedientes_tocar before update on public.expedientes
  for each row execute function public.tocar_actualizado();

revoke execute on function public.validar_d15() from public, anon, authenticated;
revoke execute on function public.tocar_actualizado() from public, anon, authenticated;

-- ---------------------------------------------------------------- primera compra (D-14, D-18, T-08)
-- Cuenta del ERP del expediente: No. CRM capturado en Conexión CA o el id_crm de la cuenta.
create or replace function public.cuenta_erp_expediente(p_expediente uuid)
returns text
language sql stable security definer
set search_path = public, pg_temp
as $$
  select cl.cuenta
  from public.expedientes e
  join public.cuentas c on c.id = e.cuenta_id
  join public.clientes cl on cl.id_crm = coalesce(nullif(trim(e.ca_id_crm), ''), c.id_crm)
  where e.id = p_expediente
$$;

-- Fecha del primer contacto: la primera interacción marcada como primer contacto.
create or replace function public.fecha_primer_contacto(p_expediente uuid)
returns date
language sql stable security definer
set search_path = public, pg_temp
as $$
  select coalesce(
    (select min(i.fecha) from public.interacciones i
      join public.expedientes e on e.cuenta_id = i.cuenta_id
      where e.id = p_expediente and i.marca_primer_contacto),
    (select e.primer_contacto_en from public.expedientes e where e.id = p_expediente))
$$;

-- Primera fecha con venta > 0 posterior (estricto) al primer contacto.
create or replace function public.primera_compra(p_expediente uuid)
returns date
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_cuenta text := public.cuenta_erp_expediente(p_expediente);
  v_corte  date := public.fecha_primer_contacto(p_expediente);
begin
  if public.rol_actual() is null and not public.es_servicio() then
    raise exception 'CRM: sesión no válida';
  end if;
  if v_cuenta is null or v_corte is null then
    return null;
  end if;
  return (select min(v.fecha) from public.ventas v
          where v.idcliente = v_cuenta and v.venta > 0 and v.fecha > v_corte);
end $$;

-- ¿Es cuenta nueva? Sin compra en los p_meses anteriores al primer contacto (P-02, opción A).
create or replace function public.es_cuenta_nueva(p_expediente uuid, p_meses int default 12)
returns boolean
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_cuenta text := public.cuenta_erp_expediente(p_expediente);
  v_corte  date := public.fecha_primer_contacto(p_expediente);
  v_desde  date;
begin
  if v_cuenta is null then
    return true;  -- prospecto que aún no tiene No. CRM: es nuevo
  end if;
  if v_corte is null then
    v_corte := current_date;
  end if;
  v_desde := (v_corte - make_interval(months => p_meses))::date;
  return not exists (select 1 from public.ventas v
                     where v.idcliente = v_cuenta and v.venta > 0 and v.fecha >= v_desde and v.fecha <= v_corte)
     and not exists (select 1 from public.ventas_hist_mensual h
                     where h.idcliente = v_cuenta and h.venta > 0
                       and make_date(h.anio, h.mes, 1) >= date_trunc('month', v_desde)::date
                       and make_date(h.anio, h.mes, 1) <= v_corte);
end $$;

-- Recalcula un expediente: primera compra, meses con compra y paso a Incorporado.
-- Incorporado (E6): Israel aceptó la entrega y hay compras en 2+ meses calendario.
-- Interna: no se otorga a nadie; la usan actualizar_incorporacion() y aceptar_entrega().
create or replace function public._recalcular_expediente(p_expediente uuid)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  e        public.expedientes;
  v_cuenta text;
  v_pc     date;
  v_meses  int := 0;
begin
  select * into e from public.expedientes where id = p_expediente for update;
  if not found then return; end if;
  v_cuenta := public.cuenta_erp_expediente(p_expediente);
  if v_cuenta is not null then
    select min(v.fecha) into v_pc from public.ventas v
    where v.idcliente = v_cuenta and v.venta > 0 and v.fecha > public.fecha_primer_contacto(p_expediente);
  end if;
  if v_pc is not null then
    select count(distinct (v.anio, v.mes)) into v_meses from public.ventas v
    where v.idcliente = v_cuenta and v.venta > 0 and v.fecha >= v_pc;
  end if;

  if e.primera_compra is distinct from v_pc or e.meses_con_compra <> v_meses then
    update public.expedientes set primera_compra = v_pc, meses_con_compra = v_meses where id = p_expediente;
    if e.primera_compra is null and v_pc is not null then
      insert into public.expediente_eventos (expediente_id, evento, a, usuario_id, detalle)
      values (p_expediente, 'primera_compra', v_pc::text, null, 'Detectada en ventas cargadas');
    end if;
  end if;

  if e.etapa = 'conexion_ca' and e.ca_validacion = 'aceptada' and e.estado = 'activo' and v_meses >= 2 then
    update public.expedientes
      set etapa = 'incorporado', incorporado_en = now(), fecha_etapa = now()
      where id = p_expediente;
    insert into public.expediente_eventos (expediente_id, evento, de, a, usuario_id, detalle)
    values (p_expediente, 'etapa', 'conexion_ca', 'incorporado', null,
            format('Automático: compras en %s meses', v_meses));
  end if;
end $$;
revoke execute on function public._recalcular_expediente(uuid) from public, anon, authenticated;

create or replace function public.actualizar_incorporacion()
returns int
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  r record;
  n int := 0;
begin
  if not (public.es_servicio() or coalesce(public.rol_actual() in ('admin', 'puente'), false)) then
    raise exception 'CRM: no tienes permiso para recalcular la incorporación';
  end if;
  for r in select id from public.expedientes where estado <> 'perdido' loop
    perform public._recalcular_expediente(r.id);
    n := n + 1;
  end loop;
  return n;
end $$;

revoke execute on function public.cuenta_erp_expediente(uuid) from public, anon, authenticated;
revoke execute on function public.fecha_primer_contacto(uuid) from public, anon, authenticated;
revoke execute on function public.primera_compra(uuid) from public, anon, authenticated;
revoke execute on function public.es_cuenta_nueva(uuid, int) from public, anon, authenticated;
revoke execute on function public.actualizar_incorporacion() from public, anon;
grant execute on function public.actualizar_incorporacion() to authenticated, service_role;  -- service_role: script de carga
