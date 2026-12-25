// Datos del cliente y contactos tal como vienen del CRM Llyasa, de solo lectura (D-87). Desde C05-E2 no se editan aquí.
import { sb } from '../supabase.js';
import { el, num } from '../ui.js';

export const AVISO_CRM = 'Los datos vienen del CRM Llyasa. Para corregirlos, solicítalo en el CRM.';

const ETIQUETA = {
  parque_vehicular: 'Parque vehicular', camiones: 'Camiones', direccion: 'Dirección', cp: 'Código postal',
  poblacion: 'Población', abreviacion: 'Abreviacion (EDN asignado)', sucursal: 'Sucursal', segmento: 'Segmento',
  subsegmento: 'Subsegmento',
};
const SECCIONES = [
  { titulo: 'Parque y dirección', campos: ['parque_vehicular', 'camiones', 'direccion', 'cp', 'poblacion'] },
  { titulo: 'Asignación', campos: ['abreviacion', 'sucursal'] },
  { titulo: 'Clasificación', campos: ['segmento', 'subsegmento'] },
];

/** Abreviaciones de EDN inactivos (D-81). Si no se pueden leer, solo se pierde la distinción. */
export async function leerInactivas() {
  const { data } = await sb.rpc('abreviaciones_inactivas');
  return data || [];
}
/** Texto de una Abreviacion que no le cuenta a nadie. */
export const sinEdn = (abrev, inactivas) => ((inactivas || []).includes(String(abrev).trim().toUpperCase()) ? 'EDN inactivo' : 'sin EDN');

function valorVisible(d, campo) {
  const v = d[campo];
  if (v === null || v === undefined || v === '') return '—';
  if (campo === 'parque_vehicular' || campo === 'camiones') return num(v);
  if (campo === 'abreviacion') return `${v} · ${d.edn_abreviacion || sinEdn(v, d.inactivas)}`;
  return String(v);
}

/** Tarjeta "Datos del CRM". */
export function tarjetaDatosCrm(d) {
  return el('section', { class: 'tarjeta', 'aria-labelledby': 'datos-crm-t' },
    el('h2', { id: 'datos-crm-t' }, 'Datos del CRM'),
    el('p', { class: 'peq' }, AVISO_CRM),
    SECCIONES.map((s) => el('div', { class: 'col', style: { gap: '6px' } },
      el('h3', { style: { margin: 0 } }, s.titulo),
      el('div', { class: 'rejilla-2', style: { fontSize: '13px' } }, s.campos.map((c) => el('div', { dataset: { campo: c } },
        el('div', { class: 'peq' }, ETIQUETA[c]), el('b', {}, valorVisible(d, c))))))));
}

/** Tarjeta de contactos del CRM. */
export function tarjetaContactos(d) {
  const lista = d.contactos || [];
  return el('section', { class: 'tarjeta', 'aria-labelledby': 'cont-t' }, el('h2', { id: 'cont-t' }, 'Contactos'),
    el('div', { class: 'col', style: { gap: '8px' } },
      lista.length ? lista.map((k) => el('div', { style: { fontSize: '13px' }, dataset: { contacto: k.id } },
        el('b', {}, k.nombre || 'Contacto sin nombre'), k.puesto ? ` · ${k.puesto}` : '', el('br'),
        el('span', { class: 'sub' }, [k.celular, k.telefono, k.email].filter(Boolean).join(' · ') || 'sin datos de contacto')))
        : el('p', { class: 'sub' }, 'Sin contactos en el CRM.')),
    el('p', { class: 'peq' }, AVISO_CRM));
}
