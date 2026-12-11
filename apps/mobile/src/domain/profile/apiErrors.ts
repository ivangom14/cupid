// Errores tipados del perfil en cuentas (Fase 4). Los repositorios `api` los lanzan; las pantallas
// los traducen a texto. Nunca llevan cuerpos de respuesta ni datos personales.

/** 409 `version_conflict`: el perfil/preferencias/borrador cambió desde otro dispositivo. */
export class VersionConflictError extends Error {
  readonly currentVersion: number | null;
  constructor(currentVersion: number | null = null) {
    super('profile:version_conflict');
    this.name = 'VersionConflictError';
    this.currentVersion = currentVersion;
    Object.setPrototypeOf(this, VersionConflictError.prototype);
  }
}

/** 403 `consent_required`: falta el consentimiento `sensitive_profile_data`. */
export class ConsentRequiredError extends Error {
  constructor() {
    super('profile:consent_required');
    this.name = 'ConsentRequiredError';
    Object.setPrototypeOf(this, ConsentRequiredError.prototype);
  }
}

/** Sin red, tiempo agotado o servidor no disponible. Nunca se recurre al mock. */
export class ConnectionError extends Error {
  readonly kind: 'network' | 'timeout' | 'unavailable';
  constructor(kind: 'network' | 'timeout' | 'unavailable' = 'network') {
    super(`profile:${kind}`);
    this.name = 'ConnectionError';
    this.kind = kind;
    Object.setPrototypeOf(this, ConnectionError.prototype);
  }
}

export type PhotoFailureCode =
  | 'photo_limit_reached'
  | 'file_too_large'
  | 'unsupported_media_type'
  | 'upload_not_pending'
  | 'rate_limited'
  | 'not_found'
  | 'invalid_image'
  | 'too_small'
  | 'dimensions_too_large'
  | 'invalid_aspect'
  | 'invalid_crop'
  | 'cancelled'
  | 'unknown';

/** Fallo de una operación de fotos (subida, encuadre, orden, borrado). */
export class PhotoOperationError extends Error {
  readonly code: PhotoFailureCode;
  constructor(code: PhotoFailureCode) {
    super(`photo:${code}`);
    this.name = 'PhotoOperationError';
    this.code = code;
    Object.setPrototypeOf(this, PhotoOperationError.prototype);
  }
}

/** La fuente de datos se descartó (cierre de sesión o cambio de cuenta): el resultado ya no vale. */
export class ScopeDisposedError extends Error {
  constructor() {
    super('profile:scope_disposed');
    this.name = 'AbortError';
    Object.setPrototypeOf(this, ScopeDisposedError.prototype);
  }
}
