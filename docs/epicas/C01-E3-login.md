# C01-E3 — Login, perfiles y navegación por rol

## Pasos
1. **Login** con correo y contraseña (Supabase Auth). Mensajes en español; no revela si el correo existe. Sin enlace de registro.
2. **Cambio obligatorio** de contraseña temporal si `debe_cambiar_password` (mínimo 10 caracteres); al cambiarla se apaga la bandera.
3. **Sesión**: cerrar sesión visible; si la sesión expira, regresa al login. Usuario inactivo (`activo = false`) no entra.
4. **Navegación por rol** (D-16: todos entran al **Tablero**):
   - EDN (celular): barra inferior Inicio · Interacción · Clientes. "Inicio" = su tablero + "Hoy te toca" (ver mockup `Main`).
   - Puente, Comercial, Dirección, Admin: menú superior Tablero · Agenda · Clientes · Incorporación · Negociaciones · Admin (Admin solo para admin; Agenda solo puente y admin).
   - Negociación: Tablero · Clientes · Negociaciones.
   - Coord. CA: Tablero · Entregas por validar · Clientes · Incorporación (solo lectura).
   - Una ruta no permitida para el rol muestra "No tienes acceso" (y la base tampoco devuelve datos).
5. Barra superior con nombre y rol del usuario como en los mockups.

## Criterios de aceptación
- e2e: cada rol de prueba entra, ve su menú y aterriza en el tablero; EDN en 390×844 ve la barra inferior.
- e2e: primer ingreso exige cambio de contraseña.
- Un usuario de rol EDN que escribe `#/admin` ve "No tienes acceso".
