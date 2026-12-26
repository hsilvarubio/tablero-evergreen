-- C-05b · Instrucción del chat: en "¿dónde…?" y "¿qué… explica…?", primero cada dimensión por separado (D-96). Idempotente.
-- Pegar en el SQL Editor como UTF-8. Requiere 0033 y 0034. Agrega una regla antes de la de los seguimientos: si alguien ya quitó o editó ese renglón, no cambia nada.
-- Si después reescriben o borran la regla, no la vuelvas a correr: la agregaría otra vez.

do $$
begin
  if length('ñ') <> 1 then
    raise exception 'Este archivo se pegó con la codificación equivocada (la ñ llegó como %). Ábrelo como UTF-8 y vuelve a pegarlo.', 'ñ';
  end if;
end $$;

-- El chat se iba directo a los cruces y omitía el caso más grande de una dimensión completa.
update public.configuracion
set valor = replace(valor, '- En los seguimientos ("¿y en Chihuahua?") conserva',
$texto$- Ante "¿dónde…?" o "¿qué… explica…?", revisa primero cada dimensión por separado: sucursal, zona, línea de negocio, segmento, subsegmento y marca. Hazlo en una sola consulta, con un bloque por dimensión. Crúzalas solo después, y solo si el cruce agrega algo. La conclusión nombra, en cada dimensión relevante, el elemento que más pesa; sus cifras van en cifras o en la tabla. Si en una dimensión no hay ninguno, dilo.
- En los seguimientos ("¿y en Chihuahua?") conserva$texto$)
where clave = 'chat_instrucciones'
  and valor not like '%revisa primero cada dimensión por separado%';
