Vas a ejecutar la cola C-03 del CRM beta del Plan de Choque.

1. Lee `CLAUDE.md`, `docs/decisiones.md`, `docs/decisiones-C03.md`, `docs/modelo-datos.md`, `docs/colas/C-03.md` y sus épicas. Revisa `docs/reportes/C-02.md`, `C-02-produccion.md` y `privado/C-02-validacion-F2-dic.md` (no versionado: el repositorio es público, ningún dato de clientes va en Git).
2. Crea la rama `cola/C-03` desde `main`. Agrega D-62 a D-79 a `docs/decisiones.md` y borra `docs/decisiones-C03.md` en el primer commit.
3. Ejecuta las épicas en el orden de la cola con el ciclo implementar → probar → tester → revisor → commit, una épica por commit como mínimo. Dudas técnicas al arquitecto; galería con el verificador en `galeria/C-03/`.
4. Verifica antes de cada conexión que el proyecto sea el de desarrollo (`pjitaqtizaoajezcagwy`). Nunca producción.
5. Toda función que cambie muchos renglones de `ventas` trabaja por mes (como `recalcular_zonas_mes`), porque producción tiene poca memoria.
6. Corre las pruebas por archivo para no agotar la memoria.
7. Detente solo al terminar o si el arquitecto dice DETENER. Al terminar escribe `docs/reportes/C-03.md` y `docs/reportes/C-03-produccion.md`.
