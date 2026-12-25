-- C05-E2 · CRM beta de solo lectura frente al CRM Llyasa (D-87). Idempotente. Pegar en el SQL Editor como UTF-8.
-- Nadie edita clientes ni contactos, ni da de alta clientes o prospectos, desde la página ni por la API. Las funciones de
-- C03-E8 no se borran (quedan para la integración): solo pierden el permiso. No borra datos. No toca ventas.
-- Va después de 0029. Si se vuelve a pegar cualquiera de 0008 a 0029, hay que volver a correr esta: esas reabren la edición.

do $$
begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

-- ---------------------------------------------------------------- permisos
-- service_role tampoco: la carga ya no concilia. postgres (SQL Editor) las conserva.
revoke execute on function public.editar_cliente(text, jsonb, text) from public, anon, authenticated, service_role;
revoke execute on function public.guardar_contacto(text, text, jsonb, text) from public, anon, authenticated, service_role;
revoke execute on function public.baja_contacto(text, text, text) from public, anon, authenticated, service_role;
revoke execute on function public.marcar_cambios_enviados(uuid[]) from public, anon, authenticated, service_role;
revoke execute on function public.conciliar_cambios_crm(boolean) from public, anon, authenticated, service_role;
revoke execute on function public.catalogos_edicion() from public, anon, authenticated, service_role;
revoke execute on function public.puede_editar(text, text) from public, anon, authenticated, service_role;

-- La historia de cambios la lee solo admin (antes también quien los hizo).
drop policy if exists cambios_crm_leer on public.cambios_crm;
create policy cambios_crm_leer on public.cambios_crm for select to authenticated
  using ((select public.rol_actual()) = 'admin');

-- ---------------------------------------------------------------- contactos: solo los del CRM
-- contactos_beta se conserva pero ya no se mezcla con los del CRM (ficha e interacción).
create or replace function public._contactos_cliente(p_cuenta text)
returns table (id text, origen text, nombre text, puesto text, telefono text, celular text, email text, nombre_generico boolean)
language sql stable security definer
set search_path = public, pg_temp
as $$
  select 'crm:' || k.sisflota_folio || ':' || k.cont_folio, 'crm', case when k.nombre_generico then null else k.contacto end,
         k.puesto, k.telefono, k.celular, k.email, k.nombre_generico
  from public.contactos_crm k
  where p_cuenta is not null and k.cuenta = p_cuenta
$$;
revoke execute on function public._contactos_cliente(text) from public, anon, authenticated;

-- ---------------------------------------------------------------- interacción: sin alta de empresas (copia de 0014/0027)
-- Con quién habló el EDN se guarda solo en la interacción; el expediente se abre con esos datos (D-54), como antes.
CREATE OR REPLACE FUNCTION public.registrar_interaccion(p jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare
  v_rol     public.rol_usuario := public.rol_actual();
  v_cuenta  uuid;
  v_pid     uuid := nullif(p->>'prospecto_id', '')::uuid;
  k         public.cuentas;
  v_int     uuid;
  v_exp     public.expedientes;
  v_faltan  text[] := '{}';
  v_motivo  text;
  v_primero boolean := false;
  v_fecha   date := coalesce(nullif(p->>'fecha', '')::date, (select public.hoy_negocio()));
  v_sub     text := nullif(p->>'subsegmento', '');
  v_res     text := p->>'resultado';
  v_paso    text := nullif(trim(coalesce(p->>'siguiente_paso', '')), '');
  v_sfecha  date := nullif(p->>'siguiente_fecha', '')::date;
  v_abre    boolean;
  v_unid    numeric;
  v_trip    uuid;
  v_ejec    text;
  v_reabre  boolean := false;
begin
  if v_rol is null or v_rol not in ('edn', 'puente', 'admin') then
    raise exception 'CRM: No tienes permiso para registrar interacciones';
  end if;
  if v_fecha > (select public.hoy_negocio()) then raise exception 'CRM: La fecha de la interacción no puede ser futura'; end if;
  if v_res is null or v_res not in ('con_interlocutor_interesado', 'pide_propuesta', 'sin_interes_por_ahora') then
    raise exception 'CRM: Elige cómo te fue: Interesado, Pide propuesta o Sin interés por ahora';
  end if;
  if v_paso is not null and v_paso not in ('Enviar propuesta', 'Presentación con Héctor Real', 'Apoyo de cierre con Héctor Real', 'Llamada tripartita') then
    raise exception 'CRM: El siguiente paso debe ser uno del catálogo';
  end if;
  if v_paso is not null and v_sfecha is null then raise exception 'CRM: Indica la fecha del siguiente paso'; end if;
  if v_sfecha is not null and v_sfecha < v_fecha then raise exception 'CRM: La fecha del siguiente paso no puede ser anterior a la interacción'; end if;
  if v_sub is not null and not exists (select 1 from public.subsegmentos where subsegmento = v_sub) then
    raise exception 'CRM: Subsegmento no válido';
  end if;
  if nullif(p->>'tipo_visita', '') is not null and (p->>'tipo_visita') not in
     ('Prospecto', 'Seg. Prospecto', 'Plan Mirage', 'Recuperación > Macro y Gde', 'Apoyo Recuperación Contacto', 'Regionales') then
    raise exception 'CRM: Tipo de visita no válido';
  end if;

  -- D-87: el CRM beta no da de alta clientes ni prospectos.
  if p ? 'nueva' then
    raise exception 'CRM: Aquí no se dan de alta empresas. Solicita el alta en el CRM Llyasa y búscala cuando ya aparezca';
  end if;

  v_cuenta := public._obtener_cuenta(nullif(p->>'id_crm', ''), v_pid);
  update public.cuentas set
    unidades = coalesce(unidades, nullif(p->>'unidades', '')::numeric),
    subsegmento = coalesce(subsegmento, v_sub)
  where id = v_cuenta
  returning * into k;

  insert into public.interacciones (cuenta_id, usuario_id, fecha, tipo, resultado, contacto_nombre, contacto_puesto,
    contacto_medio, siguiente_paso, siguiente_fecha, nota, tipo_visita, acuerdos, monto_potencial)
  values (v_cuenta, auth.uid(), v_fecha, (p->>'tipo')::public.tipo_interaccion, v_res::public.resultado_interaccion,
          nullif(trim(p->>'contacto_nombre'), ''), nullif(trim(p->>'contacto_puesto'), ''),
          nullif(trim(p->>'contacto_medio'), ''), v_paso, v_sfecha, nullif(trim(p->>'nota'), ''),
          nullif(p->>'tipo_visita', ''), nullif(trim(p->>'acuerdos'), ''), nullif(p->>'monto_potencial', '')::numeric)
  returning id into v_int;

  -- D-54: ¿abre expediente?
  select * into v_exp from public.expedientes where cuenta_id = v_cuenta for update;
  if v_exp.id is null or v_exp.estado = 'perdido' then
    v_abre := (select s.abre_expediente from public.subsegmentos s where s.subsegmento = k.subsegmento);
    v_unid := coalesce(k.unidades, (select coalesce(c.camiones, c.parque_vehicular) from public.clientes c where c.id_crm = k.id_crm));
    if nullif(trim(p->>'contacto_nombre'), '') is null then v_faltan := v_faltan || 'el nombre del contacto'::text; end if;
    if nullif(trim(p->>'contacto_puesto'), '') is null then v_faltan := v_faltan || 'el puesto del contacto'::text; end if;
    if v_unid is null then v_faltan := v_faltan || 'las unidades'::text; end if;
    if k.subsegmento is null then v_faltan := v_faltan || 'el subsegmento'::text; end if;
    if v_paso is null then v_faltan := v_faltan || 'el siguiente paso'::text; end if;
    if k.subsegmento is not null and not coalesce(v_abre, false) then
      v_motivo := format('El subsegmento %s no abre expediente: canalízalo a la sucursal', k.subsegmento);  -- D-15
    end if;
    if array_length(v_faltan, 1) is null and v_motivo is null then
      if k.unidades is null then update public.cuentas set unidades = v_unid where id = v_cuenta; end if;
      if v_exp.id is null then
        insert into public.expedientes (cuenta_id, edn_id, etapa, estado, primer_contacto_en, monto_potencial_mes, acuerdos,
                                        proxima_accion, proxima_fecha)
        values (v_cuenta, coalesce(k.edn_id, case when v_rol = 'edn' and k.zona is null then auth.uid() end), 'por_tomar', 'activo',
                v_fecha, nullif(p->>'monto_potencial', '')::numeric, nullif(trim(p->>'acuerdos'), ''), v_paso, v_sfecha)
        on conflict (cuenta_id) do nothing
        returning * into v_exp;
        if v_exp.id is not null then
          v_primero := true;
          insert into public.expediente_eventos (expediente_id, evento, a, usuario_id, detalle)
          values (v_exp.id, 'creado', 'por_tomar', auth.uid(), 'Automático: Prospecto Nuevo (D-54)');
        else
          select * into v_exp from public.expedientes where cuenta_id = v_cuenta;
        end if;
      else
        update public.expedientes set estado = 'activo', etapa = 'por_tomar', motivo_estado = null,
          fecha_etapa = now(), responsable_id = null, primer_contacto_en = v_fecha,
          monto_potencial_mes = coalesce(nullif(p->>'monto_potencial', '')::numeric, monto_potencial_mes),
          acuerdos = coalesce(nullif(trim(p->>'acuerdos'), ''), acuerdos), proxima_accion = v_paso, proxima_fecha = v_sfecha
        where id = v_exp.id;
        v_primero := true; v_reabre := true;
        insert into public.expediente_eventos (expediente_id, evento, de, a, usuario_id, detalle)
        values (v_exp.id, 'reabierto', 'perdido', 'por_tomar', auth.uid(), 'Automático: nueva interacción del EDN (D-54)');
      end if;
      update public.interacciones set marca_primer_contacto = true where id = v_int;
      v_faltan := '{}';
    end if;
  end if;

  -- D-53: llamada tripartita.
  if v_paso = 'Llamada tripartita' then
    v_ejec := public._ejecutiva_cuenta(v_cuenta, true);
    insert into public.tripartitas (cuenta_id, interaccion_id, fecha, edn_id, ejecutiva, creado_por)
    values (v_cuenta, v_int, v_sfecha, coalesce(k.edn_id, case when v_rol = 'edn' then auth.uid() end), v_ejec, auth.uid())
    returning id into v_trip;
  end if;

  return jsonb_build_object('cuenta_id', v_cuenta, 'interaccion_id', v_int, 'expediente_id', v_exp.id,
                            'primer_contacto', v_primero, 'reabierto', v_reabre,
                            'faltan_expediente', case when v_primero or (v_exp.id is not null and v_exp.estado <> 'perdido') then null
                                                      else to_jsonb(v_faltan) end,
                            'motivo_expediente', case when v_primero then null else v_motivo end,
                            'tripartita_id', v_trip,
                            'ejecutiva', (select x.nombre from public.ejecutivas_negociacion x where x.clave = v_ejec));
end $function$;
revoke execute on function public.registrar_interaccion(jsonb) from public, anon;
grant execute on function public.registrar_interaccion(jsonb) to authenticated;

-- ---------------------------------------------------------------- carga del CRM desde Admin: ya no concilia (copias de 0028)
-- Sigue marcando ausentes y recalculando zonas. Un valor editado antes en el CRM beta se queda con el del archivo.
CREATE OR REPLACE FUNCTION public.carga_conciliar_clientes(p_carga uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare c public.cargas_pendientes; v_aus int;
begin
  perform public._exigir_admin();
  c := public._carga_mia(p_carga);
  if c.tipo <> 'clientes' then raise exception 'CRM: Esta carga no es de clientes'; end if;
  if exists (select 1 from public.cargas_staging where carga = p_carga) then raise exception 'CRM: Faltan clientes por guardar'; end if;
  -- Sin renglones escritos no se concilia: marcaría a todos como ausentes.
  if not exists (select 1 from public.cargas where tabla = 'clientes' and entorno = 'web:' || p_carga::text and renglones > 0) then
    raise exception 'CRM: La carga no tiene clientes guardados';
  end if;
  v_aus := public._marcar_ausentes_crm(c.creado_en, c.fecha_lista);
  -- Zona por sucursal, por estado real (también clientes sin cuenta del ERP); las ventas de esas cuentas van por partes.
  with z as (
    update public.clientes k set zona = s.zona
    from public.clientes k2 left join public.sucursales s on s.sucursal = k2.sucursal
    where k2.id_crm = k.id_crm and k.zona is distinct from s.zona
    returning k.cuenta)
  insert into public.cargas_recalculo (tipo, clave) select distinct 'zona', cuenta from z where cuenta is not null
  on conflict do nothing;
  update public.cuentas k set zona = cl.zona
  from public.clientes cl where k.id_crm = cl.id_crm and cl.zona is not null and k.zona is distinct from cl.zona;
  update public.cuentas k set edn_id = zo.edn_id
  from public.zonas zo where k.zona = zo.zona and k.id_crm is not null and k.edn_id is null and zo.edn_id is not null;
  update public.cargas_pendientes set conciliada = true where id = p_carga;
  return jsonb_build_object('ausentes_marcados', v_aus,
    'por_recalcular', (select count(*) from public.cargas_recalculo));
end $function$;

CREATE OR REPLACE FUNCTION public.carga_resumen_clientes(p_carga uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare c public.cargas_pendientes; v_res jsonb;
begin
  perform public._exigir_admin();
  c := public._carga_mia(p_carga);
  if c.tipo <> 'clientes' then raise exception 'CRM: Esta carga no es de clientes'; end if;

  create temp table if not exists _crm_arch (like public.clientes) on commit drop;
  truncate pg_temp._crm_arch;
  insert into pg_temp._crm_arch (id_crm, cuenta, cliente, segmento, subsegmento, sucursal, abreviacion, parque_vehicular)
  select distinct on (f.id_crm) f.id_crm, f.cuenta, f.cliente, f.segmento, f.subsegmento, f.sucursal, f.abreviacion, f.parque_vehicular
  from public._carga_clientes_filas(p_carga) f where nullif(f.id_crm, '') is not null
  order by f.id_crm, f.staging_id;  -- repetido: se queda el primero, igual que la página y el script
  analyze pg_temp._crm_arch;

  with
  d as (
    select a.id_crm, a.cuenta, k.id_crm is null as nuevo, k.no_viene_crm is not null as regresa,
           k.id_crm is not null and a.segmento is distinct from k.segmento as seg,
           k.id_crm is not null and a.subsegmento is distinct from k.subsegmento as sub,
           k.id_crm is not null and a.sucursal is distinct from k.sucursal as suc,
           k.id_crm is not null and a.abreviacion is distinct from k.abreviacion as abr,
           k.id_crm is not null and a.parque_vehicular is distinct from k.parque_vehicular as par
    from pg_temp._crm_arch a left join public.clientes k on k.id_crm = a.id_crm),
  aus as (
    select k.id_crm, k.cuenta, k.no_viene_crm from public.clientes k
    where not exists (select 1 from pg_temp._crm_arch a where a.id_crm = k.id_crm))
  select jsonb_build_object('tipo', c.tipo, 'archivo', c.archivo, 'fecha_lista', c.fecha_lista,
    'en_archivo', (select count(*) from d), 'nuevos', (select count(*) from d where nuevo), 'regresan', (select count(*) from d where regresa),
    'vigentes', (select count(*) from public.clientes where no_viene_crm is null),
    'ya_no_vienen', (select count(*) from aus where no_viene_crm is null),
    'ausentes_antes', (select count(*) from aus where no_viene_crm is not null),
    'cambios', (select jsonb_build_object('segmento', count(*) filter (where seg), 'subsegmento', count(*) filter (where sub),
                  'sucursal', count(*) filter (where suc), 'abreviacion', count(*) filter (where abr),
                  'parque_vehicular', count(*) filter (where par)) from d),
    'base_afectadas', (select count(*) from public.cuentas_base b where b.idcliente in (
        select cuenta from d where seg or sub or suc or abr or par
        union all select cuenta from aus where no_viene_crm is null)))
  into v_res;

  return v_res;
end $function$;
revoke execute on function public.carga_conciliar_clientes(uuid) from public, anon;
revoke execute on function public.carga_resumen_clientes(uuid) from public, anon;
grant execute on function public.carga_conciliar_clientes(uuid) to authenticated;
grant execute on function public.carga_resumen_clientes(uuid) to authenticated;

-- La ficha ya no dice qué se puede editar ni muestra cambios pendientes: cambios_crm es solo de admin.
CREATE OR REPLACE FUNCTION public.ficha_cliente_v2(p_id_crm text DEFAULT NULL::text, p_prospecto uuid DEFAULT NULL::uuid)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare
  v_base jsonb := public.ficha_cliente(p_id_crm, p_prospecto);  -- valida acceso (D-33, D-74) y omite margen/saldos (D-25)
  c      public.clientes;
  p      public.prospectos;
  v_ce   date;
  v_edn  uuid;
begin
  if v_base is null then return null; end if;
  if p_id_crm is not null then
    select * into c from public.clientes where id_crm = p_id_crm;
    select x.fecha_lista into v_ce from public._credito_express_pendiente() x where x.idcliente = c.cuenta;
    v_edn := public.edn_de_abreviacion(c.abreviacion);
    return v_base || jsonb_build_object(
      'potencial', c.potencial_llantas_mes, 'participacion', c.participacion,
      'caida_3m', (select pct from public._caida_3m() x where x.idcliente = c.cuenta),
      'credito_express', case when v_ce is not null then jsonb_build_object('pendiente', true, 'fecha_lista', v_ce) end,
      'puede_entregar_ce', v_ce is not null and coalesce(public.rol_actual() in ('puente', 'admin')
                            or (public.rol_actual() = 'edn' and c.zona = public.zona_actual()), false),
      'cp', c.cp, 'poblacion', c.poblacion, 'abreviacion', c.abreviacion,
      'edn_abreviacion', (select pf.nombre from public.perfiles pf where pf.id = v_edn),
      'contactos', (select coalesce(jsonb_agg(jsonb_build_object(
                       'id', k.id, 'origen', k.origen, 'nombre', k.nombre, 'puesto', k.puesto, 'telefono', k.telefono,
                       'celular', k.celular, 'email', k.email)
                       order by (k.origen = 'beta'), k.nombre_generico, k.nombre), '[]'::jsonb)
                    from (select * from public._contactos_cliente(c.cuenta) limit 40) k));
  end if;
  select * into p from public.prospectos where id = p_prospecto;
  return v_base || jsonb_build_object(
    'potencial', case when p.unidades > 0 then round(p.unidades * coalesce(public.config_num('llantas_por_camion_anio'), 10) / 12, 1) end,
    'participacion', null);
end $function$;
revoke execute on function public.ficha_cliente_v2(text, uuid) from public, anon;
grant execute on function public.ficha_cliente_v2(text, uuid) to authenticated;
