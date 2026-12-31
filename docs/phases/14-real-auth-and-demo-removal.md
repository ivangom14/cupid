# Fase 14 — Autenticación real, retirada del modo demo y preparación para usuarios reales

Estado: 🛠 🧪 **Implementada; pendiente de tu validación** · Inicio y fin: 2026-12-30 · Commit: ver `git log` (autorizado por el propietario el 2026-12-30).

Encargo del propietario (2026-12-30), que **sustituye** el contenido previsto de la Fase 14 en el ROADMAP («Beta privada y publicación», que pasa a ser la siguiente fase y **no se empieza** sin autorización). Restricciones: sin commit, push, PR, despliegue, servicios contratados, correos reales, datos de producción ni borrar fixtures de prueba.

## Objetivo
Que la app solo tenga acceso real (correo + contraseña, verificación, recuperación, sesiones; Google y Apple cuando haya credenciales), retirar por completo el modo demo y dejar unas cuentas de prueba controladas `*full@example.com` para el propietario, aisladas y sin correos.

## Punto de partida (auditoría real del código, no de la documentación)

| Funcionalidad | Antes de la Fase 14 | Ahora |
|---|---|---|
| Registro, verificación por código, inicio/cierre de sesión, recuperación, cambio de contraseña, sesiones y dispositivos, eliminación | **Ya existían** (Fase 3, ADR 0013) y estaban probados | Sin cambios funcionales; revisados. Las cuentas de prueba se excluyen de forma central |
| Correo | SMTP sencillo de texto, sin reintentos ni TLS implícito; la configuración aceptaba remitentes `.local` en producción | SMTP con STARTTLS **o** TLS implícito, tiempo de espera, reintentos transitorios sin duplicados, HTML con la marca, `Reply-To`, cabeceras automáticas, registro sin datos personales; staging/producción exigen remitente de dominio real |
| Google | API lista (OIDC); **la app no tenía flujo** («Google never») | Flujo real en la app con `expo-auth-session` (web y nativo con PKCE); sin credenciales no se muestra |
| Apple | API lista; app solo iOS nativo | Igual (web/Android y revocación del token pendientes: requieren cuenta de Apple) |
| Demo | Botón «Probar la demo sin cuenta», ámbito local, datos ficticios, baraja local, fotos de prueba, reinicio | **Retirada** |
| Cuentas `*full@example.com` | 10 cuentas de la «demo completa» con contraseña común, que **sí recibían correos** y se mezclaban con cualquier cuenta | Cuentas de prueba controladas: marca en BD, sin correos, cohorte aislada, nunca en producción |

## Funcionalidades implementadas

### Bloque 1 — Cuentas de prueba controladas (API)
- Patrón único `identity/domain/test_accounts.py` (`is_test_account_email`, `SQL_PATTERN`).
- `accounts.is_test_account` + `CHECK ck_accounts_test_account_pattern` + índice parcial (migración **0017**: relleno de las existentes sin verificarlas ni tocar sus datos).
- Alta pública y OIDC rechazan el patrón (`422 email_reserved`, nuevo código en el catálogo y mensaje en la app). Reenvío y recuperación no emiten códigos para el patrón.
- `identity/application/test_accounts.py`: `ensure_test_account` (crea verificada o adopta sin duplicar: marca, verifica, cierra sesiones previas, fija la contraseña), `reset_test_account_password`, `list_test_accounts`. CLI `test-account`, `test-account-password`, `test-accounts` y objetivos `make` homónimos.
- `Settings.test_accounts_allowed` (producción siempre `False`; desarrollo/test por defecto; staging solo explícito) y `test_accounts_password()`. Guardas: producción con `TEST_ACCOUNTS_ENABLED=true` no arranca; staging exige `TEST_ACCOUNT_PASSWORD` propia ≠ `123456ivan`. En un entorno sin permiso, una cuenta marcada no inicia sesión ni refresca (403/401) y se cierran sus sesiones.
- `devtools/showcase.py` (las 10 cuentas, `make cuentas-prueba`, antes `demo-completa`) usa la contraseña de la configuración y marca las cuentas.

### Bloque 2 — Correo real (API)
- `SuppressingEmailSender` envuelve **cualquier** remitente; `drain_outbox` también descarta el patrón (dos capas, porque las pruebas sustituyen el remitente).
- `SmtpEmailSender`: STARTTLS/TLS implícito exclusivos, `SMTP_TIMEOUT_SECONDS`, `EMAIL_MAX_ATTEMPTS`/`EMAIL_RETRY_BASE_SECONDS` (espera exponencial solo ante 4xx, desconexión o tiempo agotado), un `Message-ID` por mensaje en todos los intentos, `Date`, `Reply-To`, `Auto-Submitted: auto-generated`, `X-Auto-Response-Suppress`, multiparte texto + HTML.
- Plantillas con la marca (Verbena, estilos en línea, sin imágenes remotas ni seguimiento) para verificación, recuperación, «ya tienes cuenta», contraseña cambiada y cuenta eliminada.
- Guardas: staging/producción exigen `EMAIL_BACKEND=smtp` y `EMAIL_FROM` de dominio real (no `.local`, `localhost`, `example.com`).

### Bloque 3 — Aislamiento de la cohorte de prueba (API)
- `identity.application.facts`: `AccountFacts.test_account`, `test_account_ids()`, `same_cohort()`.
- `safety.application.policy`: `authorize_pairs` y `authorize_cupid_members` exigen la misma cohorte (bloqueo, denuncia, chat, recomendaciones y evaluaciones pasan por aquí); `same_cohort` y `test_accounts_among` para el resto de módulos.
- Emparejamiento: el predicado de búsqueda y la selección de asignaciones filtran por cohorte. Ranking y «Descubrir Cupidos» se calculan por cohorte; la página del ranking solo cuenta participantes de la cohorte de quien mira.
- Estadísticas de negocio (`matchmaking-stats`, `evaluations-stats`, `connections-stats`) excluyen la cohorte (`testAccountsExcluded`).

### Bloque 4 — App sin demo + Google
- Retirados: `enterDemo`/`leaveDemo`/`demoAvailable`, estado y ámbito `demo`, `DemoBadge`/`SimulatedBadge`, `DemoCupidScreen` + `useEvaluationDeck` + `DeckSummary`, registro local de votos (`recordVerdict`, `activity`, `resetDemo`), fotos de prueba en `PhotoManager`, `localImport` (dependía del mock), notas «Perfil de prueba», «Reiniciar demo», «Salir de la demo», textos «modo demo» en estados vacíos, etiqueta «Perfil ficticio».
- `createRepositories(transport)` solo API; `EXPO_PUBLIC_DATA_SOURCE≠api` falla («retired in phase 14»); se borran las claves locales antiguas de la demo.
- ESLint prohíbe importar `data/mock` en todo `src/` salvo pruebas; `src/test/noDemoInRuntime.test.ts` lo comprueba junto con los textos de demo.
- Google: `features/auth/social/googleAdapter.ts` (web: `id_token` implícito con `nonce`; nativo: código + PKCE, esquema invertido del *client id*), variables `EXPO_PUBLIC_GOOGLE_{WEB,IOS,ANDROID}_CLIENT_ID`, esquemas en `app.config.ts`, plugin `expo-web-browser`.
- Pruebas: el arnés usa una cuenta ficticia con sesión (`FIXTURE_SCOPE`, `fixtureKey`); se retiraron las pruebas exclusivas de la demo y se reescribieron contra la API simulada las que cubrían comportamiento real (gestos multitáctiles de Cupido, aislamiento por ámbito, sesión).

### Bloque 5 — Portada animada y casillas legales (petición del propietario tras probar en el iPhone)
- `features/auth/LandingHero.tsx`: escena breve en bucle tipo *reel* (2 parejas ilustradas × 3 tiempos de 2,8 s): «Tus amistades proponen» → «La comunidad: ¡Flechazo!» → «Y tú decides» (las polaroids se juntan y aparece «¡Hola!»), con círculos de color en movimiento sobre fondo noche. Solo personajes ilustrados (`Portrait`; se añaden Noa y Leo a `illustratedPeople.ts`), nunca fotos; todo en el hilo de UI con Reanimated; con «reducir movimiento», fotograma fijo y texto completo; accesible como una imagen con descripción. Comprobado en Chromium a 390×844 y 320×568.
- «Continuar con Apple» y «Continuar con Google» se muestran siempre (petición del propietario); sin credenciales quedan **desactivados** con el aviso «Muy pronto podrás entrar con … De momento, usa tu correo.». Nada se simula: un botón inactivo no llama a ningún proveedor ni a la API.
- Las casillas de aceptación ya no muestran «Versión … · borrador»; la versión y la marca de borrador siguen en «Leer los documentos» (`/auth/legal`), como exige la regla de textos provisionales.

### Bloque 14B — Teléfono (SMS) y vinculación de métodos de acceso (encargo del 2026-12-31)

Encargo: «Ampliación de métodos de registro e inicio de sesión» (correo, teléfono + SMS, Apple, Google; varios métodos por cuenta; sin fusiones automáticas; sin SMS reales ni servicios de pago; sin commit ni push). Decisión: [ADR 0033](../decisions/0033-telefono-y-vinculacion-de-metodos.md). Contrato de la app: [14B-contract](contracts/14B-contract.md) (subagente móvil con archivos exclusivos `apps/mobile/**`).

**Análisis previo (código real):** ya existían correo + contraseña completos y Apple/Google por OIDC con vinculación explícita y guarda de último método. Faltaban: teléfono en todas las capas, añadir correo/contraseña a cuentas sociales o de teléfono, quitar la contraseña, gestión unificada en la app y el teléfono en la guarda B-01.

**API (`identity`):**
- `domain/phone.py` (normalización E.164 con `phonenumbers`, solo móviles de regiones permitidas, máscara), `application/methods.py` (casos de uso: código y verificación de teléfono, vincular/cambiar/quitar número, añadir correo, primera contraseña, quitar contraseña), puerto `SmsSender` + adaptadores `memory`/`file`/`twilio` (`infrastructure/sms_senders.py`, `sms_templates.py`), configuración `SMS_*`/`TWILIO_*` con guardas.
- Regla única de «nunca sin método» (`_sign_in_method_count`) usada al quitar teléfono, identidad o contraseña; una cuenta con correo sin verificar **y otro método** ya no se borra ni por OIDC ni por la purga (`_is_disposable_unverified`).
- Rutas: `POST /auth/phone/code`, `POST /auth/phone/verify`, `POST /account/phone/code`, `PUT|DELETE /account/phone`, `POST /account/email/code`, `PUT /account/email`, `POST /account/password/setup`, `POST /account/password/removal`. `AuthProviders` añade `phone`/`phoneRegions`; `Account.methods.phone` (enmascarado). Códigos de error nuevos: `phone_invalid`, `phone_not_supported`, `phone_in_use`, `email_in_use`, `email_already_set`, `password_required`.
- Migración `0018_phone_sign_in` (reversible, probada arriba/abajo/arriba): `accounts.phone` + `phone_verified_at` (E.164, único entre activas), tabla `phone_challenges` (solo HMAC), `email_challenges.target_email` + finalidad `add_email`, `evasion_guards.identifier_kind` admite `phone`.

**App:** portada con Apple, Google y Teléfono, separador «o», «Continuar con correo» y «Ya tengo cuenta» (desactivados los no operativos; el aviso «Muy pronto…» solo nombra esos); flujo `/auth/phone` en dos pasos (prefijo con España por defecto, código con autorrelleno SMS, reenvío con cuenta atrás y `Retry-After`, aceptación de documentos para cuentas nuevas sin gastar el código); enlace «Entrar con tu teléfono» en el inicio de sesión; «Métodos de acceso» en «Cuenta y seguridad» (`/account/phone`, `/account/email`, quitar con confirmación, nunca el único método, mensajes de conflicto que explican que no se unen cuentas).

**Configuración externa pendiente:** proveedor SMS (de pago, requiere autorización) — ver [AUTH_PROVIDERS](../AUTH_PROVIDERS.md#teléfono-y-sms-bloque-14b-adr-0033). Hasta entonces `SMS_PROVIDER=disabled` y el método aparece desactivado; en desarrollo se puede probar con `SMS_PROVIDER=file`.

## Módulos y archivos relevantes
- API: `identity/domain/test_accounts.py`, `identity/application/{test_accounts,service,facts,ports}.py`, `identity/infrastructure/{models,email_senders,email_templates}.py`, `identity/{bootstrap,cli}.py`, `core/config.py`, `migrations/versions/0017_test_accounts.py`, `safety/application/policy.py`, `matchmaking/infrastructure/search.py`, `matchmaking/application/{assignment,queries,evaluation_hooks}.py`, `evaluations/application/queries.py`, `connections/application/stats.py`, `reputation/application/{ranking,service,spotlight}.py`, `devtools/showcase.py`.
- App: `config/env.ts`, `app.config.ts`, `session/{AuthProvider,authContext,SessionProvider}.tsx`, `domain/auth/*`, `data/{createRepositories,DataSourceProvider,storageScope,repositories}.ts`, `data/mock/scope.ts`, `features/auth/{LandingScreen,social/*}`, `features/cupid/CupidScreen.tsx`, `features/profile/ProfileScreen.tsx`, `features/profile-editor/*`, `features/profile-photos/*`, `features/safety/*`, `eslint.config.js`, `src/test/{utils.tsx,noDemoInRuntime.test.ts}`.
- Pruebas nuevas de la API: `tests/identity/test_test_accounts.py` (14), `tests/matchmaking/test_test_account_cohort.py` (3), `test_deployed_envs_require_a_real_sender_domain` (3).
- Infra/E2E: `infra/e2e/phase12_app_browser.js` (comprueba que no existe la demo). `Makefile`: `test-account*`, `cuentas-prueba*`.

## Decisiones técnicas
- [ADR 0032](../decisions/0032-cuentas-de-prueba-controladas-y-retirada-de-la-demo.md): retirada de la demo, cuentas de prueba (patrón + marca + `CHECK`, alta pública rechazada, cohorte cerrada, producción desactivada), correo real y Google en la app.
- Las herramientas de desarrollo de la API (`personas`, escenarios sintéticos) se **mantienen**: solo desarrollo, marcadas y rechazadas en staging/producción. Si prefieres retirarlas también, es una decisión aparte.

## Cambios en contratos de API
- Nuevo código de error `email_reserved` (catálogo y `api.generated.ts` regenerados con `make contracts`).
- Estadísticas de operador: campo `testAccountsExcluded` en la de emparejamiento.

## Cambios en el modelo de datos
- Migración `0017_test_accounts`: columna `accounts.is_test_account` (no nula, `false`), `CHECK` ligado al patrón, índice parcial; relleno de las cuentas existentes del patrón. Reversible.

## Dependencias nuevas
- App (con `npx expo install`, versiones del SDK 58 fijadas en el *lockfile*): `expo-auth-session ~58.0.21` (OAuth/OIDC estándar con PKCE para Google), `expo-crypto ~58.0.9` (requisito de `expo-auth-session` para PKCE) y `expo-web-browser ~58.1.0` (ventana del navegador del sistema y cierre del retorno). Sin dependencias nuevas en la API en los bloques 1–5. **14B:** `phonenumbers` (≥ 8.13; fijada 9.0.46 en `uv.lock`): metadatos oficiales de libphonenumber para validar y normalizar números a E.164 y distinguir móviles; no hay alternativa razonable sin reglas propias por país.

## Pruebas ejecutadas y resultados reales

Todo **automatizado** en este contenedor Linux (PostgreSQL real `cupid_test`; sin dispositivo físico, sin proveedores reales, sin correos reales).

| Comprobación | Resultado |
|---|---|
| Pruebas nuevas de la API | `test_test_accounts.py` 14/14, `test_test_account_cohort.py` 3/3, remitente real 3/3 |
| `make check` completo | ✅ **salida 0** (ver abajo) |
| `expo export --platform web` | correcto; **5,4 MB** (antes 15 MB: las fotos ficticias ya no se empaquetan); 0 apariciones de «Probar la demo», `enterDemo`, `nuriafull`, `demo-photos`, `cupii.scope.demo` |

### Resultados del bloque 14B (reales)
Bloque 14B — teléfono y vinculación de métodos (2026-12-31, árbol de trabajo sin commit): API Ruff ✅, formato ✅, mypy (674 archivos) ✅; `pytest` completo **2647/2651** en la primera pasada (53 min): las 4 que fallaron eran aserciones exactas de la respuesta de `/auth/providers`, un `make_settings` de pruebas que usaba SMS `memory` fuera de `test` y una prueba nueva con el token de acceso caducado. Corregidas, los archivos afectados pasan **446/446** (identity, safety/evasión, matchmaking/ops, review2/production_config); no se repitió la suite completa. Pruebas nuevas: `test_phone.py` (45), `test_methods_linking.py` (20), `test_sms_adapters.py` (15), evasión con teléfono (1). `make contracts-check` ✅. App: ESLint, Prettier, `tsc`, Jest **1287 passed + 1 skipped** (114 suites; la omitida depende de la fecha y ya existía). Emulado en Chromium (API de desarrollo con `SMS_PROVIDER=file` y BD desechable): portada a 390×844 y 320×568, alta con teléfono → documentos → requisitos, nuevo inicio con el mismo número y «Métodos de acceso» ✅. **Ningún SMS real ni proveedor contratado; sin dispositivo físico.**

- Ajustes visuales tras el emulado: en pantallas de menos de 640 px de alto se omite la escena de la portada (los tres métodos quedaban fuera de la vista a 320×568), y la pista del número usa espacios de no separación (se partía «+34 •••⏎••• 678»).

### Resultado de `make check`
Ejecución única el 2026-12-30 (contenedor cloud, PostgreSQL local `cupid_test`):
- API: Ruff ✅, formato ✅ (687 ficheros), mypy `--strict` ✅ (667 ficheros), **pytest 2570/2570** (1 h 05 min; base de la Fase 13: 2450, R3: 2538).
- `make contracts-check` ✅.
- App: ESLint ✅, Prettier ✅, `tsc` ✅, **Jest 1250/1250** (111 suites; R3: 1300/112: se retiraron las pruebas exclusivas de la demo —p. ej. `CupidScreen.test`, `localImport.test`— y se añadieron `noDemoInRuntime` y las nuevas de Google/acceso).
- Correcciones durante la verificación: nombre de la restricción de la migración 0017 en el `downgrade` (`op.f`), y 14 pruebas de configuración que construían entornos desplegados sin `EMAIL_FROM` (la nueva guarda las rechazaba como debía).

### E2E y emulado
- **E2E de API** (`make e2e E2E_ADMIN=su`, uvicorn real + BD desechables `cupid_e2e*`): ✅ **342/342** comprobaciones (Fase 4 multidispositivo 63, Fase 5 34, Fase 6 61, Fase 7 83, Fase 8 69, chat 32).
- **Emulado** (Chromium de Playwright a 320×568, compilación web `development` + API local con correo `console` y BD desechable): la bienvenida solo ofrece «Crear cuenta con correo» y «Ya tengo cuenta» (sin demo ni textos ficticios); `pruebafull@example.com` → «Esta dirección no se puede usar para crear una cuenta. Prueba con otro correo.» sin correo; un correo normal llega a la pantalla «Verifica tu correo» y el correo aparece en el registro `console`; `nuriafull@example.com` / `123456ivan` (creada con `test-account`) entra sin verificación y pasa a «Un último paso» (requisitos de una cuenta recién creada). Ninguna dirección `*full` aparece en el registro de la API.
- Una compilación web sin `EXPO_PUBLIC_APP_ENV` no arranca (guarda de la Fase 13): comportamiento esperado.
- `infra/e2e/phase12_app_browser.js` adaptado (sin demo; `node --check` ✅) pero **no ejecutado** completo. **Dispositivo físico: no probado.**

### Matriz de las 17 pruebas obligatorias

| # | Prueba | Dónde | Tipo |
|---|---|---|---|
| 1 | Registro | `tests/identity/test_registration.py`, `test_test_accounts.py::test_a_normal_user_does_receive_every_email` | automatizada (API real + PostgreSQL) |
| 2 | Verificación de correo real | `tests/identity/test_verification_login.py` (código por el remitente en memoria); SMTP real **no** probado | automatizada; real pendiente de proveedor |
| 3 | Inicio de sesión correcto | `tests/identity/test_verification_login.py`, `test_test_accounts.py::test_ten_accounts_sign_in_with_the_shared_password_and_get_no_mail` | automatizada |
| 4 | Contraseña incorrecta | `tests/identity/test_verification_login.py` (401 `invalid_credentials`, sin enumeración) | automatizada |
| 5 | Recuperación de contraseña | `tests/identity/test_verification_login.py`, `test_test_accounts.py::test_a_normal_user_does_receive_every_email` | automatizada |
| 6 | Cambio de contraseña | `tests/identity/test_password_age_consents_deletion.py`, `test_test_accounts.py::test_ten_accounts_…` | automatizada |
| 7 | Inicio con Google | `tests/identity/test_oidc.py` (tokens firmados por la prueba con JWKS local); app: `features/auth/social/social.test.ts` | automatizada; real pendiente de credenciales |
| 8 | Inicio con Apple | `tests/identity/test_oidc.py` | automatizada; real pendiente de cuenta Apple |
| 9 | Vinculación de identidades | `tests/identity/test_oidc.py` (409 `link_required`, vinculación desde sesión, sin vincular por correo) | automatizada |
| 10 | Cierre de sesión y revocación | `tests/identity/test_sessions.py`, `tests/identity/test_web_cookies.py`, `push/signOut.test.tsx` | automatizada |
| 11 | Sesiones en varios dispositivos | `tests/identity/test_sessions.py` (listar, cerrar una, cerrar las demás) | automatizada |
| 12 | Acceso con las diez cuentas `full` | `test_test_accounts.py::test_ten_accounts_sign_in_with_the_shared_password_and_get_no_mail` | automatizada |
| 13 | Ninguna de las diez recibe correos | mismo test + `test_suppressing_sender_drops_only_the_pattern` | automatizada |
| 14 | Un usuario normal sí recibe correos | `test_test_accounts.py::test_a_normal_user_does_receive_every_email` | automatizada |
| 15 | No existe acceso demo | `src/test/noDemoInRuntime.test.ts`, `AuthProvider.review2.test.tsx`, `LandingScreen.test.tsx`, `env.test.ts`, bundle web | automatizada |
| 16 | Sin acceso a datos ajenos | suites BOLA de las Fases 4–13 (`tests/security/**`) + cohorte (`test_test_account_cohort.py`) | automatizada |
| 17 | Sin bypass activos en producción | `test_test_accounts.py::test_settings_gate_per_environment`, `test_production_never_allows_test_accounts`, `tests/security/review2/test_production_config.py`, `tests/test_config.py` | automatizada |

## Instrucciones de validación (manual, para ti)

Preparación: `make services && make api` y `make app` (o `make mobile-web`), Mailpit en `http://127.0.0.1:8025` (o `https://TS_HOST:8025`). Cargar las 10 cuentas: `make cuentas-prueba`.

| # | Paso | Resultado esperado |
|---|---|---|
| T1 | Abrir la app sin sesión | Bienvenida con «Crear cuenta con correo» y «Ya tengo cuenta»; **ninguna** opción de demo |
| T2 | Crear cuenta con un correo normal (p. ej. `tu+t2@example.org`) | Llega el código a Mailpit con la versión HTML de cupii; al introducirlo se verifica |
| T3 | Reenviar el código | Llega uno nuevo; el anterior deja de valer |
| T4 | Cerrar sesión e iniciar con contraseña errónea | Mensaje claro, sin decir si la cuenta existe |
| T5 | «¿Olvidaste tu contraseña?» | Código en Mailpit; tras cambiarla, las demás sesiones se cierran |
| T6 | «Cuenta y seguridad» → cambiar contraseña | Aviso por correo en Mailpit; otras sesiones cerradas |
| T7 | Iniciar en dos navegadores/dispositivos → «Sesiones» | Se ven ambas; cerrar la otra la expulsa |
| T8 | Intentar registrar `pruebafull@example.com` | «Esta dirección no se puede usar para crear una cuenta»; nada en Mailpit |
| T9 | Iniciar con `nuriafull@example.com` / `123456ivan` | Entra directamente (ya verificada), con perfil, matches, chats y ranking |
| T10 | Con esa cuenta: «olvidé mi contraseña», cambiar contraseña | Nada llega a Mailpit |
| T11 | Con una cuenta normal tuya: Cupido y «Para ti» | Nunca aparece ninguna de las 10 cuentas `full` |
| T12 | Con una cuenta `full`: Cupido, «Para ti», Logros | Solo parejas y ranking entre cuentas `full` |
| T13 | `make test-account EMAIL=nuevafull@example.com` y entrar | Funciona sin tocar código |
| T14 | `make test-accounts` | Lista las 11 cuentas marcadas |
| T15 | Si tienes credenciales de Google (opcional) | Botón «Continuar con Google» y acceso real ([AUTH_PROVIDERS](../AUTH_PROVIDERS.md)) |
| T16 | `make matchmaking-stats` | `testAccountsExcluded` > 0 y las cifras no cuentan las cuentas `full` |

**Bloque 14B (teléfono y métodos).** Sin proveedor contratado, prueba en local con `SMS_PROVIDER=file` en `apps/api/.env` (solo desarrollo): cada SMS se escribe como fichero en `apps/api/var/sms-outbox/` (lee el código de ahí; no sale ningún SMS). Tras `git pull`: `make migrate` (migración `0018`) y `make setup` si cambió el *lockfile*.

| # | Paso | Esperado |
|---|---|---|
| T17 | Portada con `SMS_PROVIDER=disabled` | «Continuar con teléfono» desactivado y nombrado en el aviso «Muy pronto…» |
| T18 | Con `SMS_PROVIDER=file`: «Continuar con teléfono», +34, tu número, «Enviarme un código» | Paso del código con el número enmascarado; un fichero nuevo en `var/sms-outbox/` |
| T19 | Escribir el código | Pide aceptar condiciones y privacidad (cuenta nueva); al aceptar, entra en requisitos (solo edad) |
| T20 | Cerrar sesión y repetir con el mismo número | Entra en la misma cuenta, sin pedir documentos |
| T21 | Código erróneo 5 veces; luego el bueno | «Código incorrecto o caducado»; tras 5 fallos ni el bueno vale: reenviar |
| T22 | «Reenviar código» antes de 60 s | Botón con cuenta atrás; tras reenviar, el código anterior deja de valer |
| T23 | Número fijo (91…) o de un país no admitido | Mensaje claro; no se crea fichero |
| T24 | Cuenta de correo → «Cuenta y seguridad» → «Métodos de acceso» → añadir teléfono | Vinculado; después puedes entrar con el teléfono en la misma cuenta |
| T25 | Desde otra cuenta, añadir ese mismo número | «Ese número ya está asociado a otra cuenta…»; ninguna cuenta cambia |
| T26 | Cuenta solo con teléfono → «Añadir correo» (código en Mailpit + contraseña) | Ya puedes entrar con correo y contraseña; ahora sí se puede quitar el teléfono |
| T27 | Cuenta con un único método | No se ofrece «Quitar»; se explica que es tu único método |
| T28 | En iPhone (Safari) a tamaño pequeño | Los métodos se ven sin desplazarse; el código SMS se autocompleta desde Mensajes (solo con SMS real) |

### Cierre de la Fase 14: solo correo y teléfono (2026-12-31)
- Decisión del propietario: la app solo muestra **correo** y **teléfono**. Apple/Google ocultos con `SOCIAL_SIGN_IN_VISIBLE = false` (`apps/mobile/src/config/authMethods.ts`); la API no cambia. En «Métodos de acceso» solo se ve una identidad Apple/Google ya vinculada (para desvincularla).
- Portada sin desplazamiento: teléfono, «o», correo e «iniciar sesión» en el pie fijo; la escena animada mide el hueco libre (área de contenido menos el aviso legal) y se ajusta de 176 a 300 px, o se omite si no cabe (el aviso legal queda centrado). Sustituye al corte fijo de 640 px.
- SMS: el log de la API incluye el código de error de Twilio (`provider_code`) y deja de registrar la URL de `httpx` (con el Account SID). Con la cuenta *trial* de Twilio el propietario obtuvo 572006 (solo plantillas fijas): para SMS reales hace falta una cuenta de pago u otro proveedor autorizado.
- Resultados reales: `make check-mobile` exit 0, Jest **1289 pasadas** + 1 omitida (114 suites); pruebas del adaptador SMS y del teléfono en la API 61/61. **Emulado** (Chromium, API de desarrollo con `SMS_PROVIDER=file`, BD desechable borrada después): sin desplazamiento a 320×568, 375×667, 360×740, 390×844 y 430×932; escena de 300 px a partir de 390×844, de 189 px a 360×740 y omitida a 375×667 y 320×568; sin botones de Apple/Google. **No probado en un teléfono físico.**

## Limitaciones
- **No probado con proveedores reales**: SMTP real, Google y Apple requieren cuentas y credenciales que no existen. Google en iOS/Android requiere *development build* (EAS).
- Apple: sin flujo web/Android, sin revocación de token al eliminar la cuenta (requiere clave `.p8`), sin registro del dominio para el relé privado.
- Rebotes y quejas del proveedor de correo no se procesan.
- Estadísticas de operador de reputación, recompensas, seguridad y moderación no separan la cohorte de prueba (en producción no hay cuentas de prueba; en desarrollo las cifras las incluyen).
- Las herramientas de desarrollo (`personas`, escenarios) siguen creando cuentas sintéticas en desarrollo.
- Los límites de tasa siguen en memoria por proceso (una instancia).

## Deuda técnica
- `SessionProvider` conserva roles locales para los dobles de prueba sin servidor de roles; en la app los roles siempre vienen del servidor.
- Varios componentes mantienen ramas `source === 'api'` que en la app siempre son verdaderas (solo las ejercitan los dobles de prueba); simplificarlas exige reescribir pruebas antiguas.

## Tareas pendientes
- Tu validación (T1–T16) y decisión de commit.
- Elegir y contratar proveedor SMTP y dominio; credenciales de Google y Apple por entorno.

## Impacto sobre fases posteriores
- La antigua Fase 14 («Beta privada y publicación») pasa a la **Fase 15**; necesita además las credenciales y el proveedor de correo de esta fase.
