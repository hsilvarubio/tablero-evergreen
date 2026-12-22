-- 0019 · C-02 · recalcular_zonas por partes (producción, 21 dic).
-- En producción, recalcular_zonas() no terminó ni con 15 min en el SQL Editor: era la primera vez y tenía que poner
-- zona a ~417 mil renglones de ventas en una sola transacción (cada cambio de zona reescribe además los índices de
-- ventas, incluido el cubriente de 0018, que lleva zona). En desarrollo casi todas ya tenían zona y no se notó.
--
-- Ahora son dos partes:
--   * recalcular_zonas_sin_ventas(): clientes, histórico mensual, prospectos, cuentas, EDN de zonas y expedientes.
--     No toca ventas. Va PRIMERO: la zona de las ventas sale de la zona de los clientes.
--   * recalcular_zonas_mes(anio, mes): solo las ventas de ese mes (~17 mil renglones), una transacción por mes.
-- recalcular_zonas() se queda (la usan crear_usuarios.py y las pruebas) y llama a las dos partes, en el mismo orden.
-- Misma regla que 0006: zona de la venta = min(zona) de los clientes con esa cuenta; sin cliente, sin zona.
-- Idempotente.

-- ---------------------------------------------------------------- parte sin ventas
create or replace function public.recalcular_zonas_sin_ventas()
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
revoke execute on function public.recalcular_zonas_sin_ventas() from public, anon;
grant execute on function public.recalcular_zonas_sin_ventas() to authenticated, service_role;

-- ---------------------------------------------------------------- ventas de un mes
-- Devuelve los renglones que cambiaron de zona. Un solo update por mes (antes eran dos pasadas sobre toda la tabla:
-- poner la zona del cliente y luego quitar la que ya no correspondía); el resultado es el mismo.
create or replace function public.recalcular_zonas_mes(p_anio int, p_mes int)
returns int
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  v_n int;
begin
  if not (public.es_servicio() or coalesce(public.rol_actual() = 'admin', false)) then
    raise exception 'CRM: solo el administrador recalcula zonas';
  end if;
  if p_anio is null or p_mes is null or p_mes not between 1 and 12 then
    raise exception 'CRM: mes no válido';
  end if;

  with z as (
    select cuenta, min(zona) as zona from public.clientes where cuenta is not null group by cuenta),
  n as (
    select v.id, z.zona
    from public.ventas v left join z on z.cuenta = v.idcliente
    where v.anio = p_anio and v.mes = p_mes)
  update public.ventas v set zona = n.zona
  from n
  where v.id = n.id and v.anio = p_anio and v.mes = p_mes and v.zona is distinct from n.zona;
  get diagnostics v_n = row_count;
  return v_n;
end $$;
revoke execute on function public.recalcular_zonas_mes(int, int) from public, anon;
grant execute on function public.recalcular_zonas_mes(int, int) to authenticated, service_role;

-- ---------------------------------------------------------------- la de siempre, por partes
-- Misma firma y mismo efecto que en 0006, para crear_usuarios.py y las pruebas. Con una carga
-- grande en producción usa el script: `cargar_datos.py --solo recalculos` (un RPC por mes).
create or replace function public.recalcular_zonas()
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  m record;
begin
  if not (public.es_servicio() or coalesce(public.rol_actual() = 'admin', false)) then
    raise exception 'CRM: solo el administrador recalcula zonas';
  end if;
  perform public.recalcular_zonas_sin_ventas();
  for m in select distinct anio, mes from public.ventas order by anio, mes loop
    perform public.recalcular_zonas_mes(m.anio, m.mes);
  end loop;
end $$;
revoke execute on function public.recalcular_zonas() from public, anon;
grant execute on function public.recalcular_zonas() to authenticated, service_role;
