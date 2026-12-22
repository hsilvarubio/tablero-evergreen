# Galería C-03

Capturas tomadas el 22 dic 2026 contra **desarrollo** (`http://localhost:8080`, Supabase `pjitaqtizaoajezcagwy`, candado D-36 de `cargar_entorno` y revisión del proyecto en el guion) con los usuarios `PRUEBA_` de cada rol.
Guion reproducible: `tests/e2e/guiones/galeria_c03.py` (una función por épica; `python tests/e2e/guiones/galeria_c03.py E1 E7` corre solo esas). Crea por REST con el admin de servicio: sucursal/región `PRUEBA_SUC1`, clientes `PRUEBA_1001`, `PRUEBA_E7_V1` (vencido $1) y `PRUEBA_E7_V100` (vencido $100), un contacto con puesto, el prospecto `PRUEBA_Carga Pesada Norte` e histórico sep–nov 2025 de `PRUEBA_C1001` (caída). Zonas con `recalcular_zonas_sin_ventas` (no toca `ventas`). Todo se borra al final (`limpiar` + `limpiar_extra`).
Escritorio 1440×900 (página completa). EDN 390×844 (la ventana se alarga al alto del documento). Los PNG y `_observaciones.json` están en `.gitignore`. El tablero muestra ventas reales de dev (agregadas, sin nombres de clientes).

Revisión automática en cada captura (`_observaciones.json`): texto visible sin U+00C3/U+00C2 seguidos de otro carácter, sin `undefined`/`NaN`/`null`, sin desbordes horizontales, sin errores de consola ni respuestas HTTP ≥ 400. **Resultado: 0 en todo**.

## Capturas

| Archivo | Qué muestra | Qué comparar | Diferencias / defectos vistos |
|---|---|---|---|
| E1-01-agenda-edn-hoy-te-toca.png | Inicio del EDN (390 px): Mi avance, "Hoy te toca" con "Recuperar cliente con caída · compra 0% vs año anterior" y "Primer acercamiento · lista objetivo" | C03-E1: "año" y "·" correctos | Acentos, ñ y "·" bien ✔. La tarjeta "Ganadas (1ª compra) mes" parte el rótulo en 2 líneas y las tres tarjetas chicas quedan con rótulos de alturas distintas (menor). |
| E1-02-interaccion-objetivo-de-hoy.png | Registrar interacción (390 px) con "Objetivo de hoy: Entender por qué bajó su compra y recuperar el volumen" | C03-E1: "qué" y "bajó" | Texto íntegro ✔. **Defecto menor:** el rótulo "Monto potencial de compra al mes ($) · opcional" ocupa 2 líneas y su campo queda más abajo que "Nota (opcional)" (campos desalineados). La fecha sale `mm/dd/yyyy` (navegador headless). Franja blanca bajo "Guardar" (igual que C-01/C-02). |
| E1-03-tablero-direccion.png | Tablero de dirección 1440×900 completo | C03-E1 | Sin doble codificación; "Año", "día", "·" bien ✔. Defectos de diseño en E7-01. |
| E7-01-tablero-direccion-completo.png | Tablero completo como dirección, dic 2026 parcial (día hábil 18 de 25) | C03-E7 §5, galería C-02 E2-01 | F3 ya tiene el selector en la línea del título ✔ y "día 25" completo en las 3 ✔. **Sigue de C-02 #1:** en "Por subsegmento" la columna "Mezcla HK / GY / Econ. %" queda cortada ("Econ. %" y los valores "11 / 0 / 8" pegados al borde). En "Por segmento" el encabezado "Margen % (obj. 11)" ocupa 3 líneas y "COMERCIAL SIN CLASIFICAR" también (tabla apretada en la columna derecha). |
| E7-02-fuentes-vista-mes.png | Recorte de F1, F2, F3 en vista Mes | C03-E7: "deben verse iguales" | Selector Mes/Año en la línea del título en las 3 (medido: misma y) ✔; "día 25" dentro de la gráfica en las 3 ✔. **Diferencia:** el título de F3 ("Plazas nuevas (Oriente y Guadalajara)") se parte en 2 líneas, así que su gráfica y renglones quedan ~3 px más abajo que F1/F2: casi igual, no idéntico. "Clientes con venta" en F1/F3 va en dos líneas (rótulo arriba, valor en negritas abajo) mientras los demás renglones son rótulo-izquierda/valor-derecha. |
| E7-03-fuentes-vista-anio.png | Recorte de F1, F2, F3 en vista Año | C03-E7 §5 | Selector en la misma línea también en Año ✔. Meta del mes (raya roja) solo en dic. En F2 ene–sep salen en blanco sin "sin datos" (sigue C-02 #4). |
| E7-04-kpi-clientes-con-venta.png | KPI "Clientes con venta: 455 · −44 vs dic 2025 · +16 vs nov 2026 (a 18 días hábiles)" | D-78 | Dice "(a 18 días hábiles)" y coincide con "Día hábil 18 de 25" ✔. **Defecto menor:** "hábiles)" queda solo en la segunda línea (viuda). |
| E7-05-ficha-vencido-1-con-puesto.png | Ficha (dirección) de `PRUEBA_E7_V1`: saldo $1, vencido $1, contacto "PRUEBA_E7 Laura Contacto · PRUEBA_Jefa de flota" | D-71, D-72 | Sin chip "Con saldo vencido" ✔; "vencido $1" en gris ✔; "Nombre · Puesto" ✔. Potencial/Participación "sin datos" porque el guion no corre `recalcular_potencial` (dato sintético, no defecto). |
| E7-06-ficha-vencido-100.png | Ficha (dirección) de `PRUEBA_E7_V100`: saldo $100 | D-71 | Chip rojo "Con saldo vencido" ✔ y "vencido $100" en rojo ✔. |

## Errores de consola / red

Ninguno: 0 `pageerror`, 0 `console.error/warning`, 0 respuestas ≥ 400 en las 9 capturas.
