-- 0001 · Limpieza de las tablas del tablero Evergreen (D-10).
-- El Orquestador ya respaldó las tablas de producción en CSV antes de correr esto.
-- Protección: si el esquema del CRM ya existe (tabla subsegmentos con abre_expediente),
-- NO se borra nada, para que volver a pegar este archivo nunca destruya datos del CRM.
do $$
declare
  r record;
begin
  if exists (
    select 1 from information_schema.columns
    where table_schema = 'public' and table_name = 'subsegmentos' and column_name = 'abre_expediente'
  ) or to_regclass('public.perfiles') is not null or to_regclass('public.cuentas') is not null then
    raise notice 'Esquema del CRM ya presente: limpieza de Evergreen omitida';
    return;
  end if;

  drop table if exists public.config cascade;
  drop table if exists public.evergreen cascade;
  drop table if exists public.expedientes cascade;
  drop table if exists public.negociaciones cascade;
  drop table if exists public.ventas cascade;
  drop table if exists public.visitas cascade;

  for r in
    select p.oid::regprocedure as firma
    from pg_proc p join pg_namespace n on n.oid = p.pronamespace
    where n.nspname = 'public' and p.proname like 'ev\_%'
  loop
    execute format('drop function if exists %s cascade', r.firma);
  end loop;
end $$;
