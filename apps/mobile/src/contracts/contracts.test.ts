import { execFileSync, spawnSync } from 'node:child_process';
import { copyFileSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const SCRIPT = path.resolve(__dirname, '../../scripts/generate-contracts.mjs');
const ROOT = path.resolve(__dirname, '../..');

function runModule(code: string) {
  return spawnSync(process.execPath, ['--input-type=module', '-e', code], {
    cwd: ROOT,
    encoding: 'utf8',
  });
}

describe('generated contracts', () => {
  it('are up to date with contracts/*.json (`contracts:check`)', () => {
    const out = execFileSync(process.execPath, [SCRIPT, '--check'], {
      cwd: ROOT,
      encoding: 'utf8',
    });
    expect(out).toMatch(/al día/);
  });

  it('fails with a clear message on unsupported schema keywords', () => {
    const result = runModule(`
      import { generateApi } from ${JSON.stringify(SCRIPT)};
      generateApi({ components: { schemas: { Bad: { type: 'object', oneOf: [] } } } });
    `);
    expect(result.status).not.toBe(0);
    expect(result.stderr).toMatch(/components\.schemas\.Bad: unsupported schema keyword "oneOf"/);
  });

  it('fails on unsupported types and $ref targets', () => {
    const type = runModule(`
      import { generateApi } from ${JSON.stringify(SCRIPT)};
      generateApi({ components: { schemas: { Bad: { type: 'tuple' } } } });
    `);
    expect(type.stderr).toMatch(/unsupported type "tuple"/);
    const ref = runModule(`
      import { generateApi } from ${JSON.stringify(SCRIPT)};
      generateApi({ components: { schemas: { Bad: { $ref: '#/definitions/X' } } } });
    `);
    expect(ref.stderr).toMatch(/unsupported \$ref/);
  });

  it('renders refs, nullable unions, enums, arrays and optional properties', () => {
    const result = runModule(`
      import { generateApi } from ${JSON.stringify(SCRIPT)};
      const out = generateApi({ components: { schemas: {
        Color: { type: 'string', enum: ['red', 'blue'] },
        Box: { type: 'object', required: ['id', 'color'], properties: {
          id: { type: 'string', format: 'uuid' },
          at: { type: 'string', format: 'date-time' },
          color: { $ref: '#/components/schemas/Color' },
          tags: { type: 'array', items: { type: 'string' } },
          note: { anyOf: [{ type: 'string' }, { type: 'null' }] },
          extra: { type: 'object', additionalProperties: { type: 'integer' } },
        } },
      } } });
      process.stdout.write(out);
    `);
    expect(result.status).toBe(0);
    expect(result.stdout).toContain("export type Color = 'red' | 'blue';");
    expect(result.stdout).toContain('  id: string;');
    expect(result.stdout).toContain('  at?: string;');
    expect(result.stdout).toContain('  color: Color;');
    expect(result.stdout).toContain('  tags?: string[];');
    expect(result.stdout).toContain('  note?: string | null;');
    expect(result.stdout).toContain('  extra?: {\n    [key: string]: number;\n  };');
  });

  it('rejects allOf, unknown string formats and undeclared required properties', () => {
    const cases: [string, RegExp][] = [
      ["{ type: 'string', allOf: [{ type: 'string' }] }", /unsupported schema keyword "allOf"/],
      ["{ allOf: [{ type: 'string' }] }", /missing or unsupported "type"/],
      ["{ type: 'string', format: 'binary' }", /unsupported string format "binary"/],
      ["{ type: 'object', required: ['x'], properties: {} }", /required property "x"/],
    ];
    for (const [schema, message] of cases) {
      const result = runModule(`
        import { generateApi } from ${JSON.stringify(SCRIPT)};
        generateApi({ components: { schemas: { Bad: ${schema} } } });
      `);
      expect(result.status).not.toBe(0);
      expect(result.stderr).toMatch(message);
    }
  });

  it('is deterministic: the same input always yields the same output', () => {
    const result = runModule(`
      import { readFileSync } from 'node:fs';
      import { generateApi, generateCatalog } from ${JSON.stringify(SCRIPT)};
      const api = JSON.parse(readFileSync('../../contracts/openapi.json', 'utf8'));
      const cat = JSON.parse(readFileSync('../../contracts/profile-catalog.json', 'utf8'));
      const same = generateApi(api) === generateApi(structuredClone(api)) &&
        generateCatalog(cat) === generateCatalog(structuredClone(cat));
      process.stdout.write(String(same));
    `);
    expect(result.stdout).toBe('true');
  });

  it('`--check` exits with 1 when a generated file is stale or missing (what CI relies on)', () => {
    // Copia aislada: scripts/ y src/contracts/ dentro de un árbol temporal con sus contracts/*.json.
    const tmp = mkdtempSync(path.join(os.tmpdir(), 'cupii-contracts-'));
    try {
      const app = path.join(tmp, 'apps', 'mobile');
      mkdirSync(path.join(app, 'scripts'), { recursive: true });
      mkdirSync(path.join(app, 'src', 'contracts'), { recursive: true });
      mkdirSync(path.join(tmp, 'contracts'));
      const script = path.join(app, 'scripts', 'generate-contracts.mjs');
      copyFileSync(SCRIPT, script);
      for (const file of ['openapi.json', 'profile-catalog.json']) {
        copyFileSync(path.join(ROOT, '../../contracts', file), path.join(tmp, 'contracts', file));
      }
      const check = () => spawnSync(process.execPath, [script, '--check'], { encoding: 'utf8' });

      expect(check().status).toBe(1); // sin generar
      execFileSync(process.execPath, [script]);
      expect(check().status).toBe(0);
      writeFileSync(path.join(app, 'src', 'contracts', 'api.generated.ts'), '// editado a mano\n');
      const stale = check();
      expect(stale.status).toBe(1);
      expect(stale.stderr).toMatch(/Contratos desactualizados: .*api\.generated\.ts/);
    } finally {
      rmSync(tmp, { recursive: true, force: true });
    }
  });
});
