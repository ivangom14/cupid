import { parseEnv } from './env';

describe('parseEnv', () => {
  it('applies defaults', () => {
    expect(parseEnv({})).toEqual({
      dataSource: 'mock',
      apiUrl: 'http://localhost:8000',
      appEnv: 'development',
      appleSignIn: false,
    });
  });

  it('throws on production + mock', () => {
    expect(() => parseEnv({ EXPO_PUBLIC_APP_ENV: 'production' })).toThrow(/production/);
    expect(() =>
      parseEnv({ EXPO_PUBLIC_APP_ENV: 'production', EXPO_PUBLIC_DATA_SOURCE: 'mock' }),
    ).toThrow();
  });

  const prod = {
    EXPO_PUBLIC_APP_ENV: 'production',
    EXPO_PUBLIC_DATA_SOURCE: 'api',
    EXPO_PUBLIC_API_URL: 'https://api.example.test',
  };

  it('allows production + api over https', () => {
    expect(parseEnv(prod).appEnv).toBe('production');
  });

  it('requires https for the API in production', () => {
    expect(() => parseEnv({ ...prod, EXPO_PUBLIC_API_URL: 'http://api.example.test' })).toThrow(
      /https/,
    );
    expect(() => parseEnv({ ...prod, EXPO_PUBLIC_API_URL: undefined })).toThrow(/https/);
  });

  it('enables Apple sign-in only with the explicit flag', () => {
    expect(parseEnv({ EXPO_PUBLIC_APPLE_SIGN_IN: 'true' }).appleSignIn).toBe(true);
    expect(parseEnv({ EXPO_PUBLIC_APPLE_SIGN_IN: '1' }).appleSignIn).toBe(false);
  });

  it('rejects invalid values', () => {
    expect(() => parseEnv({ EXPO_PUBLIC_DATA_SOURCE: 'fake' })).toThrow(/EXPO_PUBLIC_DATA_SOURCE/);
    expect(() => parseEnv({ EXPO_PUBLIC_APP_ENV: 'prod' })).toThrow(/EXPO_PUBLIC_APP_ENV/);
    expect(() => parseEnv({ EXPO_PUBLIC_API_URL: 'not a url' })).toThrow(/API_URL/);
  });

  it('C-05: a release build never falls back silently to development + mock + localhost', () => {
    const release = { release: true };
    expect(() => parseEnv({}, release)).toThrow(/EXPO_PUBLIC_APP_ENV is required/);
    expect(parseEnv({ EXPO_PUBLIC_APP_ENV: 'test' }, release).appEnv).toBe('test');
    expect(parseEnv(prod, release).appEnv).toBe('production');
    expect(() => parseEnv({ EXPO_PUBLIC_APP_ENV: 'staging' }, release)).toThrow(/API_URL/);
  });

  it('C-05: production demands an explicit https API (not localhost) and the api data source', () => {
    expect(() => parseEnv({ ...prod, EXPO_PUBLIC_DATA_SOURCE: undefined })).toThrow(/api/);
    expect(() => parseEnv({ ...prod, EXPO_PUBLIC_API_URL: 'https://localhost:8000' })).toThrow(
      /localhost/,
    );
  });
});
