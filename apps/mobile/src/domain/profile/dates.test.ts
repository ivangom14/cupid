import {
  birthDateFromParts,
  birthYearRange,
  daysInMonth,
  MONTH_NAMES_ES,
  partsFromBirthDate,
  validateBirthDateParts,
} from './age';
import type { BirthDateParts } from './types';

const TODAY = '2026-12-08';
const parts = (day: string, month: string, year: string): BirthDateParts => ({ day, month, year });

describe('daysInMonth', () => {
  it('handles 28/29/30/31 and leap years', () => {
    expect(daysInMonth(2026, 1)).toBe(31);
    expect(daysInMonth(2026, 2)).toBe(28);
    expect(daysInMonth(2028, 2)).toBe(29);
    expect(daysInMonth(2000, 2)).toBe(29);
    expect(daysInMonth(1900, 2)).toBe(28);
    expect(daysInMonth(2026, 4)).toBe(30);
    expect(daysInMonth(2026, 6)).toBe(30);
    expect(daysInMonth(2026, 9)).toBe(30);
    expect(daysInMonth(2026, 11)).toBe(30);
    expect(daysInMonth(2026, 12)).toBe(31);
  });
});

describe('birthDateFromParts / partsFromBirthDate', () => {
  it('round-trips and never corrects an impossible date', () => {
    expect(birthDateFromParts(parts('9', '3', '1990'))).toBe('1990-03-09');
    expect(partsFromBirthDate('1990-03-09')).toEqual(parts('9', '3', '1990'));
    expect(partsFromBirthDate(null)).toEqual(parts('', '', ''));
    expect(partsFromBirthDate('1990-02-31')).toEqual(parts('', '', ''));
    expect(birthDateFromParts(parts('31', '2', '1990'))).toBeNull();
    expect(birthDateFromParts(parts('29', '2', '2001'))).toBeNull();
    expect(birthDateFromParts(parts('29', '2', '2000'))).toBe('2000-02-29');
    expect(birthDateFromParts(parts('', '3', '1990'))).toBeNull();
    expect(birthDateFromParts(parts('1', '3', '90'))).toBeNull();
    expect(birthDateFromParts(parts('x', '3', '1990'))).toBeNull();
  });
});

describe('validateBirthDateParts', () => {
  it.each([
    ['empty', parts('', '', ''), 'required'],
    ['missing day', parts('', '6', '1995'), 'required'],
    ['missing month', parts('15', '', '1995'), 'required'],
    ['missing year', parts('15', '6', ''), 'required'],
    ['31 February', parts('31', '2', '1995'), 'invalid_date'],
    ['29 February, common year', parts('29', '2', '2001'), 'invalid_date'],
    ['29 February, leap year', parts('29', '2', '2000'), null],
    ['31 April', parts('31', '4', '1995'), 'invalid_date'],
    ['day 58', parts('58', '6', '1995'), 'invalid_date'],
    ['day 0', parts('0', '6', '1995'), 'invalid_date'],
    ['month 25', parts('10', '25', '1995'), 'invalid_date'],
    ['non numeric', parts('a', '6', '1995'), 'invalid_date'],
    ['year 2222', parts('15', '6', '2222'), 'future_date'],
    ['tomorrow', parts('9', '12', '2026'), 'future_date'],
    ['today', parts('8', '12', '2026'), 'underage'],
    ['18th birthday today', parts('8', '12', '2008'), null],
    ['day before the 18th birthday', parts('9', '12', '2008'), 'underage'],
    ['99 years old', parts('8', '12', '1927'), null],
    ['100th birthday today', parts('8', '12', '1926'), 'too_old'],
  ] as const)('%s', (_name, input, expected) => {
    expect(validateBirthDateParts(input, TODAY)).toBe(expected);
  });

  it('accepts a Date as today', () => {
    expect(validateBirthDateParts(parts('8', '12', '2008'), new Date(2026, 11, 8))).toBeNull();
  });
});

describe('birthYearRange / MONTH_NAMES_ES', () => {
  it('goes from year-18 down to year-99', () => {
    const years = birthYearRange(TODAY);
    expect(years[0]).toBe(2008);
    expect(years[years.length - 1]).toBe(1927);
    expect(years).toHaveLength(82);
    expect([...years].sort((a, b) => b - a)).toEqual(years);
    expect(birthYearRange(new Date(2030, 0, 1))[0]).toBe(2012);
  });

  it('lists the twelve Spanish month names', () => {
    expect(MONTH_NAMES_ES).toHaveLength(12);
    expect(MONTH_NAMES_ES[0]).toBe('Enero');
    expect(MONTH_NAMES_ES[1]).toBe('Febrero');
    expect(MONTH_NAMES_ES[11]).toBe('Diciembre');
  });
});
