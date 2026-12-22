-- C-02 · Paso 7 de 8 · Mantenimiento de ventas. EJECÚTALO SOLO, fuera de una transacción.
-- DEBE DEVOLVER: "Success. No rows returned".
--   El paso 2 reescribió la zona de muchos renglones de ventas. Sin esto el planificador estima mal y el índice
--   cubriente de 0018 tiene que revisar la tabla (el tablero vuelve a tardar).

vacuum (analyze) public.ventas;
