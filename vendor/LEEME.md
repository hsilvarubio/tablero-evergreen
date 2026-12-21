# vendor/

## supabase-js-2.120.1.js

- Paquete: `@supabase/supabase-js` versión **2.120.1** (última estable al 16 dic 2026).
- Origen: `https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.120.1/dist/umd/supabase.js`
- SHA-256 del archivo original (UMD): `cd6b2c20154d569a06b18f3e73493db0e2d59b2ae44dd8317a046a8613ca5246`
- SHA-256 de `supabase-js-2.120.1.js`: `5be4fbf15887d525728abd5940fc486b789638f004287f334523e42b26f25a19`

El build `+esm` de jsDelivr no es autocontenido (importa `auth-js`, `postgrest-js`, etc. desde el CDN en tiempo de ejecución),
así que se usa el build UMD, que trae todo incluido, y se le agregan al final dos líneas para exponerlo como módulo ES:

```js
export const createClient = supabase.createClient;
export default supabase;
```

No se carga nada de CDN en tiempo de ejecución (D-03). Para actualizar: descargar la nueva versión con el mismo
procedimiento, cambiar el nombre del archivo y el import en `js/supabase.js`, y registrar aquí los nuevos SHA-256.

**Extensión `.js` (no `.mjs`):** `python -m http.server` en Windows sirve `.mjs` como `text/plain` y el navegador
rechaza el módulo. Con `.js` funciona igual en local y en GitHub Pages. El SHA-256 de arriba es del contenido, no cambia.

## xlsx-0.20.3.js (SheetJS Community Edition, C02-E6)

- Paquete: SheetJS CE **0.20.3** (licencia Apache-2.0), build ES `xlsx.mjs`, autocontenido.
- Origen: `https://cdn.sheetjs.com/xlsx-0.20.3/package/xlsx.mjs` (SheetJS ya no publica en npm; su CDN es la fuente oficial).
- SHA-256 (idéntico al original; solo cambia la extensión a `.js`): `1a0fb062ee9781b13f6687371b202aaefc53b6ce55b530c027e01f9c087b77db`
- Por qué: la pantalla de Admin lee el Excel de ventas, clientes y Crédito Express **en el navegador**, sin mandar
  el archivo a ningún servidor (D-31) y sin la llave service_role en la página. Solo se usa `read` y `utils.sheet_to_json`.
- Revisión antes de copiarlo: sin `fetch`, `XMLHttpRequest`, `WebSocket`, `eval`, `new Function`, `import()` ni
  almacenamiento local; las referencias a `document` solo existen en las funciones de escritura/descarga, que no se usan.
- Se importa solo desde `js/paginas/admin.js`, al abrir "Cargas de datos" (import dinámico), así que no pesa en las
  demás pantallas.
