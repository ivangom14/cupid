import fs from 'node:fs';
import path from 'node:path';

const SRC = path.resolve(__dirname, '../..');
const MOCK_IMPORT = /from\s+['"](?:@\/|(?:\.\.?\/)+)?(?:src\/)?data\/mock(?:\/[^'"]*)?['"]/;

function walk(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    return entry.isDirectory() ? walk(full) : [full];
  });
}

describe('mock isolation', () => {
  it('only src/data, tests and test helpers import data/mock', () => {
    const offenders = walk(SRC)
      .filter((f) => /\.(ts|tsx)$/.test(f))
      .filter((f) => !f.startsWith(path.join(SRC, 'data') + path.sep))
      .filter((f) => !f.startsWith(path.join(SRC, 'test') + path.sep))
      .filter((f) => !/\.test\.(ts|tsx)$/.test(f))
      .filter((f) => MOCK_IMPORT.test(fs.readFileSync(f, 'utf8')))
      .map((f) => path.relative(SRC, f));
    expect(offenders).toEqual([]);
  });
});
