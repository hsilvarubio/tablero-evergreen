-- 0010 · Negociaciones (C01-E7, D-08). Permisos por RLS en 0005; aquí el movimiento y la auditoría.

create or replace function public.negociacion_movimiento()
returns trigger
language plpgsql
set search_path = public, pg_temp
as $$
begin
  if tg_op = 'INSERT' then
    new.creado_por := auth.uid();
    new.creado_en := now();
    new.ultimo_movimiento := now();
    return new;
  end if;
  -- No se cambia quién la creó ni cuándo.
  new.creado_por := old.creado_por;
  new.creado_en := old.creado_en;
  if new.estatus is distinct from old.estatus or new.notas is distinct from old.notas
     or new.volumen_llantas is distinct from old.volumen_llantas or new.guia is distinct from old.guia
     or new.contacto is distinct from old.contacto or new.responsable_id is distinct from old.responsable_id then
    new.ultimo_movimiento := now();
  else
    new.ultimo_movimiento := old.ultimo_movimiento;
  end if;
  return new;
end $$;
revoke execute on function public.negociacion_movimiento() from public, anon, authenticated;

drop trigger if exists negociaciones_movimiento on public.negociaciones;
create trigger negociaciones_movimiento before insert or update on public.negociaciones
  for each row execute function public.negociacion_movimiento();

-- El responsable debe ser puente o negociacion (E7 §2).
create or replace function public.validar_responsable_negociacion()
returns trigger
language plpgsql security definer
set search_path = public, pg_temp
as $$
begin
  if new.responsable_id is not null and not exists (
      select 1 from public.perfiles p where p.id = new.responsable_id and p.rol in ('puente', 'negociacion') and p.activo) then
    raise exception 'CRM: El responsable debe ser Héctor Real o un responsable de negociación';
  end if;
  return new;
end $$;
revoke execute on function public.validar_responsable_negociacion() from public, anon, authenticated;

drop trigger if exists negociaciones_responsable on public.negociaciones;
create trigger negociaciones_responsable before insert or update of responsable_id on public.negociaciones
  for each row execute function public.validar_responsable_negociacion();
