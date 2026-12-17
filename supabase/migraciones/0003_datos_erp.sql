-- 0003 · Datos cargados del ERP y de Evergreen (docs/modelo-datos.md §3).
-- Los carga scripts/cargar_datos.py con la llave service_role. Nadie los escribe desde la página.
-- Columna `zona` (clientes, ventas, ventas_hist_mensual, prospectos): la calcula recalcular_zonas()
-- desde el catálogo de sucursales (D-22) para que RLS y filtros por zona sean rápidos.

create extension if not exists pg_trgm with schema extensions;

create table if not exists public.clientes (
  id_crm            text primary key,
  cuenta            text,            -- = ventas.idcliente (D-26); NO es único
  cliente           text not null,
  rfc               text,
  agrupador         text,
  segmento          text,
  subsegmento       text,
  sucursal          text,
  asesor            text,
  abreviacion       text,
  status            text,
  direccion         text,
  colonia           text,
  cp                text,
  poblacion         text,
  parque_vehicular  numeric,
  camiones          numeric,
  potencial_mensual numeric(14, 2),
  venta_ult_mes     numeric(14, 2),
  venta_u365        numeric(14, 2),
  saldo_vigente     numeric(14, 2),  -- sensible (D-25): no se otorga a authenticated
  saldo_vencido     numeric(14, 2),  -- sensible (D-25)
  saldo_total       numeric(14, 2),  -- sensible (D-25)
  con_saldo_vencido boolean generated always as (coalesce(saldo_vencido, 0) > 0) stored,
  zona              text
);
create index if not exists clientes_cuenta_idx on public.clientes (cuenta);
create index if not exists clientes_zona_idx on public.clientes (zona);
create index if not exists clientes_subsegmento_idx on public.clientes (subsegmento);
create index if not exists clientes_sucursal_idx on public.clientes (sucursal);
create index if not exists clientes_cliente_trgm on public.clientes using gin (cliente extensions.gin_trgm_ops);
create index if not exists clientes_rfc_idx on public.clientes (rfc);

create table if not exists public.contactos_crm (
  sisflota_folio  text not null,
  cont_folio      text not null,
  cuenta          text,
  ciudad          text,
  descripcion     text,
  contacto        text,
  puesto          text,
  email           text,
  telefono        text,
  celular         text,
  nombre_generico boolean not null default false,
  primary key (sisflota_folio, cont_folio)
);
create index if not exists contactos_crm_cuenta_idx on public.contactos_crm (cuenta);
create index if not exists contactos_crm_contacto_trgm on public.contactos_crm using gin (contacto extensions.gin_trgm_ops);

create table if not exists public.cargas (
  id        bigint generated always as identity primary key,
  tabla     text not null,
  archivo   text,
  renglones int not null,
  usuario   text,
  entorno   text,
  fecha     timestamptz not null default now()
);

create table if not exists public.ventas (
  id             bigint generated always as identity primary key,
  fecha          date not null,
  anio           int not null,
  mes            int not null,
  idcliente      text not null,
  cliente        text,
  segmento       text,
  subsegmento    text,
  agrupador      text,
  linea_negocio  text,
  familia        text,
  producto       text,
  sucursal       text,
  ejecutivo      text,
  venta          numeric(14, 2),
  utilidad_bruta numeric(14, 2),  -- sensible (D-25): no se otorga a authenticated
  unidades       numeric(12, 2),
  zona           text,
  carga_id       bigint references public.cargas (id) on delete set null
);
create index if not exists ventas_idcliente_idx on public.ventas (idcliente);
create index if not exists ventas_anio_mes_idx on public.ventas (anio, mes);
create index if not exists ventas_subsegmento_idx on public.ventas (subsegmento);
create index if not exists ventas_sucursal_idx on public.ventas (sucursal);
create index if not exists ventas_zona_idx on public.ventas (zona);
create index if not exists ventas_fecha_idx on public.ventas (fecha);

create table if not exists public.ventas_hist_mensual (
  id             bigint generated always as identity primary key,
  idcliente      text,
  cliente        text,
  agrupador      text,
  subsegmento    text,
  linea_negocio  text,
  sucursal       text,
  ejecutivo      text,
  anio           int not null,
  mes            int not null,
  venta          numeric(14, 2),
  utilidad_bruta numeric(14, 2),  -- sensible (D-25)
  piezas         numeric(12, 2),
  ciudad         text,
  en_proyecto    boolean,
  zona           text
);
create index if not exists vhm_idcliente_idx on public.ventas_hist_mensual (idcliente, anio, mes);
create index if not exists vhm_anio_mes_idx on public.ventas_hist_mensual (anio, mes);

create table if not exists public.prospectos (
  id                   uuid primary key default gen_random_uuid(),
  empresa              text not null,
  razon_social         text,
  rfc                  text,
  ciudad               text,
  subsegmento_estimado text,
  lugar_top            int,
  en_top               boolean not null default false,
  tipo                 text,  -- Prospecto / Recuperación / Cliente activo
  idcliente            text,  -- si cruza con CRM (= clientes.cuenta)
  giro                 text,
  actividad            text,
  unidades             numeric,
  personal_ciudad      text,
  estados_presencia    text,
  municipio            text,
  direccion            text,
  telefono             text,
  correo               text,
  web                  text,
  fuente               text,
  confianza_cruce      text,
  nota                 text,
  origen               text not null default 'evergreen' check (origen in ('evergreen', 'salomon', 'edn')),
  zona                 text,
  creado_por           uuid references public.perfiles (id) on delete set null,
  creado_en            timestamptz not null default now()
);
create index if not exists prospectos_zona_idx on public.prospectos (zona);
create index if not exists prospectos_en_top_idx on public.prospectos (en_top, zona);
create index if not exists prospectos_idcliente_idx on public.prospectos (idcliente);
create index if not exists prospectos_empresa_trgm on public.prospectos using gin (empresa extensions.gin_trgm_ops);

alter table public.clientes            enable row level security;
alter table public.contactos_crm       enable row level security;
alter table public.cargas              enable row level security;
alter table public.ventas              enable row level security;
alter table public.ventas_hist_mensual enable row level security;
alter table public.prospectos          enable row level security;
