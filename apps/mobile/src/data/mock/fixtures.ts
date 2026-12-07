import type {
  CandidatePair,
  PortraitSpec,
  PublicProfile,
  Recommendation,
  RelationshipIntent,
  UserSummary,
} from '@/domain';

// Todas las personas de este archivo son ficticias (datos sintéticos de desarrollo).
// Solo las usan los repositorios mock; nunca deben llegar a producción.

const Q = {
  sunday: 'Mi domingo perfecto es…',
  laugh: 'Algo que siempre me hace reír…',
  trip: 'Mi próximo viaje sería…',
  date: 'Mi cita ideal…',
  value: 'Algo que valoro especialmente en una persona…',
  teach: 'Me encantaría que me enseñaras…',
} as const;

type Hair = PortraitSpec['hair'];
type Accessory = PortraitSpec['accessory'];

interface Look {
  skin: number;
  hair: Hair;
  hairColor: number;
  accessory: Accessory;
  outfits: [number, number, number?];
  backdrops: [number, number, number?];
}

interface Seed {
  id: string;
  name: string;
  age: number;
  city: string;
  occupation: string;
  tagline: string;
  bio: string;
  interests: string[];
  lifestyle: string[];
  goals: string[];
  intent: RelationshipIntent;
  lookingFor: string;
  idealPlan: string;
  prompts: [[string, string], [string, string], [string, string]];
  look: Look;
  avatarSeed: number;
  distanceKm?: number;
}

function portraits(seed: number, look: Look): PortraitSpec[] {
  const count = look.backdrops.filter((b) => b !== undefined).length;
  return Array.from({ length: count }, (_, i) => ({
    seed: seed + i,
    skin: look.skin,
    hair: look.hair,
    hairColor: look.hairColor,
    outfit: look.outfits[i] ?? look.outfits[0],
    accessory: look.accessory,
    backdrop: look.backdrops[i] ?? 0,
  }));
}

function person(s: Seed): PublicProfile {
  return {
    id: s.id,
    displayName: s.name,
    age: s.age,
    city: s.city,
    distanceKm: s.distanceKm,
    occupation: s.occupation,
    tagline: s.tagline,
    bio: s.bio,
    interests: s.interests,
    lifestyle: s.lifestyle,
    goals: s.goals,
    relationshipIntent: s.intent,
    lookingFor: s.lookingFor,
    idealPlan: s.idealPlan,
    prompts: s.prompts.map(([question, answer], i) => ({
      id: `${s.id}-q${i + 1}`,
      question,
      answer,
    })),
    portraits: portraits(s.avatarSeed * 10, s.look),
    avatarSeed: s.avatarSeed,
    isSynthetic: true,
  };
}

const intersect = (a: readonly string[], b: readonly string[]): string[] =>
  a.filter((x) => b.includes(x));

function pair(
  id: string,
  first: PublicProfile,
  second: PublicProfile,
  distanceBetweenKm: number,
  affinityHints: string[],
): CandidatePair {
  return {
    id,
    first,
    second,
    distanceBetweenKm,
    sharedInterests: intersect(first.interests, second.interests),
    affinityHints,
  };
}

// ---------------------------------------------------------------------------
// Parejas candidatas (Cupido)
// ---------------------------------------------------------------------------

const lucia = person({
  id: 'lucia',
  name: 'Lucía Ferrán',
  age: 29,
  city: 'Valencia (Ruzafa)',
  occupation: 'Diseñadora de producto',
  tagline: 'Bocetos, mercado de Ruzafa y cero prisa por llegar.',
  bio: 'Diseño interfaces de día y dibujo en cuadernos de noche. Los domingos los reparto entre el mercado y alguna ruta corta por la costa.',
  interests: ['Senderismo', 'Ilustración', 'Cocina de mercado', 'Cine independiente', 'Playa'],
  lifestyle: ['Madrugadora', 'Vegetariana', 'Sin coche'],
  goals: ['Vivir cerca del mar', 'Proyecto propio'],
  intent: 'long_term_open',
  lookingFor: 'Alguien curioso, con quien compartir planes tranquilos y buena mesa.',
  idealPlan: 'Mercado por la mañana, paella casera y cine en versión original.',
  prompts: [
    [Q.sunday, 'Mercado, vermut sin prisa y dibujar en la terraza hasta que se va la luz.'],
    [Q.laugh, 'Los carteles mal traducidos de los bares. Tengo una colección en el móvil.'],
    [Q.value, 'Que sepa escuchar y que no tenga miedo a decir «no lo sé».'],
  ],
  look: {
    skin: 1,
    hair: 'wavy',
    hairColor: 2,
    accessory: 'earrings',
    outfits: [2, 4, 1],
    backdrops: [1, 3, 5],
  },
  avatarSeed: 3,
  distanceKm: 4,
});

const hugo = person({
  id: 'hugo',
  name: 'Hugo Salinas',
  age: 31,
  city: 'Valencia (Benimaclet)',
  occupation: 'Cocinero',
  tagline: 'Cocino lo que encuentro en el mercado y camino lo que me dejan.',
  bio: 'Trabajo en un restaurante pequeño del barrio y en mi día libre busco rutas por el Turia o la sierra Calderona. Me gusta que los planes salgan sobre la marcha.',
  interests: ['Cocina de mercado', 'Senderismo', 'Cine independiente', 'Ciclismo', 'Playa'],
  lifestyle: ['Madrugador', 'Sin coche'],
  goals: ['Vivir cerca del mar', 'Abrir mi propio local'],
  intent: 'long_term_open',
  lookingFor: 'Una persona con la que cocinar, perderse por el campo y reírse mucho.',
  idealPlan: 'Ruta por la Calderona y comida improvisada con lo que llevemos en la mochila.',
  prompts: [
    [Q.sunday, 'Bici hasta la playa, arroz al horno y una peli que nadie haya oído nombrar.'],
    [Q.date, 'Elegir juntos qué comprar en el mercado y cocinarlo sin receta.'],
    [Q.teach, 'A dibujar algo más que monigotes. Prometo ser un alumno aplicado.'],
  ],
  look: {
    skin: 2,
    hair: 'short',
    hairColor: 1,
    accessory: 'none',
    outfits: [0, 3],
    backdrops: [2, 4],
  },
  avatarSeed: 7,
  distanceKm: 4,
});

const mateo = person({
  id: 'mateo',
  name: 'Mateo Arriaga',
  age: 32,
  city: 'Bilbao',
  occupation: 'Ingeniero de sonido',
  tagline: 'Conciertos pequeños, rutas en bici y buen café.',
  bio: 'Grabo bandas locales y me escapo en bici cuando el cielo lo permite. Prefiero una sala de 100 personas a un estadio.',
  interests: ['Música en directo', 'Ciclismo', 'Cocina de mercado', 'Libros', 'Montaña'],
  lifestyle: ['Trasnochador', 'Deportista habitual'],
  goals: ['Viajar un año entero', 'Proyecto propio'],
  intent: 'long_term',
  lookingFor: 'Una relación estable con alguien que disfrute de la música y los domingos largos.',
  idealPlan: 'Pintxos, un concierto en una sala pequeña y paseo por la ría.',
  prompts: [
    [Q.sunday, 'Café largo, ruta en bici por la ría y vinilos hasta la hora de cenar.'],
    [Q.trip, 'Un mes recorriendo Escocia con una furgoneta y una lista de pubs con música.'],
    [Q.value, 'La constancia y el humor en los días malos.'],
  ],
  look: {
    skin: 1,
    hair: 'curly',
    hairColor: 0,
    accessory: 'glasses',
    outfits: [5, 2],
    backdrops: [0, 2],
  },
  avatarSeed: 11,
  distanceKm: 9,
});

const unai = person({
  id: 'unai',
  name: 'Unai Zubiri',
  age: 34,
  city: 'Getxo',
  occupation: 'Profesor de secundaria',
  tagline: 'Historia por las mañanas, monte y música por las tardes.',
  bio: 'Doy clase de Historia y los fines de semana subo al monte con un termo de café. Toco la guitarra regular, pero con ganas.',
  interests: ['Música en directo', 'Montaña', 'Libros', 'Ciclismo', 'Cine independiente'],
  lifestyle: ['Madrugador', 'Deportista habitual'],
  goals: ['Viajar un año entero', 'Comprar una casa con huerto'],
  intent: 'long_term',
  lookingFor: 'Alguien con quien construir algo estable, sin dejar de salir al monte.',
  idealPlan: 'Subir a un mirador, comer en una sidrería y acabar en un concierto.',
  prompts: [
    [Q.sunday, 'Salir temprano al monte, comer en un bar de pueblo y siesta con un libro.'],
    [Q.laugh, 'Mis alumnos intentando explicarme memes que yo ya había olvidado.'],
    [Q.teach, 'A tocar algo con ritmo; yo pongo la guitarra, tú la paciencia.'],
  ],
  look: {
    skin: 0,
    hair: 'buzz',
    hairColor: 1,
    accessory: 'none',
    outfits: [1, 4, 3],
    backdrops: [3, 1, 5],
  },
  avatarSeed: 14,
  distanceKm: 9,
});

const carmen = person({
  id: 'carmen',
  name: 'Carmen Olmedo',
  age: 33,
  city: 'Madrid (Lavapiés)',
  occupation: 'Periodista cultural',
  tagline: 'Entre estrenos de teatro, libros y vermut de domingo.',
  bio: 'Escribo sobre teatro y cine y siempre llevo un libro en el bolso. Vivo en Lavapiés y me encanta que mi barrio nunca esté en silencio.',
  interests: ['Teatro', 'Libros', 'Cine independiente', 'Cocina de mercado', 'Viajar'],
  lifestyle: ['Trasnochadora', 'Sin coche'],
  goals: ['Publicar un libro', 'Viajar por Latinoamérica'],
  intent: 'long_term_open',
  lookingFor: 'Una persona con conversación, con ganas de planes culturales y de cocinar en casa.',
  idealPlan: 'Función de teatro, cena en una taberna y paseo de vuelta a casa.',
  prompts: [
    [Q.sunday, 'Rastro por la mañana, vermut al sol y una novela en el sofá por la tarde.'],
    [Q.date, 'Una obra pequeña de teatro y luego discutir el final con unas bravas.'],
    [Q.value, 'La curiosidad: que pregunte más de lo que afirma.'],
  ],
  look: {
    skin: 2,
    hair: 'bob',
    hairColor: 0,
    accessory: 'glasses',
    outfits: [3, 0],
    backdrops: [4, 1],
  },
  avatarSeed: 5,
  distanceKm: 5,
});

const irene = person({
  id: 'irene',
  name: 'Irene Valdés',
  age: 31,
  city: 'Madrid (Chamberí)',
  occupation: 'Arquitecta técnica',
  tagline: 'Planos de día, cine de autor y tortilla de noche.',
  bio: 'Reformo viviendas y colecciono entradas de cine. En casa soy más de cocinar para amigos que de salir de fiesta.',
  interests: ['Cine independiente', 'Cocina de mercado', 'Viajar', 'Yoga', 'Museos'],
  lifestyle: ['Madrugadora', 'Sin coche'],
  goals: ['Viajar por Latinoamérica', 'Mudarme a una casa con terraza'],
  intent: 'long_term_open',
  lookingFor: 'Alguien cariñosa y con sentido del humor, sin prisas pero con ganas.',
  idealPlan: 'Exposición temprana, comer en casa con amigas y sesión doble de cine.',
  prompts: [
    [Q.sunday, 'Yoga al amanecer, museo vacío y cena larga con gente que quiero.'],
    [Q.trip, 'Oaxaca, para comer en los mercados y visitar todos los talleres de cerámica.'],
    [Q.teach, 'A hacer tortilla jugosa; llevo años intentándolo sin éxito.'],
  ],
  look: {
    skin: 1,
    hair: 'bun',
    hairColor: 3,
    accessory: 'earrings',
    outfits: [1, 4],
    backdrops: [5, 2],
  },
  avatarSeed: 8,
  distanceKm: 5,
});

const rocio = person({
  id: 'rocio',
  name: 'Rocío Candela',
  age: 27,
  city: 'Sevilla (Triana)',
  occupation: 'Fisioterapeuta',
  tagline: 'Flamenco de peña, naranjos y bici por el río.',
  bio: 'Trato lesiones de bailaoras y corredores. Cuando salgo del trabajo me gusta pedalear junto al Guadalquivir y acabar en alguna peña.',
  interests: ['Flamenco', 'Ciclismo', 'Playa', 'Cocina de mercado', 'Series'],
  lifestyle: ['Deportista habitual', 'Sociable'],
  goals: ['Abrir mi propia consulta', 'Vivir cerca del mar'],
  intent: 'long_term_open',
  lookingFor: 'Alguien alegre, activo y con ganas de conocerme sin etiquetas.',
  idealPlan: 'Bici por el río, tapas en Triana y una peña de flamenco.',
  prompts: [
    [Q.sunday, 'Churros, playa en Cádiz si hay suerte y siesta sin remordimientos.'],
    [Q.laugh, 'Mi abuela narrando cualquier partido como si fuera una novela.'],
    [Q.date, 'Paseo en bici, tapas de pie y acabar escuchando flamenco en directo.'],
  ],
  look: {
    skin: 2,
    hair: 'long',
    hairColor: 0,
    accessory: 'earrings',
    outfits: [0, 2],
    backdrops: [3, 0],
  },
  avatarSeed: 2,
  distanceKm: 3,
});

const alvaro = person({
  id: 'alvaro',
  name: 'Álvaro Pineda',
  age: 29,
  city: 'Sevilla (Nervión)',
  occupation: 'Técnico de laboratorio',
  tagline: 'Ciencia entre semana y flamenco en cuanto puedo.',
  bio: 'Analizo muestras de agua y los viernes me pierdo en alguna peña. Soy de planes sencillos y conversaciones largas.',
  interests: ['Flamenco', 'Ciclismo', 'Series', 'Cocina de mercado', 'Fotografía'],
  lifestyle: ['Deportista habitual', 'Sociable'],
  goals: ['Vivir cerca del mar', 'Aprender a bailar sevillanas'],
  intent: 'long_term_open',
  lookingFor: 'Una persona alegre con quien compartir bici, tapas y buena música.',
  idealPlan: 'Pedalear por el Guadalquivir y rematar con tapas y guitarra.',
  prompts: [
    [Q.sunday, 'Bici, mercado de Triana y una serie larga cuando cae el sol.'],
    [Q.teach, 'A bailar sevillanas sin pisarme; tengo mucha voluntad y poco compás.'],
    [Q.laugh, 'Los vídeos de gatos cayéndose de la nevera. Siempre.'],
  ],
  look: {
    skin: 3,
    hair: 'wavy',
    hairColor: 0,
    accessory: 'none',
    outfits: [4, 1],
    backdrops: [2, 5],
  },
  avatarSeed: 12,
  distanceKm: 3,
});

const jordi = person({
  id: 'jordi',
  name: 'Jordi Casals',
  age: 36,
  city: 'Barcelona (Gràcia)',
  occupation: 'Editor',
  tagline: 'Libros, buen café y escapadas en tren al Pirineo.',
  bio: 'Edito ensayo y narrativa y camino mucho por Collserola. Me gusta cocinar para pocos y viajar en tren.',
  interests: ['Libros', 'Senderismo', 'Cocina de mercado', 'Viajar', 'Jazz'],
  lifestyle: ['Madrugador', 'Sin coche'],
  goals: ['Comprar una casa con huerto', 'Viajar por Latinoamérica'],
  intent: 'long_term',
  lookingFor: 'Una relación estable con alguien curiosa y tranquila.',
  idealPlan: 'Tren al Pirineo, ruta corta, comida de pueblo y un libro compartido.',
  prompts: [
    [Q.sunday, 'Mercado de Gràcia, ruta por Collserola y cocinar con jazz de fondo.'],
    [Q.trip, 'Un viaje en tren por los Balcanes, sin reservas hechas.'],
    [Q.value, 'La amabilidad con quien no puede devolverte nada.'],
  ],
  look: {
    skin: 1,
    hair: 'short',
    hairColor: 2,
    accessory: 'glasses',
    outfits: [5, 0, 2],
    backdrops: [0, 4, 3],
  },
  avatarSeed: 9,
  distanceKm: 18,
});

const marta = person({
  id: 'marta',
  name: 'Marta Vilaseca',
  age: 34,
  city: 'Sant Cugat del Vallès',
  occupation: 'Bióloga',
  tagline: 'Naturaleza, libros de ensayo y mesa larga con amigos.',
  bio: 'Estudio ecosistemas de ribera y hago senderismo casi cada fin de semana. Me gusta cocinar con producto de temporada y las sobremesas largas.',
  interests: ['Senderismo', 'Libros', 'Cocina de mercado', 'Jazz', 'Fotografía'],
  lifestyle: ['Madrugadora', 'Vegetariana'],
  goals: ['Comprar una casa con huerto', 'Cambiar de trabajo hacia la divulgación'],
  intent: 'long_term',
  lookingFor: 'Una persona serena y con ganas de proyectos a largo plazo.',
  idealPlan: 'Senderismo por la sierra de Collserola, comida casera y jazz en vinilo.',
  prompts: [
    [Q.sunday, 'Ruta temprano, comer con mis amigos en casa y leer hasta quedarme dormida.'],
    [Q.laugh, 'Mi sobrino confundiendo a los pájaros con aviones.'],
    [Q.teach, 'Fotografía de naturaleza: tengo mil fotos de pájaros borrosos.'],
  ],
  look: {
    skin: 0,
    hair: 'bob',
    hairColor: 2,
    accessory: 'none',
    outfits: [2, 3],
    backdrops: [1, 5],
  },
  avatarSeed: 6,
  distanceKm: 18,
});

const noa = person({
  id: 'noa',
  name: 'Noa Benítez',
  age: 26,
  city: 'Granada (Albaicín)',
  occupation: 'Doctoranda en lingüística',
  tagline: 'Té moruno, mirador al atardecer y teorías sobre palabras.',
  bio: 'Investigo cómo hablamos y vivo en el Albaicín. Me gusta caminar sin rumbo y descubrir terrazas con vistas.',
  interests: ['Libros', 'Fotografía', 'Senderismo', 'Viajar', 'Cine independiente'],
  lifestyle: ['Trasnochadora', 'Sin coche'],
  goals: ['Terminar la tesis', 'Viajar por Latinoamérica'],
  intent: 'figuring_out',
  lookingFor: 'Alguien paciente con quien explorar qué quiero, sin presión.',
  idealPlan: 'Atardecer en un mirador, té y conversación hasta que se haga de noche.',
  prompts: [
    [Q.sunday, 'Subir a Sierra Nevada si hay buen día o perderme en una librería de viejo.'],
    [Q.laugh, 'Cómo cada región tiene su propia palabra para lo mismo.'],
    [Q.trip, 'Buenos Aires, para recorrer librerías y escuchar el voseo en directo.'],
  ],
  look: {
    skin: 3,
    hair: 'curly',
    hairColor: 0,
    accessory: 'glasses',
    outfits: [1, 5],
    backdrops: [4, 0],
  },
  avatarSeed: 1,
  distanceKm: 2,
});

const elena = person({
  id: 'elena',
  name: 'Elena Quirós',
  age: 28,
  city: 'Granada (Realejo)',
  occupation: 'Fotógrafa freelance',
  tagline: 'Luz de tarde, cámara siempre a mano y rutas sin prisa.',
  bio: 'Fotografío bodas y paisaje y paso mucho tiempo esperando la luz perfecta. Me encanta andar por la sierra con la cámara.',
  interests: ['Fotografía', 'Senderismo', 'Libros', 'Viajar', 'Música en directo'],
  lifestyle: ['Madrugadora', 'Sin coche'],
  goals: ['Exponer mi propio trabajo', 'Viajar por Latinoamérica'],
  intent: 'long_term_open',
  lookingFor: 'Una persona tranquila con ganas de compartir viajes y atardeceres.',
  idealPlan: 'Subir a un mirador a la hora azul, cenar tapas y comentar fotos.',
  prompts: [
    [
      Q.sunday,
      'Amanecer en la sierra, café en el termo y dormir la siesta sin cargo de conciencia.',
    ],
    [Q.date, 'Perseguir juntas la hora dorada con la cámara y cenar tapas después.'],
    [Q.value, 'La capacidad de asombrarse con cosas pequeñas.'],
  ],
  look: {
    skin: 1,
    hair: 'long',
    hairColor: 3,
    accessory: 'none',
    outfits: [4, 2],
    backdrops: [5, 3],
  },
  avatarSeed: 4,
  distanceKm: 2,
});

const dani = person({
  id: 'dani',
  name: 'Dani Cortés',
  age: 30,
  city: 'Málaga (Centro)',
  occupation: 'Desarrollador web',
  tagline: 'Código por la mañana, mar por la tarde.',
  bio: 'Trabajo en remoto desde el centro de Málaga y salgo a nadar al terminar. Me gusta la gente con humor y poca prisa.',
  interests: ['Playa', 'Series', 'Cocina de mercado', 'Ciclismo', 'Música en directo'],
  lifestyle: ['Deportista habitual', 'Sociable'],
  goals: ['Vivir cerca del mar', 'Aprender a cocinar mejor'],
  intent: 'short_term_open',
  lookingFor: 'Conocer a alguien con buen rollo y ver adónde nos lleva.',
  idealPlan: 'Nadar en la Malagueta y cenar espetos mirando el mar.',
  prompts: [
    [Q.sunday, 'Baño temprano, espetos y partida a juegos de mesa con amigos.'],
    [Q.laugh, 'Los comentarios de mi gato cuando trabajo en remoto.'],
    [Q.teach, 'A hacer un buen sofrito. Lo mío se queda en cebolla quemada.'],
  ],
  look: {
    skin: 2,
    hair: 'short',
    hairColor: 0,
    accessory: 'cap',
    outfits: [3, 1],
    backdrops: [3, 0],
  },
  avatarSeed: 10,
  distanceKm: 7,
});

const raul = person({
  id: 'raul',
  name: 'Raúl Machado',
  age: 33,
  city: 'Torremolinos',
  occupation: 'Monitor de vela',
  tagline: 'Salitre, música en directo y planes sin reloj.',
  bio: 'Enseño a navegar a niños y adultos. Los fines de semana busco conciertos de verano y un buen sitio para cenar pescado.',
  interests: ['Playa', 'Música en directo', 'Series', 'Cocina de mercado', 'Viajar'],
  lifestyle: ['Deportista habitual', 'Madrugador'],
  goals: ['Vivir cerca del mar', 'Viajar un año entero'],
  intent: 'long_term_open',
  lookingFor: 'Alguien con quien reír y compartir planes de mar, sin prisa.',
  idealPlan: 'Salir en velero al atardecer y cenar pescado en un chiringuito.',
  prompts: [
    [Q.sunday, 'Navegar por la mañana y concierto en un chiringuito por la tarde.'],
    [Q.trip, 'Un mes en las islas griegas viajando en ferry, sin plan fijo.'],
    [Q.value, 'La generosidad y que se pueda hablar de todo.'],
  ],
  look: {
    skin: 2,
    hair: 'wavy',
    hairColor: 1,
    accessory: 'none',
    outfits: [0, 5],
    backdrops: [2, 4],
  },
  avatarSeed: 13,
  distanceKm: 7,
});

const pilar = person({
  id: 'pilar',
  name: 'Pilar Ibáñez',
  age: 38,
  city: 'Zaragoza (Delicias)',
  occupation: 'Veterinaria',
  tagline: 'Perros, Pirineo y vino del Somontano.',
  bio: 'Tengo un perro rescatado y una furgoneta pequeña para escaparme a los valles. Cocino sin recetas y comparto sin medida.',
  interests: ['Perros', 'Senderismo', 'Montaña', 'Cocina de mercado', 'Libros'],
  lifestyle: ['Madrugadora', 'Tiene mascota'],
  goals: ['Comprar una casa con huerto', 'Formar una familia'],
  intent: 'long_term',
  lookingFor: 'Una persona honesta con ganas de formar un hogar tranquilo.',
  idealPlan: 'Ruta con el perro por el Moncayo y comida de pueblo.',
  prompts: [
    [Q.sunday, 'Subir al Moncayo con mi perra, bocata en la cima y libro en la furgo.'],
    [Q.laugh, 'Mi perra intentando esconder un hueso del tamaño de su cabeza.'],
    [Q.value, 'La lealtad y que cuide de los animales.'],
  ],
  look: {
    skin: 1,
    hair: 'wavy',
    hairColor: 3,
    accessory: 'none',
    outfits: [2, 5],
    backdrops: [1, 2],
  },
  avatarSeed: 15,
  distanceKm: 6,
});

const sergio = person({
  id: 'sergio',
  name: 'Sergio Lacasa',
  age: 41,
  city: 'Zaragoza (Actur)',
  occupation: 'Guarda forestal',
  tagline: 'Monte, perro y cena sencilla con buena conversación.',
  bio: 'Paso la semana en el monte y los fines de semana en casa cocinando. Divorciado, con un hijo de visita los sábados alternos y mucha calma.',
  interests: ['Perros', 'Montaña', 'Senderismo', 'Cocina de mercado', 'Series'],
  lifestyle: ['Madrugador', 'Tiene mascota'],
  goals: ['Formar una familia', 'Comprar una casa con huerto'],
  intent: 'long_term',
  lookingFor: 'Compañía tranquila y sincera, con proyectos a largo plazo.',
  idealPlan: 'Rutas con el perro y cena sencilla en casa.',
  prompts: [
    [Q.sunday, 'Caminar con mi perro, cocinar legumbres y ver una serie sin prisas.'],
    [Q.date, 'Un paseo largo y una cena en casa con la música baja.'],
    [Q.value, 'La sinceridad y la paciencia con los niños.'],
  ],
  look: {
    skin: 1,
    hair: 'buzz',
    hairColor: 4,
    accessory: 'none',
    outfits: [1, 3],
    backdrops: [5, 1],
  },
  avatarSeed: 16,
  distanceKm: 6,
});

const brais = person({
  id: 'brais',
  name: 'Brais Taboada',
  age: 24,
  city: 'A Coruña',
  occupation: 'Camarero y DJ',
  tagline: 'Noches de sesión, surf cuando hay olas.',
  bio: 'Pincho música los viernes y surfeo en Riazor cuando el mar se porta. Vivo el día a día y no me gusta planear demasiado.',
  interests: ['Surf', 'Música electrónica', 'Videojuegos', 'Playa'],
  lifestyle: ['Trasnochador', 'Sociable'],
  goals: ['Vivir de la música'],
  intent: 'short_term_open',
  lookingFor: 'Pasarlo bien con alguien, sin planes muy fijos.',
  idealPlan: 'Surf al amanecer y una sesión de música por la noche.',
  prompts: [
    [Q.sunday, 'Dormir hasta tarde, surf si hay olas y videojuegos con amigos.'],
    [Q.laugh, 'Mis fracasos intentando hacer una tarta.'],
    [Q.trip, 'Portugal en furgoneta, siguiendo las olas.'],
  ],
  look: {
    skin: 0,
    hair: 'short',
    hairColor: 1,
    accessory: 'cap',
    outfits: [3, 5],
    backdrops: [0, 4],
  },
  avatarSeed: 17,
  distanceKm: 9,
});

const alba = person({
  id: 'alba',
  name: 'Alba Neira',
  age: 40,
  city: 'Oleiros',
  occupation: 'Notaria',
  tagline: 'Orden, lectura y una casa tranquila frente al mar.',
  bio: 'Disfruto del silencio, de las novelas históricas y de cenar pronto. Busco estabilidad y poca prisa por salir cada fin de semana.',
  interests: ['Libros', 'Jardinería', 'Cocina de mercado', 'Museos'],
  lifestyle: ['Madrugadora', 'Vegetariana'],
  goals: ['Formar una familia', 'Mudarme a una casa con jardín'],
  intent: 'long_term',
  lookingFor: 'Una relación estable y de proyectos compartidos.',
  idealPlan: 'Paseo por la costa, comida en casa y lectura compartida.',
  prompts: [
    [Q.sunday, 'Jardinería por la mañana, novela histórica por la tarde y cena temprano.'],
    [Q.value, 'La puntualidad y los compromisos claros.'],
    [Q.teach, 'A reconocer los pájaros por su canto.'],
  ],
  look: {
    skin: 0,
    hair: 'bob',
    hairColor: 4,
    accessory: 'glasses',
    outfits: [4, 2],
    backdrops: [1, 3],
  },
  avatarSeed: 18,
  distanceKm: 9,
});

const joana = person({
  id: 'joana',
  name: 'Joana Mas',
  age: 35,
  city: 'Palma (Santa Catalina)',
  occupation: 'Chef pastelera',
  tagline: 'Ensaimadas, calas desiertas y barcos pequeños.',
  bio: 'Llevo un obrador pequeño en Santa Catalina y escapo en kayak a las calas que aún quedan tranquilas. Me importa más la risa que el plan.',
  interests: ['Cocina de mercado', 'Kayak', 'Playa', 'Libros', 'Viajar'],
  lifestyle: ['Madrugadora', 'Sociable'],
  goals: ['Abrir mi propio local', 'Vivir cerca del mar'],
  intent: 'long_term_open',
  lookingFor: 'Alguien con sentido del humor y ganas de explorar la isla.',
  idealPlan: 'Kayak por una cala escondida y comida con pan recién hecho.',
  prompts: [
    [Q.sunday, 'Kayak por la mañana, mercado del Olivar y dulce casero por la tarde.'],
    [Q.laugh, 'Los turistas intentando pronunciar «ensaimada».'],
    [Q.date, 'Una cala escondida, pan y queso y cero cobertura.'],
  ],
  look: {
    skin: 1,
    hair: 'bun',
    hairColor: 1,
    accessory: 'earrings',
    outfits: [0, 3, 5],
    backdrops: [3, 2, 5],
  },
  avatarSeed: 19,
  distanceKm: 14,
});

const toni = person({
  id: 'toni',
  name: 'Toni Ferrer',
  age: 37,
  city: 'Llucmajor',
  occupation: 'Patrón de barco',
  tagline: 'Mar, cocina de barco y silencio compartido.',
  bio: 'Llevo excursiones en velero y vivo cerca del mar. Me gusta el kayak, los viajes largos y la gente que sabe esperar.',
  interests: ['Kayak', 'Playa', 'Cocina de mercado', 'Viajar', 'Fotografía'],
  lifestyle: ['Madrugador', 'Deportista habitual'],
  goals: ['Vivir cerca del mar', 'Viajar un año entero'],
  intent: 'long_term_open',
  lookingFor: 'Compañía con ganas de aventura tranquila y mucha conversación.',
  idealPlan: 'Salir en velero, fondear en una cala y cenar a bordo.',
  prompts: [
    [Q.sunday, 'Velero hasta una cala, paella en cubierta y siesta con el sonido del agua.'],
    [Q.trip, 'Dar la vuelta a Cerdeña en velero, sin prisa.'],
    [Q.teach, 'A sacar fotos decentes de atardeceres; yo pongo el barco.'],
  ],
  look: {
    skin: 2,
    hair: 'short',
    hairColor: 1,
    accessory: 'cap',
    outfits: [2, 0],
    backdrops: [3, 5],
  },
  avatarSeed: 20,
  distanceKm: 14,
});

const clara = person({
  id: 'clara',
  name: 'Clara Beltrán',
  age: 23,
  city: 'Valencia (Campanar)',
  occupation: 'Estudiante de Psicología',
  tagline: 'Amigos primero, ya veremos lo demás.',
  bio: 'Estoy terminando la carrera y aún no sé bien qué busco. Me gusta salir con amigas, bailar y los planes que salen de la nada.',
  interests: ['Baile', 'Series', 'Videojuegos', 'Playa'],
  lifestyle: ['Trasnochadora', 'Sociable'],
  goals: ['Terminar la carrera', 'Vivir una temporada en el extranjero'],
  intent: 'friends_first',
  lookingFor: 'Conocer gente nueva y ver si surge algo, sin etiquetas.',
  idealPlan: 'Playa con amigos, baile hasta tarde y churros de madrugada.',
  prompts: [
    [Q.sunday, 'Playa con amigas, baile en el chiringuito y churros de madrugada.'],
    [Q.laugh, 'Mi grupo de amigas intentando coordinar un plan.'],
    [Q.trip, 'Erasmus en Lisboa, con clases a medias y mucha tostada.'],
  ],
  look: {
    skin: 2,
    hair: 'long',
    hairColor: 2,
    accessory: 'earrings',
    outfits: [1, 4],
    backdrops: [4, 0],
  },
  avatarSeed: 21,
  distanceKm: 22,
});

const joaquin = person({
  id: 'joaquin',
  name: 'Joaquín Roselló',
  age: 45,
  city: 'Torrent',
  occupation: 'Contable',
  tagline: 'Tranquilo, casero y de rutinas largas.',
  bio: 'Llevo la contabilidad de varias empresas pequeñas y me encantan las tardes de jardín. Busco una relación estable y poco ruido.',
  interests: ['Jardinería', 'Ajedrez', 'Libros', 'Cocina de mercado'],
  lifestyle: ['Madrugador', 'Casero'],
  goals: ['Formar una familia', 'Comprar una casa con huerto'],
  intent: 'long_term',
  lookingFor: 'Una pareja estable con quien compartir una vida tranquila.',
  idealPlan: 'Tarde de jardín, cena en casa y partida de ajedrez.',
  prompts: [
    [Q.sunday, 'Jardín por la mañana, paella con la familia y un rato de ajedrez.'],
    [Q.value, 'La calma y la lealtad.'],
    [Q.teach, 'A bailar un pasodoble; mi asignatura pendiente.'],
  ],
  look: {
    skin: 1,
    hair: 'buzz',
    hairColor: 4,
    accessory: 'glasses',
    outfits: [5, 2],
    backdrops: [1, 5],
  },
  avatarSeed: 22,
  distanceKm: 22,
});

const sara = person({
  id: 'sara',
  name: 'Sara Montoya',
  age: 28,
  city: 'Madrid (Malasaña)',
  occupation: 'Ilustradora freelance',
  tagline: 'Acuarelas, vermut y ganas de probar sitios nuevos.',
  bio: 'Dibujo para editoriales y paso mucho tiempo en cafeterías con mi libreta. Me encanta descubrir restaurantes pequeños de barrio.',
  interests: ['Ilustración', 'Cocina de mercado', 'Cine independiente', 'Libros', 'Viajar'],
  lifestyle: ['Trasnochadora', 'Sin coche'],
  goals: ['Publicar un libro', 'Viajar por Latinoamérica'],
  intent: 'long_term_open',
  lookingFor: 'Alguien con quien explorar la ciudad y a quien le guste un buen plan casero.',
  idealPlan: 'Dibujar en una cafetería, comer en un sitio nuevo y cine.',
  prompts: [
    [Q.sunday, 'Rastro, vermut y dibujar en una terraza hasta que anochezca.'],
    [Q.date, 'Probar un restaurante que no conozcamos y luego una peli de barrio.'],
    [Q.teach, 'A hacer un buen café de filtro; yo te enseño a dibujar un perro.'],
  ],
  look: {
    skin: 1,
    hair: 'curly',
    hairColor: 2,
    accessory: 'none',
    outfits: [3, 0],
    backdrops: [5, 2],
  },
  avatarSeed: 23,
  distanceKm: 8,
});

const pablo = person({
  id: 'pablo',
  name: 'Pablo Giner',
  age: 30,
  city: 'Madrid (Arganzuela)',
  occupation: 'Ingeniero agrónomo',
  tagline: 'Del huerto urbano al cine de barrio.',
  bio: 'Trabajo con huertos urbanos y suelo salir de ruta cuando el tiempo lo permite. Cocino con lo que cae en la cesta del mercado.',
  interests: ['Cocina de mercado', 'Cine independiente', 'Libros', 'Senderismo', 'Jardinería'],
  lifestyle: ['Madrugador', 'Sin coche'],
  goals: ['Comprar una casa con huerto', 'Viajar por Latinoamérica'],
  intent: 'long_term_open',
  lookingFor: 'Una persona curiosa y con humor, con la que ir despacio.',
  idealPlan: 'Mercado, cocinar juntos y peli de autor en el cine de barrio.',
  prompts: [
    [Q.sunday, 'Huerto, cocinar con lo recogido y peli de autor al caer la tarde.'],
    [Q.laugh, 'Mis tomates, que siempre salen con formas absurdas.'],
    [Q.value, 'La paciencia y el sentido del humor.'],
  ],
  look: {
    skin: 2,
    hair: 'curly',
    hairColor: 1,
    accessory: 'glasses',
    outfits: [1, 4],
    backdrops: [2, 1],
  },
  avatarSeed: 24,
  distanceKm: 8,
});

export const pairs: CandidatePair[] = [
  pair('pair-1', lucia, hugo, 4, [
    'Los dos viven la cocina de mercado',
    'Mismas ganas de vivir cerca del mar',
    'Intención parecida: estable, sin prisa',
  ]),
  pair('pair-2', mateo, unai, 12, [
    'Música en directo y ciclismo en común',
    'Quieren un año entero viajando',
    'Ambos buscan una relación estable',
  ]),
  pair('pair-3', carmen, irene, 5, [
    'Cine independiente y cocina de mercado',
    'Sueñan con viajar por Latinoamérica',
  ]),
  pair('pair-4', rocio, alvaro, 3, [
    'Pasión compartida por el flamenco',
    'Ambos van en bici y son sociables',
    'Quieren vivir cerca del mar',
  ]),
  pair('pair-5', jordi, marta, 18, [
    'Senderismo y libros en común',
    'Los dos sueñan con una casa con huerto',
  ]),
  pair('pair-6', noa, elena, 2, [
    'Fotografía, senderismo y viajes',
    'Ambas quieren recorrer Latinoamérica',
  ]),
  pair('pair-7', dani, raul, 7, [
    'Mar, música en directo y series',
    'Les une el deporte y el buen rollo',
  ]),
  pair('pair-8', pilar, sergio, 6, [
    'Perro, monte y cocina sencilla',
    'Ambos buscan formar una familia',
  ]),
  pair('pair-9', joana, toni, 14, [
    'Kayak y playa en común',
    'Les une vivir cerca del mar',
    'Intención parecida: estable, sin prisa',
  ]),
  pair('pair-10', sara, pablo, 8, [
    'Cocina de mercado y cine independiente',
    'Mismo sueño de viajar por Latinoamérica',
  ]),
  // Pares deliberadamente más débiles (hacen que «No encajan» tenga sentido).
  pair('pair-11', brais, alba, 9, ['Pocos intereses en común']),
  pair('pair-12', clara, joaquin, 22, ['Ritmos y expectativas muy distintos']),
];

// ---------------------------------------------------------------------------
// Usuaria demo y recomendaciones («Para ti»)
// ---------------------------------------------------------------------------

export const me: UserSummary = {
  id: 'me',
  displayName: 'Ana Demo',
  age: 30,
  city: 'Madrid',
  bio: 'Perfil de ejemplo para la demo. Me gustan los planes sencillos, los libros y caminar por la sierra.',
  interests: ['Cocina de mercado', 'Senderismo', 'Cine independiente', 'Libros', 'Yoga', 'Viajar'],
  portrait: {
    seed: 300,
    skin: 2,
    hair: 'wavy',
    hairColor: 1,
    outfit: 3,
    accessory: 'none',
    backdrop: 2,
  },
  relationshipIntent: 'long_term_open',
  stats: { evaluations: 18, recommendationsReceived: 6, proposalsAccepted: 2 },
  isSynthetic: true,
};

const recProfiles = [
  person({
    id: 'rec-diego',
    name: 'Diego Lozano',
    age: 32,
    city: 'Madrid (Lavapiés)',
    occupation: 'Cocinero',
    tagline: 'Del mercado a la mesa y de la mesa a la sierra.',
    bio: 'Cocino en un bistró de barrio y los lunes me escapo a la sierra de Guadarrama. Busco a alguien con quien improvisar planes.',
    interests: ['Cocina de mercado', 'Senderismo', 'Música en directo', 'Libros'],
    lifestyle: ['Madrugador', 'Sin coche'],
    goals: ['Abrir mi propio local', 'Viajar un año entero'],
    intent: 'long_term_open',
    lookingFor: 'Alguien con quien compartir mesa, monte y conversación.',
    idealPlan: 'Ruta por la sierra y comida improvisada en un bar de pueblo.',
    prompts: [
      [Q.sunday, 'Ruta por La Pedriza, cocinar con lo que traigamos y vinilos por la tarde.'],
      [Q.laugh, 'Los camareros que me cuentan cómo cocinar lo que yo mismo he cocinado.'],
      [Q.teach, 'A leer más novela; yo cocino, tú me recomiendas libros.'],
    ],
    look: {
      skin: 2,
      hair: 'curly',
      hairColor: 0,
      accessory: 'none',
      outfits: [0, 3],
      backdrops: [2, 4],
    },
    avatarSeed: 31,
    distanceKm: 3,
  }),
  person({
    id: 'rec-nuria',
    name: 'Nuria Calvo',
    age: 29,
    city: 'Madrid (Chamberí)',
    occupation: 'Profesora de yoga',
    tagline: 'Respirar hondo, caminar lejos y leer bajo cualquier sombra.',
    bio: 'Doy clase de yoga y paso los fines de semana en la sierra o en una librería. Soy de conversaciones tranquilas y té con calma.',
    interests: ['Yoga', 'Libros', 'Senderismo', 'Viajar', 'Cocina de mercado'],
    lifestyle: ['Madrugadora', 'Vegetariana'],
    goals: ['Viajar por Latinoamérica', 'Mudarme a una casa con terraza'],
    intent: 'long_term_open',
    lookingFor: 'Alguien tranquilo y con ganas de explorar sin prisa.',
    idealPlan: 'Yoga al aire libre, paseo por la sierra y cena en casa.',
    prompts: [
      [Q.sunday, 'Yoga al amanecer, ruta por la sierra y leer bajo un árbol.'],
      [Q.trip, 'Colombia, con una mochila pequeña y muchos autobuses nocturnos.'],
      [Q.value, 'La calma y que no tenga miedo a mostrar lo que siente.'],
    ],
    look: {
      skin: 1,
      hair: 'bun',
      hairColor: 2,
      accessory: 'none',
      outfits: [4, 1],
      backdrops: [1, 5],
    },
    avatarSeed: 32,
    distanceKm: 4,
  }),
  person({
    id: 'rec-javier',
    name: 'Javier Peña',
    age: 34,
    city: 'Madrid (Retiro)',
    occupation: 'Guionista',
    tagline: 'Escribo historias, veo cine raro y camino para pensar.',
    bio: 'Escribo guiones para series y encuentro las mejores ideas caminando. Prefiero las salas pequeñas y los cafés con mesas grandes.',
    interests: ['Cine independiente', 'Libros', 'Viajar', 'Teatro', 'Senderismo'],
    lifestyle: ['Trasnochador', 'Sin coche'],
    goals: ['Publicar un libro', 'Viajar por Latinoamérica'],
    intent: 'long_term_open',
    lookingFor: 'Una persona con quien conversar de todo, sin guion fijo.',
    idealPlan: 'Cine de versión original, cena en un sitio nuevo y paseo largo.',
    prompts: [
      [Q.sunday, 'Café largo, sesión de cine en la Filmoteca y paseo por el Retiro.'],
      [Q.date, 'Ver una película rara y discutir qué ha pasado en el final.'],
      [Q.teach, 'A caminar más rápido; me distraigo a cada paso.'],
    ],
    look: {
      skin: 1,
      hair: 'short',
      hairColor: 0,
      accessory: 'glasses',
      outfits: [5, 2],
      backdrops: [0, 3],
    },
    avatarSeed: 33,
    distanceKm: 5,
  }),
  person({
    id: 'rec-marina',
    name: 'Marina Sáez',
    age: 31,
    city: 'Madrid (Latina)',
    occupation: 'Enfermera',
    tagline: 'Turnos largos, domingos de monte y mucha risa.',
    bio: 'Trabajo en urgencias y recargo pilas en la sierra. Me hace feliz una comida larga con gente querida.',
    interests: ['Senderismo', 'Cocina de mercado', 'Yoga', 'Series', 'Música en directo'],
    lifestyle: ['Madrugadora', 'Sociable'],
    goals: ['Comprar una casa con huerto', 'Formar una familia'],
    intent: 'long_term',
    lookingFor: 'Alguien cercano, estable y con ganas de formar un hogar.',
    idealPlan: 'Subir a la sierra, comer con amigos y acabar en un concierto.',
    prompts: [
      [Q.sunday, 'Ruta por la sierra, comida con mi familia y serie en el sofá.'],
      [Q.laugh, 'Los pacientes con más humor que yo.'],
      [Q.value, 'La empatía y la honestidad.'],
    ],
    look: {
      skin: 2,
      hair: 'long',
      hairColor: 1,
      accessory: 'earrings',
      outfits: [2, 0],
      backdrops: [3, 2],
    },
    avatarSeed: 34,
    distanceKm: 7,
  }),
  person({
    id: 'rec-adrian',
    name: 'Adrián Vidal',
    age: 36,
    city: 'Alcalá de Henares',
    occupation: 'Arquitecto',
    tagline: 'Dibujo casas y sueño con construir la mía.',
    bio: 'Diseño viviendas sostenibles y paseo mucho por el campo. Los domingos busco exposiciones, mercados y buena compañía.',
    interests: ['Museos', 'Senderismo', 'Libros', 'Fotografía', 'Cocina de mercado'],
    lifestyle: ['Madrugador', 'Deportista habitual'],
    goals: ['Mudarme a una casa con jardín', 'Viajar un año entero'],
    intent: 'long_term',
    lookingFor: 'Una persona curiosa y estable, con quien construir algo despacio.',
    idealPlan: 'Exposición por la mañana, mercado y ruta corta por el campo.',
    prompts: [
      [Q.sunday, 'Exposición pequeña, mercado y una ruta tranquila antes de cenar.'],
      [Q.trip, 'Japón en primavera, siguiendo la ruta de los jardines.'],
      [Q.teach, 'A reconocer plantas por el olor.'],
    ],
    look: {
      skin: 1,
      hair: 'short',
      hairColor: 3,
      accessory: 'glasses',
      outfits: [3, 5],
      backdrops: [4, 1],
    },
    avatarSeed: 35,
    distanceKm: 15,
  }),
  person({
    id: 'rec-lorena',
    name: 'Lorena Vega',
    age: 28,
    city: 'Madrid (Chamberí)',
    occupation: 'Traductora',
    tagline: 'Palabras ajenas, libros propios y viajes pendientes.',
    bio: 'Traduzco novela del inglés al español y colecciono libros de viaje. Siempre tengo un destino apuntado en una libreta.',
    interests: ['Libros', 'Viajar', 'Cine independiente', 'Yoga', 'Cocina de mercado'],
    lifestyle: ['Madrugadora', 'Sin coche'],
    goals: ['Viajar por Latinoamérica', 'Publicar un libro'],
    intent: 'figuring_out',
    lookingFor: 'Alguien con quien conversar sin prisa y ver cómo evoluciona.',
    idealPlan: 'Librería, paseo, cena sencilla y sesión doble de cine.',
    prompts: [
      [Q.sunday, 'Una librería de viejo, café largo y yoga suave por la tarde.'],
      [Q.trip, 'Perú: trekking, mercados y una libreta llena de notas.'],
      [Q.laugh, 'Los errores de traducción en los menús de los restaurantes.'],
    ],
    look: {
      skin: 3,
      hair: 'wavy',
      hairColor: 0,
      accessory: 'glasses',
      outfits: [1, 4],
      backdrops: [5, 0],
    },
    avatarSeed: 36,
    distanceKm: 4,
  }),
];

function rec(
  id: string,
  profile: PublicProfile,
  affinityReasons: string[],
  supporters: number,
  evaluations: number,
): Recommendation {
  return {
    id,
    profile,
    sharedInterests: intersect(profile.interests, me.interests),
    affinityReasons,
    communitySupport: { supporters, evaluations, isSimulated: true },
    status: 'pending',
  };
}

const [diego, nuria, javier, marina, adrian, lorena] = recProfiles as [
  PublicProfile,
  PublicProfile,
  PublicProfile,
  PublicProfile,
  PublicProfile,
  PublicProfile,
];

export const recommendations: Recommendation[] = [
  rec(
    'rec-1',
    diego,
    ['Os encanta la cocina de mercado', 'Los dos buscáis una relación estable, sin prisa'],
    14,
    18,
  ),
  rec(
    'rec-2',
    nuria,
    ['Yoga y senderismo en vuestro día a día', 'Ambos leéis y viajáis mucho'],
    11,
    14,
  ),
  rec(
    'rec-3',
    javier,
    [
      'Cine independiente y libros en común',
      'Ambos disfrutáis viajando',
      'Intención parecida: estable, sin prisa',
    ],
    9,
    13,
  ),
  rec(
    'rec-4',
    marina,
    ['Salir a la sierra es plan fijo', 'Cocina de mercado y buena sobremesa'],
    7,
    10,
  ),
  rec(
    'rec-5',
    adrian,
    ['Libros, rutas por el campo y cocina de mercado', 'Los dos buscáis una relación con futuro'],
    6,
    9,
  ),
  rec('rec-6', lorena, ['Libros, viajes y cine de autor', 'Yoga y cocina de mercado'], 5, 7),
];

/** Todos los perfiles sintéticos (útil para pruebas de integridad). */
export const allProfiles: PublicProfile[] = [
  ...pairs.flatMap((x) => [x.first, x.second]),
  ...recProfiles,
];
