import type { ConsentKind, LegalDocument } from '@/domain/auth';
import type { DocumentAcceptance } from '@/contracts/api.generated';

/** Frase de aceptación de cada documento (casillas separadas, nunca agrupadas). */
export const ACCEPT_LABEL: Record<ConsentKind, string> = {
  terms_of_use: 'Acepto las condiciones de uso',
  privacy_notice: 'He leído el aviso de privacidad',
  adult_declaration: 'Declaro que soy mayor de 18 años',
  sensitive_profile_data: 'Consiento el tratamiento de los datos sensibles de mi perfil',
  marketing_emails: 'Quiero recibir novedades de cupii por correo',
};

/** Nombre corto de cada documento (listas de privacidad y consentimientos). */
export const DOCUMENT_NAME: Record<ConsentKind, string> = {
  terms_of_use: 'Condiciones de uso',
  privacy_notice: 'Aviso de privacidad',
  adult_declaration: 'Declaración de mayoría de edad',
  sensitive_profile_data: 'Datos sensibles del perfil',
  marketing_emails: 'Novedades por correo',
};

/** Obligatorios que se aceptan con una casilla (la mayoría de edad se registra al declarar la edad). */
export const mandatoryChecks = (docs: readonly LegalDocument[]) =>
  docs.filter((d) => d.required && d.kind !== 'adult_declaration');

/** Opcionales que se ofrecen al registrarse (los datos sensibles se piden al activar «Busco pareja»). */
export const optionalAtSignUp = (docs: readonly LegalDocument[]) =>
  docs.filter((d) => !d.required && d.kind === 'marketing_emails');

export const toAcceptances = (
  docs: readonly LegalDocument[],
  accepted: ReadonlySet<ConsentKind>,
): DocumentAcceptance[] =>
  docs.filter((d) => accepted.has(d.kind)).map((d) => ({ kind: d.kind, version: d.version }));

export const toggled = (set: ReadonlySet<ConsentKind>, kind: ConsentKind, on: boolean) => {
  const next = new Set(set);
  if (on) next.add(kind);
  else next.delete(kind);
  return next;
};
