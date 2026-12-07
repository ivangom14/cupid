import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

import { ALLOWED_PROMPT_QUESTIONS } from './catalog/types';
import { identities, pairs } from './fixtures';
import { DEMO_PHOTOS } from './photos.generated';

interface ManifestPhoto {
  id: string;
  file: string;
  width?: number;
  height?: number;
  focus?: { x: number; y: number };
  faceSize?: number;
  scene: string;
  alt: string;
  prompt?: string;
  negativePrompt?: string;
  status: string;
  originalFile?: string;
  provenance: Record<string, unknown>;
}
interface Manifest {
  rules: string[];
  identities: Record<string, { appearance: string; photos: ManifestPhoto[] }>;
}

// eslint-disable-next-line @typescript-eslint/no-require-imports
const lib = require('../../../scripts/demo-photos-lib.js') as {
  PHOTOS_DIR: string;
  MAX_BYTES: number;
  loadManifest(): Manifest;
  check(): { errors: string[] };
  validateManifest(manifest: Manifest, photosDir?: string): string[];
  readImageSize(buf: Buffer): { width: number; height: number } | null;
};

const manifest = lib.loadManifest();

/** Recuento esperado de fotos reales por identidad. */
const EXPECTED_COUNTS: Record<string, number> = {
  alvaro: 3,
  diego: 3,
  hugo: 3,
  irene: 2,
  javier: 2,
  lucia: 3,
  marcos: 2,
  nuria: 3,
  rocio: 3,
  sara: 2,
};
const withPhotos = Object.keys(EXPECTED_COUNTS);

describe('demo photos manifest', () => {
  it('registers every identity with Spanish alt text and the rules', () => {
    expect(ALLOWED_PROMPT_QUESTIONS.length).toBe(6);
    expect(Object.keys(manifest.identities).sort()).toEqual(identities.map((i) => i.id).sort());
    expect(manifest.rules.length).toBeGreaterThan(3);
    const ids = new Set<string>();
    for (const identity of identities) {
      const entry = manifest.identities[identity.id]!;
      expect(entry.appearance.length).toBeGreaterThan(40);
      expect(entry.photos.length).toBeGreaterThanOrEqual(2);
      expect(entry.photos.length).toBeLessThanOrEqual(4);
      for (const photo of entry.photos) {
        expect(ids.has(photo.id)).toBe(false);
        ids.add(photo.id);
        expect(photo.alt.length).toBeGreaterThan(8);
        expect(photo.alt.length).toBeLessThanOrEqual(80);
        expect(photo.alt).not.toMatch(/\b(the|with a|woman|man|standing)\b/i);
        expect(photo.scene).toBeTruthy();
        expect(['pending', 'generated']).toContain(photo.status);
        expect(photo.provenance).toEqual(
          expect.objectContaining({ tool: expect.anything(), model: expect.anything() }),
        );
      }
    }
  });

  it('keeps the planned prompts of the identities still pending', () => {
    const pending = identities.filter((i) => !withPhotos.includes(i.id));
    expect(pending).toHaveLength(17);
    for (const identity of pending) {
      const entry = manifest.identities[identity.id]!;
      entry.photos.forEach((photo, i) => {
        expect(photo.status).toBe('pending');
        expect(photo.file).toBe(`${identity.id}/${i + 1}.jpg`);
        expect(photo.prompt).toContain(entry.appearance);
        expect(photo.negativePrompt!.length).toBeGreaterThan(10);
      });
    }
  });

  it('documents the external AI provenance of the real photos', () => {
    for (const id of withPhotos) {
      for (const photo of manifest.identities[id]!.photos) {
        expect(photo.status).toBe('generated');
        expect(photo.provenance).toEqual(
          expect.objectContaining({
            tool: expect.stringContaining('IA externa'),
            modelLicense: expect.stringContaining('Pendiente'),
            generatedAt: '2026-12',
            seed: null,
          }),
        );
        expect(photo.originalFile).toMatch(/\.webp$/);
      }
    }
  });

  it('keeps photos.generated.ts in sync with the manifest and files on disk', () => {
    expect(lib.check().errors).toEqual([]);
  });
});

describe('real demo photos', () => {
  const all = Object.entries(DEMO_PHOTOS).flatMap(([id, photos]) =>
    photos.map((photo, index) => ({ id, photo, index })),
  );

  it('has 26 photos for exactly the 10 identities with exact counts', () => {
    expect(all).toHaveLength(26);
    expect(Object.keys(DEMO_PHOTOS).sort()).toEqual([...withPhotos].sort());
    for (const [id, count] of Object.entries(EXPECTED_COUNTS)) {
      expect(DEMO_PHOTOS[id]).toHaveLength(count);
    }
  });

  it('puts <id>-1 / 01.webp first and keeps consecutive numbering', () => {
    for (const id of withPhotos) {
      const entry = manifest.identities[id]!.photos;
      expect(DEMO_PHOTOS[id]!.map((p) => p.id)).toEqual(entry.map((_, i) => `${id}-${i + 1}`));
      entry.forEach((photo, i) => {
        expect(photo.file).toBe(`${id}/${String(i + 1).padStart(2, '0')}.webp`);
      });
      expect(entry[0]!.file).toBe(`${id}/01.webp`);
      expect(DEMO_PHOTOS[id]![0]!.id).toBe(`${id}-1`);
    }
  });

  it('has no duplicated ids, files or content and each photo belongs to its identity', () => {
    const ids = all.map((a) => a.photo.id);
    expect(new Set(ids).size).toBe(26);
    const files = withPhotos.flatMap((id) => manifest.identities[id]!.photos.map((p) => p.file));
    expect(new Set(files).size).toBe(26);
    for (const file of files) {
      expect(fs.existsSync(path.join(lib.PHOTOS_DIR, file))).toBe(true);
      expect(fs.statSync(path.join(lib.PHOTOS_DIR, file)).size).toBeLessThanOrEqual(lib.MAX_BYTES);
    }
    const hashes = files.map((file) =>
      crypto
        .createHash('sha256')
        .update(fs.readFileSync(path.join(lib.PHOTOS_DIR, file)))
        .digest('hex'),
    );
    expect(new Set(hashes).size).toBe(26);
    for (const id of withPhotos) {
      for (const photo of manifest.identities[id]!.photos) {
        expect(photo.file.startsWith(`${id}/`)).toBe(true);
        expect(photo.id.startsWith(`${id}-`)).toBe(true);
      }
    }
  });

  it('has real dimensions, focus and face size, with portrait and landscape shots', () => {
    let vertical = 0;
    let horizontal = 0;
    for (const { photo, index } of all) {
      expect(photo.width).toBeGreaterThan(0);
      expect(photo.height).toBeGreaterThan(0);
      expect(Math.max(photo.width!, photo.height!)).toBeLessThanOrEqual(1280);
      expect(photo.focus!.x).toBeGreaterThanOrEqual(0);
      expect(photo.focus!.x).toBeLessThanOrEqual(1);
      expect(photo.focus!.y).toBeGreaterThanOrEqual(0);
      expect(photo.focus!.y).toBeLessThanOrEqual(1);
      expect(photo.faceSize).toBeGreaterThan(0);
      expect(photo.faceSize).toBeLessThanOrEqual(1);
      if (index === 0) {
        expect([photo.width, photo.height]).toEqual([960, 1280]);
      }
      if (photo.height! > photo.width!) vertical += 1;
      else horizontal += 1;
    }
    expect(vertical).toBeGreaterThan(0);
    expect(horizontal).toBeGreaterThan(0);
    // Marcos y Sara tienen su segunda foto en horizontal 4:3.
    for (const id of ['marcos', 'sara']) {
      expect([DEMO_PHOTOS[id]![1]!.width, DEMO_PHOTOS[id]![1]!.height]).toEqual([1280, 960]);
    }
  });

  it('only uses local require sources, never remote URIs', () => {
    for (const { photo } of all) {
      // `require` de un recurso local: número en Metro; en Jest, un objeto de la transformación.
      expect(typeof photo.source).not.toBe('string');
      expect(JSON.stringify(photo.source)).not.toMatch(/https?:/);
    }
    for (const identity of identities) {
      for (const photo of identity.photos) {
        expect(photo.source).not.toEqual(expect.objectContaining({ uri: expect.anything() }));
      }
    }
  });

  it('feeds fixtures from DEMO_PHOTOS and keeps the illustrated fallback everywhere', () => {
    for (const identity of identities) {
      expect(identity.photos).toEqual(DEMO_PHOTOS[identity.id] ?? []);
      expect(identity.portraits.length).toBeGreaterThanOrEqual(2);
      if (!withPhotos.includes(identity.id)) expect(identity.photos).toEqual([]);
    }
  });

  it('exposes photos in the public pair profiles', () => {
    const first = pairs[0]!;
    expect(first.first.photos.length).toBeGreaterThan(0);
    expect(first.second.photos.length).toBeGreaterThan(0);
  });
});

describe('demo photos script', () => {
  it('reads WebP and JPEG headers in pure JS', () => {
    const file = path.join(lib.PHOTOS_DIR, 'marcos', '02.webp');
    expect(lib.readImageSize(fs.readFileSync(file))).toEqual({ width: 1280, height: 960 });
    // VP8L mínimo (3x2) y VP8X (10x20): cabeceras construidas a mano.
    const vp8l = Buffer.alloc(30);
    vp8l.write('RIFF', 0, 'ascii');
    vp8l.write('WEBP', 8, 'ascii');
    vp8l.write('VP8L', 12, 'ascii');
    vp8l[20] = 0x2f;
    vp8l.writeUInt32LE((3 - 1) | ((2 - 1) << 14), 21);
    expect(lib.readImageSize(vp8l)).toEqual({ width: 3, height: 2 });
    const vp8x = Buffer.alloc(30);
    vp8x.write('RIFF', 0, 'ascii');
    vp8x.write('WEBP', 8, 'ascii');
    vp8x.write('VP8X', 12, 'ascii');
    vp8x.writeUIntLE(10 - 1, 24, 3);
    vp8x.writeUIntLE(20 - 1, 27, 3);
    expect(lib.readImageSize(vp8x)).toEqual({ width: 10, height: 20 });
    const jpeg = Buffer.from([
      0xff, 0xd8, 0xff, 0xe0, 0x00, 0x04, 0x00, 0x00, 0xff, 0xc0, 0x00, 0x0b, 0x08, 0x00, 0x20,
      0x00, 0x30, 0x01, 0x01, 0x11, 0x00,
    ]);
    expect(lib.readImageSize(jpeg)).toEqual({ width: 48, height: 32 });
    expect(lib.readImageSize(Buffer.from('no es una imagen'))).toBeNull();
  });

  it('accepts the real manifest and rejects wrong dimensions, focus, ids and URLs', () => {
    expect(lib.validateManifest(manifest)).toEqual([]);
    const bad = JSON.parse(JSON.stringify(manifest)) as Manifest;
    const photos = bad.identities.irene!.photos;
    photos[0]!.width = 961;
    photos[1]!.focus = { x: 1.2, y: 0.5 };
    bad.identities.sara!.photos[0]!.originalFile = 'https://example.com/sara.webp';
    bad.identities.sara!.photos[1]!.file = 'sara/03.webp';
    bad.identities.marcos!.photos[1]!.id = bad.identities.marcos!.photos[0]!.id;
    const errors = lib.validateManifest(bad, lib.PHOTOS_DIR).join('\n');
    expect(errors).toMatch(/irene-1.*dimensiones/);
    expect(errors).toMatch(/irene-2.*focus/);
    expect(errors).toMatch(/URL remotas/);
    expect(errors).toMatch(/numeración consecutiva/);
    expect(errors).toMatch(/id duplicado/);
  });

  it('flags missing files when the photos folder is empty', () => {
    const empty = fs.mkdtempSync(path.join(os.tmpdir(), 'demo-photos-'));
    try {
      expect(lib.validateManifest(manifest, empty).join('\n')).toMatch(/no existe/);
    } finally {
      fs.rmSync(empty, { recursive: true });
    }
  });
});
