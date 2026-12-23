-- C03-E3 · Ver cuáles son y por qué (D-69) y clientes sin EDN asignado (D-67). Idempotente. Pegar como UTF-8.
-- Solo lectura: no cambia datos. Un mes por llamada (_cuentas_nuevas_mes); no recorre ventas completo.

do $$
begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

-- ---------------------------------------------------------------- lista de cuentas nuevas/recuperables de un mes
-- p: {anio, mes, fuente?: 'F2'|'F3', edn?: uuid, lista?: 'cuentan'|'no_cuentan'|'todas', credito?: true}
-- credito = solo las que le cuentan al EDN (el número de Desempeño por EDN); sin él, todas las asignadas a ese EDN.
-- Dirección, Comercial, Puente y Admin ven todo. El EDN solo lo suyo (asignado a él por Abreviacion); pedir la
-- lista de otro EDN es error. Sin margen, utilidad ni saldos (D-25): solo piezas.
create or replace function public.cuentas_nuevas_detalle(p jsonb default '{}'::jsonb)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_rol   public.rol_usuario := public.rol_actual();
  v_al    date := (select max(fecha) from public.ventas);
  v_anio  int := coalesce(nullif(p->>'anio', '')::int, extract(year from v_al)::int);
  v_mes   int := coalesce(nullif(p->>'mes', '')::int, extract(month from v_al)::int);
  v_fte   text := nullif(p->>'fuente', '');
  v_edn   uuid := nullif(p->>'edn', '')::uuid;
  v_lista text := coalesce(nullif(p->>'lista', ''), 'todas');
  v_cred  boolean := coalesce(nullif(p->>'credito', '')::boolean, false);
begin
  if v_rol is null then raise exception 'CRM: sesión no válida'; end if;
  if v_rol = 'edn' then
    if v_edn is not null and v_edn <> auth.uid() then raise exception 'CRM: solo puedes ver tus propias cuentas'; end if;
    v_edn := auth.uid();
  elsif v_rol not in ('admin', 'direccion', 'comercial', 'puente') then
    raise exception 'CRM: no tienes acceso a esta lista';
  end if;
  if v_fte is not null and v_fte not in ('F2', 'F3') then raise exception 'CRM: fuente no válida'; end if;
  if v_lista not in ('cuentan', 'no_cuentan', 'todas') then raise exception 'CRM: lista no válida'; end if;
  return jsonb_build_object(
    'anio', v_anio, 'mes', v_mes, 'fuente', v_fte, 'lista', v_lista, 'credito', v_cred,
    'edn', case when v_edn is not null then (select pf.nombre from public.perfiles pf where pf.id = v_edn) end,
    'filas', (select coalesce(jsonb_agg(jsonb_build_object(
        'id_crm', n.id_crm, 'cuenta', n.idcliente, 'cliente', coalesce(n.cliente, '(sin ficha en el CRM)'),
        'tipo', n.tipo, 'fuente', n.fuente, 'subsegmento', n.subsegmento, 'sucursal', n.sucursal, 'zona', n.zona,
        'abreviacion', n.abreviacion,
        'edn_asignado', (select pf.nombre from public.perfiles pf where pf.id = public.edn_de_abreviacion(n.abreviacion)),
        'piezas', n.piezas, 'primera_compra', n.primera_compra, 'ultima_previa', n.ultima_previa, 'parque', n.parque,
        'cuenta_empresa', n.cuenta, 'motivo', n.motivo,
        'cuenta_edn', n.edn_id is not null, 'motivo_edn', n.motivo_edn,
        'interaccion', case when n.interaccion_fecha is not null then jsonb_build_object(
            'fecha', n.interaccion_fecha, 'quien', (select pf.nombre from public.perfiles pf where pf.id = n.edn_id)) end)
        order by n.cuenta desc, n.primera_compra, n.idcliente), '[]'::jsonb)
      from public._cuentas_nuevas_mes(v_anio, v_mes) n
      where (v_fte is null or n.fuente = v_fte)
        and (v_lista = 'todas' or (v_lista = 'cuentan') = n.cuenta)
        and (v_edn is null or public.edn_de_abreviacion(n.abreviacion) = v_edn)
        and (not v_cred or (n.edn_id is not null and (v_edn is null or n.edn_id = v_edn))))
  );
end $$;
revoke execute on function public.cuentas_nuevas_detalle(jsonb) from public, anon;
grant execute on function public.cuentas_nuevas_detalle(jsonb) to authenticated;

-- ---------------------------------------------------------------- clientes sin EDN asignado (D-67)
-- Clientes TYCMORS con Abreviacion vacía o sin correspondencia en edn_abreviacion. Orden: cuenta nueva del mes,
-- en agenda (expediente activo o siguiente paso pendiente), cuenta base (compró Llanta Camión en los 12 meses de la
-- base, D-62), resto.
-- p: {zona?, pagina?} · 50 por página.
create or replace function public.clientes_sin_edn(p jsonb default '{}'::jsonb)
returns jsonb
language plpgsql volatile security definer
set search_path = public, pg_temp
as $$
declare
  v_rol  public.rol_usuario := public.rol_actual();
  v_zona text := nullif(p->>'zona', '');
  v_pag  int := greatest(coalesce(nullif(p->>'pagina', '')::int, 0), 0);
  v_al   date := (select max(fecha) from public.ventas);
begin
  if v_rol is null or v_rol not in ('admin', 'direccion', 'comercial', 'puente') then
    raise exception 'CRM: no tienes acceso a esta lista';
  end if;
  create temp table if not exists _cnm (idcliente text primary key) on commit drop;
  truncate pg_temp._cnm;
  insert into pg_temp._cnm select distinct n.idcliente
  from public._cuentas_nuevas_mes(extract(year from v_al)::int, extract(month from v_al)::int) n where n.cuenta
  on conflict do nothing;
  return (
    with s as (
      select c.id_crm, c.cuenta, c.cliente, c.zona, c.sucursal, c.subsegmento, nullif(upper(trim(c.abreviacion)), '') as abrev,
             case when exists (select 1 from pg_temp._cnm m where m.idcliente = c.cuenta) then 1
                  when exists (select 1 from public.cuentas k where k.id_crm = c.id_crm and (
                         exists (select 1 from public.expedientes e where e.cuenta_id = k.id and e.estado = 'activo')
                         or exists (select 1 from public.interacciones i where i.cuenta_id = k.id and i.siguiente_fecha >= current_date))) then 2
                  when exists (select 1 from public.cuentas_base b where b.idcliente = c.cuenta) then 3
                  else 4 end as prioridad
      from public.clientes c
      left join public.edn_abreviacion a on a.abreviacion = upper(trim(c.abreviacion))
      left join public.perfiles pf on pf.id = a.perfil_id and pf.activo
      -- Solo TYCMORS: ahí la Abreviacion decide el crédito de cuentas nuevas (D-66).
      where pf.id is null and c.segmento = 'TYCMORS' and (v_zona is null or c.zona = v_zona)
    )
    select jsonb_build_object(
      'total', (select count(*) from s),
      'por_prioridad', (select jsonb_object_agg(prioridad, n) from (select prioridad, count(*) n from s group by 1) x),
      'pagina', v_pag, 'hay_mas', (select count(*) from s) > (v_pag + 1) * 50,
      'filas', (select coalesce(jsonb_agg(jsonb_build_object(
          'id_crm', x.id_crm, 'cuenta', x.cuenta, 'cliente', x.cliente, 'zona', x.zona, 'sucursal', x.sucursal,
          'subsegmento', x.subsegmento, 'abreviacion', x.abrev, 'prioridad', x.prioridad,
          'por_que', case x.prioridad when 1 then 'Cuenta nueva del mes' when 2 then 'En agenda'
                                      when 3 then 'Cuenta base (compró Llanta Camión)' else 'Sin compra en la base' end)
          order by x.prioridad, x.cliente), '[]'::jsonb)
        from (select * from s order by prioridad, cliente, id_crm offset v_pag * 50 limit 50) x))
  );
end $$;
revoke execute on function public.clientes_sin_edn(jsonb) from public, anon;
grant execute on function public.clientes_sin_edn(jsonb) to authenticated;
