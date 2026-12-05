import { createRepositories } from './createRepositories';

describe('createRepositories', () => {
  it('returns mock repositories', () => {
    expect(createRepositories({ dataSource: 'mock' }).cupid.getPairs).toBeDefined();
  });

  it('throws a clear error for api in phase 1', () => {
    expect(() => createRepositories({ dataSource: 'api' })).toThrow(/not implemented in phase 1/);
  });
});
