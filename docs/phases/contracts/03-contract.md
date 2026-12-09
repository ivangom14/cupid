# Contrato de trabajo — Fase 3 (identidad, autenticación y seguridad de acceso)

> Escrito por el orquestador en la 3A. Fuente de verdad de reparto, interfaces y reglas para los subagentes. Decisión de arquitectura: [ADR 0013](../../decisions/0013-identidad-integrada-en-el-backend.md). Documento de fase: [03](../03-identity-and-authentication.md).

## 0. Reglas comunes

- Lee **solo** lo necesario: este contrato, CLAUDE.md y los archivos que vayas a tocar o de los que dependas.
- **Archivos exclusivos** (tabla §5): no edites archivos de otro subagente. Si necesitas un cambio fuera de tu lista, descríbelo en tu informe.
- No hagas commit/push. No contrates servicios. No añadas dependencias fuera de las ya instaladas sin justificarlo en el informe.
- Textos de UI en español; código y comentarios técnicos pueden estar en español o inglés (sigue el estilo del archivo).
- Nunca registres contraseñas, tokens, códigos ni correos completos (logs, excepciones, `repr`).
- Al terminar: ejecuta tus comprobaciones y devuelve un **informe conciso** (≤ 40 líneas): archivos tocados, decisiones, resultados reales de pruebas, pendientes.

## 1. API (fuente de verdad: Python)

Contrato HTTP **ya fijado** en `apps/api/src/cupid_api/modules/identity/presentation/schemas.py` y las firmas de `presentation/routers.py` (stub que devuelve 501). Tipos TS ya generados en `apps/mobile/src/contracts/api.generated.ts`. Cambiar un esquema exige regenerar (`make contracts`) y avisar en el informe.

| Método y ruta | Auth | Respuesta | Errores (`code`) |
|---|---|---|---|
| `GET /legal/documents` | — | `LegalDocuments` | — |
| `GET /auth/providers` | — | `AuthProviders` | — |
| `POST /auth/register` | — | 202 `Accepted` **siempre** que la entrada sea válida (exista o no el correo) | 422 `email_invalid`, `password_too_short/long/common`, `password_contains_email`, `documents_required`, `document_version_outdated`; 429 |
| `POST /auth/email/verify` | — | 200 `AuthResult` (inicia sesión; **cuerpo: `email`, `code`, `password`**; revoca las sesiones previas) | 400 `invalid_or_expired_code` (genérico; también si la contraseña no coincide); 429 |
| `POST /auth/email/resend` | — | 202 siempre | 429 |
| `POST /auth/login` | — | 200 `AuthResult` (también con requisitos pendientes, pero solo con correo verificado) | 401 `invalid_credentials` (genérico); 403 `account_disabled` / `email_not_verified` (solo con contraseña correcta; sin sesión); 429 |
| `POST /auth/refresh` | refresh (cuerpo nativo / cookie web) | 200 `AuthResult` con tokens nuevos | 401 `invalid_refresh_token`, `session_expired`, `session_revoked`; 403 `account_disabled`, `csrf_check_failed`; 409 `refresh_conflict` |
| `POST /auth/logout` | refresh y/o Bearer | 204 (idempotente; borra cookie) | — |
| `POST /auth/password/forgot` | — | 202 siempre | 429 |
| `POST /auth/password/reset` | — | 204; revoca **todas** las sesiones; marca el correo como verificado | 400 `invalid_or_expired_code`; 422 contraseña; 429 |
| `POST /auth/oidc/nonce` | — | `OidcNonce` (un solo uso, 10 min) | 429 |
| `POST /auth/oidc/{apple\|google}` | — | 200 `AuthResult` | 404 `provider_disabled`; 401 `invalid_provider_token`; 409 `link_required`; 403 `account_disabled`; 422 `documents_required` (solo si crea cuenta); 429 |
| `GET /account` | Bearer | `Account` | 401 `not_authenticated`, `token_expired`, `session_revoked` |
| `POST /account/email/verification` | Bearer | 202 | 429 |
| `PUT /account/age` | Bearer | `Account` | 422 `birth_date_invalid`, `birth_date_in_future`, `underage`, `adult_confirmation_required`; 409 `birth_date_locked` (ya declarada con otra fecha) |
| `PUT /account/consents` | Bearer | `Account` | 422 `document_version_outdated`; 409 `consent_required_for_service` (retirar uno obligatorio) |
| `PUT /account/password` | Bearer | 204; revoca las demás sesiones | 401 `invalid_credentials`; 409 `no_password_credential`; 422 contraseña |
| `GET /account/sessions` | Bearer | `SessionList` | — |
| `DELETE /account/sessions/{id}` | Bearer | 204 | 404 `not_found` (también si es de otra cuenta: sin BOLA) |
| `POST /account/sessions/revoke-others` | Bearer | 204 | — |
| `POST /account/identities/{provider}` | Bearer | `Account` | 404 `provider_disabled`; 401 `invalid_provider_token`; 409 `identity_in_use` |
| `DELETE /account/identities/{provider}` | Bearer | `Account` | 404 `not_found`; 409 `last_sign_in_method` |
| `POST /account/deletion` | Bearer | 202 `AccountDeleted` | 401 `invalid_credentials`; 403 `reauthentication_required` (solo social y sesión con más de 10 min) |

Reglas transversales:
- Errores: `application/problem+json` con `code` (`AuthErrorCode`) y `retryAfterSeconds` en 429 (+ cabecera `Retry-After`). Los 422 de Pydantic se mantienen con `errors` y se les añade `code: invalid_request`.
- **Acceso con requisitos pendientes** (`requirements` no vacío): solo `/account*` y `/auth*`. La dependencia reutilizable `require_ready_account` devuelve 403 `account_requirements_pending`; se usará en la Fase 4 para `/me/*` real.
- `requirements`: `verify_email` (correo sin verificar), `accept_documents` (falta la versión vigente de un documento obligatorio), `declare_age` (`ageStatus = undeclared`). Orden de resolución en la app: verificar → documentos → edad.
- Documentos (provisionales, `provisional: true`): `terms_of_use` (contractual, obligatorio), `privacy_notice` (información, obligatorio acusar recibo), `adult_declaration` (obligatorio, se registra al declarar la edad), `sensitive_profile_data` (consentimiento explícito opcional art. 9; requerido en la Fase 4 para activar «Busco pareja»), `marketing_emails` (opcional). Versión inicial `2026-12-dev`.
- Edad: fecha ISO real (bisiestos), no futura, ≥ 18 años según la **fecha UTC del servidor** (el reloj del dispositivo no cuenta). `ageStatus = declared` (nunca `verified` en esta fase). Una vez declarada, otra fecha distinta → 409 `birth_date_locked` (corrección por soporte, documentado); la misma fecha es idempotente.
- Cuenta: `id` UUID estable. `email` normalizado (recorte, NFC, minúsculas; sin quitar puntos ni `+`), único entre cuentas no eliminadas (índice único parcial). Registro concurrente del mismo correo → una sola cuenta (restricción + captura de `IntegrityError`).
- Registro con correo **ya verificado** → mismo 202 y se envía al titular un aviso «ya tienes cuenta». Con correo **sin verificar** → se sustituye la contraseña, se revocan sus sesiones y se envía un código nuevo (la cuenta no tenía titular demostrado). Siempre se calcula un hash Argon2 (tiempos homogéneos).
- Cliente web vs nativo: cabecera `X-Cupii-Client: web|native` (por defecto `native`). En web, `AuthTokens.refreshToken = null` y se emite la cookie `cupii_rt`.
- Eliminación de cuenta: revoca sesiones, borra credenciales, identidades, códigos y nonces; anonimiza la cuenta (`email`, `birth_date` a NULL, `status = deleted`, `deleted_at`). Se conservan: la fila (tombstone sin datos personales), los registros de consentimiento (prueba de cumplimiento, sin datos personales) y los eventos de seguridad sin datos personales (retención 180 días). Correo de confirmación al titular antes de borrar el correo.

## 2. Backend — subagente A (identidad, persistencia, sesiones, OIDC, correo)

Estructura `apps/api/src/cupid_api/modules/identity/`:
- `domain/`: reglas puras (normalización y validación de correo con `email-validator` sin DNS, política de contraseñas + lista de comunes en `domain/common_passwords.txt` o módulo, edad, requisitos, documentos y versiones, códigos de error). Puede mover los `StrEnum` de `schemas.py` a `domain/` y reexportarlos (sin cambiar el OpenAPI).
- `application/`: `IdentityService` / casos de uso con transacciones; puertos `EmailSender`, `PasswordHasher`, `TokenIssuer`, `OidcVerifier`, `RateLimiter`, `Clock`, `BreachedPasswordChecker` (desactivado por defecto); dependencia `current_account` / `require_ready_account` para otros módulos.
- `infrastructure/`: modelos SQLAlchemy, repositorio, `Argon2PasswordHasher`, `JwtTokenIssuer`, `JwksOidcVerifier` (PyJWT `PyJWKClient`, Apple `https://appleid.apple.com` + `https://appleid.apple.com/auth/keys`; Google `accounts.google.com`/`https://accounts.google.com` + `https://www.googleapis.com/oauth2/v3/certs`), `SmtpEmailSender` (stdlib `smtplib` en hilo), `MemoryEmailSender`, `ConsoleEmailSender` (solo development), `InMemoryRateLimiter`, plantillas de correo en español (texto plano).
- `presentation/`: implementar `routers.py` respetando el contrato; `cookies.py`/CSRF; handlers de errores con `code`.
- Migración `apps/api/migrations/versions/0002_identity.py` (reproducible; `upgrade` desde `0001` y `downgrade`). Tablas: `accounts`, `password_credentials`, `auth_identities`, `auth_sessions`, `auth_refresh_tokens`, `email_challenges`, `oidc_nonces`, `consent_records`, `security_events`. PK UUID, FK con `ON DELETE CASCADE` donde corresponda (credenciales, identidades, sesiones, tokens, retos, nonces) y `SET NULL` en eventos; `CHECK` de estados; índices; `timestamptz` en UTC; hashes en `bytea`.
- Configuración (`core/config.py`): `auth_token_secret` (SecretStr; en staging/producción obligatorio, ≥ 32 bytes y distinto del valor de desarrollo), TTLs, `auth_cookie_secure` (por defecto `true`; `false` solo con `APP_ENV` explícito development/test), `email_backend` (`smtp|memory|console`; `console`/`memory` prohibidos en staging/producción), SMTP (`smtp_host`, `smtp_port`, `smtp_username`, `smtp_password` SecretStr, `smtp_starttls`), `email_from`, `apple_client_ids`, `google_client_ids` (listas vacías = proveedor desactivado), `password_hash_*` (parámetros), `rate_limit_enabled`, `trusted_proxy_hops` (0 por defecto). CORS con `allow_credentials=True` y la cabecera `X-Cupii-Client`.
- `main.py` / `api/v1/router.py`: montar el módulo (el sandbox `/me/*` no cambia y **nunca** autentica rutas reales: pruebas que lo demuestren). Contratos: `make contracts` debe seguir al día.
- `docker-compose.yml`: servicio `mailpit` (`axllent/mailpit`, puertos `127.0.0.1:1025` SMTP y `127.0.0.1:8025` UI); la API en Compose usa `SMTP_HOST=mailpit`. `.env.example` (raíz y `apps/api`) con las variables nuevas y valores solo de desarrollo.
- Utilidad de operación: `python -m cupid_api.modules.identity.cli disable|enable <account_id>` (deshabilitar revoca sesiones) y `purge` (retos/nonces/tokens caducados, cuentas sin verificar > 7 días, eventos > 180 días).
- Pruebas (`apps/api/tests/identity/`, PostgreSQL real, `MemoryEmailSender`, reloj inyectable, hasher Argon2 con parámetros mínimos en pruebas): registro, duplicados y concurrencia (`asyncio.gather`), enumeración (respuestas idénticas), verificación (caducado, reutilizado, intentos), login (incorrecto, pendiente, deshabilitado), refresh (rotación, reutilización → revoca, gracia/409, caducidad), logout, reset (revoca sesiones), cambio de contraseña, sesiones (listar, revocar, BOLA entre cuentas), edad (bisiesto, exactamente 18, futuro, bloqueo), consentimientos (versiones, obligatorios), eliminación, rate limiting, OIDC con **JWKS de prueba generado localmente** (firma, `iss`, `aud`, `exp`, `nonce` reutilizado, `link_required`, vinculación explícita), cookies/CSRF web, persistencia tras recrear la app, migraciones (head→base→head y `0001→0002`), sandbox aislado.
- Comprobaciones: `make check-api` y `make contracts-check`.

## 3. Móvil infraestructura — subagente C (sesión, HTTP, almacenamiento, social)

Implementa el contrato `src/session/authContext.ts` y `src/domain/auth/types.ts` (escritos por el orquestador; **no** cambies sus firmas sin avisar).
- `src/data/http/`: cliente `fetch` con `EXPO_PUBLIC_API_URL`, `timeout` (AbortController), cabecera `X-Cupii-Client` (`web` en `Platform.OS === 'web'`), `credentials: 'include'` en web solo para `/auth/refresh` y `/auth/logout`, parseo de problem+json → `AuthError` (`src/domain/auth/types.ts`); error de red → `network`, 502/503/504 → `unavailable`.
- `src/data/auth/`: `AuthApi` (llamadas tipadas con los tipos generados), `tokenStore` (nativo: `expo-secure-store`, clave `cupii.auth.refresh.v1`, `keychainAccessible: AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY`; web: no persiste nada, la cookie la gestiona el navegador; el token de acceso solo en memoria), `SessionManager`: **single-flight** de la renovación (varias peticiones con 401 `token_expired` esperan la misma promesa; un reintento por petición; nunca bucles), reintento ante 409 `refresh_conflict` (una vez, tras 300 ms), renovación proactiva si el acceso caduca en < 60 s; si la renovación falla con 401 → estado `expired` y se borran los tokens.
- `src/session/AuthProvider.tsx`: máquina de estados (`AuthStatus`), restauración al arrancar (`refresh` con el token guardado o la cookie), `providers` desde `GET /auth/providers` combinado con la configuración del cliente (Apple solo si `Platform.OS === 'ios'`, `EXPO_PUBLIC_APPLE_SIGN_IN === 'true'` y el servidor lo tiene; Google solo si el servidor lo tiene **y** hay adaptador nativo, que en esta fase no existe ⇒ `false`), `demoAvailable = appEnv !== 'production'`, modo demo persistido (clave `cupii.auth.demo.v1` en AsyncStorage, sin datos sensibles).
- `src/features/auth/social/`: puerto `SocialSignIn` (`getIdToken(provider, nonce)`), adaptador Apple con `expo-apple-authentication` (iOS; pasa el nonce del servidor tal cual) y adaptador Google **no configurado** (lanza `provider_disabled`) con instrucciones en comentario.
- **Aislamiento por cuenta** del almacenamiento local de demostración: `SessionProvider` y `myProfileRepository` (y `cupii.demo.recommendations.v1` si aplica en `data/mock`) usan claves con prefijo del ámbito: `cupii.scope.<accountId|demo>.<clave>`. `DataSourceProvider` recibe el `scope` (de `useAuth`) y recrea los repositorios al cambiar; `SessionProvider` recarga al cambiar el ámbito y no muestra nada sin ámbito. Las claves antiguas sin ámbito se **borran** una vez al arrancar (documentado: la demo anterior se pierde). `deleteAccount`/`signOut` no borran datos de otros ámbitos; `deleteAccount` borra los del suyo.
- `src/config/env.ts`: `EXPO_PUBLIC_API_URL` ya existe; añade `EXPO_PUBLIC_APPLE_SIGN_IN` si hace falta (sin romper `parseEnv`). En `production` la URL debe ser `https`.
- `app.config.ts`: plugin `expo-secure-store`; `ios.usesAppleSignIn` solo si `EXPO_PUBLIC_APPLE_SIGN_IN === 'true'`.
- Pruebas Jest: cliente HTTP (problem+json, red, timeout), single-flight con N peticiones concurrentes (una sola renovación), sin bucle si la renovación falla, `refresh_conflict`, tokenStore (mock de secure-store), aislamiento de ámbitos (cuenta A ≠ cuenta B ≠ demo), restauración, cierre de sesión sin red.
- Comprobaciones: `cd apps/mobile && npm run lint && npm run format:check && npm run typecheck && npx jest`.

## 4. Móvil pantallas — subagente B (acceso, cuenta, navegación)

Consume **solo** `useAuth()` (`src/session/authContext.ts`) y los tipos de `src/domain/auth/types.ts`; en pruebas inyecta un valor falso con `AuthContext.Provider`.
- `src/domain/auth/` (excepto `types.ts`): `resolveAuthRoute(status, account)` → `AuthRoute`; validación cliente de correo y contraseña (mismas reglas: 10–128, no vacía; las comunes las decide el servidor); `messages.ts`: `code`/fallo → texto en español, sin detalles técnicos.
- `src/features/auth/` (excepto `social/`): pantallas con el sistema de diseño (`Screen footer`, `AppText`, `@/design`, `@/components`; campos ≥ 16 px; acción principal visible a 320×568):
  - **Acceso** (`/auth`): logo, eslogan, «Continuar con Apple» / «Continuar con Google» solo si `providers` lo indica, «Continuar con correo», «Ya tengo cuenta», aviso 18+, enlaces a condiciones y privacidad (pantalla de documentos provisionales), y «Probar la demo sin cuenta» solo si `demoAvailable` (etiquetado «Demo»).
  - **Registro** (correo → contraseña con mostrar/ocultar y `autoComplete`/`textContentType` para gestores → aceptación separada de condiciones y aviso de privacidad, casillas independientes; opcionales aparte) → **Verificar correo** (código de 6 dígitos, `autoComplete="one-time-code"`, reenviar con cuenta atrás 60 s) → **Requisitos** (fecha de nacimiento reutilizando `DateOfBirthField` y `declaredAge` de `@/domain/profile`; casilla «Confirmo que soy mayor de 18 años»; documentos pendientes) → flujo existente (`/welcome` elegir modo → asistente → tutorial → pestañas).
  - **Iniciar sesión**, **¿Olvidaste tu contraseña?** (correo → código + nueva contraseña), confirmaciones, **sesión caducada**, **cuenta deshabilitada**, errores de red/servidor/429 con reintento.
  - Componente `PasswordField` (en `src/components/form/PasswordField.tsx`, archivo nuevo) con botón accesible mostrar/ocultar.
- `src/features/account/`: **Cuenta y seguridad** (desde Perfil → Configuración): correo y estado de verificación, métodos de acceso (vincular/desvincular Apple/Google si disponibles), cambiar contraseña, sesiones activas (revocar una / las demás), privacidad y documentos (estado y versión; opcionales revocables), cerrar sesión, **eliminar cuenta** (texto honesto de lo que se borra y lo que se conserva; confirmación con contraseña).
- `src/app/`: rutas finas `auth/*`, `account/*`; `index.tsx` usa `resolveAuthRoute` antes de la lógica actual (roles → asistente → tutorial → pestañas). `_layout.tsx` envuelve con `AuthProvider` (de C) por fuera de `DataSourceProvider`/`SessionProvider` y pasa el `scope`. Las rutas de la app protegidas redirigen a `/` si `resolveAuthRoute` ≠ `app`.
- `src/features/profile/ProfileScreen.tsx`: entrada «Cuenta y seguridad»; «Reiniciar demo» solo en modo demo (en cuenta real: «Borrar datos de prueba de este dispositivo» del ámbito actual, si se mantiene).
- `src/features/onboarding/WelcomeScreen.tsx` sigue siendo el selector de modo (paso 7); no se rehace el asistente. Si la cuenta tiene `birthDate`, el asistente lo **precarga** (sin bloquearlo en esta fase; documentar).
- Pruebas RNTL de cada pantalla (validación, estados de error, accesibilidad básica, botones sociales ocultos si no están configurados) y de `resolveAuthRoute` (7 estados del enunciado).
- Comprobaciones: las mismas que C.

## 5. Archivos exclusivos

| Subagente | Archivos |
|---|---|
| A (backend) | `apps/api/**` (salvo los archivos del orquestador ya escritos, que puede completar: `presentation/routers.py`, `schemas.py` solo si es imprescindible y regenerando contratos), `contracts/openapi.json` (regenerado), `apps/mobile/src/contracts/*.generated.ts` (regenerados), `docker-compose.yml`, `.env.example`, `infra/**`, `Makefile` (objetivos nuevos `mail-up`, `api-auth`, etc.) |
| C (móvil infraestructura) | `apps/mobile/src/data/http/**`, `apps/mobile/src/data/auth/**`, `apps/mobile/src/session/AuthProvider.tsx` (+ test), `apps/mobile/src/session/SessionProvider.tsx` (+ test), `apps/mobile/src/data/DataSourceProvider.tsx`, `apps/mobile/src/data/createRepositories.ts`, `apps/mobile/src/data/mock/**`, `apps/mobile/src/features/auth/social/**`, `apps/mobile/src/config/env.ts` (+ test), `apps/mobile/app.config.ts`, `apps/mobile/.env.example`, `apps/mobile/src/test/utils.tsx` |
| B (móvil pantallas) | `apps/mobile/src/domain/auth/**` (salvo `types.ts`), `apps/mobile/src/features/auth/**` (salvo `social/`), `apps/mobile/src/features/account/**`, `apps/mobile/src/app/**`, `apps/mobile/src/components/form/PasswordField.tsx` (+ export en `form/index.ts`), `apps/mobile/src/features/profile/**`, `apps/mobile/src/features/onboarding/**`, `apps/mobile/src/features/profile-editor/**` (solo precarga de fecha) |
| D (seguridad y regresión, después) | `apps/api/tests/security/**`, `apps/mobile/e2e/**` o scripts Playwright en el scratchpad, informe de hallazgos |
| Orquestador | este contrato, `docs/**`, README, CLAUDE.md, `domain/auth/types.ts`, `session/authContext.ts`, integración final |

`src/test/utils.tsx` (C) debe ofrecer `renderWithProviders(ui, { auth?: Partial<AuthContextValue> })` que envuelva con `AuthContext.Provider`; B puede usar un envoltorio local mientras tanto.
