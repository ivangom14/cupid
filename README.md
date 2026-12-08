# cupii

> **El amor es cosa de todos.** App de citas en la que la comunidad («Cupidos») propone y evalúa posibles parejas; las personas candidatas deciden siempre.
> Repositorio técnico: `cupid`. Este README es el **punto de entrada para recuperar el contexto**. Reglas de trabajo: [CLAUDE.md](CLAUDE.md). Histórico por fases: [docs/phases/](docs/phases/INDEX.md).

## Estado actual

| | |
|---|---|
| **Fase actual** | **2 — Perfiles, roles y preferencias** · ✅ implementada · 🧪 probada automáticamente · ☁️ subida a `claude/cupii-fase-1-dev-n21oq8` · 👤 **pendiente de validación del propietario en su iPhone** |
| **Último punto de control** | 2026-12-08 · Fase 2 + revisión técnica final (D-3 corregido, aviso de fotos en web, revisión del generador de contratos) en el commit `6dc5f31` de `claude/cupii-fase-1-dev-n21oq8` (CI ✅) (anterior: `83200a5`, Fase 1C). Pruebas: app **397/397**, API **189/189**, contratos al día, expo-doctor 20/20, Playwright 69/69 en 4 tamaños (Chromium emulado). Detalle: [phases/02](docs/phases/02-profiles-and-preferences.md). |
| **Próxima tarea concreta** | 1) El propietario prueba en el iPhone la batería **P1–P20** (abajo) y valida la Fase 2. 2) Solo tras su aprobación expresa: Fase 3 — autenticación y seguridad de usuarios ([ROADMAP](docs/ROADMAP.md)). **No empezar la Fase 3 antes.** |
| **Bloqueos** | Ninguno. Pendiente heredado: licencia del modelo de IA de las 26 fotos de demo. |

**Completado (real):**
- Monorepo y CI (API, contratos, app, Docker).
- API FastAPI: health/readiness, OpenAPI, errores RFC 9457, SQLAlchemy + Alembic, PostgreSQL/PostGIS en Docker; **módulo `profiles`** con catálogo (`GET /api/v1/catalog/profile`) y sandbox `/api/v1/me/*` **desactivado por defecto** (doble activación explícita, solo desarrollo/pruebas).
- **Contratos** generados desde Python (OpenAPI + catálogo → tipos TS), con casos de validación compartidos cliente/servidor.
- App Expo (iOS/Android/web) con identidad propia ([DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md)):
  - Bienvenida → **asistente de perfil** (7 pasos; solo Cupido = 1 paso) con borrador → tutorial;
  - **Cupido binario** («¡Flechazo!» / «No encajan»), sin deshacer;
  - **Para ti** con galería, swipe, deshacer y recuperar;
  - **Perfil**: mi perfil, completitud, «Ver como me ven», edición por secciones, fotos, preferencias privadas, roles independientes, actividad y configuración.

**Simulado / local (etiquetado «Demo» o «Perfil de prueba»):**
- catálogo de 27 identidades ficticias (10 con fotos sintéticas), 17 parejas y 8 propuestas;
- tu perfil de prueba, borrador y roles: solo en este dispositivo (AsyncStorage);
- evaluaciones, «Me interesa» y apoyo comunitario: no se envían a ningún servidor.

**No existe todavía:** autenticación, cuentas, persistencia en servidor, subida de fotos, matchmaking, matches, chat, rankings, notificaciones.

## Stack

- **Móvil** (`apps/mobile`): Expo SDK 58 · React Native 0.88 · TypeScript estricto · Expo Router · TanStack Query · Jest + RNTL · ESLint + Prettier · npm.
- **API** (`apps/api`): Python 3.13 · FastAPI · Pydantic v2 · SQLAlchemy 2 async (psycopg 3) · Alembic · pytest · Ruff · mypy estricto · uv.
- **Datos/infra**: PostgreSQL 16 + PostGIS (Docker Compose) · GitHub Actions.

Arquitectura: monolito modular + app móvil con repositorios intercambiables → [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Estructura

Árbol detallado, responsabilidades y fase de cada módulo: **[docs/PROJECT_TREE.md](docs/PROJECT_TREE.md)**.

```
apps/mobile/    App Expo: src/app (rutas) · features · components (+form) · design · domain (+profile) · data · contracts (generados) · session
apps/api/       FastAPI: src/cupid_api (core, api/v1, health, modules/profiles, contracts.py) · migrations · tests
contracts/      OpenAPI + catálogo generados desde Python; casos de validación compartidos
infra/ · .github/ · Makefile (`make help`)
docs/           PRODUCT · ARCHITECTURE · PROJECT_TREE · ROADMAP · DESIGN_SYSTEM · CHANGELOG · QUALITY · DEMO_CATALOG · phases/ · decisions/
```

## Requisitos

Node 22 + npm · Python 3.13 + [uv](https://docs.astral.sh/uv/) · Docker con Compose v2 · `make`.

## Instalación y ejecución

```bash
make setup          # uv sync --frozen + npm ci (versiones exactas de los lockfiles)
make contracts      # regenera contratos y tipos TS (solo si cambias la API)
make db-up          # PostgreSQL/PostGIS en Docker (127.0.0.1:5432), crea cupid y cupid_test
make api-dev        # migraciones + API con recarga → http://localhost:8000 (sin sandbox /me)
make api-sandbox    # igual, con el sandbox /api/v1/me/* activado (APP_ENV=development DEV_SANDBOX_ENABLED=true)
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

Limitaciones: Expo Go no sirve para módulos nativos personalizados (más adelante se usarán *development builds* con EAS); la app aún no llama a la API (modo demo), así que no hace falta exponer el backend al móvil. No se puede probar en dispositivo desde el contenedor cloud: hazlo desde tu ordenador.

## Pruebas

```bash
make check          # todo lo que ejecuta la CI (requiere make db-up)
make check-api      # ruff + mypy + pytest (PostgreSQL real, nunca SQLite)
make contracts-check
make check-mobile   # eslint + prettier + tsc + jest
make mobile-export-web
```

Estrategia, estado actual y clasificación de `npm audit`: [docs/QUALITY.md](docs/QUALITY.md).

### Probar en tu servidor Ubuntu (Tailscale)

`<IP_TAILSCALE>` es la IP Tailscale del servidor (`tailscale ip -4`). Tras autorizar y subir el commit de la Fase 2:

```bash
cd ~/cupid && git fetch origin claude/cupii-fase-1-dev-n21oq8 && git checkout claude/cupii-fase-1-dev-n21oq8 && git pull --ff-only
cd apps/mobile && npm ci
REACT_NATIVE_PACKAGER_HOSTNAME=<IP_TAILSCALE> npx expo start --clear
```

- **Safari del iPhone:** `http://<IP_TAILSCALE>:8081` (con Tailscale activo en el iPhone).
- **Expo Go:** escanea el QR (Expo Go permite probar el selector de fotos real del iPhone).
- **Volver a empezar:** Perfil → «Reiniciar demo» (borra también tu perfil de prueba y el borrador), o una pestaña privada.
- **API opcional (sandbox de contratos):** `make db-up && make api-sandbox`, luego `http://localhost:8000/docs`; las rutas `/api/v1/me/*` exigen la cabecera `X-Dev-User-Id: <uuid>` (no es autenticación). Con `make api-dev` esas rutas no existen (404). Para verla desde otro equipo: `cd apps/api && APP_ENV=development DEV_SANDBOX_ENABLED=true uv run uvicorn cupid_api.main:app --host <IP_TAILSCALE> --port 8000` (solo en tu red Tailscale, nunca en una IP pública).

### Batería de pruebas manuales (Fase 2) — iPhone

| # | Pasos | Resultado esperado |
|---|---|---|
| P1 | Abrir por primera vez → «Ambas cosas» | Asistente «Tu perfil», «Paso 1 de 7»; botón «Siguiente» visible abajo sin hacer scroll |
| P2 | Fecha de nacimiento de alguien de 17 años → Siguiente | Error «Debes tener al menos 18 años…»; no avanza. Con 30 años muestra «30 años (edad declarada)», nunca «verificada» |
| P3 | Dejar el nombre vacío o con números → Siguiente | Error junto al campo |
| P4 | Completar el paso 1 (ciudad, género) → Siguiente | Paso 2 «Tus fotos»; el género indica «Privado» |
| P5 | Añadir 2 «Fotos de prueba (ficticias)» | Rejilla «2 de 6», la primera marcada «Principal», sin deformar |
| P6 | Tocar la 2.ª → «Hacer principal»; «Mover»; «Ver»; «Sustituir»; «Eliminar» (cancelar y confirmar) | Cada acción hace exactamente eso; el visor cierra con «Cerrar foto» |
| P7 | «Desde tu dispositivo» (en Expo Go o Safari) | Abre el selector del iPhone; una foto válida se añade; una muy pequeña o no admitida muestra aviso; nada se sube. En Safari se ve el aviso «En la versión web, las fotos de tu dispositivo se pierden al recargar…» y, tras recargar, esa foto pasa a retrato ilustrado (limitación conocida) |
| P8 | Escribir el nombre, cerrar Safari sin pulsar Siguiente, volver a abrir | El asistente recupera lo escrito y el paso en el que estabas |
| P9 | Sobre ti: elegir 11 intereses; 2 opciones de «Horarios»; 4 rasgos | Máximo 10 intereses con aviso; Madrugar/Trasnochar son excluyentes; máximo 3 rasgos |
| P10 | Qué buscas → Preferencias: edad mínima por encima de la máxima | Error; las preferencias indican «Solo tú ves tus preferencias» |
| P11 | Preguntas: añadir 1–3, editar y quitar una | Máximo 3, sin repetir pregunta, ≤ 140 caracteres |
| P12 | Vista previa → «Ver perfil completo» | Se ve como los demás perfiles; **no** aparecen la fecha exacta, el género ni las preferencias |
| P13 | Atrás varias veces y volver | No se pierde nada de lo introducido |
| P14 | Guardar perfil | Tutorial de Cupido y después las pestañas; nunca se habla de «cuenta» |
| P15 | Pestaña Perfil | Tu foto principal, «Nombre, edad», «Perfil de prueba», completitud (100 % → «Tu perfil está completo»), «Ver como me ven» |
| P16 | Editar «Sobre ti» → cambiar → Cancelar; repetir → Guardar → recargar | Cancelar pide confirmación y descarta; Guardar persiste tras recargar |
| P17 | Reiniciar demo → elegir «Solo Cupido» | Asistente de un solo paso; en Perfil no hay completitud ni preferencias; sin pestaña «Para ti» |
| P18 | En Mis modos activar «Busco pareja» | Aparece «Para ti» y un aviso para completar el perfil (no apareces ante otras personas hasta completarlo) |
| P19 | Cupido: votar con gesto y botones, pulsar ¡Flechazo! muy rápido | Igual que en la 1C: un voto por pareja, sin «Deshacer», nunca «match» |
| P20 | Para ti: Me interesa → Deshacer; texto grande / VoiceOver si es posible | Igual que en la 1C; textos legibles y botones visibles |

Regresión completa de Cupido y Para ti: batería C1–C18 en [phases/01C](docs/phases/01C-realistic-demo.md).

## Riesgos y pendientes

- **Solo emulación:** Safari/WebKit real, Expo Go, selector de fotos de iOS, VoiceOver y texto grande no se han probado en dispositivo (P1–P20).
- **Fotos del dispositivo en web:** no sobreviven a recargar la página (`blob:`); la app lo avisa en el gestor de fotos y muestra el retrato ilustrado. En nativo dependen de la caché del sistema. Decisión: limitación documentada hasta la subida real de la Fase 4 (sin almacenamiento provisional; ver [phases/02](docs/phases/02-profiles-and-preferences.md#revisión-técnica-final)).
- **Sandbox `/api/v1/me/*`:** desactivado por defecto; solo se monta con `APP_ENV` explícito `development`/`test` **y** `DEV_SANDBOX_ENABLED=true`; imposible en staging/producción ([ADR 0010](docs/decisions/0010-sandbox-con-doble-activacion-explicita.md)). En memoria; `X-Dev-User-Id` no es autenticación.
- **Antes de usuarios reales:** autenticación y verificación de edad (Fase 3), consentimiento para género/preferencias, revisión jurídica ([PRODUCT §6](docs/PRODUCT.md)), exclusión en compilación de los datos de demo (ADR 0007), licencia de las fotos de IA.
- Imagen Docker original no construible en el entorno cloud (proxy TLS); se valida en CI. `npm audit`: 22 avisos moderados en herramientas de desarrollo.

## Documentación

[PRODUCT](docs/PRODUCT.md) (qué) · [ARCHITECTURE](docs/ARCHITECTURE.md) (cómo; §7 privacidad, §8 esquema futuro) · [PROJECT_TREE](docs/PROJECT_TREE.md) (dónde) · [ROADMAP](docs/ROADMAP.md) (cuándo) · [phases/](docs/phases/INDEX.md) (histórico) · [ADR](docs/decisions/README.md) (por qué) · [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) · [QUALITY](docs/QUALITY.md) · [CHANGELOG](docs/CHANGELOG.md) · [DEMO_CATALOG](docs/DEMO_CATALOG.md) · [API](apps/api/README.md) · [Móvil](apps/mobile/README.md)
