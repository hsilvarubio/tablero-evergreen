Vas a ejecutar la cola C-05 del CRM beta del Plan de Choque.

1. Lee `CLAUDE.md`, `docs/decisiones.md`, `docs/decisiones-C05.md`, `docs/modelo-datos.md`, `docs/colas/C-05.md` y sus épicas. Revisa `docs/reportes/C-04.md` y `C-04-produccion.md`.
2. Crea la rama `cola/C-05` desde `main`. Agrega D-86 a D-97 a `docs/decisiones.md` y borra `docs/decisiones-C05.md` en el primer commit.
3. Ejecuta las épicas en el orden de la cola con el ciclo implementar → probar → tester → revisor → commit, una épica por commit como mínimo. Dudas técnicas al arquitecto; galería con el verificador en `galeria/C-05/`. La función `preguntar` y la RPC `chat_consultar` pasan además por una revisión de seguridad del revisor enfocada en: inyección de SQL y de instrucciones, fuga de la llave, acceso fuera de la lista blanca y datos personales.
4. Verifica antes de cada conexión que el proyecto sea el de desarrollo (`pjitaqtizaoajezcagwy`). Nunca producción. Nunca despliegues la Edge Function ni leas `.env*` o `C:\Datos` por ningún medio.
5. Toda función que cambie muchos renglones de `ventas` trabaja por mes. Cada migración nueva empieza con la guardia UTF-8.
6. Corre las pruebas por archivo para no agotar la memoria.
7. Detente solo al terminar o si el arquitecto dice DETENER. Al terminar escribe `docs/reportes/C-05.md`, `docs/reportes/C-05-chat-evaluacion.md` y `docs/reportes/C-05-produccion.md`.
