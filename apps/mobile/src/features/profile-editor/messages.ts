import {
  MONTH_NAMES_ES,
  PROFILE_LIMITS as L,
  daysInMonth,
  type BirthDateParts,
  type ValidationCode,
} from '@/domain/profile';

/** Texto de error en español natural para un código de validación del dominio. */
export function errorMessage(code: ValidationCode, field = ''): string {
  const is = (name: string) => field === name || field.startsWith(`${name}[`);
  switch (code) {
    case 'required':
      if (is('basics.firstName')) return 'Escribe tu nombre de pila';
      if (is('basics.birthDate')) return 'Indica tu fecha de nacimiento';
      if (is('basics.city')) return 'Indica tu ciudad para buscar pareja';
      if (is('basics.gender')) return 'Elige una opción para buscar pareja';
      if (is('photos')) return 'Añade al menos una foto para buscar pareja';
      if (is('preferences.genders')) return 'Elige al menos una opción';
      if (field.startsWith('prompts[')) return 'Escribe una respuesta o quita la pregunta';
      if (is('roles')) return 'Elige al menos un modo';
      return 'Este campo es obligatorio';
    case 'too_short':
      if (is('basics.city')) return `La ciudad debe tener al menos ${L.cityMin} caracteres`;
      return 'Es demasiado corto';
    case 'too_long':
      if (is('basics.firstName')) return `El nombre admite hasta ${L.firstNameMax} caracteres`;
      if (is('basics.city')) return `La ciudad admite hasta ${L.cityMax} caracteres`;
      if (is('about.bio')) return `La descripción admite hasta ${L.bioMax} caracteres`;
      if (is('about.occupation')) return `La profesión admite hasta ${L.occupationMax} caracteres`;
      if (field.startsWith('prompts['))
        return `La respuesta admite hasta ${L.promptAnswerMax} caracteres`;
      return 'Es demasiado largo';
    case 'invalid_format':
      // Enlaces o correos en un texto público (422 `profile_text_not_allowed`).
      if (is('about.bio') || is('about.occupation') || /^prompts\[\d+\]\.answer/.test(field)) {
        return 'No incluyas enlaces ni correos electrónicos en tu perfil público';
      }
      if (is('basics.firstName')) {
        return 'Usa solo letras, espacios, guiones o apóstrofos, y empieza por una letra';
      }
      return 'El formato no es válido';
    case 'invalid_date':
      return 'Esa fecha no existe. Revisa el día, el mes y el año';
    case 'future_date':
      return 'La fecha de nacimiento no puede ser futura';
    case 'underage':
      return `Debes tener al menos ${L.minAge} años para usar cupii`;
    case 'too_old':
      return `Revisa la fecha: la edad máxima admitida es ${L.maxAge} años`;
    case 'unknown_option':
      if (is('basics.city')) return 'Elige tu ciudad de la lista de municipios';
      return 'Esa opción no está disponible';
    case 'duplicate':
      return 'Esa opción está repetida';
    case 'too_many':
      if (is('about.interests')) return `Puedes elegir hasta ${L.interestsMax} intereses`;
      if (is('about.lifestyle'))
        return `Puedes elegir hasta ${L.lifestyleMax} opciones de estilo de vida`;
      if (is('about.traits')) return `Puedes elegir hasta ${L.traitsMax} rasgos`;
      if (is('prompts')) return `Puedes responder hasta ${L.promptsMax} preguntas`;
      if (is('photos')) return `Puedes subir hasta ${L.photosMax} fotos`;
      return 'Has elegido demasiadas opciones';
    case 'exclusive_conflict':
      return 'En este grupo solo puedes elegir una opción';
    case 'invalid_range':
      if (is('preferences.ageMin')) return 'La edad mínima no puede ser mayor que la máxima';
      return 'El rango no es válido';
    case 'out_of_range':
      if (is('preferences.ageMin') || is('preferences.ageMax')) {
        return `La edad debe estar entre ${L.minAge} y ${L.maxAge} años`;
      }
      if (is('preferences.maxDistanceKm')) {
        return `Elige una distancia de entre ${L.distanceMinKm} y ${L.distanceMaxKm} km`;
      }
      return 'El valor está fuera del rango permitido';
    case 'unsupported_type':
      return 'Ese tipo de imagen no se admite. Usa JPG, PNG o WebP';
    case 'file_too_large':
      return `La foto pesa demasiado (máximo ${Math.round(L.photoMaxBytes / 1024 / 1024)} MB)`;
    case 'too_small':
      return `La foto es demasiado pequeña (mínimo ${L.photoMinDimension} px de lado)`;
    case 'conflict':
      return 'Elige géneros concretos o “Cualquier género”, no ambos';
    case 'invalid_crop':
      return 'El encuadre de la foto no es válido';
    case 'invalid_image':
      return 'No hemos podido leer esa foto. Prueba con otra imagen JPG, PNG o WebP';
    case 'dimensions_too_large':
      return 'La foto es demasiado grande (más de 8000 px de lado o de 40 megapíxeles)';
    case 'invalid_aspect':
      return 'La proporción de la foto es demasiado extrema. Prueba con otra';
    default: {
      const unreachable: never = code;
      return unreachable;
    }
  }
}

const digits = (text: string) => (/^[0-9]+$/.test(text) ? Number(text) : null);

/**
 * Mensaje de la fecha de nacimiento. Si el día no existe en el mes y año elegidos (31 de febrero)
 * lo dice con esos datos: «Ese día no existe en febrero de 2025». No corrige nunca la selección.
 */
export function birthDateMessage(code: ValidationCode, parts: BirthDateParts): string {
  if (code === 'invalid_date') {
    const day = digits(parts.day);
    const month = digits(parts.month);
    const year = digits(parts.year);
    if (day !== null && month !== null && year !== null && month >= 1 && month <= 12) {
      if (day > daysInMonth(year, month)) {
        const name = (MONTH_NAMES_ES[month - 1] ?? '').toLowerCase();
        return `Ese día no existe en ${name} de ${year}`;
      }
    }
  }
  return errorMessage(code, 'basics.birthDate');
}
