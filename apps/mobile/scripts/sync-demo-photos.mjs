#!/usr/bin/env node
// Sincroniza assets/demo-photos/manifest.json con src/data/mock/photos.generated.ts.
//   node scripts/sync-demo-photos.mjs           valida y regenera el archivo
//   node scripts/sync-demo-photos.mjs --check   solo comprueba (falla si no está sincronizado)
import fs from 'node:fs';
import { createRequire } from 'node:module';

const lib = createRequire(import.meta.url)('./demo-photos-lib.js');

const checkOnly = process.argv.includes('--check');
const { errors, generated } = lib.check({ generatedPath: checkOnly ? lib.GENERATED_PATH : null });

if (errors.length > 0) {
  console.error(errors.map((e) => `- ${e}`).join('\n'));
  process.exit(1);
}
if (checkOnly) {
  console.log('demo-photos: OK (archivo generado sincronizado)');
} else {
  fs.writeFileSync(lib.GENERATED_PATH, generated);
  const count = (generated.match(/source: require/g) ?? []).length;
  console.log(`demo-photos: photos.generated.ts actualizado (${count} fotos registradas)`);
}
