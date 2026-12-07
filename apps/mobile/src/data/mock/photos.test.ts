import { ALLOWED_PROMPT_QUESTIONS } from './catalog/types';
import { identities } from './fixtures';
import { DEMO_PHOTOS } from './photos.generated';

// eslint-disable-next-line @typescript-eslint/no-require-imports
const lib = require('../../../scripts/demo-photos-lib.js') as {
  loadManifest(): {
    rules: string[];
    identities: Record<
      string,
      {
        appearance: string;
        photos: {
          id: string;
          file: string;
          scene: string;
          alt: string;
          prompt: string;
          negativePrompt: string;
          status: string;
          provenance: Record<string, unknown>;
        }[];
      }
    >;
  };
  check(): { errors: string[] };
};

const manifest = lib.loadManifest();

describe('demo photos manifest', () => {
  it('plans 2-4 photos per identity with English prompts and Spanish alt text', () => {
    expect(ALLOWED_PROMPT_QUESTIONS.length).toBe(6);
    expect(Object.keys(manifest.identities).sort()).toEqual(identities.map((i) => i.id).sort());
    expect(manifest.rules.length).toBeGreaterThan(3);
    const ids = new Set<string>();
    for (const identity of identities) {
      const entry = manifest.identities[identity.id]!;
      expect(entry.appearance.length).toBeGreaterThan(40);
      expect(entry.photos.length).toBeGreaterThanOrEqual(2);
      expect(entry.photos.length).toBeLessThanOrEqual(4);
      entry.photos.forEach((photo, i) => {
        expect(ids.has(photo.id)).toBe(false);
        ids.add(photo.id);
        expect(photo.file).toBe(`${identity.id}/${i + 1}.jpg`);
        expect(photo.alt.length).toBeGreaterThan(8);
        expect(photo.alt.length).toBeLessThanOrEqual(80);
        expect(photo.alt).not.toMatch(/(the|with a|woman|man|standing)/i);
        expect(photo.scene).toBeTruthy();
        expect(photo.prompt).toContain(entry.appearance);
        expect(photo.negativePrompt.length).toBeGreaterThan(10);
        expect(['pending', 'generated']).toContain(photo.status);
        expect(photo.provenance).toEqual(
          expect.objectContaining({ tool: expect.anything(), model: expect.anything() }),
        );
      });
    }
  });

  it('feeds fixtures from DEMO_PHOTOS (empty until photos are added)', () => {
    for (const identity of identities) {
      expect(identity.photos).toEqual(DEMO_PHOTOS[identity.id] ?? []);
    }
  });

  it('keeps photos.generated.ts in sync with the manifest and files on disk', () => {
    expect(lib.check().errors).toEqual([]);
  });
});
