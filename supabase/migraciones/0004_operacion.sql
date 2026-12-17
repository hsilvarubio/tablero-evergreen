-- 0004 · Tablas de operación (docs/modelo-datos.md §4).
-- Todas las escrituras de cuentas, interacciones y expedientes pasan por funciones RPC
-- (0007 en adelante) que validan rol y dejan evento.

create table if not exists public.cuentas (
  id           uuid primary key default gen_random_uuid(),
  id_crm       text unique,
  prospecto_id uuid unique,
  nombre       text not null,
  subsegmento  text references public.subsegmentos (subsegmento) on update cascade,
  unidades     numeric,
  ciudad       text,
  sucursal     text,
  zona         text references public.zonas (zona) on update cascade on delete set null,
  edn_id       uuid references public.perfiles (id) on delete set null,
  creado_por   uuid references public.perfiles (id) on delete set null,
  creado_en    timestamptz not null default now(),
  check (id_crm is not null or prospecto_id is not null)
);
create index if not exists cuentas_edn_idx on public.cuentas (edn_id);
create index if not exists cuentas_zona_idx on public.cuentas (zona);

create table if not exists public.interacciones (
  id                    uuid primary key default gen_random_uuid(),
  cuenta_id             uuid not null references public.cuentas (id) on delete cascade,
  usuario_id            uuid not null references public.perfiles (id),
  fecha                 date not null default current_date,
  tipo                  public.tipo_interaccion not null,
  resultado             public.resultado_interaccion not null,
  contacto_nombre       text,
  contacto_puesto       text,
  contacto_medio        text,
  siguiente_paso        text,
  siguiente_fecha       date,
  nota                  text,
  marca_primer_contacto boolean not null default false,
  creado_en             timestamptz not null default now()
);
create index if not exists interacciones_cuenta_idx on public.interacciones (cuenta_id, fecha desc);
create index if not exists interacciones_usuario_idx on public.interacciones (usuario_id, fecha desc);

create table if not exists public.expedientes (
  id                      uuid primary key default gen_random_uuid(),
  cuenta_id               uuid not null unique references public.cuentas (id) on delete cascade,
  edn_id                  uuid references public.perfiles (id) on delete set null,
  responsable_id          uuid references public.perfiles (id) on delete set null,
  etapa                   public.etapa_expediente not null default 'por_tomar',
  estado                  public.estado_expediente not null default 'activo',
  motivo_estado           text,
  fecha_etapa             timestamptz not null default now(),
  primer_contacto_en      date,
  -- Presentación
  pres_medio              public.tipo_interaccion,
  pres_fecha              date,
  pres_resultado          public.resultado_presentacion,
  -- Inteligencia
  int_decide_nombre       text,
  int_decide_puesto       text,
  int_decide_contacto     text,
  int_consumo_mes         int check (int_consumo_mes >= 0),
  int_compra_a            text,
  int_condiciones         text,
  -- Propuesta
  prop_volumen_mes        int check (prop_volumen_mes >= 0),
  prop_precio_condiciones text,
  prop_credito_monto      numeric(14, 2),
  prop_credito_dias       int,
  prop_guia               text,
  prop_estatus            public.estatus_operacion,
  prop_estatus_en         timestamptz,
  -- Conexión CA
  ca_ejecutivo            text,
  ca_id_crm               text,
  ca_quien_pide           text,
  ca_quien_paga           text,
  ca_entregado_en         timestamptz,
  ca_validacion           public.validacion_ca,
  ca_validado_por         uuid references public.perfiles (id) on delete set null,
  ca_validado_en          timestamptz,
  ca_motivo_regreso       text,
  -- Calculados por actualizar_incorporacion()
  primera_compra          date,
  meses_con_compra        int not null default 0,
  incorporado_en          timestamptz,
  creado_en               timestamptz not null default now(),
  actualizado_en          timestamptz not null default now()
);
create index if not exists expedientes_etapa_idx on public.expedientes (etapa, estado);
create index if not exists expedientes_edn_idx on public.expedientes (edn_id);

create table if not exists public.expediente_eventos (
  id            bigint generated always as identity primary key,
  expediente_id uuid not null references public.expedientes (id) on delete cascade,
  evento        text not null,
  de            text,
  a             text,
  usuario_id    uuid references public.perfiles (id) on delete set null,
  fecha         timestamptz not null default now(),
  detalle       text
);
create index if not exists expediente_eventos_exp_idx on public.expediente_eventos (expediente_id, fecha);

create table if not exists public.credito_bitacora (
  id            bigint generated always as identity primary key,
  expediente_id uuid not null references public.expedientes (id) on delete cascade,
  estatus       public.estatus_credito not null,
  comentario    text,
  usuario_id    uuid not null default auth.uid() references public.perfiles (id),
  fecha         timestamptz not null default now()
);
create index if not exists credito_bitacora_exp_idx on public.credito_bitacora (expediente_id, fecha desc);

create table if not exists public.negociaciones (
  id                uuid primary key default gen_random_uuid(),
  cuenta_id         uuid references public.cuentas (id) on delete set null,
  id_crm            text,
  prospecto_id      uuid,
  cliente_texto     text not null,
  volumen_llantas   int not null default 0 check (volumen_llantas >= 0),
  responsable_id    uuid references public.perfiles (id) on delete set null,
  contacto          text,
  guia              text,
  estatus           public.estatus_operacion not null default 'en_negociacion',
  notas             text,
  ultimo_movimiento timestamptz not null default now(),
  creado_por        uuid default auth.uid() references public.perfiles (id) on delete set null,
  creado_en         timestamptz not null default now()
);
create index if not exists negociaciones_estatus_idx on public.negociaciones (estatus);
create index if not exists negociaciones_responsable_idx on public.negociaciones (responsable_id);

create table if not exists public.solicitudes_correccion (
  id              uuid primary key default gen_random_uuid(),
  id_crm          text not null,
  campo           text not null check (campo in (
                    -- Cliente (D-19)
                    'subsegmento', 'segmento', 'sucursal', 'parque_vehicular', 'camiones', 'status', 'rfc',
                    'agrupador', 'direccion', 'asesor_edn',
                    -- Contacto (D-19)
                    'contacto_nombre', 'contacto_puesto', 'contacto_celular', 'contacto_telefono',
                    'contacto_email', 'contacto_nuevo')),
  valor_actual    text,
  valor_propuesto text not null,
  comentario      text,
  solicitante_id  uuid not null default auth.uid() references public.perfiles (id),
  estado          public.estado_solicitud not null default 'pendiente',
  atendido_por    uuid references public.perfiles (id) on delete set null,
  atendido_en     timestamptz,
  creado_en       timestamptz not null default now()
);
create index if not exists solicitudes_estado_idx on public.solicitudes_correccion (estado, creado_en desc);

alter table public.cuentas                enable row level security;
alter table public.interacciones          enable row level security;
alter table public.expedientes            enable row level security;
alter table public.expediente_eventos     enable row level security;
alter table public.credito_bitacora       enable row level security;
alter table public.negociaciones          enable row level security;
alter table public.solicitudes_correccion enable row level security;
