-- C-02 · Paso 5 de 8 · Metas por fuente, por EDN y por subsegmento (D-47, D-48)
-- DEBE DEVOLVER: 13 (meses de dic 2026 a dic 2027). metas_fuente queda con 39 renglones (13 meses x 3 fuentes).
--   Con false no sobrescribe metas existentes, igual que la primera carga del script.
--   Si el paso 1 dio metas_fuente > 0, cambia false por true (sobrescribe ediciones manuales, T-14).

set statement_timeout = '15min';
select public.generar_metas(false);
