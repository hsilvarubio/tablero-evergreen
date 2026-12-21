-- C-02 · Paso 1 de 8 · Revisión previa (solo lectura)
-- DEBE DEVOLVER: un renglón con cuentas_base = 0 y metas_fuente = 0.
--   La corrida 3 se cortó antes de congelar la base y generar las metas.
--   Si cuentas_base > 0: NO corras el paso 4 (la base ya existe; recongelar es decisión del admin, D-46).
--   Si metas_fuente > 0: en el paso 5 usa generar_metas(true) en lugar de false.

select (select count(*) from public.cuentas_base) as cuentas_base,
       (select count(*) from public.metas_fuente) as metas_fuente;
