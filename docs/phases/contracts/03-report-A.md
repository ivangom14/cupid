# Informe técnico — subagente A (backend de identidad, Fase 3)

Estado: implementado y verificado de forma **automatizada** (pytest con PostgreSQL 16 real `cupid_test`, ruff, mypy `--strict`, contratos). No probado con Docker/Mailpit (Docker no disponible aquí) ni con Apple/Google reales (JWKS de prueba local).

## Resultados reales

| Comprobación | Resultado |
|---|---|
| `make check-api` (ruff + ruff format + mypy src tests + pytest) | 513 passed (243 previos + 270 de identidad), ~65 s |
| `make contracts-check` | al día (`contracts/openapi.json` y `*.generated.ts` regenerados con `make contracts`) |
| `alembic check` (modelos = migración) | sin diferencias (también como prueba) |
| Migraciones: `0001→0002→0001`, `base→head→base→head` | probadas (pytest) |
| Humo con uvicorn real + backend `console` (BD `cupid`) | registro 202, verificación 200, cookie `cupii_rt` HttpOnly/SameSite=strict/Path=/api/v1/auth |

## Modelo de datos (migración `0002_identity`)

Todas las marcas de tiempo `timestamptz` (UTC), tomadas del `Clock` inyectable; hashes `bytea`; nombres de restricciones con la convención de `core/db.py`.

- `accounts`: `id uuid PK`, `email text NULL` (minúsculas, ≤254; **índice único parcial** `uq_accounts_email_active WHERE deleted_at IS NULL`), `email_verified_at`, `status` (`active|disabled|deleted`), `age_status` (`undeclared|declared|verified`), `birth_date`, `age_declared_at`, `created_at/updated_at/disabled_at/deleted_at`. CHECK: un tombstone (`deleted`) no puede tener `email` ni `birth_date`.
- `password_credentials`: `account_id PK/FK CASCADE`, `password_hash` (Argon2id PHC).
- `auth_identities`: `id`, `account_id FK CASCADE`, `provider` (`apple|google`), `subject`, `email_hint` (enmascarado, nunca el correo completo). UNIQUE `(provider, subject)` y `(account_id, provider)`.
- `auth_sessions`: `id`, `account_id FK CASCADE`, `client_type` (`native|web`), `device_label` (etiqueta gruesa, nunca el user-agent), `created_at`, `last_seen_at`, `absolute_expires_at` (+90 d), `revoked_at`, `revoked_reason` (CHECK de coherencia).
- `auth_refresh_tokens`: `id`, `session_id FK CASCADE`, `token_hash bytea UNIQUE` (SHA-256, CHECK 32 bytes), `expires_at` (mín. de +30 d y caducidad absoluta), `used_at`.
- `email_challenges`: `account_id FK CASCADE`, `purpose` (`verify_email|reset_password`), `code_hash` (HMAC-SHA-256 ligado a propósito+cuenta), `expires_at`, `attempts`, `consumed_at`. **Índice único parcial**: un solo reto vivo por (cuenta, propósito).
- `oidc_nonces`: `nonce_hash` (SHA-256, UNIQUE), `expires_at`, `consumed_at`. Sin FK a cuenta (el nonce se emite antes de autenticar; ver desviaciones).
- `consent_records` (append-only, `id bigint identity`): `account_id FK CASCADE`, `kind`, `version`, `status` (`accepted|withdrawn`), `recorded_at`.
- `security_events` (`id bigint identity`): `account_id FK SET NULL`, `event_type`, `details jsonb` (solo códigos/proveedor/contadores; sin correo, IP ni user-agent), `created_at`.

## Parámetros de seguridad

- Argon2id (`argon2-cffi`) t=3, m=64 MiB, p=4 por defecto (configurables; rehash en el login si cambian; pruebas con t=1, m=8, p=1). Staging/producción exigen m≥19456 KiB y t≥2. Contraseñas NFKC, 10–128 caracteres, lista local de 341 comunes (+ variantes sin sufijos numéricos/símbolos y alfabeto trivial), no contener el correo (completo o parte local ≥4). Adaptador HIBP k-anónimo apagado por defecto y con *fail-open*.
- Una verificación Argon2 en **todas** las rutas de login y un hash en todo registro (tiempos homogéneos).
- Access JWT HS256, 10 min, `iss/aud/exp/iat/sub/sid` obligatorios, `algorithms=["HS256"]` fijo, expiración comparada con el reloj inyectable; además la sesión debe seguir viva en BD (revocación inmediata).
- Refresh opaco `token_urlsafe(32)` (256 bits), solo SHA-256 en BD, rotación bajo `SELECT … FOR UPDATE` de la sesión; reutilización fuera de 15 s → sesión revocada (401 `session_revoked`) + evento; dentro de 15 s → 409 `refresh_conflict`; inactividad 30 d, absoluta 90 d.
- Códigos de 6 dígitos (`secrets.randbelow`), HMAC con `auth_token_secret`, 1 uso, 5 intentos (contador persistido y con bloqueo de fila), caducidad 30 min (verificación) / 15 min (reset). Un código de verificación no sirve para restablecer (propósito en el HMAC).
- Límite de frecuencia en memoria (ventana deslizante; los intentos denegados no cuentan): login 40/15 min por IP y 10/15 min por correo-HMAC; registro 20/h y 6/h; verificar 30/10 por 15 min; reenviar y olvidé 20/5 por h; reset 30/10 por 15 min; nonce 60/15 min; OIDC 40/15 min; refresh 600/15 min; por cuenta autenticada: cambio de contraseña 10/15 min, eliminación 5/15 min, reenvío de verificación 5/h. 429 con `Retry-After` y `retryAfterSeconds`. `trusted_proxy_hops=0` ignora `X-Forwarded-For`; con N toma la N-ésima entrada por la derecha.
- Web: cookie `cupii_rt` `HttpOnly; SameSite=Strict; Path=/api/v1/auth; Secure` (salvo `auth_cookie_secure=false` con `APP_ENV` explícito development/test); `refreshToken: null` en el cuerpo; si el token viaja en cookie, `X-Cupii-Client: web` + `Origin` ∈ `cors_origins` o 403 `csrf_check_failed`. CORS `allow_credentials=True` con lista explícita de cabeceras.
- OIDC: PyJWT + `PyJWKClient` (caché), solo RS256, `iss`/`aud` (lista de client IDs)/`exp`/`iat` con tolerancia 60 s, nonce de servidor (10 min, un solo uso atómico con `UPDATE … RETURNING`) aceptado en bruto o como SHA-256 hex; nunca vincula por correo (409 `link_required`); una cuenta sin verificar con ese correo es reemplazada (nadie la poseía).
- Configuración: `auth_token_secret` explícito, ≥32 bytes y distinto del de desarrollo en staging/producción; `email_backend=memory` prohibido en staging/producción y `console` fuera de development; `auth_cookie_secure=false` solo con `APP_ENV` explícito development/test.

## Pruebas (270 en `apps/api/tests/identity/`, PostgreSQL real, tablas truncadas entre pruebas)

- `test_registration.py` (37): registro/202, normalización, política de contraseñas (11 casos), documentos, antienumeración (respuestas idénticas), sustitución de cuenta sin verificar, aviso al titular, concurrencia (`asyncio.gather`), reutilización del correo tras eliminar.
- `test_verification_login.py` (22): código erróneo/desconocido/caducado/de un solo uso/5 intentos/concurrencia, hash en BD, login genérico, deshabilitado, rehash, NFKC.
- `test_sessions.py` (27): JWT (claims, TTL, manipulado, `alg=none`, secreto ajeno), rotación, reutilización, gracia (409 y límites), refresh concurrente, caducidad 30 d/90 d, logout idempotente, listar/revocar, BOLA, revoke-others.
- `test_password_age_consents_deletion.py` (48): olvidé/reset (revoca todo, verifica el correo, no quema el código con contraseña débil), cambio de contraseña, edad (bisiestos, exactamente 18, futuro, formatos, bloqueo), consentimientos (versiones, obligatorios, atomicidad, historial), eliminación (tombstone, qué se conserva), reautenticación social.
- `test_oidc.py` (31): JWKS local RSA; firma, `iss`, `aud`, `exp`, `iat`, `alg=none`, confusión HS256 con clave pública, nonce reutilizado/concurrente/caducado/discordante, `link_required`, vinculación/desvinculación, `identity_in_use`, `last_sign_in_method`, proveedor desactivado, JWKS caído.
- `test_web_cookies.py` (16): atributos de cookie, rotación, CSRF (7 variantes), limpieza de cookie, CORS con credenciales.
- `test_rate_limit.py` (13), `test_dependencies_sandbox.py` (10: `current_account`, `require_ready_account`, `X-Dev-User-Id` ignorado en `/account`, el token no autentica `/me`), `test_config_domain_units.py` (45), `test_persistence_db_ops.py` (21: persistencia tras recrear la app, restricciones CHECK/UNIQUE/FK, migraciones, deriva modelo/migración, eventos y logs sin PII, SMTP real contra servidor local mínimo, correo tras commit, CLI, purga).

## Decisiones y desviaciones (para el orquestador)

1. **Cambios de esquema HTTP** (regeneré contratos): `POST /auth/refresh` y `POST /auth/logout` aceptan cuerpo opcional (el cliente web envía solo la cookie); `/auth/logout` declara además 403 (`csrf_check_failed`); se documenta el esquema `HTTPBearer`. Paths, modelos y códigos de estado del contrato no cambian; los 422 llevan `code: invalid_request` (también los del sandbox).
2. Las enumeraciones se movieron a `domain/vocabulary.py` y `schemas.py` las reexporta (OpenAPI intacto).
3. `consent_records` y `security_events` usan `bigint identity` (orden de registros) en lugar de UUID; `oidc_nonces` no tiene FK a cuenta, por lo que la eliminación de cuenta no puede borrar nonces (caducan en 10 min y los purga el CLI).
4. Las pruebas de `test_config.py`, `test_openapi.py` y `profiles/test_sandbox_gating.py` pasan ahora `auth_token_secret` en producción/staging (nueva guarda); es el único cambio en pruebas existentes.
5. Ruff: `tests/**` ignora S608/E501/RUF001; `domain/vocabulary.py` ignora S105 (códigos de error, no secretos).
6. `docker-compose.yml`: servicio `mailpit` (`axllent/mailpit:v1.21`, puertos solo en 127.0.0.1; **no verificado** sin Docker; `docker compose config` valida). Makefile: `mail-up`, `mail-down`, `api-auth`, `identity-purge|disable|enable`.
7. Dependencias nuevas: ninguna adicional (`cryptography` ya llega con `pyjwt[crypto]`; se usa en las pruebas para generar el JWKS).

## Pendientes y límites conocidos

- Rate limiting en memoria por instancia (ADR 0013); con varias réplicas hay que moverlo a PostgreSQL/Redis.
- Intentos de edad `underage` repetidos no bloquean la cuenta (se registra el evento `age_rejected`); una declaración falsa sigue siendo posible por diseño (edad declarada, no verificada).
- Textos legales provisionales; Google/Apple reales sin probar (requieren client IDs); entrega SMTP real solo verificada contra un servidor SMTP de prueba local, no contra Mailpit.
- El envío de correo es *fire-and-forget* en segundo plano: un fallo de SMTP se registra (sin datos) pero no se reintenta; una caída del proceso entre commit y envío pierde el correo (el usuario puede reenviar).
- Sin tope de sesiones simultáneas por cuenta.
- `make api-auth`/Compose y la UI de Mailpit pendientes de probar en una máquina con Docker.

## Correcciones de la revisión D

- **F-01 (pre-secuestro):** `login` con contraseña correcta y correo sin verificar → 403 `email_not_verified` (sin sesión; contraseña incorrecta sigue siendo 401 genérico). `POST /auth/email/verify` exige ahora `password`: se hace siempre una verificación Argon2 y, si la contraseña no es la credencial vigente, se trata como código incorrecto (400 genérico, consume un intento). Al verificar se revocan todas las sesiones previas (`email_verified`). Una re-inscripción del atacante sustituye la contraseña, así que la verificación de la víctima falla en vez de entregarle la cuenta. `/account/email/verification` se conserva, pero hoy es inalcanzable en la práctica: las cuentas OIDC tienen siempre correo verificado por el proveedor o `NULL` (un correo no verificado del proveedor no se guarda) y las de contraseña no tienen sesión hasta verificar.
- **F-03:** login/verify/reset limitan por (HMAC correo, IP) 10/15 min, por IP (igual que antes) y por correo con tope global 100/15 min.
- **F-05:** tope acumulado de 20 códigos erróneos por cuenta y propósito en 24 h (cuenta eventos `code_failed`; los reenvíos no lo reinician) → 429 `rate_limited` con `retryAfterSeconds`/`Retry-After`. Efecto lateral aceptado: ese 429 solo aparece en cuentas existentes, pero antes se alcanzan los límites por IP/correo.
- **F-06:** `cors_origins` con `null` se rechaza en cualquier entorno; `*` también en staging; staging/producción exigen `SMTP_STARTTLS=true` si hay credenciales SMTP.
- Contrato: nuevo código `email_not_verified`; `VerifyEmailRequest.password`. Contratos y tipos TS regenerados (afecta a B/C: la pantalla de verificación debe enviar la contraseña y manejar 403 `email_not_verified` en el login).
