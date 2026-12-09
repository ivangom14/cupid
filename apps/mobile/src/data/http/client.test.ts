import { AuthError } from '@/domain/auth/types';
import { fakeResponse, problem } from '@/test/fakeHttp';

import { HttpClient } from './client';

const make = (fetchImpl: jest.Mock, platform = 'ios', timeoutMs?: number) =>
  new HttpClient({ baseUrl: 'https://api.test/', fetchImpl, platform, timeoutMs });

const failure = async (promise: Promise<unknown>) => {
  try {
    await promise;
  } catch (error) {
    expect(error).toBeInstanceOf(AuthError);
    return (error as AuthError).failure;
  }
  throw new Error('expected rejection');
};

describe('HttpClient', () => {
  it('builds the URL, sends the client header and the Bearer token, and parses JSON', async () => {
    const fetchImpl = jest.fn().mockResolvedValue(fakeResponse({ body: { ok: 1 } }));
    const out = await make(fetchImpl).request({
      method: 'POST',
      path: '/account/age',
      body: { a: 1 },
      accessToken: 'tok',
    });
    expect(out).toEqual({ ok: 1 });
    const [url, init] = fetchImpl.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('https://api.test/api/v1/account/age');
    expect(init.headers).toMatchObject({
      'X-Cupii-Client': 'native',
      Authorization: 'Bearer tok',
      'Content-Type': 'application/json',
    });
    expect(init.body).toBe('{"a":1}');
    expect(init).not.toHaveProperty('credentials');
  });

  it('returns undefined on 204', async () => {
    const fetchImpl = jest.fn().mockResolvedValue(fakeResponse({ status: 204 }));
    await expect(make(fetchImpl).request({ method: 'POST', path: '/x' })).resolves.toBeUndefined();
  });

  // Regresión (E2E 3E): sin `include` en login/verify/OIDC el navegador descartaba la cookie y la
  // sesión web no sobrevivía a una recarga.
  it('web: credentials include on every /auth/* route (they set or send the cookie), omit elsewhere', async () => {
    const fetchImpl = jest.fn().mockResolvedValue(fakeResponse({ status: 204 }));
    const client = make(fetchImpl, 'web');
    await client.request({ method: 'POST', path: '/auth/refresh' });
    await client.request({ method: 'POST', path: '/auth/logout' });
    await client.request({ method: 'POST', path: '/auth/login', body: {} });
    await client.request({ method: 'POST', path: '/auth/email/verify', body: {} });
    await client.request({ method: 'POST', path: '/auth/oidc/apple', body: {} });
    await client.request({ method: 'GET', path: '/account' });
    const inits = fetchImpl.mock.calls.map((c) => c[1] as RequestInit);
    expect(inits.map((i) => i.credentials)).toEqual([
      'include',
      'include',
      'include',
      'include',
      'include',
      'omit',
    ]);
    expect(inits[0]?.headers).toMatchObject({ 'X-Cupii-Client': 'web' });
  });

  it('parses problem+json into AuthError (code, status, retryAfterSeconds)', async () => {
    const fetchImpl = jest
      .fn()
      .mockResolvedValue(problem(429, 'rate_limited', { retryAfterSeconds: 42, detail: 'secret' }));
    const f = await failure(make(fetchImpl).request({ method: 'POST', path: '/auth/login' }));
    expect(f).toEqual({ kind: 'api', status: 429, code: 'rate_limited', retryAfterSeconds: 42 });
  });

  it('falls back to the Retry-After header and to code unknown for non-JSON bodies', async () => {
    const fetchImpl = jest
      .fn()
      .mockResolvedValue(fakeResponse({ status: 500, headers: { 'Retry-After': '7' } }));
    const f = await failure(make(fetchImpl).request({ method: 'GET', path: '/x' }));
    expect(f).toEqual({ kind: 'api', status: 500, code: 'unknown', retryAfterSeconds: 7 });
  });

  it.each([502, 503, 504])('maps %i to unavailable', async (status) => {
    const fetchImpl = jest.fn().mockResolvedValue(problem(status, 'whatever'));
    expect(await failure(make(fetchImpl).request({ method: 'GET', path: '/x' }))).toEqual({
      kind: 'unavailable',
    });
  });

  it('maps a fetch rejection to network', async () => {
    const fetchImpl = jest.fn().mockRejectedValue(new TypeError('Network request failed'));
    expect(await failure(make(fetchImpl).request({ method: 'GET', path: '/x' }))).toEqual({
      kind: 'network',
    });
  });

  it('maps an aborted request to timeout', async () => {
    jest.useFakeTimers();
    try {
      const fetchImpl = jest.fn(
        (_url: string, init: RequestInit) =>
          new Promise((_resolve, reject) => {
            init.signal?.addEventListener('abort', () => reject(new Error('aborted')));
          }),
      );
      const pending = failure(
        make(fetchImpl as unknown as jest.Mock, 'ios', 1000).request({ method: 'GET', path: '/x' }),
      );
      await jest.advanceTimersByTimeAsync(1001);
      expect(await pending).toEqual({ kind: 'timeout' });
    } finally {
      jest.useRealTimers();
    }
  });
});
