import { resolveAuthRoute } from './resolveAuthRoute';
import { errorMessage, failureMessage, waitText } from './messages';
import {
  cleanCode,
  emailMessage,
  passwordMessage,
  validateEmail,
  validatePassword,
} from './validation';
import { AuthError, type Account, type AuthStatus } from './types';

const base: Account = {
  id: 'a',
  email: 'a@b.co',
  emailVerified: true,
  ageStatus: 'declared',
  birthDate: '1990-01-01',
  status: 'active',
  createdAt: '2026-01-01T00:00:00Z',
  requirements: [],
  methods: { password: true, identities: [] },
  consents: [],
};

describe('resolveAuthRoute', () => {
  const cases: [AuthStatus, Account | null, string][] = [
    ['loading', null, 'loading'],
    ['signedOut', null, 'landing'],
    ['expired', null, 'sessionExpired'],
    ['disabled', null, 'accountDisabled'],
    ['demo', null, 'app'],
    ['signedIn', null, 'loading'],
    ['signedIn', base, 'app'],
    ['signedIn', { ...base, status: 'disabled' }, 'accountDisabled'],
    ['signedIn', { ...base, requirements: ['verify_email'] }, 'verifyEmail'],
    ['signedIn', { ...base, requirements: ['declare_age'] }, 'requirements'],
    ['signedIn', { ...base, requirements: ['accept_documents'] }, 'requirements'],
    ['signedIn', { ...base, requirements: ['declare_age', 'verify_email'] }, 'verifyEmail'],
  ];
  it.each(cases)('%s → %s', (status, account, route) => {
    expect(resolveAuthRoute(status, account)).toBe(route);
  });
});

describe('validación', () => {
  it('correo', () => {
    expect(validateEmail('')).toBe('required');
    expect(validateEmail('sin-arroba')).toBe('invalid');
    expect(validateEmail('  a@b.co ')).toBeNull();
    expect(emailMessage('x')).toMatch(/correo/i);
  });
  it('contraseña 10–128', () => {
    expect(validatePassword('')).toBe('required');
    expect(validatePassword('a'.repeat(9))).toBe('too_short');
    expect(validatePassword('a'.repeat(10))).toBeNull();
    expect(validatePassword('a'.repeat(128))).toBeNull();
    expect(validatePassword('a'.repeat(129))).toBe('too_long');
    expect(passwordMessage('corta')).toMatch(/10/);
  });
  it('código: solo 6 dígitos', () => {
    expect(cleanCode('12a3-456789')).toBe('123456');
  });
});

describe('mensajes', () => {
  it('fallos de red, servidor y tiempo', () => {
    expect(failureMessage({ kind: 'network' })).toMatch(/conexión/);
    expect(failureMessage({ kind: 'unavailable' })).toMatch(/no está disponible/);
    expect(failureMessage({ kind: 'timeout' })).toMatch(/tarda/);
  });
  it('429 con tiempo de espera', () => {
    const m = failureMessage({
      kind: 'api',
      status: 429,
      code: 'rate_limited',
      retryAfterSeconds: 90,
    });
    expect(m).toContain('2 minutos');
    expect(waitText(30)).toBe('30 segundos');
    expect(waitText(undefined)).toBe('unos minutos');
  });
  it('correo sin verificar', () => {
    expect(failureMessage({ kind: 'api', status: 403, code: 'email_not_verified' })).toMatch(
      /no está verificado/,
    );
  });
  it('códigos conocidos y desconocidos, sin detalles técnicos', () => {
    expect(failureMessage({ kind: 'api', status: 401, code: 'invalid_credentials' })).toMatch(
      /correo o la contraseña/,
    );
    expect(failureMessage({ kind: 'api', status: 401, code: 'token_expired' })).toMatch(/caducado/);
    expect(failureMessage({ kind: 'api', status: 500, code: 'unknown' })).toMatch(
      /no está disponible/,
    );
    expect(errorMessage(new Error('boom: stack trace'))).not.toMatch(/boom/);
    expect(errorMessage(new AuthError({ kind: 'network' }))).toMatch(/conexión/);
  });
});
