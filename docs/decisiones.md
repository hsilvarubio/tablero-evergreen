# Registro de decisiones — CRM beta Plan de Choque

Proyecto especial encargado por Dirección (Salomón Sabag). Orquestador: Héctor Silva. Arquitecto: ARIA.
Fecha de arranque: 16 dic 2026. Primera presentación: viernes 18 dic 2026. Entrega beta: 31 ene 2027.

| # | Decisión | Razón |
|---|---|---|
| D-01 | Stack simplificado autorizado por Dirección y TI: HTML + JavaScript puro, GitHub Pages, Supabase | Urgencia del proyecto; sin dependencias de TI |
| D-02 | Los datos del CRM beta viven en Supabase, fuera de Azure | Autorizado por Dirección y TI |
| D-03 | JavaScript puro con módulos ES y CSS puro con tokens. Sin frameworks ni paso de compilación. `supabase-js` se guarda dentro del repositorio (vendor), no se carga de un CDN | Simplicidad y menos superficie de ataque |
| D-04 | Se reutiliza el repositorio `hsilvarubio/tablero-evergreen` y su GitHub Pages | Ya existe y publica |
| D-05 | Login con correo @llyasa.com y contraseña. Registro público apagado. Solo el administrador da de alta usuarios con contraseña temporal; cada usuario la cambia en su primer ingreso | Sin TI; acceso explícito |
| D-06 | Primera presentación el viernes 18 dic 2026 | Compromiso con Dirección |
| D-07 | Crédito = bitácora informativa dentro del expediente (estatus + comentario). No es etapa, nadie dictamina en el sistema, no bloquea el avance | Indicación del Orquestador |
| D-08 | Negociaciones se mantiene como módulo (operaciones grandes de Héctor R., Ilse R. y Gladys A.) | Alimenta el potencial de corto plazo |
| D-09 | El "GDN" de Evergreen es el EDN. Armando Villanueva es el Gerente Comercial | Corrección del Orquestador |
| D-10 | Arranque en limpio en Supabase, con respaldo previo de las tablas de Evergreen | Indicación del Orquestador |
| D-11 | La IA usará una llave de Claude nueva y exclusiva del proyecto, guardada como secreto en Supabase (Edge Function). Nunca en la página | Separación y seguridad (cola 2) |
| D-12 | El viernes se presenta con datos reales | Indicación del Orquestador |
| D-13 | La cuenta es del EDN de la zona (cuota de 36 cuentas al año). Héctor Real mueve las etapas del expediente. El EDN ve el avance | Plan de Choque §2.3 |
| D-14 | Una cuenta cuenta como "ganada" (embudo 180) con su primera compra registrada en ventas | Medida oficial: clientes con venta |
| D-15 | Pequeños transportistas y hombres camión nuevos no abren expediente: se canalizan a sucursal y no cuentan para la meta | Plan de Choque §2.1 |
| D-16 | El tablero es la pantalla de entrada de cada usuario; cada rol ve su versión | Indicación del Orquestador |
| D-17 | "Interacción" reemplaza a "visita". Tipos: Presencial, WhatsApp, Llamada, Reunión en línea. Se registra en una sola pantalla | Evergreen era demasiado complejo |
| D-18 | El expediente pide solo lo esencial y no vuelve a pedir lo que trae el EDN. La fecha de primera compra y el estado "Incorporado" se calculan solos desde ventas | No duplicar captura |
| D-19 | Solicitudes de corrección al CRM: lista cerrada de campos (ver modelo de datos). Llegan a la bandeja del administrador; se corrigen en el ERP y se actualizan en la siguiente carga | Fuente única: el ERP |
| D-20 | **Corregida (17 dic, Dirección):** la meta de 9,000 llantas/mes es de piezas de **Llanta Camión de todos los segmentos** (TYCMORS, CUENTAS NACIONALES, MAYOREO y los demás que vengan en ventas). Controles: sep 2026 = 5,078 y oct 2026 = 5,594. *Antes decía: solo TYCMORS en Macro, Grandes, Medianos y Cuentas medianas o regionales; ese universo ahora es el "Proyecto Pilar 1" (D-38)* | Dirección, vía ARIA, 17 dic |
| D-21 | Se usan los 6 subsegmentos TYCMORS del ERP tal cual (CUENTAS MEDIANAS O REGIONALES es distinto de MEDIANOS TRANSPORTISTAS) | Fuente única: el ERP |
| D-22 | El EDN de cada cliente se asigna por sucursal → ciudad → zona del EDN (catálogo). Mientras no esté la asignación de zonas, los clientes quedan "sin zona" | Asesor y Abreviacion del CRM no son confiables |
| D-23 | El margen es la utilidad bruta con el costo de facturación (costo del inventario en ese momento), no costo de reposición. El tablero lo dice así | Así viene del ERP |
| D-24 | Mezcla de marca: Hankook, Goodyear y Económicas (todas las demás) | Indicación del Orquestador |
| D-25 | Margen, utilidad y saldos solo los ven admin, Dirección, Gerente Comercial y Héctor Real. El EDN ve piezas, venta y una bandera "con saldo vencido" | Mínimo privilegio |
| D-26 | Llaves: `ventas.idcliente` = `CRM.Cuenta`. El cliente se identifica por `ID CRM` (único). Contactos se ligan por `Cuenta_Mizar` = `Cuenta` | Perfil de datos del 16 dic |
| D-27 | Prospectos: por ahora la base Evergreen (Top Evergreen + universos DENUE). La lista de Salomón se agrega después con cruce por RFC | Indicación del Orquestador |
| D-28 | Dos proyectos de Supabase: **desarrollo** (Claude Code crea tablas, aplica migraciones y prueba) y **producción** (`tablero-evergreen`; el Orquestador aplica el SQL y corre las cargas) | Producción nunca la toca Claude Code |
| D-29 | Sin Node.js: pruebas y verificación con Python (pytest + Playwright para Python). Servidor local con `python -m http.server` | No hay permisos de administrador en la laptop |
| D-30 | Las cargas de datos se hacen con un script de Python en la laptop del Orquestador. La llave `service_role` vive solo en archivos `.env` locales, nunca en el repositorio ni en la página | Zero Trust |
| D-31 | Los archivos fuente (Excel/CSV) viven fuera del repositorio, en `C:\Datos\CRM-beta\`. Ningún dato de clientes entra a Git | El repositorio es público |
| D-32 | Una rama de Git por cola. `main` publica en GitHub Pages; solo el Orquestador hace merge y push a `main` | Cada push a main publica |
| D-33 | El EDN puede buscar por nombre empresas de cualquier zona para registrar una interacción, sin ver contactos, saldos ni ventas. Si la empresa es de otra zona, la pantalla muestra "Esta empresa es de la zona X" y la cuenta sigue asignada al EDN de esa zona (D-13) | ARIA, 16 dic (revisión de seguridad de C-01) |
| D-34 | Los roles `negociacion` y `coord_ca` leen clientes y ventas de todas las zonas (roles nacionales), siempre sin utilidad ni saldos | ARIA, 16 dic |
| D-35 | Clientes y ventas se leen directo de la tabla con columnas bloqueadas (utilidad y saldos sin privilegio). Como todos entran con el rol de base `authenticated`, el margen y los saldos para admin, direccion, comercial y puente llegan solo por funciones que validan `rol_actual()` | ARIA, 16 dic; mínimo privilegio (D-25) |
| D-36 | Identificadores de Supabase verificados en el panel: **desarrollo** `crm-beta-dev` = `pjitaqtizaoajezcagwy`; **producción** `tablero-evergreen` = `evxxneqabbykdvcgqled`. Los scripts y las pruebas validan el identificador de `DB_URL_*` y `SUPABASE_URL_*` antes de conectar; migraciones y pruebas nunca se conectan a producción | Orquestador, 17 dic (los valores del prompt de arranque venían cruzados) |
| D-37 | Las negociaciones de Evergreen no se migran; el equipo las vuelve a dar de alta en el CRM | ARIA, 17 dic |
| D-38 | El tablero muestra dos niveles. **1. Llanta Camión total**: piezas contra la meta (tabla `metas`), clientes con venta, margen % (solo roles con margen) y desglose por segmento (solo admin, direccion, comercial y puente). **2. Proyecto Pilar 1**, aparte: TYCMORS en Macro, Grandes, Medianos y Cuentas medianas o regionales (controles sep 2,771 / oct 3,144), con tendencia mensual, tabla por subsegmento, mezcla Hankook/Goodyear/Económicas y embudo de cuentas nuevas. **No se compara contra 9,000.** `subsegmentos.cuenta_meta` significa "entra al Proyecto Pilar 1". El total no filtra por segmento ni subsegmento. El EDN sigue viendo solo su zona. La carga no filtra ventas | Dirección, vía ARIA, 17 dic |
| D-39 | Diciembre 2026 es el primer mes medido completo: usa la meta de enero 2027 (7,000 piezas de Llanta Camión total) | Indicación del Orquestador |
| D-40 | Días hábiles: lunes a sábado. Inhábiles: domingos y los días de la tabla `dias_inhabiles` (semilla: 25 y 31 dic 2026; los días de descanso oficiales de 2027 quedan precargados y editables por admin). Diciembre 2026 tiene 25 días hábiles | Indicación del Orquestador |
| D-41 | Cierre estimado del mes = piezas reales ÷ días hábiles transcurridos (con venta registrada) × días hábiles del mes. El "% de cumplimiento" es real ÷ meta del mes | Saber cómo cerraríamos hoy |
| D-42 | Margen bruto objetivo = 11% (tabla de configuración, editable por admin). Se compara en la tarjeta de margen y en la tabla por segmento | Indicación del Orquestador |
| D-43 | Clientes con venta se comparan contra el mismo mes del año anterior y contra el mes anterior. Solo la fuente 2 tiene meta en clientes | Indicación del Orquestador |
| D-44 | El tablero muestra siempre, arriba y visible, "Ventas registradas al <fecha de la última venta en la tabla ventas>" | Indicación del Orquestador |
| D-45 | **Las 3 fuentes del Pilar 1** dividen la venta de Llanta Camión sin traslapes: **F3 Plazas nuevas** = toda la venta TYCMORS en sucursales de región ORIENTE o GUADALAJARA (catálogo REGIONES); **F2 Cuentas nuevas TYCMOR** = clientes TYCMORS de MACRO, GRANDES, MEDIANOS TRANSPORTISTAS o CUENTAS MEDIANAS O REGIONALES, sin compra de Llanta Camión entre dic 2025 y nov 2026, fuera de F3; **F1 Cuentas base** = clientes de cualquier segmento con compra de Llanta Camión entre dic 2025 y nov 2026, fuera de F3; **Otros** = lo demás (cuenta en el total, sin meta propia) | Tabla "De dónde salen las 3,500 llantas" del Plan de Choque |
| D-46 | La lista de cuentas base se congela con los datos al 1 dic 2026 y vale para todo 2027 | Comparar contra una base fija |
| D-47 | Metas por fuente: incremento del mes = meta total del mes − 5,500, repartido 1,200 : 1,300 : 1,000 (F1 : F2 : F3). F1 y F3 se miden contra su promedio mensual dic 2025–nov 2026 + su incremento (F3 ya tiene venta en Monterrey y el Golfo); F2 no tiene base, su meta es solo el incremento, y además 15 cuentas nuevas al mes (180 al año). Diciembre 2026: incremento 1,500 → F1 base + 514, F2 557, F3 base + 429 | Curva del plan |
| D-48 | Metas por EDN: 3 cuentas nuevas al mes y una quinta parte de la meta de piezas de F2. Metas por subsegmento: base mensual del subsegmento × (meta total del mes ÷ base total mensual). Todas en la tabla `metas_detalle`, editables por admin | Reparto entre los 5 EDN |
| D-49 | El embudo de cuentas nuevas solo cuenta cuentas que no son base (F2 y las nuevas de F3) | El embudo mide captación, no la base |
| D-50 | Potencial de compra de Llanta Camión = camiones del CRM × 10 llantas al año ÷ 12, mostrado en la ficha y la lista de clientes junto a la participación (compra real promedio ÷ potencial). El factor 10 está en configuración y se valida contra el consumo real | Referencia del plan |
| D-51 | Agenda de campo: el EDN elige una plaza (catálogo REGIONES, de cualquier zona) y un rango de hasta 7 días. En ese rango su agenda solo muestra cuentas de esa plaza; lo de otras plazas se pospone y reaparece al terminar | Semanas de trabajo en otra plaza |
| D-52 | Interacción v2: se puede elegir un contacto guardado del cliente o capturar uno nuevo; "¿Cómo te fue?" pierde "Sin contacto" y "No le interesa"; "Siguiente paso" es catálogo: Enviar propuesta, Presentación con Héctor Real, Apoyo de cierre con Héctor Real, Llamada tripartita. Se quita la casilla "Ya tengo interlocutor" | Revisión con Comercial |
| D-53 | Llamada tripartita = pendiente en la agenda del EDN, Armando, Héctor Real y la ejecutiva de negociación del cliente: EJECUTIVO6 del CRM = Ilse, EJECUTIVO7 = Gladys. Si el cliente no es de ninguna, el sistema le asigna una alternando entre las dos, lo guarda en la cuenta y el EDN lo ve | Indicación del Orquestador |
| D-54 | El expediente se abre solo (estatus "Prospecto Nuevo") cuando el EDN registró contacto con nombre y puesto, unidades, subsegmento que abre expediente, y el siguiente paso es uno del catálogo D-52 | Sustituye la casilla manual |
| D-55 | Agenda de Héctor Real y de Armando incluye avisos: expediente nuevo, cotización enviada, cotización con más de 7 días sin seguimiento, compromiso vencido por más de 3 días, resultado "sin interés por ahora" y llamadas tripartitas. La de Héctor Real además prioriza caída de MACRO y GRANDES y clientes de esos subsegmentos que compraron en un solo mes de los últimos 12 y no compran desde hace 60 días | Intervenir a tiempo para cerrar |
| D-56 | La incorporación usa el lenguaje del formato de Armando: estatus Prospecto Nuevo, En Seguimiento, Cotización Enviada, En Negociación, OK Venta, OK Entregado CAV, Cte. Sin Interés (+ Incorporado automático); tipo de visita (Prospecto, Seg. Prospecto, Plan Mirage, Recuperación > Macro y Gde, Apoyo Recuperación Contacto, Regionales); campos Número de bases, Estados, Monto potencial de compra al mes ($), Acuerdos / Compromisos, Próxima acción y su fecha; y el formato de competencia dentro de Inteligencia | Alinear con el formato que ya usa Comercial |
| D-57 | Crédito Express: los clientes de la lista de Cartera se marcan "Crédito Express · documentación pendiente" en su ficha y generan tarea en la agenda del EDN de su zona (visible para Héctor Real). Se cierra al registrar "Documentación entregada a Cartera" o al cargar una lista nueva sin ese cliente | Completar trámites pendientes |
| D-58 | Clientes con caída visibles para el EDN: filtro y chip "Caída" (compra de los últimos 3 meses < 60% del mismo periodo del año anterior) en la consulta de clientes | Indicación del Orquestador |
| D-59 | Mezcla de marca por la marca (`familia`) que trae la venta: Hankook, Goodyear y Económicas | Cubre el 100% de la venta |
| D-60 | El cargador acepta directamente los Excel exportados del ERP (incluidas las filas finales de "Total" y "Filtros aplicados", que se descartan) y los controles se calculan sin cifras fijas | No convertir archivos a mano |
| D-61 | Catálogo REGIONES (Región, Zona, Plaza, Sucursal) es el oficial de plazas para filtros, agenda de campo y fuentes. La zona del EDN (D-22) sigue igual para asignar cuentas | Archivo del Orquestador |

## Riesgo a comunicar a Dirección

Con la definición original de D-20 (hoy el Proyecto Pilar 1, D-38), la base 2026 es de unas **2,900 llantas/mes** (ene–oct 2026; 2025 promedió ~3,550). La meta de 9,000 equivale a **triplicar** el volumen, no a +64% como dice el plan (que parte de 5,500). El tablero toma la meta de una tabla configurable, así que no bloquea el desarrollo, pero conviene confirmarlo con Salomón antes de presentar.

**Actualización 17 dic (D-20 corregida):** con Llanta Camión de todos los segmentos, la base es de **5,078 (sep) y 5,594 (oct)** piezas al mes. La meta de 9,000 equivale a +61–77%, más cerca del +64% del plan.

## Pendientes del Orquestador

- Asignación de zona de cada EDN (sucursal/ciudad → EDN).
- Correos de los usuarios y su rol.
- Lista de prospectos de Salomón (cola 2).
- Ventas del 20 nov al día de hoy.
