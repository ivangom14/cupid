// Utilidades de prueba: fetch falso y fábricas de respuestas de la API.
import type { Account, AuthResult } from '@/contracts/api.generated';

export interface FakeResponseInit {
  status?: number;
  body?: unknown;
  headers?: Record<string, string>;
}

export function fakeResponse({
  status = 200,
  body,
  headers = {},
}: FakeResponseInit = {}): Response {
  const lower = Object.fromEntries(Object.entries(headers).map(([k, v]) => [k.toLowerCase(), v]));
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name: string) => lower[name.toLowerCase()] ?? null },
    json: () =>
      body === undefined ? Promise.reject(new SyntaxError('no body')) : Promise.resolve(body),
  } as unknown as Response;
}

export const problem = (status: number, code: string, extra: Record<string, unknown> = {}) =>
  fakeResponse({ status, body: { status, code, ...extra } });

export const ACCOUNT_A: Account = {
  id: '11111111-1111-4111-8111-111111111111',
  email: 'a@example.test',
  emailVerified: true,
  birthDate: '1990-01-01',
  ageStatus: 'declared',
  consents: [],
  createdAt: '2026-12-01T00:00:00Z',
  methods: { password: true, identities: [] },
  requirements: [],
  status: 'active',
};

export const ACCOUNT_B: Account = {
  ...ACCOUNT_A,
  id: '22222222-2222-4222-8222-222222222222',
  email: 'b@example.test',
};

export function authResult(
  n: number,
  { account = ACCOUNT_A, refresh = true, ttlMs = 15 * 60_000, now = Date.now() } = {},
): AuthResult {
  return {
    account,
    tokens: {
      accessToken: `access-${n}`,
      accessTokenExpiresAt: new Date(now + ttlMs).toISOString(),
      refreshToken: refresh ? `refresh-${n}` : null,
      refreshTokenExpiresAt: new Date(now + 30 * 86_400_000).toISOString(),
      tokenType: 'Bearer',
    },
  };
}
