-- C-05b · Qué cuenta como llanta y cómo se desglosan las líneas de negocio en el chat (D-99). Idempotente.
-- Pegar en el SQL Editor como UTF-8. Requiere 0032 a 0035. Solo cambia el texto original: si alguien ya lo editó en la base, no lo pisa.

do $$
begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

insert into analitica.glosario (termino, definicion, como_se_calcula, columnas) values
  ('Llantas', 'Llanta Camión más Llanta AyC (auto y camioneta), en piezas. Es lo que se entiende por "llantas" si no aclaran.',
   'linea_negocio in (''LlantaCamion'', ''LlantaAyC''). LlantaAgricola y LlantaMueveTierra solo si las piden por nombre. Nunca LlantasPolizasAyC (pólizas de garantía), Renovado, AceiteLub, Otros ni TallerServicio.',
   'ventas.linea_negocio, ventas.unidades'),
  ('Llanta de camión', 'Solo la línea Llanta Camión: la del Plan de Choque.', 'linea_negocio = ''LlantaCamion''', 'ventas.linea_negocio'),
  ('Líneas de negocio', 'Las principales son Llanta Camión, Llanta AyC y Taller. Las demás se juntan en "Otras".',
   'case linea_negocio when ''LlantaCamion'' then ''Llanta Camión'' when ''LlantaAyC'' then ''Llanta AyC'' when ''TallerServicio'' then ''Taller'' else ''Otras'' end. Todo desglose por línea lleva esas cuatro. Otras: AceiteLub, Otros, LlantasPolizasAyC, LlantaMueveTierra, LlantaAgricola y Renovado; se detallan solo si las piden.',
   'ventas.linea_negocio')
on conflict (termino) do nothing;

update analitica.glosario
set como_se_calcula = 'sum(unidades). En TallerServicio son servicios, no llantas: para hablar de llantas usa la definición de Llantas.'
where termino = 'Unidades'
  and como_se_calcula = 'sum(unidades). En TallerServicio son servicios, no llantas: para hablar de llantas filtra la línea de negocio.';

update analitica.glosario
set como_se_calcula = 'sum(venta), con todas las líneas de negocio si no aclaran cuál. Los renglones negativos son devoluciones y ya restan; no se quitan.'
where termino = 'Venta'
  and como_se_calcula = 'sum(venta). Los renglones negativos son devoluciones y ya restan; no se quitan.';

update public.configuracion
set valor = replace(valor, '- Los totales incluyen todas las líneas de negocio, salvo que pregunten por llantas o por el Plan de Choque. Las unidades solo se comparan dentro de llantas.',
$texto$- La venta en pesos incluye todas las líneas de negocio, salvo que pregunten por una. "Llantas" sin aclarar es Llanta Camión más Llanta AyC; "llanta de camión" y el Plan de Choque son solo Llanta Camión. Las unidades solo se comparan dentro de llantas.
- Los desgloses por línea llevan Llanta Camión, Llanta AyC, Taller y "Otras" (la suma de las demás). Detalla otra línea solo si la piden por nombre.
- Si la pregunta no aclara la línea de negocio, di en "Cómo lo calculé" cuáles tomaste.$texto$)
where clave = 'chat_instrucciones';

-- "Cerrado" es solo el cierre de mes del sistema (D-86): el chat lo decía de meses que nada más habían terminado.
-- Va aparte para que entre también donde ya se aplicó la primera versión de este archivo.
update public.configuracion
set valor = replace(valor, '- En los seguimientos ("¿y en Chihuahua?") conserva',
$texto$- "Cerrado" o "mes cerrado" se dice solo del cierre de mes del sistema (cierres_mes con estado 'cerrado'). De un mes que ya terminó di "mes completo" o "mes terminado".
- En los seguimientos ("¿y en Chihuahua?") conserva$texto$)
where clave = 'chat_instrucciones'
  and valor not like '%se dice solo del cierre de mes del sistema%';
