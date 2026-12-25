-- C05-E3 · Cerrar mes (D-86). Idempotente. Pegar en el SQL Editor como UTF-8. Requiere 0026 a 0030.
-- Cerrar guarda la foto del mes: los renglones de Llanta Camión con su fuente (F1/F2/F3/Otros) y las cuentas nuevas con el
-- EDN al que le contaron. Mes cerrado = se lee la foto; mes abierto = se calcula en vivo. No escribe en ventas y nada la
-- recorre completa: la foto es de un mes. Si se vuelve a pegar cualquiera
-- anterior (0012 a 0030), hay que volver a correr esta: redefinen funciones que aquí leen la foto.

do $$
begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

-- ---------------------------------------------------------------- tablas
create table if not exists public.cierres_mes (
  anio int not null, mes int not null check (mes between 1 and 12),
  estado text not null check (estado in ('cerrado', 'abierto')),
  cerrado_por uuid references public.perfiles (id) on delete set null, cerrado_en timestamptz,
  reabierto_por uuid references public.perfiles (id) on delete set null, reabierto_en timestamptz, motivo text,
  primary key (anio, mes));

-- Foto de los renglones de Llanta Camión del mes. fuente = la que contó; edn_credito = EDN que suma esas piezas (F2 y F3).
create table if not exists public.cierres_ventas (
  id bigint generated always as identity primary key,
  anio int not null, mes int not null, fecha date not null, idcliente text not null, cliente text, segmento text, subsegmento text,
  agrupador text, familia text, producto text, sucursal text, ejecutivo text, zona text,
  venta numeric, utilidad_bruta numeric, unidades numeric, pilar boolean not null, fuente text not null, edn_credito uuid,
  foreign key (anio, mes) references public.cierres_mes (anio, mes) on delete cascade);
create index if not exists cierres_ventas_mes_idx on public.cierres_ventas (anio, mes);

-- Foto de _cuentas_nuevas_mes. edn_asignado = EDN de la Abreviacion ese día (aunque no le contara).
create table if not exists public.cierres_cuentas (
  anio int, mes int, idcliente text, tipo text, fuente text, sucursal text, zona text, subsegmento text,
  piezas numeric, primera_compra date, ultima_previa date, parque numeric, id_crm text, cliente text,
  abreviacion text, edn_id uuid, interaccion_fecha date, cuenta boolean, motivo text, motivo_edn text,
  edn_asignado uuid,
  primary key (anio, mes, idcliente),
  foreign key (anio, mes) references public.cierres_mes (anio, mes) on delete cascade);

create table if not exists public.cierres_bitacora (
  id bigint generated always as identity primary key,
  anio int not null, mes int not null, accion text not null check (accion in ('cerrar', 'reabrir')),
  usuario_id uuid references public.perfiles (id) on delete set null, fecha timestamptz not null default now(),
  motivo text, resumen jsonb not null);

alter table public.cierres_mes enable row level security;
alter table public.cierres_ventas enable row level security;
alter table public.cierres_cuentas enable row level security;
alter table public.cierres_bitacora enable row level security;
revoke all on public.cierres_mes, public.cierres_ventas, public.cierres_cuentas, public.cierres_bitacora from public, anon, authenticated;
-- Qué meses están cerrados lo puede ver cualquier usuario activo; quién y por qué, solo admin (cierres_lista).
grant select (anio, mes, estado, cerrado_en) on public.cierres_mes to authenticated;
drop policy if exists cierres_mes_leer on public.cierres_mes;
create policy cierres_mes_leer on public.cierres_mes for select to authenticated using ((select public.rol_actual()) is not null);
grant select on public.cierres_bitacora to authenticated;
drop policy if exists cierres_bitacora_leer on public.cierres_bitacora;
create policy cierres_bitacora_leer on public.cierres_bitacora for select to authenticated using ((select public.rol_actual()) = 'admin');
-- La foto lleva utilidad (D-25): solo por funciones. El cargador (service_role) lee pero no escribe.
revoke all on public.cierres_mes, public.cierres_ventas, public.cierres_cuentas, public.cierres_bitacora from service_role;
grant select on public.cierres_mes, public.cierres_ventas, public.cierres_cuentas to service_role;

-- Sin validar rol a propósito: solo dice si un mes está cerrado y la usan las demás funciones.
create or replace function public._mes_cerrado(p_anio int, p_mes int)
returns boolean
language sql stable security definer
set search_path = public, pg_temp
as $$ select exists (select 1 from public.cierres_mes c where c.anio = p_anio and c.mes = p_mes and c.estado = 'cerrado') $$;
revoke execute on function public._mes_cerrado(int, int) from public, anon;
grant execute on function public._mes_cerrado(int, int) to authenticated, service_role;

-- ---------------------------------------------------------------- cuentas nuevas: cálculo vivo y foto
-- La regla de 0023 con otro nombre. Único cambio (D-86): la excepción de la interacción posterior vale hasta que se cierra el
-- mes; después solo cuentan las que ya estaban registradas al cerrar, para que diciembre no siga dando créditos en enero.
CREATE OR REPLACE FUNCTION public._cuentas_nuevas_mes_vivo(p_anio integer, p_mes integer)
 RETURNS TABLE(anio integer, mes integer, idcliente text, tipo text, fuente text, sucursal text, zona text, subsegmento text, piezas numeric, primera_compra date, ultima_previa date, parque numeric, id_crm text, cliente text, abreviacion text, edn_id uuid, interaccion_fecha date, cuenta boolean, motivo text, motivo_edn text)
 LANGUAGE sql
 STABLE SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
  with par as (
    select make_date(p_anio, p_mes, 1) as ini,
           coalesce(public.config_num('parque_minimo_cuentas_medianas'), 20) as parque_min,
           coalesce(public.config_num('meses_recuperable'), 13)::int as meses_rec,
           exists (select 1 from public.configuracion c, unnest(string_to_array(c.valor, ',')) m
                   where c.clave = 'credito_edn_interaccion_posterior' and trim(m) = to_char(make_date(p_anio, p_mes, 1), 'YYYY-MM')) as posterior,
           coalesce((select cm.cerrado_en from public.cierres_mes cm where cm.anio = p_anio and cm.mes = p_mes and cm.estado = 'cerrado'), 'infinity') as cierre
  ),
  v as (
    select v.idcliente, v.fecha, v.sucursal, v.subsegmento, coalesce(v.unidades, 0) as u,
           upper(trim(r.region)) in ('ORIENTE', 'GUADALAJARA') as f3
    from public.ventas v
    join public.subsegmentos s on s.subsegmento = v.subsegmento and s.cuenta_meta
    left join public.regiones r on r.sucursal = v.sucursal
    where v.linea_negocio = 'LlantaCamion' and v.anio = p_anio and v.mes = p_mes and v.segmento = 'TYCMORS'
      and not exists (select 1 from public.cuentas_base b where b.idcliente = v.idcliente)
  ),
  cand as (
    select v.idcliente, sum(v.u) as piezas_total,
           sum(v.u) filter (where v.subsegmento <> 'CUENTAS MEDIANAS O REGIONALES') as piezas_no_cmr,
           min(v.fecha) filter (where v.u > 0) as primera
    from v group by v.idcliente having sum(v.u) > 0
  ),
  c1 as (
    select c.*, pv.sucursal as suc, pv.subsegmento as subseg, pv.f3 as es_f3,
           (select sum(w.u) from v w where w.idcliente = c.idcliente and w.f3 is not distinct from pv.f3) as piezas,
           (select max(make_date(x.anio, x.mes, 1)) from (
              select w.anio, w.mes from public.ventas w
              where w.idcliente = c.idcliente and w.linea_negocio = 'LlantaCamion' and w.fecha < (select ini from par)
              group by w.anio, w.mes having sum(coalesce(w.unidades, 0)) > 0) x) as ultima,
           (select max(k.parque_vehicular) from public.clientes k where k.cuenta = c.idcliente) as parque,
           (select min(k.zona) from public.clientes k where k.cuenta = c.idcliente) as zona,
           -- Ficha del CRM: la que tiene Abreviacion con EDN; si ninguna, la que tiene Abreviacion; si no, la menor.
           (select k.id_crm from public.clientes k where k.cuenta = c.idcliente
            order by (public.edn_de_abreviacion(k.abreviacion) is null), (nullif(trim(k.abreviacion), '') is null), k.id_crm
            limit 1) as id_crm
    from cand c
    -- La venta de la primera compra decide sucursal, subsegmento y fuente (D-65).
    cross join lateral (select v.sucursal, v.subsegmento, v.f3 from v where v.idcliente = c.idcliente and v.u > 0
                        order by v.fecha, v.u desc, v.sucursal limit 1) pv
  ),
  c2 as (
    select c.*, k.cliente, nullif(upper(trim(k.abreviacion)), '') as abrev, public.edn_de_abreviacion(k.abreviacion) as edn,
           case when c.ultima is null then 'nueva'
                when (p_anio * 12 + p_mes) - (extract(year from c.ultima) * 12 + extract(month from c.ultima)) >= (select meses_rec from par)
                  then 'recuperable' end as tipo
    from c1 c left join public.clientes k on k.id_crm = c.id_crm
  ),
  c3 as (
    select c.*,
           -- Motivos en lenguaje de negocio (D-69).
           case when c.tipo is null then 'Compró Llanta Camión en los últimos ' || (select meses_rec from par) - 1 || ' meses'
                when coalesce(c.piezas_no_cmr, 0) <= 0 and coalesce(c.parque, 0) <= (select parque_min from par)
                  then case when coalesce(c.parque, 0) = 0 then 'Cuenta mediana sin dato de parque vehicular'
                            else 'Parque vehicular de ' || trim(to_char((select parque_min from par), 'FM999990')) || ' o menos ('
                                 || trim(to_char(c.parque, 'FM999990')) || ')' end end as motivo,
           (select max(i.fecha) from public.interacciones i
            join public.cuentas q on q.id = i.cuenta_id
            join public.clientes k on k.id_crm = q.id_crm and k.cuenta = c.idcliente
            where i.usuario_id = c.edn and c.edn is not null
              and (i.fecha <= c.primera
                   or ((select posterior from par) and i.fecha >= (select ini from par)
                       and i.fecha < ((select ini from par) + interval '1 month')
                       and i.creado_en <= (select cierre from par)))) as inter
    from c2 c
  )
  select p_anio, p_mes, c.idcliente, coalesce(c.tipo, 'no_cuenta'), case when coalesce(c.es_f3, false) then 'F3' else 'F2' end,
         c.suc, c.zona, c.subseg, c.piezas, c.primera, c.ultima, c.parque, c.id_crm, c.cliente,
         c.abrev,
         case when c.motivo is null and c.inter is not null then c.edn end,
         case when c.motivo is null then c.inter end,
         c.motivo is null, c.motivo,
         case when c.motivo is not null then null
              when c.abrev is null then 'Sin EDN asignado'
              when c.edn is null and c.abrev = any ((select public.abreviaciones_inactivas())::text[]) then 'EDN inactivo (Abreviacion ' || c.abrev || ')'
              when c.edn is null then 'Sin EDN asignado (Abreviacion ' || c.abrev || ' sin EDN)'
              when c.inter is null then 'Sin interacción del EDN antes de la compra' ||
                   case when (select posterior from par) then ' ni dentro del mes' else '' end end
  from c3 c
$function$;
revoke execute on function public._cuentas_nuevas_mes_vivo(int, int) from public, anon, authenticated;

create or replace function public._cuentas_nuevas_mes(p_anio int, p_mes int)
returns table (
  anio int, mes int, idcliente text, tipo text, fuente text, sucursal text, zona text, subsegmento text,
  piezas numeric, primera_compra date, ultima_previa date, parque numeric, id_crm text, cliente text,
  abreviacion text, edn_id uuid, interaccion_fecha date, cuenta boolean, motivo text, motivo_edn text)
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
begin
  if public._mes_cerrado(p_anio, p_mes) then
    return query select f.anio, f.mes, f.idcliente, f.tipo, f.fuente, f.sucursal, f.zona, f.subsegmento, f.piezas, f.primera_compra, f.ultima_previa, f.parque, f.id_crm, f.cliente, f.abreviacion, f.edn_id, f.interaccion_fecha, f.cuenta, f.motivo, f.motivo_edn
                 from public.cierres_cuentas f where f.anio = p_anio and f.mes = p_mes;
  else
    return query select * from public._cuentas_nuevas_mes_vivo(p_anio, p_mes);
  end if;
end $$;
revoke execute on function public._cuentas_nuevas_mes(int, int) from public, anon, authenticated;

-- Créditos que valen en los meses ABIERTOS: siempre en vivo, también los ganados en un mes ya cerrado. Así, cambiar la
-- Abreviacion de una cuenta de diciembre no mueve diciembre (foto) y sí enero.
create or replace function public._creditos_edn()
returns table (idcliente text, mes_credito date, edn_id uuid)
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare m date;
begin
  for m in select g::date from generate_series(date_trunc('month', coalesce(public.config_fecha('fecha_corte_base'), date '2026-12-01')),
                                               date_trunc('month', (select max(v.fecha) from public.ventas v)), interval '1 month') g
  loop
    return query select n.idcliente, m, n.edn_id from public._cuentas_nuevas_mes_vivo(extract(year from m)::int, extract(month from m)::int) n
                 where n.edn_id is not null;
  end loop;
end $$;
revoke execute on function public._creditos_edn() from public, anon, authenticated;
grant execute on function public._creditos_edn() to service_role;

-- EDN de la Abreviacion: el de la foto si el mes está cerrado.
create or replace function public._edn_asignado(p_anio int, p_mes int, p_idcliente text, p_abrev text)
returns uuid
language sql stable security definer
set search_path = public, pg_temp
as $$
  select case when public._mes_cerrado(p_anio, p_mes)
              then (select f.edn_asignado from public.cierres_cuentas f where f.anio = p_anio and f.mes = p_mes and f.idcliente = p_idcliente)
              else public.edn_de_abreviacion(p_abrev) end
$$;
revoke execute on function public._edn_asignado(int, int, text, text) from public, anon, authenticated;

-- ---------------------------------------------------------------- vista por fuente: foto + vivo
-- En los meses cerrados id es el de la foto (negativo, para no confundirlo con ventas.id).
create or replace view public.v_ventas_fuente with (security_invoker = true) as
  select f.id, f.fecha, f.anio, f.mes, f.idcliente, f.segmento, f.subsegmento, f.sucursal, f.zona, f.familia,
         f.unidades, f.venta,
         case when f.fuente = 'F2' and make_date(f.anio, f.mes, 1) >= (select public._f2_edn_desde())
                   and not exists (select 1 from public._creditos_edn() c
                                   where c.idcliente = f.idcliente and c.mes_credito <= make_date(f.anio, f.mes, 1))
              then 'OTROS' else f.fuente end as fuente,
         f.mezcla, f.plaza, f.region
  from public.v_ventas_fuente_d45 f
  where not exists (select 1 from public.cierres_mes cm where cm.estado = 'cerrado' and cm.anio = f.anio and cm.mes = f.mes)
  union all
  select -v.id, v.fecha, v.anio, v.mes, v.idcliente, v.segmento, v.subsegmento, v.sucursal, v.zona, v.familia,
         coalesce(v.unidades, 0), coalesce(v.venta, 0), v.fuente, public.mezcla_familia(v.familia), r.plaza, r.region
  from public.cierres_ventas v left join public.regiones r on r.sucursal = v.sucursal;
revoke all on public.v_ventas_fuente from public, anon, authenticated;
grant select on public.v_ventas_fuente to service_role;

-- ---------------------------------------------------------------- lecturas (copias de 0026/0027 con la foto)
CREATE OR REPLACE FUNCTION public._cargar_cuentas_nuevas()
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare
  v_marca text := to_char(statement_timestamp(), 'YYYY-MM-DD HH24:MI:SS.US');
  v_f2    date := public._f2_edn_desde();
  m       date;
begin
  if current_setting('crm.cuentas_nuevas', true) = v_marca and to_regclass('pg_temp._cnr') is not null then return; end if;
  -- _cnv = cálculo vivo de todos los meses: decide el crédito en los meses abiertos. _cnr = lo que se muestra: la foto en
  -- los meses cerrados (D-86) y el cálculo vivo en los abiertos.
  create temp table if not exists _cnv on commit drop as select * from public._cuentas_nuevas_mes_vivo(2000, 1) limit 0;
  truncate pg_temp._cnv;
  for m in select g::date from generate_series(date_trunc('month', coalesce(public.config_fecha('fecha_corte_base'), date '2026-12-01')),
                                               date_trunc('month', (select max(v.fecha) from public.ventas v)), interval '1 month') g
  loop
    insert into pg_temp._cnv select * from public._cuentas_nuevas_mes_vivo(extract(year from m)::int, extract(month from m)::int);
  end loop;
  create temp table if not exists _cnr on commit drop as select * from pg_temp._cnv limit 0;
  truncate pg_temp._cnr;
  insert into pg_temp._cnr select n.* from pg_temp._cnv n where not exists (select 1 from public.cierres_mes cm where cm.estado = 'cerrado' and cm.anio = n.anio and cm.mes = n.mes);
  insert into pg_temp._cnr select f.anio, f.mes, f.idcliente, f.tipo, f.fuente, f.sucursal, f.zona, f.subsegmento, f.piezas, f.primera_compra, f.ultima_previa, f.parque, f.id_crm, f.cliente, f.abreviacion, f.edn_id, f.interaccion_fecha, f.cuenta, f.motivo, f.motivo_edn
  from public.cierres_cuentas f where exists (select 1 from public.cierres_mes cm where cm.estado = 'cerrado' and cm.anio = f.anio and cm.mes = f.mes);
  create index if not exists _cnv_cliente on pg_temp._cnv (idcliente);
  create index if not exists _cnr_cliente on pg_temp._cnr (idcliente);
  create temp table if not exists _gan (expediente_id uuid, cuenta_id uuid, edn_id uuid, primera_compra date, cuenta_erp text,
    zona text, fuente text, edn_credito uuid) on commit drop;
  truncate pg_temp._gan;
  -- Ganadas (D-14, D-49): antes del corte, igual que siempre. Desde el corte, la cuenta debe ser nueva/recuperable
  -- (D-63, D-64) y, si es de F2, tener crédito a un EDN. F3 no lo exige (D-83).
  insert into pg_temp._gan
  select g.expediente_id, g.cuenta_id, g.edn_id, g.primera_compra, g.cuenta_erp, g.zona, n.fuente, n.edn_id
  from public._ganadas() g
  left join (select distinct on (c.idcliente) c.idcliente, c.fuente, c.edn_id from pg_temp._cnr c
             where c.cuenta and (c.fuente = 'F3' or c.edn_id is not null)
             order by c.idcliente, c.anio desc, c.mes desc) n
    on n.idcliente = g.cuenta_erp and g.primera_compra >= v_f2
  where g.primera_compra < v_f2 or n.idcliente is not null;
  perform set_config('crm.cuentas_nuevas', v_marca, true);
end $function$;
revoke execute on function public._cargar_cuentas_nuevas() from public, anon, authenticated;

create or replace function public._piezas_edn(p_edn uuid, p_anio int, p_mes int)
returns numeric
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
begin
  if public._mes_cerrado(p_anio, p_mes) then
    return (select coalesce(sum(f.unidades), 0) from public.cierres_ventas f where f.anio = p_anio and f.mes = p_mes and f.edn_credito = p_edn);
  end if;
  return (select coalesce(sum(f.unidades), 0) from public.v_ventas_fuente_d45 f
          where f.anio = p_anio and f.mes = p_mes and f.fuente in ('F2', 'F3')
            and f.idcliente in (select x.idcliente from (select distinct on (c.idcliente) c.idcliente, c.edn_id from public._creditos_edn() c
                                                         where c.mes_credito <= make_date(p_anio, p_mes, 1)
                                                         order by c.idcliente, c.mes_credito desc) x where x.edn_id = p_edn));
end $$;
revoke execute on function public._piezas_edn(uuid, int, int) from public, anon, authenticated;

CREATE OR REPLACE FUNCTION public.cierre_estimado(p_real numeric, p_anio integer, p_mes integer, p_datos_al date)
 RETURNS numeric
 LANGUAGE plpgsql
 STABLE
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare
  v_ini date := make_date(p_anio, p_mes, 1);
  v_fin date := (make_date(p_anio, p_mes, 1) + interval '1 month - 1 day')::date;
  v_t int;
begin
  if p_real is null or p_datos_al is null or p_datos_al < v_ini then return null; end if;
  if p_datos_al >= v_fin or public._mes_cerrado(p_anio, p_mes) then return p_real; end if;  -- D-86: cerrado = lo real
  v_t := public.dias_habiles(p_anio, p_mes, p_datos_al);
  if v_t = 0 then return null; end if;
  return round(p_real / v_t * public.dias_habiles(p_anio, p_mes));
end $function$;
revoke execute on function public.cierre_estimado(numeric, int, int, date) from public, anon;
grant execute on function public.cierre_estimado(numeric, int, int, date) to authenticated, service_role;

CREATE OR REPLACE FUNCTION public.tablero_resumen(p jsonb DEFAULT '{}'::jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare
  v_rol      public.rol_usuario := public.rol_actual();
  v_margen   boolean := public.es_rol_margen();
  v_desglose boolean := coalesce(public.rol_actual() in ('admin', 'direccion', 'comercial', 'puente'), false);
  v_anio     int := nullif(p->>'anio', '')::int;
  v_mes      int := nullif(p->>'mes', '')::int;
  v_plaza    text := nullif(p->>'plaza', '');
  v_suc      text := nullif(p->>'sucursal', '');
  v_zona     text := nullif(p->>'zona', '');
  v_sub      text := nullif(p->>'subsegmento', '');
  v_lugar    boolean;   -- hay filtro de lugar: las metas nacionales no aplican
  v_ant_a int; v_ant_m int;
  v_datos_al date;      -- última venta registrada (D-44)
  v_corte    date;      -- último día con venta dentro del periodo
  v_dh int; v_dht int;
  v_abierto  boolean;   -- D-78: el mes aún no cierra
  v_lim_ant  date;      -- D-78: clientes del mes anterior hasta el mismo día hábil
  v_lim_ly   date;      -- D-78: ídem, mismo mes del año anterior
  v_meta     numeric;
  v_obj      numeric := round(100 * coalesce(public.config_num('margen_objetivo'), 0.11), 1);
  v_ly       boolean;
  v_cierre   timestamptz;  -- D-86: cuándo se cerró el mes (null = abierto)
  v_total    jsonb;
  v_pilar    jsonb;
  v_fuentes  jsonb;
  v_otros    jsonb;
  v_f2       date := public._f2_edn_desde();  -- D-82
  v_base_meses text := (select valor from public.configuracion where clave = 'base_meses');
begin
  if v_rol is null then raise exception 'CRM: sesión no válida'; end if;
  if v_rol = 'edn' then
    v_zona := public.zona_actual();
    if v_zona is null then return jsonb_build_object('zona_sin_asignar', true); end if;
  end if;
  v_lugar := v_plaza is not null or v_suc is not null or v_zona is not null;
  select max(fecha) into v_datos_al from public.ventas;
  if v_datos_al is null then return jsonb_build_object('sin_datos', true); end if;
  if v_anio is null or v_mes is null then
    v_anio := extract(year from v_datos_al); v_mes := extract(month from v_datos_al);
  end if;
  v_ant_a := case when v_mes = 1 then v_anio - 1 else v_anio end;
  v_ant_m := case when v_mes = 1 then 12 else v_mes - 1 end;
  v_corte := least(v_datos_al, (make_date(v_anio, v_mes, 1) + interval '1 month - 1 day')::date);
  v_dh := public.dias_habiles(v_anio, v_mes);
  v_dht := case when v_corte < make_date(v_anio, v_mes, 1) then 0 else public.dias_habiles(v_anio, v_mes, v_corte) end;
  -- D-78: a mitad de mes, "Clientes con venta" se compara contra el mismo número de días hábiles.
  -- Abierto = faltan días hábiles (si el mes termina en domingo o inhábil, con el último hábil ya cerró).
  select cm.cerrado_en into v_cierre from public.cierres_mes cm where cm.anio = v_anio and cm.mes = v_mes and cm.estado = 'cerrado';
  if v_cierre is not null then v_dht := v_dh; end if;  -- D-86: cerrado = mes completo
  v_abierto := v_dht < v_dh;
  v_lim_ant := case when v_abierto then public.fecha_dia_habil(v_ant_a, v_ant_m, v_dht)
                    else (make_date(v_ant_a, v_ant_m, 1) + interval '1 month - 1 day')::date end;
  v_lim_ly := case when v_abierto then public.fecha_dia_habil(v_anio - 1, v_mes, v_dht)
                   else (make_date(v_anio - 1, v_mes, 1) + interval '1 month - 1 day')::date end;
  v_meta := (select llantas_meta from public.metas where anio = v_anio and mes = v_mes);
  -- T-21: se compara contra el mismo mes del año anterior solo si ese mes está en ventas.
  v_ly := exists (select 1 from public.ventas where anio = v_anio - 1 and mes = v_mes);

  perform public._cargar_cuentas_nuevas();  -- pg_temp._cnr y _gan: un solo cálculo por llamada

  -- Llanta Camión de todos los segmentos, con filtros de lugar, fuente y mezcla por familia.
  create temporary table if not exists _t (anio int, mes int, fecha date, idcliente text, segmento text, subsegmento text,
    unidades numeric, venta numeric, utilidad numeric, mezcla text, pilar boolean, fuente text) on commit drop;
  truncate pg_temp._t;
  -- Lee ventas directo (no la vista) para que el índice parcial cubriente de 0018 resuelva todo sin tocar la tabla:
  -- los renglones de Llanta Camión están dispersos entre ~400 mil y leerlos en frío tardaba segundos.
  -- Misma regla de fuente que v_ventas_fuente (fuente_venta + D-82: F2 sin crédito a un EDN pasa a OTROS). Función SECURITY DEFINER: el EDN se filtra por v_zona.
  insert into pg_temp._t
  select v.anio, v.mes, v.fecha, v.idcliente, coalesce(v.segmento, 'SIN SEGMENTO'), v.subsegmento, coalesce(v.unidades, 0),
         coalesce(v.venta, 0), coalesce(v.utilidad_bruta, 0), public.mezcla_familia(v.familia),
         (v.segmento = 'TYCMORS' and coalesce(s.cuenta_meta, false)),
         case when fv.f = 'F2' and make_date(v.anio, v.mes, 1) >= v_f2
                   and not exists (select 1 from pg_temp._cnv c where c.idcliente = v.idcliente and c.edn_id is not null
                                     and make_date(c.anio, c.mes, 1) <= make_date(v.anio, v.mes, 1)) then 'OTROS'
              else fv.f end
  from public.ventas v
  left join public.regiones r on r.sucursal = v.sucursal
  left join public.cuentas_base cb on cb.idcliente = v.idcliente
  left join public.subsegmentos s on s.subsegmento = v.subsegmento
  left join public.sucursales su on su.sucursal = v.sucursal
  cross join lateral (select public.fuente_venta(v.segmento, r.region, cb.idcliente is not null, s.cuenta_meta) as f) fv
  where v.linea_negocio = 'LlantaCamion'
    and (v_plaza is null or public.normalizar(su.ciudad) = public.normalizar(v_plaza) or public.normalizar(r.plaza) = public.normalizar(v_plaza))
    and (v_suc is null or v.sucursal = v_suc)
    and (v_zona is null or v.zona = v_zona)
    -- Ventana: desde enero del año anterior (gráfica, mes anterior y mismo mes del año anterior).
    and (v.anio, v.mes) >= (v_anio - 1, 1)
    and not exists (select 1 from public.cierres_mes cm where cm.estado = 'cerrado' and cm.anio = v.anio and cm.mes = v.mes)
  -- D-86: los meses cerrados salen completos de su foto (piezas, venta, margen, fuente y zona de ese momento).
  union all
  select v.anio, v.mes, v.fecha, v.idcliente, coalesce(v.segmento, 'SIN SEGMENTO'), v.subsegmento, coalesce(v.unidades, 0),
         coalesce(v.venta, 0), coalesce(v.utilidad_bruta, 0), public.mezcla_familia(v.familia), v.pilar, v.fuente
  from public.cierres_ventas v
  left join public.regiones r on r.sucursal = v.sucursal
  left join public.sucursales su on su.sucursal = v.sucursal
  where (v_plaza is null or public.normalizar(su.ciudad) = public.normalizar(v_plaza) or public.normalizar(r.plaza) = public.normalizar(v_plaza))
    and (v_suc is null or v.sucursal = v_suc)
    and (v_zona is null or v.zona = v_zona)
    and (v.anio, v.mes) >= (v_anio - 1, 1);
  -- Las agregaciones de abajo filtran _t por mes y por fuente/día muchas veces: índices y estadísticas.
  create index if not exists _t_anio_mes on pg_temp._t (anio, mes);
  create index if not exists _t_fuente_fecha on pg_temp._t (fuente, fecha);
  analyze pg_temp._t;

  create temporary table if not exists _u (anio int, mes int, fecha date, idcliente text, subsegmento text, unidades numeric,
    venta numeric, utilidad numeric, mezcla text) on commit drop;
  truncate pg_temp._u;
  insert into pg_temp._u
  select anio, mes, fecha, idcliente, subsegmento, unidades, venta, utilidad, mezcla from pg_temp._t
  where pilar and (v_sub is null or subsegmento = v_sub);

  -- ===================== Nivel 1: Llanta Camión total
  v_total := jsonb_build_object(
    'meta_mes', v_meta,
    'meta_aplica', not v_lugar,
    'kpi', (select jsonb_build_object('llantas', coalesce(sum(unidades), 0), 'venta', coalesce(sum(venta), 0),
                'clientes', (select count(*) from (select idcliente from pg_temp._t x where x.anio = v_anio and x.mes = v_mes
                                                  group by idcliente having sum(unidades) > 0) t),
                'cierre', public.cierre_estimado(coalesce(sum(unidades), 0), v_anio, v_mes, v_datos_al))
              || case when v_margen then jsonb_build_object('margen_pct',
                   case when sum(venta) > 0 then round(100 * sum(utilidad) / sum(venta), 1) end) else '{}'::jsonb end
            from pg_temp._t where anio = v_anio and mes = v_mes),
    'anterior', (select jsonb_build_object('llantas', coalesce(sum(unidades), 0),
                'clientes', (select count(*) from (select idcliente from pg_temp._t x where x.anio = v_ant_a and x.mes = v_ant_m
                                                  and x.fecha <= v_lim_ant group by idcliente having sum(unidades) > 0) t),
                'clientes_mes', (select count(*) from (select idcliente from pg_temp._t x where x.anio = v_ant_a and x.mes = v_ant_m
                                                  group by idcliente having sum(unidades) > 0) t),
                'hay_dato', exists (select 1 from public.ventas where anio = v_ant_a and mes = v_ant_m))
              || case when v_margen then jsonb_build_object('margen_pct',
                   case when sum(venta) > 0 then round(100 * sum(utilidad) / sum(venta), 1) end) else '{}'::jsonb end
            from pg_temp._t where anio = v_ant_a and mes = v_ant_m),
    'anio_anterior', case when v_ly then (select jsonb_build_object('llantas', coalesce(sum(unidades), 0),
                'clientes', (select count(*) from (select idcliente from pg_temp._t x where x.anio = v_anio - 1 and x.mes = v_mes
                                                  and x.fecha <= v_lim_ly group by idcliente having sum(unidades) > 0) t))
            from pg_temp._t where anio = v_anio - 1 and mes = v_mes) end,
    'serie', (
      with diario as (select anio, mes, sum(unidades) as llantas from pg_temp._t group by anio, mes),
      meses as (
        select anio, mes, llantas, 'diario' as fuente from diario
        union all select m.anio, m.mes, null, 'meta' from public.metas m
          where not exists (select 1 from diario d where d.anio = m.anio and d.mes = m.mes))
      select coalesce(jsonb_agg(jsonb_build_object('anio', x.anio, 'mes', x.mes, 'llantas', x.llantas, 'fuente', x.fuente,
               'meta', (select mt.llantas_meta from public.metas mt where mt.anio = x.anio and mt.mes = x.mes))
               order by x.anio, x.mes), '[]')
      from meses x where (x.anio, x.mes) >= (v_anio - 1, 1)),
    'segmentos', case when v_desglose then (
      with act as (
        select segmento, sum(unidades) as llantas, sum(venta) as venta, sum(utilidad) as utilidad
        from pg_temp._t where anio = v_anio and mes = v_mes group by segmento),
      cli as (
        select segmento, count(*) as clientes from (select segmento, idcliente from pg_temp._t where anio = v_anio and mes = v_mes
          group by segmento, idcliente having sum(unidades) > 0) t group by segmento),
      ant as (select segmento, sum(unidades) as llantas from pg_temp._t where anio = v_ant_a and mes = v_ant_m group by segmento),
      segs as (select segmento from act union select segmento from ant)
      select coalesce(jsonb_agg(jsonb_build_object('segmento', g.segmento, 'llantas', coalesce(act.llantas, 0),
               'clientes', coalesce(cli.clientes, 0), 'llantas_ant', ant.llantas)
               || case when v_margen then jsonb_build_object('margen_pct',
                    case when act.venta > 0 then round(100 * act.utilidad / act.venta, 1) end) else '{}'::jsonb end
               order by coalesce(act.llantas, 0) desc), '[]')
      from segs g left join act using (segmento) left join cli using (segmento) left join ant using (segmento))
    end);

  -- ===================== Las 3 fuentes del Pilar 1 (D-45, D-47)
  create temp table if not exists _cn on commit drop as select * from public._cuentas_nuevas_mes(2000, 1) limit 0;
  truncate pg_temp._cn;
  if exists (select 1 from pg_temp._cnr c where c.anio = v_anio and c.mes = v_mes) then
    insert into pg_temp._cn select * from pg_temp._cnr c where c.anio = v_anio and c.mes = v_mes;
  else
    insert into pg_temp._cn select * from public._cuentas_nuevas_mes(v_anio, v_mes);
  end if;
  -- D-82: cuentas nuevas/recuperables de F2 que no le cuentan a un EDN; sus piezas están en OTROS.
  with sin as (
    select t.idcliente, sum(t.unidades) as piezas from pg_temp._t t
    where t.anio = v_anio and t.mes = v_mes and t.fuente = 'OTROS' and t.pilar
      and t.idcliente in (select n.idcliente from pg_temp._cn n where public._nueva_sin_edn(n.fuente, n.cuenta, n.edn_id, n.anio, n.mes))
    group by t.idcliente)
  select jsonb_build_object(
      'piezas', (select coalesce(sum(t.unidades), 0) from pg_temp._t t where t.anio = v_anio and t.mes = v_mes and t.fuente = 'OTROS'),
      'aplica', make_date(v_anio, v_mes, 1) >= v_f2, 'desde', v_f2,
      'sin_edn', jsonb_build_object('cuentas', (select count(*) from sin), 'piezas', (select coalesce(sum(piezas), 0) from sin)))
    into v_otros;
  with fu(fuente) as (values ('F1'), ('F2'), ('F3')),
  real as (
    select fuente, sum(unidades) as piezas from pg_temp._t where anio = v_anio and mes = v_mes group by fuente),
  cli as (
    select fuente, anio, mes, count(*) as clientes from (
      select fuente, anio, mes, idcliente from pg_temp._t
      where (anio, mes) = (v_anio, v_mes) or ((anio, mes) = (v_ant_a, v_ant_m) and fecha <= v_lim_ant)
         or ((anio, mes) = (v_anio - 1, v_mes) and fecha <= v_lim_ly)
      group by fuente, anio, mes, idcliente having sum(unidades) > 0) t
    group by fuente, anio, mes)
  select jsonb_agg(jsonb_build_object(
      'fuente', fu.fuente,
      'piezas', coalesce(r.piezas, 0),
      'meta', case when v_lugar then null else mf.piezas end,
      'meta_clientes', case when v_lugar then null else mf.clientes end,
      'base', mf.base, 'incremento', mf.incremento,
      'cierre', public.cierre_estimado(coalesce(r.piezas, 0), v_anio, v_mes, v_datos_al),
      'clientes', coalesce((select c.clientes from cli c where c.fuente = fu.fuente and c.anio = v_anio and c.mes = v_mes), 0),
      'clientes_ant', case when exists (select 1 from public.ventas where anio = v_ant_a and mes = v_ant_m)
                           then coalesce((select c.clientes from cli c where c.fuente = fu.fuente and c.anio = v_ant_a and c.mes = v_ant_m), 0) end,
      'clientes_ly', case when v_ly then coalesce((select c.clientes from cli c where c.fuente = fu.fuente and c.anio = v_anio - 1 and c.mes = v_mes), 0) end,
      -- D-63/D-65: cuentas nuevas y recuperables de F2 y F3 (E2); F3 no lleva meta de número de cuentas.
      'cuentas_nuevas', case when fu.fuente in ('F2', 'F3') then (select count(*) from pg_temp._cn n
                          where n.fuente = fu.fuente and n.cuenta and not public._nueva_sin_edn(n.fuente, n.cuenta, n.edn_id, n.anio, n.mes)
                            and (v_zona is null or n.zona = v_zona)) end,
      'cuentas_recuperables', case when fu.fuente in ('F2', 'F3') then (select count(*) from pg_temp._cn n
                          where n.fuente = fu.fuente and n.cuenta and not public._nueva_sin_edn(n.fuente, n.cuenta, n.edn_id, n.anio, n.mes)
                            and n.tipo = 'recuperable' and (v_zona is null or n.zona = v_zona)) end,
      'cuentas_no_cuentan', case when fu.fuente in ('F2', 'F3') then (select count(*) from pg_temp._cn n
                          where n.fuente = fu.fuente and not n.cuenta and (v_zona is null or n.zona = v_zona)) end,
      -- Mes: piezas por día (el acumulado y la meta prorrateada por día hábil se pintan en la pantalla).
      'dias', (select coalesce(jsonb_agg(jsonb_build_object('fecha', d::date,
                  'habil', extract(isodow from d) <> 7 and not exists (select 1 from public.dias_inhabiles i where i.fecha = d::date),
                  'piezas', (select coalesce(sum(t.unidades), 0) from pg_temp._t t where t.fuente = fu.fuente and t.fecha = d::date))
                  order by d), '[]')
               from generate_series(make_date(v_anio, v_mes, 1), (make_date(v_anio, v_mes, 1) + interval '1 month - 1 day')::date, interval '1 day') d),
      -- Año: piezas por mes contra la meta de cada mes (12 meses hasta el periodo).
      'meses', (select coalesce(jsonb_agg(jsonb_build_object('anio', extract(year from m)::int, 'mes', extract(month from m)::int,
                  'piezas', (select sum(t.unidades) from pg_temp._t t where t.fuente = fu.fuente
                               and t.anio = extract(year from m) and t.mes = extract(month from m)),
                  'meta', case when v_lugar then null else (select x.piezas from public.metas_fuente x where x.fuente = fu.fuente
                               and x.anio = extract(year from m) and x.mes = extract(month from m)) end)
                  order by m), '[]')
                from generate_series(make_date(v_anio, v_mes, 1) - interval '11 months', make_date(v_anio, v_mes, 1), interval '1 month') m)
    ) order by fu.fuente)
  into v_fuentes
  from fu
  left join real r on r.fuente = fu.fuente
  left join public.metas_fuente mf on mf.fuente = fu.fuente and mf.anio = v_anio and mf.mes = v_mes;

  -- ===================== Nivel 2: Proyecto Pilar 1 (sin meta de 9,000)
  v_pilar := jsonb_build_object(
    'kpi', (select jsonb_build_object('llantas', coalesce(sum(unidades), 0), 'venta', coalesce(sum(venta), 0),
                'clientes', (select count(*) from (select idcliente from pg_temp._u x where x.anio = v_anio and x.mes = v_mes
                                                  group by idcliente having sum(unidades) > 0) t))
              || case when v_margen then jsonb_build_object('margen_pct',
                   case when sum(venta) > 0 then round(100 * sum(utilidad) / sum(venta), 1) end) else '{}'::jsonb end
            from pg_temp._u where anio = v_anio and mes = v_mes),
    'anterior', (select jsonb_build_object('llantas', coalesce(sum(unidades), 0),
                'clientes', (select count(*) from (select idcliente from pg_temp._u x where x.anio = v_ant_a and x.mes = v_ant_m
                                                  and x.fecha <= v_lim_ant group by idcliente having sum(unidades) > 0) t))
              || case when v_margen then jsonb_build_object('margen_pct',
                   case when sum(venta) > 0 then round(100 * sum(utilidad) / sum(venta), 1) end) else '{}'::jsonb end
            from pg_temp._u where anio = v_ant_a and mes = v_ant_m),
    'fuentes', v_fuentes,
    'otros', v_otros,
    'base_meses', v_base_meses,
    'base_provisional', coalesce(array_length(string_to_array(v_base_meses, ','), 1), 0) < 12,
    'mezcla', (select jsonb_build_object('hankook', coalesce(sum(unidades) filter (where mezcla = 'HANKOOK'), 0),
                 'goodyear', coalesce(sum(unidades) filter (where mezcla = 'GOODYEAR'), 0),
                 'economica', coalesce(sum(unidades) filter (where mezcla = 'ECONOMICA'), 0))
               from pg_temp._u where anio = v_anio and mes = v_mes),
    'subsegmentos', (
      with act as (
        select subsegmento, sum(unidades) as llantas, sum(venta) as venta, sum(utilidad) as utilidad,
               sum(unidades) filter (where mezcla = 'HANKOOK') as hk, sum(unidades) filter (where mezcla = 'GOODYEAR') as gy,
               sum(unidades) filter (where mezcla = 'ECONOMICA') as ec
        from pg_temp._u where anio = v_anio and mes = v_mes group by subsegmento),
      cli as (
        select subsegmento, count(*) as clientes from (select subsegmento, idcliente from pg_temp._u where anio = v_anio and mes = v_mes
          group by subsegmento, idcliente having sum(unidades) > 0) t group by subsegmento),
      ant as (select subsegmento, sum(unidades) as llantas from pg_temp._u where anio = v_ant_a and mes = v_ant_m group by subsegmento)
      select coalesce(jsonb_agg(
               jsonb_build_object('subsegmento', s.subsegmento, 'corto', s.corto,
                 'clientes', coalesce(cli.clientes, 0), 'llantas', coalesce(act.llantas, 0),
                 'hankook', act.hk, 'goodyear', act.gy, 'economica', act.ec, 'sin_dato', null,
                 'llantas_ant', ant.llantas,
                 'meta', case when v_lugar then null else md.piezas end,
                 'cierre', public.cierre_estimado(coalesce(act.llantas, 0), v_anio, v_mes, v_datos_al))
               || case when v_margen then jsonb_build_object('margen_pct',
                    case when act.venta > 0 then round(100 * act.utilidad / act.venta, 1) end) else '{}'::jsonb end
               order by s.orden), '[]')
      from public.subsegmentos s
      left join act on act.subsegmento = s.subsegmento
      left join cli on cli.subsegmento = s.subsegmento
      left join ant on ant.subsegmento = s.subsegmento
      left join public.metas_detalle md on md.tipo = 'subsegmento' and md.clave = s.subsegmento and md.anio = v_anio and md.mes = v_mes
      where s.cuenta_meta and (v_sub is null or s.subsegmento = v_sub)),
    'ganadas_acum', (select count(*) from pg_temp._gan g
                     where extract(year from g.primera_compra) = v_anio and (v_zona is null or g.zona = v_zona)
                       and not public._es_cuenta_base(g.cuenta_id)),
    'meta_ganadas_acum', round(180.0 * v_mes / 12),
    'embudo', public.embudo(v_zona, null));

  return jsonb_build_object(
    'datos_al', v_datos_al, 'anio', v_anio, 'mes', v_mes, 'ant_anio', v_ant_a, 'ant_mes', v_ant_m,
    'dia_habil', v_dht, 'dias_habiles', v_dh,
    'comparacion_dias', case when v_abierto then v_dht end,  -- D-78: null = mes cerrado, se compara el mes completo
    'total', v_total, 'pilar', v_pilar,
    'edn', public.desempeno_edn(v_anio, null, v_mes),
    'cerrado_en', public.fecha_negocio(v_cierre),
    'margen_visible', v_margen, 'desglose_visible', v_desglose)
    || case when v_margen then jsonb_build_object('margen_objetivo', v_obj) else '{}'::jsonb end;  -- D-25
end $function$;
revoke execute on function public.tablero_resumen(jsonb) from public, anon;
grant execute on function public.tablero_resumen(jsonb) to authenticated;

CREATE OR REPLACE FUNCTION public.tablero_edn()
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare
  v_hoy  date := (select public.hoy_negocio());
  v_zona text := public.zona_actual();
  v_al   date := (select max(fecha) from public.ventas);
  v_a    int; v_m int;
  v_piezas numeric;
  sc     public.semanas_campo;
begin
  if public.rol_actual() is null then raise exception 'CRM: sesión no válida'; end if;
  v_a := extract(year from coalesce(v_al, v_hoy)); v_m := extract(month from coalesce(v_al, v_hoy));
  -- D-66: cuentas y piezas acreditadas a este EDN por Abreviacion + interacción (ya no por zona).
  -- Créditos desde fecha_corte_base (no se reinician en enero): un solo cálculo, mes por mes.
  create temp table if not exists _cnx on commit drop as select * from public._cuentas_nuevas_mes(2000, 1) limit 0;
  truncate pg_temp._cnx;
  perform public._cargar_cuentas_nuevas();
  insert into pg_temp._cnx select * from pg_temp._cnr x where x.edn_id = auth.uid();
  if public._mes_cerrado(v_a, v_m) then
    select coalesce(sum(f.unidades), 0) into v_piezas from public.cierres_ventas f
    where f.anio = v_a and f.mes = v_m and f.edn_credito = auth.uid();
  else
  select coalesce(sum(f.unidades), 0) into v_piezas from public.v_ventas_fuente_d45 f
  where f.anio = v_a and f.mes = v_m and f.fuente in ('F2', 'F3') and f.idcliente in (
    -- Con dos créditos (recuperable otra vez), las piezas son del EDN del más reciente.
    select x.idcliente from (select distinct on (c.idcliente) c.idcliente, c.edn_id from pg_temp._cnv c where c.edn_id is not null
                             order by c.idcliente, c.anio desc, c.mes desc) x where x.edn_id = auth.uid());
  end if;
  sc := public._semana_campo(auth.uid());
  return jsonb_build_object(
    'zona', v_zona,
    'zona_nombre', (select z.nombre from public.zonas z where z.zona = v_zona),
    'datos_al', v_al, 'anio', v_a, 'mes', v_m,
    'dia_habil', case when v_al is null then null when public._mes_cerrado(v_a, v_m) then public.dias_habiles(v_a, v_m) else public.dias_habiles(v_a, v_m, v_al) end,
    'dias_habiles', public.dias_habiles(v_a, v_m),
    'cerrado_en', (select public.fecha_negocio(cm.cerrado_en) from public.cierres_mes cm where cm.anio = v_a and cm.mes = v_m and cm.estado = 'cerrado'),
    'cuentas_nuevas', (select count(*) from pg_temp._cnx n where n.anio = v_a and n.mes = v_m),
    'meta_cuentas', coalesce((select md.cuentas from public.metas_detalle md where md.tipo = 'edn' and md.clave = v_zona
                                and md.anio = v_a and md.mes = v_m), public.config_num('cuentas_edn_mes')::int),
    'cierre_cuentas', public.cierre_estimado((select count(*) from pg_temp._cnx n where n.anio = v_a and n.mes = v_m), v_a, v_m, v_al),
    'piezas_nuevas', v_piezas,
    'meta_piezas', (select md.piezas from public.metas_detalle md where md.tipo = 'edn' and md.clave = v_zona and md.anio = v_a and md.mes = v_m),
    'cierre_piezas', public.cierre_estimado(v_piezas, v_a, v_m, v_al),
    'cuentas_anio', (select count(*) from pg_temp._cnx n where n.anio = v_a),
    'cuota_anio', coalesce(public.config_num('cuentas_edn_mes')::int, 3) * 12,
    'ganadas_mes', (select count(*) from pg_temp._gan g where g.edn_id = auth.uid() and (g.fuente is distinct from 'F2' or g.edn_credito = auth.uid()) and g.primera_compra >= date_trunc('month', v_hoy)::date),
    'primeros_contactos_semana', (select count(*) from public.interacciones i where i.usuario_id = auth.uid()
                                   and i.marca_primer_contacto and i.fecha > v_hoy - 7),
    'interacciones_semana', (select count(*) from public.interacciones i where i.usuario_id = auth.uid() and i.fecha > v_hoy - 7),
    'en_conexion', (select jsonb_agg(c.nombre) from public.expedientes e join public.cuentas c on c.id = e.cuenta_id
                    where e.edn_id = auth.uid() and e.etapa = 'conexion_ca' and e.estado = 'activo'),
    'semana_campo', case when sc.id is not null then jsonb_build_object('plaza', sc.plaza, 'desde', sc.desde, 'hasta', sc.hasta) end
  );
end $function$;
revoke execute on function public.tablero_edn() from public, anon;
grant execute on function public.tablero_edn() to authenticated;

CREATE OR REPLACE FUNCTION public.desempeno_edn(p_anio integer, p_mes integer DEFAULT NULL::integer, p_mes_meta integer DEFAULT NULL::integer)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare
  v_rol public.rol_usuario := public.rol_actual();
  v_desde date; v_hasta date; v_meses int;
  v_datos_al date := (select max(fecha) from public.ventas);
begin
  if v_rol is null then raise exception 'CRM: sesión no válida'; end if;
  if p_mes is null then
    v_desde := make_date(p_anio, 1, 1); v_hasta := make_date(p_anio, 12, 31);
    v_meses := case when p_anio = extract(year from (select public.hoy_negocio())) then extract(month from (select public.hoy_negocio()))::int
                    when p_anio < extract(year from (select public.hoy_negocio())) then 12 else 0 end;
  else
    v_desde := make_date(p_anio, p_mes, 1); v_hasta := (v_desde + interval '1 month - 1 day')::date; v_meses := 1;
  end if;
  perform public._cargar_cuentas_nuevas();
  -- D-66: cuentas nuevas/recuperables acreditadas a cada EDN (Abreviacion + interacción), desde fecha_corte_base hasta el mes meta.
  create temp table if not exists _cne on commit drop as select * from public._cuentas_nuevas_mes(2000, 1) limit 0;
  truncate pg_temp._cne;
  if p_mes_meta is not null then
    insert into pg_temp._cne select * from pg_temp._cnr x
    where x.edn_id is not null and make_date(x.anio, x.mes, 1) <= make_date(p_anio, p_mes_meta, 1);
  end if;
  -- Piezas del mes de las cuentas acreditadas a cada EDN (desde el inicio de la medición), en un solo paso.
  create temp table if not exists _pze (edn_id uuid primary key, piezas numeric) on commit drop;
  truncate pg_temp._pze;
  if p_mes_meta is not null and public._mes_cerrado(p_anio, p_mes_meta) then
    insert into pg_temp._pze
    select f.edn_credito, coalesce(sum(f.unidades), 0) from public.cierres_ventas f
    where f.anio = p_anio and f.mes = p_mes_meta and f.edn_credito is not null group by f.edn_credito;
  elsif p_mes_meta is not null then
    insert into pg_temp._pze
    select n.edn_id, coalesce(sum(f.unidades), 0)
    from (select distinct on (c.idcliente) c.edn_id, c.idcliente from pg_temp._cnv c
          where c.edn_id is not null and make_date(c.anio, c.mes, 1) <= make_date(p_anio, p_mes_meta, 1)
          order by c.idcliente, c.anio desc, c.mes desc) n
    join public.v_ventas_fuente_d45 f on f.idcliente = n.idcliente and f.anio = p_anio and f.mes = p_mes_meta and f.fuente in ('F2', 'F3')
    group by n.edn_id;
  end if;
  return (
    select coalesce(jsonb_agg(jsonb_build_object(
      'id', u.id, 'nombre', u.nombre, 'zona', u.zona,
      'interacciones', (select count(*) from public.interacciones i where i.usuario_id = u.id and i.fecha between v_desde and v_hasta),
      'interacciones_semana', (select count(*) from public.interacciones i where i.usuario_id = u.id and i.fecha > (select public.hoy_negocio()) - 7),
      'primeros_contactos', (select count(*) from public.interacciones i where i.usuario_id = u.id and i.marca_primer_contacto
                               and i.fecha between v_desde and v_hasta),
      'primeros_contactos_semana', (select count(*) from public.interacciones i where i.usuario_id = u.id and i.marca_primer_contacto
                               and i.fecha > (select public.hoy_negocio()) - 7),
      'ganadas', (select count(*) from pg_temp._gan g where g.edn_id = u.id and (g.fuente is distinct from 'F2' or g.edn_credito = u.id) and g.primera_compra between v_desde and v_hasta),
      'ganadas_anio', (select count(*) from pg_temp._gan g where g.edn_id = u.id and (g.fuente is distinct from 'F2' or g.edn_credito = u.id) and extract(year from g.primera_compra) = p_anio),
      'cuota', 3 * v_meses,
      'llantas_nuevas', (select coalesce(sum(v.unidades), 0) from pg_temp._gan g
                         join public.ventas v on v.idcliente = g.cuenta_erp and v.fecha >= g.primera_compra
                         where g.edn_id = u.id and (g.fuente is distinct from 'F2' or g.edn_credito = u.id) and v.linea_negocio = 'LlantaCamion' and v.fecha between v_desde and v_hasta),
      'mes', case when p_mes_meta is not null then jsonb_build_object(
          'cuentas_nuevas', (select count(*) from pg_temp._cne n where n.edn_id = u.id and n.anio = p_anio and n.mes = p_mes_meta),
          'meta_cuentas', (select md.cuentas from public.metas_detalle md where md.tipo = 'edn' and md.clave = u.zona
                             and md.anio = p_anio and md.mes = p_mes_meta),
          'piezas', coalesce((select z.piezas from pg_temp._pze z where z.edn_id = u.id), 0),
          'meta_piezas', (select md.piezas from public.metas_detalle md where md.tipo = 'edn' and md.clave = u.zona
                            and md.anio = p_anio and md.mes = p_mes_meta),
          'cierre', public.cierre_estimado(coalesce((select z.piezas from pg_temp._pze z where z.edn_id = u.id), 0), p_anio, p_mes_meta, v_datos_al),
          'cuentas_anio', (select count(*) from pg_temp._cne n where n.edn_id = u.id and n.anio = p_anio)) end
    ) order by u.zona nulls last, u.nombre), '[]')
    from public.perfiles u
    where (u.rol = 'edn' and u.activo
           -- D-86: en un mes cerrado sigue apareciendo el EDN al que ya se le contó algo, aunque después se dé de baja.
           or (p_mes_meta is not null and public._mes_cerrado(p_anio, p_mes_meta)
               and (exists (select 1 from pg_temp._pze z where z.edn_id = u.id)
                    or exists (select 1 from pg_temp._cne n where n.edn_id = u.id and n.anio = p_anio and n.mes = p_mes_meta))))
      and (v_rol <> 'edn' or u.id = auth.uid())
      and (u.nombre not like 'PRUEBA%' or v_rol = 'admin' or exists (select 1 from public.perfiles me where me.id = auth.uid() and me.nombre like 'PRUEBA%'))
  );
end $function$;
revoke execute on function public.desempeno_edn(int, int, int) from public, anon;
grant execute on function public.desempeno_edn(int, int, int) to authenticated;

CREATE OR REPLACE FUNCTION public.cuentas_nuevas_detalle(p jsonb DEFAULT '{}'::jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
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
  if v_lista not in ('cuentan', 'sin_edn', 'no_cuentan', 'todas') then raise exception 'CRM: lista no válida'; end if;
  return jsonb_build_object(
    'anio', v_anio, 'mes', v_mes, 'fuente', v_fte, 'lista', v_lista, 'credito', v_cred, 'cerrado', public._mes_cerrado(v_anio, v_mes),
    'edn', case when v_edn is not null then (select pf.nombre from public.perfiles pf where pf.id = v_edn) end,
    'filas', (select coalesce(jsonb_agg(jsonb_build_object(
        'id_crm', n.id_crm, 'cuenta', n.idcliente, 'cliente', coalesce(n.cliente, '(sin ficha en el CRM)'),
        'tipo', n.tipo, 'fuente', n.fuente, 'subsegmento', n.subsegmento, 'sucursal', n.sucursal, 'zona', n.zona,
        'abreviacion', n.abreviacion,
        'edn_asignado', (select pf.nombre from public.perfiles pf where pf.id = public._edn_asignado(v_anio, v_mes, n.idcliente, n.abreviacion)),
        'piezas', n.piezas, 'primera_compra', n.primera_compra, 'ultima_previa', n.ultima_previa, 'parque', n.parque,
        'cuenta_empresa', n.cuenta and not public._nueva_sin_edn(n.fuente, n.cuenta, n.edn_id, n.anio, n.mes),
        'sin_edn', public._nueva_sin_edn(n.fuente, n.cuenta, n.edn_id, n.anio, n.mes), 'motivo', n.motivo,
        'cuenta_edn', n.edn_id is not null, 'motivo_edn', n.motivo_edn,
        'interaccion', case when n.interaccion_fecha is not null then jsonb_build_object(
            'fecha', n.interaccion_fecha, 'quien', (select pf.nombre from public.perfiles pf where pf.id = n.edn_id)) end)
        order by n.cuenta desc, n.primera_compra, n.idcliente), '[]'::jsonb)
      from public._cuentas_nuevas_mes(v_anio, v_mes) n
      where (v_fte is null or n.fuente = v_fte)
        and (v_lista = 'todas' or v_lista = case when not n.cuenta then 'no_cuentan'
                                                  when public._nueva_sin_edn(n.fuente, n.cuenta, n.edn_id, n.anio, n.mes) then 'sin_edn' else 'cuentan' end)
        and (v_edn is null or public._edn_asignado(v_anio, v_mes, n.idcliente, n.abreviacion) = v_edn)
        and (not v_cred or (n.edn_id is not null and (v_edn is null or n.edn_id = v_edn))))
  );
end $function$;
revoke execute on function public.cuentas_nuevas_detalle(jsonb) from public, anon;
grant execute on function public.cuentas_nuevas_detalle(jsonb) to authenticated;

CREATE OR REPLACE FUNCTION public.controles_fuentes()
 RETURNS jsonb
 LANGUAGE sql
 STABLE SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
  select case when not (public.es_servicio() or coalesce(public.rol_actual() = 'admin', false)) then null else
    (select coalesce(jsonb_agg(jsonb_build_object('anio', anio, 'mes', mes, 'total', total, 'pilar', pilar,
              'F1', f1, 'F2', f2, 'F3', f3, 'OTROS', otros, 'max_fecha', max_fecha, 'cerrado', public._mes_cerrado(anio, mes)) order by anio, mes), '[]')
     from (select f.anio, f.mes, sum(f.unidades) as total,
                  sum(f.unidades) filter (where f.segmento = 'TYCMORS' and s.cuenta_meta) as pilar,
                  coalesce(sum(f.unidades) filter (where fuente = 'F1'), 0) as f1,
                  coalesce(sum(f.unidades) filter (where fuente = 'F2'), 0) as f2,
                  coalesce(sum(f.unidades) filter (where fuente = 'F3'), 0) as f3,
                  coalesce(sum(f.unidades) filter (where fuente = 'OTROS'), 0) as otros,
                  max(f.fecha) as max_fecha
           from public.v_ventas_fuente f left join public.subsegmentos s on s.subsegmento = f.subsegmento
           group by f.anio, f.mes) t) end
$function$;
revoke execute on function public.controles_fuentes() from public, anon;
grant execute on function public.controles_fuentes() to authenticated, service_role;

-- ---------------------------------------------------------------- cerrar y reabrir
create or replace function public._resumen_cierre(p_anio int, p_mes int)
returns jsonb
language sql stable security definer
set search_path = public, pg_temp
as $$
  with f as (select x.idcliente, x.fuente, x.unidades, x.fecha from public.v_ventas_fuente x where x.anio = p_anio and x.mes = p_mes),
  n as (select x.* from public._cuentas_nuevas_mes(p_anio, p_mes) x where x.cuenta)
  select jsonb_build_object(
    'F1', coalesce(sum(f.unidades) filter (where f.fuente = 'F1'), 0), 'F2', coalesce(sum(f.unidades) filter (where f.fuente = 'F2'), 0),
    'F3', coalesce(sum(f.unidades) filter (where f.fuente = 'F3'), 0), 'OTROS', coalesce(sum(f.unidades) filter (where f.fuente = 'OTROS'), 0),
    'total', coalesce(sum(f.unidades), 0), 'datos_al', max(f.fecha),
    'clientes', (select count(*) from (select 1 from f g group by g.idcliente having sum(g.unidades) > 0) t),
    'nuevas_con_edn', (select count(*) from n where n.edn_id is not null),
    'piezas_con_edn', (select coalesce(sum(n.piezas), 0) from n where n.edn_id is not null),
    'nuevas_sin_edn', (select count(*) from n where n.edn_id is null),
    'piezas_sin_edn', (select coalesce(sum(n.piezas), 0) from n where n.edn_id is null))
  from f
$$;
revoke execute on function public._resumen_cierre(int, int) from public, anon, authenticated;

create or replace function public._exigir_admin_cierre()
returns void
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
begin
  if public.rol_actual() is distinct from 'admin' then raise exception 'CRM: Solo el administrador cierra o reabre meses'; end if;
end $$;
revoke execute on function public._exigir_admin_cierre() from public, anon, authenticated;

-- Por qué no se puede cerrar un mes (null = sí se puede). Antes de fecha_corte_base no hay nada que congelar.
create or replace function public._impide_cierre(p_anio int, p_mes int)
returns text
language sql stable security definer
set search_path = public, pg_temp
as $$
  select case
    when p_anio is null or p_mes is null or p_mes not between 1 and 12 or p_anio not between 2020 and 2100 then 'Mes no válido'
    when public._mes_cerrado(p_anio, p_mes) then 'El mes ya está cerrado'
    when make_date(p_anio, p_mes, 1) < date_trunc('month', coalesce(public.config_fecha('fecha_corte_base'), date '2026-12-01')) then 'Se cierra desde el inicio de la medición (diciembre 2026)'
    when (make_date(p_anio, p_mes, 1) + interval '1 month')::date > public.hoy_negocio() then 'El mes aún no termina'
    when not exists (select 1 from public.ventas v where v.anio = p_anio and v.mes = p_mes) then 'El mes no tiene ventas cargadas' end
$$;
revoke execute on function public._impide_cierre(int, int) from public, anon, authenticated;

create or replace function public.cierre_previo(p_anio int, p_mes int)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
begin
  perform public._exigir_admin_cierre();
  if public._impide_cierre(p_anio, p_mes) = 'Mes no válido' then raise exception 'CRM: Mes no válido'; end if;
  return public._resumen_cierre(p_anio, p_mes) || jsonb_build_object('anio', p_anio, 'mes', p_mes, 'impide', public._impide_cierre(p_anio, p_mes),
    'ultimo_dia_habil', public.fecha_dia_habil(p_anio, p_mes, public.dias_habiles(p_anio, p_mes)));
end $$;
revoke execute on function public.cierre_previo(int, int) from public, anon;
grant execute on function public.cierre_previo(int, int) to authenticated;

create or replace function public.cerrar_mes(p_anio int, p_mes int)
returns jsonb
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  v_ini date;
  v_no  text;
  v_res jsonb;
begin
  perform public._exigir_admin_cierre();
  lock table public.cierres_mes in share row exclusive mode;  -- dos cierres a la vez: el segundo espera y ve el primero
  -- Nada de lo que decide la foto cambia mientras se toma: si no, una cuenta podría quedar con EDN y sus piezas en Otros.
  begin
    set local lock_timeout = '1s';  -- por tabla; la API corta a los 8 s
    lock table public.ventas, public.clientes, public.interacciones, public.cuentas, public.cuentas_base, public.edn_abreviacion, public.perfiles in share mode;
  exception when lock_not_available then
    raise exception 'CRM: Hay una carga o una captura en curso. Intenta cerrar el mes en un momento.';
  end;
  v_no := public._impide_cierre(p_anio, p_mes);
  if v_no is not null then raise exception 'CRM: %', v_no; end if;
  v_ini := make_date(p_anio, p_mes, 1);
  -- Queda "abierto" mientras se toma la foto: las lecturas de abajo son las vivas.
  insert into public.cierres_mes (anio, mes, estado) values (p_anio, p_mes, 'abierto') on conflict (anio, mes) do nothing;
  delete from public.cierres_ventas where anio = p_anio and mes = p_mes;
  delete from public.cierres_cuentas where anio = p_anio and mes = p_mes;
  with cr as materialized (  -- con dos créditos (recuperable otra vez), las piezas son del EDN del más reciente
    select distinct on (c.idcliente) c.idcliente, c.edn_id from public._creditos_edn() c where c.mes_credito <= v_ini
    order by c.idcliente, c.mes_credito desc)
  insert into public.cierres_ventas (anio, mes, fecha, idcliente, cliente, segmento, subsegmento, agrupador, familia, producto, sucursal,
                                     ejecutivo, zona, venta, utilidad_bruta, unidades, pilar, fuente, edn_credito)
  select v.anio, v.mes, v.fecha, v.idcliente, v.cliente, v.segmento, v.subsegmento, v.agrupador, v.familia, v.producto, v.sucursal,
         v.ejecutivo, v.zona, v.venta, v.utilidad_bruta, v.unidades, (coalesce(v.segmento, '') = 'TYCMORS' and coalesce(s.cuenta_meta, false)),
         case when f.fuente = 'F2' and v_ini >= public._f2_edn_desde() and cr.edn_id is null then 'OTROS' else f.fuente end,
         case when f.fuente in ('F2', 'F3') then cr.edn_id end
  from public.ventas v
  join public.v_ventas_fuente_d45 f on f.id = v.id and f.anio = p_anio and f.mes = p_mes
  left join public.subsegmentos s on s.subsegmento = v.subsegmento
  left join cr on cr.idcliente = v.idcliente
  where v.linea_negocio = 'LlantaCamion' and v.anio = p_anio and v.mes = p_mes;
  insert into public.cierres_cuentas (anio, mes, idcliente, tipo, fuente, sucursal, zona, subsegmento, piezas, primera_compra, ultima_previa, parque, id_crm, cliente, abreviacion, edn_id, interaccion_fecha, cuenta, motivo, motivo_edn, edn_asignado)
  select n.anio, n.mes, n.idcliente, n.tipo, n.fuente, n.sucursal, n.zona, n.subsegmento, n.piezas, n.primera_compra, n.ultima_previa, n.parque, n.id_crm, n.cliente, n.abreviacion, n.edn_id, n.interaccion_fecha, n.cuenta, n.motivo, n.motivo_edn, public.edn_de_abreviacion(n.abreviacion)
  from public._cuentas_nuevas_mes_vivo(p_anio, p_mes) n;
  update public.cierres_mes set estado = 'cerrado', cerrado_por = auth.uid(), cerrado_en = clock_timestamp(), reabierto_por = null, reabierto_en = null, motivo = null
  where anio = p_anio and mes = p_mes;
  v_res := public._resumen_cierre(p_anio, p_mes);
  insert into public.cierres_bitacora (anio, mes, accion, usuario_id, resumen) values (p_anio, p_mes, 'cerrar', auth.uid(), v_res);
  return v_res;
end $$;
revoke execute on function public.cerrar_mes(int, int) from public, anon;
grant execute on function public.cerrar_mes(int, int) to authenticated;

create or replace function public.reabrir_mes(p_anio int, p_mes int, p_motivo text)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare v_motivo text := nullif(regexp_replace(coalesce(p_motivo, ''), '^\s+|\s+$', '', 'g'), '');
begin
  perform public._exigir_admin_cierre();
  if v_motivo is null then raise exception 'CRM: Escribe el motivo para reabrir el mes'; end if;
  if length(v_motivo) > 500 then raise exception 'CRM: El motivo es demasiado largo (máximo 500 caracteres)'; end if;
  lock table public.cierres_mes in share row exclusive mode;
  if not coalesce(public._mes_cerrado(p_anio, p_mes), false) then raise exception 'CRM: El mes no está cerrado'; end if;
  -- El resumen de la foto que se borra queda en la bitácora.
  insert into public.cierres_bitacora (anio, mes, accion, usuario_id, motivo, resumen)
  values (p_anio, p_mes, 'reabrir', auth.uid(), v_motivo, public._resumen_cierre(p_anio, p_mes));
  update public.cierres_mes set estado = 'abierto', reabierto_por = auth.uid(), reabierto_en = now(), motivo = v_motivo
  where anio = p_anio and mes = p_mes;
  delete from public.cierres_ventas where anio = p_anio and mes = p_mes;
  delete from public.cierres_cuentas where anio = p_anio and mes = p_mes;
end $$;
revoke execute on function public.reabrir_mes(int, int, text) from public, anon;
grant execute on function public.reabrir_mes(int, int, text) to authenticated;

-- Admin: meses medidos y su estado. ventas_distintas = se cargaron ventas después de cerrar y ya no son las de la foto.
create or replace function public.cierres_lista()
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
begin
  perform public._exigir_admin_cierre();
  return (
    select coalesce(jsonb_agg(jsonb_build_object('anio', t.a, 'mes', t.m, 'estado', coalesce(c.estado, 'abierto'),
        'cerrado_en', c.cerrado_en, 'cerrado_por', (select p.nombre from public.perfiles p where p.id = c.cerrado_por),
        'reabierto_en', c.reabierto_en, 'reabierto_por', (select p.nombre from public.perfiles p where p.id = c.reabierto_por), 'motivo', c.motivo,
        'impide', public._impide_cierre(t.a, t.m),
        'ventas_distintas', c.estado = 'cerrado' and
          (select row(count(*), sum(v.unidades), sum(v.venta), sum(v.utilidad_bruta)) from public.ventas v where v.linea_negocio = 'LlantaCamion' and v.anio = t.a and v.mes = t.m)
          is distinct from (select row(count(*), sum(f.unidades), sum(f.venta), sum(f.utilidad_bruta)) from public.cierres_ventas f where f.anio = t.a and f.mes = t.m))
        order by t.a desc, t.m desc), '[]'::jsonb)
    from (select extract(year from g)::int as a, extract(month from g)::int as m
          from generate_series(date_trunc('month', coalesce(public.config_fecha('fecha_corte_base'), date '2026-12-01')),
                               date_trunc('month', (select max(x.fecha) from public.ventas x)), interval '1 month') g) t
    left join public.cierres_mes c on c.anio = t.a and c.mes = t.m);
end $$;
revoke execute on function public.cierres_lista() from public, anon;
grant execute on function public.cierres_lista() to authenticated;

-- ---------------------------------------------------------------- cargar ventas de un mes cerrado: avisa y pide confirmar
CREATE OR REPLACE FUNCTION public.carga_resumen(p_carga uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare c public.cargas_pendientes;
begin
  perform public._exigir_admin();
  c := public._carga_mia(p_carga);
  if c.tipo = 'ventas' then
    return jsonb_build_object('tipo', c.tipo, 'archivo', c.archivo,
      'renglones', (select count(*) from public.cargas_staging where carga = p_carga),
      'meses', (select coalesce(jsonb_agg(jsonb_build_object('anio', t.anio, 'mes', t.mes, 'renglones', t.renglones, 'al', t.al,
                   'piezas_lc', t.piezas_lc, 'piezas_pilar', t.piezas_pilar,
                   'ya_cargado', exists (select 1 from public.ventas v where v.anio = t.anio and v.mes = t.mes),
                   'cerrado', public._mes_cerrado(t.anio, t.mes))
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
end $function$;
revoke execute on function public.carga_resumen(uuid) from public, anon;
grant execute on function public.carga_resumen(uuid) to authenticated;

drop function if exists public.carga_confirmar_mes(uuid, int, int);
CREATE OR REPLACE FUNCTION public.carga_confirmar_mes(p_carga uuid, p_anio integer, p_mes integer, p_aceptar_cerrado boolean default false)
 RETURNS integer
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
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
  if public._mes_cerrado(p_anio, p_mes) and not coalesce(p_aceptar_cerrado, false) then
    raise exception 'CRM: %-% está cerrado: confirma que quieres cargar sus ventas. La foto no cambia hasta reabrirlo', p_anio, lpad(p_mes::text, 2, '0');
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
end $function$;
revoke execute on function public.carga_confirmar_mes(uuid, int, int, boolean) from public, anon;
grant execute on function public.carga_confirmar_mes(uuid, int, int, boolean) to authenticated;
