// Cliente único de Supabase (D-03: supabase-js guardado en vendor/, sin CDN).
import { createClient } from '../vendor/supabase-js-2.120.1.js';
import { entorno } from './config.js';

export const sb = entorno
  ? createClient(entorno.url, entorno.anon, {
      auth: {
        // La sesión vive en sessionStorage: se cierra al cerrar el navegador (Zero Trust).
        storage: window.sessionStorage,
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: false,
      },
    })
  : null;
