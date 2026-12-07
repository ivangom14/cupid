# cupii

> **El amor es cosa de todos.** App de citas en la que la comunidad («Cupidos») propone y evalúa posibles parejas; las personas candidatas deciden siempre.
> Repositorio técnico: `cupid`. Este README es el **punto de entrada para recuperar el contexto** (ver también [CLAUDE.md](CLAUDE.md)).

## Estado actual

| | |
|---|---|
| **Fase actual** | 1C — cierre (fotos fotorrealistas + pulido) · 🧪 **pendiente de validación del propietario en su iPhone** |
| **Último punto de control** | 2026-12-07 · Cierre de 1C implementado, verificado en el entorno cloud (Chromium emulado: 174 pruebas de app y 26 de API) y **subido con autorización** a `claude/cupii-fase-1-dev-n21oq8` (sin PR ni merge). 1C inicial: `be0f1a0`. 1B validada (`150c9a5`) y 1 validada (`8d0d2c2`). |
| **Próxima tarea concreta** | Prueba del propietario en iPhone (batería C1–C18) → si se aprueba, Fase 2: perfiles, roles y preferencias (`F2-MOB-1`…, ver [ROADMAP](docs/ROADMAP.md)). |
| **Bloqueos** | Ninguno. Pendiente: confirmar la licencia del modelo de IA de las 26 fotos (manifiesto) y fotos para 17 identidades (usan ilustración). |

**Completado (real):**
- Monorepo y CI.
- API FastAPI con health/readiness, OpenAPI y errores RFC 9457; SQLAlchemy + Alembic; PostgreSQL/PostGIS en Docker.
- App Expo (iOS/Android/web) con identidad propia ([DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md)):
  - Bienvenida y tutorial;
  - **Cupido binario**: «¡Flechazo!» / «No encajan» con gesto, dos botones, teclado y ratón; **sin deshacer** (los votos son definitivos); tarjeta a toda altura con fotos protagonistas;
  - Para ti con galería, swipe, deshacer y recuperar;
  - perfil individual con galería;
  - Mi perfil (actividad, conexiones, modos, configuración).

**Simulado (datos sintéticos, con la etiqueta «Demo»):**
- catálogo de 27 identidades ficticias y 17 parejas; **10 con fotos fotorrealistas** (26 fotos sintéticas de IA, locales) y 17 con retrato ilustrado;
- evaluaciones (no se envían a ningún servidor);
- propuestas y «apoyo comunitario»;
- «Me interesa»/«Descartar» (solo local).

Las 7 primeras parejas de Cupido y 5 propuestas de «Para ti» tienen fotos. La actividad como Cupido es real, pero solo de este dispositivo.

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

### Batería de pruebas manuales (Fase 1C, cierre)

| # | Pasos | Resultado esperado |
|---|---|---|
| C1 | Abrir por primera vez → «Ambas cosas» | Tutorial de una pantalla: tarjeta de práctica que se mece, «← Desliza →», **los mismos dos botones** que Cupido, «Omitir»; sin «Deshacer» |
| C2 | Practicar en el tutorial (gesto y botones) → «Empezar» | La práctica no cuenta: Cupido empieza en «0 evaluadas» |
| C3 | Cupido, vertical | Tarjeta hasta casi los botones, **fotos fotorrealistas** protagonistas (Lucía · Hugo), «Nombre, edad» y ciudad legibles, nº de fotos arriba, chispas por tipo; **sin scroll** y sin hueco vacío |
| C4 | Comprobar la barra | Solo ✕ «No encajan» y «¡Flechazo!» (más grande, coral, nuevo símbolo); no existe «Deshacer»; no aparecen «¿Por qué?», dudas, saltar ni apellidos |
| C5 | Arrastrar a la derecha / pulsar ¡Flechazo! | El corazón crece, una flecha une las fotos, destello y sale la tarjeta (< 1 s); la siguiente pareja ya responde; nunca dice «match» |
| C6 | Arrastrar a la izquierda / ✕ | «No encajan»; cuenta como evaluada, no como flechazo |
| C7 | Arrastrar poco y soltar; deslizar en vertical | La tarjeta vuelve; no cuenta |
| C8 | Pulsar ¡Flechazo! 3-4 veces muy rápido | Una sola evaluación |
| C9 | Tocar una foto → pasar fotos tocando los laterales → cerrar | Perfil con 2 o 3 fotos e indicadores exactos, caras visibles, sin deformar; sin distancia; al cerrar, misma pareja y mismo contador |
| C10 | Evaluar 2 parejas y recargar | El contador se mantiene y no reaparecen |
| C11 | Ir a Perfil | Cifras iguales a Cupido; «Flechazos enviados» con el nuevo símbolo |
| C12 | Para ti | Javier (2 fotos) primero; «N Cupidos creen que encajáis»; nombre legible sobre la foto; botones visibles |
| C13 | Tocar los lados de la foto | Cambia la foto (fundido suave); no decide |
| C14 | Arrastrar a la derecha / izquierda | Me interesa / Descartar con aviso y **«Deshacer»** (se mantiene en Para ti) |
| C15 | Deshacer y Revisadas → «Recuperar» | Vuelve a Nuevas; miniatura con la cara centrada; nunca dice match |
| C16 | «Ver perfil completo» desde Para ti | Muestra «A unos N km de ti» |
| C17 | Girar a horizontal o ampliar/encoger la barra de Safari | La tarjeta se reajusta sin solaparse con los botones |
| C18 | Ajustes → texto grande / reducir movimiento | Textos legibles (scroll permitido, botones visibles); Flechazo solo con fundido del corazón |

La batería de la Fase 1 (M12–M13, API) sigue siendo válida: `curl localhost:8000/api/v1/health/ready` y `/docs`.

## Riesgos y pendientes

- Imagen Docker original no construible en el entorno cloud (proxy TLS); se valida en CI y en Docker Desktop.
- `npm audit`: 22 avisos moderados en herramientas de desarrollo (no van en la app); no se fuerzan cambios que rompan Expo.
- **Fase 1C:**
  - **Fotos:** 10 de 27 identidades tienen fotos; licencia del modelo de IA pendiente de confirmar. Las imágenes suman ~4,9 MB en la exportación web (se cargan solo al mostrarse). Ver [DEMO_CATALOG](docs/DEMO_CATALOG.md).
  - **Pruebas:** solo se ha probado en Chromium emulado (WebKit no está disponible en el entorno cloud). Falta Safari/WebKit real, gesto táctil frente a scroll, háptica, VoiceOver/TalkBack y texto grande. Detalle en [QUALITY](docs/QUALITY.md).
  - **Antes de la beta:**
    - excluir los datos y fotos de demo en tiempo de compilación (hoy solo en ejecución; ADR 0007);
    - confirmar la licencia del modelo de IA de las fotos;
    - pruebas en dispositivos reales (WebKit, VoiceOver/TalkBack);
    - revisar `npm audit` al actualizar el SDK.
- Aspectos que requieren asesoramiento jurídico: ver [docs/PRODUCT.md §6](docs/PRODUCT.md).

## Documentación

[PRODUCT](docs/PRODUCT.md) (qué y reglas) · [DEMO_CATALOG](docs/DEMO_CATALOG.md) (perfiles ficticios y fotos) · [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) (identidad y componentes) · [QUALITY](docs/QUALITY.md) (pruebas y avisos) · [ARCHITECTURE](docs/ARCHITECTURE.md) (cómo) · [ROADMAP](docs/ROADMAP.md) (fases y criterios) · [CHANGELOG](docs/CHANGELOG.md) · [ADR](docs/decisions/README.md) · [API](apps/api/README.md) · [Móvil](apps/mobile/README.md)
