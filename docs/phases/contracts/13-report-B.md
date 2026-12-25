# Fase 13 · Informe B — Seguridad y privacidad (solo auditoría)

Referencia: OWASP ASVS. Código real en `apps/api/src/cupid_api` (abreviado `api:`). Pruebas puntuales sobre `cupid_test_b`. No se modificó código.

## 1. Resumen

- **0 críticos · 1 alto · 2 medios · 6 bajos.** No se ha encontrado ningún IDOR/BOLA, ni secretos en Git, ni fuga de tokens, códigos o mensajes en los logs revisados.
- Lo más relevante para la beta:
  1. **B-01 (ALTO):** borrar la cuenta y registrarse con el mismo correo elimina la suspensión y los bloqueos (reproducido).
  2. **B-02 (MEDIO):** cualquiera que conozca un correo puede anular 24 h la recuperación de contraseña de esa cuenta (reproducido).
  3. **B-03 (MEDIO):** la configuración falla en abierto: sin `APP_ENV` arranca como `development`, con el secreto público.
- Autenticación, sesiones, autorización por ruta, WebSocket, fotos y logs HTTP están, en general, bien construidos.

## 2. Hallazgos

| ID | Sev. | Ubicación | Resumen | Reproducido |
|---|---|---|---|---|
| B-01 | ALTO | `api:modules/safety/application/lifecycle.py:20`; `api:modules/identity/application/service.py:940-967` | Eliminar y re-registrar evade suspensión, medidas y bloqueos | Sí |
| B-02 | MEDIO | `api:modules/identity/application/service.py:174-200`; `rate_policy.py:37` | Bloqueo ajeno de recuperación/verificación 24 h | Sí |
| B-03 | MEDIO | `api:core/config.py:43,165`; `apps/api/entrypoint.sh`; `docker-compose.yml:54` | Fail-open de `APP_ENV` | Sí |
| B-04 | BAJO | `api:core/config.py:140,154,156`; `api:main.py:64` | Guardas de producción incompletas; OpenAPI público | Sí |
| B-05 | BAJO | tareas de fondo con `logger.exception`/`exc_info` | `DETAIL` de PostgreSQL con datos de fila en logs | Parcial |
| B-06 | BAJO | `apps/api/entrypoint.sh`; `api:modules/identity/presentation/cookies.py:62` | Límites por IP compartidos tras un proxy no confiado | No (sin Docker) |
| B-07 | BAJO | `api:modules/chat/realtime/endpoint.py:75`; `hub.py:101` | Sockets sin autenticar fuera del techo global | Por lectura |
| B-08 | BAJO | `api:modules/moderation/presentation/admin_routers.py:266` | `/admin/audit` sin conflicto de interés ni filtro de casos restringidos | Por lectura |
| B-09 | BAJO | `uv.lock`, `package-lock.json` | Dependencias con avisos, sin vía explotable conocida | Sí |

### B-01 · Evasión de medidas y bloqueos (ALTO)
- **Escenario:** A acosa a B; B lo bloquea o moderación suspende a A. A inicia sesión (la suspensión conserva la eliminación, por diseño), borra la cuenta y se registra con el mismo correo. La cuenta nueva no tiene restricciones; los bloqueos en ambos sentidos se borraron (`SafetyLifecycle`), así que A puede volver a serle propuesto a B.
- **Prueba (scratchpad, 3 passed):** `apply_restriction(SUSPENSION)` → `POST /account/deletion` = 202 → `ready_user(mismo correo)` → `GET /safety/status` = `{"suspended": false, "restricted": []}`.
- **Corrección propuesta (requiere decisión del propietario y revisión jurídica):** conservar, con plazo de retención, un HMAC del correo normalizado (y del `sub` OIDC) solo para cuentas con restricción vigente o bloqueos recibidos, y reaplicarlos al verificar el correo nuevo. Mínimo para beta: documentar la limitación y revisar altas manualmente.
- **Regresión:** `tests/safety/test_deletion_evasion.py` con el flujo anterior.

### B-02 · DoS dirigido de recuperación/verificación (MEDIO)
- **Escenario:** solo con el correo de la víctima, el atacante pide `password/forgot` y envía 5 códigos erróneos, cuatro veces (cabe en los límites: 5/h de `forgot`, 10/15 min por correo+IP; con dos IP, en minutos). Se alcanzan los 20 fallos diarios y el código **correcto** del titular se rechaza en silencio durante 24 h. Se puede repetir a diario. `verify` comparte el mecanismo (impide completar un alta).
- **Prueba:** 20 fallos → nuevo `forgot` → código correcto → `400 invalid_or_expired_code`.
- **Corrección:** contar el tope por (cuenta, origen) con un tope global mucho mayor, o usar en el correo un enlace/token de alta entropía que no consuma el presupuesto de códigos cortos; como mínimo, avisar por correo al titular.

### B-03 · Configuración que falla en abierto (MEDIO)
- `app_env` vale `development` por defecto. Sin `APP_ENV`: secreto `dev-only-…` público, `/docs`, panel `/admin/` activo, `post_review`, admin sin exigir MFA. Comprobado con `Settings(_env_file=None)`.
- La imagen escucha en `0.0.0.0` y no fija `APP_ENV`; `docker-compose.yml` fuerza `development`. No hay artefacto de despliegue que active las guardas.
- **Impacto acotado:** falsificar un JWT exige además un `sid` vivo (UUID aleatorio), y los medios se revalidan en BD. Con el secreto público sí se pueden calcular los HMAC de códigos ante una fuga de BD.
- **Corrección:** `ENV APP_ENV=production` en el Dockerfile (o exigir `APP_ENV` explícito), y lista de verificación de beta que lo compruebe (`GET /api/v1/health` devuelve `environment`).

### B-04 · Guardas de producción incompletas (BAJO)
- Con `app_env=production` se aceptan `ADMIN_MFA_ENFORCED_ENVS=[]` (abre la API admin sin MFA, contra CLAUDE.md), `ADMIN_PANEL_ENABLED=true` y `RATE_LIMIT_ENABLED=false` (comprobado).
- `openapi_url="/api/v1/openapi.json"` se sirve también en producción (21 rutas `/admin`); `docs_enabled` solo oculta `/docs` y `/redoc`. El contrato se genera sin HTTP, así que puede desactivarse.
- **Corrección:** validadores en `Settings` + `openapi_url=None` en producción; casos nuevos en `tests/test_config.py`.

### B-05 · Datos de fila en logs de tareas de fondo (BAJO)
- `log_unhandled` sanea los errores de BD de las peticiones, pero `hide_parameters` no quita el `DETAIL` del driver (`Failing row contains (…)`, comprobado con psql).
- Llevan traza completa: `matchmaking/application/generation.py:292,349`, `matchmaking/bootstrap.py:88`, `connections/application/generation.py:336,410`, `connections/bootstrap.py:85`, `photos/bootstrap.py:67`, `photos/application/service.py:321`, `photos/application/lifecycle.py:78`, `evaluations/bootstrap.py:91`, `evaluations/application/lifecycle.py:103`, `safety/bootstrap.py:48`, `moderation/presentation/dependencies.py:65`.
- Una violación de restricción en `matchmaking_candidates` volcaría género o preferencias. No se ha forzado un fallo real dentro de esas tareas.
- **Corrección:** reutilizar `log_unhandled` en esos puntos; prueba que inyecte un `IntegrityError` y verifique el log.

### B-06 · Límites por IP tras proxy (BAJO)
- `--proxy-headers` sin `--forwarded-allow-ips` solo confía en `127.0.0.1`. Con `make api` + `tailscale serve` funciona. En `make up` (contenedor) el origen sería la pasarela Docker: toda la beta compartiría 40 logins/15 min y 20 registros/h. En otro despliegue con proxy, `TRUSTED_PROXY_HOPS=0` no se valida.
- **Corrección:** documentar y configurar `FORWARDED_ALLOW_IPS`/`TRUSTED_PROXY_HOPS` por entorno; verificar en el entorno de beta que la IP vista es la del cliente.

### B-07 · Sockets antes de autenticar (BAJO)
- `hub.total` solo cuenta conexiones registradas. Un origen puede mantener ~10 sockets sin autenticar (60/min × 10 s); con muchas IP no hay techo. Sin `Origin` se admite (clientes nativos, esperado).
- **Corrección:** contador de pendientes incluido en el techo.

### B-08 · Lectura de auditoría (BAJO)
- `GET /admin/audit` no aplica `_not_conflicted`: un supervisor ve las entradas de casos de los que es sujeto (quién los consultó, medidas, `caseId`). El rol `admin`, sin `case.read`, ve categorías de casos restringidos (`reason` de `report.created`). El denunciante **no** se registra (correcto). La API admin responde 503 fuera de desarrollo.
- **Corrección:** excluir `case_id` en conflicto y, sin `case.read_restricted`, los restringidos.

## 3. Matriz de autorización (compacta)

Guardas: **T** = token + sesión viva + cuenta activa (`current_account`); **R** = T + requisitos; **M** = R + sin suspensión; **M(c)** = M + capacidad `c`; **A(p)** = `require_admin` con permiso `p`.

| Rutas (`/api/v1`) | Guarda | Propiedad del id | Resultado ajeno |
|---|---|---|---|
| `health*`, `catalog/profile`, `catalog/localities`, `legal/documents`, `auth/providers` | pública | — | — |
| `auth/register,login,email/*,password/*,oidc/*,refresh,logout` | pública con límites; cookie exige cabecera + `Origin` | token/código | respuestas uniformes |
| `account*` (incl. `sessions/{id}`, `identities/{p}`, `deletion`) | T | `account_id` en el `UPDATE` | 404 |
| `me/profile*`, `me/roles`, `me/preferences`, `me/onboarding-draft` | M (`PATCH profile`: M(publish)) | implícita | — |
| `me/photos*` (`{id}`, `{id}/content`, `order`) | M / M(publish) | `id AND account_id` | 404 |
| `media/photos/{id}`, `media/assignments/…`, `media/connections/…` | URL HMAC + comprobación en BD | ver nota | 404 |
| `cupid/assignments*`, `…/evaluation` | M(evaluate) | asignación del Cupido | 404 |
| `cupid/evaluations*`, `cupid/activity`, `cupid/impact` | M | `cupid_account_id` | 404 |
| `recommendations*`, `connections/operations/{id}` | M (decidir/deshacer: M(contact)) | participación propia | 404 |
| `matches*` (`{id}`, `celebrated`, `end`) | M | miembro del match | 404 |
| `matches/{id}/recommendation-feedback` | M(contact) | miembro | 404 |
| `conversations*` | M(contact) + límite | miembro, en vivo | 404 / 410 |
| `ws chat/socket` | `Origin` → token en primer frame → misma admisión; revalida por operación, entrega y barrido | igual | 4401/4403 |
| `cupid/reputation*`, `badges`, `rewards*`, `ranking*`, `public/{handle}`, `discover` | M | propia o manija pública viva | 404 |
| `safety/*` | R (abierta a suspendidos) | manijas / `blocker_id` | 404 |
| `reports*`, `me/measures*` | R | `reporter_id` / `account_id` | 404 |
| `me/notifications*`, `me/notification-preferences*`, `me/devices*` | R (suspendido: solo avisos de cuenta) | `id AND account_id` | 404 |
| `admin/*`, `admin/notifications/stats` | A(p); alto impacto exige login reciente | conflicto de interés en casos | 403/404/503 |

Nota: `/media/photos` es la superficie del propietario (no filtra por moderación, a propósito); las de terceros usan claves HMAC distintas y revalidan bloqueo, estado y publicación en cada petición. No hay routers de `devtools` montados en la app (`api/v1/router.py`).

## 4. Comprobaciones satisfactorias
- Argon2id t=3, m=64 MiB, p=4; guardas mínimas en staging/producción; hash ficticio en rutas sin cuenta.
- JWT HS256 fijado, `require` de `exp/iat/sub/sid/iss/aud`, TTL 10 min, sesión contrastada en BD en cada petición. OIDC fijado a RS256 con nonce de un solo uso; sin vinculación por correo.
- Refresh de 256 bits, guardado como SHA-256, rotación bajo bloqueo, detección de reutilización (gracia 15 s); revocación en cambio/reset de contraseña, suspensión y borrado.
- Códigos de 6 dígitos con HMAC, 5 intentos, caducidad y un solo uso.
- Cookie `HttpOnly; Secure; SameSite=Strict`, `Path=/api/v1/auth`, CSRF por cabecera + `Origin`. Móvil: SecureStore en nativo, acceso en memoria.
- Fotos: magia del contenido = MIME, límites 10 MiB / 8000 px / 40 MP, `DecompressionBombWarning` como error, reencodado sin metadatos, claves aleatorias validadas (sin *path traversal*), borrado de ficheros al eliminar la cuenta.
- WebSocket: token solo en el primer frame, 16 KiB por frame (+`--ws-max-size`), límites compartidos con HTTP, cierre al revocar o caducar.
- Logs: sin cuerpos, *query strings*, correos, códigos ni tokens en el código revisado; 422 sin `input`.
- Borrado: perfil, preferencias, borrador, fotos, candidatos, pares, asignaciones, oportunidades, conversaciones, dispositivos, notificaciones, reputación y *handles* se eliminan o desvinculan.
- Git: solo hay ficheros `.env.example`.

## 5. Dependencias (ejecutado; la red funcionó)
- `uv export --frozen` + `uvx pip-audit --no-deps`: **1 aviso**, `pillow 13.0.0`, CVE-2026-137940 (división en `ImageMath`; sin versión corregida listada). **No alcanzable**: no se usa `ImageMath` y solo se abren JPEG/PNG/WEBP.
- `npm audit --omit=dev`: **24** (22 moderadas, 2 altas). Altas: `css-select`/`domutils` vía `react-native-svg@15.16.0`; la app no usa `SvgXml`, `SvgUri` ni `react-native-svg/css`, así que no hay entrada no confiable.
- `npm audit` completo: **28** (22 moderadas, 6 altas, 0 críticas); las 4 altas adicionales son de `jest`/`jsdom`. Los arreglos propuestos son cambios mayores o degradaciones (`expo@52`, `react-native-svg@10`): **no** ejecutar `npm audit fix --force`.

## 6. Informativo (sin cambio obligatorio)
- Enumeración por tiempos: `login` fallido, `forgot` y `resend` hacen más escrituras si la cuenta existe (`identity/application/service.py`). No medido.
- Limitador en memoria: se reinicia con el proceso y vale para una sola instancia. `catalog/localities` es público y sin límite.
- Argon2 sin semáforo: un ataque distribuido podría consumir mucha memoria.
- Tras borrar la cuenta quedan `accounts` (lápida), `consent_records`, `security_events`, `auth_sessions` (con `device_label`), `safety_events` y `account_restrictions` (comprobado). Es coherente con auditoría, pero necesita plazo aprobado; la purga (`make identity-purge`) es manual.
- Registrar un token push ya existente lo traslada de cuenta (requiere conocer el token; diseño deliberado).

## 7. Falsos positivos descartados
- *IP de todos = 127.0.0.1 tras `tailscale serve`*: uvicorn toma `X-Forwarded-For` desde `127.0.0.1`.
- *Límite de 256 KiB evitable por la ruta de fotos*: la ruta exenta autentica antes de leer y aplica 10 MiB en streaming.
- *CSRF de login*: la cookie solo se emite con `X-Cupii-Client: web`, que fuerza *preflight*.
- *Socket vivo tras logout*: señal tras el commit, comprobación de sesión antes de entregar y barrido de 15 s.
- *Bloqueo de cuenta por fuerza bruta de login*: el tope por correo (100/15 min) es alto y el estricto es por correo+IP.
- *URL de fotos de terceros válida tras un bloqueo*: las de asignación y conexión revalidan en BD.

## 8. No verificado
- Comportamiento tras un proxy real, Docker o `tailscale serve` (B-06); TLS y cabeceras del despliegue.
- Proveedores Apple/Google, SMTP remoto y Expo Push reales.
- Carga o DoS (B-07, Argon2, imágenes concurrentes).
- Matriz verificada por lectura de routers, dependencias y servicios principales; no se ejecutó una batería IDOR ruta a ruta, ni la suite completa. Conflictos de interés en apelaciones/asignaciones y la retención de moderación, solo parcialmente.
- El almacenamiento y la caché de la app (informe C).
