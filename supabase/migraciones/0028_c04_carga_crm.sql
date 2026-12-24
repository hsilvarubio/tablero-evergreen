-- 0028 · C04-E2: cargar Clientes (CRM) desde Admin (D-76, D-75, D-80). Idempotente.
-- Mismo patrón que 0017 (staging por lotes, todo exige admin) y misma regla que el script: upsert sin borrar (T-31).
-- La API corta cada llamada a los 8 s: la confirmación va por lotes y los recálculos en pasos acotados por tiempo,
-- solo para las cuentas y clientes que cambiaron. Nunca congela la base.

do $$ begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

-- ---------------------------------------------------------------- clientes que ya no vienen en el CRM
-- Fecha del último CRM cargado si el cliente no vino en él; null = vigente.
alter table public.clientes add column if not exists no_viene_crm date;
grant select (no_viene_crm) on public.clientes to authenticated;

-- El renglón que escribe el script (service_role) viene en el archivo: vuelve a estar vigente.
create or replace function public._clientes_cargado_en()
returns trigger
language plpgsql
set search_path = public, pg_temp
as $$
begin
  if current_user = 'service_role' then
    new.cargado_en := now();
    new.no_viene_crm := null;
  end if;
  return new;
end $$;
revoke execute on function public._clientes_cargado_en() from public, anon, authenticated;

-- Devuelve cuántos dejaron de venir con esta carga; a los que ya faltaban solo les actualiza la fecha.
create or replace function public._marcar_ausentes_crm(p_inicio timestamptz, p_fecha date)
returns int
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare n int;
begin
  select count(*) into n from public.clientes where (cargado_en is null or cargado_en < p_inicio) and no_viene_crm is null;
  update public.clientes set no_viene_crm = p_fecha
  where (cargado_en is null or cargado_en < p_inicio) and no_viene_crm is distinct from p_fecha;
  return n;
end $$;
revoke execute on function public._marcar_ausentes_crm(timestamptz, date) from public, anon, authenticated;

-- Para el script: p_id_crm es el primer cliente que escribió; todo lo de esa carga tiene su hora o una posterior.
-- Si dejaría de venir más del 5% de los vigentes, el archivo parece parcial: no marca a nadie y devuelve -1.
create or replace function public.marcar_ausentes_crm(p_id_crm text)
returns int
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare v_ini timestamptz; v_faltan int; v_vigentes int;
begin
  if not (public.es_servicio() or coalesce(public.rol_actual() = 'admin', false)) then
    raise exception 'CRM: solo el administrador carga datos';
  end if;
  select cargado_en into v_ini from public.clientes where id_crm = p_id_crm;
  if v_ini is null then raise exception 'CRM: ese cliente no viene de una carga'; end if;
  select count(*) filter (where cargado_en is null or cargado_en < v_ini), count(*) into v_faltan, v_vigentes
  from public.clientes where no_viene_crm is null;
  if v_faltan > 0.05 * v_vigentes then return -1; end if;
  return public._marcar_ausentes_crm(v_ini, public.fecha_negocio(v_ini));
end $$;
revoke execute on function public.marcar_ausentes_crm(text) from public, anon, authenticated;
grant execute on function public.marcar_ausentes_crm(text) to service_role;

-- ---------------------------------------------------------------- comparación de valores (D-75)
-- Igual que en 0022, pero sin el '_x000D_' (retorno de carro de Excel) que el script dejaba escrito en direcciones y
-- nombres: al corregirlo, el archivo no debe parecer un tercer valor y sustituir lo editado (D-80).
create or replace function public._valor_norm(p_campo text, p_valor text)
returns text
language sql immutable
set search_path = public, pg_temp
as $$
  select case
    when x.v = '' then null
    when p_campo in ('parque_vehicular', 'camiones') and x.v ~ '^-?[0-9]+(\.[0-9]+)?$'
      then trim(to_char(x.v::numeric, 'FM999999999990.999999'), '.')
    when p_campo = 'cp' then regexp_replace(x.v, '\.0+$', '')
    when p_campo in ('email') then lower(x.v)
    when p_campo in ('telefono', 'celular') then regexp_replace(x.v, '[^0-9]', '', 'g')
    else upper(regexp_replace(x.v, '\s+', ' ', 'g')) end
  from (select trim(replace(p_valor, '_x000D_', ' ')) as v) x
$$;
revoke execute on function public._valor_norm(text, text) from public, anon, authenticated;

-- ---------------------------------------------------------------- staging
alter table public.cargas_pendientes drop constraint if exists cargas_pendientes_tipo_check;
alter table public.cargas_pendientes add constraint cargas_pendientes_tipo_check
  check (tipo in ('ventas', 'credito_express', 'clientes'));

-- Lo que falta recalcular después de cargar clientes: cuentas (zona) y clientes (potencial). No depende de la carga:
-- si una se corta después de guardar, la siguiente termina lo que quedó (ya no vería diferencias contra el archivo).
create table if not exists public.cargas_recalculo (
  tipo  text not null check (tipo in ('zona', 'potencial')),
  clave text not null,
  primary key (tipo, clave)
);
alter table public.cargas_recalculo enable row level security;
revoke all on public.cargas_recalculo from anon, authenticated;
grant all on public.cargas_recalculo to service_role;

-- Orden real entre una edición y una carga simultáneas desde Admin (el script sigue con now(): no correrlo mientras se edita): las dos toman la hora ya con el renglón del cliente bloqueado.
-- Con now() (inicio de la llamada) la carga podía pisar una edición recién guardada sin que la conciliación la viera.
alter table public.cambios_crm alter column creado_en set default clock_timestamp();
do $$
declare v_def text := pg_get_functiondef('public.conciliar_cambios_crm(boolean)'::regprocedure);
begin
  if position('reaplicado_en = clock_timestamp()' in v_def) > 0 then return; end if;
  if position('reaplicado_en = now()' in v_def) = 0 then raise exception 'CRM: no se encontró reaplicado_en en conciliar_cambios_crm'; end if;
  execute replace(v_def, 'reaplicado_en = now()', 'reaplicado_en = clock_timestamp()');
end $$;

-- Una carga de clientes no se cierra sin conciliar: lo editado quedaría pisado por el archivo.
alter table public.cargas_pendientes add column if not exists conciliada boolean not null default false;

create or replace function public.carga_iniciar(p_tipo text, p_archivo text, p_fecha_lista date default null)
returns uuid
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare v_id uuid;
begin
  perform public._exigir_admin();
  if p_tipo not in ('ventas', 'credito_express', 'clientes') then raise exception 'CRM: Tipo de carga no válido'; end if;
  if p_tipo = 'credito_express' and p_fecha_lista is null then
    raise exception 'CRM: No encuentro la fecha de la lista en el nombre del archivo (se espera _DDMMAAAA)';
  end if;
  if p_tipo = 'clientes' and (p_fecha_lista is null or p_fecha_lista > public.hoy_negocio()) then
    raise exception 'CRM: Escribe la fecha del archivo del CRM (no puede ser futura)';
  end if;
  -- Cargas abandonadas de más de un día.
  delete from public.cargas_pendientes where creado_en < now() - interval '1 day';
  insert into public.cargas_pendientes (tipo, archivo, fecha_lista, usuario_id)
  values (p_tipo, left(coalesce(p_archivo, ''), 200), p_fecha_lista, auth.uid()) returning id into v_id;
  return v_id;
end $$;

-- Renglones del staging con sus tipos.
create or replace function public._carga_clientes_filas(p_carga uuid)
returns table (staging_id bigint, id_crm text, cuenta text, cliente text, rfc text, agrupador text, segmento text, subsegmento text,
               sucursal text, asesor text, abreviacion text, status text, direccion text, colonia text, cp text, poblacion text,
               parque_vehicular numeric, camiones numeric, potencial_mensual numeric, venta_ult_mes numeric, venta_u365 numeric,
               saldo_vigente numeric, saldo_vencido numeric, saldo_total numeric)
language sql stable security definer
set search_path = public, pg_temp
as $$
  select s.id, x.* from public.cargas_staging s
  cross join lateral jsonb_to_record(s.fila) as x(id_crm text, cuenta text, cliente text, rfc text, agrupador text, segmento text,
    subsegmento text, sucursal text, asesor text, abreviacion text, status text, direccion text, colonia text, cp text, poblacion text,
    parque_vehicular numeric, camiones numeric, potencial_mensual numeric, venta_ult_mes numeric, venta_u365 numeric,
    saldo_vigente numeric, saldo_vencido numeric, saldo_total numeric)
  where s.carga = p_carga
$$;
revoke execute on function public._carga_clientes_filas(uuid) from public, anon, authenticated;

-- Resumen antes de escribir. La conciliación se simula solo con los clientes que tienen cambios abiertos: se les pone
-- lo del archivo, se concilia y todo se deshace.
create or replace function public.carga_resumen_clientes(p_carga uuid)
returns jsonb
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare c public.cargas_pendientes; v_res jsonb; v_con jsonb;
begin
  perform public._exigir_admin();
  c := public._carga_mia(p_carga);
  if c.tipo <> 'clientes' then raise exception 'CRM: Esta carga no es de clientes'; end if;

  create temp table if not exists _crm_arch (like public.clientes) on commit drop;
  truncate pg_temp._crm_arch;
  insert into pg_temp._crm_arch (id_crm, cuenta, cliente, segmento, subsegmento, sucursal, abreviacion, parque_vehicular)
  select distinct on (f.id_crm) f.id_crm, f.cuenta, f.cliente, f.segmento, f.subsegmento, f.sucursal, f.abreviacion, f.parque_vehicular
  from public._carga_clientes_filas(p_carga) f where nullif(f.id_crm, '') is not null
  order by f.id_crm, f.staging_id;  -- repetido: se queda el primero, igual que la página y el script
  analyze pg_temp._crm_arch;

  with ab as (  -- los campos editados aquí se cuentan en la conciliación, no como cambios del CRM
    select distinct id_crm, campo from public.cambios_crm where entidad = 'cliente' and aplicado and estado in ('pendiente', 'enviado')),
  d as (
    select a.id_crm, a.cuenta, k.id_crm is null as nuevo, k.no_viene_crm is not null as regresa,
           k.id_crm is not null and a.segmento is distinct from k.segmento and not exists (select 1 from ab where ab.id_crm = a.id_crm and ab.campo = 'segmento') as seg,
           k.id_crm is not null and a.subsegmento is distinct from k.subsegmento and not exists (select 1 from ab where ab.id_crm = a.id_crm and ab.campo = 'subsegmento') as sub,
           k.id_crm is not null and a.sucursal is distinct from k.sucursal and not exists (select 1 from ab where ab.id_crm = a.id_crm and ab.campo = 'sucursal') as suc,
           k.id_crm is not null and a.abreviacion is distinct from k.abreviacion and not exists (select 1 from ab where ab.id_crm = a.id_crm and ab.campo = 'abreviacion') as abr,
           k.id_crm is not null and a.parque_vehicular is distinct from k.parque_vehicular and not exists (select 1 from ab where ab.id_crm = a.id_crm and ab.campo = 'parque_vehicular') as par
    from pg_temp._crm_arch a left join public.clientes k on k.id_crm = a.id_crm),
  aus as (
    select k.id_crm, k.cuenta, k.no_viene_crm from public.clientes k
    where not exists (select 1 from pg_temp._crm_arch a where a.id_crm = k.id_crm))
  select jsonb_build_object('tipo', c.tipo, 'archivo', c.archivo, 'fecha_lista', c.fecha_lista,
    'en_archivo', (select count(*) from d), 'nuevos', (select count(*) from d where nuevo), 'regresan', (select count(*) from d where regresa),
    'vigentes', (select count(*) from public.clientes where no_viene_crm is null),
    'ya_no_vienen', (select count(*) from aus where no_viene_crm is null),
    'ausentes_antes', (select count(*) from aus where no_viene_crm is not null),
    'cambios', (select jsonb_build_object('segmento', count(*) filter (where seg), 'subsegmento', count(*) filter (where sub),
                  'sucursal', count(*) filter (where suc), 'abreviacion', count(*) filter (where abr),
                  'parque_vehicular', count(*) filter (where par)) from d),
    'base_afectadas', (select count(*) from public.cuentas_base b where b.idcliente in (
        select cuenta from d where seg or sub or suc or abr or par
        union all select cuenta from aus where no_viene_crm is null)))
  into v_res;

  begin
    update public.clientes k set
      cuenta = f.cuenta, cliente = coalesce(f.cliente, '(sin nombre)'), rfc = f.rfc, agrupador = f.agrupador, segmento = f.segmento,
      subsegmento = f.subsegmento, sucursal = f.sucursal, asesor = f.asesor, abreviacion = f.abreviacion, status = f.status,
      direccion = f.direccion, colonia = f.colonia, cp = f.cp, poblacion = f.poblacion, parque_vehicular = f.parque_vehicular,
      camiones = f.camiones, cargado_en = clock_timestamp()
    from public._carga_clientes_filas(p_carga) f
    where f.id_crm = k.id_crm
      and k.id_crm in (select x.id_crm from public.cambios_crm x where x.entidad = 'cliente' and x.estado in ('pendiente', 'enviado'));
    v_con := public.conciliar_cambios_crm(true);
    raise exception using errcode = 'P0098', message = 'simulación';
  exception when sqlstate 'P0098' then null;
  end;
  return v_res || jsonb_build_object('conciliacion', v_con);
end $$;

-- Escribe hasta p_limite clientes del staging. Devuelve los que faltan.
create or replace function public.carga_confirmar_clientes(p_carga uuid, p_limite int default 3000)
returns int
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare c public.cargas_pendientes; v_ids bigint[]; v_carga_id bigint; n int; v_hora timestamptz;
begin
  perform public._exigir_admin();
  c := public._carga_mia(p_carga);
  if c.tipo <> 'clientes' then raise exception 'CRM: Esta carga no es de clientes'; end if;
  -- Sin ID o repetidos (se queda el primero): fuera desde la primera llamada, para que no dependa de en qué lote caen.
  delete from public.cargas_staging where id in (
    select x.id from (select s.id, nullif(s.fila ->> 'id_crm', '') as idc,
                             row_number() over (partition by s.fila ->> 'id_crm' order by s.id) as n
                      from public.cargas_staging s where s.carga = p_carga) x
    where x.idc is null or x.n > 1);
  update public.cargas_pendientes set conciliada = false where id = p_carga and conciliada
    and exists (select 1 from public.cargas_staging where carga = p_carga);
  select array_agg(id) into v_ids from (
    select s.id from public.cargas_staging s where s.carga = p_carga order by s.id limit least(greatest(coalesce(p_limite, 3000), 1), 5000)) t;
  if v_ids is null then return 0; end if;

  create temp table if not exists _crm_lote (like public.clientes) on commit drop;
  truncate pg_temp._crm_lote;
  insert into pg_temp._crm_lote (id_crm, cuenta, cliente, rfc, agrupador, segmento, subsegmento, sucursal, asesor, abreviacion, status,
    direccion, colonia, cp, poblacion, parque_vehicular, camiones, potencial_mensual, venta_ult_mes, venta_u365,
    saldo_vigente, saldo_vencido, saldo_total)
  select distinct on (x.id_crm) x.id_crm, x.cuenta, coalesce(x.cliente, '(sin nombre)'), x.rfc, x.agrupador, x.segmento, x.subsegmento,
    x.sucursal, x.asesor, x.abreviacion, x.status, x.direccion, x.colonia, x.cp, x.poblacion, x.parque_vehicular, x.camiones,
    x.potencial_mensual, x.venta_ult_mes, x.venta_u365, x.saldo_vigente, x.saldo_vencido, x.saldo_total
  from public.cargas_staging s cross join lateral jsonb_populate_record(null::public.clientes, s.fila) x
  where s.id = any (v_ids) and nullif(x.id_crm, '') is not null
  order by x.id_crm, s.id;

  -- Espera a las ediciones en curso de estos clientes; la hora de la carga se toma después (ver arriba).
  perform 1 from public.clientes k where k.id_crm in (select l.id_crm from pg_temp._crm_lote l) order by k.id_crm for update;
  v_hora := clock_timestamp();

  -- Antes de escribir: qué habrá que recalcular (altas y cambios de cuenta; los de sucursal los ve la conciliación).
  insert into public.cargas_recalculo (tipo, clave)
  select distinct 'zona', q.cuenta
  from pg_temp._crm_lote l left join public.clientes k on k.id_crm = l.id_crm
  cross join lateral (values (l.cuenta), (k.cuenta)) q(cuenta)
  where q.cuenta is not null
    and (k.id_crm is null or l.cuenta is distinct from k.cuenta)
  on conflict do nothing;
  insert into public.cargas_recalculo (tipo, clave)
  select 'potencial', l.id_crm
  from pg_temp._crm_lote l left join public.clientes k on k.id_crm = l.id_crm
  where k.id_crm is null or l.parque_vehicular is distinct from k.parque_vehicular or l.cuenta is distinct from k.cuenta
  on conflict do nothing;

  insert into public.clientes as k (id_crm, cuenta, cliente, rfc, agrupador, segmento, subsegmento, sucursal, asesor, abreviacion, status,
    direccion, colonia, cp, poblacion, parque_vehicular, camiones, potencial_mensual, venta_ult_mes, venta_u365,
    saldo_vigente, saldo_vencido, saldo_total, cargado_en, no_viene_crm)
  select id_crm, cuenta, cliente, rfc, agrupador, segmento, subsegmento, sucursal, asesor, abreviacion, status,
    direccion, colonia, cp, poblacion, parque_vehicular, camiones, potencial_mensual, venta_ult_mes, venta_u365,
    saldo_vigente, saldo_vencido, saldo_total, v_hora, null
  from pg_temp._crm_lote
  on conflict (id_crm) do update set
    cuenta = excluded.cuenta, cliente = excluded.cliente, rfc = excluded.rfc, agrupador = excluded.agrupador, segmento = excluded.segmento,
    subsegmento = excluded.subsegmento, sucursal = excluded.sucursal, asesor = excluded.asesor, abreviacion = excluded.abreviacion,
    status = excluded.status, direccion = excluded.direccion, colonia = excluded.colonia, cp = excluded.cp, poblacion = excluded.poblacion,
    parque_vehicular = excluded.parque_vehicular, camiones = excluded.camiones, potencial_mensual = excluded.potencial_mensual,
    venta_ult_mes = excluded.venta_ult_mes, venta_u365 = excluded.venta_u365, saldo_vigente = excluded.saldo_vigente,
    saldo_vencido = excluded.saldo_vencido, saldo_total = excluded.saldo_total, cargado_en = excluded.cargado_en, no_viene_crm = null;
  get diagnostics n = row_count;

  select id into v_carga_id from public.cargas where tabla = 'clientes' and entorno = 'web:' || p_carga::text;
  if v_carga_id is null then
    insert into public.cargas (tabla, archivo, renglones, usuario, entorno)
    values ('clientes', c.archivo, n, (select correo from public.perfiles where id = auth.uid()), 'web:' || p_carga::text);
  else
    update public.cargas set renglones = renglones + n where id = v_carga_id;
  end if;
  delete from public.cargas_staging where id = any (v_ids);
  return (select count(*) from public.cargas_staging where carga = p_carga);
end $$;

-- Con todos los clientes escritos: marca los que ya no vienen y concilia lo editado (D-75, D-80).
create or replace function public.carga_conciliar_clientes(p_carga uuid)
returns jsonb
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare c public.cargas_pendientes; v_aus int; v_con jsonb;
begin
  perform public._exigir_admin();
  c := public._carga_mia(p_carga);
  if c.tipo <> 'clientes' then raise exception 'CRM: Esta carga no es de clientes'; end if;
  if exists (select 1 from public.cargas_staging where carga = p_carga) then raise exception 'CRM: Faltan clientes por guardar'; end if;
  -- Sin renglones escritos no se concilia: marcaría a todos como ausentes.
  if not exists (select 1 from public.cargas where tabla = 'clientes' and entorno = 'web:' || p_carga::text and renglones > 0) then
    raise exception 'CRM: La carga no tiene clientes guardados';
  end if;
  -- Nadie edita estos clientes mientras se concilia: otra edición del mismo campo parecería un tercer valor.
  perform 1 from public.clientes k where k.id_crm in (select x.id_crm from public.cambios_crm x
    where x.entidad = 'cliente' and x.estado in ('pendiente', 'enviado')) order by k.id_crm for update;
  v_aus := public._marcar_ausentes_crm(c.creado_en, c.fecha_lista);
  v_con := public.conciliar_cambios_crm(false);
  -- Zona por sucursal, por estado real (también clientes sin cuenta del ERP); las ventas de esas cuentas van por partes.
  with z as (
    update public.clientes k set zona = s.zona
    from public.clientes k2 left join public.sucursales s on s.sucursal = k2.sucursal
    where k2.id_crm = k.id_crm and k.zona is distinct from s.zona
    returning k.cuenta)
  insert into public.cargas_recalculo (tipo, clave) select distinct 'zona', cuenta from z where cuenta is not null
  on conflict do nothing;
  update public.cuentas k set zona = cl.zona
  from public.clientes cl where k.id_crm = cl.id_crm and cl.zona is not null and k.zona is distinct from cl.zona;
  update public.cuentas k set edn_id = zo.edn_id
  from public.zonas zo where k.zona = zo.zona and k.id_crm is not null and k.edn_id is null and zo.edn_id is not null;
  update public.cargas_pendientes set conciliada = true where id = p_carga;
  return v_con || jsonb_build_object('ausentes_marcados', v_aus,
    'por_recalcular', (select count(*) from public.cargas_recalculo));
end $$;

-- Recalcula zona (por cuenta) y potencial (por cliente) de lo que cambió, hasta ~4 s por llamada. Devuelve lo que falta.
create or replace function public.carga_recalcular_clientes(p_carga uuid)
returns int
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare r record; t0 timestamptz := clock_timestamp();
begin
  perform public._exigir_admin();
  perform public._carga_mia(p_carga);
  for r in select tipo, clave from public.cargas_recalculo order by tipo desc, clave loop  -- zona primero
    if r.tipo = 'zona' then perform public._recalcular_zona_cuenta(r.clave); else perform public._calcular_potencial(r.clave); end if;
    delete from public.cargas_recalculo where tipo = r.tipo and clave = r.clave;
    exit when clock_timestamp() - t0 > interval '4 seconds';
  end loop;
  return (select count(*) from public.cargas_recalculo);
end $$;

create or replace function public.carga_cerrar_clientes(p_carga uuid)
returns jsonb
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare c public.cargas_pendientes; v_exp int;
begin
  perform public._exigir_admin();
  c := public._carga_mia(p_carga);
  if c.tipo <> 'clientes' then raise exception 'CRM: Esta carga no es de clientes'; end if;
  if not c.conciliada or exists (select 1 from public.cargas_staging where carga = p_carga) or exists (select 1 from public.cargas_recalculo) then
    raise exception 'CRM: La carga no ha terminado';
  end if;
  delete from public.cargas_pendientes where id = p_carga;
  v_exp := public.actualizar_incorporacion();
  return jsonb_build_object('expedientes_revisados', v_exp,
    'renglones', (select renglones from public.cargas where tabla = 'clientes' and entorno = 'web:' || p_carga::text));
end $$;

-- carga_cerrar (0017, ventas y Credito Express): no cierra una carga de clientes.
create or replace function public.carga_cerrar(p_carga uuid)
returns jsonb
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare c public.cargas_pendientes; v_exp int;
begin
  perform public._exigir_admin();
  c := public._carga_mia(p_carga);
  if c.tipo = 'clientes' then raise exception 'CRM: Esta carga es de clientes'; end if;
  if exists (select 1 from public.cargas_staging where carga = p_carga) then
    raise exception 'CRM: Faltan meses por confirmar';
  end if;
  delete from public.cargas_pendientes where id = p_carga;
  v_exp := public.actualizar_incorporacion();
  return jsonb_build_object('expedientes_revisados', v_exp,
    'renglones', (select sum(renglones) from public.cargas where entorno = 'web:' || p_carga::text));
end $$;

do $$
declare f text;
begin
  foreach f in array array['public.carga_cerrar(uuid)', 'public.carga_iniciar(text, text, date)', 'public.carga_resumen_clientes(uuid)',
    'public.carga_confirmar_clientes(uuid, int)', 'public.carga_conciliar_clientes(uuid)',
    'public.carga_recalcular_clientes(uuid)', 'public.carga_cerrar_clientes(uuid)'] loop
    execute format('revoke execute on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $$;

-- ---------------------------------------------------------------- la marca en ficha y lista
-- Se agrega sobre la versión vigente de cada función (0027 ya las cambió); falla si no encuentra dónde.
do $$
declare
  r record; v_def text; v_nueva text;
begin
  for r in select * from (values
    ('public.buscar_clientes(text,text,text,text,text,int,boolean)',
     $a$'con_saldo_vencido', con_saldo_vencido$a$,
     $b$'con_saldo_vencido', con_saldo_vencido,
      'no_viene_crm', (select cl.no_viene_crm from public.clientes cl where cl.id_crm = enr.id_crm)$b$),
    ('public.ficha_cliente(text,uuid)',
     $a$'con_saldo_vencido', coalesce(c.con_saldo_vencido, false),$a$,
     $b$'con_saldo_vencido', coalesce(c.con_saldo_vencido, false), 'no_viene_crm', c.no_viene_crm,$b$)) t(fn, busca, pone)
  loop
    v_def := pg_get_functiondef(r.fn::regprocedure);
    continue when position('no_viene_crm' in v_def) > 0;
    v_nueva := replace(v_def, r.busca, r.pone);
    if v_nueva = v_def then raise exception 'CRM: no se encontró dónde agregar la marca en %', r.fn; end if;
    execute v_nueva;
  end loop;
end $$;
