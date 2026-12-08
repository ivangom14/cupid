// Generado por scripts/generate-contracts.mjs a partir de contracts/*. No editar a mano.

import type { ProfileCatalog } from './api.generated';
import type { DeepReadonly } from './deepReadonly';

export const PROFILE_CATALOG = {
  genders: [
    {
      id: 'woman',
      label: 'Mujer',
    },
    {
      id: 'man',
      label: 'Hombre',
    },
    {
      id: 'nonbinary',
      label: 'Persona no binaria',
    },
    {
      id: 'another',
      label: 'Otra identidad',
    },
  ],
  intents: [
    {
      description: 'Busco algo serio y con proyección.',
      id: 'long_term',
      label: 'Relación estable',
    },
    {
      description: 'Me gustaría algo estable, a mi ritmo.',
      id: 'long_term_open',
      label: 'Estable, sin prisa',
    },
    {
      description: 'Sin etiquetas por ahora, pero abierto a que evolucione.',
      id: 'short_term_open',
      label: 'Algo casual, abierto a más',
    },
    {
      description: 'Estoy abierto a distintas posibilidades.',
      id: 'open_to_options',
      label: 'Ver qué surge',
    },
    {
      description: 'Prefiero conocer a la persona antes de pensar en más.',
      id: 'friends_first',
      label: 'Primero amistad',
    },
    {
      description: 'Todavía no tengo claro lo que busco.',
      id: 'figuring_out',
      label: 'Aún lo estoy descubriendo',
    },
  ],
  interestCategories: [
    {
      id: 'sport',
      interests: [
        {
          id: 'running',
          label: 'Running',
        },
        {
          id: 'cycling',
          label: 'Ciclismo',
        },
        {
          id: 'swimming',
          label: 'Natación',
        },
        {
          id: 'padel',
          label: 'Pádel',
        },
        {
          id: 'football',
          label: 'Fútbol',
        },
        {
          id: 'yoga',
          label: 'Yoga',
        },
        {
          id: 'skating',
          label: 'Patinaje',
        },
        {
          id: 'climbing',
          label: 'Escalada',
        },
        {
          id: 'gym',
          label: 'Gimnasio',
        },
        {
          id: 'surfing',
          label: 'Surf',
        },
      ],
      label: 'Deporte',
    },
    {
      id: 'music',
      interests: [
        {
          id: 'live_music',
          label: 'Música en directo',
        },
        {
          id: 'guitar',
          label: 'Guitarra',
        },
        {
          id: 'dance',
          label: 'Baile',
        },
        {
          id: 'flamenco',
          label: 'Flamenco',
        },
        {
          id: 'singing',
          label: 'Cantar',
        },
        {
          id: 'festivals',
          label: 'Festivales',
        },
      ],
      label: 'Música',
    },
    {
      id: 'travel',
      interests: [
        {
          id: 'travel',
          label: 'Viajar',
        },
        {
          id: 'getaways',
          label: 'Escapadas',
        },
        {
          id: 'beach',
          label: 'Playa',
        },
        {
          id: 'languages',
          label: 'Idiomas',
        },
      ],
      label: 'Viajes',
    },
    {
      id: 'food',
      interests: [
        {
          id: 'market_cooking',
          label: 'Cocina de mercado',
        },
        {
          id: 'specialty_coffee',
          label: 'Café de especialidad',
        },
        {
          id: 'wine',
          label: 'Vino',
        },
        {
          id: 'baking',
          label: 'Repostería',
        },
        {
          id: 'tapas',
          label: 'Tapeo',
        },
      ],
      label: 'Gastronomía',
    },
    {
      id: 'screen',
      interests: [
        {
          id: 'indie_film',
          label: 'Cine independiente',
        },
        {
          id: 'series',
          label: 'Series',
        },
        {
          id: 'documentaries',
          label: 'Documentales',
        },
        {
          id: 'classic_film',
          label: 'Cine clásico',
        },
      ],
      label: 'Cine y series',
    },
    {
      id: 'culture',
      interests: [
        {
          id: 'museums',
          label: 'Museos',
        },
        {
          id: 'theatre',
          label: 'Teatro',
        },
        {
          id: 'podcasts',
          label: 'Podcasts',
        },
        {
          id: 'history',
          label: 'Historia',
        },
        {
          id: 'city_walks',
          label: 'Paseos por la ciudad',
        },
      ],
      label: 'Cultura',
    },
    {
      id: 'nature',
      interests: [
        {
          id: 'hiking',
          label: 'Senderismo',
        },
        {
          id: 'mountains',
          label: 'Montaña',
        },
        {
          id: 'gardening',
          label: 'Jardinería',
        },
        {
          id: 'camping',
          label: 'Acampada',
        },
        {
          id: 'beach_walks',
          label: 'Paseos por la playa',
        },
      ],
      label: 'Naturaleza',
    },
    {
      id: 'tech',
      interests: [
        {
          id: 'video_games',
          label: 'Videojuegos',
        },
        {
          id: 'programming',
          label: 'Programación',
        },
        {
          id: 'science',
          label: 'Ciencia',
        },
        {
          id: 'gadgets',
          label: 'Gadgets',
        },
      ],
      label: 'Tecnología',
    },
    {
      id: 'reading',
      interests: [
        {
          id: 'books',
          label: 'Libros',
        },
        {
          id: 'poetry',
          label: 'Poesía',
        },
        {
          id: 'comics',
          label: 'Cómics',
        },
        {
          id: 'book_clubs',
          label: 'Clubs de lectura',
        },
      ],
      label: 'Lectura',
    },
    {
      id: 'art',
      interests: [
        {
          id: 'photography',
          label: 'Fotografía',
        },
        {
          id: 'illustration',
          label: 'Ilustración',
        },
        {
          id: 'ceramics',
          label: 'Cerámica',
        },
        {
          id: 'painting',
          label: 'Pintura',
        },
        {
          id: 'design',
          label: 'Diseño',
        },
      ],
      label: 'Arte',
    },
    {
      id: 'social',
      interests: [
        {
          id: 'board_games',
          label: 'Juegos de mesa',
        },
        {
          id: 'volunteering',
          label: 'Voluntariado',
        },
        {
          id: 'karaoke',
          label: 'Karaoke',
        },
        {
          id: 'friends_plans',
          label: 'Planes con amigos',
        },
      ],
      label: 'Vida social',
    },
    {
      id: 'animals',
      interests: [
        {
          id: 'dogs',
          label: 'Perros',
        },
        {
          id: 'cats',
          label: 'Gatos',
        },
        {
          id: 'birdwatching',
          label: 'Observar aves',
        },
        {
          id: 'animal_shelters',
          label: 'Protectoras de animales',
        },
      ],
      label: 'Animales',
    },
  ],
  lifestyleCategories: [
    {
      exclusive: true,
      id: 'schedule',
      label: 'Horarios',
      options: [
        {
          id: 'early_bird',
          label: 'Madrugar',
        },
        {
          id: 'night_owl',
          label: 'Trasnochar',
        },
      ],
    },
    {
      exclusive: false,
      id: 'activity',
      label: 'Actividad',
      options: [
        {
          id: 'regular_exercise',
          label: 'Deporte habitual',
        },
      ],
    },
    {
      exclusive: false,
      id: 'pets',
      label: 'Mascotas',
      options: [
        {
          id: 'has_dog',
          label: 'Con perro',
        },
        {
          id: 'has_cat',
          label: 'Con gato',
        },
      ],
    },
    {
      exclusive: false,
      id: 'food',
      label: 'Comida',
      options: [
        {
          id: 'home_cooking',
          label: 'Cocina en casa',
        },
        {
          id: 'vegetarian',
          label: 'Cocina vegetariana',
        },
      ],
    },
    {
      exclusive: false,
      id: 'work',
      label: 'Trabajo',
      options: [
        {
          id: 'remote_work',
          label: 'Teletrabajo',
        },
      ],
    },
    {
      exclusive: false,
      id: 'mobility',
      label: 'Movilidad',
      options: [
        {
          id: 'car_free',
          label: 'Sin coche',
        },
      ],
    },
    {
      exclusive: false,
      id: 'home',
      label: 'Hogar',
      options: [
        {
          id: 'houseplants',
          label: 'Plantas en casa',
        },
      ],
    },
    {
      exclusive: true,
      id: 'pace',
      label: 'Ritmo',
      options: [
        {
          id: 'quiet_life',
          label: 'Vida tranquila',
        },
        {
          id: 'spontaneous',
          label: 'Planes de última hora',
        },
      ],
    },
    {
      exclusive: false,
      id: 'habits',
      label: 'Hábitos',
      options: [
        {
          id: 'non_smoker',
          label: 'No fumo',
        },
      ],
    },
  ],
  limits: {
    bioMax: 300,
    cityMax: 60,
    cityMin: 2,
    distanceMaxKm: 300,
    distanceMinKm: 1,
    distanceOptionsKm: [5, 10, 25, 50, 100, 200, 300],
    firstNameMax: 30,
    firstNameMin: 1,
    interestsMax: 10,
    interestsRecommended: 3,
    lifestyleMax: 6,
    maxAge: 99,
    minAge: 18,
    occupationMax: 50,
    photoMaxBytes: 10485760,
    photoMimeTypes: ['image/jpeg', 'image/png', 'image/webp', 'image/heic'],
    photoMinDimension: 320,
    photosMax: 6,
    photosMinForSeeking: 1,
    promptAnswerMax: 140,
    promptsMax: 3,
    traitsMax: 3,
  },
  prompts: [
    {
      id: 'sunday',
      label: 'Mi domingo perfecto es…',
    },
    {
      id: 'date',
      label: 'Mi cita ideal sería…',
    },
    {
      id: 'laugh',
      label: 'Algo que siempre me hace reír…',
    },
    {
      id: 'talk',
      label: 'Podría pasar horas hablando de…',
    },
    {
      id: 'win',
      label: 'La mejor forma de conquistarme es…',
    },
    {
      id: 'know',
      label: 'Una cosa que deberías saber de mí…',
    },
  ],
  traits: [
    {
      id: 'curiosity',
      label: 'Curiosidad',
    },
    {
      id: 'calm',
      label: 'Calma',
    },
    {
      id: 'humor',
      label: 'Sentido del humor',
    },
    {
      id: 'spontaneity',
      label: 'Espontaneidad',
    },
    {
      id: 'organization',
      label: 'Organización',
    },
    {
      id: 'empathy',
      label: 'Empatía',
    },
    {
      id: 'adventure',
      label: 'Aventura',
    },
    {
      id: 'creativity',
      label: 'Creatividad',
    },
    {
      id: 'sociability',
      label: 'Sociabilidad',
    },
    {
      id: 'introspection',
      label: 'Introspección',
    },
  ],
} as const satisfies DeepReadonly<ProfileCatalog>;
