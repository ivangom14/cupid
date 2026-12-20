// Fechas y horas del chat en español, en la hora local del dispositivo. Funciones puras con `now`
// inyectable (las pruebas fijan el reloj).
const WEEKDAYS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado'];
const MONTHS = [
  'enero',
  'febrero',
  'marzo',
  'abril',
  'mayo',
  'junio',
  'julio',
  'agosto',
  'septiembre',
  'octubre',
  'noviembre',
  'diciembre',
];

const pad = (n: number) => String(n).padStart(2, '0');
const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
const DAY_MS = 86_400_000;

/** Días naturales de diferencia (hoy = 0), robusto al cambio de hora. */
function daysAgo(date: Date, now: Date): number {
  return Math.round((startOfDay(now) - startOfDay(date)) / DAY_MS);
}

/** `14:05` (hora local). Vacío si la fecha no es válida. */
export function clockTime(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Clave estable del día local (agrupa mensajes bajo un separador). */
export function dayKey(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? ''
    : `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** Separador de día: «Hoy», «Ayer», «sábado 19 de diciembre» (con año si no es el actual). */
export function dayLabel(iso: string, now: Date = new Date()): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const diff = daysAgo(d, now);
  if (diff === 0) return 'Hoy';
  if (diff === 1) return 'Ayer';
  const base = `${WEEKDAYS[d.getDay()]} ${d.getDate()} de ${MONTHS[d.getMonth()]}`;
  return d.getFullYear() === now.getFullYear() ? base : `${base} de ${d.getFullYear()}`;
}

/** Hora relativa de la lista: hoy «14:05», ayer «Ayer», esta semana «lunes», antes «19/12/2026». */
export function listTime(iso: string, now: Date = new Date()): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const diff = daysAgo(d, now);
  if (diff <= 0) return clockTime(iso);
  if (diff === 1) return 'Ayer';
  if (diff < 7) return WEEKDAYS[d.getDay()]!;
  return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}`;
}

/** Insignia: sin cifras gigantes. */
export function badgeText(count: number): string {
  return count > 9 ? '9+' : String(count);
}
