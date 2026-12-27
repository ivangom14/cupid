// Iconos de trazo redondeado (24 px, 1.9 de grosor) dibujados para el prototipo y el símbolo
// «¡Flechazo!» (corazón sólido atravesado por una flecha, la misma idea que FlechazoMark).

const paths = {
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
  chev: '<path d="M9 5l7 7-7 7"/>',
  bell: '<path d="M6 16V11a6 6 0 0112 0v5l1.5 2h-15z"/><path d="M10 20.5a2.2 2.2 0 004 0"/>',
  chat: '<path d="M4.5 18.5l1.2-3.6A7.5 7.5 0 1112 19.5a7.6 7.6 0 01-3.6-.9z"/>',
  user: '<circle cx="12" cy="8.5" r="3.8"/><path d="M4.5 20c1.2-3.6 4-5.5 7.5-5.5s6.3 1.9 7.5 5.5"/>',
  users: '<circle cx="9" cy="9" r="3.3"/><path d="M3 19c.9-3 3.1-4.6 6-4.6s5.1 1.6 6 4.6"/><path d="M15.5 5.9a3.2 3.2 0 010 6.2M17.5 14.6c1.8.6 3 2 3.5 4.4"/>',
  spark: '<path d="M12 3.5l1.9 5.1 5.1 1.9-5.1 1.9L12 17.5l-1.9-5.1L5 10.5l5.1-1.9z"/><path d="M18.5 16.5l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7z"/>',
  share: '<path d="M12 15V4M8 8l4-4 4 4"/><path d="M5 12v6.5A1.5 1.5 0 006.5 20h11a1.5 1.5 0 001.5-1.5V12"/>',
  link: '<path d="M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 00-5.7 0l-3 3a4 4 0 005.7 5.7l1-1"/>',
  trophy: '<path d="M8 4h8v5a4 4 0 01-8 0z"/><path d="M8 6H5a3 3 0 003 4M16 6h3a3 3 0 01-3 4M12 13v4M8.5 20h7M10 17h4"/>',
  badge: '<circle cx="12" cy="9" r="5"/><path d="M9 13.5L7.5 20l4.5-2.2 4.5 2.2-1.5-6.5"/>',
  eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
  send: '<path d="M4 12l16-7-6 16-3-7z"/><path d="M11 14l9-9"/>',
  undo: '<path d="M9 7L4.5 11.5 9 16"/><path d="M5 11.5h9a5 5 0 010 10h-2"/>',
  info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 7.6v.1"/>',
  dots: '<path d="M5.5 12h.01M12 12h.01M18.5 12h.01" stroke-width="3"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M5.6 18.4l1.8-1.8M16.6 7.4l1.8-1.8"/>',
  shield: '<path d="M12 3.5l7 2.8v5.2c0 4.4-3 7.7-7 9-4-1.3-7-4.6-7-9V6.3z"/><path d="M9 12l2.2 2.2L15.5 10"/>',
  sliders: '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2.5"/><path d="M16 8V5.5A1.5 1.5 0 0014.5 4h-9A1.5 1.5 0 004 5.5v9A1.5 1.5 0 005.5 16H8"/>',
  work: '<rect x="3.5" y="7.5" width="17" height="12" rx="2.5"/><path d="M9 7.5V6a2 2 0 012-2h2a2 2 0 012 2v1.5M3.5 12.5h17"/>',
  pin: '<path d="M12 21s-6.5-6-6.5-11a6.5 6.5 0 0113 0c0 5-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.3"/>',
  coffee: '<path d="M5 9h11v5a5 5 0 01-5 5h-1a5 5 0 01-5-5z"/><path d="M16 10.5h1.5a2.5 2.5 0 010 5H16M8 3.5c0 1.5 1 1.5 1 3M12 3.5c0 1.5 1 1.5 1 3"/>',
  mountain: '<path d="M3 19l6.5-11 4 6.5 2-3L21 19z"/>',
  book: '<path d="M5 4.5h5.5A2.5 2.5 0 0113 7v13a2 2 0 00-2-2H5zM19 4.5h-3.5A2.5 2.5 0 0013 7"/><path d="M19 4.5V18h-5"/>',
  dice: '<rect x="4" y="4" width="16" height="16" rx="3.5"/><path d="M9 9h.01M15 15h.01M15 9h.01M9 15h.01" stroke-width="2.6"/>',
  film: '<rect x="3.5" y="5" width="17" height="14" rx="2.5"/><path d="M8 5v14M16 5v14M3.5 12h17"/>',
  leaf: '<path d="M5 19c0-8 5-13 14-14-1 9-6 14-14 14z"/><path d="M5 19l7-7"/>',
  moon: '<path d="M19 14.5A7.5 7.5 0 019.5 5a7.5 7.5 0 109.5 9.5z"/>',
  lock: '<rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8 10.5V8a4 4 0 018 0v2.5"/>',
  refresh: '<path d="M19.5 12a7.5 7.5 0 11-2.2-5.3"/><path d="M19.5 4.5v4h-4"/>',
  wifi: '<path d="M3 9a13 13 0 0118 0M6 12.5a8.5 8.5 0 0112 0M9 16a4 4 0 016 0M12 19.5h.01"/>',
  whatsapp: '<path d="M4.5 19.5l1.1-3.4A7.8 7.8 0 1112 19.8a7.9 7.9 0 01-4-1.1z"/><path d="M9.2 8.6c.3 2.8 2.6 5.3 5.6 5.9l.9-1.5-1.7-.8-.8.8c-1-.4-1.8-1.2-2.3-2.3l.8-.8-.8-1.7z"/>',
  grid: '<rect x="4" y="4" width="7" height="7" rx="2"/><rect x="13" y="4" width="7" height="7" rx="2"/><rect x="4" y="13" width="7" height="7" rx="2"/><rect x="13" y="13" width="7" height="7" rx="2"/>',
};

export function icon(name, size = 22, extra = '') {
  return `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" ${extra}>${paths[name] ?? ''}</svg>`;
}

export const interestIcon = (t) => {
  const s = t.toLowerCase();
  if (/senderismo|sierra|monte|ciclismo|patinaje/.test(s)) return 'mountain';
  if (/libro|museo/.test(s)) return 'book';
  if (/café|cocina/.test(s)) return 'coffee';
  if (/juego|videojuego/.test(s)) return 'dice';
  if (/cine|fotograf|ilustr/.test(s)) return 'film';
  if (/yoga|jardin|playa|paseo/.test(s)) return 'leaf';
  return 'spark';
};

/** Símbolo «¡Flechazo!»: corazón sólido, flecha que lo atraviesa por detrás y destello. */
export function flechazo(size = 28, { heart = 'currentColor', arrow = 'var(--ink)', spark = 'var(--accent)' } = {}) {
  return `<svg class="flz" width="${size}" height="${size}" viewBox="0 0 48 48" aria-hidden="true">
    <g class="flz-arrow"><path d="M6 42L40 8" stroke="${arrow}" stroke-width="3.4" stroke-linecap="round"/>
    <path d="M42.5 5.5l-1.3 9.2-7.9-7.9z" fill="${arrow}"/>
    <path d="M9.5 38.5l-6.5.6 2.2-4.4M12.5 35.5l-1 6.4 4.6-2" stroke="${arrow}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" fill="none"/></g>
    <path class="flz-heart" d="M24 39.5c-8.8-6-14.5-11.2-14.5-17.6 0-4.4 3.3-7.6 7.3-7.6 3 0 5.6 1.8 7.2 4.4 1.6-2.6 4.2-4.4 7.2-4.4 4 0 7.3 3.2 7.3 7.6 0 6.4-5.7 11.6-14.5 17.6z" fill="${heart}"/>
    <path class="flz-spark" d="M36.5 14.5l1 2.5 2.5 1-2.5 1-1 2.5-1-2.5-2.5-1 2.5-1z" fill="${spark}"/>
  </svg>`;
}

/** Wordmark: «cupii» con los dos puntos de las íes unidos por el arco de la flecha (ADN actual, se conserva). */
export function wordmark(size = 40, color = 'currentColor', dots = ['var(--primary)', 'var(--accent)']) {
  const h = size;
  return `<span class="wm" style="font-size:${h}px;color:${color}" aria-label="cupii"><span aria-hidden="true">cup</span><span class="wm-ii" aria-hidden="true">ıı<svg viewBox="0 0 40 24" class="wm-arc"><path d="M7 19C10 6 30 6 33 19" fill="none" stroke="${dots[0]}" stroke-width="3" stroke-linecap="round" stroke-dasharray="1 5.5"/><circle cx="7" cy="19" r="4.2" fill="${dots[0]}"/><circle cx="33" cy="19" r="4.2" fill="${dots[1]}"/></svg></span></span>`;
}
