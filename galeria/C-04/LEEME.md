# Galería C-04

Capturas del 23 dic 2026 contra **desarrollo** (`http://localhost:8080`) con usuarios y datos `PRUEBA_`. Guion: `python -m pytest tests/e2e/guiones/galeria_c04.py -q -s -p no:cacheprovider`.
Los `.png` no se versionan: varias listas muestran clientes de dev. En Admin nunca se confirma la carga: se llega al resumen y se cancela.

Revisión automática en cada captura: 0 errores de página o consola, 0 respuestas >= 400, 0 textos con codificación dañada y 0 desbordes de la página. Los desplazamientos dentro de tablas se anotan abajo.

La primera corrida encontró tablas cortadas, "sin datos" en el mes en curso y controles de menos de 44 px; se corrigieron y estas capturas son posteriores.

## E1 · F2 con crédito a un EDN

- `E1-tablero-1440.png`: tablero de Dirección completo a 1440.
- `E1-otros-1440.png`: sección "Otros" con "Cuentas nuevas sin EDN" y su liga. Sin defectos.
- `E1-lista-sin-edn-1440.png`: lista de F2 en la pestaña "Sin EDN" (E5: la barra de pestañas mide 312 px, no todo el ancho).
- `E1-tablero-390.png`: tablero de Dirección completo a 390. "Por subsegmento" y "Desempeño por EDN" se desplazan dentro de su caja.
- `E1-otros-390.png`: sección "Otros" con "Cuentas nuevas sin EDN" y su liga. Sin defectos.
- `E1-lista-sin-edn-390.png`: lista de F2 en la pestaña "Sin EDN" (E5: la barra de pestañas mide 312 px, no todo el ancho).

## E2 · Cargar Clientes (CRM)

- `E2-admin-resumen-1440.png`: Admin completo con el resumen de un archivo sintético; "Confirmar carga" deshabilitado y aviso de archivo parcial.
- `E2-resumen-1440.png`: solo el resumen. Sin defectos.
- `E2-resumen-390.png`: el resumen a 390. "Congelar cuentas base" (solo Admin) sigue de 20 px.
- `E2-cancelada-1440.png`: después de Cancelar: "Carga cancelada" y las últimas cargas sin cambios.

## E3 · Listas según el dispositivo

- `E3-clientes-1440-tabla.png`: Clientes y prospectos, tabla a 1440. Sin defectos.
- `E3-clientes-1440-tarjetas.png`: Clientes y prospectos, tarjetas a 1440. Sin defectos.
- `E3-clientes-1024-tabla.png`: Clientes y prospectos, tabla a 1024. Sin defectos.
- `E3-clientes-1024-tarjetas.png`: Clientes y prospectos, tarjetas a 1024. Sin defectos.
- `E3-clientes-390-tabla.png`: Clientes y prospectos, tabla a 390. Vista no automática en celular: la tabla se desplaza dentro de su caja.
- `E3-clientes-390-tarjetas.png`: Clientes y prospectos, tarjetas a 390. Sin defectos.
- `E3-agenda-1440-tabla.png`: Agenda de hoy, tabla a 1440. Sin defectos.
- `E3-agenda-1440-tarjetas.png`: Agenda de hoy, tarjetas a 1440. Sin defectos.
- `E3-agenda-1024-tabla.png`: Agenda de hoy, tabla a 1024. Sin defectos.
- `E3-agenda-1024-tarjetas.png`: Agenda de hoy, tarjetas a 1024. Sin defectos.
- `E3-agenda-390-tabla.png`: Agenda de hoy, tabla a 390. Vista no automática en celular: la tabla se desplaza dentro de su caja.
- `E3-agenda-390-tarjetas.png`: Agenda de hoy, tarjetas a 390. Las tarjetas caben; más abajo una tabla auxiliar se desplaza 46 px dentro de su caja.
- `E3-incorporacion-1440-tabla.png`: Incorporación, tabla a 1440. Sin defectos.
- `E3-incorporacion-1440-tarjetas.png`: Incorporación, tarjetas a 1440. Sin defectos.
- `E3-incorporacion-1024-tabla.png`: Incorporación, tabla a 1024. Sin defectos.
- `E3-incorporacion-1024-tarjetas.png`: Incorporación, tarjetas a 1024. Los 8 estatus no caben: el tablero se desplaza dentro de su caja; a 1024 la vista automática es la tabla.
- `E3-incorporacion-390-tabla.png`: Incorporación, tabla a 390. Vista no automática en celular: la tabla se desplaza dentro de su caja.
- `E3-incorporacion-390-tarjetas.png`: Incorporación, tarjetas a 390. Sin defectos.
- `E3-negociaciones-1440-tabla.png`: Negociaciones, tabla a 1440. Sin defectos.
- `E3-negociaciones-1440-tarjetas.png`: Negociaciones, tarjetas a 1440. Sin defectos.
- `E3-negociaciones-1024-tabla.png`: Negociaciones, tabla a 1024. Sin defectos.
- `E3-negociaciones-1024-tarjetas.png`: Negociaciones, tarjetas a 1024. Sin defectos.
- `E3-negociaciones-390-tabla.png`: Negociaciones, tabla a 390. Vista no automática en celular: la tabla se desplaza dentro de su caja.
- `E3-negociaciones-390-tarjetas.png`: Negociaciones, tarjetas a 390. Sin defectos.
- `E3-cuentas-nuevas-1440-tabla.png`: Cuentas nuevas de F2, lista "Todas", tabla a 1440. Sin defectos.
- `E3-cuentas-nuevas-1440-tarjetas.png`: Cuentas nuevas de F2, lista "Todas", tarjetas a 1440. Sin defectos.
- `E3-cuentas-nuevas-1024-tabla.png`: Cuentas nuevas de F2, lista "Todas", tabla a 1024. Sin defectos.
- `E3-cuentas-nuevas-1024-tarjetas.png`: Cuentas nuevas de F2, lista "Todas", tarjetas a 1024. Sin defectos.
- `E3-cuentas-nuevas-390-tabla.png`: Cuentas nuevas de F2, lista "Todas", tabla a 390. Vista no automática en celular: la tabla se desplaza dentro de su caja.
- `E3-cuentas-nuevas-390-tarjetas.png`: Cuentas nuevas de F2, lista "Todas", tarjetas a 390. Sin defectos.
- `E3-sin-edn-1440-tabla.png`: Clientes sin EDN asignado, tabla a 1440. Sin defectos.
- `E3-sin-edn-1440-tarjetas.png`: Clientes sin EDN asignado, tarjetas a 1440. Sin defectos.
- `E3-sin-edn-1024-tabla.png`: Clientes sin EDN asignado, tabla a 1024. Sin defectos.
- `E3-sin-edn-1024-tarjetas.png`: Clientes sin EDN asignado, tarjetas a 1024. Sin defectos.
- `E3-sin-edn-390-tabla.png`: Clientes sin EDN asignado, tabla a 390. Vista no automática en celular: la tabla se desplaza dentro de su caja.
- `E3-sin-edn-390-tarjetas.png`: Clientes sin EDN asignado, tarjetas a 390. Sin defectos.
- `E3-hoy-te-toca-1440.png`: inicio del EDN con "Hoy te toca" en tabla. Sin defectos (la barra inferior fija aparece a media imagen por ser captura completa).
- `E3-hoy-te-toca-390.png`: lo mismo en tarjetas. Sin desborde; una liga de 20 px de alto.

## E5 · Pendientes visuales

- `E5-por-subsegmento-1440.png`: todas las columnas completas, "Mezcla HK / GY / Econ. %" en 2 líneas.
- `E5-por-segmento-1440.png`: "Margen % (obj. 11)" en 2 líneas.
- `E5-f2-anio-1440.png`: F2 en vista Año: "sin datos" en los meses sin renglones de F2, el número en los de neto negativo y 0 en diciembre.
- `E5-por-subsegmento-390.png`: no cabe a 390: se desplaza dentro de su caja.
- `E5-por-segmento-390.png`: "Margen % (obj. 11)" en 2 líneas; la tabla cabe completa.
- `E5-f2-anio-390.png`: F2 en vista Año: "sin datos" en los meses sin renglones de F2, el número en los de neto negativo y 0 en diciembre.
- `E5-interaccion-390.png`: formulario de interacción completo; "Monto potencial al mes ($)" en una línea.
- `E5-interaccion-monto-390.png`: acercamiento: monto y nota alineados.
- `E5-ficha-activo-1440.png`: ficha `PRUEBA_`, "EDN asignado (Abreviacion)" con EDN activo: nombre y Abreviacion. Sin defectos.
- `E5-ficha-activo-390.png`: ficha `PRUEBA_`, "EDN asignado (Abreviacion)" con EDN activo: nombre y Abreviacion. Sin defectos.
- `E5-ficha-inactivo-1440.png`: ficha `PRUEBA_`, "EDN asignado (Abreviacion)" dice "EDN inactivo" y Abreviacion. Sin defectos.
- `E5-ficha-inactivo-390.png`: ficha `PRUEBA_`, "EDN asignado (Abreviacion)" dice "EDN inactivo" y Abreviacion. Sin defectos.
- `E5-ficha-sin-abreviacion-1440.png`: ficha `PRUEBA_`, "EDN asignado (Abreviacion)" dice "Sin Abreviacion". Sin defectos.
- `E5-ficha-sin-abreviacion-390.png`: ficha `PRUEBA_`, "EDN asignado (Abreviacion)" dice "Sin Abreviacion". Sin defectos.
