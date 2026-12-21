Vas a ejecutar la cola C-02 del CRM beta del Plan de Choque.

1. Lee `CLAUDE.md`, `docs/decisiones.md`, `docs/decisiones-C02.md`, `docs/modelo-datos.md`, `docs/colas/C-02.md` y sus épicas. Revisa `docs/reportes/C-01.md` y la bitácora de C-01 para no repetir errores.
2. Crea la rama `cola/C-02` desde `main`. Agrega D-39 a D-61 a `docs/decisiones.md` y borra `docs/decisiones-C02.md` en el primer commit.
3. Ejecuta las épicas en orden con el ciclo implementar → probar → tester → revisor → commit, una épica por commit como mínimo. Dudas técnicas al arquitecto; galería con el verificador.
4. Verifica antes de cada conexión que el proyecto sea el de desarrollo (`pjitaqtizaoajezcagwy`). Nunca producción.
5. Corre las pruebas por archivo para no agotar la memoria.
6. Detente solo al terminar o si el arquitecto dice DETENER. Al terminar escribe `docs/reportes/C-02.md` y `docs/reportes/C-02-produccion.md`.
