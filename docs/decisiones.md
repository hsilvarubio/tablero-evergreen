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
| D-20 | Meta de 9,000 llantas/mes = piezas de Llanta Camión, segmento TYCMORS, solo subsegmentos MACRO TRANSPORTISTAS, GRANDES TRANSPORTISTAS, MEDIANOS TRANSPORTISTAS y CUENTAS MEDIANAS O REGIONALES. Fuera: hombres camión, pequeños, cuentas nacionales y mayoreo | Indicación del Orquestador |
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

## Riesgo a comunicar a Dirección

Con la definición D-20, la base 2026 es de unas **2,900 llantas/mes** (ene–oct 2026; 2025 promedió ~3,550). La meta de 9,000 equivale a **triplicar** el volumen, no a +64% como dice el plan (que parte de 5,500). El tablero toma la meta de una tabla configurable, así que no bloquea el desarrollo, pero conviene confirmarlo con Salomón antes de presentar.

## Pendientes del Orquestador

- Asignación de zona de cada EDN (sucursal/ciudad → EDN).
- Correos de los usuarios y su rol.
- Lista de prospectos de Salomón (cola 2).
- Ventas del 20 nov al día de hoy.
