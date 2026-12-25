-- C05-E4 · Capa semántica `analitica` y consulta de solo lectura para el chat (D-89, D-90, D-92, D-94). Idempotente.
-- Pegar en el SQL Editor como UTF-8. Requiere 0031. No escribe en ventas.
--
-- Seguridad: la consulta del chat corre en chat_consultar, que es SECURITY DEFINER y cuyo DUEÑO es analista_ia: el SQL se
-- ejecuta con los permisos de ese rol y de nadie más. No se usa `set local role` porque Postgres lo prohíbe dentro de una
-- función SECURITY DEFINER; esa misma prohibición impide que una consulta cambie de rol con set_config('role', …).

do $$
begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

-- ---------------------------------------------------------------- rol y esquema
do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'analista_ia') then
    create role analista_ia nologin noinherit;
  end if;
end $$;
grant analista_ia to current_user;  -- para poder dejarle la propiedad de chat_consultar
create schema if not exists analitica;
revoke all on schema analitica from public, anon, authenticated, service_role;
grant usage on schema analitica to analista_ia;

-- Se rehacen completas: así cambiar una columna no choca con la versión anterior.
drop view if exists analitica.fuentes_mes, analitica.cuentas_nuevas_mes, analitica.ventas, analitica.clientes, analitica.calendario,
                    analitica.metas, analitica.actividad_edn, analitica.expedientes_edn, analitica.cierres_mes;

-- ---------------------------------------------------------------- vistas
create view analitica.calendario as
  select d.fecha, extract(year from d.fecha)::int as anio, extract(month from d.fecha)::int as mes, d.habil as es_dia_habil,
         (count(*) filter (where d.habil) over (partition by date_trunc('month', d.fecha) order by d.fecha))::int as numero_dia_habil,
         (count(*) filter (where d.habil) over (partition by date_trunc('month', d.fecha)))::int as dias_habiles_mes
  from (select g::date as fecha, extract(isodow from g) <> 7 and i.fecha is null as habil
        from generate_series(timestamp '2025-01-01', timestamp '2027-12-31', interval '1 day') g
        left join public.dias_inhabiles i on i.fecha = g::date) d;

create view analitica.cierres_mes as
  select c.anio, c.mes, c.estado, public.fecha_negocio(c.cerrado_en) as fecha_cierre from public.cierres_mes c;

-- cliente y agrupador: hay teléfonos escritos dentro del nombre; el número no debe salir (D-94).
-- La fuente solo se calcula si la consulta la pide. Meses cerrados: los renglones de Llanta Camión salen de la foto (D-86).
create view analitica.ventas as
  select v.fecha, v.anio, v.mes, v.sucursal, r.plaza, r.zona, r.region, v.zona as zona_edn, v.idcliente as id_cliente, regexp_replace(v.cliente, '[0-9]([ ().-]*[0-9]){9,}', '(número oculto)', 'g') as cliente, v.segmento, v.subsegmento,
         regexp_replace(v.agrupador, '[0-9]([ ().-]*[0-9]){9,}', '(número oculto)', 'g') as agrupador, v.linea_negocio, v.familia as marca, v.producto, v.unidades, v.venta, v.utilidad_bruta,
         case when v.linea_negocio = 'LlantaCamion' then
           case public.fuente_venta(v.segmento, r.region, v.idcliente in (select b.idcliente from public.cuentas_base b), s.cuenta_meta)
             when 'F2' then case when make_date(v.anio, v.mes, 1) < (select public._f2_edn_desde())
                                   or (v.idcliente, v.anio, v.mes) in (
                                     select c.idcliente, extract(year from m)::int, extract(month from m)::int
                                     from public._creditos_edn() c, generate_series(c.mes_credito::timestamp, timestamp '2027-12-01', interval '1 month') m)
                                 then 'F2' else 'Otros' end
             when 'F1' then 'F1' when 'F3' then 'F3' else 'Otros' end end as fuente
  from public.ventas v
  left join public.regiones r on r.sucursal = v.sucursal
  left join public.subsegmentos s on s.subsegmento = v.subsegmento
  where v.linea_negocio is distinct from 'LlantaCamion'
     or (v.anio, v.mes) not in (select c.anio, c.mes from public.cierres_mes c where c.estado = 'cerrado')
  union all
  select v.fecha, v.anio, v.mes, v.sucursal, r.plaza, r.zona, r.region, v.zona, v.idcliente, regexp_replace(v.cliente, '[0-9]([ ().-]*[0-9]){9,}', '(número oculto)', 'g') as cliente, v.segmento, v.subsegmento,
         regexp_replace(v.agrupador, '[0-9]([ ().-]*[0-9]){9,}', '(número oculto)', 'g') as agrupador, 'LlantaCamion', v.familia, v.producto, v.unidades, v.venta, v.utilidad_bruta,
         case v.fuente when 'OTROS' then 'Otros' else v.fuente end
  from public.cierres_ventas v left join public.regiones r on r.sucursal = v.sucursal;

create view analitica.clientes as
  select c.cuenta as id_cliente, c.id_crm, regexp_replace(c.cliente, '[0-9]([ ().-]*[0-9]){9,}', '(número oculto)', 'g') as cliente, c.segmento, c.subsegmento, regexp_replace(c.agrupador, '[0-9]([ ().-]*[0-9]){9,}', '(número oculto)', 'g') as agrupador, c.sucursal, r.plaza, r.zona, r.region, c.zona as zona_edn,
         (select p.nombre from public.edn_abreviacion a join public.perfiles p on p.id = a.perfil_id
          where a.abreviacion = upper(trim(c.abreviacion)) and p.activo) as edn_asignado,
         c.parque_vehicular, c.potencial_llantas_mes, c.saldo_total, c.saldo_vencido,
         exists (select 1 from public.cuentas_base b where b.idcliente = c.cuenta) as es_cuenta_base
  from public.clientes c left join public.regiones r on r.sucursal = c.sucursal;

create view analitica.metas as
  select m.anio, m.mes, 'total'::text as nivel, 'Llanta Camión'::text as clave, m.llantas_meta::numeric as meta_piezas, null::int as meta_cuentas,
         null::numeric as piezas_base, null::int as piezas_incremento
  from public.metas m
  union all
  select f.anio, f.mes, 'fuente', f.fuente, f.piezas, f.clientes, f.base, f.incremento from public.metas_fuente f
  union all
  select d.anio, d.mes, case d.tipo when 'edn' then 'zona_edn' else d.tipo end, d.clave, d.piezas, d.cuentas, null, null
  from public.metas_detalle d where d.clave not like 'PRUEBA%';

create view analitica.fuentes_mes as
  select v.anio, v.mes, v.fuente, sum(v.unidades) as piezas, sum(v.venta) as venta, sum(v.utilidad_bruta) as utilidad_bruta,
         count(distinct v.id_cliente) as clientes,
         (select m.piezas from public.metas_fuente m where m.anio = v.anio and m.mes = v.mes and m.fuente = v.fuente) as meta_piezas,
         coalesce((select c.estado from public.cierres_mes c where c.anio = v.anio and c.mes = v.mes), 'abierto') as estado_mes
  from analitica.ventas v where v.linea_negocio = 'LlantaCamion' group by v.anio, v.mes, v.fuente;

-- Cuentas nuevas y recuperables de Llanta Camión desde el inicio de la medición (diciembre 2026).
create view analitica.cuentas_nuevas_mes as
  select n.anio, n.mes, n.idcliente as id_cliente, regexp_replace(n.cliente, '[0-9]([ ().-]*[0-9]){9,}', '(número oculto)', 'g') as cliente, n.tipo, n.fuente, n.sucursal, n.zona as zona_edn, n.subsegmento, n.piezas, n.primera_compra,
         n.ultima_previa as ultima_compra_previa, n.cuenta as cuenta_como_nueva, n.motivo,
         (select p.nombre from public.perfiles p where p.id = n.edn_id) as edn_acreditado, n.motivo_edn
  from public._cuentas_nuevas_rango(date '2026-12-01', (select max(x.fecha) from public.ventas x)) n;

create view analitica.actividad_edn as
  select extract(year from i.fecha)::int as anio, extract(month from i.fecha)::int as mes, p.nombre as edn, p.zona as zona_edn,
         count(*) as interacciones, count(*) filter (where i.marca_primer_contacto) as primeros_contactos
  from public.interacciones i join public.perfiles p on p.id = i.usuario_id
  where p.rol = 'edn' group by 1, 2, 3, 4;

create view analitica.expedientes_edn as
  select p.nombre as edn, e.etapa::text as etapa, e.estado::text as estado, count(*) as expedientes
  from public.expedientes e left join public.perfiles p on p.id = e.edn_id group by 1, 2, 3;

-- ---------------------------------------------------------------- glosario (se edita en la base; volver a correr esto no lo pisa)
create table if not exists analitica.glosario (
  termino text primary key, definicion text not null, como_se_calcula text not null, columnas text not null default '');
alter table analitica.glosario enable row level security;
drop policy if exists glosario_leer on analitica.glosario;
create policy glosario_leer on analitica.glosario for select to analista_ia using (true);

insert into analitica.glosario (termino, definicion, como_se_calcula, columnas) values
 ('Venta', 'Importe facturado sin IVA, neto de devoluciones.', 'sum(venta). Los renglones negativos son devoluciones y ya restan; no se quitan.', 'ventas.venta'),
 ('Unidades', 'Piezas vendidas, netas de devoluciones.', 'sum(unidades). En TallerServicio son servicios, no llantas: para hablar de llantas filtra la línea de negocio.', 'ventas.unidades'),
 ('Precio promedio', 'Venta por unidad.', 'sum(venta) / nullif(sum(unidades), 0). Nunca el promedio de los precios de cada renglón. Solo tiene sentido dentro de una línea de negocio.', 'ventas.venta, ventas.unidades'),
 ('Utilidad bruta', 'Venta menos el costo del inventario al facturar.', 'sum(utilidad_bruta)', 'ventas.utilidad_bruta'),
 ('Margen', 'Utilidad bruta como porcentaje de la venta.', '100 * sum(utilidad_bruta) / nullif(sum(venta), 0). Los cambios de margen se dicen en puntos.', 'ventas.utilidad_bruta, ventas.venta'),
 ('Mismo periodo del año anterior', 'Los mismos días de calendario, un año antes.', 'Si el último día con venta es el 21, se compara del 1 al 21 de este mes contra del 1 al 21 del mismo mes del año anterior. Nunca un mes parcial contra uno completo.', 'ventas.fecha'),
 ('Acumulado', 'Del 1 de enero a la última fecha de venta.', 'fecha entre el 1 de enero y la última fecha de venta; el año anterior se corta en el mismo día y mes.', 'ventas.fecha'),
 ('Días hábiles', 'Lunes a sábado sin días inhábiles.', 'calendario: numero_dia_habil es cuántos van a esa fecha; dias_habiles_mes, los del mes.', 'calendario.es_dia_habil, calendario.numero_dia_habil, calendario.dias_habiles_mes'),
 ('Cierre estimado del mes', 'Cómo terminaría el mes al ritmo actual.', 'Real del mes / días hábiles transcurridos a la última fecha de venta × días hábiles del mes.', 'ventas, calendario'),
 ('Cierre estimado del año', 'Cómo terminaría el año al ritmo actual.', 'Meses completos reales + cierre estimado del mes en curso + por cada mes que falta, el promedio diario hábil del acumulado × sus días hábiles.', 'ventas, calendario'),
 ('Presupuesto', 'No hay presupuesto general cargado (llega en una versión posterior).', 'Para cumplimiento usa el año anterior y, solo en Llanta Camión, la meta de piezas del Plan de Choque; dilo siempre. No hay metas antes de diciembre de 2026 ni metas en pesos.', 'metas'),
 ('Meta', 'Piezas de Llanta Camión del Plan de Choque por mes.', 'metas con nivel total (nacional), fuente (F1, F2, F3), zona_edn (cuentas nuevas de cada EDN) o subsegmento. No sumes niveles distintos: son la misma meta vista de varias formas.', 'metas.nivel, metas.clave, metas.meta_piezas, metas.meta_cuentas'),
 ('TYCMORS', 'Segmento de transportistas: el foco del Plan de Choque.', 'segmento = ''TYCMORS''. El Proyecto Pilar 1 son sus subsegmentos MACRO, GRANDES, MEDIANOS TRANSPORTISTAS y CUENTAS MEDIANAS O REGIONALES.', 'ventas.segmento, ventas.subsegmento'),
 ('Fuentes F1, F2, F3 y Otros', 'De dónde sale cada llanta de camión; no se traslapan. F1: cuentas base. F2: cuentas nuevas TYCMORS. F3: TYCMORS en Oriente y Guadalajara. Otros: lo demás.', 'Columna fuente; solo existe en LlantaCamion. Desde diciembre de 2026 una cuenta nueva solo suma en F2 si le cuenta a un EDN; si no, queda en Otros.', 'ventas.fuente, fuentes_mes'),
 ('Cuenta base', 'Cliente que compró Llanta Camión en los 12 meses antes de diciembre de 2026.', 'clientes.es_cuenta_base', 'clientes.es_cuenta_base'),
 ('Cuenta nueva y recuperable', 'Nueva: primera compra de Llanta Camión. Recuperable: volvió a comprar después de 13 meses o más.', 'cuentas_nuevas_mes con cuenta_como_nueva = true; tipo dice cuál es. Solo hay datos desde diciembre de 2026.', 'cuentas_nuevas_mes.tipo, cuentas_nuevas_mes.cuenta_como_nueva'),
 ('Crédito a un EDN', 'La cuenta nueva le cuenta a un ejecutivo de desarrollo de negocios (EDN).', 'edn_acreditado no nulo: el cliente está asignado a ese EDN y tuvo interacción con él. motivo_edn explica por qué no.', 'cuentas_nuevas_mes.edn_acreditado, cuentas_nuevas_mes.motivo_edn'),
 ('Mes cerrado', 'Mes cuyos números de Llanta Camión quedaron fijos.', 'cierres_mes.estado = ''cerrado''. Un mes sin renglón está abierto.', 'cierres_mes'),
 ('Precio, volumen y mezcla', 'Parte el cambio de venta entre dos periodos en tres causas que suman exactamente el cambio.', 'Volumen = (unidades actuales − unidades base) × precio promedio total del periodo base. Precio = suma, por producto vendido en los dos periodos, de (precio actual − precio base) × unidades actuales. Mezcla = cambio total − volumen − precio. Hazlo dentro de una línea de negocio (o la suma de cada una); nunca juntes servicios con llantas. Productos con unidades <= 0 en algún periodo no tienen efecto precio: caen en mezcla.', 'ventas.producto, ventas.unidades, ventas.venta'),
 ('Clientes que dejaron de comprar', 'Clientes importantes sin compra en los últimos 3 meses.', 'Ventana: los 3 meses que terminan en la última fecha de venta. Dejó de comprar: venta <= 0 en la ventana y promedio mensual de $20,000 o más en los 12 meses previos a ella. Bajó fuerte: mismo mínimo y su promedio mensual en la ventana cayó 50 % o más. Representan: su venta de los 12 meses previos entre la venta total de esos 12 meses.', 'ventas.id_cliente, ventas.venta, ventas.fecha'),
 ('Concentración', 'Qué tanto depende la venta de pocos clientes o marcas.', 'Venta de los N mayores / venta total del periodo. Para ver si subió, compara el acumulado contra el mismo periodo del año anterior, con los N mayores de cada periodo. Marca: excluye TallerServicio y las marcas ''(Predeterminada)''.', 'ventas.id_cliente, ventas.marca, ventas.venta'),
 ('Zona, plaza y sucursal', 'Sucursal: tienda que factura. Plaza: grupo de sucursales de una ciudad. Zona: grupo de plazas. Región: LLYASA, ORIENTE o GUADALAJARA.', 'zona_edn es otra división: el territorio de los EDN según el cliente (NOR, NES, PEN, BAJ, NTE). Una ciudad se busca en plaza (''PLAZA CHIHUAHUA''); un estado o territorio, en zona (''ZONA CHIHUAHUA'').', 'ventas.sucursal, ventas.plaza, ventas.zona, ventas.region, ventas.zona_edn'),
 ('Cliente', 'Se identifica por id_cliente.', 'Agrupa por id_cliente y muestra max(cliente) como nombre: el nombre puede cambiar entre renglones. No todos los clientes con venta tienen ficha en clientes.', 'ventas.id_cliente, ventas.cliente'),
 ('Actividad de los EDN', 'Interacciones y primeros contactos por mes; expedientes por etapa, solo como están hoy.', 'actividad_edn y expedientes_edn', 'actividad_edn, expedientes_edn'),
 ('Lo que no hay', 'Datos que no están cargados.', 'No hay inventario ni existencias, presupuesto general, gastos, promociones ni cambios de lista de precios con fecha, competencia, compras a proveedores ni cobranza por factura. Las ventas empiezan en enero de 2025.', '')
on conflict (termino) do nothing;

-- ---------------------------------------------------------------- permisos: solo estas vistas y las 4 funciones que usan por dentro
revoke all on all tables in schema analitica from public, anon, authenticated, service_role;
grant select on all tables in schema analitica to analista_ia;
revoke execute on function public._f2_edn_desde() from public, anon, authenticated;
grant execute on function public.fuente_venta(text, text, boolean, boolean), public._f2_edn_desde(), public._creditos_edn(),
                          public._cuentas_nuevas_rango(date, date), public.fecha_negocio(timestamptz) to analista_ia;

-- ---------------------------------------------------------------- consulta
-- Devuelve {columnas, renglones (arreglos), truncado, ms}. La API aplica el statement_timeout declarado en la función.
do $$
begin
  if exists (select 1 from pg_proc where oid = to_regprocedure('public.chat_consultar(text)')) then
    drop function public.chat_consultar(text);
  end if;
end $$;
create function public.chat_consultar(p_sql text)
returns json
language plpgsql volatile security definer
set search_path = analitica, pg_temp
set statement_timeout = '15s'
as $$
declare
  c_max    constant int := 2000;
  c_letras constant int := 1000000;  -- tope de tamaño del resultado
  v_letras bigint := 0;
  v_sql    text := regexp_replace(coalesce(p_sql, ''), '^\s+|[;\s]+$', '', 'g');
  v_ini    timestamptz := clock_timestamp();
  c        refcursor;
  r        record;
  j        json;
  v_cols   json;
  v_filas  json[] := '{}';
  v_corta  boolean := false;
begin
  if v_sql !~* '^(select|with)\M' then raise exception 'CRM: solo se permiten consultas SELECT o WITH'; end if;
  if length(v_sql) > 20000 then raise exception 'CRM: la consulta es demasiado larga'; end if;
  if position(';' in v_sql) > 0 then raise exception 'CRM: solo una consulta a la vez, sin punto y coma'; end if;
  if v_sql ~ '--|/\*' then raise exception 'CRM: escribe la consulta sin comentarios'; end if;  -- esconderían un nombre de esquema
  -- Segunda barrera; la primera son los permisos del rol. Catálogos, configuración, otros esquemas y funciones que no son de análisis.
  if v_sql ~* '\m(pg_\w+|information_schema|current_setting|set_config|dblink\w*|lo_(import|export|creat\w*|open|get|put|unlink|from_bytea)|ts_stat|ts_rewrite|repeat|lpad|rpad|format|query_to_\w+|table_to_\w+|cursor_to_\w+|schema_to_\w+|database_to_\w+)\M'
     or v_sql ~* '\m(public|auth|vault|extensions|storage|realtime|graphql\w*|net|cron)"?\s*\.' or v_sql ~* 'u&["'']' then
    raise exception 'CRM: la consulta usa algo que no está permitido; usa solo las vistas de analitica';
  end if;
  -- La API deja en la sesión los encabezados de la petición, con la llave de servicio, y cualquier rol puede leerlos.
  -- Se borran antes de correr la consulta: aunque alguien esquive el filtro de arriba, la llave ya no está en la sesión.
  perform set_config('request.headers', '', true), set_config('request.cookies', '', true), set_config('app.settings.jwt_secret', '', true);
  perform set_config('transaction_read_only', 'on', true);
  open c no scroll for execute v_sql;  -- un cursor solo admite UNA consulta que lea
  loop
    fetch c into r;
    exit when not found;
    if cardinality(v_filas) >= c_max then v_corta := true; exit; end if;
    j := row_to_json(r);
    v_letras := v_letras + length(j::text);
    if v_letras > c_letras then
      if cardinality(v_filas) = 0 then raise exception 'CRM: un solo renglón es demasiado grande; pide menos texto'; end if;
      v_corta := true; exit;
    end if;
    if v_cols is null then select json_agg(k order by n) into v_cols from json_object_keys(j) with ordinality t(k, n); end if;
    v_filas := v_filas || (select json_agg(e.value order by e.n) from json_each(j) with ordinality e(key, value, n));
  end loop;
  close c;
  return json_build_object('columnas', coalesce(v_cols, '[]'::json), 'renglones', array_to_json(v_filas), 'truncado', v_corta,
                           'ms', round(extract(epoch from clock_timestamp() - v_ini) * 1000));
end $$;
revoke execute on function public.chat_consultar(text) from public, anon, authenticated;
grant execute on function public.chat_consultar(text) to service_role;
grant create on schema public to analista_ia;
alter function public.chat_consultar(text) owner to analista_ia;
revoke create on schema public from analista_ia;
