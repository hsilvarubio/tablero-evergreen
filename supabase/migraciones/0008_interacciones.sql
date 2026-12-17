-- 0008 · Interacciones y primer contacto (C01-E5, D-13, D-15, D-17).
-- Una sola cuenta por empresa y un solo expediente por cuenta, aunque dos EDN la registren.

-- Buscador de empresas para registrar interacción: clientes del CRM y prospectos (sin datos sensibles).
create or replace function public.buscar_empresas(p_texto text)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_t text := nullif(trim(coalesce(p_texto, '')), '');
begin
  if coalesce(public.rol_actual() in ('edn', 'puente', 'admin', 'comercial', 'negociacion'), false) = false then
    raise exception 'CRM: No tienes permiso para registrar interacciones';
  end if;
  if v_t is null or length(v_t) < 2 then
    return '[]'::jsonb;
  end if;
  return (
    select coalesce(jsonb_agg(x order by x->>'orden', x->>'nombre'), '[]'::jsonb) from (
      (select jsonb_build_object('tipo', 'cliente', 'id_crm', c.id_crm, 'nombre', c.cliente,
               'ciudad', coalesce(s.ciudad, c.poblacion), 'subsegmento', c.subsegmento, 'segmento', c.segmento,
               'unidades', coalesce(c.camiones, c.parque_vehicular), 'orden', '1') as x
       from public.clientes c left join public.sucursales s on s.sucursal = c.sucursal
       where c.cliente ilike '%' || public.escapar_like(v_t) || '%' or c.id_crm = v_t or c.cuenta = v_t
       order by (c.segmento = 'TYCMORS') desc, c.cliente limit 15)
      union all
      (select jsonb_build_object('tipo', 'prospecto', 'prospecto_id', p.id, 'nombre', p.empresa,
               'ciudad', p.ciudad, 'subsegmento', p.subsegmento_estimado, 'unidades', p.unidades,
               'en_top', p.en_top, 'orden', '2')
       from public.prospectos p
       where p.idcliente is null and (p.empresa ilike '%' || public.escapar_like(v_t) || '%' or p.razon_social ilike '%' || public.escapar_like(v_t) || '%')
       order by p.en_top desc, p.empresa limit 15)
    ) t
  );
end $$;
revoke execute on function public.buscar_empresas(text) from public, anon;
grant execute on function public.buscar_empresas(text) to authenticated;

-- Cuenta operativa de una empresa (la crea si no existe). Interna.
create or replace function public._obtener_cuenta(p_id_crm text, p_prospecto uuid)
returns uuid
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  v_id     uuid;
  v_id_crm text := nullif(trim(coalesce(p_id_crm, '')), '');
  p        public.prospectos;
  c        public.clientes;
  v_zona   text;
  v_sub    text;
begin
  if v_id_crm is null and p_prospecto is not null then
    select * into p from public.prospectos where id = p_prospecto;
    if not found then raise exception 'CRM: El prospecto no existe'; end if;
    if p.idcliente is not null then  -- prospecto que ya es cliente (T-04): cuenta por id_crm
      select min(id_crm) into v_id_crm from public.clientes where cuenta = p.idcliente;
    end if;
  end if;

  if v_id_crm is not null then
    select * into c from public.clientes where id_crm = v_id_crm;
    if not found then raise exception 'CRM: El cliente no existe'; end if;
    select id into v_id from public.cuentas where id_crm = v_id_crm;
    if v_id is not null then
      if p.id is not null then
        update public.cuentas set prospecto_id = p.id where id = v_id and prospecto_id is null
          and not exists (select 1 from public.cuentas x where x.prospecto_id = p.id);
      end if;
      return v_id;
    end if;
    v_zona := c.zona;
    v_sub := (select s.subsegmento from public.subsegmentos s where s.subsegmento = c.subsegmento);
    insert into public.cuentas (id_crm, prospecto_id, nombre, subsegmento, unidades, ciudad, sucursal, zona, edn_id, creado_por)
    values (v_id_crm, case when p.id is not null and not exists (select 1 from public.cuentas x where x.prospecto_id = p.id) then p.id end,
            c.cliente, v_sub, coalesce(c.camiones, c.parque_vehicular),
            coalesce((select s.ciudad from public.sucursales s where s.sucursal = c.sucursal), c.poblacion),
            c.sucursal, v_zona,
            -- D-13/D-33: con zona, la cuenta es del EDN de esa zona (aunque aún no tenga). Sin zona, del EDN que registra.
            case when v_zona is not null then (select z.edn_id from public.zonas z where z.zona = v_zona)
                 when public.rol_actual() = 'edn' then auth.uid() end,
            auth.uid())
    on conflict (id_crm) do nothing
    returning id into v_id;
    if v_id is null then select id into v_id from public.cuentas where id_crm = v_id_crm; end if;
    return v_id;
  end if;

  if p.id is null then raise exception 'CRM: Elige una empresa'; end if;
  select id into v_id from public.cuentas where prospecto_id = p.id;
  if v_id is not null then return v_id; end if;
  v_zona := p.zona;
  v_sub := (select s.subsegmento from public.subsegmentos s where s.subsegmento = p.subsegmento_estimado);
  insert into public.cuentas (prospecto_id, nombre, subsegmento, unidades, ciudad, zona, edn_id, creado_por)
  values (p.id, p.empresa, v_sub, p.unidades, p.ciudad, v_zona,
          case when v_zona is not null then (select z.edn_id from public.zonas z where z.zona = v_zona)
               when public.rol_actual() = 'edn' then auth.uid() end,  -- D-13/D-33
          auth.uid())
  on conflict (prospecto_id) do nothing
  returning id into v_id;
  if v_id is null then select id into v_id from public.cuentas where prospecto_id = p.id; end if;
  return v_id;
end $$;
revoke execute on function public._obtener_cuenta(text, uuid) from public, anon, authenticated;

-- Contexto para el formulario: datos de la cuenta y del último contacto (precarga, E5 §3).
create or replace function public.contexto_interaccion(p_id_crm text default null, p_prospecto uuid default null)
returns jsonb
language plpgsql stable security definer
set search_path = public, pg_temp
as $$
declare
  v_cuenta public.cuentas;
  v_pid    uuid := p_prospecto;
  v_id_crm text := p_id_crm;
  v_nombre text; v_sub text; v_unid numeric; v_ciudad text; v_top boolean;
  v_rol    public.rol_usuario := public.rol_actual();
  v_zona_e text;   -- zona de la empresa (cliente o prospecto)
  v_visible boolean;
begin
  if v_rol is null or v_rol not in ('edn', 'puente', 'admin') then
    raise exception 'CRM: No tienes permiso para registrar interacciones';
  end if;
  if v_id_crm is null and v_pid is not null then
    select min(c.id_crm) into v_id_crm from public.prospectos p join public.clientes c on c.cuenta = p.idcliente
    where p.id = v_pid and p.idcliente is not null;
  end if;
  if v_id_crm is not null then
    select * into v_cuenta from public.cuentas where id_crm = v_id_crm;
    select c.cliente, c.subsegmento, coalesce(c.camiones, c.parque_vehicular), coalesce(s.ciudad, c.poblacion), c.zona
      into v_nombre, v_sub, v_unid, v_ciudad, v_zona_e
      from public.clientes c left join public.sucursales s on s.sucursal = c.sucursal where c.id_crm = v_id_crm;
  else
    select * into v_cuenta from public.cuentas where prospecto_id = v_pid;
    select p.empresa, p.subsegmento_estimado, p.unidades, p.ciudad, p.en_top, p.zona
      into v_nombre, v_sub, v_unid, v_ciudad, v_top, v_zona_e from public.prospectos p where p.id = v_pid;
  end if;
  if v_nombre is null then
    raise exception 'CRM: La empresa no existe';
  end if;
  -- El EDN solo recibe contacto y expediente de empresas que puede ver (mismo criterio que cuentas_leer).
  v_visible := v_rol <> 'edn'
    or coalesce(v_cuenta.zona, v_zona_e) = public.zona_actual()
    or v_cuenta.edn_id = auth.uid() or (v_cuenta.creado_por = auth.uid() and v_cuenta.zona is null);  -- D-33
  return jsonb_build_object(
    'id_crm', v_id_crm, 'prospecto_id', v_pid, 'es_cliente', v_id_crm is not null,
    'nombre', coalesce(v_cuenta.nombre, v_nombre), 'ciudad', coalesce(v_cuenta.ciudad, v_ciudad), 'en_top', v_top,
    'cuenta_id', v_cuenta.id,
    'subsegmento', coalesce(v_cuenta.subsegmento, (select s.subsegmento from public.subsegmentos s where s.subsegmento = v_sub)),
    'unidades', coalesce(v_cuenta.unidades, v_unid),
    'edn', (select p.nombre from public.perfiles p where p.id = v_cuenta.edn_id),
    -- D-33: el EDN puede registrar con empresas de otra zona; la pantalla lo avisa y la cuenta es del EDN de esa zona (D-13).
    'zona', coalesce(v_cuenta.zona, v_zona_e),
    'otra_zona', v_rol = 'edn' and coalesce(v_cuenta.zona, v_zona_e) is not null
                 and coalesce(v_cuenta.zona, v_zona_e) is distinct from public.zona_actual(),
    'ultimo', case when coalesce(v_visible, false) then (select jsonb_build_object('id', i.id, 'contacto_nombre', i.contacto_nombre, 'contacto_puesto', i.contacto_puesto,
                 'contacto_medio', i.contacto_medio, 'fecha', i.fecha, 'usuario_id', i.usuario_id)
               from public.interacciones i where i.cuenta_id = v_cuenta.id and i.contacto_nombre is not null
               order by i.fecha desc, i.creado_en desc limit 1) end,
    'expediente', case when coalesce(v_visible, false) then (select jsonb_build_object('id', e.id, 'etapa', e.etapa, 'estado', e.estado)
                   from public.expedientes e where e.cuenta_id = v_cuenta.id)
                  else (select jsonb_build_object('estado', e.estado) from public.expedientes e where e.cuenta_id = v_cuenta.id) end
  );
end $$;
revoke execute on function public.contexto_interaccion(text, uuid) from public, anon;
grant execute on function public.contexto_interaccion(text, uuid) to authenticated;

-- Registrar una interacción (una sola pantalla, D-17). Devuelve ids creados.
-- p: {id_crm | prospecto_id | nueva:{nombre,ciudad,subsegmento}, fecha, tipo, resultado, contacto_nombre,
--     contacto_puesto, contacto_medio, unidades, subsegmento, siguiente_paso, siguiente_fecha, nota, pasar_a_hr}
create or replace function public.registrar_interaccion(p jsonb)
returns jsonb
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  v_rol     public.rol_usuario := public.rol_actual();
  v_cuenta  uuid;
  v_pid     uuid := nullif(p->>'prospecto_id', '')::uuid;
  k         public.cuentas;
  v_int     uuid;
  v_exp     public.expedientes;
  v_pasar   boolean := coalesce((p->>'pasar_a_hr')::boolean, false);
  v_faltan  text[] := '{}';
  v_primero boolean := false;
  v_fecha   date := coalesce(nullif(p->>'fecha', '')::date, current_date);
  v_sub     text := nullif(p->>'subsegmento', '');
begin
  if v_rol is null or v_rol not in ('edn', 'puente', 'admin') then
    raise exception 'CRM: No tienes permiso para registrar interacciones';
  end if;
  if v_fecha > current_date then
    raise exception 'CRM: La fecha de la interacción no puede ser futura';
  end if;
  if v_sub is not null and not exists (select 1 from public.subsegmentos where subsegmento = v_sub) then
    raise exception 'CRM: Subsegmento no válido';
  end if;

  -- Empresa nueva (origen edn).
  if p ? 'nueva' and nullif(p->'nueva'->>'nombre', '') is not null then
    if v_sub is null then v_sub := nullif(p->'nueva'->>'subsegmento', ''); end if;
    insert into public.prospectos (empresa, ciudad, subsegmento_estimado, origen, tipo, zona, creado_por, unidades)
    values (trim(p->'nueva'->>'nombre'), nullif(trim(p->'nueva'->>'ciudad'), ''), v_sub, 'edn', 'Prospecto',
            public.zona_de_ciudad(p->'nueva'->>'ciudad'), auth.uid(), nullif(p->>'unidades', '')::numeric)
    returning id into v_pid;
  end if;

  v_cuenta := public._obtener_cuenta(nullif(p->>'id_crm', ''), v_pid);
  select * into k from public.cuentas where id = v_cuenta for update;

  -- Datos básicos solo si faltan (E5 §3).
  update public.cuentas set
    unidades = coalesce(unidades, nullif(p->>'unidades', '')::numeric),
    subsegmento = coalesce(subsegmento, v_sub)
  where id = v_cuenta
  returning * into k;

  insert into public.interacciones (cuenta_id, usuario_id, fecha, tipo, resultado, contacto_nombre, contacto_puesto,
    contacto_medio, siguiente_paso, siguiente_fecha, nota)
  values (v_cuenta, auth.uid(), v_fecha, (p->>'tipo')::public.tipo_interaccion,
          (p->>'resultado')::public.resultado_interaccion,
          nullif(trim(p->>'contacto_nombre'), ''), nullif(trim(p->>'contacto_puesto'), ''),
          nullif(trim(p->>'contacto_medio'), ''), nullif(trim(p->>'siguiente_paso'), ''),
          nullif(p->>'siguiente_fecha', '')::date, nullif(trim(p->>'nota'), ''))
  returning id into v_int;

  if v_pasar then
    if nullif(trim(p->>'contacto_nombre'), '') is null then v_faltan := v_faltan || 'nombre'::text; end if;
    if nullif(trim(p->>'contacto_puesto'), '') is null then v_faltan := v_faltan || 'puesto'::text; end if;
    if nullif(trim(p->>'contacto_medio'), '') is null then v_faltan := v_faltan || 'celular o correo'::text; end if;
    if k.unidades is null then v_faltan := v_faltan || 'unidades'::text; end if;
    if k.subsegmento is null then v_faltan := v_faltan || 'subsegmento'::text; end if;
    if array_length(v_faltan, 1) > 0 then
      raise exception 'CRM: Para pasar a Héctor Real faltan: %', array_to_string(v_faltan, ', ');
    end if;
    if k.id_crm is null and not (select abre_expediente from public.subsegmentos where subsegmento = k.subsegmento) then
      raise exception 'CRM: No cuenta para la meta: canalízalo a la sucursal';
    end if;

    select * into v_exp from public.expedientes where cuenta_id = v_cuenta for update;
    if not found then
      insert into public.expedientes (cuenta_id, edn_id, etapa, estado, primer_contacto_en)
      values (v_cuenta, coalesce(k.edn_id, case when v_rol = 'edn' and k.zona is null then auth.uid() end), 'por_tomar', 'activo', v_fecha)
      on conflict (cuenta_id) do nothing
      returning * into v_exp;
      if v_exp.id is not null then
        v_primero := true;
        insert into public.expediente_eventos (expediente_id, evento, a, usuario_id, detalle)
        values (v_exp.id, 'creado', 'por_tomar', auth.uid(), 'Primer contacto: pasa a Héctor Real');
      else
        select * into v_exp from public.expedientes where cuenta_id = v_cuenta;
      end if;
    elsif v_exp.estado = 'perdido' then
      update public.expedientes set estado = 'activo', etapa = 'por_tomar', motivo_estado = null,
        fecha_etapa = now(), responsable_id = null, primer_contacto_en = v_fecha
      where id = v_exp.id;
      v_primero := true;
      insert into public.expediente_eventos (expediente_id, evento, de, a, usuario_id, detalle)
      values (v_exp.id, 'reabierto', 'perdido', 'por_tomar', auth.uid(), 'Nuevo primer contacto del EDN');
    end if;
    if v_primero then
      update public.interacciones set marca_primer_contacto = true where id = v_int;
    end if;
  end if;

  return jsonb_build_object('cuenta_id', v_cuenta, 'interaccion_id', v_int, 'expediente_id', v_exp.id,
                            'primer_contacto', v_primero);
end $$;
revoke execute on function public.registrar_interaccion(jsonb) from public, anon;
grant execute on function public.registrar_interaccion(jsonb) to authenticated;

-- El EDN corrige los datos del primer contacto mientras Héctor Real no toma el expediente (E5 §6).
create or replace function public.corregir_interaccion(p_id uuid, p jsonb)
returns void
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  i public.interacciones;
  v_etapa public.etapa_expediente;
  v_exp   uuid;
  k       public.cuentas;
  v_sub   text := (select s.subsegmento from public.subsegmentos s where s.subsegmento = p->>'subsegmento');
  v_cambios text[] := '{}';
begin
  if coalesce(public.rol_actual() in ('edn', 'puente', 'admin'), false) = false then
    raise exception 'CRM: No tienes permiso para corregir interacciones';
  end if;
  select * into i from public.interacciones where id = p_id for update;
  if not found then raise exception 'CRM: La interacción no existe'; end if;
  if i.usuario_id <> auth.uid() and public.rol_actual() is distinct from 'admin' then
    raise exception 'CRM: Solo quien registró la interacción puede corregirla';
  end if;
  select id, etapa into v_exp, v_etapa from public.expedientes where cuenta_id = i.cuenta_id and estado = 'activo';
  if v_etapa is not null and v_etapa <> 'por_tomar' then
    raise exception 'CRM: Héctor Real ya tomó el expediente: los datos ya no se corrigen aquí';
  end if;
  select * into k from public.cuentas where id = i.cuenta_id;
  -- D-15 (T-07): no se puede cambiar a un subsegmento que no abre expediente si ya hay uno activo.
  if v_exp is not null and k.id_crm is null and v_sub is not null
     and not (select abre_expediente from public.subsegmentos where subsegmento = v_sub) then
    raise exception 'CRM: No cuenta para la meta: canalízalo a la sucursal';
  end if;
  if nullif(trim(p->>'contacto_nombre'), '') is not null then v_cambios := v_cambios || 'contacto_nombre'::text; end if;
  if nullif(trim(p->>'contacto_puesto'), '') is not null then v_cambios := v_cambios || 'contacto_puesto'::text; end if;
  if nullif(trim(p->>'contacto_medio'), '') is not null then v_cambios := v_cambios || 'contacto_medio'::text; end if;
  if nullif(trim(p->>'nota'), '') is not null then v_cambios := v_cambios || 'nota'::text; end if;
  if nullif(p->>'unidades', '') is not null then v_cambios := v_cambios || 'unidades'::text; end if;
  if v_sub is not null then v_cambios := v_cambios || 'subsegmento'::text; end if;
  update public.interacciones set
    contacto_nombre = coalesce(nullif(trim(p->>'contacto_nombre'), ''), contacto_nombre),
    contacto_puesto = coalesce(nullif(trim(p->>'contacto_puesto'), ''), contacto_puesto),
    contacto_medio  = coalesce(nullif(trim(p->>'contacto_medio'), ''), contacto_medio),
    nota            = coalesce(nullif(trim(p->>'nota'), ''), nota)
  where id = p_id;
  update public.cuentas set
    unidades = coalesce(nullif(p->>'unidades', '')::numeric, unidades),
    subsegmento = coalesce(v_sub, subsegmento)
  where id = i.cuenta_id;
  if v_exp is not null and array_length(v_cambios, 1) > 0 then
    insert into public.expediente_eventos (expediente_id, evento, de, a, usuario_id, detalle)
    values (v_exp, 'datos', 'por_tomar', 'por_tomar', auth.uid(), 'Corrección del EDN: ' || array_to_string(v_cambios, ', '));
  end if;
end $$;
revoke execute on function public.corregir_interaccion(uuid, jsonb) from public, anon;
grant execute on function public.corregir_interaccion(uuid, jsonb) to authenticated;
