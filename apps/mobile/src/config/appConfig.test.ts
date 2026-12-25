// Fase 13: C-05 (guarda al compilar) y C-06 (texto de permisos de fotos).
import { parseEnv } from './env';

const load = (env: Record<string, string>) => {
  const previous = { ...process.env };
  delete process.env.EXPO_PUBLIC_APP_ENV;
  delete process.env.EXPO_PUBLIC_API_URL;
  delete process.env.EXPO_PUBLIC_DATA_SOURCE;
  delete process.env.EAS_BUILD_PROFILE;
  Object.assign(process.env, env);
  try {
    let config: unknown;
    jest.isolateModules(() => {
      config = jest.requireActual('../../app.config').default;
    });
    return config as { plugins: unknown[] };
  } finally {
    process.env = previous;
  }
};

describe('app.config', () => {
  it('rejects a misconfigured release and accepts development', () => {
    expect(() => load({ EAS_BUILD_PROFILE: 'production' })).toThrow(/APP_ENV/);
    expect(() => load({ EXPO_PUBLIC_APP_ENV: 'production' })).toThrow(/API_URL/);
    expect(() => load({})).not.toThrow();
    expect(() =>
      load({
        EXPO_PUBLIC_APP_ENV: 'production',
        EXPO_PUBLIC_DATA_SOURCE: 'api',
        EXPO_PUBLIC_API_URL: 'https://api.example.test',
      }),
    ).not.toThrow();
  });

  it('agrees with parseEnv about what a valid release is', () => {
    const base = { EXPO_PUBLIC_DATA_SOURCE: 'api', EXPO_PUBLIC_APP_ENV: 'production' };
    for (const url of [
      'https://api.example.test',
      'http://api.example.test',
      'https://localhost',
      '',
    ]) {
      const env = { ...base, EXPO_PUBLIC_API_URL: url };
      const throws = (run: () => unknown) => {
        try {
          run();
          return false;
        } catch {
          return true;
        }
      };
      expect([url, throws(() => load(env))]).toEqual([
        url,
        throws(() => parseEnv(env, { release: true })),
      ]);
    }
  });

  it('says honestly that account photos are uploaded to the server', () => {
    const text = JSON.stringify(load({}).plugins);
    expect(text).toContain('se suben a nuestros servidores');
    expect(text).not.toContain('en este dispositivo');
  });
});
