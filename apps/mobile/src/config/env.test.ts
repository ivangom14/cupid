import { parseEnv } from './env';

describe('parseEnv', () => {
  it('applies defaults', () => {
    expect(parseEnv({})).toEqual({
      dataSource: 'mock',
      apiUrl: 'http://localhost:8000',
      appEnv: 'development',
    });
  });

  it('throws on production + mock', () => {
    expect(() => parseEnv({ EXPO_PUBLIC_APP_ENV: 'production' })).toThrow(/production/);
    expect(() =>
      parseEnv({ EXPO_PUBLIC_APP_ENV: 'production', EXPO_PUBLIC_DATA_SOURCE: 'mock' }),
    ).toThrow();
  });

  it('allows production + api', () => {
    expect(
      parseEnv({ EXPO_PUBLIC_APP_ENV: 'production', EXPO_PUBLIC_DATA_SOURCE: 'api' }).appEnv,
    ).toBe('production');
  });

  it('rejects invalid values', () => {
    expect(() => parseEnv({ EXPO_PUBLIC_DATA_SOURCE: 'fake' })).toThrow(/EXPO_PUBLIC_DATA_SOURCE/);
    expect(() => parseEnv({ EXPO_PUBLIC_APP_ENV: 'prod' })).toThrow(/EXPO_PUBLIC_APP_ENV/);
    expect(() => parseEnv({ EXPO_PUBLIC_API_URL: 'not a url' })).toThrow(/API_URL/);
  });
});
