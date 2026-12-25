-- 0029 · C04-E5: un EDN inactivo se nombra como "EDN inactivo" (D-81). Idempotente. Va después de 0026 a 0028.
-- Si se vuelve a pegar 0023, hay que volver a correr esta.
-- Es inactiva la Abreviacion que está en configuracion.abreviaciones_inactivas o ligada a un EDN dado de baja.
-- Solo cambia textos: el crédito lo sigue dando la liga Abreviacion → EDN activo.

do $$ begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

create or replace function public.abreviaciones_inactivas()
returns text[]
language sql stable security definer
set search_path = public, pg_temp
as $$
  select coalesce(array_agg(distinct x.a order by x.a), '{}') from (
    select upper(trim(u)) as a from public.configuracion c, unnest(string_to_array(c.valor, ',')) u
    where c.clave = 'abreviaciones_inactivas' and trim(u) <> ''
    union all
    select e.abreviacion from public.edn_abreviacion e join public.perfiles p on p.id = e.perfil_id where not p.activo) x
  where (public.es_servicio() or public.rol_actual() is not null)
    and public.edn_de_abreviacion(x.a) is null  -- si ya se volvió a ligar a un EDN activo, deja de ser inactiva
$$;
revoke execute on function public.abreviaciones_inactivas() from public, anon;
grant execute on function public.abreviaciones_inactivas() to authenticated, service_role;

-- El motivo de la lista "cuáles son y por qué": sobre la versión vigente.
do $$
declare
  v_def text := pg_get_functiondef('public._cuentas_nuevas_mes(int,int)'::regprocedure);
  c_busca constant text := $a$when c.edn is null then 'Sin EDN asignado (Abreviacion '$a$;
begin
  if to_regprocedure('public._cuentas_nuevas_mes_vivo(int,int)') is not null then return; end if;  -- desde 0031 el motivo vive ahí
  if position('abreviaciones_inactivas' in v_def) = 0 then
    if position(c_busca in v_def) = 0 then raise exception 'CRM: no se encontró el motivo en _cuentas_nuevas_mes'; end if;
    execute replace(v_def, c_busca,
      $b$when c.edn is null and c.abrev = any ((select public.abreviaciones_inactivas())::text[]) then 'EDN inactivo (Abreviacion ' || c.abrev || ')'
              $b$ || c_busca);
  end if;
end $$;
