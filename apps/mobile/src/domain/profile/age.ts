import type { BirthDateParts } from './types';

/** Fecha de referencia: ISO `YYYY-MM-DD` o un `Date` (se usan sus campos locales). */
export type DateInput = string | Date;

export interface IsoParts {
  year: number;
  month: number;
  day: number;
}

const ISO_DATE = /^([0-9]{4})-([0-9]{2})-([0-9]{2})$/;

const isLeap = (y: number) => (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;
const daysInMonth = (y: number, m: number) =>
  m === 2 ? (isLeap(y) ? 29 : 28) : [4, 6, 9, 11].includes(m) ? 30 : 31;

/** Parte una fecha ISO estricta; null si está mal formada o no existe en el calendario. */
export function parseIsoDate(value: string): IsoParts | null {
  const m = ISO_DATE.exec(value);
  if (!m) return null;
  const year = Number(m[1]);
  const month = Number(m[2]);
  const day = Number(m[3]);
  if (year < 1 || month < 1 || month > 12 || day < 1 || day > daysInMonth(year, month)) return null;
  return { year, month, day };
}

export function toIsoDate(date: DateInput): string {
  if (typeof date === 'string') return date;
  const p = (n: number, w: number) => String(n).padStart(w, '0');
  return `${p(date.getFullYear(), 4)}-${p(date.getMonth() + 1, 2)}-${p(date.getDate(), 2)}`;
}

function parts(date: DateInput): IsoParts {
  const parsed = parseIsoDate(toIsoDate(date));
  if (!parsed) throw new Error(`Invalid date: ${String(date)}`);
  return parsed;
}

/** Orden lexicográfico de fechas ISO válidas. */
export const isAfter = (a: string, b: string) => a > b;

/**
 * Edad declarada en años cumplidos (nunca «verificada»). Quien nació un 29 de febrero cumple
 * el 1 de marzo en los años no bisiestos (igual que el servidor).
 */
export function declaredAge(birthDate: DateInput, today: DateInput): number {
  const b = parts(birthDate);
  const t = parts(today);
  const beforeBirthday = t.month < b.month || (t.month === b.month && t.day < b.day);
  return t.year - b.year - (beforeBirthday ? 1 : 0);
}

/** `{ day, month, year }` en texto → fecha ISO, o null si no es una fecha real. */
export function parseBirthDate(input: BirthDateParts): string | null {
  const digits = (s: string) => /^[0-9]+$/.test(s.trim());
  if (!digits(input.day) || !digits(input.month) || !digits(input.year)) return null;
  const year = Number(input.year.trim());
  if (input.year.trim().length !== 4) return null;
  const p = (n: number, w: number) => String(n).padStart(w, '0');
  const iso = `${p(year, 4)}-${p(Number(input.month), 2)}-${p(Number(input.day), 2)}`;
  return parseIsoDate(iso) ? iso : null;
}

/** Fecha ISO → partes en texto para el formulario. */
export function birthDateParts(iso: string | null | undefined): BirthDateParts {
  const parsed = iso ? parseIsoDate(iso) : null;
  if (!parsed) return { day: '', month: '', year: '' };
  return { day: String(parsed.day), month: String(parsed.month), year: String(parsed.year) };
}
