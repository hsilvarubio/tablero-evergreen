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
