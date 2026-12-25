-- C-05b · Ajustes del glosario y las instrucciones del chat tras la evaluación (D-96). Idempotente.
-- Pegar en el SQL Editor como UTF-8. Requiere 0032 y 0033. Solo cambia el texto original: si alguien ya lo editó en la base, no lo pisa.

do $$
begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

-- TallerServicio es una línea de negocio, no una marca: sin decirlo, el chat lo filtraba en la columna equivocada.
update analitica.glosario
set como_se_calcula = 'Venta de los N mayores / venta total del periodo. Para ver si subió, compara el acumulado contra el mismo periodo del año anterior, con los N mayores de cada periodo. Marcas: usa solo renglones con linea_negocio <> ''TallerServicio'' y marca <> ''(Predeterminada)'', tanto en los N mayores como en el total, y di que el porcentaje es sobre esa venta.',
    columnas = 'ventas.id_cliente, ventas.marca, ventas.linea_negocio, ventas.venta'
where termino = 'Concentración'
  and columnas = 'ventas.id_cliente, ventas.marca, ventas.venta'
  and como_se_calcula = 'Venta de los N mayores / venta total del periodo. Para ver si subió, compara el acumulado contra el mismo periodo del año anterior, con los N mayores de cada periodo. Marca: excluye TallerServicio y las marcas ''(Predeterminada)''.';

-- A veces mandaba la tabla con título y columnas, pero sin renglones.
update public.configuracion
set valor = replace(valor, '- tabla: cuando haya un desglose; máximo 20 renglones, los más importantes primero.',
  '- tabla: cuando haya un desglose; de 1 a 20 renglones con sus valores, los más importantes primero. Escribe todos los renglones en la misma llamada a responder: nunca la mandes con renglones vacíos. Si no la vas a llenar, pon tabla en null.')
where clave = 'chat_instrucciones';
