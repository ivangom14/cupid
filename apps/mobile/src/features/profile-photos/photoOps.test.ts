import type { MyPhoto } from '@/domain';

import { addPhoto, canAdd, move, moveToPrimary, removeAt, replaceAt } from './photoOps';

const photo = (id: string, ref: MyPhoto['ref'] = { kind: 'sample', key: id }): MyPhoto => ({
  id,
  ref,
  source: { uri: `file:///${id}.jpg` },
  width: 800,
  height: 1000,
  mimeType: 'image/jpeg',
  byteSize: null,
  processingStatus: 'ready',
  moderationStatus: 'not_reviewed',
});
const ids = (list: MyPhoto[]) => list.map((p) => p.id).join(',');
const [a, b, c, d] = ['a', 'b', 'c', 'd'].map((id) => photo(id));

describe('photoOps', () => {
  it('adds respecting max and without duplicating ids or sample keys', () => {
    expect(ids(addPhoto([a!], b!, 3))).toBe('a,b');
    const full = [a!, b!];
    expect(addPhoto(full, c!, 2)).toBe(full);
    const one = [a!];
    expect(addPhoto(one, a!, 3)).toBe(one);
    const dupKey = photo('other', { kind: 'sample', key: 'a' });
    expect(canAdd(one, dupKey, 3)).toBe(false);
    expect(canAdd(one, photo('x', { kind: 'device', uri: 'u' }), 3)).toBe(true);
    expect(
      canAdd(
        [photo('x', { kind: 'device', uri: 'u' })],
        photo('y', { kind: 'device', uri: 'u' }),
        3,
      ),
    ).toBe(false);
  });

  it('moves to primary', () => {
    expect(ids(moveToPrimary([a!, b!, c!], 2))).toBe('c,a,b');
    const same = [a!, b!];
    expect(moveToPrimary(same, 0)).toBe(same);
    expect(moveToPrimary(same, 5)).toBe(same);
  });

  it('moves by delta, clamped to the ends', () => {
    expect(ids(move([a!, b!, c!], 0, 1))).toBe('b,a,c');
    expect(ids(move([a!, b!, c!], 2, -1))).toBe('a,c,b');
    expect(ids(move([a!, b!, c!], 0, 9))).toBe('b,c,a');
    const list = [a!, b!];
    expect(move(list, 0, -1)).toBe(list);
  });

  it('replaces in place and refuses duplicates of other photos', () => {
    expect(ids(replaceAt([a!, b!, c!], 1, d!))).toBe('a,d,c');
    const list = [a!, b!];
    expect(replaceAt(list, 1, a!)).toBe(list);
    expect(ids(replaceAt(list, 1, b!))).toBe('a,b');
    expect(replaceAt(list, 9, d!)).toBe(list);
  });

  it('removes', () => {
    expect(ids(removeAt([a!, b!, c!], 1))).toBe('a,c');
    const list = [a!];
    expect(removeAt(list, 3)).toBe(list);
  });
});
