# cupii

> **El amor es cosa de todos.** App de citas en la que la comunidad («Cupidos») propone y evalúa posibles parejas; las personas candidatas deciden siempre.
> Repositorio técnico: `cupid`. Este README es el **punto de entrada para recuperar el contexto**. Reglas de trabajo: [CLAUDE.md](CLAUDE.md). Histórico por fases: [docs/phases/](docs/phases/INDEX.md).

## Estado actual

| | |
|---|---|
| **Fase actual** | **2E — Refinamiento de la experiencia y cierre de la Fase 2** · ✅ implementada · 🧪 probada automáticamente y en Chromium emulado · 👤 **pendiente de validación del propietario** (Safari del iPhone y Expo Go) · commit en `claude/cupii-fase-1-dev-n21oq8` (base `eac792f`) autorizado para pruebas, **sin merge** |
| **Último punto de control** | 2026-12-08 · Fase 2E commiteada y subida sobre `eac792f` para que el propietario la pruebe. Pruebas reales: app **601/601** (46 suites), API **243/243**, `make check` salida 0, contratos al día (132 casos de validación compartidos), expo-doctor 20/20, exportación web OK, Playwright Chromium emulado (UA de iPhone, toque) **85/85** en 320×568, 375×667, 390×844 y 430×932. **WebKit/Safari real no probado.** Detalle: [phases/02E](docs/phases/02E-ux-refinement.md). |
| **Próxima tarea concreta** | 1) El propietario ejecuta la **batería manual Fase 2E** (abajo) en Safari del iPhone y en Expo Go, y valida o reporta fallos. 2) Solo tras su aprobación expresa: autorizar el commit y, después, la Fase 3 — autenticación y seguridad de usuarios ([ROADMAP](docs/ROADMAP.md)). **No empezar la Fase 3 antes.** Se puede hacer `/clear`: todo el contexto está en este README y en la fase 2E. |
| **Bloqueos** | Ninguno. Pendiente heredado: licencia del modelo de IA de las 26 fotos de demo. |

**Completado (real):**
- Monorepo y CI (API, contratos, app, Docker).
- API FastAPI: health/readiness, OpenAPI, errores RFC 9457, SQLAlchemy + Alembic, PostgreSQL/PostGIS en Docker; **módulo `profiles`** con catálogo (`GET /api/v1/catalog/profile`) y sandbox `/api/v1/me/*` **desactivado por defecto** (doble activación explícita, solo desarrollo/pruebas).
- **Contratos** generados desde Python (OpenAPI + catálogo → tipos TS), con casos de validación compartidos cliente/servidor.
- App Expo (iOS/Android/web) con identidad propia ([DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md)):
  - Bienvenida → **asistente de perfil** (6 pasos: Lo básico, Fotografías, Sobre ti, Preferencias, Preguntas personales, Vista previa; solo Cupido = 1 paso) con borrador → tutorial;
  - **Cupido binario** («¡Flechazo!» / «No encajan»), sin deshacer;
  - **Para ti** con galería, swipe, deshacer y recuperar;
  - **Perfil**: mi perfil, completitud, «Ver como me ven», edición por secciones, fotos, preferencias privadas (géneros, edad y distancia como límites estrictos; sin intenciones sentimentales), roles independientes, actividad y configuración.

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

`<IP_TAILSCALE>` es la IP Tailscale del servidor (`tailscale ip -4`). La Fase 2E está subida a la rama `claude/cupii-fase-1-dev-n21oq8`: haz `git fetch`/`checkout`/`pull` de esa rama y después:

```bash
cd ~/cupid && git fetch origin claude/cupii-fase-1-dev-n21oq8 && git checkout claude/cupii-fase-1-dev-n21oq8 && git pull --ff-only
cd apps/mobile && npm ci   # ejecuta también patch-package (postinstall) y aplica el parche de react-native-web
REACT_NATIVE_PACKAGER_HOSTNAME=<IP_TAILSCALE> npx expo start --clear
```

- **Safari del iPhone:** `http://<IP_TAILSCALE>:8081` (con Tailscale activo en el iPhone).
- **Expo Go:** escanea el QR (Expo Go permite probar el selector de fotos real del iPhone).
- **Volver a empezar:** Perfil → «Reiniciar demo» (borra también tu perfil de prueba y el borrador), o una pestaña privada. Los datos viven en las claves v2 (`cupii.demo.*.v2`); los datos v1 se migran solos.
- **API opcional (sandbox de contratos):** `make db-up && make api-sandbox`, luego `http://localhost:8000/docs`; las rutas `/api/v1/me/*` exigen la cabecera `X-Dev-User-Id: <uuid>` (no es autenticación). Con `make api-dev` esas rutas no existen (404). Para verla desde otro equipo: `cd apps/api && APP_ENV=development DEV_SANDBOX_ENABLED=true uv run uvicorn cupid_api.main:app --host <IP_TAILSCALE> --port 8000` (solo en tu red Tailscale, nunca en una IP pública).

### Batería manual Fase 2E (Safari iPhone y Expo Go)

Conviene empezar con «Reiniciar demo». S = Safari del iPhone, E = Expo Go (si no se indica, vale en ambos). `npm ci` ya aplicó el parche de react-native-web (`postinstall`).

| # | Pasos | Resultado esperado |
|---|---|---|
| M1 | S: tocar cualquier campo de texto | La página **no se amplía** al enfocar; al cerrar el teclado el pie (Atrás/Siguiente) vuelve a verse entero |
| M2 | S: doble toque rápido en un botón o fondo | No hay zoom |
| M3 | S: pellizco con dos dedos sobre una pantalla de texto | El zoom de accesibilidad **sigue funcionando** |
| M4 | S: recorrer todas las pantallas arrastrando de lado | Nunca hay desplazamiento horizontal |
| M5 | Abrir y cerrar el teclado en cada paso del asistente | El pie con la acción principal siempre visible |
| M6 | S: en Cupido, dos dedos a la vez y toques rápidos sobre la tarjeta y los botones | **No aparece «Cannot find single active touch»**; un solo voto por pareja |
| M7 | Cupido: empezar a arrastrar la tarjeta y cancelar (volver al centro o interrumpir el gesto) | No se emite ningún voto; la tarjeta vuelve al centro |
| M8 | Fecha de nacimiento: elegir 31 y luego febrero | Aviso visible; **nunca** cambia el día por su cuenta; no se puede continuar |
| M9 | Fecha: 29 de febrero en año bisiesto (p. ej. 2000) y en uno no bisiesto | Bisiesto: válido. No bisiesto: no existe |
| M10 | Fecha de alguien de 17 años | Error «Debes tener al menos 18 años…»; «Siguiente» desactivado (se ve atenuado) y una línea «Para continuar: …» dice qué falta. Con 30 años: «30 años (edad declarada)» |
| M11 | Recorrer el asistente; cerrar la pestaña a mitad y volver | 6 pasos: Lo básico, Fotografías, Sobre ti, Preferencias, Preguntas personales, Vista previa. Se recupera lo escrito y el paso |
| M12 | Revisar asistente, edición, perfil, vista previa, Cupido y «Para ti» | **No aparece ninguna intención** («Qué buscas», «Buscáis lo mismo», «Intención imprescindible») |
| M13 | Preferencias → «¿A quién te gustaría conocer?» | Casillas por género; «Cualquier género» es exclusiva (al elegirla se vacía la lista; al elegir un género se desmarca). Sin ninguna opción, «Siguiente» queda desactivado |
| M14 | Preferencias → edad | Deslizador de dos pulgares 18–99 con etiqueta «25 - 38 años»; no admite rango invertido; −/+ funcionan |
| M15 | Preferencias → distancia | Deslizador 5–300 km de 5 en 5 con etiqueta «50 km». No hay interruptores «imprescindible» |
| M16 | Fotografías → «+ Añadir» | S: se abre **directamente** el selector nativo de Safari (Fototeca / Hacer foto / Archivo). E: hoja compacta con Fototeca y Hacer foto |
| M17 | Elegir una foto → editor de encuadre | Marco vertical 4:5; arrastrar y pellizcar mueven **solo la foto** (no la página); ampliar/reducir, Restablecer y Cancelar funcionan |
| M18 | Guardar en el editor | La foto aparece ya encuadrada en la rejilla, en el perfil, en Cupido y en «Para ti» (mismo encuadre) |
| M19 | Botón «⋯» de una foto | Ver fotografía, Ajustar encuadre, Establecer como principal (solo si no lo es), Mover antes/después, Sustituir, Eliminar (con confirmación). Máximo 6 fotos |
| M20 | Tocar botones, chips y filas; en un teclado externo, Tab | Al tocar **no hay contorno violeta**; con Tab sí se ve el foco |
| M21 | S: recargar la página con una foto del dispositivo | La foto pasa a retrato ilustrado y la consola registra un `blob:` perdido (limitación conocida; se resuelve en la Fase 4) |

Si algo falla, anota número, dispositivo (modelo de iPhone, iOS) y navegador. Detalle de la fase, incluido qué se probó y qué no: [phases/02E](docs/phases/02E-ux-refinement.md).

Regresión completa de Cupido y Para ti: batería C1–C18 en [phases/01C](docs/phases/01C-realistic-demo.md). La batería P1–P20 de la Fase 2 queda sustituida por esta (histórico en [phases/02](docs/phases/02-profiles-and-preferences.md)).

## Riesgos y pendientes

- **Solo emulación:** Safari/WebKit real (WebKit no está instalado en el contenedor), Expo Go, selector y cámara nativos, pellizco real, VoiceOver y texto grande no se han probado en dispositivo (M1–M21). Los arreglos de Safari de la 2E no se dan por resueltos hasta esa batería.
- **Parche de dependencia:** `react-native-web` 0.21.4 está parcheado con `patch-package` (`apps/mobile/patches/`, `postinstall`) por el error de toques de Safari; se retira al actualizar RNW si lo corrige ([ADR 0012](docs/decisions/0012-recorte-como-metadatos-y-parche-de-react-native-web.md)).
- **Fotos del dispositivo en web:** no sobreviven a recargar la página (`blob:`); la app lo avisa en el gestor de fotos y muestra el retrato ilustrado. En nativo dependen de la caché del sistema. Decisión: limitación documentada hasta la subida real de la Fase 4 (sin almacenamiento provisional; ver [phases/02](docs/phases/02-profiles-and-preferences.md#revisión-técnica-final) y [phases/02E §6](docs/phases/02E-ux-refinement.md)). Las fotos guardan el original más metadatos de encuadre.
- **Sandbox `/api/v1/me/*`:** desactivado por defecto; solo se monta con `APP_ENV` explícito `development`/`test` **y** `DEV_SANDBOX_ENABLED=true`; imposible en staging/producción ([ADR 0010](docs/decisions/0010-sandbox-con-doble-activacion-explicita.md)). En memoria; `X-Dev-User-Id` no es autenticación.
- **Antes de usuarios reales:** autenticación y verificación de edad (Fase 3), consentimiento para género/preferencias, revisión jurídica ([PRODUCT §6](docs/PRODUCT.md)), exclusión en compilación de los datos de demo (ADR 0007), licencia de las fotos de IA.
- Imagen Docker original no construible en el entorno cloud (proxy TLS); se valida en CI. `npm audit`: 22 avisos moderados en herramientas de desarrollo.

## Documentación

[PRODUCT](docs/PRODUCT.md) (qué) · [ARCHITECTURE](docs/ARCHITECTURE.md) (cómo; §7 privacidad, §8 esquema futuro) · [PROJECT_TREE](docs/PROJECT_TREE.md) (dónde) · [ROADMAP](docs/ROADMAP.md) (cuándo) · [phases/](docs/phases/INDEX.md) (histórico) · [ADR](docs/decisions/README.md) (por qué) · [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) · [QUALITY](docs/QUALITY.md) · [CHANGELOG](docs/CHANGELOG.md) · [DEMO_CATALOG](docs/DEMO_CATALOG.md) · [API](apps/api/README.md) · [Móvil](apps/mobile/README.md)
