# C04-E5 — Pendientes técnicos y visuales de C-03

## Pasos
1. `0009_expedientes.sql`: agrega `drop function if exists kanban_expedientes(...)` antes de recrearla, para que las migraciones vuelvan a ser idempotentes (`test_migraciones_idempotentes` y `…no_otorgan_a_anon_tras_reaplicar`).
2. `test_c02_e2::test_control_real_diciembre_al_19`: que el control no dependa de una fecha fija (compara contra lo que haya cargado).
3. Defectos visuales pendientes de C-02/C-03: columna "Mezcla HK / GY / Econ. %" cortada en "Por subsegmento"; "Margen % (obj. 11)" en 3 líneas en "Por segmento"; etiqueta larga de "Monto potencial" en la interacción a 390 px; F2 vista Año ene–sep sin "sin datos"; barra de pestañas a todo el ancho; "EDN asignado" (zona) junto a "Abreviacion" en la ficha: muestra uno solo, "EDN asignado (Abreviacion)", y la zona aparte.
4. Un EDN inactivo con Abreviacion aparece como "EDN inactivo" (no "Abreviacion sin EDN").

## Criterios de aceptación
- Todas las pruebas pasan, sin las 3 excepciones conocidas de C-03.
- La galería no muestra los defectos listados.
