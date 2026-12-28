import type { PairQuip } from '@/domain';

// Frases de DEMOSTRACIÓN, escritas a mano para el catálogo ficticio (sin red ni modelo). Son un
// juego, nunca una puntuación ni una recomendación. Clave: ids de la pareja en el orden del par.
const DEMO_QUIPS: Record<string, string> = {
  'lucia+hugo':
    'Diseño y cocina en la misma mesa: el primer plato tendrá boceto previo y se servirá con ruta incluida.',
  'irene+diego':
    'Patines contra senderismo y los dos acaban en el mercado. El orden de la compra ya es otra discusión.',
  'rocio+alvaro':
    'Flamenco y guitarra bajo el mismo techo. Los vecinos todavía no lo saben, pero deberían ir enterándose.',
  'nuria+javier':
    'Si discuten las reglas de un juego de mesa, al menos habrá alguien que sepa descontracturar después.',
  'marcos+sara':
    'La masa de pizza de dos años por fin tendría plato de cerámica hecho a mano. Eso ya es comprometerse.',
  'sara+nuria':
    'Una busca cafeterías nuevas y la otra hace las tazas. El negocio se está montando solo.',
  'irene+marcos':
    'Los viernes, concierto; los sábados, pizza. Queda libre el domingo para negociar quién friega.',
  'mateo+unai':
    'Uno graba el sonido y el otro tuesta el café: nadie ha madrugado nunca con tanta calidad.',
  'julia+pau':
    'Reseñas y focos: si la cita sale mal, al menos estará bien iluminada y con una crítica muy justa.',
  'lorena+marina':
    'Una dibuja cuentos y la otra construye carreteras. Por fin, un cuento en el que se llega a tiempo.',
  'adrian+ismael':
    'Huerto en la terraza y salón lleno de juegos: falta decidir quién cede el primer metro cuadrado.',
  'candela+rafa':
    'Bucear y remar: la primera cita es a remojo y la segunda, buscando una toalla seca.',
  'vera+hugo':
    'Veterinaria conoce cocinero con golden. El perro ya ha dado su visto bueno, pero no vale como voto.',
  'noa+lorena':
    'Una fotografía tazas y la otra las modela. El primer desayuno juntas va a tardar en enfriarse.',
  'samir+pau':
    'Uno enciende ordenadores y el otro enciende escenarios. Que alguien revise los enchufes.',
  'marta+jorge':
    'Huerto y taller de carpintería: ya se oye el «yo te hago la estantería si tú pones los tomates».',
  'toni+aina':
    'Barcos y muebles antiguos: si algo cruje a bordo, hay una persona que sabe arreglarlo.',
};

export function demoQuip(firstId: string, secondId: string): PairQuip | null {
  const text = DEMO_QUIPS[`${firstId}+${secondId}`];
  return text ? { text, source: 'fallback', retryAfterSeconds: null } : null;
}
