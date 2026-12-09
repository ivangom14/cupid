/** Validación de cliente (solo UX): el servidor decide siempre. Las contraseñas comunes, también. */
export const PASSWORD_MIN = 10;
export const PASSWORD_MAX = 128;
export const CODE_LENGTH = 6;

export type EmailProblem = 'required' | 'invalid';
export type PasswordProblem = 'required' | 'too_short' | 'too_long';

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const normalizeEmail = (email: string) => email.trim();

export function validateEmail(email: string): EmailProblem | null {
  const value = normalizeEmail(email);
  if (!value) return 'required';
  if (value.length > 254 || !EMAIL.test(value)) return 'invalid';
  return null;
}

export function validatePassword(password: string): PasswordProblem | null {
  if (!password) return 'required';
  const length = [...password].length;
  if (length < PASSWORD_MIN) return 'too_short';
  if (length > PASSWORD_MAX) return 'too_long';
  return null;
}

/** Solo dígitos, como máximo 6. */
export const cleanCode = (text: string) => text.replace(/[^0-9]/g, '').slice(0, CODE_LENGTH);
export const isCompleteCode = (code: string) => code.length === CODE_LENGTH;

export const EMAIL_MESSAGES: Record<EmailProblem, string> = {
  required: 'Escribe tu correo electrónico.',
  invalid: 'Revisa el correo: no parece una dirección válida.',
};

export const PASSWORD_MESSAGES: Record<PasswordProblem, string> = {
  required: 'Escribe una contraseña.',
  too_short: `Usa al menos ${PASSWORD_MIN} caracteres.`,
  too_long: `Usa como máximo ${PASSWORD_MAX} caracteres.`,
};

export const emailMessage = (email: string): string | null => {
  const p = validateEmail(email);
  return p ? EMAIL_MESSAGES[p] : null;
};

export const passwordMessage = (password: string): string | null => {
  const p = validatePassword(password);
  return p ? PASSWORD_MESSAGES[p] : null;
};
