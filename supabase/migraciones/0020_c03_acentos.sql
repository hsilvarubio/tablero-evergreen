-- C-03 E1 · Acentos y ñ (D-79)
-- Producción mostraba "año", "·" y "qué bajó" con doble codificación: el SQL de C-02 se pegó en el
-- SQL Editor leído como Latin-1/Windows-1252, y los literales de las funciones quedaron dañados.
-- Dev no tiene el daño (aplicar_migraciones.py lee UTF-8).
--
-- 1) Candado: si este archivo se pega con la codificación equivocada, 'ñ' llega como dos caracteres
--    y la migración se detiene antes de cambiar nada.
-- 2) Repara en sitio, solo donde hay daño: cuerpos de funciones y vistas de public, y los textos de una
--    lista cerrada de tablas que solo escriben migraciones o funciones (catálogos, configuración, metas,
--    bitácora de expedientes). En las demás (ERP, nombres de clientes, texto capturado en la app, que ya
--    llega en UTF-8) solo cuenta y avisa, para revisarlas a mano.
--    Límite: no revisa valores por omisión de columnas, comentarios ni políticas (hoy ninguno lleva acentos).
-- Idempotente: sin daño no cambia nada.

do $$ begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

-- Pares (texto dañado → texto correcto) de Latin-1/Windows-1252, escritos con escapes para que el
-- archivo no contenga las secuencias que busca (D-79). Las secuencias largas van primero.
create or replace function pg_temp.desdoblar(t text) returns text language plpgsql immutable as $f$
declare r record; s text := t;
begin
  if s is null or s !~ U&'[\00C3\00C2\00E2\00C5\00CB]' then return s; end if;
  for r in select * from (values
    (1, U&'\00E2\20AC\201C', U&'\2013'),
    (2, U&'\00E2\0080\0093', U&'\2013'),
    (3, U&'\00E2\20AC\201D', U&'\2014'),
    (4, U&'\00E2\0080\0094', U&'\2014'),
    (5, U&'\00E2\20AC\00A6', U&'\2026'),
    (6, U&'\00E2\0080\00A6', U&'\2026'),
    (7, U&'\00E2\20AC\0153', U&'\201C'),
    (8, U&'\00E2\0080\009C', U&'\201C'),
    (9, U&'\00E2\20AC\009D', U&'\201D'),
    (10, U&'\00E2\0080\009D', U&'\201D'),
    (11, U&'\00E2\20AC\02DC', U&'\2018'),
    (12, U&'\00E2\0080\0098', U&'\2018'),
    (13, U&'\00E2\20AC\2122', U&'\2019'),
    (14, U&'\00E2\0080\0099', U&'\2019'),
    (15, U&'\00E2\20AC\00A2', U&'\2022'),
    (16, U&'\00E2\0080\00A2', U&'\2022'),
    (17, U&'\00E2\2020\2019', U&'\2192'),
    (18, U&'\00E2\0086\0092', U&'\2192'),
    (19, U&'\00E2\2030\00A4', U&'\2264'),
    (20, U&'\00E2\0089\00A4', U&'\2264'),
    (21, U&'\00E2\2030\00A5', U&'\2265'),
    (22, U&'\00E2\0089\00A5', U&'\2265'),
    (23, U&'\00E2\0153\201C', U&'\2713'),
    (24, U&'\00E2\009C\0093', U&'\2713'),
    (25, U&'\00E2\201A\00AC', U&'\20AC'),
    (26, U&'\00E2\0082\00AC', U&'\20AC'),
    (27, U&'\00C2\00A0', U&'\00A0'),
    (28, U&'\00C2\00A1', U&'\00A1'),
    (29, U&'\00C2\00A2', U&'\00A2'),
    (30, U&'\00C2\00A3', U&'\00A3'),
    (31, U&'\00C2\00A4', U&'\00A4'),
    (32, U&'\00C2\00A5', U&'\00A5'),
    (33, U&'\00C2\00A6', U&'\00A6'),
    (34, U&'\00C2\00A7', U&'\00A7'),
    (35, U&'\00C2\00A8', U&'\00A8'),
    (36, U&'\00C2\00A9', U&'\00A9'),
    (37, U&'\00C2\00AA', U&'\00AA'),
    (38, U&'\00C2\00AB', U&'\00AB'),
    (39, U&'\00C2\00AC', U&'\00AC'),
    (40, U&'\00C2\00AD', U&'\00AD'),
    (41, U&'\00C2\00AE', U&'\00AE'),
    (42, U&'\00C2\00AF', U&'\00AF'),
    (43, U&'\00C2\00B0', U&'\00B0'),
    (44, U&'\00C2\00B1', U&'\00B1'),
    (45, U&'\00C2\00B2', U&'\00B2'),
    (46, U&'\00C2\00B3', U&'\00B3'),
    (47, U&'\00C2\00B4', U&'\00B4'),
    (48, U&'\00C2\00B5', U&'\00B5'),
    (49, U&'\00C2\00B6', U&'\00B6'),
    (50, U&'\00C2\00B7', U&'\00B7'),
    (51, U&'\00C2\00B8', U&'\00B8'),
    (52, U&'\00C2\00B9', U&'\00B9'),
    (53, U&'\00C2\00BA', U&'\00BA'),
    (54, U&'\00C2\00BB', U&'\00BB'),
    (55, U&'\00C2\00BC', U&'\00BC'),
    (56, U&'\00C2\00BD', U&'\00BD'),
    (57, U&'\00C2\00BE', U&'\00BE'),
    (58, U&'\00C2\00BF', U&'\00BF'),
    (59, U&'\00C3\20AC', U&'\00C0'),
    (60, U&'\00C3\0080', U&'\00C0'),
    (61, U&'\00C3\0081', U&'\00C1'),
    (62, U&'\00C3\201A', U&'\00C2'),
    (63, U&'\00C3\0082', U&'\00C2'),
    (64, U&'\00C3\0192', U&'\00C3'),
    (65, U&'\00C3\0083', U&'\00C3'),
    (66, U&'\00C3\201E', U&'\00C4'),
    (67, U&'\00C3\0084', U&'\00C4'),
    (68, U&'\00C3\2026', U&'\00C5'),
    (69, U&'\00C3\0085', U&'\00C5'),
    (70, U&'\00C3\2020', U&'\00C6'),
    (71, U&'\00C3\0086', U&'\00C6'),
    (72, U&'\00C3\2021', U&'\00C7'),
    (73, U&'\00C3\0087', U&'\00C7'),
    (74, U&'\00C3\02C6', U&'\00C8'),
    (75, U&'\00C3\0088', U&'\00C8'),
    (76, U&'\00C3\2030', U&'\00C9'),
    (77, U&'\00C3\0089', U&'\00C9'),
    (78, U&'\00C3\0160', U&'\00CA'),
    (79, U&'\00C3\008A', U&'\00CA'),
    (80, U&'\00C3\2039', U&'\00CB'),
    (81, U&'\00C3\008B', U&'\00CB'),
    (82, U&'\00C3\0152', U&'\00CC'),
    (83, U&'\00C3\008C', U&'\00CC'),
    (84, U&'\00C3\008D', U&'\00CD'),
    (85, U&'\00C3\017D', U&'\00CE'),
    (86, U&'\00C3\008E', U&'\00CE'),
    (87, U&'\00C3\008F', U&'\00CF'),
    (88, U&'\00C3\0090', U&'\00D0'),
    (89, U&'\00C3\2018', U&'\00D1'),
    (90, U&'\00C3\0091', U&'\00D1'),
    (91, U&'\00C3\2019', U&'\00D2'),
    (92, U&'\00C3\0092', U&'\00D2'),
    (93, U&'\00C3\201C', U&'\00D3'),
    (94, U&'\00C3\0093', U&'\00D3'),
    (95, U&'\00C3\201D', U&'\00D4'),
    (96, U&'\00C3\0094', U&'\00D4'),
    (97, U&'\00C3\2022', U&'\00D5'),
    (98, U&'\00C3\0095', U&'\00D5'),
    (99, U&'\00C3\2013', U&'\00D6'),
    (100, U&'\00C3\0096', U&'\00D6'),
    (101, U&'\00C3\2014', U&'\00D7'),
    (102, U&'\00C3\0097', U&'\00D7'),
    (103, U&'\00C3\02DC', U&'\00D8'),
    (104, U&'\00C3\0098', U&'\00D8'),
    (105, U&'\00C3\2122', U&'\00D9'),
    (106, U&'\00C3\0099', U&'\00D9'),
    (107, U&'\00C3\0161', U&'\00DA'),
    (108, U&'\00C3\009A', U&'\00DA'),
    (109, U&'\00C3\203A', U&'\00DB'),
    (110, U&'\00C3\009B', U&'\00DB'),
    (111, U&'\00C3\0153', U&'\00DC'),
    (112, U&'\00C3\009C', U&'\00DC'),
    (113, U&'\00C3\009D', U&'\00DD'),
    (114, U&'\00C3\017E', U&'\00DE'),
    (115, U&'\00C3\009E', U&'\00DE'),
    (116, U&'\00C3\0178', U&'\00DF'),
    (117, U&'\00C3\009F', U&'\00DF'),
    (118, U&'\00C3\00A0', U&'\00E0'),
    (119, U&'\00C3\00A1', U&'\00E1'),
    (120, U&'\00C3\00A2', U&'\00E2'),
    (121, U&'\00C3\00A3', U&'\00E3'),
    (122, U&'\00C3\00A4', U&'\00E4'),
    (123, U&'\00C3\00A5', U&'\00E5'),
    (124, U&'\00C3\00A6', U&'\00E6'),
    (125, U&'\00C3\00A7', U&'\00E7'),
    (126, U&'\00C3\00A8', U&'\00E8'),
    (127, U&'\00C3\00A9', U&'\00E9'),
    (128, U&'\00C3\00AA', U&'\00EA'),
    (129, U&'\00C3\00AB', U&'\00EB'),
    (130, U&'\00C3\00AC', U&'\00EC'),
    (131, U&'\00C3\00AD', U&'\00ED'),
    (132, U&'\00C3\00AE', U&'\00EE'),
    (133, U&'\00C3\00AF', U&'\00EF'),
    (134, U&'\00C3\00B0', U&'\00F0'),
    (135, U&'\00C3\00B1', U&'\00F1'),
    (136, U&'\00C3\00B2', U&'\00F2'),
    (137, U&'\00C3\00B3', U&'\00F3'),
    (138, U&'\00C3\00B4', U&'\00F4'),
    (139, U&'\00C3\00B5', U&'\00F5'),
    (140, U&'\00C3\00B6', U&'\00F6'),
    (141, U&'\00C3\00B7', U&'\00F7'),
    (142, U&'\00C3\00B8', U&'\00F8'),
    (143, U&'\00C3\00B9', U&'\00F9'),
    (144, U&'\00C3\00BA', U&'\00FA'),
    (145, U&'\00C3\00BB', U&'\00FB'),
    (146, U&'\00C3\00BC', U&'\00FC'),
    (147, U&'\00C3\00BD', U&'\00FD'),
    (148, U&'\00C3\00BE', U&'\00FE'),
    (149, U&'\00C3\00BF', U&'\00FF')
  ) as p(orden, mal, bien) order by orden loop
    s := replace(s, r.mal, r.bien);
  end loop;
  return s;
end $f$;

do $$
declare
  f record; v record; col record; n bigint; def text; arreglada text;
  -- Orden: primero las tablas referenciadas por llaves foráneas (subsegmentos, zonas): sus hijas
  -- (cuentas.subsegmento, cuentas.zona) se corrigen por la cascada.
  reparar text[] := array['subsegmentos','zonas','configuracion','dias_inhabiles','ejecutivas_negociacion',
                          'expediente_eventos','metas_detalle','metas_fuente','bases_mensuales'];
begin
  -- Funciones de public (no las de extensiones)
  for f in select p.oid from pg_proc p join pg_namespace s on s.oid = p.pronamespace
            where s.nspname = 'public' and p.prokind in ('f','p')
              and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e')
  loop
    def := pg_get_functiondef(f.oid);
    arreglada := pg_temp.desdoblar(def);
    if arreglada is distinct from def then
      execute arreglada;
      raise notice 'D-79: función reparada %', f.oid::regprocedure;
    end if;
  end loop;

  -- Vistas de public (conservan sus opciones, p. ej. security_invoker)
  for v in select c.oid, c.relname, c.reloptions from pg_class c join pg_namespace s on s.oid = c.relnamespace
            where s.nspname = 'public' and c.relkind = 'v'
  loop
    def := pg_get_viewdef(v.oid);
    arreglada := pg_temp.desdoblar(def);
    if arreglada is distinct from def then
      execute format('create or replace view %I.%I%s as %s', 'public', v.relname,
                     coalesce(' with (' || array_to_string(v.reloptions, ', ') || ')', ''), arreglada);
      raise notice 'D-79: vista reparada %', v.oid::regclass;
    end if;
  end loop;

  -- Subsegmento con el renglón correcto y el dañado a la vez: las cuentas pasan al correcto y se borra el dañado
  -- (si no, el update de la llave primaria chocaría).
  for col in select s.subsegmento as mal, pg_temp.desdoblar(s.subsegmento) as bien from public.subsegmentos s
              where s.subsegmento is distinct from pg_temp.desdoblar(s.subsegmento)
                and exists (select 1 from public.subsegmentos x where x.subsegmento = pg_temp.desdoblar(s.subsegmento))
  loop
    update public.cuentas set subsegmento = col.bien where subsegmento = col.mal;
    delete from public.subsegmentos where subsegmento = col.mal;
    raise notice 'D-79: subsegmento dañado duplicado unido al correcto: %', col.bien;
  end loop;

  -- Textos de la lista cerrada; columnas no generadas. Disparadores en ellas: solo el de saldo vencido de
  -- configuracion (0021), que no hace nada salvo para su propia clave.
  for col in select k.table_name, k.column_name
               from information_schema.columns k
               join unnest(reparar) with ordinality as r(tabla, orden) on r.tabla = k.table_name
              where k.table_schema = 'public' and k.data_type in ('text', 'character varying') and k.is_generated = 'NEVER'
              order by r.orden, k.ordinal_position
  loop
    execute format('update public.%I set %I = pg_temp.desdoblar(%I) where %I is distinct from pg_temp.desdoblar(%I)',
                   col.table_name, col.column_name, col.column_name, col.column_name, col.column_name);
    get diagnostics n = row_count;
    if n > 0 then raise notice 'D-79: %.%: % renglones reparados', col.table_name, col.column_name, n; end if;
  end loop;

  -- Las demás tablas: solo cuenta y avisa (datos del ERP, nombres de clientes, texto capturado).
  for col in select k.table_name, k.column_name
               from information_schema.columns k
               join information_schema.tables t on t.table_schema = k.table_schema and t.table_name = k.table_name
              where k.table_schema = 'public' and t.table_type = 'BASE TABLE'
                and k.data_type in ('text', 'character varying') and not (k.table_name = any(reparar))
              order by k.table_name, k.ordinal_position
  loop
    execute format('select count(*) from public.%I where %I ~ %L', col.table_name, col.column_name, U&'[\00C3\00C2].')
      into n;
    if n > 0 then
      raise notice 'D-79: %.% tiene % renglones con esas secuencias; no se tocan, revísalos a mano',
        col.table_name, col.column_name, n;
    end if;
  end loop;
end $$;

-- Verificación (debe dar 0 en las dos columnas):
-- select (select count(*) from pg_proc p join pg_namespace s on s.oid = p.pronamespace
--          where s.nspname = 'public' and p.prosrc ~ U&'[\00C3\00C2].') as funciones,
--        (select count(*) from pg_views where schemaname = 'public' and definition ~ U&'[\00C3\00C2].') as vistas;
