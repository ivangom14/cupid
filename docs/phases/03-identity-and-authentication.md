# Fase 3 — Identidad, autenticación y seguridad de acceso

Estado: ✅ implementada · 🧪 probada automáticamente, en Chromium emulado contra la API real y con Docker/Mailpit reales · 🔒 revisión de seguridad final (E) cerrada · 👤 **pendiente de validación del propietario** (Safari del iPhone por HTTPS/Tailscale y Expo Go) · commit autorizado (2026-12-09)
Fechas: 2026-12-09 · Rama `claude/cupii-fase-1-dev-n21oq8` (base `fb49451`) · Commits: `01845cf` (+ registro del hash)
Contrato de trabajo: [contracts/03](contracts/03-contract.md) · Decisión: [ADR 0013](../decisions/0013-identidad-integrada-en-el-backend.md) · Informes de subagentes: [A](contracts/03-report-A.md) (backend) · [B](contracts/03-report-B.md) (pantallas) · [C](contracts/03-report-C.md) (sesión móvil) · [D](contracts/03-report-D.md) (seguridad) · [E](contracts/03-report-E.md) (revisión final)

## Objetivo

Cuentas reales persistidas en PostgreSQL: registro con correo, verificación, inicio y cierre de sesión, sesiones persistentes y renovables, recuperación de contraseña, mayoría de edad declarada, consentimientos versionados, gestión básica de la cuenta y preparación para Apple y Google; probable desde el servidor Ubuntu del propietario y su iPhone.

## Estado inicial verificado (2026-12-09)

- Rama `claude/cupii-fase-1-dev-n21oq8`, árbol limpio, último commit `fb49451` (Fase 2E) con los cambios de la revisión 2E (editor de encuadre, sin intenciones, parche RNW). El propietario validó la Fase 2 al autorizar esta fase.
- Ejecución real: pytest **243/243**, contratos al día, Jest **601/601** (46 suites). PostgreSQL 16 local del contenedor (sin Docker).
- Sin autenticación: solo el sandbox `/api/v1/me/*` (`X-Dev-User-Id`, memoria, ADR 0010). La app no llamaba a la API; todo el estado del usuario estaba en AsyncStorage sin separar por cuenta.
- Discrepancias documentación ↔ código: el INDEX marcaba la 2E sin commit (existe `fb49451`). expo-doctor había pasado de 20/20 a 19/20 por versiones de parche publicadas después de la 2E (corregido, ver «Dependencias»).

## Alcance

Dentro: módulo `identity`, migración `0002_identity`, `/auth/*`, `/account/*`, `/legal/documents`, correo (Mailpit), límites de frecuencia, pantallas de acceso y cuenta, sesión segura móvil/web, aislamiento local por cuenta, modo demo separado, verificación de ID tokens de Apple/Google en el servidor.
Fuera (no implementado): persistencia de perfiles/preferencias/fotos (Fase 4), matchmaking, evaluaciones y matches reales, chat, rankings, notificaciones, monetización, despliegue público, verificación documental/biométrica de edad, textos legales definitivos.

## Bloques

| Bloque | Contenido | Criterios de aceptación | Estado |
|---|---|---|---|
| 3A | ADR 0013; contrato HTTP en Python (esquemas + rutas stub) → OpenAPI → TS; contrato móvil (`domain/auth/types.ts`, `session/authContext.ts`); reparto | ADR aceptado; tipos generados; contrato de subagentes | ✅ |
| 3B | Módulo `identity` (A): modelo, migración, Argon2id, sesiones, correo, OIDC, límites | Migración reproducible; pytest con PostgreSQL real y casos adversariales | ✅ 🧪 |
| 3C | Pantallas (B) e infraestructura de sesión (C) | Flujos contra la API real; sin tokens en AsyncStorage/localStorage; renovación concurrente sin bucles | ✅ 🧪 (emulado) |
| 3D | Requisitos, consentimientos, cuenta, autorización, social, aislamiento, demo | BOLA probado; requisitos bloquean el acceso; demo separado | ✅ 🧪 |
| 3E | Integración E2E, revisión de seguridad (D) y correcciones, documentación | `make check` verde; E2E real; hallazgos corregidos | ✅ 🧪 |

## Funcionalidades implementadas

- **Registro** (correo → contraseña con mostrar/ocultar → condiciones y aviso de privacidad en casillas separadas; opcionales aparte) → **código de 6 dígitos** por correo → **requisitos** (fecha de nacimiento + «Confirmo que soy mayor de 18 años») → elegir modo (pantalla existente) → asistente → tutorial → pestañas.
- **Inicio de sesión** persistente (cerrar y abrir la app/recargar la web mantiene la sesión), **cierre de sesión** que revoca la sesión en el servidor, **recuperación** (correo → código + contraseña nueva; revoca todas las sesiones).
- Estados de navegación: sin sesión, pendiente de verificación, pendiente de edad/documentos, onboarding incompleto, completo, sesión caducada, cuenta deshabilitada (`resolveAuthRoute`).
- **Cuenta y seguridad** (Perfil → Configuración): correo y verificación, métodos de acceso (vincular/desvincular Apple/Google si están configurados), cambiar contraseña, sesiones activas (revocar una o las demás), privacidad y consentimientos (retirada de opcionales), cerrar sesión, **eliminar cuenta**.
- **Modo demostración** sin cuenta (ámbito local `demo`, etiquetado, nunca en producción). Catálogo sintético, fotos, evaluaciones y «Para ti» se mantienen como en la 2E.
- **Aislamiento local por cuenta**: perfil de prueba, borrador, roles, actividad y respuestas de «Para ti» viven en `cupii.scope.<accountId|demo>.*`; otra cuenta en el mismo dispositivo empieza limpia (probado E2E).

## Decisiones

Resumen (detalle en [ADR 0013](../decisions/0013-identidad-integrada-en-el-backend.md) y [contrato §1](contracts/03-contract.md)):
- Autenticación integrada (FastAPI + PostgreSQL); sin proveedor externo ni costes.
- **Argon2id** `argon2-cffi` t=3, m=64 MiB, p=4 (RFC 9106 baja memoria; rehash al iniciar sesión si cambian; staging/producción exigen m ≥ 19 MiB y t ≥ 2). Contraseñas 10–128 caracteres, sin reglas de composición, lista local de comunes y sin el correo; comprobación HIBP por k-anonimato disponible pero **apagada** (no se envía la contraseña; activarla requiere decisión del propietario). Mínimo 10 (no 15 como NIST SP 800-63B rev. 4 para un solo factor): equilibrio de usabilidad documentado; revisar si se añade MFA.
- **Sesión:** acceso JWT HS256 10 min + comprobación de sesión viva en BD (revocación inmediata); refresh opaco 256 bits (SHA-256 en BD), **rotación** con `SELECT … FOR UPDATE`, **reutilización** fuera de 15 s ⇒ sesión revocada, dentro ⇒ 409 `refresh_conflict` (el cliente reintenta una vez); inactividad 30 d, absoluta 90 d.
- **Web:** cookie `cupii_rt` `HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth`, cabecera `X-Cupii-Client: web` y `Origin` permitido (CSRF); acceso en memoria. **Nativo:** refresh en `expo-secure-store` (`AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY`).
- **Códigos** de 6 dígitos (HMAC-SHA-256 en BD, un uso, 5 intentos, 30 min verificación / 15 min recuperación, máx. 20 fallos por cuenta y propósito en 24 h). Sin enlaces: funciona igual en Expo Go y Safari.
- **Antienumeración:** registro, reenvío y recuperación responden 202 idéntico exista o no el correo; siempre se ejecuta Argon2. El titular de un correo ya registrado recibe un aviso «ya tienes cuenta».
- **Antipre-secuestro (corrección F-01):** sin sesión hasta verificar el correo (login → 403 `email_not_verified`); la verificación exige el código **y** la contraseña vigente y revoca las sesiones previas.
- **Apple/Google:** el servidor emite un nonce de un solo uso y valida firma (JWKS), `iss`, `aud`, `exp`, `iat`, `nonce` (PyJWT, solo RS256). Identidad = `(proveedor, sub)`. **Nunca** se vincula por correo: `link_required` y vinculación explícita desde una sesión. Correo de Apple privado: solo se guarda enmascarado en la identidad.
- **Edad:** fecha real (bisiestos), no futura, ≥ 18 según la **fecha UTC del servidor** (el reloj del dispositivo no cuenta), `ageStatus = declared` (nunca `verified` en esta fase); una vez declarada no se cambia desde la app (409 `birth_date_locked`; corrección por soporte).
- **Consentimientos** versionados (`2026-12-dev`, provisionales): obligatorios `terms_of_use` (contractual), `privacy_notice` (información), `adult_declaration`; opcionales revocables `sensitive_profile_data` (art. 9, se exigirá en la Fase 4 para «Busco pareja») y `marketing_emails`. Historial append-only.
- **Eliminación de cuenta:** revoca sesiones y borra credenciales, identidades, retos; anonimiza la cuenta (`email`, `birth_date` = NULL, `status = deleted`). Se conservan: tombstone sin datos personales, historial de consentimientos (prueba) y eventos de seguridad sin datos personales (180 días). Datos locales del ámbito borrados en el dispositivo. Cuando existan perfiles, fotos, preferencias y mensajes en servidor (Fases 4–8), su borrado se encadenará en el mismo caso de uso (`IdentityService.delete_account` → oyentes de cada módulo) y las fotos se borrarán del almacenamiento de objetos.
- **Autorización:** `current_account` / `require_ready_account`; la identidad sale solo del token. El rol Cupido es funcional, no de seguridad. El sandbox `/me/*` (ADR 0010) sigue aislado y no autentica rutas reales.
- Google en la app: la guía vigente de Expo (consultada 2026-12-09) recomienda `@react-native-google-signin/google-signin` o `react-native-nitro-google-signin`, que **no funcionan en Expo Go** (necesitan *development build*); no se añade sin credenciales. Apple: `expo-apple-authentication` (iOS; incluido en Expo Go, con identificadores distintos de la app final). Guía de App Store 4.8: si se ofrece Google como acceso principal en iOS, hay que ofrecer una alternativa equivalente (Apple).

## Cambios en contratos de API

Nuevos (OpenAPI regenerado, tipos TS generados): `GET /legal/documents`; `GET /auth/providers`; `POST /auth/register|email/verify|email/resend|login|refresh|logout|password/forgot|password/reset|oidc/nonce|oidc/{provider}`; `GET /account`; `POST /account/email/verification`; `PUT /account/age|consents|password`; `GET /account/sessions`; `DELETE /account/sessions/{id}`; `POST /account/sessions/revoke-others`; `POST|DELETE /account/identities/{provider}`; `POST /account/deletion`. Errores problem+json con `code` (`AuthErrorCode`) y `retryAfterSeconds`; los 422 de validación llevan `code: invalid_request`. Tabla completa: [contrato §1](contracts/03-contract.md).

## Modelo de datos y migraciones

Migración `0002_identity` (9 tablas; detalle de columnas en el [informe A](contracts/03-report-A.md)): `accounts` (índice único parcial del correo normalizado entre cuentas no eliminadas; CHECK de tombstone), `password_credentials`, `auth_identities` (UNIQUE `(provider, subject)` y `(account_id, provider)`), `auth_sessions`, `auth_refresh_tokens` (hash UNIQUE), `email_challenges` (un reto vivo por cuenta y propósito), `oidc_nonces`, `consent_records` (append-only), `security_events` (sin PII, `SET NULL`). `timestamptz` UTC, hashes `bytea`, `ON DELETE CASCADE` en dependientes. Probado: `base→head→base→head`, `0001→0002→0001`, `alembic check` sin deriva, persistencia tras recrear la app, registro concurrente ⇒ una cuenta.

## Módulos y archivos relevantes

Árbol actualizado en [PROJECT_TREE](../PROJECT_TREE.md). Backend `apps/api/src/cupid_api/modules/identity/{domain,application,infrastructure,presentation}` + `bootstrap.py`, `cli.py`; pruebas `apps/api/tests/identity/` y `tests/security/`. App: `src/data/{http,auth}`, `src/data/storageScope.ts`, `src/session/{AuthProvider,authContext}`, `src/domain/auth`, `src/features/{auth,account}`, `src/app/{auth,account}`, `src/components/form/PasswordField.tsx`. Infra: `docker-compose.yml` (Mailpit), `Makefile` (`env`, `services`, `api`, `app`, `tailnet`, `status`, `stop`, `identity-*`), `infra/scripts/dev-env.sh`.

## Dependencias nuevas

| Dependencia | Dónde | Motivo |
|---|---|---|
| `argon2-cffi` | API | Argon2id (hash de contraseñas recomendado por OWASP/RFC 9106) |
| `pyjwt[crypto]` (+ `cryptography`) | API | JWT de acceso y validación de ID tokens OIDC con JWKS |
| `email-validator` | API | Validación sintáctica de correo (sin DNS) |
| `expo-secure-store` | App | Refresh token en Keychain/Keystore |
| `expo-apple-authentication` | App | Adaptador de Sign in with Apple (iOS), oculto si no está configurado |
| Actualizaciones de parche/menor de Expo SDK 58 (`expo` 58.1.2, `expo-router`, `expo-status-bar`, `@expo/metro-runtime`, `react-native` 0.88.2, `react-native-screens` 4.31) | App | `expo install --fix`: alinear con las versiones que exige el SDK (y Expo Go); el parche de RNW sigue aplicándose |

Descartadas: `expo-auth-session`/`expo-crypto`/`expo-web-browser` (Google ya no se recomienda así), Redis, proveedores gestionados.

## Pruebas ejecutadas y resultados reales (2026-12-09, validación final)

| Tipo | Resultado |
|---|---|
| Automatizado · `make check` (ruff, mypy estricto, pytest, contratos, ESLint, Prettier, tsc, Jest) | ✅ salida 0 · pytest **792 passed, 0 skipped** (incluye identidad, seguridad D y revisión final E con configuración equivalente a producción, concurrencia, migraciones y regresión de las fases 1–2) · Jest **768/768** (66 suites) · contratos al día |
| Automatizado · pytest con el `apps/api/.env` que genera `make env` (secreto aleatorio, cookie `Secure`, CORS de la tailnet) | ✅ 792 passed (las pruebas ignoran ese fichero salvo `TEST_DATABASE_URL`; antes fallaban 4) |
| Automatizado · expo-doctor · export web | ✅ 20/20 · ✅ |
| Automatizado · auditorías | `pip-audit`: sin vulnerabilidades conocidas · `npm audit`: 22 moderadas de herramientas de desarrollo (clasificadas en QUALITY) |
| **Emulado** · Playwright Chromium (UA móvil, toque; 390×844 y 320×568) contra **API real + PostgreSQL real** | ✅ 4 recorridos: registro → verificación → requisitos → modo → asistente → tutorial; recarga conserva la sesión; login erróneo; cuenta, sesiones, privacidad; cierre de sesión (recarga sigue fuera); **aislamiento A/B** en el mismo navegador (B empieza limpio; A conserva lo suyo); recuperación; eliminación y login imposible después; registro abandonado → 403 `email_not_verified` → verificación |
| **Docker real** (en el contenedor) · Compose PostgreSQL + Mailpit + migraciones + API (uv y contenedor) | ✅ registro y recuperación con los **correos leídos de Mailpit** (API de Mailpit); login sin verificar 403; refresh con otro `Origin` o sin `X-Cupii-Client` → 403; cookie `HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth`; reset revoca la sesión; **0 códigos en el log**; `make stop` conserva el volumen |
| Expo con `tailscale serve` (simulado) | ✅ Metro escucha solo en `127.0.0.1`; con `EXPO_PACKAGER_PROXY_URL` el manifiesto de Expo Go apunta a `https://<TS_HOST>` · ❌ Tailscale real no probado |
| Servicios externos reales | ❌ ninguno: Apple/Google con JWKS de prueba; sin SMTP real (solo Mailpit) |
| **WebKit/Safari real, Expo Go, iOS/Android nativos, SecureStore real** | ❌ no probado (no disponible; Playwright solo tiene Chromium): batería manual del README |

Incidencias encontradas y corregidas en la integración: (0) en la validación final, las pruebas de la API leían el `apps/api/.env` del desarrollador (4 fallos con el secreto aleatorio de `make env`) → `tests/conftest.py` las hace herméticas; (1) en web la cookie de sesión se descartaba porque login/verificación/OIDC se pedían sin `credentials: 'include'` (sesión perdida al recargar) → corregido + prueba de regresión; (2) prueba de «menor de 18» que habría fallado los 31 de diciembre → corregida; (3) botón de eliminar cuenta con estilo principal → variante `danger`.

## Hallazgos de seguridad (revisión D) y correcciones

| ID | Gravedad | Hallazgo | Estado |
|---|---|---|---|
| F-01 | Medio-alto | Pre-secuestro: sesión y contraseña del atacante sobrevivían a la verificación del titular | ✅ corregido (sin sesión hasta verificar; verificar exige código + contraseña; revoca sesiones) |
| F-03 | Medio | Bloqueo dirigido del titular por límite solo por correo | ✅ corregido (correo+IP, tope global alto) |
| F-05 | Bajo | Presupuesto de adivinación de códigos reiniciado por reenvíos | ✅ corregido (20 fallos/24 h por cuenta y propósito) |
| F-06 | Bajo | Producción aceptaba SMTP sin STARTTLS con credenciales y `Origin: null` | ✅ corregido |
| F-09 | Info | La app tardaba hasta 10 min en cerrar una sesión revocada | ✅ corregido |
| F-07/F-08 | Info | Sin tope de tamaño de cuerpo en la app; límites por proceso; `trusted_proxy_hops` | Documentado (proxy y Fase 12) |

Verificado sin hallazgos (con prueba): enumeración, fuerza bruta, JWT manipulados (13 variantes), CSRF/CORS, OIDC (15 variantes), BOLA, PII en logs/eventos, entrada hostil sin 5xx, configuración de staging/producción, aislamiento del sandbox. Detalle: [informe D](contracts/03-report-D.md).

## Revisión de seguridad final (E, independiente) y correcciones

Revisión adversarial con pruebas de reproducción (`apps/api/tests/security/review2/`, `*.review2.test.ts(x)`); cada corrección tiene una prueba que fallaba antes. Detalle: [informe E](contracts/03-report-E.md).

| ID | Gravedad | Hallazgo | Estado |
|---|---|---|---|
| E-01 | Media | El tope de 20 códigos fallidos respondía 429 solo en cuentas reales (oráculo de enumeración) | ✅ 400 genérico `invalid_or_expired_code` |
| E-02 | Media | Una renovación en vuelo sobrevivía a `signOut`: podía resucitar la sesión en SecureStore, pisar los tokens de la cuenta siguiente o cerrarla con un 401 tardío | ✅ generación (`epoch`) en `SessionManager` |
| E-03 | Media | Cambio directo de cuenta A→B pintaba un fotograma con la caché de A (limpieza en `useEffect`) | ✅ la caché se vacía durante el render |
| E-04 | Baja | `logger.exception` en el envío SMTP registraba el destinatario | ✅ solo la clase del error |
| E-05 | Baja | Producción aceptaba SMTP remoto sin STARTTLS si no había credenciales | ✅ STARTTLS obligatorio salvo relé en *loopback* |
| E-06 | Baja | Recuperar una cuenta sin verificar dejaba vivo el código de verificación y contaba como del titular las aceptaciones del okupa | ✅ código anulado y aceptaciones retiradas |
| E-07 | Baja | En modo demo el arranque llamaba a `/auth/providers` | ✅ la demo no toca la red de identidad |

Verificado sin hallazgos (con prueba): todas las variantes de pre-secuestro; gracia de 15 s (un token robado ya consumido da 409 sin tokens, sin cookie y sin cambios en BD; fuera de la gracia revoca la sesión); cierre de sesión, recuperación, cambio de contraseña, eliminación y deshabilitación invalidan acceso y refresh aunque el *access token* no haya caducado; configuración equivalente a producción (sandbox ausente y `X-Dev-User-Id` ignorado, 13 configuraciones inseguras que impiden arrancar, secreto de desarrollo rechazado, proveedores sin *client ID* → 404, nada sensible en logs, `require_ready_account` frente a cuentas pendientes); aislamiento entre cuentas y con la demo en el móvil; el catálogo sintético no puede autenticarse. Las 2 pruebas antes omitidas se ejecutan ahora (0 *skips*).

**Decisión documentada (no corregida): respuesta perdida en la renovación.** Si se pierde la respuesta de `/auth/refresh`, el token antiguo es indistinguible de uno robado: dentro de 15 s responde 409 y después revoca la sesión; la persona vuelve a iniciar sesión y no se expone nada. Hacerlo recuperable exigiría una clave de idempotencia (migración) → «antes de la beta».

## Instrucciones de validación

Comandos, HTTPS con Tailscale, correo local y batería manual **S/E** en el [README](../../README.md#probar-la-fase-3-en-tu-servidor-ubuntu-tailscale--https).

### Consultas de soporte (PostgreSQL, sin credenciales ni tokens)

Con `make services` en marcha, desde el servidor (la BD solo escucha en `127.0.0.1`): `docker compose exec db psql -U cupid -d cupid`. Selecciona siempre columnas explícitas; **nunca** `SELECT *` ni `password_credentials.password_hash`, `auth_refresh_tokens.token_hash`, `email_challenges.code_hash` u `oidc_nonces.nonce_hash` (son hashes, pero no deben copiarse ni pegarse en chats o tickets). Comprobado el 2026-12-09 contra el PostgreSQL de Compose.

```sql
-- Cuentas
SELECT id, email, status, age_status, email_verified_at IS NOT NULL AS verified,
       created_at, disabled_at, deleted_at
FROM accounts ORDER BY created_at DESC LIMIT 20;
-- Sesiones de una cuenta (solo metadatos)
SELECT s.id, s.client_type, s.created_at, s.last_seen_at, s.revoked_at, s.revoked_reason
FROM auth_sessions s JOIN accounts a ON a.id = s.account_id
WHERE a.email = lower('ana@example.com') ORDER BY s.created_at DESC;
-- Consentimientos vigentes
SELECT DISTINCT ON (kind) kind, version, status, recorded_at FROM consent_records
WHERE account_id = (SELECT id FROM accounts WHERE email = lower('ana@example.com'))
ORDER BY kind, recorded_at DESC;
-- Eventos de seguridad (sin datos personales en details)
SELECT created_at, event_type, account_id FROM security_events ORDER BY created_at DESC LIMIT 20;
```

Para cambiar el estado de una cuenta usa `make identity-disable|identity-enable ID=<uuid>` (revoca sesiones y deja evento), no `UPDATE` a mano.

## Limitaciones

- Perfiles, preferencias, fotos, roles y actividad siguen **locales** (por ámbito de cuenta) hasta la Fase 4; en web, al recargar se pierde el correo y la contraseña en memoria de un registro sin verificar (hay que volver a iniciar sesión; la app lleva a verificar).
- Apple: código listo, sin credenciales (oculto). Google: solo servidor; en la app requiere *development build*. Ninguno probado con el proveedor real.
- Límites de frecuencia en memoria por proceso (no sirven con varias réplicas); detrás de un proxy configurar `TRUSTED_PROXY_HOPS`. Con `tailscale serve` en desarrollo todos los clientes comparten IP.
- Correo *fire-and-forget* sin reintentos (el usuario puede reenviar); sin cola de salida.
- Edad declarada, no verificada. Textos legales provisionales. Sin CAPTCHA/atestación de app (solo límites).
- Web: cada arranque sin sesión hace un `POST /auth/refresh` que responde 401 (aparece en consola; esperado).
- La insignia «Demo» de la cabecera sigue visible con cuenta real porque Cupido y «Para ti» usan el catálogo ficticio.
- Datos locales por ámbito no se borran al cerrar sesión (sí al eliminar la cuenta o con «Borrar datos de prueba de este dispositivo»); AsyncStorage no está cifrado, pero no contiene secretos.

## Deuda técnica

Clasificada por momento en «Pendientes clasificados». Detalle de la exclusión del catálogo sintético: hoy `createRepositories` importa `data/mock` de forma estática (bloqueado en producción en tiempo de ejecución, pero empaquetado); con la fuente `api` de la Fase 4 se cargará con `require` condicionado a `EXPO_PUBLIC_DATA_SOURCE` para que Metro lo elimine.

## Pendientes clasificados

**Antes de cerrar la Fase 3**
- Validación del propietario con la batería del README en Safari del iPhone (HTTPS por Tailscale) y Expo Go; WebKit, Expo Go y dispositivos físicos **no** se han probado.

**Durante la Fase 4**
- Rutas `/me/*` reales con `require_ready_account` (sustituyen al sandbox) y migración de los datos locales del ámbito a la API.
- `sensitive_profile_data` obligatorio para «Busco pareja»; fecha de nacimiento del perfil desde la cuenta.
- Borrado en cascada de perfil, fotos y preferencias al eliminar la cuenta; exportación de datos (RGPD).
- Ocultar la insignia «Demo» con cuenta real cuando Cupido y «Para ti» dejen de usar el catálogo ficticio.

**Antes de la beta**
- Exclusión del catálogo sintético y sus fotos del paquete de producción (con comprobación en CI).
- Proveedor de correo con dominio propio (SPF/DKIM/DMARC) y cola de salida con reintentos (*outbox* en PostgreSQL).
- Renovación idempotente (respuesta perdida) y tratamiento de un fallo de SecureStore al guardar el refresh rotado.
- Revisar el tope de 20 códigos/24 h (hoy bloquea la verificación o recuperación de ese correo un día) y el barrido del limitador.
- Credenciales de Apple y Google si se aprueban (*development build*), probadas con los proveedores reales.
- Tope de sesiones por cuenta; `device_label` descriptivo sin user-agent; icono `eye-off`.
- Revisión jurídica de textos (condiciones, privacidad, art. 9, conservación, EIPD) y política de conservación aprobada.

**Antes del lanzamiento público**
- Verificación de edad real con base legal (hoy solo declarada).
- CAPTCHA o atestación de app frente a registros automatizados.
- Revisión de seguridad externa (pentest) y textos legales definitivos.
- `TRUSTED_PROXY_HOPS` exacto según el proxy de producción.

**Cuando haya escalado horizontal (varias réplicas)**
- Límites de frecuencia compartidos en PostgreSQL (o Redis si se mide la necesidad; ADR).
- Barrido de retos/tokens caducados (`identity-purge`) como tarea programada única.

## Impacto sobre fases posteriores

- **Fase 4:** rutas `/me/*` reales con `require_ready_account` (sustituyen al sandbox); migración de los datos locales del ámbito a la API; `sensitive_profile_data` obligatorio para «Busco pareja»; la fecha de nacimiento del perfil sale de la cuenta (bloqueada); borrado en cascada de perfil, fotos y preferencias al eliminar la cuenta; exportación de datos (RGPD).
- **Fases 6–8:** `account.id` como clave estable; `security_events` como señal antiabuso; bloqueo/denuncia.
- **Fases 12–13:** límites distribuidos, revisión de seguridad externa, verificación de edad, textos legales, exclusión del catálogo de demo, CAPTCHA/atestación.

## Registro progresivo

- **2026-12-09 · 3A.** Baseline real; ADR 0013; esquemas y rutas stub; `make contracts`; contratos móviles; dependencias. Se descartó `expo-auth-session` para Google. Subagentes A, B y C en paralelo.
- **2026-12-09 · 3B–3D.** A: módulo `identity` + migración + 270 pruebas. C: sesión móvil, single-flight, ámbitos. B: 9 pantallas de acceso + 5 de cuenta + guardas. Orquestador: limpieza de caché de TanStack Query al cambiar de ámbito (encargada a B).
- **2026-12-09 · 3E.** `make check` verde; E2E real en Chromium; corregida la cookie web; versiones de Expo alineadas; revisión D (175 pruebas de seguridad) → correcciones F-01/F-03/F-05/F-06/F-09 por A, B y C; repetición completa de `make check` y E2E en verde; documentación.
- **2026-12-09 · 3F (cierre).** Revisión independiente E (7 hallazgos corregidos, 0 *skips*); entorno del servidor (`make env/services/api/app/tailnet/status/stop`, Compose lee `apps/api/.env`) probado con Docker y Mailpit reales; pruebas herméticas frente a `.env`; ADR 0013 actualizado; validación final completa; commit y push autorizados.
- **2026-12-10 · Validación del propietario (en curso).** Servidor Ubuntu con Docker + Tailscale funcionando; Expo Go carga la app por `https://<TS_HOST>` (la primera carga puede agotar el tiempo mientras Metro compila: «Try again»). Fallo encontrado: el modo demo no tenía forma de volver a la pantalla de acceso (`leaveDemo` sin botón) → «Salir de la demo» en Perfil + prueba.

## Commits

- `01845cf` — Fase 3 completa (código, migración `0002_identity`, pruebas, entorno del servidor y documentación), autorizado por el propietario el 2026-12-09. **GitHub Actions ✅** (ejecución 48423579434: API, app y Docker en verde). Sin PR ni merge.
- Commit siguiente: solo registra este hash y el resultado de la CI.

## Anexo — Batería manual Fase 3 (trasladada desde el README al abrir la Fase 4)

S = Safari (`https://<TS_HOST>`), E = Expo Go; si no se indica, ambos. Usa correos inventados de tu dominio de pruebas o `+alias` de tu correo (los correos se quedan en Mailpit).

| # | Pasos | Resultado esperado |
|---|---|---|
| A1 | Abrir cupii sin sesión | Pantalla de acceso: logo, eslogan, aviso 18+, enlace a documentos, «Probar la demo sin cuenta» (Demo), «Continuar con correo», «Ya tengo cuenta». **Sin** botones de Apple/Google |
| A2 | Documentos (enlace) | Condiciones, privacidad, mayoría de edad y opcionales con la marca «Borrador — pendiente de revisión jurídica» |
| A3 | Continuar con correo → correo inválido / contraseña de 9 caracteres / sin aceptar casillas | Errores claros en español; «Crear cuenta» no envía |
| A4 | Contraseña «contraseña123» o que contenga tu correo | Rechazada con un mensaje comprensible |
| A5 | Registro válido (casillas de condiciones y privacidad marcadas; «novedades» opcional desmarcada) | Pantalla «Verifica tu correo»; llega un correo a Mailpit con un código de 6 dígitos; S: el gestor de contraseñas ofrece guardar/generar |
| A6 | Código incorrecto 1 vez; luego el correcto | Error genérico; con el correcto → «Un último paso» |
| A7 | Reenviar código | Desactivado 60 s; luego envía otro (el anterior deja de valer) |
| A8 | Requisitos: fecha de alguien con 17 años; 29/02 en año no bisiesto; sin la casilla 18+ | No continúa; mensajes claros |
| A9 | Fecha válida + casilla 18+ | Texto «edad declarada» (no verificada) → «Elige cómo usar cupii» |
| A10 | Elegir modo → asistente | La fecha de nacimiento aparece **precargada**; el resto del onboarding es el de la 2E |
| A11 | Cerrar y volver a abrir (S: recargar; E: cerrar Expo Go) | Sigue la sesión, en la misma pantalla lógica |
| A12 | Perfil → Cuenta y seguridad | Correo «Verificado», métodos «Correo y contraseña», sesiones, privacidad, cerrar sesión, eliminar cuenta |
| A13 | Sesiones activas con S y E abiertas a la vez | Aparecen ambas; «Cerrar esta sesión» en la otra → esa app vuelve a «Sesión caducada»/acceso en su siguiente acción |
| A14 | Privacidad: activar y retirar «Datos sensibles del perfil» | Se guarda; los obligatorios no se pueden retirar |
| A15 | Cambiar contraseña (la actual mal; luego bien) | Error genérico; con la buena → hecho; las otras sesiones se cierran |
| A16 | Cerrar sesión | Vuelve al acceso; al recargar sigue fuera |
| A17 | «Ya tengo cuenta» con contraseña mal 3 veces; luego bien | «El correo o la contraseña no son correctos» (igual exista o no el correo); luego entra |
| A18 | Registrarse con un correo **ya registrado** | Misma pantalla «Verifica tu correo» (no revela nada); en Mailpit llega un aviso «ya tienes cuenta», no un código válido |
| A19 | Registrarse, **no** verificar, cerrar; luego «Ya tengo cuenta» | Lleva a verificar con «Tu correo aún no está verificado. Te hemos enviado un código nuevo.» |
| A20 | ¿Olvidaste tu contraseña? → código de Mailpit + nueva contraseña | Hecho; la contraseña antigua ya no sirve; todas las sesiones se cierran |
| A21 | Cuenta B en el mismo dispositivo tras cerrar sesión con A | B empieza limpia (sin borrador, roles ni actividad de A); al volver a A, sus datos siguen |
| A22 | Probar la demo sin cuenta | Etiquetada Demo; funciona sin API; «Reiniciar demo» solo aquí; Perfil → «Salir de la demo» vuelve a la pantalla de acceso (desde el asistente: «Guardar y seguir luego» → Perfil) |
| A23 | `make identity-disable ID=<uuid>` con la sesión abierta | En la siguiente acción: pantalla «Cuenta deshabilitada»; no puede iniciar sesión |
| A24 | Detener la API (Ctrl+C) e intentar iniciar sesión | «No podemos conectar con cupii…» (sin textos técnicos); al arrancarla, funciona |
| A25 | Muchos intentos seguidos (≥ 10) de login con un correo | Mensaje de espera con tiempo; luego vuelve a permitirlo |
| A26 | Eliminar cuenta (contraseña) | Texto de qué se borra y qué se conserva; botón rojo; vuelve al acceso; ese correo/contraseña ya no entra; el correo puede registrarse de nuevo como cuenta nueva |
| A27 | S: tocar campos, doble toque y pellizco en las pantallas de acceso | Sin zoom al enfocar (≥ 16 px), sin desplazamiento lateral, el pie con la acción principal visible con teclado; el zoom de accesibilidad sigue funcionando |

Regresión: repetir M1–M21 de la 2E ([phases/02E, anexo](02E-ux-refinement.md)) y C1–C18 de la 1C ([phases/01C](01C-realistic-demo.md)) en una cuenta real o en la demo. Anota número, dispositivo (modelo, iOS) y navegador si algo falla.
