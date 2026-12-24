# C05-E1 — Reforzar las reglas de Claude Code (D-97)

## Pasos
1. En `.claude/settings.json` agrega reglas `deny` para comandos de consola que lean `.env`, `.env.*` o cualquier archivo bajo `C:\Datos\` (cat, type, Get-Content, gc, more, less, head, tail, Select-String, findstr, sls, `python -c` con `open`, `Import-Csv`…), en sus variantes de ruta (`/`, `\`, relativas). No quites ninguna regla existente.
2. Agrega a `CLAUDE.md`, sección "Lo que NO se hace", la regla D-97 y la de repositorio público (ningún dato de clientes en Git; detalle en `privado/`).
3. Prueba: intenta leer `.env.dev` con tres comandos distintos; los tres deben ser bloqueados. Anota en el reporte cuáles probaste (sin mostrar contenido).

## Criterios de aceptación
- Ningún comando de consola común puede mostrar `.env*` ni `C:\Datos\**`.
- Los scripts del proyecto (`cargar_datos.py`, pruebas) siguen funcionando.
