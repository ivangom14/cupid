# Guía de despliegue preparado (Fase 13) — **no se ha desplegado nada**

Estado real: cupii solo se ha ejecutado en el servidor privado de desarrollo (PostgreSQL local, API `uvicorn` en `127.0.0.1`, HTTPS privado con `tailscale serve` a la tailnet). **No existe** infraestructura de staging, beta ni producción, ni copias automáticas, ni proveedores contratados. Esta guía es la lista de lo que hay que preparar y comprobar antes de exponer cupii a personas externas.

## 1. Entornos

| | Desarrollo | Staging | Beta cerrada | Producción |
|---|---|---|---|---|
| Existe hoy | ✅ servidor privado + tailnet | ❌ | ❌ | ❌ |
| `APP_ENV` | `development` | `staging` | `staging` o `production` (decisión) | `production` |
| Datos | sintéticos y de demo, etiquetados | sintéticos | **personas reales adultas** | reales |
| Herramientas `devtools`, cuentas sintéticas | sí | no (se niegan) | no | no |
| Fotos | `post_review` | `pre_review` (obligatorio) | `pre_review` | `pre_review` |
| `/docs`, `/redoc` | sí | sí | según `APP_ENV` | no |
| `/api/v1/openapi.json` | sí | sí | según `APP_ENV` | no |
| Panel `/admin/` | sí (solo tailnet) | solo si `ADMIN_PANEL_ENABLED=true` | idem | **nunca** |
| API admin | sí | **503** hasta que exista MFA | 503 | 503 |
| Push | desactivado | desactivado o `expo` con token | `expo` con token y *development/production build* | idem |
| Correo | Mailpit (`smtp` local) | SMTP con STARTTLS | SMTP con STARTTLS | SMTP con STARTTLS |

El entorno privado de desarrollo (tailnet, Mailpit, PostgreSQL con contraseña por defecto) **no** es una infraestructura apta para usuarios externos.

> **Moderación en beta:** con la API admin en 503 fuera de desarrollo, moderar en una beta con `APP_ENV=staging|production` exige antes MFA administrativa (bloqueante, ver la matriz de la fase 13). No se debe relajar `ADMIN_MFA_ENFORCED_ENVS` (la API ya lo impide).

## 2. Variables obligatorias (la API no arranca sin ellas)

| Variable | Regla | Desde |
|---|---|---|
| `APP_ENV` | obligatoria; valor de la lista; nunca por defecto | Fase 13 (B-03) |
| `DATABASE_URL` | producción: contraseña no débil; usuario sin superusuario | Fase 1 |
| `AUTH_TOKEN_SECRET` | ≥ 32 bytes aleatorios, distinto del de desarrollo (solo `test` admite el integrado) | Fase 3 / 13 |
| `CORS_ORIGINS` | lista explícita de orígenes HTTPS (sin `*` ni `null`); incluir el origen público de la API para el WebSocket nativo | Fase 3 / 9 |
| `MEDIA_ROOT` | ruta absoluta en un volumen persistente | Fase 4 |
| `MEDIA_URL_SECRET` | recomendado, ≥ 32 bytes | Fase 4 |
| `EVASION_HMAC_KEYS` + `EVASION_HMAC_ACTIVE_VERSION` | JSON `{"v1": "<≥32 bytes>"}`; independiente de los otros secretos | Fase 13 (B-01) |
| `EMAIL_BACKEND=smtp` + `SMTP_*` | `SMTP_STARTTLS=true` salvo relé en loopback | Fase 3 |
| `PHOTO_PUBLICATION_POLICY` | `pre_review` (se fuerza) | Fase 8 |
| `ADMIN_MFA_ENFORCED_ENVS` | debe incluir el entorno (se fuerza) | Fase 8 / 13 |
| `RATE_LIMIT_ENABLED` | `true` (se fuerza) | Fase 3 / 13 |
| `TRUSTED_PROXY_HOPS` | nº exacto de proxies inversos delante de la API (0 si no hay) | Fase 3 |
| `PUSH_PROVIDER`, `EXPO_ACCESS_TOKEN` | `expo` exige el token en staging/producción | Fase 12 |

Valores sin secretos: `.env.example` y `apps/api/.env.example`. Los secretos nunca van a Git ni a imágenes; se inyectan desde el gestor de secretos de la plataforma elegida (no contratada).

**Cuidado con pydantic-settings:** los campos de tipo diccionario (`EVASION_HMAC_KEYS`) se **fusionan** entre fuentes (variable de entorno y `.env`). En despliegues, definirlos en una única fuente.

## 3. Rotación de secretos

| Secreto | Efecto de rotarlo | Procedimiento |
|---|---|---|
| `AUTH_TOKEN_SECRET` | invalida tokens de acceso (≤ 10 min) y las claves derivadas (`MEDIA_URL_SECRET` si no se define, `rate_key`, códigos pendientes) | rotar en ventana; los usuarios renuevan con su refresh (los refresh se guardan como hash SHA-256, no dependen del secreto) |
| `MEDIA_URL_SECRET` | invalida URL de fotos ya emitidas | la app vuelve a pedirlas |
| `EVASION_HMAC_KEYS` | **nunca** sustituir una versión: añadir `v2`, activarla y conservar `v1` mientras haya guardas suyas que sigan bloqueando (suspensiones vigentes) | la API no arranca si falta una versión necesaria o si una versión reaparece con otro secreto (ADR 0028) |
| Contraseña de PostgreSQL | corte breve | rotar en la BD y en `DATABASE_URL`; reiniciar |
| `EXPO_ACCESS_TOKEN` | envíos push fallan hasta actualizarlo | reemplazar y reiniciar |

## 4. Proceso y red
- Una sola instancia y un solo *worker* de `uvicorn` (límites de tasa, hub del WebSocket y bucles de fondo en memoria; los bucles usan bloqueos *advisory*). Escalar exige `LISTEN/NOTIFY` y límites compartidos (decisión pendiente).
- `entrypoint.sh` escucha en `0.0.0.0:8000` **dentro del contenedor**: publicar solo detrás de un proxy inverso con TLS. En desarrollo todo escucha en `127.0.0.1` y se usa `tailscale serve`; **nunca** `tailscale funnel`.
- `--ws-max-size 65536` y `--proxy-headers` (con `TRUSTED_PROXY_HOPS` correcto) ya están en el arranque.
- PostgreSQL: sin puerto público; `statement_timeout`/`lock_timeout`/`idle_in_transaction_session_timeout` vienen de `DB_*_MS`; pool `DB_POOL_SIZE`/`DB_MAX_OVERFLOW`.
- Comprobaciones: `GET /api/v1/health` (vida) y `GET /api/v1/health/ready` (BD + estado de los bucles de fondo; solo la BD devuelve 503).
- Migraciones: `RUN_MIGRATIONS=true` (por defecto) las aplica al arrancar; con varias réplicas, ejecutarlas una vez como paso previo.

## 5. App móvil y web
- Builds de release: `EXPO_PUBLIC_APP_ENV` explícito; en producción URL `https` sin `localhost` y fuente de datos `api` (si no, el build o el arranque fallan; ver `apps/mobile/README.md`).
- iOS/Android: no hay `eas.json` de release ni cuentas de Apple/Google: **bloqueado** (sin contratar).
- Web: `npx expo export --platform web` con las variables anteriores; servir con cabeceras de seguridad y sin `user-scalable=no`.
- El catálogo de demo y sus fotos viajan en el bundle (C-12): aceptado para beta cerrada si el modo demo queda etiquetado; retirarlo de producción está pendiente.

## 6. Checklist de despliegue (marcar solo con evidencia)
- [ ] Plataforma elegida y contratada por el propietario (no hay ninguna).
- [ ] Secretos generados y guardados en el gestor de secretos, con copia segura de `EVASION_HMAC_KEYS`.
- [ ] `APP_ENV`, CORS, `TRUSTED_PROXY_HOPS` y TLS revisados; la API arranca sin errores de configuración.
- [ ] PostgreSQL gestionado o propio con copias automáticas **cifradas** y prueba de restauración en esa plataforma ([BACKUP_RESTORE.md](BACKUP_RESTORE.md)).
- [ ] `MEDIA_ROOT` en volumen persistente incluido en las copias (o almacenamiento de objetos: pendiente de decisión).
- [ ] SMTP con STARTTLS y remitente verificado (no contratado).
- [ ] MFA administrativa (bloqueante para moderar fuera de desarrollo).
- [ ] Revisión jurídica de textos y del plazo de B-01.
- [ ] Monitorización de `/health/ready` y de los logs JSON (sin plataforma de pago contratada).
- [ ] Prueba de humo en staging con datos sintéticos (recorridos de la fase 13).
