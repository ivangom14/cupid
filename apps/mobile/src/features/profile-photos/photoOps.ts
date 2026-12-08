import type { MyPhoto } from '@/domain';

/** Dos fotos son la misma si comparten id o el mismo origen (clave de muestra / uri / url). */
export function samePhoto(a: MyPhoto, b: MyPhoto): boolean {
  if (a.id === b.id) return true;
  if (a.ref.kind !== b.ref.kind) return false;
  if (a.ref.kind === 'sample' && b.ref.kind === 'sample') return a.ref.key === b.ref.key;
  if (a.ref.kind === 'device' && b.ref.kind === 'device') return a.ref.uri === b.ref.uri;
  if (a.ref.kind === 'remote' && b.ref.kind === 'remote') return a.ref.url === b.ref.url;
  return false;
}

export function canAdd(photos: readonly MyPhoto[], photo: MyPhoto, max: number): boolean {
  return photos.length < max && !photos.some((p) => samePhoto(p, photo));
}

/** Añade al final. Si no cabe o ya existe, devuelve la misma lista (misma referencia). */
export function addPhoto(photos: MyPhoto[], photo: MyPhoto, max: number): MyPhoto[] {
  return canAdd(photos, photo, max) ? [...photos, photo] : photos;
}

/** Mueve la foto `index` a la posición 0 (principal). */
export function moveToPrimary(photos: MyPhoto[], index: number): MyPhoto[] {
  const photo = photos[index];
  if (!photo || index === 0) return photos;
  return [photo, ...photos.slice(0, index), ...photos.slice(index + 1)];
}

/** Mueve la foto `index` `delta` posiciones (negativo = antes). Se limita a los extremos. */
export function move(photos: MyPhoto[], index: number, delta: number): MyPhoto[] {
  const photo = photos[index];
  if (!photo) return photos;
  const target = Math.max(0, Math.min(photos.length - 1, index + delta));
  if (target === index) return photos;
  const rest = [...photos.slice(0, index), ...photos.slice(index + 1)];
  rest.splice(target, 0, photo);
  return rest;
}

/** Sustituye la foto `index` por otra, sin duplicar las demás. */
export function replaceAt(photos: MyPhoto[], index: number, photo: MyPhoto): MyPhoto[] {
  if (!photos[index]) return photos;
  if (photos.some((p, i) => i !== index && samePhoto(p, photo))) return photos;
  return photos.map((p, i) => (i === index ? photo : p));
}

export function removeAt(photos: MyPhoto[], index: number): MyPhoto[] {
  if (!photos[index]) return photos;
  return photos.filter((_, i) => i !== index);
}
