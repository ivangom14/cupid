# Informe E — Segunda revisión de seguridad independiente (Fase 3)

Método: cada hipótesis se reprodujo con una prueba automatizada antes de corregir (falla antes, pasa después). PostgreSQL 16 real (`cupid_test`). No se probó en dispositivo; la parte móvil es Jest (emulado).

## Resultados reales
- API: `ruff check`, `ruff format --check`, `mypy src tests` limpios; `pytest`: **792 passed, 0 skipped** (antes 688 passed + 2 skipped + 4 xfailed del informe D, ya sin xfail).
- Móvil: `eslint`, `prettier --check`, `tsc --noEmit` limpios; Jest: **66 suites, 768 tests passed**.
- `make contracts-check`: al día (no cambió ningún esquema HTTP).
- Pruebas nuevas: `apps/api/tests/security/review2/` (7 ficheros, ~90 casos) y, en móvil, `data/auth/sessionManager.review2.test.ts`, `session/AuthProvider.review2.test.tsx`, `features/auth/ScopedProviders.review2.test.tsx`.

## Hallazgos corregidos

| Id | Gravedad | Hallazgo | Reproducción | Corrección |
|---|---|---|---|---|
| E-01 | Media | Oráculo de existencia: tras 20 códigos fallidos acumulados (verificación/reset) las cuentas reales respondían 429 y los correos inexistentes seguían en 400. | `test_enumeration.py::test_cumulative_code_cap_is_not_an_account_existence_oracle` (3 casos) | `service._check_code`: agotado el presupuesto se responde con el 400 genérico `invalid_or_expired_code` (ni siquiera el código correcto pasa hasta 24 h). Actualizada `test_cumulative_failed_code_cap_survives_resends`. |
| E-02 | Media | Una renovación en vuelo sobrevivía a `signOut`: re-guardaba el refresh en SecureStore (sesión resucitada al reiniciar), pisaba los tokens de otra cuenta que entraba después o su 401 tardío cerraba la sesión de la nueva cuenta. | `sessionManager.review2.test.ts` (4 casos) | `SessionManager`: contador de generación (`epoch`) que sube en `adopt`/`clear`; la renovación obsoleta no guarda tokens, no notifica ni cierra sesión; `inflight` se descarta. |
| E-03 | Media | Fuga entre cuentas por un fotograma: `ScopedProviders` vaciaba la caché de TanStack Query en `useEffect`, tras pintar los hijos (p. ej. «Para ti» con `staleTime: Infinity` mostraba decisiones de A a B en un cambio directo). | `ScopedProviders.review2.test.tsx` (frame con `dismissed` en B) | Se vacía durante el render, antes de que los hijos lean la caché (idempotente, solo ante cambio de ámbito). |
| E-04 | Baja | PII en logs: `SmtpEmailSender` hacía `logger.exception`; `SMTPRecipientsRefused` incluye la dirección y la respuesta del servidor. | `test_production_config.py::test_smtp_failures_log_neither_address_nor_code` | Solo se registra la clase del error (`error_class`). |
| E-05 | Baja | Producción aceptaba SMTP remoto sin STARTTLS cuando no había credenciales (los códigos viajaban en claro). | `test_insecure_deployed_configuration_does_not_boot[smtp_starttls False sin credenciales]` | `config._identity_guard`: staging/producción exigen `SMTP_STARTTLS=true` salvo relé en loopback. |
| E-06 | Baja | Pre-secuestro: tras recuperar con «olvidé mi contraseña» una cuenta sin verificar (a) el código de verificación pendiente seguía vivo y (b) las aceptaciones de condiciones del okupa se atribuían al titular. | `test_prehijack.py::test_reset_of_unverified_account_invalidates_every_earlier_secret`, `::test_consents_recorded_by_the_squatter_do_not_speak_for_the_owner` | `reset_password`: invalida los retos de verificación y registra como retirado lo aceptado antes de probar la titularidad (el titular debe aceptar de nuevo; queda rastro). |
| E-07 | Baja | En modo demo el arranque llamaba a `GET /auth/providers` (CLAUDE.md: la demo no toca la API). | `AuthProvider.review2.test.tsx` | `AuthProvider`: en demo no se piden proveedores al arrancar. |
| E-08 | Info | Las 2 pruebas omitidas (skip) eran obsoletas. | — | Staging ya rechaza `*` (se ejecuta); el caso «true canónico» se movió a una prueba positiva. 0 skips. |

Ficheros de producción tocados: `apps/api/src/cupid_api/core/config.py`, `modules/identity/application/service.py`, `modules/identity/infrastructure/email_senders.py`, `apps/mobile/src/data/auth/sessionManager.ts`, `src/session/AuthProvider.tsx`, `src/features/auth/ScopedProviders.tsx`. Pruebas existentes ajustadas: `tests/security/test_bola_exposure_config.py`, `test_enumeration_and_bruteforce.py`.

## Verificado sin hallazgos (con prueba)
- Pre-secuestro: atacante registra→víctima registra; re-registro intermedio; víctima con reset sobre cuenta sin verificar (verifica, revoca sesiones aunque existieran, anula la contraseña del atacante); re-registro posterior solo envía aviso; Google/Apple con ese correo sustituye la cuenta sin verificar; el atacante nunca obtiene sesión antes de verificar.
- Gracia de 15 s: un refresh robado ya consumido da 409 sin tokens, sin cookie y sin cambios en BD (tokens, sesiones, eventos), también con cookie web y con generaciones anteriores; fuera de la gracia revoca la sesión (incluido el token legítimo nuevo y el acceso vivo) solo en esa sesión; la gracia no se encadena; 8 refresh concurrentes → 1 ganador.
- Logout, reset, cambio de contraseña (solo las otras sesiones), eliminación y deshabilitación (enable no resucita) invalidan acceso (aún sin caducar) y refresh; cookie borrada con los mismos atributos y `Max-Age=0`.
- Producción (`app_env=production`, secreto fuerte, SMTP+STARTTLS, cookie Secure): sandbox `/me/*` ausente y `X-Dev-User-Id` sin efecto; token firmado con el secreto de desarrollo inútil; 13 configuraciones inseguras no arrancan (también vía variables de entorno); Apple/Google sin client IDs → `/auth/providers` false y `/auth/oidc/*` y vinculación 404 `provider_disabled`; códigos/correos/contraseñas ausentes de logs y stdout; OpenAPI sin secretos; cuentas pendientes (sin edad, sin documentos, sin verificar) rechazadas por `require_ready_account` en una ruta de prueba.
- Límites por cuenta/IP idénticos para correos existentes e inexistentes; `security_events` sin PII tras los flujos de recuperación.
- App: aislamiento A/B/demo (perfil, borrador, roles, veredictos, «Para ti», caché), eliminación solo de su ámbito, catálogo sintético sin correo/credenciales/ids de cuenta, operaciones de cuenta en demo fallan localmente sin red.

## Pérdida de respuesta del refresh (decisión documentada)
Si el servidor rota pero la respuesta se pierde, el token antiguo es indistinguible de uno robado: dentro de 15 s da 409 (el cliente reintenta una vez y propaga el error sin borrar nada); pasada la gracia, presentarlo revoca la sesión y el usuario debe iniciar sesión de nuevo (sin exposición de datos). Hacerlo recuperable exigiría una clave de idempotencia por intento almacenada en `auth_refresh_tokens` (migración + contrato); no se hizo por salir del alcance de archivos permitidos. Probado en `test_lost_response_is_recoverable_only_by_signing_in_again`.

## Riesgos residuales
- Bloqueo dirigido: 20 códigos erróneos contra un correo bloquean 24 h su verificación/reset (necesario para limitar la adivinación de 6 dígitos); el login con contraseña sigue disponible. Si hay cuenta sin verificar okupada, el titular aún puede volver a registrarse o usar Google/Apple.
- Con varias réplicas el limitador en memoria deja de ser exacto (ADR 0013); el tope acumulado de códigos sí es global (BD).
- El limitador en memoria barre solo claves caducadas (`_MAX_KEYS`): un atacante con muchas IPs puede crecer la memoria.
- Un `IntegrityError` no capturado podría volcar el correo en el log de excepciones (`unhandled exception`); no hay ruta conocida.
- Si `SecureStore` falla al guardar el refresh rotado, el token almacenado queda consumido (la siguiente restauración revoca la sesión).
- Documentación pendiente del orquestador: ADR 0013 (E-01: el tope de códigos responde 400 genérico, no 429; E-05: STARTTLS obligatorio salvo loopback).
