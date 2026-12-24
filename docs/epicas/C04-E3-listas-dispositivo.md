# C04-E3 — Listas según el dispositivo (D-84)

## Pasos
1. Quita el ancho máximo angosto de las páginas de listas en pantallas anchas: Clientes, Agenda, Incorporación, Negociaciones y las listas de cuentas nuevas (C03-E3) usan todo el ancho disponible como tabla, sin cortar columnas ni partir nombres en varios renglones cuando hay espacio.
2. En celular (≤ 700 px aprox.) cada fila se muestra como tarjeta vertical: nombre arriba (con liga a la ficha), y debajo subsegmento, plaza, EDN y las cifras clave de esa lista; acciones con área táctil ≥ 44 px.
3. Botón "Tabla / Tarjetas" arriba de cada lista. La elección se guarda en `localStorage` por lista, dentro de `try/catch` (si falla, se usa la vista automática).
4. Un solo componente de lista reutilizable para no duplicar código por pantalla.
5. Galería del verificador a 1440 px, 1024 px y 390 px, con cada vista.

## Criterios de aceptación
- En una laptop a 1440 px, Clientes muestra todas sus columnas sin barra horizontal.
- A 390 px, Clientes se ve como tarjetas sin desplazamiento horizontal.
- El botón cambia la vista y la elección se mantiene al recargar.
