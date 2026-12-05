# cupii

> **El amor es cosa de todos.** App de citas en la que la comunidad («Cupidos») propone y evalúa posibles parejas; las personas candidatas deciden siempre.
> Repositorio técnico: `cupid`. Este README es el **punto de entrada para recuperar el contexto** (ver también [CLAUDE.md](CLAUDE.md)).

## Estado actual

| | |
|---|---|
| **Fase actual** | 1 — Fundamentos técnicos y primera interfaz · 🧪 **pendiente de validación del propietario** |
| **Último punto de control** | 2026-12-05 · Fase 1 implementada, verificada y subida a la rama `claude/cupii-fase-1-dev-n21oq8` (sin PR ni merge) |
| **Próxima tarea concreta** | Validación manual de la Fase 1 por el propietario (M1–M13) → si se aprueba, Fase 2 (tarea `F2-MOB-1`) |
| **Bloqueos** | Ninguno. Estado de la CI y validaciones pendientes: [docs/QUALITY.md](docs/QUALITY.md). |

**Completado (real):** monorepo; API FastAPI con health/readiness, OpenAPI, errores RFC 9457, request-id, logs JSON, configuración por entornos; SQLAlchemy + Alembic (migración base); PostgreSQL/PostGIS en Docker; app Expo (iOS/Android/web) con navegación por roles, sistema de diseño y 4 pantallas; pruebas y CI.

**Simulado (datos sintéticos, etiquetados en la UI):** perfiles y parejas, evaluaciones (no se envían a ningún servidor), recomendaciones y «apoyo comunitario», aceptar/descartar (solo local), estadísticas del perfil. **No existe todavía:** autenticación, persistencia de perfiles, matchmaking, matches, chat, rankings, notificaciones.

**Cambios pendientes / riesgos:** ver [Riesgos](#riesgos-y-pendientes).

## Stack

- **Móvil** (`apps/mobile`): Expo SDK 58 · React Native 0.88 · TypeScript estricto · Expo Router · TanStack Query · Jest + RNTL · ESLint + Prettier · npm.
- **API** (`apps/api`): Python 3.13 · FastAPI · Pydantic v2 · SQLAlchemy 2 async (psycopg 3) · Alembic · pytest · Ruff · mypy estricto · uv.
- **Datos/infra**: PostgreSQL 16 + PostGIS (Docker Compose) · GitHub Actions.

Arquitectura: monolito modular + app móvil con repositorios intercambiables → [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Estructura

```
apps/mobile/    App Expo: src/app (rutas) · features · components · design · data (repos + mock) · domain · session · config
apps/api/       FastAPI: src/cupid_api (core, api/v1, health) · migrations (Alembic) · tests
infra/          postgres/init (crea la BD de pruebas)
docs/           PRODUCT · ARCHITECTURE · ROADMAP · CHANGELOG · decisions/ (ADR)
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

### Batería de pruebas manuales (Fase 1)

| # | Pasos | Resultado esperado |
|---|---|---|
| M1 | Abrir la app por primera vez | Bienvenida con «cupii», eslogan, 3 opciones y aviso 18+ |
| M2 | Elegir «Quiero ser Cupido» | Pestañas: Cupido y Perfil (sin Recomendaciones) |
| M3 | En Cupido, marcar motivos y pulsar «Creo que encajan» | Mensaje de agradecimiento, contador +1, nueva pareja con animación |
| M4 | Pulsar «Saltar» | Nueva pareja; el contador no cambia |
| M5 | Evaluar/saltar todas las parejas | Estado vacío con «Reiniciar demo» |
| M6 | Perfil → «Buscar pareja» | Pestañas: Recomendaciones y Perfil |
| M7 | Recomendaciones → «Me interesa» | «Aceptada — esperando respuesta de la otra persona (simulado)»; nunca aparece un match ni un chat |
| M8 | Recomendaciones → «Descartar» | La propuesta desaparece de la lista |
| M9 | Comprobar etiquetas | «Datos de demostración», «Perfil ficticio», «Simulado» y aviso de que el apoyo no es una predicción |
| M10 | Perfil → «Ambas», recargar la app | Se conservan los 3 roles y las 3 pestañas |
| M11 | Perfil → «Reiniciar demo» | Vuelve a la Bienvenida |
| M12 | `curl localhost:8000/api/v1/health/ready` con y sin `make db-down` | 200 `{"status":"ok",…}` / 503 `unavailable` |
| M13 | Abrir http://localhost:8000/docs | Swagger de «cupii API» con los endpoints de health |

## Riesgos y pendientes

- Imagen Docker original no construible en el entorno cloud (proxy TLS); se valida en CI y en Docker Desktop.
- `npm audit`: 22 avisos moderados en herramientas de desarrollo (no van en la app); no se fuerzan cambios que rompan Expo.
- Aspectos que requieren asesoramiento jurídico: ver [docs/PRODUCT.md §6](docs/PRODUCT.md).

## Documentación

[PRODUCT](docs/PRODUCT.md) (qué y reglas) · [QUALITY](docs/QUALITY.md) (pruebas y avisos) · [ARCHITECTURE](docs/ARCHITECTURE.md) (cómo) · [ROADMAP](docs/ROADMAP.md) (fases y criterios) · [CHANGELOG](docs/CHANGELOG.md) · [ADR](docs/decisions/README.md) · [API](apps/api/README.md) · [Móvil](apps/mobile/README.md)
