# C05-E2 — CRM beta de solo lectura frente al CRM Llyasa (D-87)

## Pasos
1. Ficha del cliente: quita los botones "Editar" de datos del CRM y de contactos, y la marca "pendiente de CRM". Los datos se muestran como vienen del CRM.
2. Quita "+ Nuevo prospecto" de Clientes y cualquier otro alta de clientes/prospectos.
3. Admin: oculta "Cambios por impactar en CRM". La tabla `cambios_crm` se conserva como historia (solo lectura para admin); no se borra nada.
4. Base de datos: revoca `execute` a `authenticated` de las RPC de edición de cliente, contactos y alta de prospectos (no las borres: quedan para cuando exista la integración). Pruebas RLS: llamarlas por API debe fallar para todos los roles.
5. Registrar interacción: "Con quién hablaste" ofrece los contactos del CRM; si elige "Otra persona", el nombre, puesto y teléfono se guardan solo en la interacción (no en `contactos_beta`). Ajusta la apertura automática del expediente (D-54) para que use esos datos.
6. La carga del CRM (script y Admin) sigue igual. La conciliación de `cambios_crm` deja de correr (ya no hay cambios nuevos).
7. Texto visible donde antes se editaba: "Los datos vienen del CRM Llyasa. Para corregirlos, solicítalo en el CRM." (sin botón).

## Criterios de aceptación
- Ningún usuario puede cambiar datos de clientes o contactos ni dar de alta prospectos, ni desde la página ni llamando la API.
- Registrar una interacción con "Otra persona" funciona y abre expediente cuando corresponde.
- Agenda, interacciones, expedientes, negociaciones y cargas de Admin funcionan como antes.
