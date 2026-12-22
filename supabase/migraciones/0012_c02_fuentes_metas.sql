-- 0012 · C02-E1: REGIONES, Crédito Express, configuración, días hábiles, cuentas base, 3 fuentes y metas.
-- D-39 a D-50, D-57, D-59, D-61. Idempotente. Toda tabla nueva nace con RLS y sus políticas aquí mismo.

-- Nuevo estatus de la bitácora de crédito (D-57). Solo se usa dentro de funciones (no en esta transacción).
alter type public.estatus_credito add value if not exists 'documentacion_entregada_cartera';

-- ---------------------------------------------------------------- catálogos y configuración
-- REGIONES (D-61): catálogo oficial de plazas. `zona` es la zona comercial del archivo REGIONES, distinta
-- de la zona del EDN (D-22), que sigue en sucursales.zona.
create table if not exists public.regiones (
  sucursal text primary key,
  region   text not null,
  zona     text,
  plaza    text not null
);
create index if not exists regiones_plaza_idx on public.regiones (plaza);
create index if not exists regiones_region_idx on public.regiones (region);

create table if not exists public.configuracion (
  clave       text primary key,
  valor       text not null,
  descripcion text
);
insert into public.configuracion (clave, valor, descripcion) values
  ('margen_objetivo', '0.11', 'Margen bruto objetivo (D-42)'),
  ('llantas_por_camion_anio', '10', 'Llantas de camión por camión al año para el potencial (D-50)'),
  ('fecha_corte_base', '2026-12-01', 'Las cuentas base son las que compraron Llanta Camión en los 12 meses antes de esta fecha (D-45, D-46)'),
  ('meta_base_plan', '5500', 'Base del plan: el incremento del mes es la meta total menos este número (D-47)'),
  ('reparto_f1', '1200', 'Reparto del incremento para F1 · Más venta en cuentas base (D-47)'),
  ('reparto_f2', '1300', 'Reparto del incremento para F2 · Cuentas nuevas TYCMOR (D-47)'),
  ('reparto_f3', '1000', 'Reparto del incremento para F3 · Plazas nuevas (D-47)'),
  ('cuentas_f2_mes', '15', 'Meta de cuentas nuevas F2 al mes (D-47)'),
  ('cuentas_edn_mes', '3', 'Meta de cuentas nuevas por EDN al mes (D-48)'),
  ('edn_reparto', '5', 'Número de EDN entre los que se reparte la meta de piezas F2 (D-48)')
on conflict (clave) do nothing;

create table if not exists public.dias_inhabiles (
  fecha  date primary key,
  motivo text not null
);
-- D-40: 25 y 31 dic 2026 y los días de descanso obligatorio de 2027 (art. 74 LFT). Editables por admin.
insert into public.dias_inhabiles (fecha, motivo) values
  ('2026-12-25', 'Navidad'), ('2026-12-31', 'Fin de año'),
  ('2027-01-01', 'Año Nuevo'), ('2027-02-01', 'Día de la Constitución'), ('2027-03-15', 'Natalicio de Benito Juárez'),
  ('2027-05-01', 'Día del Trabajo'), ('2027-09-16', 'Día de la Independencia'), ('2027-11-15', 'Día de la Revolución'),
  ('2027-12-25', 'Navidad')
on conflict (fecha) do nothing;

-- D-39: diciembre 2026 es el primer mes medido y usa la meta de enero 2027.
insert into public.metas (anio, mes, llantas_meta) values (2026, 12, 7000) on conflict (anio, mes) do nothing;

-- ---------------------------------------------------------------- Crédito Express (D-57)
create table if not exists public.credito_express (
  idcliente   text primary key,   -- = clientes.cuenta = ventas.idcliente
  cliente     text,
  tipo        text,
  plazo       text,
  limite      numeric(14, 2),     -- sensible (D-25)
  saldo       numeric(14, 2),     -- sensible (D-25)
  vencido     numeric(14, 2),     -- sensible (D-25)
  fecha_lista date not null,
  archivo     text
);
-- Las entregas de documentación sobreviven a las cargas (la lista se reemplaza completa).
create table if not exists public.credito_express_entregas (
  id         bigint generated always as identity primary key,
  idcliente  text not null,
  usuario_id uuid not null references public.perfiles (id),
  fecha      timestamptz not null default now(),
  comentario text
);
create index if not exists cee_idcliente_idx on public.credito_express_entregas (idcliente, fecha desc);

-- ---------------------------------------------------------------- cuentas base y metas (D-45 a D-48)
create table if not exists public.cuentas_base (
  idcliente        text primary key,
  segmento         text,
  piezas_total     numeric(12, 2) not null default 0,  -- solo con ventas diarias del periodo
  piezas_prom      numeric(12, 2) not null default 0,  -- piezas_total ÷ meses del periodo con ventas diarias
  meses_con_compra int not null default 0,
  origen           text not null default 'ventas' check (origen in ('ventas', 'historico')),
  congelada_en     timestamptz not null default now()
);

-- Bases mensuales calculadas al congelar: TOTAL, F1, F3 y SUB:<subsegmento>.
create table if not exists public.bases_mensuales (
  clave  text primary key,
  piezas numeric(12, 2) not null,
  meses  int not null
);

create table if not exists public.metas_fuente (
  anio       int not null,
  mes        int not null check (mes between 1 and 12),
  fuente     text not null check (fuente in ('F1', 'F2', 'F3')),
  piezas     int not null check (piezas >= 0),
  clientes   int check (clientes >= 0),         -- solo F2 tiene meta de cuentas (D-43, D-47)
  base       numeric(12, 2),
  incremento int,
  primary key (anio, mes, fuente)
);

create table if not exists public.metas_detalle (
  anio    int not null,
  mes     int not null check (mes between 1 and 12),
  tipo    text not null check (tipo in ('edn', 'subsegmento')),
  clave   text not null,   -- zona del EDN o subsegmento
  piezas  int check (piezas >= 0),
  cuentas int check (cuentas >= 0),
  primary key (anio, mes, tipo, clave)
);

-- Potencial (D-50): lo llena recalcular_potencial() en cada carga.
alter table public.clientes add column if not exists potencial_llantas_mes numeric(10, 1);
alter table public.clientes add column if not exists participacion numeric(8, 3);

-- ---------------------------------------------------------------- RLS y privilegios
alter table public.regiones                 enable row level security;
alter table public.configuracion            enable row level security;
alter table public.dias_inhabiles           enable row level security;
alter table public.credito_express          enable row level security;
alter table public.credito_express_entregas enable row level security;
alter table public.cuentas_base             enable row level security;
alter table public.bases_mensuales          enable row level security;
alter table public.metas_fuente             enable row level security;
alter table public.metas_detalle            enable row level security;

-- Privilegios explícitos (los proyectos nuevos no dan nada por omisión; los viejos dan de más).
revoke all on public.regiones, public.configuracion, public.dias_inhabiles, public.credito_express,
  public.credito_express_entregas, public.cuentas_base, public.bases_mensuales, public.metas_fuente,
  public.metas_detalle from anon, authenticated;
grant select, insert, update, delete on public.regiones, public.configuracion, public.dias_inhabiles,
  public.metas_fuente, public.metas_detalle to authenticated;   -- RLS: escribe solo admin
grant select on public.bases_mensuales, public.credito_express_entregas to authenticated;
grant select (idcliente) on public.cuentas_base to authenticated;  -- los promedios solo por funciones
grant select on public.credito_express to authenticated;           -- RLS: solo roles con margen
grant all on public.regiones, public.configuracion, public.dias_inhabiles, public.credito_express,
  public.credito_express_entregas, public.cuentas_base, public.bases_mensuales, public.metas_fuente,
  public.metas_detalle to service_role;
grant usage, select on all sequences in schema public to service_role;
grant select (potencial_llantas_mes, participacion) on public.clientes to authenticated;

do $$
declare t text;
begin
  foreach t in array array['regiones', 'dias_inhabiles', 'metas_fuente', 'metas_detalle', 'bases_mensuales'] loop
    execute format('drop policy if exists %1$s_leer on public.%1$s', t);
    execute format('create policy %1$s_leer on public.%1$s for select to authenticated
                    using ((select public.rol_actual()) is not null)', t);
  end loop;
  foreach t in array array['regiones', 'configuracion', 'dias_inhabiles', 'metas_fuente', 'metas_detalle'] loop
    execute format('drop policy if exists %1$s_admin on public.%1$s', t);
    execute format('create policy %1$s_admin on public.%1$s for all to authenticated
                    using ((select public.rol_actual()) = ''admin'') with check ((select public.rol_actual()) = ''admin'')', t);
  end loop;
end $$;

-- El margen objetivo solo lo leen los roles con margen (D-25).
drop policy if exists configuracion_leer on public.configuracion;
create policy configuracion_leer on public.configuracion for select to authenticated
  using ((select public.rol_actual()) is not null
         and (clave <> 'margen_objetivo' or (select public.rol_actual()) in ('admin', 'direccion', 'comercial', 'puente')));

drop policy if exists cuentas_base_leer on public.cuentas_base;
create policy cuentas_base_leer on public.cuentas_base for select to authenticated
  using ((select public.rol_actual()) is not null);

-- Crédito Express trae saldos: solo roles con margen (D-25). Los demás reciben la bandera por funciones.
drop policy if exists credito_express_leer on public.credito_express;
create policy credito_express_leer on public.credito_express for select to authenticated
  using ((select public.rol_actual()) in ('admin', 'direccion', 'comercial', 'puente'));

drop policy if exists cee_leer on public.credito_express_entregas;
create policy cee_leer on public.credito_express_entregas for select to authenticated
  using ((select public.rol_actual()) in ('admin', 'direccion', 'comercial', 'puente')
         or ((select public.rol_actual()) = 'edn'
             and exists (select 1 from public.clientes c where c.cuenta = credito_express_entregas.idcliente
                         and c.zona = (select public.zona_actual()))));

-- ---------------------------------------------------------------- funciones auxiliares
create or replace function public.config_num(p_clave text)
returns numeric
language sql stable security invoker
set search_path = public, pg_temp
as $$ select nullif(trim(valor), '')::numeric from public.configuracion where clave = p_clave $$;

create or replace function public.config_fecha(p_clave text)
returns date
language sql stable security invoker
set search_path = public, pg_temp
as $$ select nullif(trim(valor), '')::date from public.configuracion where clave = p_clave $$;

-- Mezcla de marca por la familia de la venta (D-59).
-- Sin search_path a propósito (igual que en 0018): no lee tablas ni es SECURITY DEFINER, y así Postgres la mete en
-- el plan en vez de llamarla por renglón.
create or replace function public.mezcla_familia(p_familia text)
returns text
language sql immutable parallel safe
as $$
  select case when upper(coalesce(p_familia, '')) like '%HANKOOK%' then 'HANKOOK'
              when upper(coalesce(p_familia, '')) like '%GOODYEAR%' then 'GOODYEAR'
              else 'ECONOMICA' end
$$;

-- Días hábiles (D-40): lunes a sábado, menos los de dias_inhabiles. p_hasta corta el conteo (inclusive).
create or replace function public.dias_habiles(p_anio int, p_mes int, p_hasta date default null)
returns int
language sql stable security invoker
set search_path = public, pg_temp
as $$
  select count(*)::int
  from generate_series(make_date(p_anio, p_mes, 1),
                       least((make_date(p_anio, p_mes, 1) + interval '1 month - 1 day')::date,
                             coalesce(p_hasta, (make_date(p_anio, p_mes, 1) + interval '1 month - 1 day')::date)),
                       interval '1 day') d
  where extract(isodow from d) <> 7
    and not exists (select 1 from public.dias_inhabiles i where i.fecha = d::date)
$$;

revoke execute on function public.config_num(text) from public, anon;
revoke execute on function public.config_fecha(text) from public, anon;
revoke execute on function public.mezcla_familia(text) from public, anon;
revoke execute on function public.dias_habiles(int, int, date) from public, anon;
grant execute on function public.config_num(text) to authenticated, service_role;
grant execute on function public.config_fecha(text) to authenticated, service_role;
grant execute on function public.mezcla_familia(text) to authenticated, service_role;
grant execute on function public.dias_habiles(int, int, date) to authenticated, service_role;

-- ---------------------------------------------------------------- clasificación por fuente (D-45)
-- La regla vive en una sola función: la usan la vista y el tablero (que lee ventas directo por rendimiento, 0018).
-- Sin search_path ni SECURITY DEFINER para que Postgres la meta dentro del plan (no lee tablas).
create or replace function public.fuente_venta(p_segmento text, p_region text, p_es_base boolean, p_cuenta_meta boolean)
returns text
language sql immutable parallel safe
as $$
  select case when p_segmento = 'TYCMORS' and upper(trim(p_region)) in ('ORIENTE', 'GUADALAJARA') then 'F3'
              when p_es_base then 'F1'
              when p_segmento = 'TYCMORS' and coalesce(p_cuenta_meta, false) then 'F2'
              else 'OTROS' end
$$;
revoke execute on function public.fuente_venta(text, text, boolean, boolean) from public, anon;
grant execute on function public.fuente_venta(text, text, boolean, boolean) to authenticated, service_role;

-- Cada renglón de Llanta Camión cae en una sola fuente. security_invoker: el EDN solo ve su zona (RLS de ventas).
create or replace view public.v_ventas_fuente with (security_invoker = true) as
  select v.id, v.fecha, v.anio, v.mes, v.idcliente, v.segmento, v.subsegmento, v.sucursal, v.zona, v.familia,
         coalesce(v.unidades, 0) as unidades, coalesce(v.venta, 0) as venta,
         public.fuente_venta(v.segmento, r.region, cb.idcliente is not null, s.cuenta_meta) as fuente,
         public.mezcla_familia(v.familia) as mezcla,
         r.plaza, r.region
  from public.ventas v
  left join public.regiones r on r.sucursal = v.sucursal
  left join public.cuentas_base cb on cb.idcliente = v.idcliente
  left join public.subsegmentos s on s.subsegmento = v.subsegmento
  where v.linea_negocio = 'LlantaCamion';
revoke all on public.v_ventas_fuente from anon;
grant select on public.v_ventas_fuente to authenticated, service_role;

-- ---------------------------------------------------------------- congelar la base (D-46)
-- Solo admin o la carga inicial (cuando la tabla está vacía). La carga NO la recalcula sola.
create or replace function public.congelar_base()
returns jsonb
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  v_corte date := coalesce(public.config_fecha('fecha_corte_base'), date '2026-12-01');
  v_desde date;
  v_meses int;
  v_lista text;
  v_res   jsonb;
begin
  if not (public.es_servicio() or coalesce(public.rol_actual() = 'admin', false)) then
    raise exception 'CRM: solo el administrador congela las cuentas base';
  end if;
  v_desde := (v_corte - interval '12 months')::date;
  select count(*), string_agg(to_char(make_date(anio, mes, 1), 'YYYY-MM'), ',' order by anio, mes)
    into v_meses, v_lista
  from (select distinct anio, mes from public.ventas where fecha >= v_desde and fecha < v_corte) m;
  if coalesce(v_meses, 0) = 0 then
    raise exception 'CRM: no hay ventas diarias entre % y %: no se puede congelar la base', v_desde, v_corte - 1;
  end if;

  delete from public.cuentas_base where true;
  -- Con ventas diarias del periodo (cualquier segmento).
  insert into public.cuentas_base (idcliente, segmento, piezas_total, piezas_prom, meses_con_compra, origen, congelada_en)
  select v.idcliente, min(v.segmento), sum(coalesce(v.unidades, 0)), round(sum(coalesce(v.unidades, 0)) / v_meses, 2),
         count(distinct (v.anio, v.mes)) filter (where v.unidades > 0), 'ventas', now()
  from public.ventas v
  where v.linea_negocio = 'LlantaCamion' and v.fecha >= v_desde and v.fecha < v_corte
  group by v.idcliente
  having sum(coalesce(v.unidades, 0)) > 0;
  -- Meses del periodo que solo están en el histórico mensual (universo Pilar 1): cuentan para pertenecer.
  insert into public.cuentas_base (idcliente, segmento, piezas_total, piezas_prom, meses_con_compra, origen, congelada_en)
  select h.idcliente, 'TYCMORS', 0, 0, count(distinct (h.anio, h.mes)), 'historico', now()
  from public.ventas_hist_mensual h
  where h.linea_negocio = 'LlantaCamion' and h.idcliente is not null
    and make_date(h.anio, h.mes, 1) >= v_desde and make_date(h.anio, h.mes, 1) < v_corte
    and not exists (select 1 from public.ventas v where v.anio = h.anio and v.mes = h.mes)
  group by h.idcliente
  having sum(coalesce(h.piezas, 0)) > 0  -- T-11: piezas netas del periodo
  on conflict (idcliente) do nothing;

  -- Bases mensuales con ventas diarias del periodo (provisional mientras falten meses).
  delete from public.bases_mensuales where true;
  insert into public.bases_mensuales (clave, piezas, meses)
  select 'TOTAL', round(coalesce(sum(unidades), 0) / v_meses, 2), v_meses
  from public.v_ventas_fuente where fecha >= v_desde and fecha < v_corte
  union all
  select 'F1', round(coalesce(sum(unidades) filter (where fuente = 'F1'), 0) / v_meses, 2), v_meses
  from public.v_ventas_fuente where fecha >= v_desde and fecha < v_corte
  union all
  select 'F3', round(coalesce(sum(unidades) filter (where fuente = 'F3'), 0) / v_meses, 2), v_meses
  from public.v_ventas_fuente where fecha >= v_desde and fecha < v_corte
  union all
  select 'SUB:' || s.subsegmento,
         round(coalesce((select sum(f.unidades) from public.v_ventas_fuente f
                         where f.fecha >= v_desde and f.fecha < v_corte and f.segmento = 'TYCMORS'
                           and f.subsegmento = s.subsegmento), 0) / v_meses, 2), v_meses
  from public.subsegmentos s where s.cuenta_meta;

  insert into public.configuracion (clave, valor, descripcion) values
    ('base_meses', v_lista, 'Meses con ventas diarias usados al congelar la base (12 = completa)'),
    ('base_congelada_en', now()::text, 'Cuándo se congeló la base')
  on conflict (clave) do update set valor = excluded.valor;

  -- T-14: congelar no regenera metas; después admin corre generar_metas(true) (borra lo editado).

  select jsonb_build_object('cuentas', (select count(*) from public.cuentas_base),
           'cuentas_historico', (select count(*) from public.cuentas_base where origen = 'historico'),
           'meses', v_meses, 'lista_meses', v_lista,
           'bases', (select jsonb_object_agg(clave, piezas) from public.bases_mensuales))
    into v_res;
  return v_res;
end $$;

-- Metas por fuente (D-47) y detalle por EDN y subsegmento (D-48). Sin reemplazar: solo agrega las que faltan.
create or replace function public.generar_metas(p_reemplazar boolean default false)
returns int
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  m        record;
  v_inc    numeric;
  v_rep    numeric := public.config_num('reparto_f1') + public.config_num('reparto_f2') + public.config_num('reparto_f3');
  v_f1b    numeric := coalesce((select piezas from public.bases_mensuales where clave = 'F1'), 0);
  v_f3b    numeric := coalesce((select piezas from public.bases_mensuales where clave = 'F3'), 0);
  v_totb   numeric := (select piezas from public.bases_mensuales where clave = 'TOTAL');
  v_i1 int; v_i2 int; v_i3 int;
  n        int := 0;
begin
  if not (public.es_servicio() or coalesce(public.rol_actual() = 'admin', false)) then
    raise exception 'CRM: solo el administrador genera metas';
  end if;
  if coalesce(v_rep, 0) <= 0 or coalesce(public.config_num('edn_reparto'), 0) <= 0 then
    raise exception 'CRM: revisa la configuración: reparto_f1/f2/f3 y edn_reparto deben ser mayores que cero';
  end if;
  if p_reemplazar then
    delete from public.metas_fuente where (anio, mes) >= (2026, 12);
    delete from public.metas_detalle where (anio, mes) >= (2026, 12);
  end if;
  for m in select anio, mes, llantas_meta from public.metas where (anio, mes) >= (2026, 12) order by anio, mes loop
    v_inc := greatest(m.llantas_meta - public.config_num('meta_base_plan'), 0);
    v_i1 := round(v_inc * public.config_num('reparto_f1') / v_rep);
    v_i2 := round(v_inc * public.config_num('reparto_f2') / v_rep);
    v_i3 := round(v_inc * public.config_num('reparto_f3') / v_rep);
    insert into public.metas_fuente (anio, mes, fuente, piezas, clientes, base, incremento) values
      (m.anio, m.mes, 'F1', round(v_f1b) + v_i1, null, v_f1b, v_i1),
      (m.anio, m.mes, 'F2', v_i2, public.config_num('cuentas_f2_mes')::int, 0, v_i2),
      (m.anio, m.mes, 'F3', round(v_f3b) + v_i3, null, v_f3b, v_i3)
    on conflict (anio, mes, fuente) do nothing;
    insert into public.metas_detalle (anio, mes, tipo, clave, piezas, cuentas)
    select m.anio, m.mes, 'edn', z.zona, round(v_i2 / public.config_num('edn_reparto')), public.config_num('cuentas_edn_mes')::int
    from public.zonas z
    on conflict (anio, mes, tipo, clave) do nothing;
    if v_totb > 0 then
      insert into public.metas_detalle (anio, mes, tipo, clave, piezas, cuentas)
      select m.anio, m.mes, 'subsegmento', s.subsegmento,
             round(b.piezas * m.llantas_meta / v_totb), null
      from public.subsegmentos s join public.bases_mensuales b on b.clave = 'SUB:' || s.subsegmento
      where s.cuenta_meta
      on conflict (anio, mes, tipo, clave) do nothing;
    end if;
    n := n + 1;
  end loop;
  return n;
end $$;

-- Potencial y participación (D-50). Participación = promedio mensual de piezas LC de los últimos 3 meses
-- con ventas diarias ÷ potencial. Lo llama cada carga de clientes o ventas (T-15).
create or replace function public.recalcular_potencial()
returns int
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  v_factor numeric := coalesce(public.config_num('llantas_por_camion_anio'), 10);
  n        int;
begin
  if not (public.es_servicio() or coalesce(public.rol_actual() = 'admin', false)) then
    raise exception 'CRM: solo el administrador recalcula el potencial';
  end if;
  create temp table if not exists _m3 (anio int, mes int) on commit drop;
  truncate pg_temp._m3;
  -- T-15: los 3 últimos meses que hay en ventas (en general, no por cliente).
  insert into pg_temp._m3
  select anio, mes from (select distinct anio, mes from public.ventas) m order by anio desc, mes desc limit 3;

  with p as (
    select v.idcliente, sum(coalesce(v.unidades, 0)) / greatest((select count(*) from pg_temp._m3), 1) as prom
    from public.ventas v join pg_temp._m3 m on m.anio = v.anio and m.mes = v.mes
    where v.linea_negocio = 'LlantaCamion'
    group by v.idcliente)
  update public.clientes c set
    potencial_llantas_mes = case when coalesce(c.camiones, 0) > 0 then round(c.camiones * v_factor / 12, 1) end,
    participacion = case when coalesce(c.camiones, 0) > 0
                         then round(coalesce(p.prom, 0) / (c.camiones * v_factor / 12), 3) end
  from (select c2.id_crm, p.prom from public.clientes c2 left join p on p.idcliente = c2.cuenta) p
  where p.id_crm = c.id_crm;
  get diagnostics n = row_count;
  return n;
end $$;

-- Controles de la carga (D-60): piezas de Llanta Camión por mes, total, Pilar 1 y por fuente.
create or replace function public.controles_fuentes()
returns jsonb
language sql stable security definer
set search_path = public, pg_temp
as $$
  select case when not (public.es_servicio() or coalesce(public.rol_actual() = 'admin', false)) then null else
    (select coalesce(jsonb_agg(jsonb_build_object('anio', anio, 'mes', mes, 'total', total, 'pilar', pilar,
              'F1', f1, 'F2', f2, 'F3', f3, 'OTROS', otros, 'max_fecha', max_fecha) order by anio, mes), '[]')
     from (select f.anio, f.mes, sum(f.unidades) as total,
                  sum(f.unidades) filter (where f.segmento = 'TYCMORS' and s.cuenta_meta) as pilar,
                  coalesce(sum(f.unidades) filter (where fuente = 'F1'), 0) as f1,
                  coalesce(sum(f.unidades) filter (where fuente = 'F2'), 0) as f2,
                  coalesce(sum(f.unidades) filter (where fuente = 'F3'), 0) as f3,
                  coalesce(sum(f.unidades) filter (where fuente = 'OTROS'), 0) as otros,
                  max(f.fecha) as max_fecha
           from public.v_ventas_fuente f left join public.subsegmentos s on s.subsegmento = f.subsegmento
           group by f.anio, f.mes) t) end
$$;

do $$
declare f text;
begin
  foreach f in array array['public.congelar_base()', 'public.generar_metas(boolean)', 'public.recalcular_potencial()',
                           'public.controles_fuentes()'] loop
    execute format('revoke execute on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated, service_role', f);
  end loop;
end $$;

-- Validación del factor de llantas por camión al año (D-50): para clientes TYCMORS con camiones y compra de
-- Llanta Camión en al menos 9 de los 12 meses previos al corte, distribución de piezas al año ÷ camiones.
-- Mes a mes manda la venta diaria; si el mes no está en ventas, el histórico mensual. Solo admin o servicio.
create or replace function public.validar_factor_camion()
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_corte date := coalesce(public.config_fecha('fecha_corte_base'), date '2026-12-01');
  v_ini   date := (v_corte - interval '12 months')::date;
  v_res   jsonb;
begin
  if not (public.es_servicio() or coalesce(public.rol_actual() = 'admin', false)) then
    raise exception 'CRM: solo el administrador valida el factor';
  end if;
  with mensual as (
    select v.idcliente, v.anio, v.mes, sum(v.unidades) as piezas from public.ventas v
    where v.linea_negocio = 'LlantaCamion' and v.fecha >= v_ini and v.fecha < v_corte group by 1, 2, 3
    union all
    select h.idcliente, h.anio, h.mes, sum(h.piezas) from public.ventas_hist_mensual h
    where h.linea_negocio = 'LlantaCamion' and h.idcliente is not null
      and make_date(h.anio, h.mes, 1) >= v_ini and make_date(h.anio, h.mes, 1) < v_corte
      and not exists (select 1 from public.ventas v where v.anio = h.anio and v.mes = h.mes)
    group by 1, 2, 3),
  anual as (
    select m.idcliente, sum(m.piezas) as piezas, count(*) filter (where m.piezas > 0) as meses
    from mensual m group by 1),
  fac as (
    select a.idcliente, a.piezas / c.camiones as factor
    from anual a join lateral (select max(c2.camiones) as camiones from public.clientes c2   -- mismo criterio que recalcular_potencial
                               where c2.cuenta = a.idcliente and c2.segmento = 'TYCMORS') c on true
    where a.meses >= 9 and c.camiones > 0 and a.piezas > 0)
  select jsonb_build_object(
    'desde', v_ini, 'hasta', (v_corte - 1), 'clientes', count(*),
    'p10', round(percentile_cont(0.10) within group (order by factor)::numeric, 1),
    'p25', round(percentile_cont(0.25) within group (order by factor)::numeric, 1),
    'mediana', round(percentile_cont(0.50) within group (order by factor)::numeric, 1),
    'p75', round(percentile_cont(0.75) within group (order by factor)::numeric, 1),
    'p90', round(percentile_cont(0.90) within group (order by factor)::numeric, 1),
    'factor_configurado', public.config_num('llantas_por_camion_anio'))
  into v_res from fac;
  return v_res;
end $$;
revoke execute on function public.validar_factor_camion() from public, anon;
grant execute on function public.validar_factor_camion() to authenticated, service_role;
