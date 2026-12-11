# cupii

> **El amor es cosa de todos.** App de citas en la que la comunidad («Cupidos») propone y evalúa posibles parejas; las personas candidatas deciden siempre.
> Repositorio técnico: `cupid`. Este README es el **punto de entrada para recuperar el contexto**. Reglas de trabajo: [CLAUDE.md](CLAUDE.md). Histórico por fases: [docs/phases/](docs/phases/INDEX.md).

## Estado actual

| | |
|---|---|
| **Fase actual** | **4 — Persistencia de perfiles, fotos e integración** · 🧪 implementada, **pendiente de tu validación** (Safari por HTTPS y Expo Go) · detalle: [phases/04](docs/phases/04-profile-persistence-and-storage.md) |
| **Último punto de control** | 2026-12-11 · `make check` salida 0 → API **926 passed**, app **836/836** (76 suites). E2E real de API (49 + 4 tras reiniciar API y PostgreSQL + 10 de eliminación) y recorrido en Chromium con dos contextos contra la API real. Revisión de seguridad D: 10 hallazgos corregidos. **Sin commit** (pendiente de tu autorización). |
| **Próxima tarea concreta** | Tú: «Probar la Fase 4 en tu servidor Ubuntu» y la batería P1–P24 (abajo). Después, autorizar commit/push. **No empezar la Fase 5** hasta tu validación. |
| **Bloqueos** | Ninguno técnico. Pendientes externos: revisión jurídica (textos, consentimiento de datos sensibles), credenciales de Apple/Google (no contratadas), licencia del modelo de IA de las fotos de demo. |

**Completado (real):**
- Monorepo y CI (API, contratos, app, Docker).
- API FastAPI con PostgreSQL/PostGIS, Alembic (`0001_baseline` → `0004_photos`), errores RFC 9457, logs con `request_id`.
- **Identidad real en PostgreSQL** (Fase 3, [ADR 0013](docs/decisions/0013-identidad-integrada-en-el-backend.md)): registro con correo, verificación por código, inicio y cierre de sesión, sesiones persistentes con refresh rotatorio, recuperación de contraseña, edad declarada (18+), consentimientos versionados, cuenta y seguridad (sesiones, contraseña, eliminación), límites de frecuencia, verificación de ID tokens de Apple/Google en el servidor.
- **Perfiles y fotos en el servidor** (Fase 4, [ADR 0014](docs/decisions/0014-almacenamiento-de-fotos.md), [ADR 0015](docs/decisions/0015-persistencia-de-perfiles-y-sincronizacion.md)): perfil, modos, preferencias, intereses, preguntas, borrador del asistente y hasta 6 fotos con su encuadre; municipios de España (GeoNames); consentimiento de datos sensibles para «Busco pareja»; conflictos de edición entre dispositivos; eliminación de cuenta con ficheros; mantenimiento, copia y restauración.
- **Contratos** generados desde Python (OpenAPI + catálogo → tipos TS), con casos de validación compartidos.
- App Expo (iOS/Android/web): acceso (correo; Apple/Google solo si se configuran) → requisitos → elegir modo → asistente de perfil → tutorial → Cupido binario, «Para ti», Perfil; «Cuenta y seguridad»; modo demo sin cuenta.

**Simulado / local (etiquetado «Demo»):**
- catálogo de 27 identidades ficticias, parejas, propuestas, evaluaciones y «Para ti» (en cuentas reales, Cupido y «Para ti» muestran estados vacíos hasta las Fases 5–7);
- modo demo sin cuenta: perfil, borrador, roles y actividad en el dispositivo (`cupii.scope.demo.*`).

**No existe todavía:** matchmaking (Fase 5), evaluaciones y recomendaciones reales, matches, chat, rankings, notificaciones, exportación de datos (RGPD), moderación de fotos, almacenamiento S3, verificación real de edad, Google en la app (requiere *development build*).

## Stack

- **Móvil** (`apps/mobile`): Expo SDK 58 · React Native 0.88 · TypeScript estricto · Expo Router · TanStack Query · Jest + RNTL · ESLint + Prettier · npm.
- **API** (`apps/api`): Python 3.13 · FastAPI · Pydantic v2 · SQLAlchemy 2 async (psycopg 3) · Alembic · pytest · Ruff · mypy estricto · uv.
- **Datos/infra**: PostgreSQL 16 + PostGIS (Docker Compose) · GitHub Actions.

Arquitectura: monolito modular + app móvil con repositorios intercambiables → [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Estructura

Árbol detallado, responsabilidades y fase de cada módulo: **[docs/PROJECT_TREE.md](docs/PROJECT_TREE.md)**.

```
apps/mobile/    App Expo: src/app (rutas, auth/, account/) · features (auth, account, …) · components (+form) · design · domain (+profile, auth) · data (mock, http, auth) · contracts (generados) · session (Auth + Session)
apps/api/       FastAPI: src/cupid_api (core, api/v1, health, modules/identity, modules/profiles, modules/photos, contracts.py) · migrations · tests
contracts/      OpenAPI + catálogo generados desde Python; casos de validación compartidos
infra/          postgres/init · scripts (env, backup, restore, municipios) · e2e/ (escenario real de la Fase 4)
.github/ · Makefile (`make help`)
docs/           PRODUCT · ARCHITECTURE · PROJECT_TREE · ROADMAP · DESIGN_SYSTEM · CHANGELOG · QUALITY · DEMO_CATALOG · phases/ · decisions/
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
make backup         # copia de BD + fotos en backups/<fecha>/ (ver «Copias de seguridad»)
make restore DIR=backups/<fecha>   # restaura una copia (pide escribir el nombre de la BD)
```

Variables de entorno: `make env` crea `.env` (Compose y `TS_HOST`) y `apps/api/.env` (API: `AUTH_TOKEN_SECRET` aleatorio, cookie `Secure`, CORS) a partir de los `.env.example`, con permisos 600 y **sin sobrescribir** nunca un fichero existente. `apps/mobile/.env` es opcional (`make app` fija la URL de la API). Los `.env` nunca se suben a Git.

**API:** liveness `GET /api/v1/health` · readiness `GET /api/v1/health/ready` · OpenAPI `/api/v1/openapi.json` · Swagger `/docs` (desactivado en producción).

### Windows con WSL 2 y Docker Desktop

Clona dentro del sistema de archivos de Linux (`~/…`, no `/mnt/c/…`: es mucho más rápido) y activa en Docker Desktop *Settings → Resources → WSL integration* para tu distribución. En WSL instala Node 22 (p. ej. con `nvm`), `uv` (`curl -LsSf https://astral.sh/uv/install.sh | sh`) y `make`. `localhost` de WSL es accesible desde el navegador de Windows.

### Probar en el móvil (iPhone / Android)

1. Instala **Expo Go** (App Store / Google Play; debe soportar el SDK 58) y **Tailscale** en el móvil.
2. Sigue «Probar la Fase 4 en tu servidor Ubuntu» (abajo): `make app` publica el *bundle* por HTTPS dentro de tu tailnet y Metro no escucha en la red local.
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

### Probar la Fase 4 en tu servidor Ubuntu (Docker + Tailscale + HTTPS)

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
make api                           # terminal 1: migraciones (0003 perfiles + municipios, 0004 fotos) + API (127.0.0.1:8000)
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

### Batería manual Fase 4 (Safari iPhone por HTTPS y Expo Go)

S = Safari (`https://<TS_HOST>`), E = Expo Go; si no se indica, en ambos. Usa dos cuentas inventadas (p. ej. `ana@example.com`, `beto@example.com`) y fotos que no sean de personas reales (paisajes, objetos). Los datos ahora viven en el servidor.

| # | Pasos | Resultado esperado |
|---|---|---|
| P1 | Cuenta nueva (o de la Fase 3) → iniciar sesión | «Elige cómo usar cupii» (sin insignia DEMO) |
| P2 | Elegir «Ser Cupido» | Va al asistente sin pedir consentimiento; no pide género ni preferencias |
| P3 | Con otra cuenta: «Ambas cosas» o «Encontrar pareja» | Tarjeta «Para buscar pareja necesitamos tu permiso» con enlace a documentos (borrador). «Ahora no» la cierra sin elegir modo; marcar la casilla continúa al asistente |
| P4 | Lo básico: fecha de nacimiento | Solo lectura, «Declarada en tu cuenta» (la de los requisitos) |
| P5 | Ciudad: escribir «Sant», «Málaga», «a Coruña» | Sugerencias de municipios reales (con provincia); solo se acepta uno de la lista; nunca pide ubicación del GPS |
| P6 | Fotos: añadir 2 (S: archivo o cámara; E: galería, incluida una foto HEIC del iPhone) | Editor de encuadre 4:5 → fases «subiendo/procesando» → la foto aparece; contador «2 de 6» |
| P7 | Foto: menú «⋯» → reencuadrar, hacer principal, sustituir, eliminar | Cada cambio se refleja; la principal pasa a la primera posición |
| P8 | Intentar una 7.ª foto (con 6) | No se permite; mensaje claro |
| P9 | A mitad del asistente: cerrar Safari/Expo Go y volver a entrar | Retoma en el mismo paso con lo escrito («Cambios guardados») |
| P10 | Completar y «Guardar perfil» | Tutorial; luego Perfil con «Visible para buscar pareja» o «Te falta: …» y el % de completitud |
| P11 | Cupido y «Para ti» con la cuenta real | Estados vacíos («Todavía no hay parejas…»), sin perfiles de demo |
| P12 | **Mismo usuario en S y en E**: editar la bio en S; abrir Perfil en E (volver a la app o recargar) | E muestra la bio nueva y las mismas fotos |
| P13 | Editar la misma sección en S y en E sin recargar; guardar en ambos | El segundo muestra «Este perfil se ha actualizado desde otro dispositivo…» y carga la versión más reciente para revisar y volver a guardar; nada se pisa en silencio |
| P14 | En el servidor: Ctrl+C a la API y `docker compose restart db`; volver a arrancar `make api`; recargar en S y E | Perfil, preferencias y fotos intactos |
| P15 | Perfil → Preferencias: cambiar edad y distancia | Se guarda; las preferencias siguen siendo privadas (no salen en «Ver como me ven») |
| P16 | «Ver como me ven» | Nombre, edad, ciudad, fotos con su encuadre; sin fecha exacta, género, preferencias ni correo |
| P17 | Cuenta y seguridad → Privacidad → retirar «Datos sensibles del perfil» | Aviso previo; al confirmar, «Busco pareja» se desactiva y desaparecen género y preferencias |
| P18 | Volver a activar «Busco pareja» | Vuelve a pedir el consentimiento; el género y las preferencias hay que darlos de nuevo |
| P19 | Cerrar sesión con Ana y entrar con Beto en el mismo dispositivo | Beto no ve nada de Ana (ni fotos ni borrador) |
| P20 | Copiar en otra pestaña la dirección de una foto (S: mantener pulsada → abrir en pestaña nueva) y borrar después esa foto | Tras borrarla, la dirección deja de funcionar (puede seguir en la caché de esa pestaña unos minutos) |
| P21 | «Probar la demo sin cuenta» | Etiquetada DEMO, datos ficticios, fecha editable, sin consentimiento; no afecta a ninguna cuenta |
| P22 | Eliminar la cuenta de Beto | Vuelve al acceso; con `make photos-check` en el servidor no queda ningún fichero huérfano |
| P23 | En el servidor: `make backup` y `ls backups/` | Carpeta con `db.dump`, `media.tar` y `manifest.txt` |
| P24 | S: zoom al tocar campos (ciudad, bio) y teclado en el asistente | Sin zoom al enfocar, el pie con «Siguiente» visible, el zoom de accesibilidad sigue funcionando |

Regresión: batería A1–A27 de la Fase 3 ([phases/03, anexo](docs/phases/03-identity-and-authentication.md)), M1–M21 de la 2E y C1–C18 de la 1C. Anota número, dispositivo (modelo, iOS) y navegador si algo falla.

## Riesgos y pendientes

- **Solo emulación:** Safari/WebKit real, Expo Go, iOS/Android nativos (selector de fotos, HEIC → JPEG), SecureStore, Tailscale y Apple/Google reales no se han probado en el contenedor cloud: baterías P1–P24 y A1–A27. Sí se probaron Docker, PostgreSQL/PostGIS, Mailpit, la API real (E2E con reinicios) y Chromium con dos contextos.
- **Sin pruebas de carga:** hay mediciones de procesado de fotos (~0,7 s y ~340 MB por foto de 12 MP), pero no se afirma ninguna capacidad en número de usuarios.
- **Fotos en disco local:** una sola instancia de API hasta el adaptador S3; copias sin cifrar en el propio servidor ([phases/04 §Limitaciones](docs/phases/04-profile-persistence-and-storage.md)).
- **Antes de usuarios reales:** revisión jurídica (condiciones, privacidad, consentimiento art. 9, conservación, EIPD), exportación de datos (RGPD), moderación de fotos, verificación real de edad, proveedor de correo con dominio propio, CAPTCHA o atestación de app, límites de frecuencia compartidos si hay varias réplicas, exclusión del catálogo de demo del paquete de producción, licencia de las fotos de IA. **No** se afirma cumplimiento del RGPD.
- **Parche de dependencia:** `react-native-web` 0.21.4 parcheado con `patch-package` ([ADR 0012](docs/decisions/0012-recorte-como-metadatos-y-parche-de-react-native-web.md)).
- `npm audit`: 22 avisos moderados en herramientas de desarrollo (clasificados en [QUALITY](docs/QUALITY.md)). Imagen Docker de la API: en el contenedor cloud solo se construye con la CA del proxy (entorno); probada así y la valida la CI.

## Documentación

[PRODUCT](docs/PRODUCT.md) (qué; §6.1 cuenta y acceso, §6.2 perfil y fotos) · [ARCHITECTURE](docs/ARCHITECTURE.md) (cómo; §7 privacidad, §8 esquema de perfiles y fotos) · [PROJECT_TREE](docs/PROJECT_TREE.md) (dónde) · [ROADMAP](docs/ROADMAP.md) (cuándo) · [phases/](docs/phases/INDEX.md) (histórico) · [ADR](docs/decisions/README.md) (por qué) · [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) · [QUALITY](docs/QUALITY.md) · [CHANGELOG](docs/CHANGELOG.md) · [DEMO_CATALOG](docs/DEMO_CATALOG.md) · [API](apps/api/README.md) · [Móvil](apps/mobile/README.md)
