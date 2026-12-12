# cupii

> **El amor es cosa de todos.** App de citas en la que la comunidad («Cupidos») propone y evalúa posibles parejas; las personas candidatas deciden siempre.
> Repositorio técnico: `cupid`. Este README es el **punto de entrada para recuperar el contexto**. Reglas de trabajo: [CLAUDE.md](CLAUDE.md). Histórico por fases: [docs/phases/](docs/phases/INDEX.md).

## Estado actual

| | |
|---|---|
| **Fase actual** | **5 — Motor de emparejamiento y parejas candidatas** · 🧪 implementada, **pendiente de tu validación** (iPhone: Safari por HTTPS y Expo Go) · detalle: [phases/05](docs/phases/05-matchmaking-engine.md) |
| **Último punto de control** | 2026-12-12 · `make check` salida 0 → API **1161 passed**, app **869/869** (78 suites). E2E real de la Fase 5 33/33 (uvicorn + PostgreSQL, con reinicio), Chromium emulado contra la API real, simulaciones y benchmark de 100 a 100.000. Revisión de seguridad D3: 4 hallazgos corregidos. **Sin commit** (pendiente de tu autorización). |
| **Próxima tarea concreta** | Tú: «Probar en tu servidor Ubuntu» (novedades de la Fase 5) y la batería **Q1–Q21** (abajo). Después, autorizar el commit. **No empezar la Fase 6** hasta tu validación. |
| **Bloqueos** | Ninguno técnico. Pendientes externos: revisión jurídica (textos, consentimiento de datos sensibles), credenciales de Apple/Google (no contratadas), licencia del modelo de IA de las fotos de demo. |

**Completado (real):**
- Monorepo y CI (API, contratos, app, Docker).
- API FastAPI con PostgreSQL/PostGIS, Alembic (`0001_baseline` → `0005_matchmaking`), errores RFC 9457, logs con `request_id`.
- **Identidad real en PostgreSQL** (Fase 3, [ADR 0013](docs/decisions/0013-identidad-integrada-en-el-backend.md)): registro con correo, verificación por código, inicio y cierre de sesión, sesiones persistentes con refresh rotatorio, recuperación de contraseña, edad declarada (18+), consentimientos versionados, cuenta y seguridad (sesiones, contraseña, eliminación), límites de frecuencia, verificación de ID tokens de Apple/Google en el servidor.
- **Motor de emparejamiento** (Fase 5, [ADR 0016](docs/decisions/0016-motor-de-emparejamiento-hibrido-acotado.md)): parejas candidatas reales con compatibilidad recíproca y estricta (género, edad, distancia), generación acotada en PostgreSQL/PostGIS, asignación temporal a Cupidos con límites de exposición, fotos solo por asignación; en la app, la pestaña Cupido muestra parejas reales (sin votos todavía). Herramientas de desarrollo: datos sintéticos, escenario del iPhone, simulaciones y benchmark ([docs/matchmaking/](docs/matchmaking/)).
- **Perfiles y fotos en el servidor** (Fase 4, [ADR 0014](docs/decisions/0014-almacenamiento-de-fotos.md), [ADR 0015](docs/decisions/0015-persistencia-de-perfiles-y-sincronizacion.md)): perfil, modos, preferencias, intereses, preguntas, borrador del asistente y hasta 6 fotos con su encuadre; municipios de España (GeoNames); consentimiento de datos sensibles para «Busco pareja»; conflictos de edición entre dispositivos; eliminación de cuenta con ficheros; mantenimiento, copia y restauración.
- **Contratos** generados desde Python (OpenAPI + catálogo → tipos TS), con casos de validación compartidos.
- App Expo (iOS/Android/web): acceso (correo; Apple/Google solo si se configuran) → requisitos → elegir modo → asistente de perfil → tutorial → Cupido binario, «Para ti», Perfil; «Cuenta y seguridad»; modo demo sin cuenta.

**Simulado / local (etiquetado «Demo»):**
- catálogo de 27 identidades ficticias, parejas, propuestas, evaluaciones y «Para ti» (en cuentas reales, Cupido ya muestra parejas reales sin votos; «Para ti» sigue vacío hasta la Fase 7);
- cuentas sintéticas de desarrollo (`make matchmaking-scenario` / `matchmaking-seed`), marcadas por dataset, con fotos ficticias de la demo; nunca en staging/producción;
- modo demo sin cuenta: perfil, borrador, roles y actividad en el dispositivo (`cupii.scope.demo.*`).

**No existe todavía:** votos y evaluaciones reales (Fase 6), recomendaciones reales, matches, chat, rankings, notificaciones, exportación de datos (RGPD), moderación de fotos, almacenamiento S3, verificación real de edad, Google en la app (requiere *development build*).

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
make api                           # terminal 1: migraciones (… 0004 fotos, 0005 emparejamiento) + API (127.0.0.1:8000)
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

### Batería manual Fase 5 (iPhone: Safari por HTTPS y Expo Go)

| # | Pasos | Resultado esperado |
|---|---|---|
| Q1 | En el servidor: `make matchmaking-scenario` y `make matchmaking-scenario-show` | Lista de personas, credenciales y parejas activas; Pedro y Paco sin pareja; Inés, Sofía, Carlos, Lucas y Darío no aparecen como candidatos |
| Q2 | Iniciar sesión como **Carlos** (solo Cupido) → pestaña Cupido | Una pareja con nombres, edad, municipio y fotos; sin apellidos, distancias ni porcentajes |
| Q3 | Tocar cada persona | Ficha con bio, intereses, estilo de vida, «Personalidad» y preguntas; sin «Perfil ficticio» (no es la demo) |
| Q4 | Mirar las chispas | Solo coincidencias reales; si no hay ninguna: «Dos formas diferentes de ver la vida. ¿Crees que podrían encajar?» |
| Q5 | Pie de pantalla | «Las valoraciones llegarán pronto: todavía no cuentan.» y «Ver otra pareja · prueba, no cuenta»; **no** hay botones de voto |
| Q6 | «Ver otra pareja · prueba, no cuenta» varias veces | Cambia de pareja al instante (la siguiente ya estaba precargada); nunca aparece Carlos, Pedro ni Paco |
| Q7 | Comprobar que no se mezclan Madrid y Barcelona | Berta y Biel solo juntos; Gema y Olga solo juntas |
| Q8 | Iniciar sesión como **Nuria** (ambos roles) → Cupido | Parejas ajenas; nunca una en la que esté Nuria |
| Q9 | Iniciar sesión como **Inés** (sin foto) → Cupido | Parejas para evaluar (es Cupido); Inés no aparece en las de nadie |
| Q10 | Iniciar sesión como **Lucía** (solo busca pareja) | Solo las pestañas «Para ti» y Perfil (sin Cupido); «Para ti» vacío hasta la Fase 7 |
| Q11 | Con Carlos viendo una pareja con **Rocío**: en el servidor, `make matchmaking-scenario-prefs WHO=Rocío ARGS="--age-min 40 --age-max 45"` | Al pasar de pareja o recargar: «Esta pareja ya no está disponible» y otra pareja; Rocío ya no sale con hombres de menos de 40 |
| Q12 | `make matchmaking-scenario-seeking-off WHO=Hugo` | Hugo desaparece de las parejas (también de una abierta, al recargar); sus fotos de asignación dejan de cargar |
| Q13 | `make matchmaking-scenario-seeking-on WHO=Hugo` y esperar 1 min (o `make matchmaking-scenario-regenerate`) | Hugo vuelve a aparecer en parejas |
| Q14 | `make matchmaking-scenario-add COUNT=4` y esperar 1 min | Aparecen personas nuevas en las parejas (prioridad de perfiles nuevos) |
| Q15 | Con la app en una pareja: en el servidor, Ctrl+C a la API, `docker compose restart db` y `make api` | Al recargar, la misma asignación abierta (si no han pasado 30 min) o una nueva; nada se pierde |
| Q16 | Dejar una pareja abierta más de 30 min y volver | Aviso de no disponible y otra pareja (la asignación caducó) |
| Q17 | Safari: abrir en una pestaña nueva la dirección de una foto de la pareja; luego pasar de pareja | Tras soltarla, esa dirección responde 404 (puede quedar en la caché de la pestaña unos minutos) |
| Q18 | Cerrar sesión con Carlos y entrar con Diego en el mismo dispositivo | Diego no ve las parejas de Carlos (se vacía la caché) |
| Q19 | «Probar la demo sin cuenta» → Cupido | La demo de siempre (etiquetada DEMO, con votos locales); no toca las cuentas |
| Q20 | Expo Go: repetir Q2, Q5 y Q6 | Igual que en Safari; fotos con su encuadre, sin deformar |
| Q21 | En el servidor: `make matchmaking-clean DATASET=escenario` y después con `CONFIRM=yes` | La primera ejecución solo cuenta (no borra nada); la segunda borra **solo** las cuentas del escenario y sus fotos; tus cuentas siguen intactas |

Regresión: P1–P24 de la Fase 4 ([anexo de phases/04](docs/phases/04-profile-persistence-and-storage.md)) y A1–A27 de la Fase 3 ([anexo de phases/03](docs/phases/03-identity-and-authentication.md)). Anota el número, el dispositivo (modelo, iOS) y el navegador si algo falla.

## Riesgos y pendientes

- **Solo emulación:** Safari/WebKit real, Expo Go, iOS/Android nativos, SecureStore, Tailscale y Apple/Google reales no se han probado en el contenedor cloud (baterías Q1–Q21, P1–P24 y A1–A27). Sí se probaron PostgreSQL/PostGIS, la API real (E2E con reinicios) y Chromium emulado.
- **Rendimiento medido, sin capacidad afirmada:** motor de emparejamiento medido de 100 a 100.000 registrados en un contenedor pequeño, con el cliente y la BD en la misma máquina ([performance.md](docs/matchmaking/performance.md)). La búsqueda en zonas muy densas y las 57 SQL por asignación son la deuda principal. Procesado de fotos: unos 0,7 s y 340 MB por foto de 12 MP.
- **Motor:** sin votos hasta la Fase 6 (la vista la declara el cliente). Las cuentas sintéticas son solo de desarrollo. Riesgos residuales en [phases/05 §Limitaciones](docs/phases/05-matchmaking-engine.md).
- **Fotos en disco local:** una sola instancia de API hasta el adaptador S3; copias sin cifrar en el propio servidor ([phases/04 §Limitaciones](docs/phases/04-profile-persistence-and-storage.md)).
- **Antes de usuarios reales:** revisión jurídica (condiciones, privacidad, consentimiento art. 9, conservación, EIPD), exportación de datos (RGPD), moderación de fotos, verificación real de edad, proveedor de correo con dominio propio, CAPTCHA o atestación de app, límites de frecuencia compartidos si hay varias réplicas, exclusión del catálogo de demo del paquete de producción, licencia de las fotos de IA. **No** se afirma cumplimiento del RGPD.
- **Parche de dependencia:** `react-native-web` 0.21.4 parcheado con `patch-package` ([ADR 0012](docs/decisions/0012-recorte-como-metadatos-y-parche-de-react-native-web.md)).
- `npm audit`: 22 avisos moderados en herramientas de desarrollo (clasificados en [QUALITY](docs/QUALITY.md)). Imagen Docker de la API: en el contenedor cloud solo se construye con la CA del proxy (entorno); probada así y la valida la CI.

## Documentación

[PRODUCT](docs/PRODUCT.md) (qué; §6.1 cuenta y acceso, §6.2 perfil y fotos) · [ARCHITECTURE](docs/ARCHITECTURE.md) (cómo; §7 privacidad, §8 esquema de perfiles y fotos, §9 emparejamiento) · [Emparejamiento](docs/matchmaking/) (simulaciones y rendimiento) · [PROJECT_TREE](docs/PROJECT_TREE.md) (dónde) · [ROADMAP](docs/ROADMAP.md) (cuándo) · [phases/](docs/phases/INDEX.md) (histórico) · [ADR](docs/decisions/README.md) (por qué) · [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) · [QUALITY](docs/QUALITY.md) · [CHANGELOG](docs/CHANGELOG.md) · [DEMO_CATALOG](docs/DEMO_CATALOG.md) · [API](apps/api/README.md) · [Móvil](apps/mobile/README.md)
