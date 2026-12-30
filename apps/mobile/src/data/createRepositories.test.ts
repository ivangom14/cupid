import type { ApiTransport } from './api';
import { createRepositories } from './createRepositories';

const transport: ApiTransport = {
  request: jest.fn(() => Promise.reject(new Error('unused'))),
  upload: jest.fn(),
  loadBlob: jest.fn(),
  absoluteUrl: (p) => p,
};

describe('createRepositories (Fase 14: sin demo)', () => {
  it('always builds the API repositories: there is no mock or demo source in the app', () => {
    const repos = createRepositories(transport);
    expect(repos.me.source).toBe('api');
    expect(repos.safety.source).toBe('api');
    expect(repos).not.toHaveProperty('testReset');
  });

  it('account repositories expose real empty lists for Cupido and recommendations', async () => {
    const repos = createRepositories(transport);
    expect(await repos.cupid.getPairs()).toEqual({ items: [], nextCursor: null });
    expect(await repos.recommendations.list()).toEqual([]);
  });
});
