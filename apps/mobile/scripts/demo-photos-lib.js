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

/** Dimensiones {width, height} de un WebP (VP8, VP8L, VP8X) o JPEG (SOF); null si no se reconoce. */
function readImageSize(buf) {
  // WebP: «RIFF» size «WEBP» + chunk
  if (
    buf.length >= 30 &&
    buf.toString('ascii', 0, 4) === 'RIFF' &&
    buf.toString('ascii', 8, 12) === 'WEBP'
  ) {
    const kind = buf.toString('ascii', 12, 16);
    if (kind === 'VP8 ') {
      if (buf[23] !== 0x9d || buf[24] !== 0x01 || buf[25] !== 0x2a) return null;
      return { width: buf.readUInt16LE(26) & 0x3fff, height: buf.readUInt16LE(28) & 0x3fff };
    }
    if (kind === 'VP8L') {
      if (buf[20] !== 0x2f) return null;
      const bits = buf.readUInt32LE(21);
      return { width: (bits & 0x3fff) + 1, height: ((bits >>> 14) & 0x3fff) + 1 };
    }
    if (kind === 'VP8X') {
      return { width: buf.readUIntLE(24, 3) + 1, height: buf.readUIntLE(27, 3) + 1 };
    }
    return null;
  }
  // JPEG: busca un marcador SOF0-SOF15 (excepto DHT, JPG y DAC)
  if (buf.length > 4 && buf[0] === 0xff && buf[1] === 0xd8) {
    let i = 2;
    while (i + 9 < buf.length) {
      if (buf[i] !== 0xff) {
        i += 1;
        continue;
      }
      const marker = buf[i + 1];
      if (marker === 0xff) {
        i += 1;
        continue;
      }
      if (marker === 0xd8 || marker === 0x01 || (marker >= 0xd0 && marker <= 0xd7)) {
        i += 2;
        continue;
      }
      if (marker >= 0xc0 && marker <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(marker)) {
        return { height: buf.readUInt16BE(i + 5), width: buf.readUInt16BE(i + 7) };
      }
      i += 2 + buf.readUInt16BE(i + 2);
    }
  }
  return null;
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

/** Reglas del manifiesto (independientes del contenido de los ficheros). Devuelve errores. */
function validateManifest(manifest, photosDir = PHOTOS_DIR) {
  const errors = [];
  const ids = new Set();
  const files = new Set();
  for (const [identityId, entry] of Object.entries(manifest.identities)) {
    entry.photos.forEach((photo, index) => {
      const where = `${identityId}/${photo.id}`;
      if (ids.has(photo.id)) errors.push(`${where}: id duplicado`);
      ids.add(photo.id);
      if (files.has(photo.file)) errors.push(`${where}: fichero duplicado (${photo.file})`);
      files.add(photo.file);
      for (const value of [photo.file, photo.originalFile]) {
        if (typeof value === 'string' && /^[a-z][a-z0-9+.-]*:\/\/|^\/\//i.test(value)) {
          errors.push(`${where}: no se admiten URL remotas (${value})`);
        }
      }
      if (photo.status !== 'generated') return;
      const n = String(index + 1).padStart(2, '0');
      const expected = new RegExp(`^${identityId}/${n}\\.(webp|jpe?g)$`);
      if (!expected.test(photo.file)) {
        errors.push(
          `${where}: el fichero debe ser ${identityId}/${n}.<ext> (numeración consecutiva desde 01)`,
        );
      }
      if (photo.id !== `${identityId}-${index + 1}`) {
        errors.push(`${where}: el id debe ser ${identityId}-${index + 1}`);
      }
      const { focus } = photo;
      if (!focus || ![focus.x, focus.y].every((v) => typeof v === 'number' && v >= 0 && v <= 1)) {
        errors.push(`${where}: focus {x, y} obligatorio y dentro de [0, 1]`);
      }
      if (photo.faceSize !== undefined && !(photo.faceSize > 0 && photo.faceSize <= 1)) {
        errors.push(`${where}: faceSize fuera de (0, 1]`);
      }
      const full = path.join(photosDir, photo.file);
      if (!fs.existsSync(full)) {
        errors.push(`${where}: el fichero ${photo.file} no existe`);
        return;
      }
      const size = readImageSize(fs.readFileSync(full));
      if (!size) {
        errors.push(`${where}: no se pudo leer la cabecera de ${photo.file}`);
      } else if (size.width !== photo.width || size.height !== photo.height) {
        errors.push(
          `${where}: dimensiones del manifiesto (${photo.width}x${photo.height}) distintas del fichero (${size.width}x${size.height})`,
        );
      }
    });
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
        ...(photo.width !== undefined ? [`      width: ${photo.width},`] : []),
        ...(photo.height !== undefined ? [`      height: ${photo.height},`] : []),
        ...(photo.focus ? [`      focus: { x: ${photo.focus.x}, y: ${photo.focus.y} },`] : []),
        ...(photo.faceSize !== undefined ? [`      faceSize: ${photo.faceSize},`] : []),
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
  errors.push(...validateManifest(manifest, photosDir));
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
  validateManifest,
  readImageSize,
  buildGenerated,
  check,
};
