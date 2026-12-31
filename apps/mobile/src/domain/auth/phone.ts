/** Validación y presentación del teléfono en el cliente (solo UX: el servidor normaliza y decide). */
export const PHONE_MESSAGE = 'Escribe un número de móvil válido.';

/** Deja dígitos, un `+` inicial y separadores habituales. */
export const cleanPhoneInput = (text: string) =>
  text.replace(/[^0-9+ ()\-.]/g, '').replace(/(?!^)\+/g, '');

export function isPlausiblePhone(text: string): boolean {
  const digits = text.replace(/[^0-9]/g, '');
  return digits.length >= 6 && digits.length <= 15;
}

/** `+34 ••• ••• 678`: para mostrar a qué número se ha enviado el código. */
export function maskPhone(phone: string, dial: string): string {
  const digits = phone.replace(/[^0-9]/g, '');
  // Espacios de no separación: la pista nunca se parte a mitad en pantallas estrechas.
  const nbsp = '\u00a0';
  const prefix = phone.trim().startsWith('+') ? '' : `${dial}${nbsp}`;
  return `${prefix}•••${nbsp}•••${nbsp}${digits.slice(-3)}`;
}
