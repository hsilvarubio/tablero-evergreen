# C03-E2 — Reglas de cuentas base, nuevas y recuperables (D-62 a D-67)

## Pasos
1. **Base:** no recongeles `cuentas_base` (2,771). F1 y su meta no cambian. Las cuentas base con venta en ORIENTE/GUADALAJARA siguen en F3.
2. **Cuenta nueva / recuperable** (D-63): reescribe la regla de cuenta nueva de C-02 (T-12). Para cada cliente no base con piezas netas > 0 de Llanta Camión TYCMORS en subsegmento de meta en el mes:
   - **nueva** si no tiene ninguna compra de Llanta Camión en `ventas` antes de ese mes;
   - **recuperable** si su última compra de Llanta Camión fue hace ≥ 13 meses (contados del mes de su última compra al mes actual);
   - cualquier otro caso no es cuenta nueva (aunque sus piezas sigan sumando a la fuente según D-45).
   - Ya no uses el archivo histórico anterior a 2025 para esta regla.
3. **Filtro de parque** (D-64): CUENTAS MEDIANAS O REGIONALES requiere parque vehicular > 20 (columna *Suma de Parque Vehicular*; agrégala a `clientes` si no existe, con su carga). Si el parque fue editado en el CRM beta (E8), usa el valor editado.
4. **F2/F3** (D-65): misma regla de cuenta nueva/recuperable en las dos; la fuente la decide la región de la sucursal de la venta. Las piezas de F3 siguen siendo base + nuevas de esas plazas.
5. **Crédito al EDN** (D-66, D-67):
   - Crea el catálogo `edn_abreviacion` (abreviacion → perfil del EDN), editable por admin.
   - Al iniciar la épica, lista en el reporte todos los valores distintos de *Abreviacion* del CRM con su número de clientes. Siembra la correspondencia solo para los que coincidan sin ambigüedad con un EDN (nombre o iniciales de `usuarios.csv`); deja los demás sin correspondencia y anótalos para que el Orquestador los confirme. No te detengas por esto.
   - Una cuenta le cuenta al EDN si la Abreviacion del cliente corresponde a ese EDN y ese EDN registró una interacción con el cliente con fecha ≤ fecha de la primera compra del mes. Excepción configurable solo para 2026-12: también vale una interacción posterior dentro de diciembre.
   - Las metas por EDN (D-48) se mantienen; cambia solo cómo se atribuyen las cuentas y piezas.
6. Recalcula diciembre 2026 con las reglas nuevas.

## Criterios de aceptación
- Con los datos de dev, diciembre 2026: F1, F2 y F3 en piezas siguen sumando 4,265 con Otros (las piezas no cambian de fuente salvo por el filtro de parque y la regla nueva; explica cualquier diferencia en el reporte).
- Las 17 cuentas de la validación del 22 dic (`privado/C-02-validacion-F2-dic.md`) aparecen etiquetadas: las 4 con última compra de Llanta Camión en 2025 como **recuperables**; las 2 cuya única compra previa es de 2024 (histórico) como **nuevas**; las CUENTAS MEDIANAS O REGIONALES con parque ≤ 20 o sin dato quedan fuera, con su motivo.
- La cuenta MACRO de 500 piezas del 14 dic cuenta para F2; le cuenta a un EDN solo si su Abreviacion corresponde a ese EDN y ese EDN tiene interacción en diciembre.
- Pruebas de las reglas con casos frontera: compra hace 12 vs 13 meses, parque 20 vs 21, interacción el mismo día de la compra, interacción posterior en diciembre vs en enero.
