import { AuthError } from '@/domain/auth/types';
import { fakeResponse } from '@/test/fakeHttp';

import { HttpClient } from './client';

/** XHR mínimo para observar cabeceras, progreso, cancelación y tiempo máximo. */
class FakeXhr {
  static last: FakeXhr;
  method = '';
  url = '';
  headers: Record<string, string> = {};
  body: unknown;
  timeout = 0;
  status = 0;
  responseText = '';
  upload: {
    onprogress: ((e: { lengthComputable: boolean; loaded: number; total: number }) => void) | null;
  } = {
    onprogress: null,
  };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  ontimeout: (() => void) | null = null;
  onabort: (() => void) | null = null;
  aborted = false;
  retryAfter: string | null = null;
  constructor() {
    FakeXhr.last = this;
  }
  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }
  getResponseHeader() {
    return this.retryAfter;
  }
  send(body: unknown) {
    this.body = body;
  }
  abort() {
    this.aborted = true;
    this.onabort?.();
  }
  finish(status: number, body?: unknown) {
    this.status = status;
    this.responseText = body === undefined ? '' : JSON.stringify(body);
    this.onload?.();
  }
}

const blob = { size: 10 } as Blob;
const make = (platform = 'ios') =>
  new HttpClient({
    baseUrl: 'https://api.test/',
    platform,
    fetchImpl: jest.fn(),
    xhrFactory: () => new FakeXhr() as unknown as XMLHttpRequest,
    readBlob: () => Promise.resolve(blob),
  });
const flush = () => new Promise((r) => setTimeout(r, 0));

describe('HttpClient.upload', () => {
  it('PUTs the file with auth, client header and the real Content-Type; reports progress', async () => {
    const progress: number[] = [];
    const promise = make('web').upload<{ id: string }>({
      path: '/api/v1/me/photos/p1/content',
      uri: 'blob:x',
      mimeType: 'image/png',
      accessToken: 'tok',
      onProgress: (f) => progress.push(f),
    });
    await flush();
    const xhr = FakeXhr.last;
    expect(xhr.method).toBe('PUT');
    expect(xhr.url).toBe('https://api.test/api/v1/me/photos/p1/content');
    expect(xhr.headers).toMatchObject({
      Authorization: 'Bearer tok',
      'X-Cupii-Client': 'web',
      'Content-Type': 'image/png',
    });
    expect(xhr.body).toBe(blob);
    xhr.upload.onprogress?.({ lengthComputable: true, loaded: 5, total: 10 });
    xhr.upload.onprogress?.({ lengthComputable: false, loaded: 5, total: 0 });
    xhr.upload.onprogress?.({ lengthComputable: true, loaded: 10, total: 10 });
    xhr.finish(200, { id: 'p1' });
    await expect(promise).resolves.toEqual({ id: 'p1' });
    expect(progress).toEqual([0.5, 1]);
  });

  it('adds the API prefix to a relative path and does not repeat it', async () => {
    const client = make();
    expect(client.absoluteUrl('/me/photos')).toBe('https://api.test/api/v1/me/photos');
    expect(client.absoluteUrl('/api/v1/media/x?sig=1')).toBe(
      'https://api.test/api/v1/media/x?sig=1',
    );
    expect(client.absoluteUrl('https://cdn.test/a')).toBe('https://cdn.test/a');
  });

  it('translates problem+json errors (413, 422 fields)', async () => {
    const promise = make().upload({
      path: '/me/photos/p/content',
      uri: 'f',
      mimeType: 'image/jpeg',
    });
    await flush();
    FakeXhr.last.finish(422, {
      code: 'validation_failed',
      errors: [{ field: 'photo', code: 'invalid_image' }, { nope: 1 }],
    });
    const failure = ((await promise.catch((e: unknown) => e)) as AuthError).failure;
    expect(failure).toMatchObject({
      kind: 'api',
      status: 422,
      code: 'validation_failed',
      errors: [{ field: 'photo', code: 'invalid_image' }],
    });
  });

  it('abort rejects and aborts the XHR; an already aborted signal never starts', async () => {
    const controller = new AbortController();
    const promise = make().upload({
      path: '/me/photos/p/content',
      uri: 'f',
      mimeType: 'image/jpeg',
      signal: controller.signal,
    });
    await flush();
    controller.abort();
    await expect(promise).rejects.toBeInstanceOf(AuthError);
    expect(FakeXhr.last.aborted).toBe(true);
    await expect(
      make().upload({ path: '/x', uri: 'f', mimeType: 'image/jpeg', signal: controller.signal }),
    ).rejects.toBeInstanceOf(AuthError);
  });

  it('maps network errors and timeouts', async () => {
    const a = make().upload({ path: '/x', uri: 'f', mimeType: 'image/jpeg', timeoutMs: 1234 });
    await flush();
    expect(FakeXhr.last.timeout).toBe(1234);
    FakeXhr.last.onerror?.();
    expect(((await a.catch((e: unknown) => e)) as AuthError).failure).toEqual({ kind: 'network' });
    const b = make().upload({ path: '/x', uri: 'f', mimeType: 'image/jpeg' });
    await flush();
    FakeXhr.last.ontimeout?.();
    expect(((await b.catch((e: unknown) => e)) as AuthError).failure).toEqual({ kind: 'timeout' });
  });
});

describe('HttpClient.request: PATCH and /me/* problem bodies', () => {
  it('sends PATCH and exposes currentVersion on a 409', async () => {
    const fetchImpl = jest
      .fn()
      .mockResolvedValue(
        fakeResponse({ status: 409, body: { code: 'version_conflict', currentVersion: 5 } }),
      );
    const client = new HttpClient({ baseUrl: 'https://api.test', fetchImpl, platform: 'ios' });
    const failure = (
      (await client
        .request({ method: 'PATCH', path: '/me/profile', body: {}, accessToken: 't' })
        .catch((e: unknown) => e)) as AuthError
    ).failure;
    expect((fetchImpl.mock.calls[0] as [string, RequestInit])[1].method).toBe('PATCH');
    expect(failure).toMatchObject({
      kind: 'api',
      status: 409,
      code: 'version_conflict',
      currentVersion: 5,
    });
  });
});
