// Entorno elegido por hostname (D-28). Las llaves anon/publishable son públicas por diseño:
// toda la protección está en Auth + RLS. La llave service_role JAMÁS va aquí.
const ENTORNOS = {
  dev: {  // crm-beta-dev (D-36)
    nombre: 'desarrollo',
    url: 'https://pjitaqtizaoajezcagwy.supabase.co',
    anon: 'sb_publishable_5WDPg_qohP5LXMe20XsFmg_NchGsvqn',
  },
  prod: {  // tablero-evergreen (D-36)
    nombre: 'producción',
    url: 'https://evxxneqabbykdvcgqled.supabase.co',
    anon: 'sb_publishable_IohPbBzoVaG-FEqDNAv59A_JppbOejG',
  },
};

const HOSTS_PROD = ['hsilvarubio.github.io'];
const HOSTS_DEV = ['localhost', '127.0.0.1'];

export function elegirEntorno(host) {
  if (HOSTS_DEV.includes(host)) return ENTORNOS.dev;
  if (HOSTS_PROD.includes(host)) return ENTORNOS.prod;
  return null;
}

export const entorno = elegirEntorno(location.hostname);
