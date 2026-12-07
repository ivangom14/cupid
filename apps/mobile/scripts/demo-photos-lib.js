'use strict';
/* global __dirname */
// Lógica compartida (CommonJS, sin dependencias) del registro de fotos de demo.
// La usan scripts/sync-demo-photos.mjs y su prueba en src/data.

const fs = require('node:fs');
const path = require('node:path');

const MOBILE_ROOT = path.resolve(__dirname, '..');
const PHOTOS_DIR = path.join(MOBILE_ROOT, 'assets', 'demo-photos');
const MANIFEST_PATH = path.join(PHOTOS_DIR, 'manifest.json');
const GENERATED_PATH = path.join(MOBILE_ROOT, 'src', 'data', 'mock', 'photos.generated.ts');

const ALLOWED_EXTENSIONS = ['.jpg', '.jpeg', '.webp'];
const MAX_BYTES = 300 * 1024;
/** Ficheros de la carpeta que no son fotos. */
const IGNORED_FILES = ['manifest.json', 'README.md'];

function loadManifest(manifestPath = MANIFEST_PATH) {
  return JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
}

/** Fotos del manifiesto en orden estable: [{ identityId, photo }]. */
function manifestPhotos(manifest) {
  const out = [];
  for (const [identityId, entry] of Object.entries(manifest.identities)) {
    for (const photo of entry.photos) out.push({ identityId, photo });
  }
  return out;
}

/** Rutas relativas (con «/») de todos los ficheros bajo `dir`. */
function listFiles(dir = PHOTOS_DIR, base = dir) {
  const out = [];
  if (!fs.existsSync(dir)) return out;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...listFiles(full, base));
    else out.push(path.relative(base, full).split(path.sep).join('/'));
  }
  return out.sort();
}

const quote = (text) => `'${text.replace(/\\/g, '\\\\').replace(/'/g, "\\'")}'`;

/** Valida un fichero existente: extensión y tamaño. Devuelve una lista de errores. */
function validateFile(file, photosDir = PHOTOS_DIR) {
  const errors = [];
  const ext = path.extname(file).toLowerCase();
  if (!ALLOWED_EXTENSIONS.includes(ext)) {
    errors.push(`${file}: extensión no permitida (${ALLOWED_EXTENSIONS.join(', ')})`);
  }
  const size = fs.statSync(path.join(photosDir, file)).size;
  if (size > MAX_BYTES) {
    errors.push(`${file}: ${Math.ceil(size / 1024)} KB supera el máximo de ${MAX_BYTES / 1024} KB`);
  }
  return errors;
}

/** Contenido de photos.generated.ts para los archivos que existen. */
function buildGenerated(manifest, photosDir = PHOTOS_DIR) {
  const byIdentity = {};
  for (const { identityId, photo } of manifestPhotos(manifest)) {
    if (!fs.existsSync(path.join(photosDir, photo.file))) continue;
    (byIdentity[identityId] ??= []).push(photo);
  }
  const header = [
    '// Archivo generado por scripts/sync-demo-photos.mjs a partir de',
    '// assets/demo-photos/manifest.json. No editar a mano: ejecutar `npm run demo-photos:sync`.',
  ];
  const ids = Object.keys(byIdentity);
  if (ids.length === 0) {
    return [
      ...header,
      "import type { ProfilePhoto } from '@/domain';",
      '',
      'export const DEMO_PHOTOS: Record<string, ProfilePhoto[]> = {};',
      '',
    ].join('\n');
  }
  const lines = [
    ...header,
    '/* eslint-disable @typescript-eslint/no-require-imports */',
    "import type { ProfilePhoto } from '@/domain';",
    '',
    'export const DEMO_PHOTOS: Record<string, ProfilePhoto[]> = {',
  ];
  for (const identityId of ids) {
    lines.push(`  ${identityId}: [`);
    for (const photo of byIdentity[identityId]) {
      lines.push(
        '    {',
        `      id: ${quote(photo.id)},`,
        `      source: require(${quote(`../../../assets/demo-photos/${photo.file}`)}),`,
        `      alt: ${quote(photo.alt)},`,
        '    },',
      );
    }
    lines.push('  ],');
  }
  lines.push('};', '');
  return lines.join('\n');
}

/**
 * Comprueba el estado del registro. Devuelve `{ errors, generated }` donde `generated` es el
 * contenido esperado de photos.generated.ts. Errores: ficheros no permitidos o demasiado grandes,
 * fotos en disco sin registrar en el manifiesto y (si `generatedPath`) archivo desincronizado.
 */
function check({
  manifest = loadManifest(),
  photosDir = PHOTOS_DIR,
  generatedPath = GENERATED_PATH,
} = {}) {
  const errors = [];
  const registered = new Set(manifestPhotos(manifest).map(({ photo }) => photo.file));
  for (const file of listFiles(photosDir)) {
    if (IGNORED_FILES.includes(file)) continue;
    if (!registered.has(file)) {
      errors.push(`${file}: foto en disco no registrada en manifest.json`);
      continue;
    }
    errors.push(...validateFile(file, photosDir));
  }
  const generated = buildGenerated(manifest, photosDir);
  if (generatedPath) {
    const current = fs.existsSync(generatedPath) ? fs.readFileSync(generatedPath, 'utf8') : null;
    if (current !== generated) {
      errors.push(
        'src/data/mock/photos.generated.ts no está sincronizado: ejecuta `npm run demo-photos:sync`',
      );
    }
  }
  return { errors, generated };
}

module.exports = {
  ALLOWED_EXTENSIONS,
  MAX_BYTES,
  MANIFEST_PATH,
  GENERATED_PATH,
  PHOTOS_DIR,
  loadManifest,
  manifestPhotos,
  listFiles,
  validateFile,
  buildGenerated,
  check,
};
