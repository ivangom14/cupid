/**
 * Países para el selector de prefijo: solo sirven para MOSTRAR (nombre en español, bandera y
 * prefijo). Qué países se admiten lo dice el servidor (`providers.phoneRegions`) y la validación
 * del número la hace él.
 */
export interface Country {
  /** ISO 3166-1 alfa-2. */
  code: string;
  name: string;
  /** Prefijo internacional, con `+`. */
  dial: string;
}

export const DEFAULT_REGION = 'ES';

const RAW: readonly [string, string, string][] = [
  ['AD', 'Andorra', '376'],
  ['AR', 'Argentina', '54'],
  ['AT', 'Austria', '43'],
  ['BE', 'Bélgica', '32'],
  ['BG', 'Bulgaria', '359'],
  ['BO', 'Bolivia', '591'],
  ['CA', 'Canadá', '1'],
  ['CH', 'Suiza', '41'],
  ['CL', 'Chile', '56'],
  ['CO', 'Colombia', '57'],
  ['CR', 'Costa Rica', '506'],
  ['CY', 'Chipre', '357'],
  ['CZ', 'Chequia', '420'],
  ['DE', 'Alemania', '49'],
  ['DK', 'Dinamarca', '45'],
  ['DO', 'República Dominicana', '1'],
  ['EC', 'Ecuador', '593'],
  ['EE', 'Estonia', '372'],
  ['ES', 'España', '34'],
  ['FI', 'Finlandia', '358'],
  ['FR', 'Francia', '33'],
  ['GB', 'Reino Unido', '44'],
  ['GR', 'Grecia', '30'],
  ['GT', 'Guatemala', '502'],
  ['HN', 'Honduras', '504'],
  ['HR', 'Croacia', '385'],
  ['HU', 'Hungría', '36'],
  ['IE', 'Irlanda', '353'],
  ['IS', 'Islandia', '354'],
  ['IT', 'Italia', '39'],
  ['LT', 'Lituania', '370'],
  ['LU', 'Luxemburgo', '352'],
  ['LV', 'Letonia', '371'],
  ['MT', 'Malta', '356'],
  ['MX', 'México', '52'],
  ['NI', 'Nicaragua', '505'],
  ['NL', 'Países Bajos', '31'],
  ['NO', 'Noruega', '47'],
  ['PA', 'Panamá', '507'],
  ['PE', 'Perú', '51'],
  ['PL', 'Polonia', '48'],
  ['PT', 'Portugal', '351'],
  ['PY', 'Paraguay', '595'],
  ['RO', 'Rumanía', '40'],
  ['SE', 'Suecia', '46'],
  ['SI', 'Eslovenia', '386'],
  ['SK', 'Eslovaquia', '421'],
  ['SV', 'El Salvador', '503'],
  ['US', 'Estados Unidos', '1'],
  ['UY', 'Uruguay', '598'],
  ['VE', 'Venezuela', '58'],
];

export const COUNTRIES: readonly Country[] = RAW.map(([code, name, dial]) => ({
  code,
  name,
  dial: `+${dial}`,
}));

/** Bandera emoji a partir del código ISO (indicadores regionales). */
export const flagOf = (code: string) =>
  String.fromCodePoint(...[...code.toUpperCase()].map((c) => 0x1f1e6 + c.charCodeAt(0) - 65));

export const countryOf = (code: string): Country =>
  COUNTRIES.find((c) => c.code === code) ?? COUNTRIES.find((c) => c.code === DEFAULT_REGION)!;

/** Países admitidos por el servidor, España primero y el resto por nombre. */
export function supportedCountries(regions: readonly string[] | undefined): Country[] {
  const allowed = new Set(regions?.length ? regions : [DEFAULT_REGION]);
  return COUNTRIES.filter((c) => allowed.has(c.code)).sort((a, b) => {
    if (a.code === DEFAULT_REGION) return -1;
    if (b.code === DEFAULT_REGION) return 1;
    return a.name.localeCompare(b.name, 'es');
  });
}

const fold = (text: string) =>
  text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();

/** Busca por nombre (sin acentos), código o prefijo. */
export function searchCountries(list: readonly Country[], query: string): Country[] {
  const q = fold(query.trim());
  if (!q) return [...list];
  return list.filter(
    (c) =>
      fold(c.name).includes(q) ||
      c.code.toLowerCase() === q ||
      c.dial.includes(q.startsWith('+') ? q : `+${q}`),
  );
}
