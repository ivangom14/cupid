import { readFileSync } from 'node:fs';
import path from 'node:path';

import { computeCompleteness } from './completeness';
import type { CompletenessSubject } from './completeness';
import type { FieldError, RawAbout, RawBasics, RawPhoto, RawPreferences, RawPrompt } from './types';
import {
  validateAbout,
  validateBasics,
  validateIntent,
  validatePhoto,
  validatePreferences,
  validatePrompts,
} from './validation';

// Los MISMOS casos que ejecuta pytest (apps/api): contracts/validation-cases.json.
interface Case {
  name: string;
  section: 'basics' | 'about' | 'intent' | 'prompts' | 'preferences' | 'photo' | 'completeness';
  roles?: { cupid: boolean; seeking: boolean };
  input: Record<string, unknown>;
  expect: { errors?: FieldError[]; completeness?: unknown };
}

const doc = JSON.parse(
  readFileSync(path.resolve(__dirname, '../../../../../contracts/validation-cases.json'), 'utf8'),
) as { today: string; cases: Case[] };

const byFieldCode = (a: FieldError, b: FieldError) =>
  a.field.localeCompare(b.field) || a.code.localeCompare(b.code);

function errorsFor(c: Case): FieldError[] {
  const input = c.input;
  switch (c.section) {
    case 'basics':
      return validateBasics(input as RawBasics, doc.today);
    case 'about':
      return validateAbout(input as RawAbout);
    case 'intent':
      return validateIntent(input.intent as string | null);
    case 'prompts':
      return validatePrompts(input.prompts as RawPrompt[]);
    case 'preferences':
      return validatePreferences(input as unknown as RawPreferences);
    case 'photo':
      return validatePhoto(input as unknown as RawPhoto);
    default:
      throw new Error(`unexpected section ${c.section}`);
  }
}

describe('shared validation cases (contracts/validation-cases.json)', () => {
  it('has at least 40 uniquely named cases', () => {
    expect(doc.cases.length).toBeGreaterThanOrEqual(40);
    expect(new Set(doc.cases.map((c) => c.name)).size).toBe(doc.cases.length);
  });

  it.each(doc.cases.map((c) => [c.name, c] as const))('%s', (_name, c) => {
    if (c.section === 'completeness') {
      expect(c.roles).toBeDefined();
      const result = computeCompleteness(
        c.input as unknown as CompletenessSubject,
        c.roles ?? { cupid: false, seeking: false },
        doc.today,
      );
      expect(result).toEqual(c.expect.completeness);
    } else {
      expect([...errorsFor(c)].sort(byFieldCode)).toEqual(
        [...(c.expect.errors ?? [])].sort(byFieldCode),
      );
    }
  });
});
