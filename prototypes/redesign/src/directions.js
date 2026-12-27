// Las tres direcciones artísticas. Única fuente de sus tokens: se aplican como variables CSS en
// cada teléfono y alimentan la vista «Sistema de diseño».

export const directions = {
  a: {
    id: 'a',
    name: 'Sobremesa',
    letter: 'A',
    tagline: 'Natural, editorial y cercana',
    mood: 'Como una sobremesa con amigos: cálida, pausada y de confianza. Papel, tinta y fotos con marco.',
    audience: '28–45 años que huyen del «swipe» y valoran la autenticidad; Cupidos con pareja que ayudan con calma.',
    differs: 'Titulares en serif con itálicas, fotos enmarcadas como copias de papel, verde bosque y terracota. Ninguna app de citas española suena así.',
    fonts: { display: "'Fraunces', Georgia, serif", body: "'Instrument Sans', system-ui, sans-serif", displayName: 'Fraunces (600–700, itálica)', bodyName: 'Instrument Sans (400–700)' },
    tokens: {
      bg: '#F3EDE2', bg2: '#E9E0D0', surface: '#FFFCF6', surface2: '#F8F3EA',
      ink: '#1E2A22', ink2: '#4F5B53', ink3: '#858C84', line: '#DCD2C1',
      primary: '#2E5A4C', onPrimary: '#FFFCF6', primarySoft: '#DCE6DA', onPrimarySoft: '#23463B',
      fit: '#C95B3A', onFit: '#FFFCF6', fitSoft: '#F5DDD2', nofit: '#E6DED0', onNofit: '#1E2A22',
      accent: '#E0A42E', onAccent: '#1E2A22', night: '#1E2A22', onNight: '#F3EDE2', nightSoft: '#2B3A30',
      success: '#2E7D5B', danger: '#B4442C',
    },
    shape: { card: '20px', photo: '14px', btn: '14px', chip: '999px', sheet: '24px' },
    shadow: { card: '0 1px 0 rgba(60,45,25,.06), 0 10px 30px rgba(60,45,25,.10)', btn: 'none', float: '0 12px 30px rgba(30,42,34,.18)' },
    swatches: [
      ['Papel', 'bg', 'Lienzo cálido'], ['Bosque', 'primary', 'Acción principal, marca'], ['Terracota', 'fit', '«¡Flechazo!» y momentos'],
      ['Mostaza', 'accent', 'Insignias, destacados puntuales'], ['Salvia', 'primarySoft', 'Chips y fondos suaves'], ['Tinta', 'ink', 'Texto y modo noche'],
    ],
    pros: ['Máxima confianza y madurez; diferencia clara frente a Tinder/Bumble.', 'Las fotos parecen recuerdos, no escaparate.', 'Envejece bien y se lleva bien con textos largos (preguntas, bios).'],
    cons: ['Menos energía social y menos «ganas de jugar» como Cupido.', 'Cercana al tono editorial de Hinge.', 'La serif exige cuidado en tamaños pequeños y en Android.'],
  },
  b: {
    id: 'b',
    name: 'Verbena',
    letter: 'B',
    tagline: 'Social, festiva y con criterio',
    mood: 'La energía de una verbena de barrio: gente, color y complicidad, pero con oficio. Pegatinas, sellos y una ciruela profunda que da seriedad.',
    audience: '22–38 años y, sobre todo, sus amistades: Cupidos con o sin pareja que quieren pasarlo bien ayudando.',
    differs: 'Mandarina como color de marca y de «¡Flechazo!» (la acción es la marca), sellos y pegatinas con borde de tinta, barra flotante y momentos en ciruela noche.',
    fonts: { display: "'Bricolage Grotesque', system-ui, sans-serif", body: "'Plus Jakarta Sans', system-ui, sans-serif", displayName: 'Bricolage Grotesque (700–800)', bodyName: 'Plus Jakarta Sans (400–800)' },
    tokens: {
      bg: '#FFF5EA', bg2: '#FBE7D3', surface: '#FFFFFF', surface2: '#FFF9F3',
      ink: '#25113A', ink2: '#5B4C6C', ink3: '#958AA3', line: '#EEDFD0',
      primary: '#FF5A2C', onPrimary: '#25113A', primarySoft: '#FFE1D4', onPrimarySoft: '#8E2A0B',
      fit: '#FF5A2C', onFit: '#25113A', fitSoft: '#FFE1D4', nofit: '#FFFFFF', onNofit: '#25113A',
      accent: '#E4F45B', onAccent: '#25113A', night: '#25113A', onNight: '#FFF5EA', nightSoft: '#3A2353',
      lilac: '#D9CCFF', onLilac: '#3E218C', success: '#1A9A68', danger: '#C23A3A',
    },
    shape: { card: '28px', photo: '22px', btn: '999px', chip: '999px', sheet: '28px' },
    shadow: { card: '0 14px 34px rgba(37,17,58,.14)', btn: '0 4px 0 #25113A', float: '0 16px 34px rgba(37,17,58,.28)' },
    swatches: [
      ['Mandarina', 'primary', 'Marca, CTA y «¡Flechazo!»'], ['Ciruela', 'ink', 'Texto, bordes y momentos noche'], ['Horchata', 'bg', 'Lienzo cálido'],
      ['Lila', 'lilac', 'Comunidad y Cupidos'], ['Limón', 'accent', 'Pegatinas y logros (con moderación)'], ['Blanco', 'surface', 'Tarjetas'],
    ],
    pros: ['Expresa la mecánica diferencial: comunidad, amigos, complicidad.', 'Muy reconocible (mandarina + ciruela + sellos) sin parecerse a ninguna app del sector.', 'Atractiva para Cupidos con pareja; gamificación con personalidad, no infantil.', 'Evolución natural: conserva las tipografías y el ADN cálido actual.'],
    cons: ['Exige disciplina: si se abusa de pegatinas y limón, se vuelve infantil.', 'El mandarina necesita texto ciruela (no blanco) para cumplir contraste.', 'Requiere rediseñar iconografía e ilustraciones para el estilo «sello».'],
  },
  c: {
    id: 'c',
    name: 'Nocturna',
    letter: 'C',
    tagline: 'Moderna, tecnológica y premium',
    mood: 'Una noche en la ciudad: oscura, precisa y con brillos. Fotos a sangre que flotan sobre azul medianoche.',
    audience: '20–32 años urbanos y nativos digitales que asocian lo oscuro a lo premium.',
    differs: 'Modo oscuro por defecto, lima ácido como único acento, tipografía ancha y dock flotante con Cupido en el centro.',
    fonts: { display: "'Unbounded', system-ui, sans-serif", body: "'Manrope', system-ui, sans-serif", displayName: 'Unbounded (600–700)', bodyName: 'Manrope (400–800)' },
    tokens: {
      bg: '#0A0C18', bg2: '#10142A', surface: '#161A33', surface2: '#1E2345',
      ink: '#F2F1FF', ink2: '#B3B5D4', ink3: '#7B7EA3', line: 'rgba(255,255,255,.09)',
      primary: '#D4FF3F', onPrimary: '#0A0C18', primarySoft: 'rgba(212,255,63,.14)', onPrimarySoft: '#D4FF3F',
      fit: '#D4FF3F', onFit: '#0A0C18', fitSoft: 'rgba(212,255,63,.16)', nofit: '#22284D', onNofit: '#F2F1FF',
      accent: '#8C8CFF', onAccent: '#0A0C18', night: '#05060D', onNight: '#F2F1FF', nightSoft: '#161A33',
      aqua: '#52E3D4', success: '#52E3A0', danger: '#FF6B6B',
    },
    shape: { card: '26px', photo: '22px', btn: '999px', chip: '12px', sheet: '28px' },
    shadow: { card: '0 0 0 1px rgba(255,255,255,.06), 0 24px 60px rgba(0,0,0,.55)', btn: '0 0 24px rgba(212,255,63,.35)', float: '0 0 0 1px rgba(255,255,255,.08), 0 18px 40px rgba(0,0,0,.6)' },
    swatches: [
      ['Medianoche', 'bg', 'Lienzo'], ['Lima ácido', 'primary', 'CTA y «¡Flechazo!»'], ['Pervinca', 'accent', 'Comunidad y secundarios'],
      ['Agua', 'aqua', 'Estados positivos'], ['Grafito', 'surface', 'Tarjetas'], ['Luz', 'ink', 'Texto'],
    ],
    pros: ['Las fotos brillan sobre fondo oscuro; aspecto premium inmediato.', 'Muy coherente y fácil de mantener (un solo acento).', 'Gamificación natural (brillos, niveles, ranking).'],
    cons: ['Frío y nocturno: transmite «ligar de noche», no «tus amigos te presentan a alguien».', 'Muy visto en apps tecnológicas; menos personalidad propia.', 'Peor lectura a pleno sol y en textos largos; exige un tema claro paralelo.'],
  },
};

export const RECOMMENDED = 'b';

export const directionOrder = ['current', 'a', 'b', 'c'];

/**
 * Fondos alternativos para Verbena (sustituyen solo lienzo, lienzo secundario, superficie suave y
 * líneas; mandarina, ciruela, lila y limón no cambian). `rec` marca la recomendación.
 */
export const verbenaGrounds = [
  { id: 'horchata', name: 'Horchata', note: 'El original: crema melocotón. Cálido, pero tiñe todo de naranja y resta contraste al mandarina.', tokens: { bg: '#FFF5EA', bg2: '#FBE7D3', surface2: '#FFF9F3', line: '#EEDFD0' } },
  { id: 'hueso', name: 'Hueso', note: 'Blanco roto casi neutro. El más limpio y «producto»; las fotos y el mandarina mandan.', tokens: { bg: '#F6F4EF', bg2: '#EBE7DF', surface2: '#FAF9F6', line: '#E2DDD3' } },
  { id: 'arena', name: 'Arena', note: 'Beige papel más profundo. Las tarjetas blancas destacan mucho; tono más editorial, cercano a Sobremesa.', tokens: { bg: '#EFE7DA', bg2: '#E3D8C7', surface2: '#F8F3EB', line: '#DACDB9' } },
  { id: 'lavanda', name: 'Lavanda', note: 'Lila muy pálido, primo de la ciruela. El mandarina vibra por contraste complementario y la marca se reconoce al instante.', rec: true, tokens: { bg: '#F3F0FA', bg2: '#E7E1F6', surface2: '#F9F7FD', line: '#E3DCF1' } },
  { id: 'salvia', name: 'Salvia', note: 'Verde grisáceo suave. Fresco y natural; menos festivo, combina bien con el limón.', tokens: { bg: '#EFF2EA', bg2: '#E2E8DA', surface2: '#F7F9F4', line: '#DCE3D3' } },
];
