# C03-E1 — Acentos y ñ (D-79)

Prioridad alta: lo ven los EDN todos los días. Casos vistos en producción: Agenda / caída de clientes ("año" y el separador "·" salen mal) y Registrar interacción → "Objetivo de hoy" ("qué bajó" sale mal). Es texto UTF-8 leído o guardado como Latin-1 (doble codificación): aparecen los caracteres U+00C3 (A con tilde) o U+00C2 (A con circunflejo) seguidos de otro carácter.

## Pasos
1. Busca en todo el repositorio (excluye `vendor/`) los caracteres U+00C3 y U+00C2 en `.html`, `.js`, `.css`, `.sql`, `.py` y `.md`, y también en textos guardados en la base de desarrollo (catálogos, plantillas de objetivos, motivos, alertas, configuración). En las pruebas escríbelos como escapes (`\u00c3`, `\u00c2`), nunca literales, para que la prueba no se detecte a sí misma.
2. Corrige el origen (archivo guardado con doble codificación, lectura/escritura sin `encoding='utf-8'`, `Get-Content` sin `-Encoding UTF8`, etc.), no solo el texto visible.
3. Si hay textos dañados en la base, crea una migración que los corrija (debe poder correrse en producción sin efectos en datos de clientes). Ojo: nombres de clientes legítimos pueden traer esos caracteres (raro); revisa antes de reemplazar en datos de clientes.
4. Agrega una prueba que falle si aparecen esos caracteres en archivos del repositorio (fuera de `vendor/`) y otra con Playwright que recorra Tablero, Agenda, Clientes, ficha, Registrar interacción, Incorporación, Negociaciones y Admin buscándolos en el texto visible.

## Criterios de aceptación
- En ninguna pantalla aparecen esos caracteres; "año", "qué", "bajó" y "·" se ven bien.
- Las dos pruebas nuevas pasan y fallarían si se reintroduce el error.
