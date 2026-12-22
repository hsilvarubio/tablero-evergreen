-- C-02 · Paso 4 de 8 · Congelar las cuentas base (D-46). SOLO si el paso 1 dio cuentas_base = 0.
-- DEBE DEVOLVER: un jsonb con
--   "meses": 12, "cuentas": 2771, "cuentas_historico": 0,
--   "lista_meses": "2025-12,2026-01,2026-02,2026-03,2026-04,2026-05,2026-06,2026-07,2026-08,2026-09,2026-10,2026-11",
--   "bases": con las claves F1, F3, TOTAL y SUB:CUENTAS MEDIANAS O REGIONALES, SUB:GRANDES TRANSPORTISTAS,
--            SUB:MACRO TRANSPORTISTAS, SUB:MEDIANOS TRANSPORTISTAS.
--   Si "meses" no es 12 o "cuentas" no es 2771, detente y avisa con el resultado exacto.

set statement_timeout = '15min';
select public.congelar_base();
