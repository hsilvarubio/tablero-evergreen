-- C-02 · Paso 2 de 8 · Zonas POR PARTES (0019). Requiere haber pegado 0019_c02_zonas_por_partes.sql.
-- PREFERIDO: no uses este archivo; corre `python scripts/cargar_datos.py --entorno prod --carpeta … --solo recalculos`
--   (C-02-produccion.md §2c), que hace estos mismos pasos y después los 3 a 6.
-- Si hay que hacerlo a mano: selecciona y ejecuta UNA sentencia a la vez, en orden (cada una es su propia transacción).
-- DEBE DEVOLVER:
--   recalcular_zonas_sin_ventas(): una celda vacía (void), ~10 s.
--   recalcular_zonas_mes(a, m): renglones que cambiaron de zona en ese mes (10 mil a 32 mil la primera vez; 0 si ya
--   estaba). Cada una tarda segundos (en dev, de 1.7 s a 7.7 s con todas las zonas vacías).
-- NO uses `select public.recalcular_zonas();` de una sola vez: en producción no terminó en 15 min.

-- Antes: confirma que los meses de ventas son ene 2025 a dic 2026 (24 renglones). Si sale otro mes, agrégalo abajo.
select anio, mes, count(*) from public.ventas group by 1, 2 order by 1, 2;

select public.recalcular_zonas_sin_ventas();

select public.recalcular_zonas_mes(2025, 1);
select public.recalcular_zonas_mes(2025, 2);
select public.recalcular_zonas_mes(2025, 3);
select public.recalcular_zonas_mes(2025, 4);
select public.recalcular_zonas_mes(2025, 5);
select public.recalcular_zonas_mes(2025, 6);
select public.recalcular_zonas_mes(2025, 7);
select public.recalcular_zonas_mes(2025, 8);
select public.recalcular_zonas_mes(2025, 9);
select public.recalcular_zonas_mes(2025, 10);
select public.recalcular_zonas_mes(2025, 11);
select public.recalcular_zonas_mes(2025, 12);
select public.recalcular_zonas_mes(2026, 1);
select public.recalcular_zonas_mes(2026, 2);
select public.recalcular_zonas_mes(2026, 3);
select public.recalcular_zonas_mes(2026, 4);
select public.recalcular_zonas_mes(2026, 5);
select public.recalcular_zonas_mes(2026, 6);
select public.recalcular_zonas_mes(2026, 7);
select public.recalcular_zonas_mes(2026, 8);
select public.recalcular_zonas_mes(2026, 9);
select public.recalcular_zonas_mes(2026, 10);
select public.recalcular_zonas_mes(2026, 11);
select public.recalcular_zonas_mes(2026, 12);
