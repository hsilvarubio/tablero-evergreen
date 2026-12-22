# C03-E8 — Edición de clientes y cambios por impactar en CRM (D-73, D-74, D-75)

Sustituye el flujo "Solicitar corrección de datos".

## Pasos
1. **Modelo:** tabla `cambios_crm` (id, cliente_id, cuenta, entidad `cliente`|`contacto`, contacto_id, campo, valor_anterior, valor_nuevo, comentario, creado_por, creado_en, estado `pendiente`|`enviado`|`impactado`, enviado_en, enviado_por, impactado_en). Valores editados en columnas o tabla de sobrescritura que las vistas usan antes que el valor del CRM.
   - Sin UPDATE ni DELETE para nadie salvo los cambios de estado vía RPC de admin. Es la bitácora de auditoría.
2. **Ficha del cliente:** quita "Solicitar corrección"; agrega **Editar** por campo o sección según D-74. Al guardar: valida tipo (enteros ≥ 0 para parque/camiones, correo y teléfono con formato), pide comentario opcional, muestra el cambio de inmediato y una marca "pendiente de CRM" junto al campo.
3. **Contactos:** agregar, editar (nombre, puesto, teléfono, correo) y dar de baja (baja lógica). Cada acción genera su registro.
4. **Permisos** (D-74) en RLS y en funciones RPC, no solo en la pantalla:
   - parque vehicular, camiones, dirección, CP, población → edn (clientes con su Abreviacion o de su zona sin asignar), comercial, puente, admin;
   - contactos → los mismos + negociacion;
   - Abreviacion y Sucursal → comercial, puente, admin;
   - Segmento y subsegmento → comercial, admin;
   - Nombre, RFC, Cuenta, ID → nadie.
5. **Efecto inmediato:** el parque editado alimenta potencial (E4) y el filtro de > 20 (E2); Abreviacion editada alimenta el crédito al EDN; Sucursal editada recalcula la zona del cliente.
6. **Admin → "Cambios por impactar":** lista con filtros (estado, fechas, usuario, campo), **Descargar Excel** (ID CRM, Cuenta, Cliente, entidad, campo, valor anterior, valor nuevo, comentario, quién, cuándo) y **Marcar como enviado** (por selección).
7. **Conciliación al cargar CRM** (D-75), usada por el script y por E5.
8. **Migración:** las solicitudes de corrección existentes pasan a `cambios_crm` como pendientes (sin aplicar su valor propuesto si está vacío).

## Criterios de aceptación
- Un EDN cambia el parque vehicular de un cliente de su zona: se ve de inmediato, el potencial cambia y aparece en "Cambios por impactar".
- Un EDN no puede cambiar Abreviacion, segmento ni clientes de otra zona ya asignados a otro EDN (prueba RLS llamando a la API directamente).
- El Excel descargado trae todos los pendientes y al marcarlos pasan a "enviado".
- Cargar un CRM que ya trae el valor nuevo marca el cambio como "impactado".
