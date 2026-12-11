import { birthDateParts, declaredAge, parseBirthDate, parseIsoDate } from './age';
import {
  labelToInterestId,
  labelToLifestyleId,
  interestLabel,
  interestsByCategory,
  lifestyleCategoryOf,
  cloneCatalog,
} from './catalog';
import { computeCompleteness, isCandidateEligible, roleFlags } from './completeness';
import { defaultPreferences, emptyFormValues, profileToFormValues } from './defaults';
import { toPublicProfile } from './publicView';
import type { MyProfile } from './types';
import { ProfileValidationError, validatePreferences, validateProfileInput } from './validation';

const TODAY = '2026-12-08';

const profile: MyProfile = {
  basics: {
    firstName: 'Ana',
    birthDate: '1995-06-15',
    city: 'Madrid',
    cityId: null,
    gender: 'woman',
  },
  about: {
    bio: 'Cocino los domingos y paseo por el río siempre que puedo.',
    occupation: 'Diseñadora',
    interests: ['running', 'books', 'wine'],
    lifestyle: ['early_bird', 'has_dog'],
    traits: ['calm'],
  },
  prompts: [{ questionId: 'sunday', answer: 'Café y paseo.' }],
  photos: [
    {
      id: 'p1',
      ref: { kind: 'device', uri: 'file:///a.jpg' },
      source: { uri: 'file:///a.jpg' },
      width: 800,
      height: 1000,
      mimeType: 'image/jpeg',
      byteSize: 1000,
      processingStatus: 'ready',
      moderationStatus: 'approved',
    },
  ],
  preferences: {
    genders: ['man'],
    ageMin: 28,
    ageMax: 42,
    maxDistanceKm: 50,
    anyGender: false,
  },
  updatedAt: '2026-12-08T10:00:00.000Z',
};

describe('declared age', () => {
  it('counts completed years', () => {
    expect(declaredAge('2008-12-08', TODAY)).toBe(18);
    expect(declaredAge('2008-12-09', TODAY)).toBe(17);
  });

  it('handles 29 February birthdays like the server', () => {
    expect(declaredAge('2008-02-29', '2026-02-28')).toBe(17);
    expect(declaredAge('2008-02-29', '2026-03-01')).toBe(18);
    expect(declaredAge('2008-02-29', '2028-02-29')).toBe(20);
  });

  it('accepts a Date as today (local fields)', () => {
    expect(declaredAge('2000-01-01', new Date(2026, 0, 1))).toBe(26);
  });

  it('parses birth dates strictly', () => {
    expect(parseIsoDate('2000-02-29')).toEqual({ year: 2000, month: 2, day: 29 });
    expect(parseIsoDate('1900-02-29')).toBeNull();
    expect(parseIsoDate('2000-2-9')).toBeNull();
    expect(parseIsoDate('0000-01-01')).toBeNull();
    expect(parseBirthDate({ day: '9', month: '3', year: '1990' })).toBe('1990-03-09');
    expect(parseBirthDate({ day: '31', month: '2', year: '1990' })).toBeNull();
    expect(parseBirthDate({ day: '', month: '3', year: '1990' })).toBeNull();
    expect(parseBirthDate({ day: '1', month: '3', year: '90' })).toBeNull();
    expect(birthDateParts('1990-03-09')).toEqual({ day: '9', month: '3', year: '1990' });
    expect(birthDateParts(null)).toEqual({ day: '', month: '', year: '' });
  });
});

describe('catalog helpers', () => {
  it('resolves labels and ids', () => {
    expect(interestLabel('live_music')).toBe('Música en directo');
    expect(labelToInterestId('Cocina de mercado')).toBe('market_cooking');
    expect(labelToInterestId('Inexistente')).toBeNull();
    expect(labelToLifestyleId('Madrugar')).toBe('early_bird');
    expect(lifestyleCategoryOf('night_owl')).toEqual({ id: 'schedule', exclusive: true });
    expect(interestsByCategory().length).toBe(12);
  });

  it('exposes a mutable copy without sentimental intents', () => {
    const copy = cloneCatalog();
    expect(copy).not.toHaveProperty('intents');
    expect(copy.limits).not.toHaveProperty('distanceOptionsKm');
    expect(copy.limits).toMatchObject({
      distanceStepKm: 5,
      distanceSliderMinKm: 5,
      photoAspect: 0.8,
    });
    copy.genders.pop();
    expect(cloneCatalog().genders).toHaveLength(4);
  });
});

describe('completeness', () => {
  it('is seeking-ready for a full profile and eligible only with the role', () => {
    const roles = roleFlags(['cupid', 'candidate']);
    const result = computeCompleteness(profile, roles, TODAY);
    expect(result.seekingReady).toBe(true);
    expect(result.missingRequired).toEqual([]);
    expect(result.missingRecommended).toEqual(['more_photos']);
    expect(isCandidateEligible(profile, roles, TODAY)).toBe(true);
    expect(isCandidateEligible(profile, roleFlags(['cupid']), TODAY)).toBe(false);
  });
});

describe('public view', () => {
  it('never contains birth date, gender or preferences', () => {
    const view = toPublicProfile(profile, TODAY);
    const json = JSON.stringify(view);
    expect(json).not.toContain('1995');
    expect(json).not.toMatch(/birth/i);
    expect(json).not.toMatch(/gender/i);
    expect(json).not.toMatch(/preferences/i);
    expect(json).not.toContain('woman');
    expect(view.age).toBe(31);
    expect(view.isSynthetic).toBe(false);
    expect(view.displayName).toBe('Ana');
    expect(view.interests).toEqual(['Running', 'Libros', 'Vino']);
    expect(view.lifestyle).toEqual(['Madrugar', 'Con perro']);
    expect(view).not.toHaveProperty('relationshipIntent');
    expect(view).not.toHaveProperty('lookingFor');
    expect(view.prompts[0]?.question).toBe('Mi domingo perfecto es…');
    expect(view.photos).toHaveLength(1);
    expect(view.portraits.length).toBeGreaterThanOrEqual(1);
    expect(view.tagline.length).toBeLessThanOrEqual(70);
  });

  it('works without optional data', () => {
    const view = toPublicProfile(
      { ...profile, photos: [], about: { ...profile.about, occupation: null } },
      TODAY,
    );
    expect(view.photos).toEqual([]);
    expect(view.portraits).toHaveLength(1);
    expect(view.occupation).toBeUndefined();
  });
});

describe('defaults and validation helpers', () => {
  it('builds sensible defaults', () => {
    expect(defaultPreferences(20)).toMatchObject({ ageMin: 18, ageMax: 28, genders: [] });
    expect(defaultPreferences(95).ageMax).toBe(99);
    expect(emptyFormValues().birthDate).toEqual({ day: '', month: '', year: '' });
    const values = profileToFormValues(profile);
    expect(values.birthDate).toEqual({ day: '15', month: '6', year: '1995' });
    expect(values.occupation).toBe('Diseñadora');
  });

  it('validates a whole profile and wraps errors', () => {
    expect(validateProfileInput(profile, TODAY)).toEqual([]);
    const errors = validateProfileInput(
      { ...profile, basics: { ...profile.basics, firstName: '' } },
      TODAY,
    );
    expect(errors).toEqual([{ field: 'basics.firstName', code: 'required' }]);
    const error = new ProfileValidationError(errors);
    expect(error).toBeInstanceOf(ProfileValidationError);
    expect(error).toBeInstanceOf(Error);
    expect(error.errors).toBe(errors);
  });
});

describe('anyGender', () => {
  const base = { ageMin: 25, ageMax: 40, maxDistanceKm: 50 };
  it('is exclusive with chosen genders', () => {
    expect(validatePreferences({ ...base, genders: [], anyGender: true })).toEqual([]);
    expect(validatePreferences({ ...base, genders: ['woman'], anyGender: true })).toEqual([
      { field: 'preferences.genders', code: 'conflict' },
    ]);
    expect(validatePreferences({ ...base, genders: [] })).toEqual([]);
  });

  it('satisfies preference_genders; empty with anyGender=false does not', () => {
    const roles = roleFlags(['cupid', 'candidate']);
    const any = {
      ...profile,
      preferences: { ...profile.preferences!, genders: [], anyGender: true },
    };
    expect(computeCompleteness(any, roles, TODAY).seekingReady).toBe(true);
    const none = { ...profile, preferences: { ...profile.preferences!, genders: [] } };
    const result = computeCompleteness(none, roles, TODAY);
    expect(result.seekingReady).toBe(false);
    expect(result.missingRequired).toEqual(['preference_genders']);
  });

  it('defaults to a choice still to be made', () => {
    expect(defaultPreferences(30)).toMatchObject({ genders: [], anyGender: false });
  });
});

describe('photo crop', () => {
  const crop = { x: 0, y: 0, width: 1, height: 1 };
  it('is propagated to the public photos only when present', () => {
    const withCrop = toPublicProfile(
      { ...profile, photos: [{ ...profile.photos[0]!, crop }] },
      TODAY,
    );
    expect(withCrop.photos[0]?.crop).toEqual(crop);
    expect(toPublicProfile(profile, TODAY).photos[0]).not.toHaveProperty('crop');
  });

  it('is validated inside a whole profile (800x1000 needs a 4:5 rectangle)', () => {
    const bad = { ...profile, photos: [{ ...profile.photos[0]!, crop: { ...crop, height: 0.5 } }] };
    expect(validateProfileInput(bad, TODAY)).toEqual([
      { field: 'photos[0].crop', code: 'invalid_crop' },
    ]);
    const ok = { ...profile, photos: [{ ...profile.photos[0]!, crop }] };
    expect(validateProfileInput(ok, TODAY)).toEqual([]);
  });
});
