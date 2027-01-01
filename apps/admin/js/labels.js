// @ts-check
// Textos de interfaz en español para los vocabularios cerrados de la API.

/** @param {Record<string,string>} map @param {string | null | undefined} key */
const pick = (map, key) => (key ? map[key] || key : '—');

export const CATEGORIES = {
  fake_profile: 'Perfil falso o suplantación',
  underage: 'Sospecha de menor de edad',
  harassment: 'Acoso',
  threats: 'Amenazas',
  hate: 'Odio o discriminación',
  inappropriate_photos: 'Fotos inapropiadas',
  sexual_content: 'Contenido sexual',
  unauthorized_photos: 'Fotos sin autorización',
  scam: 'Estafa',
  spam: 'Spam',
  abusive_behaviour: 'Comportamiento abusivo',
  safety_risk: 'Riesgo para la seguridad',
  other: 'Otro',
  impersonation: 'Suplantación de identidad',
  extortion: 'Extorsión o chantaje',
  non_consensual_intimate: 'Contenido sexual no consentido',
  child_sexual_exploitation: 'Explotación sexual infantil',
};
export const STATUSES = {
  open: 'Abierto',
  in_review: 'En revisión',
  awaiting_info: 'A la espera de información',
  escalated: 'Escalado',
  resolved_no_violation: 'Resuelto: sin infracción',
  resolved_actioned: 'Resuelto: con medida',
  closed: 'Cerrado',
};
export const PRIORITIES = { 0: 'Crítica', 1: 'Alta', 2: 'Normal', 3: 'Baja' };
export const SUBJECT_KINDS = { account: 'Cuenta', photo: 'Foto', profile_field: 'Campo de perfil' };
export const ACTION_KINDS = {
  no_violation: 'Sin infracción (decisión registrada)',
  warning: 'Aviso',
  correction_request: 'Petición de corrección',
  content_removal: 'Retirada de contenido',
  restrict_publish: 'Restringir publicar',
  restrict_evaluate: 'Restringir evaluar',
  restrict_discover: 'Restringir descubrimiento',
  restrict_contact: 'Restringir contacto',
  suspension_temporary: 'Suspensión temporal',
  suspension_indefinite: 'Suspensión indefinida',
  permanent_disable: 'Desactivación permanente',
};
export const ACTION_STATUSES = { active: 'Activa', completed: 'Completada', expired: 'Caducada', revoked: 'Revocada' };
export const APPEAL_STATUSES = {
  pending: 'Pendiente',
  in_review: 'En revisión',
  upheld: 'Estimada',
  rejected: 'Desestimada',
  closed: 'Cerrada',
};
export const EVIDENCE_KINDS = {
  profile_snapshot: 'Copia mínima del perfil',
  photo_reference: 'Referencia de foto',
  interaction_reference: 'Referencia de interacción',
  message_snapshot: 'Mensaje denunciado',
};
export const WITHHELD_TEXT =
  'Contenido retenido: no se muestra (posible explotación infantil). Retirar y escalar según el procedimiento.';
export const EVENT_KINDS = {
  created: 'Caso creado',
  report_attached: 'Denuncia añadida',
  assigned: 'Asignación',
  status_changed: 'Cambio de estado',
  priority_changed: 'Cambio de prioridad',
  note_added: 'Nota añadida',
  action_applied: 'Medida aplicada',
  action_revoked: 'Medida revocada',
  appeal_submitted: 'Apelación presentada',
  appeal_resolved: 'Apelación resuelta',
  reopened: 'Caso reabierto',
  subject_deleted: 'Cuenta eliminada por su titular',
};
export const PHOTO_STATUSES = { approved: 'Aprobada', rejected: 'Rechazada', needs_review: 'Pendiente de revisión' };
export const FIELDS = { bio: 'Biografía', headline: 'Titular', first_name: 'Nombre' };

export const ROLES = { moderator: 'Moderación', supervisor: 'Supervisión', admin: 'Administración técnica' };

export const label = {
  category: (/** @type {string|null|undefined} */ k) => pick(CATEGORIES, k),
  status: (/** @type {string|null|undefined} */ k) => pick(STATUSES, k),
  priority: (/** @type {number} */ k) => /** @type {Record<string,string>} */ (PRIORITIES)[String(k)] || String(k),
  subject: (/** @type {string|null|undefined} */ k) => pick(SUBJECT_KINDS, k),
  action: (/** @type {string|null|undefined} */ k) => pick(ACTION_KINDS, k),
  actionStatus: (/** @type {string|null|undefined} */ k) => pick(ACTION_STATUSES, k),
  appeal: (/** @type {string|null|undefined} */ k) => pick(APPEAL_STATUSES, k),
  evidence: (/** @type {string|null|undefined} */ k) => pick(EVIDENCE_KINDS, k),
  event: (/** @type {string|null|undefined} */ k) => pick(EVENT_KINDS, k),
  photo: (/** @type {string|null|undefined} */ k) => pick(PHOTO_STATUSES, k),
  role: (/** @type {string|null|undefined} */ k) => pick(ROLES, k),
};

/** Mensajes por código de error de la API (el resto muestra el texto del servidor). */
export const ERROR_MESSAGES = {
  admin_forbidden: 'No tienes permiso para esta operación o tu acceso ha sido retirado.',
  reauthentication_required: 'Esta acción exige haber iniciado sesión hace poco. Vuelve a iniciar sesión para continuar.',
  admin_mfa_required: 'Hace falta la verificación en dos pasos para continuar.',
  admin_mfa_not_enrolled: 'Tu cuenta no tiene configurada la verificación en dos pasos. Pide el alta a quien opera el servidor (se hace solo por línea de comandos).',
  admin_mfa_unavailable: 'La verificación en dos pasos no está disponible ahora. Avisa a quien opera el servidor.',
  invalid_code: 'El código no es válido o ya se ha usado.',
  mfa_locked: 'Demasiados intentos fallidos. Espera 15 minutos antes de volver a probar.',
  evidence_withheld: WITHHELD_TEXT,
  version_conflict: 'El caso ha cambiado mientras lo revisabas. Recarga para ver la versión actual.',
  rate_limited: 'Demasiadas peticiones. Espera un momento y vuelve a intentarlo.',
  invalid_credentials: 'Correo o contraseña incorrectos.',
  email_not_verified: 'La cuenta no tiene el correo verificado.',
  account_disabled: 'La cuenta no está disponible.',
  invalid_transition: 'Esa transición no está permitida desde el estado actual.',
  decision_required: 'Para resolver el caso hace falta una decisión registrada coherente: aplica antes una medida (o «Sin infracción»).',
  action_not_permitted: 'Tu rol no permite aplicar esa medida (o con esa duración).',
  invalid_action: 'La medida no es válida para este caso (revisa tipo, duración y objetivo).',
  not_revocable: 'La medida ya no se puede revocar.',
  reviewer_conflict: 'La apelación debe revisarla otra persona distinta de quien aplicó la medida.',
  appeal_resolved: 'La apelación ya estaba resuelta.',
  case_not_found: 'Caso no encontrado o sin acceso.',
  account_not_found: 'Cuenta no encontrada.',
  subject_unavailable: 'La persona denunciada ya no está disponible.',
};
