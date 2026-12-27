// Datos del prototipo. Identidades FICTICIAS del catálogo de demo de cupii
// (apps/mobile/src/data/mock/catalog) con sus fotos sintéticas (apps/mobile/assets/demo-photos).
// Nada de esto llega a la app ni a la API.

const P = (id, n, x, y) => ({ src: `photos/${id}/0${n}.webp`, x, y });

export const people = {
  lucia: { name: 'Lucía', age: 29, city: 'Valencia', hood: 'Ruzafa', job: 'Diseñadora de producto', tagline: 'Dibujo en terrazas y compro fruta que luego no sé cocinar.', interests: ['Senderismo', 'Ilustración', 'Fotografía', 'Cocina de mercado', 'Cine independiente', 'Playa'], prompts: [['Mi domingo perfecto es…', 'Mercado, vermut sin prisa y dibujar en la terraza hasta que se va la luz.'], ['Algo que siempre me hace reír…', 'Los carteles mal traducidos de los bares. Tengo una colección en el móvil.']], photos: [P('lucia', 1, 0.55, 0.35), P('lucia', 2, 0.45, 0.23), P('lucia', 3, 0.51, 0.33)] },
  hugo: { name: 'Hugo', age: 31, city: 'Valencia', hood: 'Benimaclet', job: 'Cocinero', tagline: 'Cocino lo que encuentro en el mercado y camino lo que me dejan.', interests: ['Cocina de mercado', 'Senderismo', 'Cine independiente', 'Pádel', 'Playa'], prompts: [['Mi cita ideal sería…', 'Elegir juntos qué comprar en el mercado y cocinarlo sin receta.'], ['Algo que siempre me hace reír…', 'Mi perro intentando entender el pádel.']], photos: [P('hugo', 1, 0.44, 0.29), P('hugo', 2, 0.43, 0.14), P('hugo', 3, 0.64, 0.24)] },
  irene: { name: 'Irene', age: 28, city: 'Madrid', hood: 'Retiro', job: 'Logopeda', tagline: 'Patines en el Retiro y música en directo.', interests: ['Patinaje', 'Senderismo', 'Música en directo', 'Cocina de mercado', 'Fotografía'], prompts: [['Mi domingo perfecto es…', 'Patines por el Retiro, vermut en un mercado y concierto por la tarde.'], ['Algo que siempre me hace reír…', 'Mis caídas patinando: las cuento mejor de lo que las sufro.']], photos: [P('irene', 1, 0.55, 0.29), P('irene', 2, 0.5, 0.14)] },
  diego: { name: 'Diego', age: 33, city: 'Madrid', hood: 'Lavapiés', job: 'Cocinero', tagline: 'Del mercado a la mesa y de la mesa a la sierra.', interests: ['Cocina de mercado', 'Senderismo', 'Música en directo', 'Libros', 'Ciclismo'], prompts: [['Mi domingo perfecto es…', 'Ruta por La Pedriza, cocinar con lo que traigamos y vinilos por la tarde.'], ['Algo que siempre me hace reír…', 'Los camareros que me explican cómo se hace lo que yo mismo he cocinado.']], photos: [P('diego', 1, 0.46, 0.28), P('diego', 2, 0.47, 0.16), P('diego', 3, 0.46, 0.19)] },
  rocio: { name: 'Rocío', age: 25, city: 'Sevilla', hood: 'Triana', job: 'Profesora de baile', tagline: 'Taconeo en el estudio y bici hasta la playa.', interests: ['Baile', 'Flamenco', 'Ciclismo', 'Playa', 'Cerámica', 'Música en directo'], prompts: [['La mejor forma de conquistarme es…', 'Con constancia: un mensaje cada semana me convence más que veinte el primer día.']], photos: [P('rocio', 1, 0.46, 0.34), P('rocio', 2, 0.55, 0.24), P('rocio', 3, 0.48, 0.35)] },
  alvaro: { name: 'Álvaro', age: 27, city: 'Sevilla', hood: 'Nervión', job: 'Fisioterapeuta deportivo', tagline: 'Gravel entre olivos y guitarra en el sofá.', interests: ['Ciclismo', 'Guitarra', 'Música en directo', 'Fútbol', 'Podcasts'], prompts: [['Mi cita ideal sería…', 'Un paseo largo con helado y sin mirar el móvil.']], photos: [P('alvaro', 1, 0.53, 0.33), P('alvaro', 2, 0.45, 0.14), P('alvaro', 3, 0.47, 0.26)] },
  nuria: { name: 'Nuria', age: 29, city: 'Madrid', hood: 'Malasaña', job: 'Fisioterapeuta', tagline: 'Yoga al amanecer, café de especialidad y paseos por el barrio.', interests: ['Yoga', 'Senderismo', 'Libros', 'Café de especialidad', 'Paseos por la ciudad', 'Juegos de mesa'], prompts: [['Podría pasar horas hablando de…', 'De rutinas de sueño, de por qué el hummus siempre es mejor casero y de montañas.'], ['Una cosa que deberías saber de mí…', 'Me levanto a las 6:30 incluso sin despertador. No me lo tengas en cuenta.']], photos: [P('nuria', 1, 0.49, 0.37), P('nuria', 2, 0.5, 0.31), P('nuria', 3, 0.49, 0.27)] },
  javier: { name: 'Javier', age: 42, city: 'Madrid', hood: 'Chamberí', job: 'Archivero', tagline: 'Entre papeles viejos, buenas novelas y paseos junto al mar.', interests: ['Libros', 'Cine independiente', 'Viajar', 'Museos', 'Juegos de mesa', 'Paseos por la playa'], prompts: [['Algo que siempre me hace reír…', 'Los errores de catalogación: una vez archivé «Gato» entre las actas de 1952.']], photos: [P('javier', 1, 0.48, 0.23), P('javier', 2, 0.46, 0.17)] },
  marcos: { name: 'Marcos', age: 33, city: 'Madrid', hood: 'Prosperidad', job: 'Analista de datos', tagline: 'Pizza casera, juegos de mesa y mucho café.', interests: ['Cocina de mercado', 'Juegos de mesa', 'Cine independiente', 'Café de especialidad', 'Videojuegos', 'Senderismo'], prompts: [['Mi domingo perfecto es…', 'Masa madre en reposo, partida de mesa y película por la tarde.'], ['Algo que siempre me hace reír…', 'Que mi pizza «casi perfecta» siga sin tener un nombre digno.']], photos: [P('marcos', 1, 0.56, 0.26), P('marcos', 2, 0.54, 0.22)] },
  sara: { name: 'Sara', age: 35, city: 'Madrid', hood: 'La Latina', job: 'Ceramista', tagline: 'Barro en las manos y café en el balcón.', interests: ['Cerámica', 'Café de especialidad', 'Libros', 'Cine independiente', 'Jardinería'], prompts: [['Mi domingo perfecto es…', 'Café en el balcón, un rato en el torno y una película por la noche.'], ['Podría pasar horas hablando de…', 'De esmaltes que salen distintos a lo previsto, de libros y de plantas rebeldes.']], photos: [P('sara', 1, 0.53, 0.33), P('sara', 2, 0.45, 0.22)] },
};

/** La persona usuaria de la demo (perfil ficticio con las fotos de Marcos). */
export const me = { ...people.marcos, name: 'Alex', id: 'marcos' };

/** Ronda de Cupido: parejas candidatas reales de la demo. */
export const pairs = [
  ['lucia', 'hugo'],
  ['irene', 'diego'],
  ['rocio', 'alvaro'],
  ['sara', 'javier'],
  ['nuria', 'diego'],
];

/** «Para ti»: personas que la comunidad recomienda a Alex. `cupids` = Cupidos que dijeron «¡Flechazo!». */
export const forYou = [
  { id: 'nuria', cupids: 9, signed: ['Marta', 'Pablo'], reason: 'Os gusta el senderismo, los libros y el café de especialidad.' },
  { id: 'sara', cupids: 7, signed: ['Inés'], reason: 'Os gusta el cine independiente y el café de especialidad.' },
  { id: 'irene', cupids: 5, signed: [], reason: 'Os gusta la cocina de mercado y el senderismo.' },
];

export const common = (a, b) => people[a].interests.filter((i) => people[b].interests.includes(i));

export const cupidProfile = {
  level: 2, levelName: 'Cupido en prácticas', next: 'Cupido certero',
  progress: 0.62, connections: 2, rounds: 6, alias: 'Cupido Lince',
  badges: [
    { id: 'first', name: 'Primera ronda', icon: 'spark' },
    { id: 'eye', name: 'Buen ojo', icon: 'eye' },
    { id: 'team', name: 'Cupido de equipo', icon: 'users' },
  ],
  team: ['Marta', 'Pablo', 'Inés'],
};

export const notifications = [
  { id: 1, group: 'Hoy', icon: 'link', title: 'Tienes una nueva conexión', body: 'Nuria y tú os habéis dicho «Me interesa».', time: 'hace 5 min', unread: true, go: 'match' },
  { id: 2, group: 'Hoy', icon: 'chat', title: 'Mensaje nuevo', body: 'Tienes un mensaje en una conversación.', time: 'hace 12 min', unread: true, go: 'chat' },
  { id: 3, group: 'Hoy', icon: 'spark', title: 'Nueva recomendación', body: 'La comunidad cree que podríais encajar. Míralo en «Para ti».', time: '10:24', unread: true, go: 'parati' },
  { id: 4, group: 'Esta semana', icon: 'trophy', title: 'Tu impacto de ayer', body: 'Una pareja que respaldaste ha conectado.', time: 'ayer', unread: false, go: 'tu' },
  { id: 5, group: 'Esta semana', icon: 'badge', title: 'Insignia nueva: «Buen ojo»', body: 'Tus Flechazos están dando resultados.', time: 'mar', unread: false, go: 'tu' },
  { id: 6, group: 'Esta semana', icon: 'users', title: 'Inés se ha unido a tu equipo', body: 'Ya sois 3 Cupidos ayudándote.', time: 'lun', unread: false, go: 'invitar' },
];

export const icebreakers = (id) => {
  const c = common('marcos', id);
  const first = c[0] ?? 'el café';
  return [
    `¿Tu ruta favorita de ${first.toLowerCase() === 'senderismo' ? 'senderismo' : first.toLowerCase()} cerca de Madrid?`,
    'Si mañana libras, ¿plan de mañana o de tarde?',
    `Pregunta seria: ¿qué juego de mesa nos enfrentaría?`,
  ];
};
