-- C04-E4 · "Hoy" en la zona horaria del negocio (D-85). Idempotente. Pegar en el SQL Editor como UTF-8.
-- El servidor está en UTC: después de las 18:00 del centro de México current_date ya es el día siguiente.
-- Va después de todas las anteriores: si se vuelve a pegar una de 0006 a 0026, hay que volver a correr esta.
-- No toca datos: cambia funciones en el lugar (mismo método que 0020) y un valor por omisión.

do $$
begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

insert into public.configuracion (clave, valor, descripcion) values
  ('zona_horaria', 'America/Mexico_City', 'Zona horaria del negocio: define qué día es "hoy" en agenda, vencidos, alertas e interacciones (D-85)')
on conflict (clave) do nothing;

-- Una zona mal escrita detendría la agenda y el tablero: se rechaza al guardarla.
create or replace function public._validar_zona_horaria()
returns trigger
language plpgsql
set search_path = public, pg_temp
as $$
begin
  if new.clave = 'zona_horaria' then
    if not exists (select 1 from pg_catalog.pg_timezone_names z where z.name = new.valor) then
      raise exception 'CRM: "%" no es una zona horaria válida (ejemplo: America/Mexico_City)', new.valor;
    end if;
  end if;
  return new;
end $$;
revoke execute on function public._validar_zona_horaria() from public, anon, authenticated;
drop trigger if exists configuracion_zona_horaria on public.configuracion;
create trigger configuracion_zona_horaria before insert or update on public.configuracion
for each row execute function public._validar_zona_horaria();

-- Día del negocio al que pertenece un instante (para fechas guardadas con hora: entrada a la etapa, entrega…).
create or replace function public.fecha_negocio(p_momento timestamptz)
returns date
language sql stable security definer
set search_path = public, pg_temp
as $$
  select (p_momento at time zone coalesce((select c.valor from public.configuracion c where c.clave = 'zona_horaria'),
                                          'America/Mexico_City'))::date
$$;
revoke execute on function public.fecha_negocio(timestamptz) from public, anon;
grant execute on function public.fecha_negocio(timestamptz) to authenticated, service_role;

-- Hoy para el negocio. Toda función nueva usa esta y nunca current_date.
create or replace function public.hoy_negocio()
returns date
language sql stable security definer
set search_path = public, pg_temp
as $$ select public.fecha_negocio(now()) $$;
revoke execute on function public.hoy_negocio() from public, anon;
grant execute on function public.hoy_negocio() to authenticated, service_role;

alter table public.interacciones alter column fecha set default public.hoy_negocio();

-- Cambia current_date por hoy_negocio() en todas las funciones vigentes, y las fechas con hora que se comparan contra
-- hoy pasan por fecha_negocio() (si no, algo hecho a las 20:00 quedaría con fecha de mañana y días negativos).
-- El (select …) hace que se calcule una sola vez por consulta. create or replace conserva dueño y permisos.
do $$
declare
  f record; v_def text; v_nuevo text; n int := 0;
  c_col constant text := '(?:[a-z]+\.)?(?:creado_en|fecha_etapa|prop_estatus_en|ca_entregado_en|ultimo_movimiento|ult_ev)';
begin
  for f in select p.oid, p.proname from pg_proc p
           where p.pronamespace = 'public'::regnamespace and p.prokind = 'f'
             and p.proname not in ('hoy_negocio', 'fecha_negocio') order by p.proname
  loop
    v_def := pg_get_functiondef(f.oid);
    v_nuevo := regexp_replace(v_def, '((?:coalesce|greatest)\(' || c_col || ', ' || c_col || '\)|\m' || c_col || ')::date', 'public.fecha_negocio(\1)', 'g');
    if f.proname = '_credito_express_pendiente' then  -- entregas y bitácora de crédito: fecha con hora
      v_nuevo := regexp_replace(v_nuevo, '\m([xb]\.fecha)::date', 'public.fecha_negocio(\1)', 'g');
    end if;
    if f.proname = 'cambios_por_impactar' then  -- filtro desde/hasta de Admin: días del negocio
      v_nuevo := replace(replace(v_nuevo, 'y.creado_en >= v_desde', 'public.fecha_negocio(y.creado_en) >= v_desde'),
                         'y.creado_en < v_hasta + 1', 'public.fecha_negocio(y.creado_en) <= v_hasta');
    end if;
    v_nuevo := regexp_replace(v_nuevo, '\mcurrent_date\M', '(select public.hoy_negocio())', 'gi');
    if v_nuevo <> v_def then
      execute v_nuevo;
      n := n + 1;
      raise notice 'hoy_negocio: %', f.proname;
    end if;
  end loop;
  raise notice 'Funciones cambiadas: %', n;
  select string_agg(p.proname, ', ' order by p.proname) into v_def from pg_proc p
  where p.pronamespace = 'public'::regnamespace and p.prokind = 'f'
    and (p.prosrc ~* '\mcurrent_date\M|now\(\)::date'
         or p.prosrc ~ '\m(creado_en|fecha_etapa|prop_estatus_en|ca_entregado_en|ultimo_movimiento|ult_ev)\)?::date'
         or (p.proname = '_credito_express_pendiente' and p.prosrc ~ '\m[xb]\.fecha::date'));
  if v_def is not null then raise exception 'Quedan funciones con la fecha del servidor: %', v_def; end if;
end $$;
