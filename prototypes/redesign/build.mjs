// Genera dist/ autocontenido (copia las fotos de demo usadas) para abrirlo sin este repositorio.
import { cp, mkdir, rm } from 'node:fs/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url));
const out = resolve(here, 'dist');
await rm(out, { recursive: true, force: true });
await mkdir(out, { recursive: true });
for (const f of ['index.html', 'PROPUESTA.md', 'src', 'assets']) await cp(resolve(here, f), resolve(out, f), { recursive: true });
await cp(resolve(here, '../../apps/mobile/assets/demo-photos'), resolve(out, 'photos'), {
  recursive: true,
  filter: (s) => !s.endsWith('.json') && !s.endsWith('.md'),
});
console.log('dist/ listo: sirve la carpeta con cualquier servidor estático (las rutas son relativas).');
