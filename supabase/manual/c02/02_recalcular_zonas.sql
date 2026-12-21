-- C-02 · Paso 2 de 8 · Zonas de clientes, ventas, histórico, prospectos y cuentas
-- DEBE DEVOLVER: una celda vacía (la función es void). Tarda varios minutos con la serie completa.
--   Es el paso que se cortó en el script (ReadTimeout a los 120 s). Se puede repetir sin riesgo: solo cambia
--   renglones cuya zona no coincide. Si la base sí lo terminó aunque el script se cortara, esta vez es rápido.

set statement_timeout = '15min';
select public.recalcular_zonas();
