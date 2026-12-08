import { PROFILE_LIMITS as LIMITS } from './catalog';
import type { BirthDateParts, ValidationCode } from './types';

/** Fecha de referencia: ISO `YYYY-MM-DD` o un `Date` (se usan sus campos locales). */
export type DateInput = string | Date;

export interface IsoParts {
  year: number;
  month: number;
  day: number;
}

const ISO_DATE = /^([0-9]{4})-([0-9]{2})-([0-9]{2})$/;

const isLeap = (y: number) => (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;

/** Días del mes (`month` 1–12) con años bisiestos (gregoriano). */
export const daysInMonth = (year: number, month: number): number =>
  month === 2 ? (isLeap(year) ? 29 : 28) : [4, 6, 9, 11].includes(month) ? 30 : 31;

export const MONTH_NAMES_ES: readonly string[] = [
  'Enero',
  'Febrero',
  'Marzo',
  'Abril',
  'Mayo',
  'Junio',
  'Julio',
  'Agosto',
  'Septiembre',
  'Octubre',
  'Noviembre',
  'Diciembre',
];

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

const DIGITS = /^[0-9]+$/;

/**
 * `{ day, month, year }` en texto → fecha ISO, o null si falta alguna parte o no es una fecha real.
 * No corrige nunca nada (31 de febrero → null).
 */
export function birthDateFromParts(input: BirthDateParts): string | null {
  const day = input.day.trim();
  const month = input.month.trim();
  const year = input.year.trim();
  if (!DIGITS.test(day) || !DIGITS.test(month) || !DIGITS.test(year) || year.length !== 4) {
    return null;
  }
  const p = (n: number, w: number) => String(n).padStart(w, '0');
  const iso = `${p(Number(year), 4)}-${p(Number(month), 2)}-${p(Number(day), 2)}`;
  return parseIsoDate(iso) ? iso : null;
}

/** Fecha ISO → partes en texto para el formulario (vacías si no hay fecha válida). */
export function partsFromBirthDate(iso: string | null | undefined): BirthDateParts {
  const parsed = iso ? parseIsoDate(iso) : null;
  if (!parsed) return { day: '', month: '', year: '' };
  return { day: String(parsed.day), month: String(parsed.month), year: String(parsed.year) };
}

/** Nombres anteriores (compatibilidad con las pantallas). */
export const parseBirthDate = birthDateFromParts;
export const birthDateParts = partsFromBirthDate;

/**
 * Valida la fecha escrita en tres selectores, SIN corregirla: devuelve el código de error o null.
 * Incompleta → `required`; inexistente (31-02, mes 25…) → `invalid_date`; posterior a `today` →
 * `future_date`; menor de 18 → `underage`; mayor de 99 → `too_old`. Edad declarada, no verificada.
 */
export function validateBirthDateParts(
  input: BirthDateParts,
  today: DateInput,
): ValidationCode | null {
  if (!input.day.trim() || !input.month.trim() || !input.year.trim()) return 'required';
  const iso = birthDateFromParts(input);
  if (iso === null) return 'invalid_date';
  const todayIso = toIsoDate(today);
  if (isAfter(iso, todayIso)) return 'future_date';
  const age = declaredAge(iso, today);
  if (age < LIMITS.minAge) return 'underage';
  if (age > LIMITS.maxAge) return 'too_old';
  return null;
}

/** Años que ofrece el selector: de `año − 18` a `año − 99`, en orden descendente. */
export function birthYearRange(today: DateInput): number[] {
  const { year } = parts(today);
  const years: number[] = [];
  for (let y = year - LIMITS.minAge; y >= year - LIMITS.maxAge; y -= 1) years.push(y);
  return years;
}
