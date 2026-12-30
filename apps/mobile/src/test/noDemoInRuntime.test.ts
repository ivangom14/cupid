/**
 * Fase 14: la app no tiene modo demo. Recorre el código que se empaqueta (todo `src/` salvo las
 * pruebas y su material) y comprueba que:
 * - ningún módulo importa `data/mock` (fixtures y dobles de prueba);
 * - no quedan entradas a la demo ni textos de datos ficticios en la interfaz;
 * - no se lee `EXPO_PUBLIC_DATA_SOURCE` para elegir datos simulados.
 * Complementa la regla `no-restricted-imports` de ESLint.
 */
import fs from 'node:fs';
import path from 'node:path';

const ROOT = path.resolve(__dirname, '..');

function runtimeFiles(dir: string): string[] {
  const out: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    const rel = path.relative(ROOT, full).split(path.sep).join('/');
    if (entry.isDirectory()) {
      if (rel === 'test' || rel === 'data/mock') continue;
      out.push(...runtimeFiles(full));
    } else if (
      /\.(ts|tsx)$/.test(entry.name) &&
      !/\.test\.tsx?$/.test(entry.name) &&
      !/^testSupport\.tsx?$/.test(entry.name) &&
      !/^testKit\.tsx?$/.test(entry.name)
    ) {
      out.push(full);
    }
  }
  return out;
}

const files = runtimeFiles(ROOT);
const read = (f: string) => fs.readFileSync(f, 'utf8');
const rel = (f: string) => path.relative(ROOT, f);
/** Texto sin comentarios (los comentarios pueden explicar la retirada de la demo). */
const code = (f: string) =>
  read(f)
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/(^|[^:])\/\/.*$/gm, '$1');

describe('sin demo en el código de la app (Fase 14)', () => {
  it('scans a meaningful amount of runtime code', () => {
    expect(files.length).toBeGreaterThan(100);
  });

  it('no runtime module imports data/mock (fixtures are test-only)', () => {
    const offenders = files.filter((f) =>
      /from ['"](@\/data\/mock|(\.\.?\/)+(data\/)?mock)(\/[^'"]*)?['"]/.test(code(f)),
    );
    expect(offenders.map(rel)).toEqual([]);
  });

  it('no demo entry points or fictitious-data texts in the UI', () => {
    const banned = [
      /enterDemo|leaveDemo|demoAvailable|resetDemo/,
      /Probar la demo|Salir de la demo|Reiniciar demo|modo demo/i,
      /Perfil de prueba|datos de prueba|fotos de prueba/i,
      /kind: ['"]demo['"]/,
    ];
    const offenders = files.flatMap((f) => {
      const text = code(f);
      return banned.filter((re) => re.test(text)).map((re) => `${rel(f)} ${re}`);
    });
    expect(offenders).toEqual([]);
  });

  it('the data source is not selectable: EXPO_PUBLIC_DATA_SOURCE is only rejected', () => {
    const readers = files.filter((f) => /EXPO_PUBLIC_DATA_SOURCE/.test(code(f)));
    expect(readers.map(rel)).toEqual(['config/env.ts']);
    expect(code(path.join(ROOT, 'config/env.ts'))).toMatch(/retired in phase 14/);
  });
});
