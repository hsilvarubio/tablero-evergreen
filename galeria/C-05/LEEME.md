# Galería C-05

Capturas del 24 dic 2026 contra **desarrollo** (`http://localhost:8080`). Guion: `python -m pytest tests/e2e/guiones/galeria_c05.py -q -s -p no:cacheprovider`.
Los `.png` no se versionan. Todos los clientes, contactos y usuarios que se ven son `PRUEBA_`.

**Las respuestas del chat (E5) son inventadas.** La función `preguntar` no está desplegada: el guion contesta todo lo que la página pide. Estas capturas prueban cómo se ve la pantalla, no si el chat responde bien.

**El cierre de mes (E3) está simulado**, salvo `E3-abierto-*`: no se cerró ni se reabrió ningún mes en desarrollo. Las fechas de enero de 2027 y las cifras son inventadas. En el Tablero las cifras se cambiaron por números sin sentido entre sí: solo hay que ver el aviso.

Revisión automática en cada captura (salvo `E5-consultando-*`): 0 errores de página o consola (salvo el 429 provocado en `E5-limite-diario-*`), 0 textos dañados, 0 desbordes de la página y 0 textos con contraste menor a 4.5:1. Los defectos de la primera corrida están al final, con su estado; estas capturas son posteriores a las correcciones.

## E2 · El CRM beta solo lee el CRM Llyasa

- `E2-ficha-direccion-1440.png`: ficha como Dirección, sin botones de editar y con el aviso del CRM Llyasa en "Datos del CRM" y "Contactos".
- `E2-ficha-direccion-390.png`: lo mismo a 390.
- `E2-ficha-edn-1440.png`: ficha como EDN, sin margen ni saldos en pesos. Muestra el chip "Con saldo vencido".
- `E2-ficha-edn-390.png`: lo mismo a 390.
- `E2-clientes-edn-390.png`: lista del EDN filtrada a `PRUEBA_L_`, sin "+ Nuevo prospecto".
- `E2-interaccion-buscar-390.png`: Registrar interacción, buscador vacío, sin "+ Nuevo prospecto".
- `E2-interaccion-sin-resultado-390.png`: empresa que no existe: pide solicitar el alta en el CRM Llyasa.
- `E2-interaccion-pantalla-390.png`: el formulario como se ve al abrirlo, con "Guardar" a la vista.
- `E2-interaccion-formulario-390.png`: el formulario completo, con la ventana estirada para verlo entero.
- `E2-interaccion-otra-persona-390.png`: con "Otra persona" y siguiente paso; avisa que se abrirá el expediente. No se guardó.
- `E2-admin-1440.png`: Admin completo, sin "Cambios por impactar". La tabla de usuarios es inventada.
- `E2-admin-390.png`: lo mismo a 390. La tabla de usuarios se desplaza dentro de su caja.

## E3 · Cerrar y reabrir mes

- `E3-abierto-1440.png`, `E3-abierto-390.png`: lista real de desarrollo: diciembre abierto, "El mes aún no termina" y botón deshabilitado.
- `E3-confirmar-1440.png`, `E3-confirmar-390.png`: resumen del mes y "CERRAR 2026-12" escrito.
- `E3-confirmar-pantalla-1440.png`: lo mismo en la pantalla completa.
- `E3-confirmar-avisos-1440.png`: aviso "Faltan ventas" y error por escribir mal la frase.
- `E3-cerrado-1440.png`, `E3-cerrado-390.png`: mes cerrado, con fecha y quién lo cerró.
- `E3-reabrir-1440.png`, `E3-reabrir-390.png`: reapertura con motivo y aviso de ventas distintas a la foto.
- `E3-reabierto-1440.png`, `E3-reabierto-390.png`: mes abierto otra vez, con quién y por qué.
- `E3-tablero-cerrado-1440.png`, `E3-tablero-cerrado-390.png`: Tablero con "Mes cerrado el 5 ene 2027".
- `E3-carga-sin-marcar-1440.png`, `E3-carga-sin-marcar-390.png`: ventas sobre un mes cerrado: "Confirmar carga" deshabilitado. A 390 la tabla se desplaza dentro de su caja.
- `E3-carga-marcada-1440.png`, `E3-carga-marcada-390.png`: con la casilla marcada, el botón se habilita. No se confirmó.

## E5 · Pregúntale al negocio (respuestas inventadas)

Comparar contra `docs/mockups/Chat.md`; falta la comparación del Orquestador contra el artboard.

- `E5-vacio-1440.png`, `E5-vacio-390.png`: sin conversación, con tres ejemplos.
- `E5-respuesta-1440.png`, `E5-respuesta-390.png`: la pantalla al llegar la respuesta.
- `E5-respuesta-completa-1440.png`, `E5-respuesta-completa-390.png`: solo la respuesta: conclusión, cifras, cascada, tabla y sugerencias, en el orden de `Chat.md`. Se ocultó el cuadro de pregunta para no tapar.
- `E5-cascada-1440.png`, `E5-cascada-390.png`: solo la cascada.
- `E5-como-lo-calcule-1440.png`, `E5-como-lo-calcule-390.png`: "Cómo lo calculé" abierto.
- `E5-final-del-hilo-1440.png`, `E5-final-del-hilo-390.png`: final de la página: el cuadro de pregunta no tapa las sugerencias.
- `E5-historial-1440.png`, `E5-historial-390.png`: conversaciones anteriores; a 390 se abren con "Conversaciones".
- `E5-renombrar-1440.png`, `E5-renombrar-390.png`: cambio de nombre.
- `E5-conversacion-abierta-1440.png`, `E5-conversacion-abierta-390.png`: conversación vieja con nombres y cifras largos a propósito.
- `E5-conversacion-completa-1440.png`, `E5-conversacion-completa-390.png`: la misma conversación entera.
- `E5-limite-diario-1440.png`, `E5-limite-diario-390.png`: límite de 40 preguntas; la pregunta vuelve al cuadro.
- `E5-consultando-1440.png`, `E5-consultando-390.png`: mientras responde.
- `E5-sin-acceso-1440.png`, `E5-sin-acceso-390.png`: usuario fuera de la lista: sin pestaña, y "No tienes acceso a esta sección." si escribe la dirección.

## Defectos de la primera corrida

Corregidos:

1. "Guardar" tapado por el menú en Registrar interacción (EDN, 390). Venía de antes de C-05.
2. Gráficas del chat ilegibles a 390.
3. Nombres y cifras largos encimados en el chat a 1440.
4. "reemplaza lo cargado" cortado en el resumen de carga: ahora va debajo del mes. Venía de antes.
5. Clientes y ficha del EDN sin margen lateral a 390. Venía de antes.
6. Cosméticos: flecha de "Cómo lo calculé", marco de foco al renombrar, espacio sobre la tabla, cuadro de pregunta al fondo, "Cierre estimado" en un mes cerrado, franja vacía en el buscador y altura de "Congelar cuentas base".

Pendientes, sin urgencia:

- A 390 las tablas del chat se desplazan sin nada que lo indique.
- A 390 el encabezado de Dirección y Admin ocupa de 190 a 238 px y el logotipo toca el borde superior. Venía de antes.
