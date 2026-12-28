/**
 * Juego de iconos propio de cupii (rediseño Verbena, R2 bloque 3). Rejilla de 24, trazo redondeado
 * de 1,9 px. Cada glifo es una lista de trazados; los marcados con `fill` se rellenan en la variante
 * sólida (nombres sin `-outline`, p. ej. la pestaña activa). Sin corazones como acción: los glifos
 * `heart*` se conservan solo por compatibilidad de nombres y el símbolo de marca es `FlechazoMark`.
 */

/** Círculo como trazado (para no mezclar primitivas). */
const circle = (cx: number, cy: number, r: number) =>
  `M${cx - r} ${cy}a${r} ${r} 0 1 0 ${r * 2} 0a${r} ${r} 0 1 0 ${-r * 2} 0Z`;

export interface Glyph {
  /** Trazados de contorno. */
  paths: string[];
  /** Índices de `paths` que se rellenan en la variante sólida. */
  fill?: number[];
  /** Puntos sólidos siempre rellenos (p. ej. puntos suspensivos). */
  dots?: [number, number, number][];
}

const spark: Glyph = {
  paths: [
    'M11 3.5c.6 4.2 2.3 5.9 6.5 6.5-4.2.6-5.9 2.3-6.5 6.5-.6-4.2-2.3-5.9-6.5-6.5 4.2-.6 5.9-2.3 6.5-6.5z',
    'M18 14.5c.3 1.9 1.1 2.7 3 3-1.9.3-2.7 1.1-3 3-.3-1.9-1.1-2.7-3-3 1.9-.3 2.7-1.1 3-3z',
  ],
  fill: [0, 1],
};
const users: Glyph = {
  paths: [
    circle(9, 8.5, 3.4),
    'M2.8 19.5c.9-3.2 3.2-5 6.2-5s5.3 1.8 6.2 5z',
    'M15.6 5.4a3.2 3.2 0 0 1 0 6.3',
    'M17.6 14.4c1.9.6 3.1 2.2 3.6 5.1',
  ],
  fill: [0, 1],
};
const user: Glyph = {
  paths: [circle(12, 8.3, 3.9), 'M4.5 20.2c1.2-3.8 4-5.7 7.5-5.7s6.3 1.9 7.5 5.7z'],
  fill: [0, 1],
};
const chat: Glyph = {
  paths: ['M4.5 18.8l1.1-3.5A7.6 7.6 0 1 1 12 19.6a7.7 7.7 0 0 1-3.7-.9z'],
  fill: [0],
};
// Sin relleno: los puntos son del mismo color y desaparecerían sobre la burbuja sólida.
const chatDots: Glyph = {
  paths: chat.paths,
  dots: [
    [8.6, 12, 1.1],
    [12, 12, 1.1],
    [15.4, 12, 1.1],
  ],
};
const eye: Glyph = {
  paths: ['M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z', circle(12, 12, 3)],
};
const heart: Glyph = {
  paths: [
    'M12 19.5C6.6 16 3.8 12.9 3.8 9.6 3.8 7.2 5.7 5.3 8 5.3c1.7 0 3.1.9 4 2.4.9-1.5 2.3-2.4 4-2.4 2.3 0 4.2 1.9 4.2 4.3 0 3.3-2.8 6.4-8.2 9.9z',
  ],
  fill: [0],
};
const trophy: Glyph = {
  paths: [
    'M7.5 4.5h9v5a4.5 4.5 0 0 1-9 0z',
    'M7.5 6.5H4.8a2.6 2.6 0 0 0 2.9 3.6M16.5 6.5h2.7a2.6 2.6 0 0 1-2.9 3.6',
    'M12 14v3.5M8.5 20h7M9.5 20l.6-2.5h3.8l.6 2.5',
  ],
  fill: [0],
};
const shield: Glyph = {
  paths: [
    'M12 3.5l7 2.8v5.3c0 4.4-2.9 7.7-7 9-4.1-1.3-7-4.6-7-9V6.3z',
    'M8.8 12.2l2.2 2.2 4.3-4.4',
  ],
  fill: [0],
};
const bell: Glyph = {
  paths: ['M6 16.5V11a6 6 0 0 1 12 0v5.5l1.6 2H4.4z', 'M10 20.6a2.2 2.2 0 0 0 4 0'],
  fill: [0],
};
const pin: Glyph = {
  paths: [
    'M12 21s-6.6-6.1-6.6-11.2a6.6 6.6 0 0 1 13.2 0C18.6 14.9 12 21 12 21z',
    circle(12, 9.9, 2.4),
  ],
};
const link: Glyph = {
  paths: [
    'M10.2 13.8a3.6 3.6 0 0 0 5.1 0l3-3a3.6 3.6 0 0 0-5.1-5.1l-1.1 1.1',
    'M13.8 10.2a3.6 3.6 0 0 0-5.1 0l-3 3a3.6 3.6 0 0 0 5.1 5.1l1.1-1.1',
  ],
};
const undo: Glyph = { paths: ['M9 14.5L4.5 10 9 5.5', 'M4.5 10h9.5a5.5 5.5 0 0 1 0 11H11'] };
const ribbon: Glyph = {
  paths: [circle(12, 9, 5.2), 'M8.6 13l-1.6 7.5 5-2.6 5 2.6-1.6-7.5'],
  fill: [0],
};
const star: Glyph = {
  paths: ['M12 3.8l2.5 5.2 5.7.8-4.1 4 1 5.6-5.1-2.7-5.1 2.7 1-5.6-4.1-4 5.7-.8z'],
  fill: [0],
};

// Intereses del perfil (rejilla de «Sobre ti»).
const interestGlyphs = {
  'sport-outline': {
    paths: [
      circle(12, 12, 8.6),
      'M12 3.4v17.2M3.4 12h17.2',
      'M6 6c3.4 3 3.4 9 0 12M18 6c-3.4 3-3.4 9 0 12',
    ],
  },
  'music-outline': {
    paths: ['M9 17.5V5.5l10-2v12', circle(6.5, 17.5, 2.5), circle(16.5, 15.5, 2.5)],
  },
  'travel-outline': {
    paths: [
      'M3.5 13.5l7-1.5V5.2a1.5 1.5 0 0 1 3 0V12l7 1.5v2.2l-7-.7v3.5l2.3 1.6v1.4L12 20.6l-3.8.9v-1.4l2.3-1.6V15l-7 .7z',
    ],
  },
  'food-outline': {
    paths: [
      'M7 3.5v17',
      'M4.5 3.5v5a2.5 2.5 0 0 0 5 0v-5',
      'M17 20.5v-17c-2.2 1-3.5 3.8-3.5 7.5h3.5',
    ],
  },
  'film-outline': {
    paths: [
      'M3.5 9.5h17V19a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 19z',
      'M3.5 9.5L4 5.5l16-2 .5 4z',
      'M8 5l2.5 3.8M13.5 4.3L16 8.1',
    ],
  },
  'technology-outline': {
    paths: ['M5 5.5h14v10H5z', 'M2.5 19h19'],
  },
  'art-outline': {
    paths: [
      'M12 3.5a8.5 8.5 0 1 0 0 17c1.6 0 2-1 1.6-2-.6-1.6.3-2.8 2-2.8h2a2.9 2.9 0 0 0 2.9-3.2C20 7.2 16.4 3.5 12 3.5z',
    ],
    dots: [
      [7.8, 11.5, 1.2],
      [10.3, 7.7, 1.2],
      [14.8, 7.8, 1.2],
    ],
  },
  'book-outline': {
    paths: [
      'M12 6.5C10 4.8 7 4.5 3.5 5v13.5c3.5-.5 6.5-.2 8.5 1.5 2-1.7 5-2 8.5-1.5V5C17 4.5 14 4.8 12 6.5z',
      'M12 6.5V20',
    ],
  },
  'plans-outline': {
    paths: [
      'M3.5 7h17v3a2 2 0 0 0 0 4v3h-17v-3a2 2 0 0 0 0-4z',
      'M14.5 7.5v2M14.5 11v2M14.5 14.5v2',
    ],
  },
} satisfies Record<string, Glyph>;

export const GLYPHS = {
  ...interestGlyphs,
  sparkles: spark,
  'sparkles-outline': spark,
  people: users,
  'people-outline': users,
  person: user,
  'person-outline': user,
  flash: { paths: ['M13.5 3L5.5 13.5h6L10.5 21l8-10.5h-6z'], fill: [0] },
  close: { paths: ['M6.5 6.5l11 11M17.5 6.5l-11 11'] },
  checkmark: { paths: ['M5 12.6l4.4 4.4L19 7.4'] },
  'checkmark-circle': { paths: [circle(12, 12, 8.6), 'M8.2 12.3l2.6 2.6 5-5.2'] },
  help: { paths: ['M9 9.2a3 3 0 1 1 4.4 2.6c-.9.5-1.4 1.2-1.4 2.2v.5'], dots: [[12, 18, 1.1]] },
  'help-circle-outline': {
    paths: [circle(12, 12, 8.6), 'M9.6 9.6a2.4 2.4 0 1 1 3.4 2.2c-.6.3-1 .8-1 1.6v.3'],
    dots: [[12, 16.8, 1]],
  },
  'play-skip-forward': { paths: ['M6 6l8 6-8 6z', 'M18 6v12'], fill: [0] },
  'arrow-undo': undo,
  'arrow-undo-outline': undo,
  'arrow-back': { paths: ['M19 12H5.5', 'M11 6l-6 6 6 6'] },
  'arrow-forward': { paths: ['M5 12h13.5', 'M13 6l6 6-6 6'] },
  'chevron-forward': { paths: ['M9.5 5.5L16 12l-6.5 6.5'] },
  'chevron-back': { paths: ['M14.5 5.5L8 12l6.5 6.5'] },
  'chevron-down': { paths: ['M5.5 9.5L12 16l6.5-6.5'] },
  'information-circle-outline': {
    paths: [circle(12, 12, 8.6), 'M12 11v5.5'],
    dots: [[12, 7.9, 1.1]],
  },
  'location-outline': pin,
  locate: {
    paths: [circle(12, 12, 6.5), 'M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3'],
    dots: [[12, 12, 2.2]],
  },
  search: { paths: [circle(10.5, 10.5, 6.2), 'M15.2 15.2l5 5'] },
  'swap-horizontal': {
    paths: ['M4.5 8.5h14', 'M15 5l3.5 3.5L15 12', 'M19.5 15.5h-14', 'M9 12l-3.5 3.5L9 19'],
  },
  refresh: { paths: ['M19 12a7 7 0 1 1-2.1-5', 'M19 4.5v4h-4'] },
  'alert-circle-outline': { paths: [circle(12, 12, 8.6), 'M12 7.5V13'], dots: [[12, 16.4, 1.1]] },
  'hand-left-outline': {
    paths: [
      'M14 11V5.8a1.4 1.4 0 0 0-2.8 0V11',
      'M11.2 10V4.6a1.4 1.4 0 0 0-2.8 0V12',
      'M14 7.2a1.4 1.4 0 0 1 2.8 0V14a6.5 6.5 0 0 1-6.5 6.5c-2.3 0-3.7-1.1-5-3.2L3.6 14a1.4 1.4 0 0 1 2.4-1.5l2.4 2.6',
    ],
  },
  'hand-right-outline': {
    paths: [
      'M10 11V5.8a1.4 1.4 0 0 1 2.8 0V11',
      'M12.8 10V4.6a1.4 1.4 0 0 1 2.8 0V12',
      'M10 7.2a1.4 1.4 0 0 0-2.8 0V14a6.5 6.5 0 0 0 6.5 6.5c2.3 0 3.7-1.1 5-3.2l.9-3.3a1.4 1.4 0 0 0-2.4-1.5l-2.4 2.6',
    ],
  },
  'settings-outline': {
    paths: [
      circle(12, 12, 3),
      'M12 2.8l1.6 2.3 2.7-.6.6 2.7 2.3 1.6-1.2 2.5 1.2 2.4-2.3 1.6-.6 2.7-2.7-.6L12 21.2l-1.6-2.3-2.7.6-.6-2.7-2.3-1.6L6 12.7 4.8 10.2l2.3-1.6.6-2.7 2.7.6z',
    ],
  },
  'eye-outline': eye,
  eye,
  'leaf-outline': { paths: ['M5 19c0-8.5 5.5-14 15-14 0 9.5-5.5 15-14 15', 'M5 19l7.5-7.5'] },
  'trash-outline': {
    paths: [
      'M4.5 7h15',
      'M9.5 7V4.8h5V7',
      'M6.5 7l.9 12.2a1.6 1.6 0 0 0 1.6 1.5h6a1.6 1.6 0 0 0 1.6-1.5L17.5 7',
      'M10 11v6M14 11v6',
    ],
  },
  heart,
  'heart-outline': heart,
  'heart-circle-outline': {
    paths: [
      circle(12, 12, 8.6),
      'M12 16.2c-2.6-1.7-4-3.2-4-4.9a2 2 0 0 1 4-.6 2 2 0 0 1 4 .6c0 1.7-1.4 3.2-4 4.9z',
    ],
  },
  'images-outline': {
    paths: [
      'M7.5 7.5V5.8a1.8 1.8 0 0 1 1.8-1.8h9.4a1.8 1.8 0 0 1 1.8 1.8v8.4a1.8 1.8 0 0 1-1.8 1.8h-1.2',
      'M3.5 9.8A1.8 1.8 0 0 1 5.3 8h9.4a1.8 1.8 0 0 1 1.8 1.8v8.4a1.8 1.8 0 0 1-1.8 1.8H5.3a1.8 1.8 0 0 1-1.8-1.8z',
      'M3.8 17.5l3.4-3.4 3 3 1.6-1.6 3.8 3.8',
    ],
  },
  'briefcase-outline': {
    paths: [
      'M3.5 9a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z',
      'M9 7V5.8a1.8 1.8 0 0 1 1.8-1.8h2.4A1.8 1.8 0 0 1 15 5.8V7',
      'M3.5 12.5h17',
    ],
  },
  'home-outline': {
    paths: [
      'M4 10.5L12 4l8 6.5V19a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 19z',
      'M9.5 20.5v-6h5v6',
    ],
  },
  'ellipsis-horizontal': {
    paths: [],
    dots: [
      [5.5, 12, 1.8],
      [12, 12, 1.8],
      [18.5, 12, 1.8],
    ],
  },
  'options-outline': {
    paths: ['M4 7h9M17 7h3M4 17h3M11 17h9'],
    dots: [
      [15, 7, 2.2],
      [9, 17, 2.2],
    ],
  },
  'stats-chart-outline': { paths: ['M5 20V13', 'M10 20V8', 'M15 20v-5', 'M20 20V4.5'] },
  'hourglass-outline': {
    paths: [
      'M6.5 3.5h11M6.5 20.5h11',
      'M7.5 3.5c0 4.5 4.5 5.5 4.5 8.5s-4.5 4-4.5 8.5',
      'M16.5 3.5c0 4.5-4.5 5.5-4.5 8.5s4.5 4 4.5 8.5',
    ],
  },
  'link-outline': link,
  link,
  'flag-outline': { paths: ['M5.5 21V4', 'M5.5 4.5h11l-2.2 4 2.2 4h-11'] },
  'shield-checkmark-outline': shield,
  'shield-checkmark': shield,
  'chatbubble-ellipses-outline': chatDots,
  'chatbubble-ellipses': chatDots,
  chatbubbles: {
    paths: [
      'M3.5 15.5l.9-2.8A6.2 6.2 0 1 1 9.6 15.9a6.2 6.2 0 0 1-3-.7z',
      'M13.4 17.7a6 6 0 0 0 4.4.4l2.7 1.4-.9-2.7a6 6 0 0 0-1.7-7.4',
    ],
    fill: [0],
  },
  'camera-outline': {
    paths: [
      'M3.5 8.5a2 2 0 0 1 2-2h2.3l1.5-2h5.4l1.5 2h2.3a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z',
      circle(12, 13, 3.6),
    ],
  },
  ribbon,
  trophy,
  'trophy-outline': trophy,
  'thumbs-up': {
    paths: [
      'M7.5 10.5v10H4.5v-10z',
      'M7.5 10.5L11 3.8a2 2 0 0 1 2.8 1.9l-.5 3.8h5a2 2 0 0 1 2 2.4l-1.4 6.6a2 2 0 0 1-2 1.5H7.5',
    ],
    fill: [1],
  },
  diamond: { paths: ['M7 4h10l4 5-9 11L3 9z', 'M3 9h18M9.5 4L12 20M14.5 4L12 20'], fill: [0] },
  calendar: {
    paths: [
      'M4 7a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v11.5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z',
      'M4 10h16',
      'M8 3v4M16 3v4',
    ],
  },
  'trending-up': { paths: ['M3.5 17l6-6 4 4 7-7.5', 'M15.5 7.5h5v5'] },
  'lock-closed-outline': {
    paths: [
      'M5.5 11.5a1.5 1.5 0 0 1 1.5-1.5h10a1.5 1.5 0 0 1 1.5 1.5V19a1.5 1.5 0 0 1-1.5 1.5H7A1.5 1.5 0 0 1 5.5 19z',
      'M8.5 10V7.5a3.5 3.5 0 0 1 7 0V10',
    ],
  },
  star,
  'notifications-outline': bell,
} satisfies Record<string, Glyph>;
