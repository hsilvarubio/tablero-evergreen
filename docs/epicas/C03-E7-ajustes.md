# C03-E7 — Ajustes menores (D-70, D-71, D-72, D-78)

## Pasos
1. **LOPEZ MATEOS** (D-70): agrégala a REGIONES/zonas (región LLYASA, zona BAJ) con migración y semilla; reasigna zonas de sus clientes y ventas.
2. **Saldo vencido** (D-71): la etiqueta "Con saldo vencido" y cualquier alerta de saldo solo con vencido ≥ $100 (configuración).
3. **Puesto** (D-72): carga la columna `Puesto` de CONTACTOS.xlsx y muéstrala en la ficha y al elegir contacto en Registrar interacción.
4. **Clientes con venta** (D-78): comparar a mitad de mes contra el mismo número de días hábiles.
5. **Diseño del Tablero:** en la tarjeta F3 el selector Mes/Año debe quedar en la misma línea que el título, como en F1 y F2; en las gráficas de fuentes no debe cortarse la etiqueta del último día ("día 25").

## Criterios de aceptación
- Un cliente con saldo vencido de $1 ya no muestra "Con saldo vencido"; uno con $100 sí.
- Las tres tarjetas de fuentes se ven iguales y completas en la galería.
