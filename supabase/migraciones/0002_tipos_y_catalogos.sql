-- 0002 · Tipos enumerados, perfiles y catálogos (docs/modelo-datos.md §1–2).
-- Idempotente. RLS y políticas en 0005_seguridad.sql (todas las tablas nacen con RLS activado aquí).

do $$
begin
  if not exists (select 1 from pg_type where typname = 'rol_usuario' and typnamespace = 'public'::regnamespace) then
    create type public.rol_usuario as enum ('admin', 'direccion', 'comercial', 'puente', 'negociacion', 'edn', 'coord_ca');
  end if;
  if not exists (select 1 from pg_type where typname = 'tipo_interaccion' and typnamespace = 'public'::regnamespace) then
    create type public.tipo_interaccion as enum ('presencial', 'whatsapp', 'llamada', 'reunion_linea');
  end if;
  if not exists (select 1 from pg_type where typname = 'resultado_interaccion' and typnamespace = 'public'::regnamespace) then
    create type public.resultado_interaccion as enum ('con_interlocutor_interesado', 'sin_contacto', 'sin_interes_por_ahora', 'pide_propuesta', 'no_le_interesa');
  end if;
  if not exists (select 1 from pg_type where typname = 'etapa_expediente' and typnamespace = 'public'::regnamespace) then
    create type public.etapa_expediente as enum ('por_tomar', 'presentacion', 'inteligencia', 'propuesta', 'conexion_ca', 'incorporado');
  end if;
  if not exists (select 1 from pg_type where typname = 'estado_expediente' and typnamespace = 'public'::regnamespace) then
    create type public.estado_expediente as enum ('activo', 'pausado', 'perdido');
  end if;
  if not exists (select 1 from pg_type where typname = 'resultado_presentacion' and typnamespace = 'public'::regnamespace) then
    create type public.resultado_presentacion as enum ('por_agendar', 'agendada', 'realizada', 'reagendar');
  end if;
  if not exists (select 1 from pg_type where typname = 'estatus_operacion' and typnamespace = 'public'::regnamespace) then
    create type public.estatus_operacion as enum ('cotizacion_enviada', 'en_negociacion', 'ganada', 'perdida');
  end if;
  if not exists (select 1 from pg_type where typname = 'validacion_ca' and typnamespace = 'public'::regnamespace) then
    create type public.validacion_ca as enum ('pendiente', 'aceptada', 'regresada');
  end if;
  if not exists (select 1 from pg_type where typname = 'estatus_credito' and typnamespace = 'public'::regnamespace) then
    create type public.estatus_credito as enum ('no_aplica_contado', 'documentos_solicitados', 'documentos_completos', 'en_revision', 'autorizado', 'rechazado');
  end if;
  if not exists (select 1 from pg_type where typname = 'estado_solicitud' and typnamespace = 'public'::regnamespace) then
    create type public.estado_solicitud as enum ('pendiente', 'corregido', 'rechazado');
  end if;
end $$;

-- Zonas (la FK a perfiles se agrega abajo, después de crear perfiles).
create table if not exists public.zonas (
  zona   text primary key,
  nombre text not null,
  edn_id uuid
);

create table if not exists public.perfiles (
  id                    uuid primary key references auth.users (id) on delete cascade,
  nombre                text not null,
  correo                text not null unique,
  rol                   public.rol_usuario not null,
  zona                  text references public.zonas (zona) on update cascade on delete set null,
  activo                boolean not null default true,
  debe_cambiar_password boolean not null default true,
  creado_en             timestamptz not null default now()
);
create index if not exists perfiles_rol_idx on public.perfiles (rol);

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'zonas_edn_id_fkey') then
    alter table public.zonas add constraint zonas_edn_id_fkey
      foreign key (edn_id) references public.perfiles (id) on delete set null;
  end if;
end $$;

create table if not exists public.sucursales (
  sucursal    text primary key,
  ciudad      text,
  en_proyecto boolean not null default false,
  zona        text references public.zonas (zona) on update cascade on delete set null
);
create index if not exists sucursales_zona_idx on public.sucursales (zona);

create table if not exists public.subsegmentos (
  subsegmento     text primary key,
  segmento        text not null default 'TYCMORS',
  cuenta_meta     boolean not null,
  abre_expediente boolean not null,
  orden           int not null,
  corto           text
);
insert into public.subsegmentos (subsegmento, segmento, cuenta_meta, abre_expediente, orden, corto) values
  ('MACRO TRANSPORTISTAS',          'TYCMORS', true,  true,  1, 'Macro'),
  ('GRANDES TRANSPORTISTAS',        'TYCMORS', true,  true,  2, 'Grande'),
  ('CUENTAS MEDIANAS O REGIONALES', 'TYCMORS', true,  true,  3, 'Cuenta mediana o regional'),
  ('MEDIANOS TRANSPORTISTAS',       'TYCMORS', true,  true,  4, 'Mediano'),
  ('PEQUEÑOS TRANSPORTISTAS',       'TYCMORS', false, false, 5, 'Pequeño'),
  ('HOMBRES CAMION',                'TYCMORS', false, false, 6, 'Hombre camión')
on conflict (subsegmento) do nothing;

create table if not exists public.productos (
  prod_abrev  text primary key,
  grupo       text,
  descripcion text,
  linea       text,
  tier        text,
  medida      text,
  posicion    text,
  servicio    text,
  tipo        text,
  marca       text,
  -- Mezcla de marca (D-24): Hankook, Goodyear y Económicas (todas las demás).
  mezcla      text generated always as (
    case
      when upper(coalesce(marca, '')) like '%HANKOOK%' then 'HANKOOK'
      when upper(coalesce(marca, '')) like '%GOODYEAR%' then 'GOODYEAR'
      else 'ECONOMICA'
    end) stored
);

create table if not exists public.metas (
  anio         int not null,
  mes          int not null check (mes between 1 and 12),
  llantas_meta int not null check (llantas_meta >= 0),
  primary key (anio, mes)
);
-- Semilla 2027 (D-20): ene–mar 7,000; abr 7,500; may 8,000; jun 8,500; jul–dic 9,000.
insert into public.metas (anio, mes, llantas_meta) values
  (2027, 1, 7000), (2027, 2, 7000), (2027, 3, 7000), (2027, 4, 7500), (2027, 5, 8000), (2027, 6, 8500),
  (2027, 7, 9000), (2027, 8, 9000), (2027, 9, 9000), (2027, 10, 9000), (2027, 11, 9000), (2027, 12, 9000)
on conflict (anio, mes) do nothing;

alter table public.zonas        enable row level security;
alter table public.perfiles     enable row level security;
alter table public.sucursales   enable row level security;
alter table public.subsegmentos enable row level security;
alter table public.productos    enable row level security;
alter table public.metas        enable row level security;
