-- 0005 · Seguridad: funciones de rol, RLS y políticas por rol (docs/modelo-datos.md §1, D-25).
-- Ninguna política permite anon. Margen y saldos no se otorgan a authenticated (privilegios por
-- columna); los roles con margen los reciben solo por funciones SECURITY DEFINER (decisión T-02).

-- ---------------------------------------------------------------- funciones auxiliares
create or replace function public.rol_actual()
returns public.rol_usuario
language sql stable security definer
set search_path = public, pg_temp
as $$
  select p.rol from public.perfiles p where p.id = auth.uid() and p.activo
$$;

create or replace function public.zona_actual()
returns text
language sql stable security definer
set search_path = public, pg_temp
as $$
  select p.zona from public.perfiles p where p.id = auth.uid() and p.activo
$$;

-- Normaliza nombres de ciudad/empresa para comparar (sin acentos, minúsculas, sin "cd."/"ciudad").
create or replace function public.normalizar(t text)
returns text
language sql immutable
set search_path = public, pg_temp
as $$
  select nullif(trim(regexp_replace(regexp_replace(
           translate(lower(coalesce(t, '')), 'áéíóúüñàèìòù', 'aeiouunaeiou'),
           '^(cd\.?|ciudad)\s+', ''), '\s+', ' ', 'g')), '')
$$;

create or replace function public.marcar_password_cambiada()
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
begin
  if auth.uid() is null then
    raise exception 'CRM: sesión no válida';
  end if;
  update public.perfiles set debe_cambiar_password = false where id = auth.uid();
end $$;

revoke execute on function public.rol_actual() from public, anon;
revoke execute on function public.zona_actual() from public, anon;
revoke execute on function public.marcar_password_cambiada() from public, anon;
revoke execute on function public.normalizar(text) from public, anon;
grant execute on function public.rol_actual() to authenticated;
grant execute on function public.zona_actual() to authenticated;
grant execute on function public.marcar_password_cambiada() to authenticated;
grant execute on function public.normalizar(text) to authenticated;

-- ---------------------------------------------------------------- privilegios base
-- Grants explícitos: los proyectos nuevos de Supabase ya no dan privilegios por omisión a las tablas
-- de public (Data API opt-in). Se otorga la base y abajo se recorta; la RLS decide los renglones.
-- Candado: ninguna tabla de public puede quedar sin RLS antes de otorgar (p. ej. restos de un esquema anterior).
do $$
declare v text;
begin
  select string_agg(c.relname, ', ') into v
  from pg_class c
  where c.relnamespace = 'public'::regnamespace and c.relkind in ('r', 'p')
    and not c.relrowsecurity and c.relname <> '_migraciones';
  if v is not null then
    raise exception 'Tablas de public sin RLS: %. Habilita RLS o bórralas antes de continuar.', v;
  end if;
end $$;
grant usage on schema public to authenticated, service_role;
grant select, insert, update, delete on all tables in schema public to authenticated, service_role;
grant usage, select on all sequences in schema public to authenticated, service_role;
do $$ begin  -- bitácora interna de migraciones (solo existe en dev)
  if to_regclass('public._migraciones') is not null then
    revoke all on public._migraciones from authenticated, service_role;
  end if;
end $$;
-- anon no recibe nada; authenticated no puede truncar ni escribir tablas de carga.
revoke all on all tables in schema public from anon;
revoke all on all sequences in schema public from anon;
alter default privileges in schema public revoke all on tables from anon;
alter default privileges in schema public revoke all on sequences from anon;
alter default privileges in schema public revoke execute on functions from anon, public;

revoke truncate, references, trigger on all tables in schema public from authenticated;
revoke insert, update, delete on public.clientes, public.contactos_crm, public.ventas,
  public.ventas_hist_mensual, public.prospectos, public.cargas from authenticated;
-- Tablas que solo se escriben por funciones RPC (validan rol y dejan evento).
revoke insert, update, delete on public.cuentas, public.interacciones, public.expedientes,
  public.expediente_eventos from authenticated;

-- Columnas sensibles (D-25): se otorga solo lo no sensible.
revoke select on public.clientes from authenticated;
grant select (id_crm, cuenta, cliente, rfc, agrupador, segmento, subsegmento, sucursal, asesor, abreviacion,
  status, direccion, colonia, cp, poblacion, parque_vehicular, camiones, potencial_mensual, venta_ult_mes,
  venta_u365, con_saldo_vencido, zona) on public.clientes to authenticated;

revoke select on public.ventas from authenticated;
grant select (id, fecha, anio, mes, idcliente, cliente, segmento, subsegmento, agrupador, linea_negocio,
  familia, producto, sucursal, ejecutivo, venta, unidades, zona) on public.ventas to authenticated;

revoke select on public.ventas_hist_mensual from authenticated;
grant select (id, idcliente, cliente, agrupador, subsegmento, linea_negocio, sucursal, ejecutivo, anio, mes,
  venta, piezas, ciudad, en_proyecto, zona) on public.ventas_hist_mensual to authenticated;

-- ---------------------------------------------------------------- políticas
-- Patrón: (select public.rol_actual()) se evalúa una sola vez por consulta.

-- perfiles: cada usuario activo ve el directorio; solo admin escribe.
drop policy if exists perfiles_leer on public.perfiles;
create policy perfiles_leer on public.perfiles for select to authenticated
  using (id = auth.uid() or (select public.rol_actual()) is not null);
drop policy if exists perfiles_admin on public.perfiles;
create policy perfiles_admin on public.perfiles for all to authenticated
  using ((select public.rol_actual()) = 'admin') with check ((select public.rol_actual()) = 'admin');

-- Catálogos: lectura para usuarios activos, escritura solo admin.
do $$
declare t text;
begin
  foreach t in array array['zonas', 'sucursales', 'subsegmentos', 'productos', 'metas'] loop
    execute format('drop policy if exists %1$s_leer on public.%1$s', t);
    execute format('create policy %1$s_leer on public.%1$s for select to authenticated
                    using ((select public.rol_actual()) is not null)', t);
    execute format('drop policy if exists %1$s_admin on public.%1$s', t);
    execute format('create policy %1$s_admin on public.%1$s for all to authenticated
                    using ((select public.rol_actual()) = ''admin'') with check ((select public.rol_actual()) = ''admin'')', t);
  end loop;
end $$;

-- cargas: solo admin la consulta.
drop policy if exists cargas_leer on public.cargas;
create policy cargas_leer on public.cargas for select to authenticated
  using ((select public.rol_actual()) = 'admin');

-- clientes / ventas / histórico / prospectos: todos los roles activos; el EDN solo su zona.
drop policy if exists clientes_leer on public.clientes;
create policy clientes_leer on public.clientes for select to authenticated
  using ((select public.rol_actual()) <> 'edn' or zona = (select public.zona_actual()));

drop policy if exists ventas_leer on public.ventas;
create policy ventas_leer on public.ventas for select to authenticated
  using ((select public.rol_actual()) <> 'edn' or zona = (select public.zona_actual()));

drop policy if exists vhm_leer on public.ventas_hist_mensual;
create policy vhm_leer on public.ventas_hist_mensual for select to authenticated
  using ((select public.rol_actual()) <> 'edn' or zona = (select public.zona_actual()));

drop policy if exists contactos_leer on public.contactos_crm;
create policy contactos_leer on public.contactos_crm for select to authenticated
  using ((select public.rol_actual()) <> 'edn'
         or exists (select 1 from public.clientes c
                    where c.cuenta = contactos_crm.cuenta and c.zona = (select public.zona_actual())));

drop policy if exists prospectos_leer on public.prospectos;
create policy prospectos_leer on public.prospectos for select to authenticated
  using ((select public.rol_actual()) <> 'edn'
         or zona = (select public.zona_actual()) or (creado_por = auth.uid() and zona is null));  -- D-33

-- cuentas: el EDN ve las de su zona y las suyas (T-05). Las que él creó solo mientras no tengan zona:
-- registrar una interacción con una empresa de otra zona no le da acceso a ella (D-33).
drop policy if exists cuentas_leer on public.cuentas;
create policy cuentas_leer on public.cuentas for select to authenticated
  using ((select public.rol_actual()) <> 'edn'
         or zona = (select public.zona_actual()) or edn_id = auth.uid()
         or (creado_por = auth.uid() and zona is null));

-- interacciones: el EDN ve las suyas y las de cuentas que puede ver.
drop policy if exists interacciones_leer on public.interacciones;
create policy interacciones_leer on public.interacciones for select to authenticated
  using ((select public.rol_actual()) <> 'edn'
         or usuario_id = auth.uid()
         or exists (select 1 from public.cuentas c where c.id = interacciones.cuenta_id));

-- expedientes: roles con margen todo; coord_ca lo que está en Conexión CA o incorporado;
-- EDN los de sus cuentas; negociacion no los ve (modelo §1).
drop policy if exists expedientes_leer on public.expedientes;
create policy expedientes_leer on public.expedientes for select to authenticated
  using (
    (select public.rol_actual()) in ('admin', 'direccion', 'comercial', 'puente')
    or ((select public.rol_actual()) = 'coord_ca' and etapa in ('conexion_ca', 'incorporado'))
    or ((select public.rol_actual()) = 'edn'
        and (edn_id = auth.uid() or exists (select 1 from public.cuentas c where c.id = expedientes.cuenta_id)))
  );

drop policy if exists eventos_leer on public.expediente_eventos;
create policy eventos_leer on public.expediente_eventos for select to authenticated
  using (exists (select 1 from public.expedientes e where e.id = expediente_eventos.expediente_id));

-- bitácora de crédito (D-07): informativa; escriben puente y admin.
drop policy if exists credito_leer on public.credito_bitacora;
create policy credito_leer on public.credito_bitacora for select to authenticated
  using (exists (select 1 from public.expedientes e where e.id = credito_bitacora.expediente_id));
drop policy if exists credito_insertar on public.credito_bitacora;
create policy credito_insertar on public.credito_bitacora for insert to authenticated
  with check ((select public.rol_actual()) in ('puente', 'admin')
              and usuario_id = auth.uid()
              and exists (select 1 from public.expedientes e where e.id = credito_bitacora.expediente_id));
revoke update, delete on public.credito_bitacora from authenticated;

-- negociaciones (E7): puente, comercial y admin editan todo; negociacion solo las suyas; direccion lee.
drop policy if exists negociaciones_leer on public.negociaciones;
create policy negociaciones_leer on public.negociaciones for select to authenticated
  using ((select public.rol_actual()) in ('admin', 'direccion', 'comercial', 'puente', 'negociacion'));
drop policy if exists negociaciones_insertar on public.negociaciones;
create policy negociaciones_insertar on public.negociaciones for insert to authenticated
  with check (
    creado_por = auth.uid() and (
      (select public.rol_actual()) in ('admin', 'comercial', 'puente')
      or ((select public.rol_actual()) = 'negociacion' and responsable_id = auth.uid())));
drop policy if exists negociaciones_editar on public.negociaciones;
create policy negociaciones_editar on public.negociaciones for update to authenticated
  using ((select public.rol_actual()) in ('admin', 'comercial', 'puente')
         or ((select public.rol_actual()) = 'negociacion' and responsable_id = auth.uid()))
  with check ((select public.rol_actual()) in ('admin', 'comercial', 'puente')
              or ((select public.rol_actual()) = 'negociacion' and responsable_id = auth.uid()));
revoke delete on public.negociaciones from authenticated;  -- sin eliminar: se marca Perdida

-- solicitudes de corrección (D-19): cualquiera crea las suyas; admin las atiende.
drop policy if exists solicitudes_leer on public.solicitudes_correccion;
create policy solicitudes_leer on public.solicitudes_correccion for select to authenticated
  using ((select public.rol_actual()) = 'admin' or solicitante_id = auth.uid());
drop policy if exists solicitudes_crear on public.solicitudes_correccion;
create policy solicitudes_crear on public.solicitudes_correccion for insert to authenticated
  with check ((select public.rol_actual()) is not null and solicitante_id = auth.uid()
              and estado = 'pendiente' and atendido_por is null and atendido_en is null);
drop policy if exists solicitudes_atender on public.solicitudes_correccion;
create policy solicitudes_atender on public.solicitudes_correccion for update to authenticated
  using ((select public.rol_actual()) = 'admin') with check ((select public.rol_actual()) = 'admin');
revoke delete on public.solicitudes_correccion from authenticated;

-- ---------------------------------------------------------------- vistas sin columnas sensibles
create or replace view public.v_clientes_basico with (security_invoker = true) as
  select id_crm, cuenta, cliente, rfc, agrupador, segmento, subsegmento, sucursal, status, poblacion,
         parque_vehicular, camiones, venta_ult_mes, con_saldo_vencido, zona
  from public.clientes;

create or replace view public.v_ventas_sin_margen with (security_invoker = true) as
  select fecha, anio, mes, idcliente, cliente, segmento, subsegmento, linea_negocio, familia, producto,
         sucursal, venta, unidades, zona
  from public.ventas;

revoke all on public.v_clientes_basico, public.v_ventas_sin_margen from anon;
grant select on public.v_clientes_basico, public.v_ventas_sin_margen to authenticated;
