# cupii

> **El amor es cosa de todos.** App de citas en la que la comunidad («Cupidos») propone y evalúa posibles parejas; las personas candidatas deciden siempre.
> Repositorio técnico: `cupid`. Este README es el **punto de entrada para recuperar el contexto**. Reglas de trabajo: [CLAUDE.md](CLAUDE.md). Histórico por fases: [docs/phases/](docs/phases/INDEX.md).

## Estado actual

| | |
|---|---|
| **Fase actual** | **3 — Identidad, autenticación y seguridad de acceso** · ✅ implementada · 🧪 probada automáticamente, en Chromium emulado y con Docker/Mailpit reales · 🔒 revisión de seguridad final cerrada · 👤 **pendiente de validación del propietario** (Safari del iPhone por HTTPS/Tailscale y Expo Go) · en Git (rama `claude/cupii-fase-1-dev-n21oq8`) |
| **Último punto de control** | 2026-12-09 · Pruebas reales: `make check` salida 0 → API **792 passed, 0 skipped**, app **768/768** (66 suites), contratos al día; expo-doctor 20/20; export web OK; Playwright Chromium emulado contra la API y PostgreSQL reales (registro, verificación, requisitos, onboarding, cuenta, sesiones, cierre de sesión, recuperación, eliminación, aislamiento entre cuentas) ✅; Docker real: PostgreSQL + Mailpit + migraciones + API, correos de registro y recuperación leídos en Mailpit ✅. Revisiones de seguridad D (5 hallazgos) y E (7 hallazgos) corregidas. **WebKit/Safari real, Expo Go, Tailscale real y Apple/Google reales no probados.** Detalle: [phases/03](docs/phases/03-identity-and-authentication.md). |
| **Próxima tarea concreta** | 1) El propietario prepara el servidor («Probar la Fase 3 en tu servidor Ubuntu», abajo) y ejecuta la **batería manual Fase 3** en Safari del iPhone y Expo Go. 2) Solo tras su aprobación expresa: Fase 4 — persistencia de perfiles ([ROADMAP](docs/ROADMAP.md)). **No empezar la Fase 4 antes.** Se puede hacer `/clear`: el contexto está en este README y en [phases/03](docs/phases/03-identity-and-authentication.md) (pendientes clasificados por momento). |
| **Bloqueos** | Ninguno técnico. Pendientes externos: revisión jurídica de textos y consentimientos, credenciales de Apple/Google (no contratadas), licencia del modelo de IA de las fotos de demo. |

**Completado (real):**
- Monorepo y CI (API, contratos, app, Docker).
- API FastAPI con PostgreSQL/PostGIS, Alembic (`0001_baseline`, `0002_identity`), errores RFC 9457, logs con `request_id`.
- **Identidad real en PostgreSQL** (Fase 3, [ADR 0013](docs/decisions/0013-identidad-integrada-en-el-backend.md)): registro con correo, verificación por código, inicio y cierre de sesión, sesiones persistentes con refresh rotatorio, recuperación de contraseña, edad declarada (18+), consentimientos versionados, cuenta y seguridad (sesiones, contraseña, eliminación), límites de frecuencia, verificación de ID tokens de Apple/Google en el servidor.
- **Contratos** generados desde Python (OpenAPI + catálogo → tipos TS), con casos de validación compartidos.
- App Expo (iOS/Android/web): acceso (correo; Apple/Google solo si se configuran) → requisitos → elegir modo → asistente de perfil → tutorial → Cupido binario, «Para ti», Perfil; «Cuenta y seguridad»; modo demo sin cuenta.

**Simulado / local (etiquetado «Demo» o «Perfil de prueba»):**
- catálogo de 27 identidades ficticias, parejas, propuestas, evaluaciones y «Para ti»;
- perfil de prueba, borrador, roles y actividad: en el dispositivo, **aislados por cuenta** (`cupii.scope.<cuenta|demo>.*`);
- sandbox de contratos `/api/v1/me/*` (desactivado por defecto).

**No existe todavía:** perfiles/preferencias/fotos en servidor (Fase 4), subida de fotos, matchmaking, matches, chat, rankings, notificaciones, verificación real de edad, Google en la app (requiere *development build*).

## Stack

- **Móvil** (`apps/mobile`): Expo SDK 58 · React Native 0.88 · TypeScript estricto · Expo Router · TanStack Query · Jest + RNTL · ESLint + Prettier · npm.
- **API** (`apps/api`): Python 3.13 · FastAPI · Pydantic v2 · SQLAlchemy 2 async (psycopg 3) · Alembic · pytest · Ruff · mypy estricto · uv.
- **Datos/infra**: PostgreSQL 16 + PostGIS (Docker Compose) · GitHub Actions.

Arquitectura: monolito modular + app móvil con repositorios intercambiables → [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Estructura

Árbol detallado, responsabilidades y fase de cada módulo: **[docs/PROJECT_TREE.md](docs/PROJECT_TREE.md)**.

```
apps/mobile/    App Expo: src/app (rutas, auth/, account/) · features (auth, account, …) · components (+form) · design · domain (+profile, auth) · data (mock, http, auth) · contracts (generados) · session (Auth + Session)
apps/api/       FastAPI: src/cupid_api (core, api/v1, health, modules/identity, modules/profiles, contracts.py) · migrations · tests
contracts/      OpenAPI + catálogo generados desde Python; casos de validación compartidos
infra/ · .github/ · Makefile (`make help`)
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
make api            # migraciones + API con identidad real → http://127.0.0.1:8000 (correo en Mailpit)
make app            # Expo (web y Expo Go); con TS_HOST, por HTTPS de Tailscale; sin él, http://localhost:8081
make mobile-web     # app en el navegador de este equipo → http://localhost:8081 («Probar la demo sin cuenta» no necesita API)
make api-sandbox    # API con el sandbox /api/v1/me/* (APP_ENV=development DEV_SANDBOX_ENABLED=true; NO es autenticación)
make status         # contenedores, API, Mailpit, Metro y `tailscale serve`
make stop           # detiene los contenedores (nunca borra volúmenes ni datos)
make up             # alternativa: BD + Mailpit + API en contenedores (migra al arrancar)
make contracts      # regenera contratos y tipos TS (solo si cambias la API)
make identity-purge # limpieza de retos/tokens caducados y cuentas sin verificar (>7 días)
make identity-disable ID=<uuid> / identity-enable ID=<uuid>   # deshabilitar/rehabilitar una cuenta
```

Variables de entorno: `make env` crea `.env` (Compose y `TS_HOST`) y `apps/api/.env` (API: `AUTH_TOKEN_SECRET` aleatorio, cookie `Secure`, CORS) a partir de los `.env.example`, con permisos 600 y **sin sobrescribir** nunca un fichero existente. `apps/mobile/.env` es opcional (`make app` fija la URL de la API). Los `.env` nunca se suben a Git.

**API:** liveness `GET /api/v1/health` · readiness `GET /api/v1/health/ready` · OpenAPI `/api/v1/openapi.json` · Swagger `/docs` (desactivado en producción).

### Windows con WSL 2 y Docker Desktop

Clona dentro del sistema de archivos de Linux (`~/…`, no `/mnt/c/…`: es mucho más rápido) y activa en Docker Desktop *Settings → Resources → WSL integration* para tu distribución. En WSL instala Node 22 (p. ej. con `nvm`), `uv` (`curl -LsSf https://astral.sh/uv/install.sh | sh`) y `make`. `localhost` de WSL es accesible desde el navegador de Windows.

### Probar en el móvil (iPhone / Android)

1. Instala **Expo Go** (App Store / Google Play; debe soportar el SDK 58) y **Tailscale** en el móvil.
2. Sigue «Probar la Fase 3 en tu servidor Ubuntu» (abajo): `make app` publica el *bundle* por HTTPS dentro de tu tailnet y Metro no escucha en la red local.
3. Sin Tailscale (solo demo sin cuenta): `cd apps/mobile && npx expo start` (misma Wi-Fi) o `--tunnel`; en ese caso Metro escucha en todas las interfaces de tu ordenador.

Limitaciones: Expo Go no sirve para módulos nativos personalizados (Google Sign-In necesitará una *development build* con EAS). Desde la Fase 3 la app **llama a la API para autenticarse**: para probar cuentas en el móvil usa la configuración HTTPS por Tailscale de abajo (nunca expongas la API, PostgreSQL ni Mailpit a Internet). Sin API puedes usar «Probar la demo sin cuenta».

## Pruebas

```bash
make check          # todo lo que ejecuta la CI (requiere make services)
make check-api      # ruff + mypy + pytest (PostgreSQL real, nunca SQLite)
make contracts-check
make check-mobile   # eslint + prettier + tsc + jest
make mobile-export-web
```

Estrategia, estado actual y clasificación de `npm audit`: [docs/QUALITY.md](docs/QUALITY.md).

### Probar la Fase 3 en tu servidor Ubuntu (Docker + Tailscale + HTTPS)

Las credenciales nunca viajan en claro y nada queda abierto a Internet: PostgreSQL, Mailpit, la API y Metro escuchan **solo en `127.0.0.1`** del servidor, y `tailscale serve` los publica por **HTTPS dentro de tu tailnet** (nunca `tailscale funnel`). La cookie de sesión web es `Secure; HttpOnly; SameSite=Strict` y la API comprueba `Origin` y `X-Cupii-Client` (CSRF); por eso Safari necesita HTTPS y el origen `https://<TS_HOST>` en `CORS_ORIGINS` (lo escribe `make env`). No se relaja ninguna protección.

**Consola de administración de Tailscale (una vez):** *DNS* → activa **MagicDNS** y, en la misma página, **Enable HTTPS** (certificados gratuitos de Let's Encrypt para `*.ts.net`). Si la primera ejecución de `tailscale serve` responde «Serve is not enabled on your tailnet», abre el enlace que imprime y apruébalo. Si usas una política de acceso (ACL) propia, permite al iPhone llegar al servidor en `tcp:443`, `tcp:8443` y `tcp:8025`; con la política por defecto no hace falta nada. **No** actives Funnel. En el servidor, `tailscale status` muestra el nombre MagicDNS completo (`<TS_HOST>`, p. ej. `ubuntu.tail1234.ts.net`); en el iPhone, Tailscale conectado a la misma tailnet.

```bash
# Actualizar el código (una vez por cambio de versión)
cd ~/cupid && git fetch origin claude/cupii-fase-1-dev-n21oq8 && git checkout claude/cupii-fase-1-dev-n21oq8 && git pull --ff-only
make setup                         # dependencias exactas (aplica el parche de react-native-web)
make env TS_HOST=<TS_HOST>         # solo la primera vez: .env + apps/api/.env (secreto aleatorio, CORS, cookie Secure)
make tailnet                       # solo la primera vez (persiste): https://<TS_HOST> → app, :8443 → API, :8025 → Mailpit

# Cada sesión de pruebas
make services                      # PostgreSQL + Mailpit (Docker, 127.0.0.1, datos conservados)
make api                           # terminal 1: migraciones + API (127.0.0.1:8000)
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
- **Apple / Google:** «Continuar con Apple» está oculto (sin credenciales); Google necesita *development build* y credenciales (no contratadas). Ninguno se ha probado con proveedores reales.

### Batería manual Fase 3 (Safari iPhone por HTTPS y Expo Go)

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

Regresión: repetir M1–M21 de la 2E ([phases/02E, anexo](docs/phases/02E-ux-refinement.md)) y C1–C18 de la 1C ([phases/01C](docs/phases/01C-realistic-demo.md)) en una cuenta real o en la demo. Anota número, dispositivo (modelo, iOS) y navegador si algo falla.

## Riesgos y pendientes

- **Solo emulación:** Safari/WebKit real, Expo Go, iOS/Android nativos, SecureStore real, Tailscale real y Apple/Google reales no se han probado (no disponibles en el contenedor cloud): batería A1–A27. Docker, PostgreSQL de Compose y Mailpit sí se probaron.
- **Pendientes clasificados** (antes de cerrar la Fase 3, en la Fase 4, antes de la beta, antes del lanzamiento, con escalado horizontal): [phases/03 §Pendientes clasificados](docs/phases/03-identity-and-authentication.md).
- **Antes de usuarios reales:** revisión jurídica (condiciones, privacidad, consentimiento art. 9, conservación, EIPD), verificación real de edad, proveedor de correo con dominio propio, CAPTCHA o atestación de app, límites de frecuencia compartidos si hay varias réplicas, exclusión del catálogo de demo del paquete de producción, licencia de las fotos de IA ([phases/03 §Limitaciones y deuda](docs/phases/03-identity-and-authentication.md)).
- **Datos de perfil aún locales** (por cuenta) hasta la Fase 4; fotos del dispositivo en web no sobreviven a recargar (`blob:`).
- **Parche de dependencia:** `react-native-web` 0.21.4 parcheado con `patch-package` ([ADR 0012](docs/decisions/0012-recorte-como-metadatos-y-parche-de-react-native-web.md)).
- **Sandbox `/api/v1/me/*`:** desactivado por defecto, doble activación, nunca en staging/producción, no autentica rutas reales ([ADR 0010](docs/decisions/0010-sandbox-con-doble-activacion-explicita.md)).
- `npm audit`: 22 avisos moderados en herramientas de desarrollo (clasificados en [QUALITY](docs/QUALITY.md)). Imagen Docker de la API: en el contenedor cloud solo se construye con la CA del proxy (entorno); la valida la CI.

## Documentación

[PRODUCT](docs/PRODUCT.md) (qué; §6.1 cuenta y acceso) · [ARCHITECTURE](docs/ARCHITECTURE.md) (cómo; §7 privacidad, §8 esquema futuro) · [PROJECT_TREE](docs/PROJECT_TREE.md) (dónde) · [ROADMAP](docs/ROADMAP.md) (cuándo) · [phases/](docs/phases/INDEX.md) (histórico) · [ADR](docs/decisions/README.md) (por qué) · [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) · [QUALITY](docs/QUALITY.md) · [CHANGELOG](docs/CHANGELOG.md) · [DEMO_CATALOG](docs/DEMO_CATALOG.md) · [API](apps/api/README.md) · [Móvil](apps/mobile/README.md)
