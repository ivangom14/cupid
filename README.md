# cupii

> **El amor es cosa de todos.** App de citas en la que la comunidad («Cupidos») propone y evalúa posibles parejas; las personas candidatas deciden siempre.
> Repositorio técnico: `cupid`. Este README es el **punto de entrada para recuperar el contexto** (ver también [CLAUDE.md](CLAUDE.md)).

## Estado actual

| | |
|---|---|
| **Fase actual** | 1C — Refinamiento visual y funcional · 🧪 **pendiente de validación del propietario en su iPhone** |
| **Último punto de control** | 2026-12-07 · Fase 1C implementada, verificada en el entorno cloud (Chromium emulado) y **subida con autorización** a `claude/cupii-fase-1-dev-n21oq8` (sin PR ni merge). 1B validada (`150c9a5`) y 1 validada (`8d0d2c2`). |
| **Próxima tarea concreta** | Prueba del propietario (batería C1–C18) → generar las fotos del catálogo ([DEMO_CATALOG](docs/DEMO_CATALOG.md)) → si se aprueba, Fase 2 (`F2-MOB-1`). |
| **Bloqueos** | Fotos fotorrealistas sin generar: aquí no hay ninguna herramienta adecuada (ver [ADR 0007](docs/decisions/0007-perfiles-sinteticos-e-imagenes.md)). Mientras tanto se usan retratos ilustrados. |

**Completado (real):**
- Monorepo y CI.
- API FastAPI con health/readiness, OpenAPI y errores RFC 9457; SQLAlchemy + Alembic; PostgreSQL/PostGIS en Docker.
- App Expo (iOS/Android/web) con identidad propia ([DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md)):
  - Bienvenida y tutorial;
  - **Cupido binario**: «¡Flechazo!» / «No encajan» con gesto, botones, teclado y ratón, y deshacer;
  - Para ti con galería, swipe, deshacer y recuperar;
  - perfil individual con galería;
  - Mi perfil (actividad, conexiones, modos, configuración).

**Simulado (datos sintéticos, con la etiqueta «Demo»):**
- catálogo de 24 identidades ficticias y sus parejas;
- evaluaciones (no se envían a ningún servidor);
- propuestas y «apoyo comunitario»;
- «Me interesa»/«Descartar» (solo local).

Las fotos todavía son retratos ilustrados. La actividad como Cupido es real, pero solo de este dispositivo.

**No existe todavía:** autenticación, persistencia de perfiles en servidor, matchmaking, matches, chat, rankings, notificaciones.

## Stack

- **Móvil** (`apps/mobile`): Expo SDK 58 · React Native 0.88 · TypeScript estricto · Expo Router · TanStack Query · Jest + RNTL · ESLint + Prettier · npm.
- **API** (`apps/api`): Python 3.13 · FastAPI · Pydantic v2 · SQLAlchemy 2 async (psycopg 3) · Alembic · pytest · Ruff · mypy estricto · uv.
- **Datos/infra**: PostgreSQL 16 + PostGIS (Docker Compose) · GitHub Actions.

Arquitectura: monolito modular + app móvil con repositorios intercambiables → [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Estructura

```
apps/mobile/    App Expo: src/app (rutas) · features · components · design · lib · data (repos + mock/catalog) · domain · session · config · public (plantilla web) · assets/demo-photos (manifiesto) · scripts
apps/api/       FastAPI: src/cupid_api (core, api/v1, health) · migrations (Alembic) · tests
infra/          postgres/init (crea la BD de pruebas)
docs/           PRODUCT · ARCHITECTURE · DESIGN_SYSTEM · ROADMAP · CHANGELOG · QUALITY · DEMO_CATALOG · decisions/ (ADR)
.github/        workflows/ci.yml
Makefile        comandos reproducibles (`make help`)
```

## Requisitos

Node 22 + npm · Python 3.13 + [uv](https://docs.astral.sh/uv/) · Docker con Compose v2 · `make`.

## Instalación y ejecución

```bash
make setup          # uv sync --frozen + npm ci (versiones exactas de los lockfiles)
make db-up          # PostgreSQL/PostGIS en Docker (127.0.0.1:5432), crea cupid y cupid_test
make api-dev        # migraciones + API con recarga → http://localhost:8000
make mobile-web     # app en el navegador → http://localhost:8081 (no necesita la API)
make mobile-dev     # servidor Expo + QR para Expo Go (iOS/Android)
make up / make down # alternativa: BD + API en contenedores (sin dejar de conservar datos)
```

Variables de entorno: no son necesarias para desarrollo (hay valores por defecto). Para personalizarlas copia `.env.example` → `.env` (raíz, Compose), `apps/api/.env.example` → `apps/api/.env`, `apps/mobile/.env.example` → `apps/mobile/.env`. Los `.env` nunca se suben a Git.

**API:** liveness `GET /api/v1/health` · readiness `GET /api/v1/health/ready` · OpenAPI `/api/v1/openapi.json` · Swagger `/docs` (desactivado en producción).

### Windows con WSL 2 y Docker Desktop

Clona dentro del sistema de archivos de Linux (`~/…`, no `/mnt/c/…`: es mucho más rápido) y activa en Docker Desktop *Settings → Resources → WSL integration* para tu distribución. En WSL instala Node 22 (p. ej. con `nvm`), `uv` (`curl -LsSf https://astral.sh/uv/install.sh | sh`) y `make`. `localhost` de WSL es accesible desde el navegador de Windows.

### Probar en el móvil (iPhone / Android)

1. Instala **Expo Go** (App Store / Google Play). Debe soportar el SDK 58 (la versión actual de la tienda).
2. Ordenador y móvil en la **misma red Wi-Fi**; ejecuta `make mobile-dev` en tu ordenador y escanea el QR (iPhone: cámara; Android: desde Expo Go).
3. Si la red lo impide (Wi-Fi corporativa, aislamiento de clientes o **WSL 2**, cuya red NAT no es visible desde el móvil): `cd apps/mobile && npx expo start --tunnel` (usa el túnel gratuito de Expo; requiere instalar `@expo/ngrok` cuando lo pida).

Limitaciones: Expo Go no sirve para módulos nativos personalizados (más adelante se usarán *development builds* con EAS); en la Fase 1 la app no llama a la API, así que no hace falta exponer el backend al móvil. No se puede probar en dispositivo desde el contenedor cloud: hazlo desde tu ordenador.

## Pruebas

```bash
make check          # todo lo que ejecuta la CI (requiere make db-up)
make check-api      # ruff + mypy + pytest (PostgreSQL real, nunca SQLite)
make check-mobile   # eslint + prettier + tsc + jest
make mobile-export-web
```

Resultados reales, validaciones pendientes y clasificación de `npm audit`: [docs/QUALITY.md](docs/QUALITY.md).

### Probar en tu servidor (Tailscale)

`<IP_TAILSCALE>` es la IP Tailscale del servidor (`tailscale ip -4`).

```bash
cd ~/cupid && git fetch origin claude/cupii-fase-1-dev-n21oq8 && git checkout claude/cupii-fase-1-dev-n21oq8 && git pull --ff-only
cd apps/mobile && npm ci
REACT_NATIVE_PACKAGER_HOSTNAME=<IP_TAILSCALE> npx expo start --clear
```

- **Safari del iPhone:** abre `http://<IP_TAILSCALE>:8081`.
- **Expo Go:** escanea el QR, con Tailscale activo.
- **Volver a empezar:** Perfil → «Reiniciar demo», o una pestaña privada.

### Batería de pruebas manuales (Fase 1C)

| # | Pasos | Resultado esperado |
|---|---|---|
| C1 | Abrir por primera vez → «Ambas cosas» | Tutorial de 2 decisiones (sin dudas ni saltos), enlace «Omitir» |
| C2 | Cupido, vertical | Cabecera compacta (Cupido · Demo · contador), dos fotos grandes con «Nombre, edad», chips propios y «Chispas en común» sin repetir; botones visibles **sin hacer scroll** |
| C3 | Comprobar textos | No aparecen «¿Por qué?», «Tengo dudas», «Saltar», «Pareja N» ni apellidos |
| C4 | Arrastrar a la derecha | Celebración breve (flecha + destello, «No es un match»); la siguiente pareja aparece al instante; «1 evaluada · 1 flechazo» |
| C5 | Arrastrar a la izquierda / botón ✕ | «No encajan»; cuenta como evaluada, no como flechazo |
| C6 | Arrastrar poco y soltar | La tarjeta vuelve; no cuenta |
| C7 | Pulsar ¡Flechazo! muy rápido 3-4 veces o arrastrar y pulsar a la vez | Una sola evaluación |
| C8 | Deshacer (botón pequeño a la izquierda) | Vuelven la pareja y el contador |
| C9 | Tocar una foto → hacer scroll → cerrar | Perfil con galería e indicadores; el botón cerrar no tapa el texto; **sin distancia**; al cerrar sigue la misma pareja |
| C10 | Evaluar 2 parejas, recargar la página | El contador se mantiene y no reaparecen las parejas evaluadas |
| C11 | Ir a Perfil | Las cifras de «Mi actividad como Cupido» coinciden con Cupido; no hay dudas ni saltadas |
| C12 | Para ti | Foto grande, «N Cupidos creen que encajáis» arriba, nombre abajo y motivos visibles sin scroll; ordenadas de más a menos apoyo |
| C13 | Tocar los lados de la foto | Cambia la foto y su indicador; no decide |
| C14 | Arrastrar a la derecha / izquierda | Me interesa / Descartar; aviso «Javier pasa a Revisadas» con «Deshacer» |
| C15 | Deshacer y luego Revisadas → «Recuperar» | Vuelve a Nuevas; «Te interesa · Esperando su respuesta» nunca dice match |
| C16 | «Ver perfil completo» desde Para ti | Muestra «A unos N km de ti» |
| C17 | Perfil → desactivar «Busco pareja» | Desaparece Para ti y «Mis conexiones» muestra cómo activarlo; Cupido sigue |
| C18 | Ajustes del iPhone → texto grande / reducir movimiento | Textos legibles (se permite scroll en la tarjeta, botones visibles); celebración solo con fundido |

La batería de la Fase 1 (M12–M13, API) sigue siendo válida: `curl localhost:8000/api/v1/health/ready` y `/docs`.

## Riesgos y pendientes

- Imagen Docker original no construible en el entorno cloud (proxy TLS); se valida en CI y en Docker Desktop.
- `npm audit`: 22 avisos moderados en herramientas de desarrollo (no van en la app); no se fuerzan cambios que rompan Expo.
- **Fase 1C:**
  - **Fotos:** el catálogo, el manifiesto y los prompts están listos, pero las fotos no se han generado. Cómo hacerlo sin coste: [DEMO_CATALOG](docs/DEMO_CATALOG.md).
  - **Pruebas:** solo se ha probado en Chromium emulado. Falta Safari/WebKit real, gesto táctil frente a scroll, háptica, VoiceOver/TalkBack y texto grande. Detalle en [QUALITY](docs/QUALITY.md).
  - **Bundle:** los datos de demo se excluyen en tiempo de ejecución, pero aún no en tiempo de compilación. Es una tarea previa a la beta (ADR 0007).
- Aspectos que requieren asesoramiento jurídico: ver [docs/PRODUCT.md §6](docs/PRODUCT.md).

## Documentación

[PRODUCT](docs/PRODUCT.md) (qué y reglas) · [DEMO_CATALOG](docs/DEMO_CATALOG.md) (perfiles ficticios y fotos) · [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) (identidad y componentes) · [QUALITY](docs/QUALITY.md) (pruebas y avisos) · [ARCHITECTURE](docs/ARCHITECTURE.md) (cómo) · [ROADMAP](docs/ROADMAP.md) (fases y criterios) · [CHANGELOG](docs/CHANGELOG.md) · [ADR](docs/decisions/README.md) · [API](apps/api/README.md) · [Móvil](apps/mobile/README.md)
