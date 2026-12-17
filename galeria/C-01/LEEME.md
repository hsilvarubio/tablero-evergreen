# Galería C-01

Capturas tomadas el 17 dic 2026 contra **desarrollo** (`http://localhost:8080`, Supabase crm-beta-dev) con los usuarios `PRUEBA_` de cada rol.
Guion reproducible: `tests/e2e/guiones/galeria_c01.py` (crea datos sintéticos `PRUEBA_` y los borra al final con `limpiar(adm)`).
Escritorio 1440×900 (página completa); EDN 390×844 (la ventana se alarga al alto del documento para que la barra inferior fija no tape contenido).
Los PNG están en `.gitignore`; las pantallas de Tablero, Clientes y el buscador de Interacción muestran datos reales de dev y **no** se describen por nombre aquí.

## Capturas

| Archivo | Qué muestra | Comparar contra | Diferencias vistas |
|---|---|---|---|
| E3-01-login.png | Inicio de sesión | Main.dc.html (login) | Ninguna relevante. |
| E3-02-menu-admin.png | Menú de admin (7 opciones) y tablero | Main.dc.html | Ninguna. |
| E3-03-menu-direccion.png | Menú de dirección y tablero (con margen y desglose por segmento) | Main.dc.html, Tablero.dc.html | Ver E8-01. |
| E3-04-menu-puente.png | Menú de puente (Tablero, Agenda, Clientes, Incorporación, Negociaciones) | Main.dc.html | Ninguna. |
| E3-05-menu-coord_ca.png | Menú de coord_ca; tarjeta "Entregas por validar"; tablero sin margen ni segmento | Main.dc.html, Tablero.dc.html | Sin la columna lateral la gráfica "contra la curva" ocupa todo el ancho y el SVG escala: los rótulos de los ejes salen a ~18 px (ver Observaciones). |
| E3-06-menu-negociacion.png | Menú de negociación; tarjetas de negociaciones abiertas | Main.dc.html | Mismo escalado de la gráfica que E3-05. |
| E3-07-edn-movil-inicio.png | Inicio del EDN en celular: avance del mes, "Hoy te toca" con el prospecto sintético | Main.dc.html (vista EDN) | Ninguna relevante. |
| E3-08-edn-sin-acceso-admin.png | EDN en `#/admin` → "No tienes acceso" | — | La tarjeta queda pegada a los bordes (sin margen lateral ni barra superior). |
| E4-01-clientes-lista-direccion.png | Lista de clientes y prospectos como dirección (datos reales, página 1) | Clientes.dc.html | Columna EDN en "—" para todos los clientes visibles (no hay EDN reales en dev, esperado). Plazas mezclan mayúsculas y nombre propio (dato del ERP). |
| E4-02-ficha-direccion-con-saldos.png | Ficha del cliente sintético con margen bruto y saldo total / vencido | Clientes.dc.html (ficha) | Ninguna. |
| E4-03-ficha-edn-sin-saldos.png | Misma ficha como EDN (celular): sin margen ni saldos; sí el chip "Con saldo vencido" | Clientes.dc.html (ficha) | Sin margen lateral: el enlace "← Clientes", las tarjetas y los botones van pegados al borde de 390 px; tampoco hay barra superior como en Inicio/Interacción. |
| E4-04-formulario-correccion.png | Formulario "Solicitar corrección" (puente), campo camiones 85 → 90 | Clientes.dc.html | Ninguna. |
| E4-05-admin-bandeja.png | Admin: usuarios PRUEBA_, cargas de datos y bandeja con la solicitud | Admin.dc.html | Ninguna. |
| E5-01-interaccion-buscador.png | Buscador de empresa con "PRUEBA_" | Visita.dc.html | Devuelve también 2 clientes reales cuyo nombre contiene "PRUEBA" sin guion bajo: el `_` se trata como comodín (ver Observaciones). Franja blanca vacía bajo "Nueva empresa". |
| E5-02-interaccion-formulario.png | Formulario lleno, WhatsApp, interlocutor, "pasar a Héctor Real" marcado | Visita.dc.html | El selector de fecha muestra `mm/dd/yyyy` (formato del navegador headless, no de la app). |
| E5-03-interaccion-guardada.png | "Listo: primer contacto registrado…" | Visita.dc.html | Franja blanca vacía bajo los botones (contenedor del pie sin contenido). |
| E5-04-aviso-d15-hombre-camion.png | Nueva empresa con Hombres camión: casilla deshabilitada, "No cuenta para la meta: canalízalo a la sucursal" | Visita.dc.html, D-15 | Ninguna. |
| E5-05-aviso-d33-otra-zona.png | Prospecto de otra zona: aviso "Esta empresa es de la zona PRUEBA_Z2." | D-33 | Muestra la clave de zona, no su nombre; sin cuenta previa no aparece "· la cuenta es de …". |
| E6-01-kanban-por-tomar.png | Kanban con un expediente en Por tomar | Incorporacion.dc.html | Ninguna. |
| E6-02-expediente-por-tomar.png | Expediente en Por tomar con botón "Tomar" | Expediente.dc.html | Texto "El EDN pasó esta cuenta hoy atrás." (debería ser "hoy"; "hace N días" cuando aplique). |
| E6-03-expediente-presentacion.png | Expediente en 1. Presentación | Expediente.dc.html | Ninguna. |
| E6-04-expediente-conexion-ca.png | 4. Conexión CA con los 4 campos llenos antes de entregar | Expediente.dc.html | Ninguna. |
| E6-05-expediente-entregado.png | Entregado: "pendiente de que Israel lo acepte", historial completo | Expediente.dc.html | "Entregado por **Héctor Real**" está fijo en el texto aunque entregó PRUEBA_puente (el historial sí dice PRUEBA_puente). |
| E6-06-kanban-con-avance.png | Kanban: uno en Por tomar (D-33, cuenta de edn2) y otro en Conexión CA | Incorporacion.dc.html | El chip "Esperando validación de Israel" se sale ~10 px del borde derecho de la tarjeta. |
| E6-07-bandeja-entregas-ca.png | Bandeja "Entregas por validar" de coord_ca con Aceptar / Regresar | BandejaCA.dc.html | Ninguna. |
| E7-01-negociaciones-alta-llena.png | Alta de operación llena | Negociaciones.dc.html | Ninguna. |
| E7-02-negociaciones-lista.png | Lista con la operación nueva (60 llantas, abiertas) | Negociaciones.dc.html | La columna Notas es angosta: el texto del input queda recortado. |
| E8-01-tablero-direccion-oct-2026.png | Tablero de dirección, Oct 2026: "Llanta Camión total" (KPI, margen, curva contra meta, por segmento) y "Proyecto Pilar 1 · TYCMORS" (KPI, tendencia mensual; embudo; tabla por subsegmento; desempeño por EDN) | Tablero.dc.html, D-20, D-38 | Los controles cuadran con la consulta SQL de control. **Tablero.dc.html no refleja D-38** (no tiene "Llanta Camión total" ni "Proyecto Pilar 1"). La columna "vs sep" de "Por segmento" se sale de la tarjeta. Mezcla GY = 0 en todos los subsegmentos (verificar clasificación de marca). |
| E8-02-tablero-comercial.png | Tablero de comercial, periodo por omisión Nov 2026 | Tablero.dc.html | Nov 2026 es mes parcial (datos al 19 nov) y se compara contra octubre completo sin aviso de "parcial". **Corregido:** el selector dice "(parcial)". Misma columna "vs oct" desbordada. |
| E8-03-agenda-puente-yo.png | Agenda de Héctor Real (yo): grupo 1 "Tomar clientes con primer contacto" y grupo 7 | AgendaHR.dc.html | Numeración 1 y 7 igual al mockup (prioridad fija). La tabla "Avance de los EDN" se corta: columna "Cuent…" truncada y sin desplazamiento visible. |
| E8-04-agenda-puente-equipo.png | Agenda: todo el equipo (PRUEBA_edn, PRUEBA_edn2) | AgendaHR.dc.html | Misma tabla lateral recortada. |
| E8-05-edn-inicio-avance.png | Inicio del EDN tras el flujo: 2 primeros contactos, aviso "ya está en Conexión CA" | Main.dc.html (vista EDN) | El primer contacto con la empresa de otra zona (D-33) cuenta para PRUEBA_edn aunque la cuenta es de PRUEBA_edn2; confirmar que es lo esperado. |

## Observaciones

**Errores de consola:** ninguno. Ninguna pantalla registró `pageerror`, `console.error` ni respuestas HTTP ≥ 400.
**Textos rotos:** no aparecen `undefined`, `NaN`, `null`, `[object Object]` ni `Invalid Date`.
**Desbordes de página:** ninguno horizontal en 390 px ni en 1440 px. Desbordes dentro de tarjetas:

1. **Corregido** (columna lateral de 440 px y tablas desplazables). Tablero, "Por segmento": la última columna ("vs sep" / "vs oct") se sale del borde derecho de la tarjeta lateral (E8-01, E8-02, E3-02, E3-03).
2. **Corregido** (columna lateral de 440 px). Agenda, "Avance de los EDN": la tabla no cabe en la columna lateral y se cortan columnas (E8-03, E8-04).
3. **Corregido** (el chip se parte en dos renglones). Kanban: el chip "Esperando validación de Israel" se sale de la tarjeta (E6-06).
4. EDN en celular: ficha de cliente y "No tienes acceso" sin margen lateral ni barra superior (E4-03, E3-08).
5. Tablero de coord_ca y negociación: la gráfica a todo el ancho escala el SVG y los rótulos crecen (E3-05, E3-06).
6. Inputs con texto recortado: Notas en Negociaciones y "Siguiente paso" en Interacción (menor).

**Funcionales / de contenido:**

7. **Corregido.** **Buscador de empresas:** `_` funciona como comodín (`LIKE`/`ILIKE` sin escapar), así que "PRUEBA_" devuelve clientes reales con "PRUEBA" seguido de cualquier carácter (E5-01). Hay que escapar `%` y `_` en `buscar_empresas`.
8. **Corregido.** **Riesgo en `tests/e2e/utiles_e2e.py: limpiar`:** usa `like.PRUEBA_*` en PostgREST, donde `_` también es comodín. Hoy en dev no borra datos reales: lo revisé y hay 0 coincidencias sin el prefijo literal en prospectos, cuentas, negociaciones, sucursales, clientes, ventas y solicitudes. Pero una cuenta o prospecto real llamado "PRUEBAS …" sí se borraría. Dev tiene 4 clientes reales con "PRUEBA" en el nombre. Conviene escapar el guion bajo (`like.PRUEBA\_*`) o usar otro prefijo.
9. **Corregido.** "El EDN pasó esta cuenta hoy atrás." (E6-02): el texto combina mal con `diasTexto` cuando son 0 días.
10. **Corregido.** "Entregado por Héctor Real" está fijo en el texto del expediente (E6-05), aunque entregue otro usuario (admin o puente de prueba).
11. **Corregido.** Periodo por omisión del tablero = mes en curso parcial. Las variaciones contra el mes anterior completo se ven como caídas fuertes y no hay rótulo de "parcial" (E8-02).
12. Mezcla HK / GY / Econ.: Goodyear sale en 0 % en todos los subsegmentos, en oct y en nov. Hay que confirmar que la clasificación de marca reconoce Goodyear.
13. **Se anota en el reporte** (la galería es la referencia vigente del tablero). El mockup `docs/mockups/Tablero.dc.html` sigue con la estructura anterior. No tiene los dos niveles de D-38, aunque se pidió reflejarlos en el mockup de referencia.
14. El aviso D-33 muestra la clave de zona (p. ej. `PRUEBA_Z2`), no un nombre legible (E5-05).
