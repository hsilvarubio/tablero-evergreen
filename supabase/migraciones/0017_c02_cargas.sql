-- 0017 · C02-E6: cargas de datos desde la pantalla de Admin (T-22). El navegador lee el Excel (vendor/xlsx) y
-- limpia con las mismas reglas del script; aquí solo se escribe, en lotes, y todo exige rol admin.
-- La API corta cada llamada de authenticated a los 8 s, así que la confirmación va por pasos cortos:
-- un mes por llamada (borra e inserta en la misma transacción) y un cierre. Idempotente.

create table if not exists public.cargas_pendientes (
  id          uuid primary key default gen_random_uuid(),
  tipo        text not null check (tipo in ('ventas', 'credito_express')),
  archivo     text not null,
  fecha_lista date,
  usuario_id  uuid not null references public.perfiles (id) on delete cascade,
  creado_en   timestamptz not null default now()
);
create table if not exists public.cargas_staging (
  id     bigint generated always as identity primary key,
  carga  uuid not null references public.cargas_pendientes (id) on delete cascade,
  anio   int,
  mes    int,
  fila   jsonb not null
);
alter table public.cargas_staging add column if not exists anio int;
alter table public.cargas_staging add column if not exists mes int;
drop index if exists public.cargas_staging_carga_idx;
create index if not exists cargas_staging_carga_mes_idx on public.cargas_staging (carga, anio, mes);
-- Sin políticas: solo las funciones de abajo (SECURITY DEFINER, admin) las tocan.
alter table public.cargas_pendientes enable row level security;
alter table public.cargas_staging enable row level security;
revoke all on public.cargas_pendientes, public.cargas_staging from anon, authenticated;
grant all on public.cargas_pendientes, public.cargas_staging to service_role;

create or replace function public._exigir_admin()
returns void
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
begin
  if public.rol_actual() is distinct from 'admin' then
    raise exception 'CRM: Solo el administrador carga datos';
  end if;
end $$;
revoke execute on function public._exigir_admin() from public, anon, authenticated;

create or replace function public._carga_mia(p_carga uuid)
returns public.cargas_pendientes
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare c public.cargas_pendientes;
begin
  select * into c from public.cargas_pendientes where id = p_carga and usuario_id = auth.uid();
  if c.id is null then raise exception 'CRM: La carga no existe o ya se cerró'; end if;
  return c;
end $$;
revoke execute on function public._carga_mia(uuid) from public, anon, authenticated;

create or replace function public.carga_iniciar(p_tipo text, p_archivo text, p_fecha_lista date default null)
returns uuid
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare v_id uuid;
begin
  perform public._exigir_admin();
  if p_tipo not in ('ventas', 'credito_express') then raise exception 'CRM: Tipo de carga no válido'; end if;
  if p_tipo = 'credito_express' and p_fecha_lista is null then
    raise exception 'CRM: No encuentro la fecha de la lista en el nombre del archivo (se espera _DDMMAAAA)';
  end if;
  -- Cargas abandonadas de más de un día.
  delete from public.cargas_pendientes where creado_en < now() - interval '1 day';
  insert into public.cargas_pendientes (tipo, archivo, fecha_lista, usuario_id)
  values (p_tipo, left(coalesce(p_archivo, ''), 200), p_fecha_lista, auth.uid()) returning id into v_id;
  return v_id;
end $$;

create or replace function public.carga_lote(p_carga uuid, p_filas jsonb)
returns int
language plpgsql security definer
set search_path = public, pg_temp
as $$
begin
  perform public._exigir_admin();
  perform public._carga_mia(p_carga);
  if jsonb_typeof(p_filas) <> 'array' then raise exception 'CRM: Lote no válido'; end if;
  if jsonb_array_length(p_filas) > 1000 then raise exception 'CRM: Máximo 1,000 renglones por lote'; end if;
  insert into public.cargas_staging (carga, anio, mes, fila)
  select p_carga, (x->>'anio')::int, (x->>'mes')::int, x from jsonb_array_elements(p_filas) x;
  return jsonb_array_length(p_filas);
end $$;

-- Resumen antes de confirmar: meses, renglones, piezas de Llanta Camión (total y Pilar 1) y clientes sin ficha.
create or replace function public.carga_resumen(p_carga uuid)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare c public.cargas_pendientes;
begin
  perform public._exigir_admin();
  c := public._carga_mia(p_carga);
  if c.tipo = 'ventas' then
    return jsonb_build_object('tipo', c.tipo, 'archivo', c.archivo,
      'renglones', (select count(*) from public.cargas_staging where carga = p_carga),
      'meses', (select coalesce(jsonb_agg(jsonb_build_object('anio', t.anio, 'mes', t.mes, 'renglones', t.renglones, 'al', t.al,
                   'piezas_lc', t.piezas_lc, 'piezas_pilar', t.piezas_pilar,
                   'ya_cargado', exists (select 1 from public.ventas v where v.anio = t.anio and v.mes = t.mes))
                 order by t.anio, t.mes), '[]') from (
          select x.anio, x.mes, count(*) as renglones, max(x.fecha) as al,
                 coalesce(sum(x.unidades) filter (where x.lc), 0) as piezas_lc,
                 coalesce(sum(x.unidades) filter (where x.lc and x.segmento = 'TYCMORS' and x.meta), 0) as piezas_pilar
          from (select s.anio, s.mes, s.fila->>'fecha' as fecha,
                       (s.fila->>'unidades')::numeric as unidades, s.fila->>'linea_negocio' = 'LlantaCamion' as lc,
                       s.fila->>'segmento' as segmento,
                       coalesce((select ss.cuenta_meta from public.subsegmentos ss where ss.subsegmento = s.fila->>'subsegmento'), false) as meta
                from public.cargas_staging s where s.carga = p_carga) x
          group by x.anio, x.mes) t),
      'clientes', (select count(distinct s.fila->>'idcliente') from public.cargas_staging s where s.carga = p_carga),
      'clientes_sin_ficha', (select count(distinct s.fila->>'idcliente') from public.cargas_staging s where s.carga = p_carga
                               and not exists (select 1 from public.clientes c2 where c2.cuenta = s.fila->>'idcliente')));
  end if;
  return jsonb_build_object('tipo', c.tipo, 'archivo', c.archivo, 'fecha_lista', c.fecha_lista,
    'renglones', (select count(*) from public.cargas_staging where carga = p_carga),
    'clientes_sin_ficha', (select count(*) from public.cargas_staging s where s.carga = p_carga
                             and not exists (select 1 from public.clientes c2 where c2.cuenta = s.fila->>'idcliente')));
end $$;

-- Reemplaza un mes de ventas con lo del staging (atómico por mes). La zona se toma del cliente al insertar.
create or replace function public.carga_confirmar_mes(p_carga uuid, p_anio int, p_mes int)
returns int
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  c   public.cargas_pendientes;
  v_carga_id bigint;
  n   int;
begin
  perform public._exigir_admin();
  c := public._carga_mia(p_carga);
  if c.tipo <> 'ventas' then raise exception 'CRM: Esta carga no es de ventas'; end if;
  select id into v_carga_id from public.cargas where tabla = 'ventas' and archivo = c.archivo and entorno = 'web:' || p_carga::text;
  if v_carga_id is null then
    insert into public.cargas (tabla, archivo, renglones, usuario, entorno)
    values ('ventas', c.archivo, 0, (select correo from public.perfiles where id = auth.uid()), 'web:' || p_carga::text)
    returning id into v_carga_id;
  end if;
  -- Solo meses que vienen en el archivo: sin esto la función serviría para borrar cualquier mes.
  if not exists (select 1 from public.cargas_staging s where s.carga = p_carga and s.anio = p_anio and s.mes = p_mes) then
    raise exception 'CRM: Ese mes no viene en la carga';
  end if;
  delete from public.ventas where anio = p_anio and mes = p_mes;
  insert into public.ventas (fecha, anio, mes, idcliente, cliente, segmento, subsegmento, agrupador, linea_negocio, familia,
                             producto, sucursal, ejecutivo, venta, utilidad_bruta, unidades, zona, carga_id)
  select (f->>'fecha')::date, p_anio, p_mes, f->>'idcliente', f->>'cliente', f->>'segmento', f->>'subsegmento', f->>'agrupador',
         f->>'linea_negocio', f->>'familia', f->>'producto', f->>'sucursal', f->>'ejecutivo',
         (f->>'venta')::numeric, (f->>'utilidad_bruta')::numeric, (f->>'unidades')::numeric,
         (select min(cl.zona) from public.clientes cl where cl.cuenta = f->>'idcliente'), v_carga_id
  from (select s.fila as f from public.cargas_staging s
        where s.carga = p_carga and s.anio = p_anio and s.mes = p_mes) t;
  get diagnostics n = row_count;
  update public.cargas set renglones = renglones + n where id = v_carga_id;
  delete from public.cargas_staging s where s.carga = p_carga and s.anio = p_anio and s.mes = p_mes;
  return n;
end $$;

-- Crédito Express: reemplazo completo en una llamada (la lista es corta).
create or replace function public.carga_confirmar_credito(p_carga uuid)
returns int
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare c public.cargas_pendientes; n int;
begin
  perform public._exigir_admin();
  c := public._carga_mia(p_carga);
  if c.tipo <> 'credito_express' then raise exception 'CRM: Esta carga no es de Crédito Express'; end if;
  delete from public.credito_express where idcliente is not null;
  insert into public.credito_express (idcliente, cliente, tipo, plazo, limite, saldo, vencido, fecha_lista, archivo)
  select distinct on (f->>'idcliente') f->>'idcliente', f->>'cliente', f->>'tipo', f->>'plazo',
         (f->>'limite')::numeric, (f->>'saldo')::numeric, (f->>'vencido')::numeric, c.fecha_lista, c.archivo
  from (select s.fila as f from public.cargas_staging s where s.carga = p_carga) t
  where f->>'idcliente' ~ '^\d+$';
  get diagnostics n = row_count;
  insert into public.cargas (tabla, archivo, renglones, usuario, entorno)
  values ('credito_express', c.archivo, n, (select correo from public.perfiles where id = auth.uid()), 'web:' || p_carga::text);
  delete from public.cargas_pendientes where id = p_carga;
  return n;
end $$;

-- Cierre de ventas: borra el staging y actualiza la incorporación. El potencial se recalcula en otra llamada
-- (recalcular_potencial, admin) por el límite de 8 s. Devuelve los controles por fuente de los meses cargados.
create or replace function public.carga_cerrar(p_carga uuid)
returns jsonb
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare c public.cargas_pendientes; v_exp int;
begin
  perform public._exigir_admin();
  c := public._carga_mia(p_carga);
  if exists (select 1 from public.cargas_staging where carga = p_carga) then
    raise exception 'CRM: Faltan meses por confirmar';
  end if;
  delete from public.cargas_pendientes where id = p_carga;
  v_exp := public.actualizar_incorporacion();
  return jsonb_build_object('expedientes_revisados', v_exp,
    'renglones', (select sum(renglones) from public.cargas where entorno = 'web:' || p_carga::text));
end $$;

create or replace function public.carga_cancelar(p_carga uuid)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
begin
  perform public._exigir_admin();
  delete from public.cargas_pendientes where id = p_carga and usuario_id = auth.uid();
end $$;

do $$
declare f text;
begin
  foreach f in array array['public.carga_iniciar(text, text, date)', 'public.carga_lote(uuid, jsonb)',
    'public.carga_resumen(uuid)', 'public.carga_confirmar_mes(uuid, int, int)', 'public.carga_confirmar_credito(uuid)',
    'public.carga_cerrar(uuid)', 'public.carga_cancelar(uuid)'] loop
    execute format('revoke execute on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $$;
