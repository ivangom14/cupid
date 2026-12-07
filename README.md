# cupii

> **El amor es cosa de todos.** App de citas en la que la comunidad («Cupidos») propone y evalúa posibles parejas; las personas candidatas deciden siempre.
> Repositorio técnico: `cupid`. Este README es el **punto de entrada para recuperar el contexto** (ver también [CLAUDE.md](CLAUDE.md)).

## Estado actual

| | |
|---|---|
| **Fase actual** | 1B — Rediseño UX/UI e interacciones locales · 🧪 **pendiente de validación del propietario en su móvil** |
| **Último punto de control** | 2026-12-07 · Fase 1B implementada, verificada en el entorno cloud (Chromium emulado) y subida con autorización a `claude/cupii-fase-1-dev-n21oq8` (sin PR ni merge). Fase 1 validada (`8d0d2c2`). |
| **Próxima tarea concreta** | Prueba del propietario en Safari de iPhone y Expo Go (B1–B16) → si se aprueba, Fase 2 (`F2-MOB-1`). |
| **Bloqueos** | Ninguno. Resultados y limitaciones: [docs/QUALITY.md](docs/QUALITY.md). |

**Completado (real):**
- Monorepo y CI.
- API FastAPI con health/readiness, OpenAPI y errores RFC 9457; SQLAlchemy + Alembic; PostgreSQL/PostGIS en Docker.
- App Expo (iOS/Android/web) con identidad propia ([DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md)):
  - Bienvenida y tutorial;
  - **swipe de parejas** con gesto, botones, teclado y ratón, «¡Flechazo!» y deshacer;
  - Para ti; Perfil con modos independientes; barra inferior por rol.

**Simulado (datos sintéticos, con la etiqueta «Demo»):**
- perfiles ilustrados y parejas;
- evaluaciones (no se envían a ningún servidor);
- propuestas y «apoyo comunitario»;
- «Me interesa»/«Descartar» (solo local);
- cifras «Ejemplo» del perfil.

La actividad de «Mi impacto» es real, pero solo de este dispositivo.

**No existe todavía:** autenticación, persistencia de perfiles en servidor, matchmaking, matches, chat, rankings, notificaciones.

## Stack

- **Móvil** (`apps/mobile`): Expo SDK 58 · React Native 0.88 · TypeScript estricto · Expo Router · TanStack Query · Jest + RNTL · ESLint + Prettier · npm.
- **API** (`apps/api`): Python 3.13 · FastAPI · Pydantic v2 · SQLAlchemy 2 async (psycopg 3) · Alembic · pytest · Ruff · mypy estricto · uv.
- **Datos/infra**: PostgreSQL 16 + PostGIS (Docker Compose) · GitHub Actions.

Arquitectura: monolito modular + app móvil con repositorios intercambiables → [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Estructura

```
apps/mobile/    App Expo: src/app (rutas) · features · components · design · lib · data (repos + mock) · domain · session · config · public (plantilla web)
apps/api/       FastAPI: src/cupid_api (core, api/v1, health) · migrations (Alembic) · tests
infra/          postgres/init (crea la BD de pruebas)
docs/           PRODUCT · ARCHITECTURE · DESIGN_SYSTEM · ROADMAP · CHANGELOG · QUALITY · decisions/ (ADR)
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

### Probar la Fase 1B en tu servidor (Tailscale)

Cuando la rama esté subida:

`<IP_TAILSCALE>` es la IP Tailscale del servidor (`tailscale ip -4`).

```bash
cd ~/cupid && git pull
cd apps/mobile && npm ci          # hay dependencias nuevas (gestos, animación, SVG, fuentes)
REACT_NATIVE_PACKAGER_HOSTNAME=<IP_TAILSCALE> npx expo start
```

- **Safari del iPhone:** abre `http://<IP_TAILSCALE>:8081`.
- **Expo Go:** escanea el QR, con Tailscale activo.
- **Volver a empezar:** Perfil → «Reiniciar demo», o borra los datos del sitio.

### Batería de pruebas manuales (Fase 1B)

| # | Pasos | Resultado esperado |
|---|---|---|
| B1 | Abrir por primera vez | Logo, «El amor es cosa de todos», ilustración, 3 tarjetas de modo y aviso 18+ |
| B2 | «Ser Cupido» | Tutorial de swipe (con «Saltar»); después, la pestaña Cupido. Barra: Cupido · Perfil |
| B3 | Arrastrar la pareja un poco y soltar | Vuelve a su sitio; no cuenta |
| B4 | Arrastrar a la derecha | Sello «¡Flechazo!» y salida; animación «¡Flechazo!» (no es match); «1 evaluada · 1 flechazo»; ya se ve la siguiente pareja |
| B5 | Arrastrar a la izquierda, después «?» y luego «Saltar» | No encajan y dudas cuentan; saltar no cuenta como evaluación |
| B6 | «Deshacer» varias veces | Vuelven la pareja, el contador y los motivos marcados |
| B7 | Pulsar ¡Flechazo! muy rápido varias veces | Solo una evaluación por pareja |
| B8 | Marcar motivos, pasar de pareja | Los motivos empiezan vacíos en la nueva pareja |
| B9 | Tocar un retrato | Hoja con bio, intereses, estilo de vida, «Qué busca», plan ideal y preguntas; se cierra |
| B10 | Hacer scroll vertical sobre la tarjeta | La página no se mueve de lado ni evalúa por error |
| B11 | Perfil → activar «Busco pareja» | Aparece «Para ti»; nunca hay pestañas vacías |
| B12 | Para ti → ⓘ, flechas, «Me interesa» | Explicación (no es probabilidad); «Esperando su respuesta»; aparece en Revisadas; sin match |
| B13 | Para ti → «Descartar» todas | «Estás al día» con «Ver revisadas» |
| B14 | Perfil → «Mi impacto»; recargar la página | Actividad real frente a «Ejemplo»; los modos y la actividad se conservan |
| B15 | Safari de iPhone, vertical | Barra inferior completa (sin recortes), sin scroll horizontal |
| B16 | Ajustes → texto grande / reducir movimiento | Textos legibles; sin rotación en el swipe |

La batería de la Fase 1 (M12–M13, API) sigue siendo válida: `curl localhost:8000/api/v1/health/ready` y `/docs`.

## Riesgos y pendientes

- Imagen Docker original no construible en el entorno cloud (proxy TLS); se valida en CI y en Docker Desktop.
- `npm audit`: 22 avisos moderados en herramientas de desarrollo (no van en la app); no se fuerzan cambios que rompan Expo.
- **Fase 1B:**
  - Solo se ha probado en Chromium emulado (8 resoluciones). Falta probar en Safari/iOS y Android reales: gesto táctil, háptica, lectores de pantalla y texto grande.
  - Los retratos son ilustraciones; las fotos sintéticas con licencia quedan pendientes. Más detalle en [QUALITY](docs/QUALITY.md).
- Aspectos que requieren asesoramiento jurídico: ver [docs/PRODUCT.md §6](docs/PRODUCT.md).

## Documentación

[PRODUCT](docs/PRODUCT.md) (qué y reglas) · [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) (identidad y componentes) · [QUALITY](docs/QUALITY.md) (pruebas y avisos) · [ARCHITECTURE](docs/ARCHITECTURE.md) (cómo) · [ROADMAP](docs/ROADMAP.md) (fases y criterios) · [CHANGELOG](docs/CHANGELOG.md) · [ADR](docs/decisions/README.md) · [API](apps/api/README.md) · [Móvil](apps/mobile/README.md)
