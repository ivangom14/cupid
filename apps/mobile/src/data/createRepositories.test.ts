import type { ApiTransport } from './api';
import { createRepositories } from './createRepositories';

const transport: ApiTransport = {
  request: jest.fn(() => Promise.reject(new Error('unused'))),
  upload: jest.fn(),
  loadBlob: jest.fn(),
  absoluteUrl: (p) => p,
};

describe('createRepositories', () => {
  it('returns mock repositories for the demo scope', () => {
    const repos = createRepositories({ dataSource: 'api' }, { scope: { kind: 'demo' } });
    expect(repos.me.source).toBe('mock');
    expect(repos.cupid.getPairs).toBeDefined();
  });

  it('keeps the mock when there is no scope and the env says mock (legacy callers)', () => {
    expect(createRepositories({ dataSource: 'mock' }).me.source).toBe('mock');
  });

  it('an account scope NEVER uses the mock, even with dataSource=mock', () => {
    const repos = createRepositories(
      { dataSource: 'mock' },
      { scope: { kind: 'account', accountId: 'a' }, transport },
    );
    expect(repos.me.source).toBe('api');
  });

  it('an account scope without transport fails instead of falling back to the mock', () => {
    expect(() =>
      createRepositories({ dataSource: 'mock' }, { scope: { kind: 'account', accountId: 'a' } }),
    ).toThrow(/transport/);
  });

  it('without scope and with the api env there is nothing to create', () => {
    expect(() => createRepositories({ dataSource: 'api' })).toThrow(/scope/);
  });

  it('account repositories expose real empty lists for Cupido and recommendations', async () => {
    const repos = createRepositories(
      { dataSource: 'api' },
      { scope: { kind: 'account', accountId: 'a' }, transport },
    );
    expect(await repos.cupid.getPairs()).toEqual({ items: [], nextCursor: null });
    expect(await repos.recommendations.list()).toEqual([]);
  });
});
