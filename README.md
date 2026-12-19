# cupii

> **El amor es cosa de todos.** App de citas en la que la comunidad («Cupidos») propone y evalúa posibles parejas; las personas candidatas deciden siempre.
> Repositorio técnico: `cupid`. Este README es el **punto de entrada para recuperar el contexto**. Reglas de trabajo: [CLAUDE.md](CLAUDE.md). Histórico por fases: [docs/phases/](docs/phases/INDEX.md).

## Estado actual

| | |
|---|---|
| **Fase actual** | **7 — Recomendaciones comunitarias, aceptación mutua y matches reales** · ✅ 🧪 implementada, **pendiente de tu validación** (iPhone: Safari por HTTPS y Expo Go) · detalle: [phases/07](docs/phases/07-recommendations-and-matches.md) |
| **Último punto de control** | 2026-12-19 · `make check` salida 0 → API **1770 passed**, app **998/998** (87 suites), contratos al día. E2E real de la Fase 7 **83/83** (uvicorn + PostgreSQL, con reinicio). Chromium emulado (iPhone 13 y 320×568) contra la API real **25/25**. Seguridad: 99 pruebas adversarias y 0 hallazgos altos; 3 corregidos (D-06 medio, D-01 y D-05 bajos). Benchmark de 1k a 100k (1M sin ejecutar). Commit `1517ca0` en la rama; la CI de ese commit agotó el límite de 15 min de la API, subido a 30 en `150551d`, con la CI en verde (API, móvil y Docker). |
| **Próxima tarea concreta** | Tú: «Probar en tu servidor Ubuntu» (novedades de la Fase 7) y la batería **R1–R20** (abajo). **No empezar la Fase 8** hasta tu validación. |
| **Bloqueos** | Ninguno técnico. Pendientes externos: revisión jurídica (textos, consentimiento de datos sensibles), credenciales de Apple/Google (no contratadas), licencia del modelo de IA de las fotos de demo. |

**Completado (real):**
- Monorepo y CI (API, contratos, app, Docker).
- API FastAPI con PostgreSQL/PostGIS, Alembic (`0001_baseline` → `0007_connections`), errores RFC 9457, logs con `request_id`.
- **Identidad real en PostgreSQL** (Fase 3, [ADR 0013](docs/decisions/0013-identidad-integrada-en-el-backend.md)): registro con correo, verificación por código, inicio y cierre de sesión, sesiones persistentes con refresh rotatorio, recuperación de contraseña, edad declarada (18+), consentimientos versionados, cuenta y seguridad (sesiones, contraseña, eliminación), límites de frecuencia, verificación de ID tokens de Apple/Google en el servidor.
- **Motor de emparejamiento** (Fase 5, [ADR 0016](docs/decisions/0016-motor-de-emparejamiento-hibrido-acotado.md)): parejas candidatas reales con compatibilidad recíproca y estricta (género, edad, distancia), generación acotada en PostgreSQL/PostGIS, asignación temporal a Cupidos con límites de exposición, fotos solo por asignación; en la app, la pestaña Cupido muestra parejas reales. Herramientas de desarrollo: datos sintéticos, escenario del iPhone, simulaciones y benchmark ([docs/matchmaking/](docs/matchmaking/)).
- **Evaluaciones comunitarias** (Fase 6, [ADR 0017](docs/decisions/0017-evaluaciones-comunitarias-y-respaldo.md), [ADR 0018](docs/decisions/0018-ciclos-de-evaluacion.md)): el Cupido vota «¡Flechazo!» o «No encajan» sobre parejas reales (gesto o botones, sin deshacer); cada voto se guarda una sola vez (idempotente y transaccional); el servidor agrega los votos por pareja y ciclo y decide el **respaldo comunitario** con una regla versionada (Wilson) e interna; ciclos de reevaluación tras cambios materiales; señales antiabuso (nunca bloquean solas), invalidación auditada y conciliación; «Mi actividad» real. Un Flechazo o una pareja respaldada **no** son un match. Herramientas: escenario, semilla, limpieza, simulaciones y benchmark ([docs/evaluations/](docs/evaluations/)).
- **Recomendaciones, aceptación mutua y matches** (Fase 7, [ADR 0019](docs/decisions/0019-oportunidades-de-conexion-y-recomendaciones.md), [ADR 0020](docs/decisions/0020-decisiones-matches-y-conexiones.md)):
  - cuando la comunidad respalda una pareja, cada persona recibe a la otra en «Para ti» (origen comunitario, sin cifras) y decide en privado «Me interesa» o «Descartar»;
  - deshacer, retirar el interés y recuperar están limitados y caducan a los 14 días;
  - **solo si las dos aceptan** nace un match, atómico, idempotente y único por pareja para siempre, con «¡Habéis conectado!» una vez por persona;
  - «Mis conexiones» permite ver y finalizar conexiones; el Cupido tiene «Mi impacto» con agregados;
  - eliminación de cuenta y retirada del consentimiento tratadas; fotos firmadas por conexión.
  - Herramientas: escenario, semilla, limpieza, simulaciones, E2E y benchmark ([docs/connections/](docs/connections/)). Sin chat ni notificaciones (Fases 9 y 12).
- **Perfiles y fotos en el servidor** (Fase 4, [ADR 0014](docs/decisions/0014-almacenamiento-de-fotos.md), [ADR 0015](docs/decisions/0015-persistencia-de-perfiles-y-sincronizacion.md)): perfil, modos, preferencias, intereses, preguntas, borrador del asistente y hasta 6 fotos con su encuadre; municipios de España (GeoNames); consentimiento de datos sensibles para «Busco pareja»; conflictos de edición entre dispositivos; eliminación de cuenta con ficheros; mantenimiento, copia y restauración.
- **Contratos** generados desde Python (OpenAPI + catálogo → tipos TS), con casos de validación compartidos.
- App Expo (iOS/Android/web): acceso (correo; Apple/Google solo si se configuran) → requisitos → elegir modo → asistente de perfil → tutorial → Cupido binario, «Para ti», Perfil; «Cuenta y seguridad»; modo demo sin cuenta.

**Simulado / local (etiquetado «Demo»):**
- catálogo de 27 identidades ficticias, parejas, propuestas, evaluaciones y «Para ti» de la demo (en cuentas reales, Cupido y «Para ti» son reales);
- cuentas sintéticas de desarrollo (`make matchmaking-scenario` / `matchmaking-seed`), marcadas por dataset, con fotos ficticias de la demo; nunca en staging/producción;
- modo demo sin cuenta: perfil, borrador, roles y actividad en el dispositivo (`cupii.scope.demo.*`).

**No existe todavía:** bloqueo, denuncias y moderación (Fase 8), chat (Fase 9), rankings, notificaciones, exportación de datos (RGPD), moderación de fotos, almacenamiento S3, verificación real de edad, Google en la app (requiere *development build*).

## Stack

- **Móvil** (`apps/mobile`): Expo SDK 58 · React Native 0.88 · TypeScript estricto · Expo Router · TanStack Query · Jest + RNTL · ESLint + Prettier · npm.
- **API** (`apps/api`): Python 3.13 · FastAPI · Pydantic v2 · SQLAlchemy 2 async (psycopg 3) · Alembic · pytest · Ruff · mypy estricto · uv.
- **Datos/infra**: PostgreSQL 16 + PostGIS (Docker Compose) · GitHub Actions.

Arquitectura: monolito modular + app móvil con repositorios intercambiables → [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Estructura

Árbol detallado, responsabilidades y fase de cada módulo: **[docs/PROJECT_TREE.md](docs/PROJECT_TREE.md)**.

```
apps/mobile/    App Expo: src/app (rutas, auth/, account/) · features (auth, account, …) · components (+form) · design · domain (+profile, auth) · data (mock, http, auth) · contracts (generados) · session (Auth + Session)
apps/api/       FastAPI: src/cupid_api (core, api/v1, health, modules/identity, modules/profiles, modules/photos, modules/matchmaking, devtools/ [solo desarrollo], contracts.py) · migrations · tests
contracts/      OpenAPI + catálogo generados desde Python; casos de validación compartidos
infra/          postgres/init · scripts (env, backup, restore, municipios) · e2e/ (escenarios reales de las Fases 4 y 5)
.github/ · Makefile (`make help`)
docs/           matchmaking/ (simulaciones, rendimiento) · PRODUCT · ARCHITECTURE · PROJECT_TREE · ROADMAP · DESIGN_SYSTEM · CHANGELOG · QUALITY · DEMO_CATALOG · phases/ · decisions/
```

## Requisitos

Node 22 + npm · Python 3.13 + [uv](https://docs.astral.sh/uv/) · Docker con Compose v2 · `make`.

## Instalación y ejecución

```bash
make setup          # uv sync --frozen + npm ci (versiones exactas de los lockfiles)
make env            # crea .env y apps/api/.env (secreto aleatorio; con TS_HOST=… añade el origen HTTPS de la tailnet)
make services       # PostgreSQL/PostGIS + Mailpit en Docker (solo 127.0.0.1; datos conservados)
make migrate        # migraciones Alembic
make api            # migraciones + API → http://127.0.0.1:8000 (correo en Mailpit; fotos en apps/api/var/media)
make app            # Expo (web y Expo Go); con TS_HOST, por HTTPS de Tailscale; sin él, http://localhost:8081
make mobile-web     # app en el navegador de este equipo → http://localhost:8081 («Probar la demo sin cuenta» no necesita API)
make status         # contenedores, API, Mailpit, Metro y `tailscale serve`
make stop           # detiene los contenedores (nunca borra volúmenes ni datos)
make up             # alternativa: BD + Mailpit + API en contenedores (migra al arrancar)
make contracts      # regenera contratos y tipos TS (solo si cambias la API)
make identity-purge # limpieza de retos/tokens caducados y cuentas sin verificar (>7 días)
make identity-disable ID=<uuid> / identity-enable ID=<uuid>   # deshabilitar/rehabilitar una cuenta
make photos-check   # coherencia BD ↔ ficheros de fotos, sin cambiar nada (sale con 1 si faltan ficheros)
make photos-maintenance  # caduca subidas, borra ficheros pendientes y huérfanos (la API ya lo hace cada 5 min)
make matchmaking-generate / matchmaking-stats / matchmaking-reconcile   # motor de emparejamiento (la API genera cada 60 s)
make matchmaking-scenario   # SOLO desarrollo: escenario ficticio del iPhone (ver «Novedades de la Fase 5»)
make evaluations-scenario   # SOLO desarrollo: escenario de votos de la Fase 6 (incluye el anterior)
make backup         # copia de BD + fotos en backups/<fecha>/ (ver «Copias de seguridad»)
make restore DIR=backups/<fecha>   # restaura una copia (pide escribir el nombre de la BD)
```

Variables de entorno: `make env` crea `.env` (Compose y `TS_HOST`) y `apps/api/.env` (API: `AUTH_TOKEN_SECRET` aleatorio, cookie `Secure`, CORS) a partir de los `.env.example`, con permisos 600 y **sin sobrescribir** nunca un fichero existente. `apps/mobile/.env` es opcional (`make app` fija la URL de la API). Los `.env` nunca se suben a Git.

**API:** liveness `GET /api/v1/health` · readiness `GET /api/v1/health/ready` · OpenAPI `/api/v1/openapi.json` · Swagger `/docs` (desactivado en producción).

### Windows con WSL 2 y Docker Desktop

Clona dentro del sistema de archivos de Linux (`~/…`, no `/mnt/c/…`: es mucho más rápido) y activa en Docker Desktop *Settings → Resources → WSL integration* para tu distribución. En WSL instala Node 22 (p. ej. con `nvm`), `uv` (`curl -LsSf https://astral.sh/uv/install.sh | sh`) y `make`. `localhost` de WSL es accesible desde el navegador de Windows.

### Probar en el móvil (iPhone / Android)

1. Instala **Expo Go** (App Store / Google Play; debe soportar el SDK 58) y **Tailscale** en el móvil.
2. Sigue «Probar en tu servidor Ubuntu» (abajo): `make app` publica el *bundle* por HTTPS dentro de tu tailnet y Metro no escucha en la red local.
3. Sin Tailscale (solo demo sin cuenta): `cd apps/mobile && npx expo start` (misma Wi-Fi) o `--tunnel`; en ese caso Metro escucha en todas las interfaces de tu ordenador.

Fotos en iPhone: en Expo Go la app pide las fotos en formato compatible (JPEG); el servidor no acepta HEIC. Limitaciones: Expo Go no sirve para módulos nativos personalizados (Google Sign-In necesitará una *development build* con EAS). Desde la Fase 3 la app **llama a la API para autenticarse**: para probar cuentas en el móvil usa la configuración HTTPS por Tailscale de abajo (nunca expongas la API, PostgreSQL ni Mailpit a Internet). Sin API puedes usar «Probar la demo sin cuenta».

## Pruebas

```bash
make check          # todo lo que ejecuta la CI (requiere make services)
make check-api      # ruff + mypy + pytest (PostgreSQL real, nunca SQLite)
make contracts-check
make check-mobile   # eslint + prettier + tsc + jest
make mobile-export-web
```

Estrategia, estado actual y clasificación de `npm audit`: [docs/QUALITY.md](docs/QUALITY.md).

### Probar en tu servidor Ubuntu (Docker + Tailscale + HTTPS)

Las credenciales nunca viajan en claro y nada queda abierto a Internet: PostgreSQL, Mailpit, la API y Metro escuchan **solo en `127.0.0.1`** del servidor, y `tailscale serve` los publica por **HTTPS dentro de tu tailnet** (nunca `tailscale funnel`). La cookie de sesión web es `Secure; HttpOnly; SameSite=Strict` y la API comprueba `Origin` y `X-Cupii-Client` (CSRF); por eso Safari necesita HTTPS y el origen `https://<TS_HOST>` en `CORS_ORIGINS` (lo escribe `make env`). No se relaja ninguna protección.

**Consola de administración de Tailscale (una vez):** *DNS* → activa **MagicDNS** y, en la misma página, **Enable HTTPS** (certificados gratuitos de Let's Encrypt para `*.ts.net`). Si la primera ejecución de `tailscale serve` responde «Serve is not enabled on your tailnet», abre el enlace que imprime y apruébalo. Si usas una política de acceso (ACL) propia, permite al iPhone llegar al servidor en `tcp:443`, `tcp:8443` y `tcp:8025`; con la política por defecto no hace falta nada. **No** actives Funnel. En el servidor, `tailscale status` muestra el nombre MagicDNS completo (`<TS_HOST>`, p. ej. `ubuntu.tail1234.ts.net`); en el iPhone, Tailscale conectado a la misma tailnet.

```bash
# Actualizar el código (una vez por cambio de versión)
cd ~/cupid && git fetch origin claude/cupii-fase-1-dev-n21oq8 && git checkout claude/cupii-fase-1-dev-n21oq8 && git pull --ff-only
make setup                         # dependencias exactas (aplica el parche de react-native-web; instala Pillow)
make env TS_HOST=<TS_HOST>         # solo la primera vez: .env + apps/api/.env (secreto aleatorio, CORS, cookie Secure)
make tailnet                       # solo la primera vez (persiste): https://<TS_HOST> → app, :8443 → API, :8025 → Mailpit

# Cada sesión de pruebas
make services                      # PostgreSQL + Mailpit (Docker, 127.0.0.1, datos conservados)
make api                           # terminal 1: migraciones (… 0005 emparejamiento, 0006 evaluaciones, 0007 conexiones) + API (127.0.0.1:8000)
make app                           # terminal 2: Expo; la app llama a https://<TS_HOST>:8443
make status                        # comprobar todo · al terminar: Ctrl+C en ambas terminales y `make stop`
```

- **iPhone:** Safari → `https://<TS_HOST>` · Expo Go → escanea el QR de la terminal 2 o abre `exps://<TS_HOST>` (el *bundle* llega por HTTPS a través de `tailscale serve`).
- **Correos (verificación, recuperación, avisos):** nunca salen de la máquina; se leen en Mailpit: `https://<TS_HOST>:8025` desde el iPhone o `http://127.0.0.1:8025` en el servidor (API: `curl -s http://127.0.0.1:8025/api/v1/messages`). Mailpit acepta cualquier destinatario: usa correos inventados con dominio real (p. ej. `ana@example.com`; los dominios reservados como `.test` se rechazan como no válidos).
- **Ya tenías `apps/api/.env` de antes:** `make env` no lo sobrescribe. Añade a mano `https://<TS_HOST>` a `CORS_ORIGINS`, pon `AUTH_COOKIE_SECURE=true` y un `AUTH_TOKEN_SECRET` aleatorio (`python3 -c "import secrets;print(secrets.token_urlsafe(48))"`).
- **Si ya usas el puerto 5432** (otro PostgreSQL en el servidor): pon `POSTGRES_PORT=55432` en `.env` y el mismo puerto en `DATABASE_URL`/`TEST_DATABASE_URL` de `apps/api/.env`.
- **Alternativa en contenedores:** `make up` levanta BD + Mailpit + API (lee `apps/api/.env`; migra al arrancar); en ese caso no ejecutes `make api` (ambos usan 127.0.0.1:8000).
- **Límites por IP:** detrás de `tailscale serve` todas las peticiones llegan desde `127.0.0.1`, así que los límites por IP son compartidos por todos tus dispositivos (aceptable en desarrollo; los límites por correo siguen siendo individuales).
- **Comprobaciones:** `curl https://<TS_HOST>:8443/api/v1/health` desde un equipo de la tailnet · `make identity-disable ID=<uuid>` para probar «cuenta deshabilitada». Consultas seguras de cuentas en PostgreSQL: [docs/phases/03-identity-and-authentication.md](docs/phases/03-identity-and-authentication.md) («Consultas de soporte»).
- **Novedades de la Fase 7 en el servidor (recomendaciones y matches):**
  - `make api` aplica `0007_connections`: tablas nuevas y la columna `recommendation_lock` en `matchmaking_pairs`, sin borrar datos. La API genera recomendaciones y cierra las caducadas cada 60 s; preset `CONNECTIONS_POLICY_PRESET=small-community` para comunidades pequeñas (ver `.env.example`).
  - Escenario: `SYNTHETIC_PASSWORD=<clave inventada> make connections-scenario PRE_ACCEPT=Lucía`, `make connections-scenario-show` y `make connections-scenario-reset PRE_ACCEPT=Lucía`. Semilla a medida: `make connections-seed TARGETS="Lucía:Hugo" PRE_ACCEPT=Lucía` (`DRY_RUN=1` simula).
  - Operación: `make connections-generate`, `make connections-expire`, `make connections-stats` (embudo), `make connections-reconcile` (con `FIX=yes` corrige) y `make connections-purge` (retención de 30 días).
  - Limpieza: `make connections-clean` (simulacro) y `CONFIRM=yes`: **solo** conexiones entre cuentas sintéticas; nunca toca matches con cuentas reales.
  - Pruebas largas opcionales: `make connections-bench-db`, `make connections-e2e` (base aparte `cupid_e2e7`), `make connections-bench SIZES=1000,10000,100000` y `make connections-simulate QUICK=1` ([docs/connections/](docs/connections/)).
- **Novedades de la Fase 6 en el servidor (evaluaciones):**
  - `make api` aplica `0006_evaluations`. Crea las tablas de votos, agregados, actividad, señales, auditoría y políticas, y añade columnas a las tablas del emparejamiento; no borra datos. La API registra la política activa al arrancar (`sup-1`; preset `EVALUATIONS_POLICY_PRESET=small-community` para pocos Cupidos, ver `.env.example`).
  - Escenario: `SYNTHETIC_PASSWORD=<clave inventada> make evaluations-scenario` (incluye el de la Fase 5, añade Cupido1..6 y votos previos) y `make evaluations-scenario-show`. Rehacerlo: `make evaluations-scenario-reset`.
  - Operación: `make evaluations-stats`, `make evaluations-reconcile` (con `FIX=yes` corrige), `make evaluations-policy`, `make evaluations-cycles`, `make evaluations-invalidate …` (auditada; simulacro salvo confirmación).
  - Limpieza: `make evaluations-clean` (simulacro) y `CONFIRM=yes`: **solo** votos de cuentas sintéticas.
  - Pruebas largas opcionales: `make evaluations-bench-db`, `make evaluations-e2e` (base aparte `cupid_e2e6`) y `make evaluations-bench SIZES=1000,10000,100000` ([performance.md](docs/evaluations/performance.md)).
  - Si tu PostgreSQL de Docker ya existía, `make evaluations-bench-db` crea `cupid_e2e6` (en volúmenes nuevos la crea `infra/postgres/init`).
- **Novedades de la Fase 5 en el servidor (motor de emparejamiento):**
  - `make api` aplica `0005_matchmaking`. Solo crea tablas nuevas y un índice; no cambia ni borra nada existente. La API genera parejas y caduca asignaciones cada 60 s (`MATCHMAKING_GENERATION_INTERVAL_SECONDS`).
  - Escenario de prueba con personas ficticias: `SYNTHETIC_PASSWORD=<clave inventada> make matchmaking-scenario`. Imprime las cuentas (`mm-escenario-<n>@example.com`) y qué debe ver cada Cupido. `make matchmaking-scenario-show` lo vuelve a mostrar. Sin `SYNTHETIC_PASSWORD` genera una clave aleatoria y la imprime una vez.
  - Los pasos de la batería Q1–Q21 usan `make matchmaking-scenario-prefs WHO=… ARGS="…"`, `-seeking-off/-seeking-on WHO=…`, `-add COUNT=…` y `-regenerate`. Todos pasan por los servicios reales, igual que la app.
  - Herramientas de operación: `make matchmaking-generate` (una pasada), `make matchmaking-stats`, `make matchmaking-reconcile`.
  - Las cuentas sintéticas quedan marcadas por dataset y solo funcionan en desarrollo: las herramientas se niegan en staging/producción y con bases que no sean locales `cupid*`. `make matchmaking-clean DATASET=escenario` muestra qué borraría; con `CONFIRM=yes` borra **solo** ese dataset y sus fotos, nunca tus cuentas.
  - Rendimiento (opcional, larga): `make matchmaking-bench-db` y después `make matchmaking-bench` (base aparte `cupid_bench`; [performance.md](docs/matchmaking/performance.md)). E2E: `make matchmaking-e2e` (base aparte `cupid_e2e5`, que también prepara `make matchmaking-bench-db`).
- **Novedades de la Fase 4 en el servidor:**
  - `make api` aplica `0003_profiles` (activa PostGIS y carga 8.132 municipios) y `0004_photos`. No borra ni cambia tablas existentes: tus cuentas de la Fase 3 siguen y empiezan con el perfil vacío.
  - Las fotos se guardan en `apps/api/var/media` (ignorado por Git). Con `make up` van al volumen Docker `cupii_media`. En ambos casos sobreviven a reinicios; no borres esa carpeta ni el volumen.
  - Si tenías un perfil de prueba local de la Fase 3, al abrir el asistente con tu cuenta la app te ofrece usarlo para rellenarlo (sin fotos) o empezar de cero.
  - El sandbox (`make api-sandbox`, `X-Dev-User-Id`) ya no existe.
- **Ver los datos guardados:** consultas de soporte de solo lectura en [phases/04 §Consultas de soporte](docs/phases/04-profile-persistence-and-storage.md) (`docker compose exec db psql -U cupid cupid`).
- **Apple / Google:** «Continuar con Apple» está oculto (sin credenciales); Google necesita *development build* y credenciales (no contratadas). Ninguno se ha probado con proveedores reales.

### Copias de seguridad (BD + fotos)

La copia guarda primero la base de datos (`pg_dump`) y después las fotos, con un manifiesto (recuentos y SHA-256). Contiene datos personales y **no está cifrada**: queda en `backups/` (ignorado por Git, permisos 700/600); cífrala si sale del servidor.

```bash
make backup                                   # con `make services` + `make api` (fotos en apps/api/var/media)
make backup API_IN_DOCKER=1                   # con `make up` (fotos en el volumen cupii_media)
ls backups/                                   # una carpeta por copia: db.dump, media.tar, manifest.txt
make restore DIR=backups/<fecha>              # DESTRUCTIVO para la BD: pide escribir su nombre (cupid)
make photos-check                             # tras restaurar: 0 ficheros faltantes
```

Restaurar sustituye el contenido de la base de datos por el de la copia. Las fotos actuales no se borran: se apartan a `photos.pre-restore.<fecha>`, que puedes borrar tú cuando compruebes el resultado. Al final se reconcilian filas y ficheros. Haz la prueba primero con una copia reciente, con la API detenida.

### Batería manual Fase 7 (iPhone: Safari por HTTPS y Expo Go)

Preparación en el servidor: `SYNTHETIC_PASSWORD=<clave inventada> make connections-scenario PRE_ACCEPT=Lucía`. Usa el escenario de las Fases 5 y 6: los Cupidos votan por los servicios reales hasta respaldar Lucía+Hugo, Nuria+Diego y Sara+Marcos, y la generación real crea sus recomendaciones; Lucía ya ha pulsado «Me interesa». `make connections-scenario-show` es la vista de operador; la app nunca muestra esto. Rehacerlo: `make connections-scenario-reset PRE_ACCEPT=Lucía`. Las cuentas son `mm-escenario-<n>@example.com` (las imprime el escenario).

| # | Pasos | Resultado esperado |
|---|---|---|
| R1 | Entrar como **Hugo** → «Para ti» | Lucía, con «Los Cupidos creen que podríais encajar»; nombre, edad y municipio; sin porcentajes, distancia ni apellidos; sin «Enviar mensaje» |
| R2 | Pulsar **Me interesa** | «¡Habéis conectado!» con las dos fotos (Lucía ya estaba interesada); «Ver conexión» y «Seguir descubriendo» |
| R3 | «Ver conexión» | Detalle de Lucía con su perfil público, «El chat llegará pronto» (sin botón) y «Finalizar conexión» |
| R4 | Cerrar del todo Safari/Expo Go y reabrir; Perfil → Mis conexiones | Lucía sigue ahí; la celebración **no** se repite |
| R5 | Entrar como **Lucía** (otro dispositivo o tras cerrar sesión) | Ve «¡Habéis conectado!» una sola vez al abrir; al recargar ya no sale; Lucía en Mis conexiones |
| R6 | Entrar con Hugo en Safari **y** en Expo Go a la vez | La misma conexión en los dos; ninguna celebración repetida |
| R7 | Entrar como **Diego** → «Para ti» → **Descartar** a Nuria | La tarjeta pasa a «Revisadas»; aviso con «Deshacer» durante un rato |
| R8 | Entrar como **Nuria** | Sigue viendo a Diego igual que antes (nada revela el descarte); «Me interesa» ⇒ «Le avisaremos si también le interesas», **sin** match |
| R9 | Como Diego, en Revisadas: «Recuperar» a Nuria y después «Me interesa» | Ahora sí: «¡Habéis conectado!» (Nuria ya estaba interesada) |
| R10 | Como **Sara**: «Me interesa» a Marcos y, al momento, «Deshacer» | Vuelve a «Nuevas»; en Revisadas, con una aceptación, aparece «Retirar interés» |
| R11 | Doble toque muy rápido en «Me interesa» (Marcos con Sara) | Una sola decisión (`make connections-stats`: sin duplicados) |
| R12 | Modo avión, «Me interesa», esperar unos 6 s, quitarlo y «Reintentar» | La tarjeta vuelve con el aviso; al reintentar se guarda una sola vez |
| R13 | Hugo → Mis conexiones → Lucía → «Finalizar conexión» → confirmar | Desaparece de Mis conexiones de los dos; nada dice quién la finalizó y sus fotos dejan de servirse; la pareja no vuelve a proponerse |
| R14 | Entrar como **Cupido1** → Perfil | «Has contribuido a N conexiones», parejas respaldadas y recomendaciones; sin nombres, parejas ni porcentajes |
| R15 | `make matchmaking-scenario-seeking-off WHO=Marcos` y Sara abre «Para ti» | Marcos ya no aparece (sin explicar por qué); después `-seeking-on WHO=Marcos` |
| R16 | Como **Nuria** (conectada con Diego en R9): Perfil → Privacidad → retirar el consentimiento de datos sensibles | Su conexión se finaliza (desaparece para los dos); «Para ti» le indica que no está buscando pareja, sin recomendaciones |
| R17 | Reiniciar la API (Ctrl+C y `make api`) y `docker compose restart db` | Conexiones, decisiones y celebraciones iguales; `make connections-reconcile` limpio |
| R18 | iPhone pequeño o Safari con zoom: «Para ti» y la pantalla de match | Los botones del pie se ven sin desplazarse |
| R19 | «Probar la demo sin cuenta» → «Para ti» | La demo de siempre (etiquetada «Demo»); no llama a la API de recomendaciones |
| R20 | `make connections-clean` y después `CONFIRM=yes` | El simulacro no borra nada; con `CONFIRM=yes` solo las conexiones entre cuentas sintéticas del escenario; tus cuentas siguen |

Regresión:
- V1–V21 de la Fase 6 ([anexo de phases/06](docs/phases/06-community-evaluations.md)); V15 cambia: Lucía ya ve recomendaciones reales;
- Q1–Q21 de la Fase 5 ([anexo de phases/05](docs/phases/05-matchmaking-engine.md));
- P1–P24 de la Fase 4 y A1–A27 de la Fase 3.

Anota el número, el dispositivo (modelo, iOS) y el navegador si algo falla.

## Riesgos y pendientes

- **Solo emulación:** Safari/WebKit real, Expo Go, iOS/Android nativos, SecureStore, Tailscale y Apple/Google reales no se han probado en el contenedor cloud (baterías R1–R20, V1–V21, Q1–Q21, P1–P24 y A1–A27). Sí se probaron PostgreSQL/PostGIS, la API real (E2E con reinicios) y Chromium emulado.
- **Rendimiento medido, sin capacidad afirmada:** motor de emparejamiento medido de 100 a 100.000 registrados en un contenedor pequeño, con el cliente y la BD en la misma máquina ([performance.md](docs/matchmaking/performance.md)). La búsqueda en zonas muy densas y las 57 SQL por asignación son la deuda principal. Procesado de fotos: unos 0,7 s y 340 MB por foto de 12 MP.
- **Evaluaciones:** umbrales calibrados solo con simulaciones (recalibrar con datos reales); voto inmutable por la aplicación (no por la BD); límite por minuto por instancia; `top_up` ~160 ms y ~52 SQL ([phases/06 §Limitaciones](docs/phases/06-community-evaluations.md), [performance.md](docs/evaluations/performance.md)).
- **Recomendaciones y matches:** 1M sin medir y benchmark sin HTTP; topes por persona «blandos» (+1 en carreras); riesgo residual de inferencia en «Mi impacto» con muy poca actividad ([phases/07 §Limitaciones](docs/phases/07-recommendations-and-matches.md), [performance.md](docs/connections/performance.md)).
- **Motor:** la vista la declara el cliente. Las cuentas sintéticas son solo de desarrollo. Riesgos residuales en [phases/05 §Limitaciones](docs/phases/05-matchmaking-engine.md).
- **Fotos en disco local:** una sola instancia de API hasta el adaptador S3; copias sin cifrar en el propio servidor ([phases/04 §Limitaciones](docs/phases/04-profile-persistence-and-storage.md)).
- **Antes de usuarios reales:** revisión jurídica (condiciones, privacidad, consentimiento art. 9, conservación, EIPD), exportación de datos (RGPD), moderación de fotos, verificación real de edad, proveedor de correo con dominio propio, CAPTCHA o atestación de app, límites de frecuencia compartidos si hay varias réplicas, exclusión del catálogo de demo del paquete de producción, licencia de las fotos de IA. **No** se afirma cumplimiento del RGPD.
- **Parche de dependencia:** `react-native-web` 0.21.4 parcheado con `patch-package` ([ADR 0012](docs/decisions/0012-recorte-como-metadatos-y-parche-de-react-native-web.md)).
- `npm audit`: 22 avisos moderados en herramientas de desarrollo (clasificados en [QUALITY](docs/QUALITY.md)). Imagen Docker de la API: en el contenedor cloud solo se construye con la CA del proxy (entorno); probada así y la valida la CI.

## Documentación

[PRODUCT](docs/PRODUCT.md) (qué; §6.1 cuenta y acceso, §6.2 perfil y fotos) · [ARCHITECTURE](docs/ARCHITECTURE.md) (cómo; §7 privacidad, §8 esquema de perfiles y fotos, §9 emparejamiento, §10 evaluaciones, §11 conexiones) · [Emparejamiento](docs/matchmaking/), [Evaluaciones](docs/evaluations/) y [Conexiones](docs/connections/) (simulaciones y rendimiento) · [PROJECT_TREE](docs/PROJECT_TREE.md) (dónde) · [ROADMAP](docs/ROADMAP.md) (cuándo) · [phases/](docs/phases/INDEX.md) (histórico) · [ADR](docs/decisions/README.md) (por qué) · [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) · [QUALITY](docs/QUALITY.md) · [CHANGELOG](docs/CHANGELOG.md) · [DEMO_CATALOG](docs/DEMO_CATALOG.md) · [API](apps/api/README.md) · [Móvil](apps/mobile/README.md)
