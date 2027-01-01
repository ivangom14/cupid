# cupii

> **El amor es cosa de todos.** App de citas en la que la comunidad («Cupidos») propone y evalúa posibles parejas; las personas candidatas deciden siempre.
> Repositorio técnico: `cupid`. Este README es el **punto de entrada para recuperar el contexto**. Reglas de trabajo: [CLAUDE.md](CLAUDE.md). Histórico por fases: [docs/phases/](docs/phases/INDEX.md).

## Estado actual

| | |
|---|---|
| **Fase actual** | **15 — Preparación para producción: confianza, edad, privacidad y eliminación de cuentas** · 🛠 🧪 implementada, **pendiente de tu validación y de revisión jurídica**; **no apta para publicar** (bloqueantes en [RELEASE_CHECKLIST](docs/RELEASE_CHECKLIST.md)) · detalle: [phases/15](docs/phases/15-production-readiness.md) · ADR [0034](docs/decisions/0034-mfa-administrativa-totp.md), [0035](docs/decisions/0035-moderacion-mod-2-justificacion-y-escaner.md), [0036](docs/decisions/0036-privacidad-exportacion-contactos-y-eliminacion-web.md) · privacidad: [docs/privacy/](docs/privacy/README.md) · tiendas: [store-requirements](docs/trust-safety/store-requirements.md) |
| **Fase anterior** | **14 — Autenticación real, retirada del modo demo** (+ 14B teléfono) · commit `faeb053`, **pendiente de tu validación** (T1–T28). Siguen pendientes de tu validación la 13, R3, S1 y las 10–12 · detalle: [phases/14](docs/phases/14-real-auth-and-demo-removal.md) |
| **Último punto de control** | 2027-01-01 · commit `faeb053` (cierre de la Fase 14). Fase 15 con validación final (suite completa, segunda revisión de seguridad, riesgos: [phases/15 §Validación final](docs/phases/15-production-readiness.md#validación-final-2027-01-01)) y batería técnica P1–P23 superada; commit de cierre de la Fase 15 autorizado el 2027-01-01. Resultados reales en [phases/15 §Pruebas](docs/phases/15-production-readiness.md#pruebas-ejecutadas-y-resultados-reales). |
| **Próxima tarea concreta** | Tú: (1) revisar el resultado (batería técnica P1–P23 superada: [phases/15 §Batería](docs/phases/15-production-readiness.md#batería-p1p23-resultados-reales-2027-01-01)) y hacer la **validación manual** pendiente de P1–P18, P21 y P22 en la app y el panel, y **P19** en el iPhone (Safari real y Expo Go), enviándome la evidencia para registrarla; (2) aportar los datos pendientes (responsable, contactos `CONTACT_*`, dominio) y llevar a revisión jurídica (**P20**) los borradores de `apps/public-web/legal/` y `docs/privacy/`; (3) decidir lo marcado como **decisión empresarial** en [RELEASE_CHECKLIST](docs/RELEASE_CHECKLIST.md) y los [riesgos pendientes](docs/phases/15-production-readiness.md#riesgos-técnicos-pendientes). **No empezar la Fase 16** (beta y publicación) sin tu autorización. |
| **Rediseño UX/UI (R1)** | Propuesta y prototipo navegable **independiente** en `prototypes/redesign/` (`cd prototypes/redesign && npm run dev` → http://127.0.0.1:5180): 3 direcciones, versión actual y recomendada. **Elegida: B · Verbena con fondo Lavanda** (2026-12-27) · [phases/R1](docs/phases/R1-redesign-proposal.md) · [PROPUESTA](prototypes/redesign/PROPUESTA.md) |
| **Rediseño en la app (R2)** | Bloques 1–3 implementados: tokens Verbena + Lavanda, botones, barra inferior, Cupido con polaroids y ficha nueva; «Para ti», conexión, chat, notificaciones, perfil «Tú» y estados; iconos propios en SVG. Pendiente de tu validación visual · [phases/R2](docs/phases/R2-verbena-implementation.md) |
| **Rediseño de «Logros» (R3)** | Alternativa **A · «Tu camino»** aprobada e **implementada** en el árbol de trabajo (sin commit), **pendiente de tu validación**: la pestaña «Ranking» pasa a **«Logros»** con cuatro bloques (nivel y meta con medallón y anillo, Tu camino, Insignias, Clasificación), «Descubrir» como pestaña de la clasificación, celebración única y catálogo `rewards-2` (solo nombres: «Marco de nivel», «Temporada en Descubrir», «Promesa de Cupido»; «Calidad: …»). Sin cambios de reglas, BD ni API (salvo esos textos). Comparativas en `docs/phases/screenshots/R3/` · [phases/R3](docs/phases/R3-ranking-rewards-redesign-proposal.md) · [ADR 0031](docs/decisions/0031-pestana-logros-y-catalogo-rewards-2.md). **Fase 2 aplazada** |
| **Perfil simplificado y frases de Cupido (S1)** | Implementado en el árbol de trabajo (sin commit), **pendiente de tu validación**: perfil con básicos, fotos, «Sobre ti» (bio, a qué te dedicas, ≤ 5 de 10 intereses) y preferencias; preguntas, estilo de vida y rasgos eliminados en todas las capas (migración `0014`); frase graciosa por pareja en la tarjeta de Cupido (`0015`, puerto `core/llm`, **proveedor desactivado**, respaldo local) · [phases/S1](docs/phases/S1-simplified-profile-and-quips.md) · ADR [0029](docs/decisions/0029-perfil-simplificado-sin-preguntas.md), [0030](docs/decisions/0030-frases-de-cupido-generadas-por-llm.md) |
| **Bloqueos** | Técnicos: ninguno (P23, la imagen Docker, superada el 2027-01-01). Para publicar: revisión jurídica (textos, art. 9, EIPD, plazos, CSAM), datos del responsable y contactos, dominio HTTPS, SMTP y SMS, almacenamiento y copias, equipo de moderación, cuentas de desarrollador y builds (lista completa en [RELEASE_CHECKLIST](docs/RELEASE_CHECKLIST.md)). |

**Completado (real):**
- Monorepo y CI (API, contratos, app, Docker).
- API FastAPI con PostgreSQL/PostGIS, Alembic (`0001_baseline` → `0015_pair_quips`), errores RFC 9457, logs con `request_id`.
- **Identidad real en PostgreSQL** (Fase 3, [ADR 0013](docs/decisions/0013-identidad-integrada-en-el-backend.md)): registro con correo, verificación por código, inicio y cierre de sesión, sesiones persistentes con refresh rotatorio, recuperación de contraseña, edad declarada (18+), consentimientos versionados, cuenta y seguridad (sesiones, contraseña, eliminación), límites de frecuencia, verificación de ID tokens de Apple/Google en el servidor.
- **Motor de emparejamiento** (Fase 5, [ADR 0016](docs/decisions/0016-motor-de-emparejamiento-hibrido-acotado.md)): parejas candidatas reales con compatibilidad recíproca y estricta (género, edad, distancia), generación acotada en PostgreSQL/PostGIS, asignación temporal a Cupidos con límites de exposición, fotos solo por asignación; en la app, la pestaña Cupido muestra parejas reales. Herramientas de desarrollo: datos sintéticos, escenario del iPhone, simulaciones y benchmark ([docs/matchmaking/](docs/matchmaking/)).
- **Evaluaciones comunitarias** (Fase 6, [ADR 0017](docs/decisions/0017-evaluaciones-comunitarias-y-respaldo.md), [ADR 0018](docs/decisions/0018-ciclos-de-evaluacion.md)): el Cupido vota «¡Flechazo!» o «No encajan» sobre parejas reales (gesto o botones, sin deshacer); cada voto se guarda una sola vez (idempotente y transaccional); el servidor agrega los votos por pareja y ciclo y decide el **respaldo comunitario** con una regla versionada (Wilson) e interna; ciclos de reevaluación tras cambios materiales; señales antiabuso (nunca bloquean solas), invalidación auditada y conciliación; «Mi actividad» real. Un Flechazo o una pareja respaldada **no** son un match. Herramientas: escenario, semilla, limpieza, simulaciones y benchmark ([docs/evaluations/](docs/evaluations/)).
- **Recomendaciones, aceptación mutua y matches** (Fase 7, [ADR 0019](docs/decisions/0019-oportunidades-de-conexion-y-recomendaciones.md), [ADR 0020](docs/decisions/0020-decisiones-matches-y-conexiones.md)):
  - cuando la comunidad respalda una pareja, cada persona recibe a la otra en «Para ti» (origen comunitario, sin cifras) y decide en privado «Me interesa» o «Descartar»;
  - deshacer, retirar el interés y recuperar están limitados y caducan a los 14 días;
  - **solo si las dos aceptan** nace un match, atómico, idempotente y único por pareja para siempre, con «¡Habéis conectado!» una vez por persona;
  - «Mis conexiones» permite ver y finalizar conexiones; el Cupido tiene «Mi impacto» con agregados;
  - eliminación de cuenta y retirada del consentimiento tratadas; fotos firmadas por conexión.
  - Herramientas: escenario, semilla, limpieza, simulaciones, E2E y benchmark ([docs/connections/](docs/connections/)). Desde la Fase 9, «Enviar mensaje» abre el chat.
- **Seguridad y moderación** (Fase 8, [ADR 0021](docs/decisions/0021-seguridad-transversal-y-bloqueos.md), [ADR 0022](docs/decisions/0022-moderacion-denuncias-medidas-y-administracion.md), [ADR 0023](docs/decisions/0023-publicacion-y-moderacion-de-fotos-y-perfiles.md)):
  - bloquear desde Cupido, «Para ti» y las conexiones: sin avisos, sin match posible y sin elusión por la API; desbloquear no restaura nada;
  - denuncias con catálogo y revisión, sin sanción automática y con el denunciante siempre seudónimo; la salida de Cupido es sin voto;
  - Centro de seguridad: bloqueados, normas provisionales, consejos, ayuda (112), mis denuncias, mis medidas y apelación;
  - restricciones y suspensión: al suspender se revocan las sesiones, pero siguen la cuenta, la privacidad y la apelación;
  - moderación con casos, prioridades, medidas proporcionadas, apelaciones con otro revisor y auditoría encadenada (SHA-256);
  - panel ligero `/admin/` solo para la tailnet; roles solo por CLI;
  - fotos con revisión previa obligatoria en staging/producción; textos públicos sin enlaces ni correos;
  - investigación normativa y checklist de lanzamiento ([trust-safety/](docs/trust-safety/), [RELEASE_CHECKLIST](docs/RELEASE_CHECKLIST.md)).
- **Chat privado entre matches** (Fase 9, [ADR 0024](docs/decisions/0024-chat-privado-y-tiempo-real.md)):
  - pestaña «Mensajes» con las conversaciones de tus matches vigentes, insignia de no leídos y vista previa;
  - conversación de texto (hasta 2000 caracteres) con separadores de fecha, horas y estados «Enviando», «Enviado», «Leído» y «No se ha enviado»; envío idempotente sin duplicados;
  - tiempo real por WebSocket autenticado (token solo en el primer frame, comprobación de `Origin`), con reconexión y recuperación desde PostgreSQL;
  - bloquear y denunciar la conversación o un mensaje (solo ese mensaje como evidencia); restricciones y suspensión cortan el chat al momento; sin motivos visibles para la otra persona;
  - sin fotos, audio, reacciones, «escribiendo» ni notificaciones; **no** es cifrado de extremo a extremo (cifrado en tránsito; el servidor guarda los mensajes).
- **Reputación, niveles, insignias y ranking de Cupidos** (Fase 10, [ADR 0025](docs/decisions/0025-reputacion-niveles-insignias-y-ranking.md)):
  - reputación calculada en el servidor que premia **acertar** (aceptación mutua, conversación recíproca sin leer contenido, feedback voluntario), no el volumen; puntuación interna nunca visible;
  - 6 niveles con histéresis (sin descensos por inactividad) y 11 insignias únicas e históricas;
  - clasificación **voluntaria** con alias rotatorio, posiciones compartidas, mínimo de participantes y sin fotos; perfil público de Cupido;
  - «¿Te pareció una buena recomendación?» privado en el detalle de la conexión;
  - antiabuso (contactos cercanos, crédito recíproco, concentración) con revisión humana; congelada con una medida que impide evaluar; ledger de auditoría.
- **Recompensas y visibilidad de Cupidos** (Fase 11, [ADR 0026](docs/decisions/0026-recompensas-y-visibilidad-de-cupidos.md)):
  - catálogo pequeño (`rewards-1`, hoy `rewards-2` con los mismos requisitos, [ADR 0031](docs/decisions/0031-pestana-logros-y-catalogo-rewards-2.md)) ligado solo al nivel y a las insignias: «Marco de nivel», «Sello de confianza», «Temporada en Descubrir» (30 días por nivel nuevo), «Promesa de Cupido» (14 días) y «Calidad sostenida»;
  - concesión automática, única e idempotente en el servidor; temporales en UTC con caducidad en segundo plano; revocación trazable por CLI o por fraude, sin reconcesión, y 90 días de espera tras fraude; pausa con medidas de seguridad;
  - «Descubrir Cupidos» (desde R3, pestaña «Descubrir» de la clasificación en «Logros»): voluntario, por turnos cada 6 h, con topes (7 apariciones/semana, nunca dos seguidas si otros esperan, diversidad de niveles), sin fotos ni cifras y respetando bloqueos; no toca compatibilidad, «Para ti», preferencias ni el ranking;
  - centro de recompensas, detalle, historial, celebración una sola vez y marcas en la tarjeta pública; sin monedas, compras ni transferencias.
- **Notificaciones** (Fase 12, [ADR 0027](docs/decisions/0027-notificaciones-y-comunicaciones.md)):
  - campana con insignia de no leídas en las pestañas y centro de notificaciones persistente (leído/no leído, «Marcar todas», paginación, agrupación, «Ya no está disponible»); los mensajes siguen en la pestaña «Mensajes»;
  - 16 tipos reales capturados de los eventos existentes (recomendación, conexión, mensaje, «Mi impacto» como resumen diario, nivel, insignia, ranking, recompensas, seguridad de la cuenta, avisos y apelaciones de moderación); nunca bloqueos, descartes, votos ni denuncias;
  - preferencias por categoría sincronizadas en el servidor, contenido genérico por defecto, horario de silencio con la zona del dispositivo y pausa;
  - push preparado (Expo, puerto de proveedor, reintentos, recibos, tokens inválidos, dispositivos ligados a la sesión) pero **desactivado** hasta tener credenciales: no se afirma que funcione en un teléfono.
- **Perfiles y fotos en el servidor** (Fase 4, [ADR 0014](docs/decisions/0014-almacenamiento-de-fotos.md), [ADR 0015](docs/decisions/0015-persistencia-de-perfiles-y-sincronizacion.md)): perfil, modos, preferencias, intereses (desde S1: bio, ocupación y ≤ 5 de 10 intereses; sin preguntas), borrador del asistente y hasta 6 fotos con su encuadre; municipios de España (GeoNames); consentimiento de datos sensibles para «Busco pareja»; conflictos de edición entre dispositivos; eliminación de cuenta con ficheros; mantenimiento, copia y restauración.
- **Contratos** generados desde Python (OpenAPI + catálogo → tipos TS), con casos de validación compartidos.
- App Expo (iOS/Android/web): acceso (correo, teléfono con código SMS —14B—, Apple/Google; los no configurados aparecen desactivados; varios métodos por cuenta en «Métodos de acceso») → requisitos → elegir modo → asistente de perfil → tutorial → Cupido binario, «Para ti», Mensajes, Perfil; «Cuenta y seguridad». **Sin modo demo** (Fase 14): la app arranca siempre en el acceso real.
- **Cuentas de prueba controladas** `*full@example.com` (Fase 14, [TEST_ACCOUNTS](docs/TEST_ACCOUNTS.md)): solo por CLI, sin correos, en una cohorte aislada de los usuarios reales, nunca en producción.
- **Correo real preparado** (Fase 14): SMTP con STARTTLS/TLS, plantillas HTML con la marca, reintentos sin duplicados; staging/producción exigen remitente de dominio real. Ningún proveedor contratado.

**Simulado (solo desarrollo y pruebas):**
- catálogo de 27 identidades ficticias y sus fotos: solo como fixtures de las pruebas automatizadas y para las herramientas de desarrollo; la app ya no lo importa;
- cuentas sintéticas de desarrollo (`make matchmaking-scenario` / `personas` / `cuentas-prueba`), marcadas por dataset, con fotos ficticias; nunca en staging/producción.

**Fase 15 (preparación para producción, sin commit):** MFA TOTP del equipo; moderación `mod-2` (categorías graves restringidas, contenido CSAE retenido, justificación obligatoria, objetivos y retrasos); bloqueo de edad y corrección auditada; historial de consentimientos y exportación de datos; contactos configurables; páginas públicas legales y de seguridad infantil (borradores); eliminación desde la web (`/cuenta/eliminar/`) con recibos; puerto de escaneo de fotos desactivado.

**No existe todavía:** push real en teléfonos (preparado, sin credenciales ni *development build*), correos de actividad, fotos/audio en el chat, «Flechas» o cualquier moneda o canje (aplazados, ADR 0026), rankings por ciudad/género/edad, descarga de datos en la app nativa (solo web), almacenamiento S3, verificación real de edad, proveedor real de escaneo de contenido, filtrado de texto, Google en un teléfono (código listo; requiere credenciales y *development build*), Apple en web/Android, revocación del token de Apple al borrar la cuenta, procesamiento de rebotes de correo.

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
make mobile-web     # app en el navegador de este equipo → http://localhost:8081 (necesita la API: `make api`)
make status         # contenedores, API, Mailpit, Metro y `tailscale serve`
make stop           # detiene los contenedores (nunca borra volúmenes ni datos)
make up             # alternativa: BD + Mailpit + API en contenedores (migra al arrancar)
make contracts      # regenera contratos y tipos TS (solo si cambias la API)
make identity-purge # limpieza de retos/tokens caducados y cuentas sin verificar (>7 días)
make identity-disable ID=<uuid> / identity-enable ID=<uuid>   # deshabilitar/rehabilitar una cuenta
make photos-check   # coherencia BD ↔ ficheros de fotos, sin cambiar nada (sale con 1 si faltan ficheros)
make photos-maintenance  # caduca subidas, borra ficheros pendientes y huérfanos (la API ya lo hace cada 5 min)
make matchmaking-generate / matchmaking-stats / matchmaking-reconcile   # motor de emparejamiento (la API genera cada 60 s)
make quips-stats     # frases de Cupido (S1): recuentos agregados, nunca textos (proveedor LLM desactivado por defecto: LLM_ENABLED=false)
make quips-backfill [LIMIT=N]   # genera ya las frases que faltan de parejas con asignaciones abiertas (llamadas de pago si LLM_ENABLED=true)
make matchmaking-scenario   # SOLO desarrollo: escenario ficticio del iPhone (ver «Novedades de la Fase 5»)
make evaluations-scenario   # SOLO desarrollo: escenario de votos de la Fase 6 (incluye el anterior)
make personas PARA="tu@correo" COUNT=20   # SOLO desarrollo: personas de prueba para TUS cuentas (ver «Personas de prueba»)
make cuentas-prueba                       # SOLO desarrollo: las 10 cuentas *full@example.com con actividad real (docs/TEST_ACCOUNTS.md)
make test-account EMAIL="xfull@example.com"  # crea/adopta una cuenta de prueba controlada (sin correos; nunca en producción)
make backup         # copia de BD + fotos en backups/<fecha>/ (ver «Copias de seguridad»)
make restore DIR=backups/<fecha>   # restaura una copia (pide escribir el nombre de la BD)
```

Variables de entorno: `make env` crea `.env` (Compose y `TS_HOST`) y `apps/api/.env` (API: `AUTH_TOKEN_SECRET` aleatorio, cookie `Secure`, CORS) a partir de los `.env.example`, con permisos 600 y **sin sobrescribir** nunca un fichero existente. `apps/mobile/.env` es opcional (`make app` fija la URL de la API). Los `.env` nunca se suben a Git.

**API:** liveness `GET /api/v1/health` · readiness `GET /api/v1/health/ready` · OpenAPI `/api/v1/openapi.json` · Swagger `/docs` (desactivado en producción).

### Personas de prueba para tus cuentas (solo desarrollo)

Personas ficticias con correos legibles (`maria1@example.com`, `javier1@…`, `elena1@…`, …, luego `maria2@…`), perfil completo, fotos ficticias y los dos roles (Cupido y «Busco pareja»). Tienen preferencias amplias (cualquier género, edad compatible con tus cuentas, distancia máxima) y viven en el municipio de la primera cuenta de `PARA`.

```bash
make escenario-purge CONFIRM=yes          # una vez: borra el escenario antiguo (mm-escenario-N, sus votos, conexiones y chats)
SYNTHETIC_PASSWORD='<clave>' make personas PARA="tu@correo,otra@cuenta" COUNT=20   # INTERESADAS=1: ya pulsaron «Me interesa»
make personas-show PARA="tu@correo"       # lista de cuentas y qué ve cada una de tus cuentas
make personas-clean CONFIRM=yes           # borra todas las personas de prueba y lo que generaron
```

- **Qué verás.** En **Cupido**, las parejas entre ellas y las parejas de tus cuentas con ellas (para tus *otras* cuentas). En **«Para ti»** de cada cuenta de `PARA`, hasta 10 recomendaciones pendientes a la vez (límite de la política; llegan más al decidir). Esas parejas las respaldan las propias personas con votos «¡Flechazo!» reales. Con `INTERESADAS=1`, pulsar «Me interesa» crea el match y se abre el chat.
- **Requisitos de tus cuentas.** Deben existir (créalas en la app) y ser candidatas completas: Busco pareja, perfil, foto y preferencias. Si alguna no lo es, `make personas` no crea nada y dice qué le falta. Sus preferencias **no se relajan**: quien no encaje con ellas no aparece. Una cuenta solo Cupido se queda fuera de `PARA` y las ve igualmente en Cupido. Las edades se eligen con las preferencias de tus cuentas en el momento de crearlas: si las cambias, `make personas-clean CONFIRM=yes` y vuelve a crearlas.
- **Contraseña y correos.** La contraseña sale de `SYNTHETIC_PASSWORD` (nunca va en Git; sin ella se genera una y se imprime una vez). `COUNT` va de 1 a 200; repetir con un `COUNT` mayor solo añade las que faltan. Los correos usan `example.com`, un dominio reservado que no recibe correo (`ejemplo.com` es un dominio real: no se usa por defecto). Otro dominio: `DOMINIO=…`. Si ya existe una cuenta tuya con uno de esos correos, se niega.
- **Límites.** Se respaldan como mucho 20 parejas por cuenta: cada una gasta 5 asignaciones del tope semanal de exposición (150 por persona). `personas-clean` devuelve esa exposición. Todo pasa por los servicios reales (motor, votos, oportunidades, decisiones); nunca se insertan parejas, votos ni matches a mano. Se niega con `APP_ENV` staging/production o con una BD que no sea local `cupid*`.

### Cuentas de prueba controladas `*full@example.com` (solo desarrollo/test)

Las 10 cuentas del propietario (`nuriafull@example.com`, `juanfull@…`, …) con perfil completo, fotos ficticias y actividad generada por los servicios reales: votos, recomendaciones, matches, chats y ranking. Cualquier cuenta nueva que cumpla el patrón entra sin tocar código. No reciben correos, se crean verificadas y solo se relacionan entre ellas. Reglas, contraseña y operación: [docs/TEST_ACCOUNTS.md](docs/TEST_ACCOUNTS.md).

```bash
make cuentas-prueba                       # idempotente: repetirlo no duplica nada
make cuentas-prueba-show                  # niveles, ranking, matches y recomendaciones
make test-accounts                        # lista las cuentas marcadas
make test-account-password EMAIL=nuriafull@example.com   # restablece su contraseña y cierra sesiones
```

### Windows con WSL 2 y Docker Desktop

Clona dentro del sistema de archivos de Linux (`~/…`, no `/mnt/c/…`: es mucho más rápido) y activa en Docker Desktop *Settings → Resources → WSL integration* para tu distribución. En WSL instala Node 22 (p. ej. con `nvm`), `uv` (`curl -LsSf https://astral.sh/uv/install.sh | sh`) y `make`. `localhost` de WSL es accesible desde el navegador de Windows.

### Probar en el móvil (iPhone / Android)

1. Instala **Expo Go** (App Store / Google Play; debe soportar el SDK 58) y **Tailscale** en el móvil.
2. Sigue «Probar en tu servidor Ubuntu» (abajo): `make app` publica el *bundle* por HTTPS dentro de tu tailnet y Metro no escucha en la red local.
3. Sin Tailscale no hay forma de probar en el móvil: la app necesita la API por HTTPS (el modo demo sin cuenta se retiró en la Fase 14).

Fotos en iPhone: en Expo Go la app pide las fotos en formato compatible (JPEG); el servidor no acepta HEIC. Limitaciones: Expo Go no sirve para módulos nativos personalizados (Google en iOS/Android necesita una *development build* con EAS y sus *client ids*: [AUTH_PROVIDERS](docs/AUTH_PROVIDERS.md)). Desde la Fase 3 la app **llama a la API para autenticarse**: para probar cuentas en el móvil usa la configuración HTTPS por Tailscale de abajo (nunca expongas la API, PostgreSQL ni Mailpit a Internet).

## Pruebas

```bash
make check          # todo lo que ejecuta la CI (requiere make services)
make check-api      # ruff + mypy + pytest (PostgreSQL real, nunca SQLite)
make contracts-check
make check-mobile   # eslint + prettier + tsc + jest
make mobile-export-web
make e2e            # E2E de API (Fases 4–8, chat y Fase 15) con uvicorn y PostgreSQL reales (BD recreadas)
make load-test USERS=100 DURATION=60   # carga con cuentas sintéticas (resultados en infra/load/RESULTS.md)
```

Desde la Fase 13 **`APP_ENV` es obligatorio** (la API no arranca sin él) y en `development` hace falta un `AUTH_TOKEN_SECRET` propio (`make env` lo genera); las pruebas usan `APP_ENV=test` y se niegan a ejecutarse contra una BD cuyo nombre no contenga `test`.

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
make api                           # terminal 1: migraciones (… 0007 conexiones, 0008 seguridad, 0009 chat … 0012 notificaciones) + API (127.0.0.1:8000, WebSocket incluido)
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
- **Novedades de la Fase 15 en el servidor (preparación para producción):**
  - `make api` aplica `0019_production_readiness` (categorías `mod-2`, justificaciones, tablas de MFA, bloqueo de edad, contexto de consentimientos, retos `delete_account`, recibos de eliminación). No borra datos.
  - **MFA del panel:** `make admin-mfa-enroll ID=<id>` (muestra una vez la URI `otpauth://`, el secreto y 10 códigos de recuperación), `make admin-mfa-status`, `make admin-mfa-reset ID=<id> CONFIRM=yes`. En desarrollo solo se exige si la cuenta tiene un factor activo; en staging/producción, siempre (claves `ADMIN_MFA_ENCRYPTION_KEYS`).
  - **Contactos:** `CONTACT_SAFETY_EMAIL`, `CONTACT_PRIVACY_EMAIL`, `CONTACT_CHILD_SAFETY_EMAIL`, `CONTACT_SUPPORT_URL` en `apps/api/.env` (vacíos ⇒ «pendiente de configurar»; **no inventes direcciones**).
  - **Páginas públicas:** `https://<TS_HOST>:8443/legal/privacidad/`, `/legal/terminos/`, `/legal/normas/`, `/legal/seguridad-infantil/` y `/cuenta/eliminar/` (borradores provisionales).
  - **Eliminación web en local:** el código llega a Mailpit (correo) o a `apps/api/var/sms-outbox/` (teléfono con `SMS_PROVIDER=file`).
  - **Soporte:** `make identity-correct-birth-date ID=<id> DATE=YYYY-MM-DD REASON=support_verified_error ACTOR=<tú>` (simulacro sin `CONFIRM=yes`; con `UNLOCK_AGE=1` libera un bloqueo de edad tras verificar).
- **Novedades de la Fase 12 en el servidor (notificaciones):**
  - `make api` aplica `0012_notifications` (tablas `notifications`, `notification_events`, `notification_deliveries`, `notification_devices`, `notification_preferences`, `notification_cursors`); no borra ni cambia datos anteriores y **no notifica el pasado** (los cursores empiezan al final de cada fuente).
  - La API procesa cada 5 s (`NOTIFICATIONS_INTERVAL_SECONDS`; 0 lo desactiva). `PUSH_PROVIDER=disabled` por defecto: el centro funciona y no se intenta ningún push. **No** pongas `expo` ni `EXPO_ACCESS_TOKEN` sin decidirlo antes (implica cuenta de Expo/EAS y credenciales de Apple/Google).
  - Operación: `make notifications-process` (una pasada ya), `make notifications-stats` (agregados), `make notifications-failures`, `make notifications-retry WHAT=events|deliveries CONFIRM=yes` (sin `CONFIRM`, simulacro), `make notifications-purge`.
  - App: `EXPO_PUBLIC_EAS_PROJECT_ID` vacío ⇒ la app explica que esa versión no recibe push (Expo Go incluido).
- **Novedades de la Fase 11 en el servidor (recompensas y «Descubrir Cupidos»):**
  - `make api` aplica `0011_rewards` (tablas `reputation_rewards`, `reputation_spotlight_*` y la columna `spotlight_opt_in`); no borra ni cambia datos anteriores y deja a los Cupidos existentes en la cola: sus recompensas aparecen en el siguiente recálculo (≤ 1 min).
  - La API caduca ventanas y reconstruye «Descubrir» en el mismo bucle de la reputación (cada 6 h para «Descubrir»).
  - Operación: `make rewards-stats` (agregados, sin personas), `make spotlight-rebuild` (reconstruir «Descubrir» ya; consume turno), `make rewards-revoke CUPID=<id> REWARD=<id> [OCCURRENCE=level-N] REASON=fraud_confirmed|technical_error ACTOR=<tú> CONFIRM=yes` (sin `CONFIRM`, simulacro).
  - Con el escenario del iPhone nadie llega al nivel Cupido destacado, así que no verás recompensas obtenidas: para la batería W usa la **BD aparte** (abajo).
- **Novedades de la Fase 10 en el servidor (reputación, niveles, insignias y ranking):**
  - `make api` aplica `0010_reputation` (tablas `cupid_reputation`, `reputation_*`); no borra ni cambia datos anteriores. La API recalcula cada 60 s (`REPUTATION_INTERVAL_SECONDS`; 0 lo desactiva) y reconstruye la clasificación cada hora.
  - Operación: `make reputation-process` (una pasada ya), `make reputation-reprocess ALL=yes` (recalcular a todos desde los datos de origen), `make reputation-ranking` (reconstruir la clasificación ya), `make reputation-stats` (agregados, sin personas), `make reputation-anomalies` / `reputation-dismiss-anomaly ID= ACTOR=`, `make reputation-revoke-badge CUPID= BADGE= REASON=fraud_confirmed|technical_error ACTOR= CONFIRM=yes`, `make reputation-purge`.
  - La clasificación exige al menos 5 Cupidos elegibles (nivel Cupido destacado, ≥ 10 resultados, alta voluntaria). Con el escenario del iPhone verás el estado «Aún no hay suficientes Cupidos». Para ver una clasificación con datos, usa la **BD aparte** de la prueba emulada (abajo, G13).
- **Novedades de la Fase 9 en el servidor (chat):**
  - `make api` aplica `0009_chat`: crea `chat_conversations` y `chat_messages`, una restricción única en `matches` y el tipo de evidencia `message_snapshot`. Crea la conversación de cada match activo existente; no borra datos.
  - La API sirve el WebSocket del chat en la misma dirección: `wss://<TS_HOST>:8443/api/v1/chat/socket` a través del `tailscale serve` del :8443 (no hay que publicar nada más). `make api` y el contenedor arrancan uvicorn con `--ws-max-size 65536`; si lo arrancas a mano, añade esa opción.
  - El socket comprueba `Origin` contra `CORS_ORIGINS` (ya incluye `https://<TS_HOST>` con `make env`). La app nativa (Expo Go) no envía `Origin` y se admite.
  - **Una sola instancia de API** (el aviso en tiempo real vive en memoria): no arranques `make api` y `make up` a la vez.
  - E2E opcional con sockets reales: `make chat-e2e-db` (una vez; base aparte `cupid_e2e9`) y `make chat-e2e`. App web contra la API (Chromium emulado): `SYNTHETIC_PASSWORD=<clave del escenario> node infra/e2e/phase9_app_browser.js` con la API en :8000 y el export web en :8081.
  - Ver conversaciones sin leer contenido (solo recuentos): `docker compose exec db psql -U cupid cupid -c "SELECT match_id, last_seq, low_unread, high_unread FROM chat_conversations;"`. **No** consultes `chat_messages.body` salvo necesidad de moderación.
- **Novedades de la Fase 8 en el servidor (seguridad y moderación):**
  - `make api` aplica `0008_trust_safety`: crea tablas de bloqueos, restricciones, denuncias, casos, medidas, apelaciones, roles y auditoría, y amplía los estados de moderación de fotos. No borra datos; tus fotos quedan `not_reviewed` y siguen visibles, porque en desarrollo la política es `post_review`.
  - **Roles (solo por CLI, nunca por la app):**
    - id de una cuenta: `docker compose exec db psql -U cupid cupid -c "SELECT id FROM accounts WHERE email = '<correo>';"`;
    - conceder: `make admin-grant ID=<id> ROLE=moderator|supervisor|admin NOTE="…"`;
    - revocar: `make admin-revoke ID=<id> ROLE=…` (efecto inmediato);
    - ver los vigentes: `make admin-list`.
  - **Panel:** `https://<TS_HOST>:8443/admin/` (`make admin-panel TS_HOST=…`).
    - En desarrollo está activo (`ADMIN_PANEL_ENABLED`). Exige iniciar sesión con una cuenta con rol; Tailscale no basta.
    - Las medidas graves piden haber iniciado sesión hace menos de 15 min.
    - En staging/producción responde 503 hasta que exista MFA.
  - **Escenario:** `make moderation-scenario`, sobre `connections-scenario`, crea 8 denuncias sintéticas en 7 casos. Simulacro: `make moderation-seed DRY_RUN=1`.
  - **Operación:**
    - `make moderation-stats` y `make safety-stats` (con `ARGS=--include-synthetic` incluyen los datos sintéticos);
    - `make moderation-reconcile`, `make moderation-purge` y `make moderation-audit-verify` (cadena de auditoría).
  - **Limpieza:** `make moderation-clean` es un simulacro; con `CONFIRM=yes` borra **solo** filas sintéticas y nunca denuncias, evidencias ni medidas reales.
  - **Pruebas largas opcionales:**
    - `make moderation-bench-db` y `make moderation-bench` (base aparte `cupid_bench8`);
    - E2E: `make moderation-e2e` (base aparte `cupid_e2e8`, creada por `make moderation-bench-db`) ([performance.md](docs/trust-safety/performance.md)).
  - Operación diaria, menores y contenido ilegal: [trust-safety/operations.md](docs/trust-safety/operations.md).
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

### Batería manual Fase 9 (iPhone: Safari por HTTPS y Expo Go; dos cuentas, idealmente dos dispositivos o Safari + Expo Go)

**Preparación en el servidor** (con `make services` y `make api` en marcha; `make api` aplica `0009_chat`):
1. `SYNTHETIC_PASSWORD=<clave inventada> make connections-scenario PRE_ACCEPT=Lucía` (si ya existe: `make connections-scenario-reset PRE_ACCEPT=Lucía`). Hugo = `mm-escenario-12@example.com`, Lucía = `mm-escenario-6@example.com` (`make connections-scenario-show`).
2. `make tailnet` ya publicado: el WebSocket del chat va por `wss://<TS_HOST>:8443/api/v1/chat/socket` (el mismo `tailscale serve` del :8443; no hace falta nada nuevo).

| # | Pasos | Resultado esperado |
|---|---|---|
| M1 | **Hugo** → «Para ti» → Lucía → «Me interesa» | «¡Habéis conectado!»; en «Mis conexiones» → Lucía aparece «Enviar mensaje» |
| M2 | Hugo y **Lucía** → pestaña **Mensajes** | La conversación aparece con «¡Rompe el hielo!»; sin insignia |
| M3 | Hugo escribe «Hola» y envía | «Enviando» → «Enviado»; Lucía lo recibe **sin recargar** y su pestaña muestra la insignia «1» |
| M4 | Lucía abre la conversación | La insignia desaparece; Hugo ve «Leído» bajo su mensaje |
| M5 | Con el teclado de iOS abierto, escribir varias líneas | El campo y «Enviar» quedan sobre el teclado; Safari no hace zoom al enfocar; el historial sigue desplazable |
| M6 | Pegar más de 2000 caracteres | Aparece el contador («Mensaje demasiado largo») y «Enviar» se desactiva |
| M7 | Modo avión → enviar → quitar el modo avión | «No se ha enviado · Reintentar» y «Descartar»; al reintentar llega **una** vez |
| M8 | Lucía bloquea la pantalla 1 min; Hugo envía 3 mensajes; Lucía vuelve | Los 3 aparecen en orden, sin huecos ni duplicados (también tras reiniciar la API con Ctrl+C y `make api`) |
| M9 | Lucía mantiene pulsado un mensaje de Hugo → «Denunciar este mensaje» → motivo → enviar | Recibo de denuncia; no bloquea ni cierra nada. En el panel, la evidencia del caso («Ver») contiene **solo ese mensaje**, nunca el historial |
| M10 | Mantener pulsado un mensaje **propio** | No ofrece denunciarlo |
| M11 | Hugo → «⋯» en la conversación → «Bloquear» → confirmar | Hugo vuelve a Mensajes sin la conversación. Lucía ve «Esta conversación ya no está disponible», sin mención a un bloqueo, y no puede escribir |
| M12 | Con otra pareja con match (Nuria y Diego, S7 de la Fase 8): panel → «Restringir contacto» a Nuria | Nuria no puede escribir (aviso de restricción) y Diego ve la conversación no disponible; al levantar la medida vuelve |
| M13 | Cerrar sesión con el chat abierto; entrar con otra cuenta | Nada de la cuenta anterior (lista, insignia, mensajes) |
| M14 | Perfil → Cuenta → Eliminar cuenta (cuenta de prueba con conversación) | La otra persona ve la conversación no disponible y sale de su lista |
| M15 | iPhone pequeño (o zoom de pantalla) | Cuatro pestañas visibles; compositor y «Enviar» visibles sin desplazarse |
| M16 | VoiceOver en la conversación | Cada burbuja se lee con autor, texto y hora (el estado de los propios, a continuación); en las ajenas, la acción «Denunciar este mensaje»; «Enviar mensaje» y «Escribe un mensaje» etiquetados |
| M17 | ~~Retirada en la Fase 14~~ (no hay modo demo) | — |

Regresión:
- S1–S24 de la Fase 8 ([anexo de phases/08](docs/phases/08-trust-safety-and-moderation.md));
- R1–R20 de la Fase 7, V1–V21 de la Fase 6 y Q1–Q21 de la Fase 5 (anexos de sus fases);
- P1–P24 de la Fase 4 y A1–A27 de la Fase 3.

Anota el número, el dispositivo (modelo, iOS) y el navegador si algo falla.

### Batería manual Fase 12 (iPhone: Safari por HTTPS y Expo Go; dos cuentas, idealmente dos dispositivos o Safari + Expo Go)

**Preparación en el servidor** (con `make services` y `make api`, que aplica `0012_notifications`; `PUSH_PROVIDER` sin tocar):
1. `SYNTHETIC_PASSWORD=<clave inventada> make connections-scenario-reset PRE_ACCEPT=Lucía`. Hugo = `mm-escenario-12@example.com`, Lucía = `mm-escenario-6@example.com`, Cupido1 = `mm-escenario-100@example.com`.
2. Los avisos aparecen en ≤ 10 s (o al momento con `make notifications-process`).

| # | Pasos | Resultado esperado |
|---|---|---|
| N1 | **Hugo** inicia sesión en Safari | Campana arriba a la derecha en las pestañas con insignia; en el centro «Tienes una nueva recomendación» (sin nombre de nadie) |
| N2 | Tocar la recomendación | Abre «Para ti»; al volver, queda leída y la insignia baja |
| N3 | Hugo → «Para ti» → Lucía → «Me interesa» | «¡Habéis conectado!»; en ≤ 10 s una sola «Tienes una nueva conexión» para Hugo y otra para Lucía (en su dispositivo) |
| N4 | Tocar «Tienes una nueva conexión» | Abre el detalle de la conexión con Lucía |
| N5 | **Lucía** escribe a Hugo | Nada nuevo en el centro de Hugo; la insignia de «Mensajes» sí (Fase 9) |
| N6 | **Cupido1** → campana, hoy y otra vez mañana (o tras las 18:00 UTC, pasadas ≥ 6 h del match); `make reputation-process` | Hoy nada de «Mi impacto»; después, «Una pareja que recomendaste ha conectado», sin nombres ni id. Si sube de nivel o gana una insignia: un aviso por cada una (una sola vez) |
| N7 | «Marcar todas como leídas» | Contador a 0; en el otro dispositivo, también al volver a la app |
| N8 | Campana → «Preferencias» en Safari: contenido «Detallado», apagar «Recomendaciones» | Se guarda; en Expo Go con la misma cuenta aparece igual |
| N9 | Cambiar una preferencia en los dos dispositivos sin recargar | El segundo avisa «Tus preferencias cambiaron en otro dispositivo…» y recarga |
| N10 | Horario de silencio (con la zona del dispositivo) y «Pausar 1 h» → «Reanudar» | Se guardan; el centro sigue recibiendo |
| N11 | Sección «Seguridad y cuenta» | El centro no se puede desactivar (los avisos de seguridad siempre quedan) |
| N12 | Iniciar sesión con Hugo en el otro dispositivo | En el primero: «Nuevo inicio de sesión en tu cuenta»; al tocar, «Sesiones» |
| N13 | Hugo bloquea a Lucía (desde la conexión) | La notificación de conexión dice «Ya no está disponible» sin mencionar el bloqueo; Lucía no recibe nada |
| N14 | Panel → aviso (warning) a Lucía | Lucía: «Has recibido un aviso» → «Mis medidas»; sin motivo ni datos de la denuncia en el centro |
| N15 | Safari → Preferencias | «Las notificaciones push no están disponibles en el navegador…» |
| N16 | Expo Go (iOS o Android) → Preferencias | «Esta versión de la app no puede recibir notificaciones push.»; no se pide ningún permiso |
| N17 | iPhone pequeño (o zoom) y VoiceOver | La campana se lee «Notificaciones, N sin leer»; «Marcar todas» y «Preferencias» visibles sin desplazar; interruptores con su estado |
| N18 | ~~Retirada en la Fase 14~~ (no hay modo demo) | — |
| N19 | Cerrar sesión y entrar con otra cuenta | Ninguna notificación ni contador de la cuenta anterior |
| N20 | *(Requiere tu autorización: proyecto EAS, credenciales APNs/FCM, `PUSH_PROVIDER=expo`, *development build*)* Pestaña «Mensajes» con una conversación | Tarjeta «¿Te avisamos cuando te escriban?»; «Ahora no» no vuelve a salir; «Activar» muestra el diálogo del sistema |
| N21 | *(Ídem)* Mensaje y conexión con la app en primer plano, en segundo plano y cerrada | Primer plano: mensaje sin banner (insignia), conexión con banner. Segundo plano y cerrada: texto genérico («Tienes un mensaje nuevo»); tocar abre la conversación o la conexión (también en arranque en frío) |
| N22 | *(Ídem)* Retirar el permiso en Ajustes; cerrar sesión | Al volver: «Las notificaciones están desactivadas…» con «Abrir Ajustes»; tras cerrar sesión no llega nada de esa cuenta y la bandeja se vacía |

Regresión: W1–W14 (Fase 11), G1–G16 (Fase 10) y las baterías anteriores.

### Batería manual Fase 11 (iPhone: Safari por HTTPS y Expo Go)

**Preparación en el servidor (BD aparte `cupid_e2e11`, para tener Cupidos con nivel alto):**
1. `docker compose exec db psql -U cupid -d postgres -c "CREATE DATABASE cupid_e2e11"` y `docker compose exec db psql -U cupid -d cupid_e2e11 -c "CREATE EXTENSION postgis"`.
2. En `apps/api`, con `export DATABASE_URL=postgresql+psycopg://cupid:<clave>@localhost:5432/cupid_e2e11`: `uv run alembic upgrade head`; `SYNTHETIC_PASSWORD=<clave inventada> uv run python -m cupid_api.devtools.connections.scenario setup --yes --pre-accept Lucía`; `uv run python ../../infra/e2e/phase10_seed.py`; `uv run python -m cupid_api.modules.reputation.cli reprocess --all`.
3. Arranca la API con ese `DATABASE_URL` (`make api` en esa terminal) y `make app`. Cupido1 = `mm-escenario-100@example.com`, Cupido2 = `mm-escenario-101@example.com`. Al terminar, vuelve a tu BD normal.

> **Desde R3 (2026-12-29)** la pestaña «Ranking» se llama **«Logros»** y cambian varios caminos: la participación (clasificación y «Descubrir») está en «⋯ Ajustes de Logros»; «Recompensas» es «Tu camino»; «Descubrir Cupidos» es la pestaña «Descubrir» de «Clasificación»; las recompensas sin ver se celebran juntas en una tarjeta con «Seguir», y la calidad se muestra como «Calidad: …». Nombres `rewards-2`: «Marco de nivel», «Temporada en Descubrir», «Promesa de Cupido». La batería propia es L1–L14 en [phases/R3](docs/phases/R3-ranking-rewards-redesign-proposal.md#batería-manual-l1l14).

| # | Pasos | Resultado esperado |
|---|---|---|
| W1 | **Cupido1** → pestaña «Ranking» | Aparece una vez «Has desbloqueado «…»» (sobrio, sin confeti) con «Ver recompensa» / «Entendido»; nada parecido en Cupido, «Para ti» ni Mensajes |
| W2 | «Entendido» en todas; cambiar de pestaña y volver; abrir la misma cuenta en el otro dispositivo (Safari ↔ Expo Go) | No vuelve a aparecer en ningún dispositivo |
| W3 | «Ranking» → «Recompensas» | «1 beneficio activo», «Próxima: Sello de confianza. Te falta…»; «Activas» (Cupido destacado del mes, «Hasta el …» a 30 días), «Obtenidas» (Marco), «Por conseguir»; sin cifras ni porcentajes |
| W4 | Tocar «Cupido destacado del mes» | Detalle: qué obtienes, condiciones con cumplido/pendiente, 30 días, «No se acumula», fechas |
| W5 | Volver → «Historial» (pie) | Lista de concesiones con fecha; desplazable |
| W6 | Activar «Aparecer en Descubrir Cupidos» | Explica qué se muestra (nombre de pila, nivel, insignias y marcas; nunca fotos ni cifras) y que apareces por turnos |
| W7 | **Cupido2**: activar también el interruptor. En el servidor: `make spotlight-rebuild` (con el `DATABASE_URL` de la BD aparte). Cupido2 → «Ranking» → «Descubrir Cupidos» | Tarjeta de Cupido1 con marco en la inicial, nivel e insignias; sin fotos. Cupido2 no se ve a sí mismo |
| W8 | Tocar la tarjeta | Perfil público: nivel, sello, «Marco de Cupido destacado», «Destacado en «Cupidos destacados»»; sin posición si Cupido1 no participa en la clasificación |
| W9 | Cupido1 desactiva el interruptor; Cupido2 toca «Ranking» de nuevo | Cupido1 ya no aparece (al momento) |
| W10 | Panel → «Restringir evaluar» a Cupido1; `make reputation-process` | «Recompensas»: «Tus recompensas están en pausa…»; fuera de «Descubrir»; al levantar la medida y procesar, vuelve |
| W11 | `make rewards-revoke CUPID=<id de Cupido1> REWARD=featured_frame REASON=fraud_confirmed ACTOR=<tú> CONFIRM=yes` | En «Recompensas»: sección «Retiradas» con «Retirada tras una revisión de integridad» y el aviso de espera (sin la palabra fraude); el marco desaparece de la tarjeta pública |
| W12 | iPhone pequeño (o zoom) y VoiceOver en el centro, el detalle y la celebración | Pie «Historial» visible sin desplazar; estados y botones leídos («Activa», «Obtenida», interruptor activado/desactivado) |
| W13 | ~~Retirada en la Fase 14~~ (no hay modo demo) | — |
| W14 | Cerrar sesión y entrar con una cuenta solo «Busco pareja» | Sin «Ranking», recompensas ni «Descubrir»; nada de la cuenta anterior |

Regresión: G1–G16 de la Fase 10 (abajo) y las baterías anteriores.

### Batería manual Fase 10 (iPhone: Safari por HTTPS y Expo Go)

**Preparación en el servidor** (con `make services` y `make api`, que aplica `0010_reputation`):
1. `SYNTHETIC_PASSWORD=<clave inventada> make connections-scenario-reset PRE_ACCEPT=Lucía`. Hugo = `mm-escenario-12@example.com`, Lucía = `mm-escenario-6@example.com`, Cupido1 = `mm-escenario-100@example.com` (votó «¡Flechazo!» a Lucía y Hugo).
2. Como Hugo, en «Para ti» → Lucía → «Me interesa» (nace el match). Escribid un mensaje desde cada lado (Fase 9). Después `make reputation-process` (o espera 1 min).

| # | Pasos | Resultado esperado |
|---|---|---|
| G1 | **Cupido1** → Perfil → «Mi actividad como Cupido» | Debajo de «Mi impacto», la tarjeta «Mi reputación · Nivel 2 de 6 · Cupido en prácticas», el mensaje «Tus recomendaciones están generando conexiones», el próximo objetivo y la insignia «Primera conexión». Sin cifras de puntuación ni porcentajes |
| G2 | Pestaña **«Ranking»** de la barra inferior (o «Mi reputación» en la tarjeta) | Sin «Atrás»; título «Ranking»; con posición, la tarjeta «Tu posición» arriba. Nivel y descripción, sello «En construcción», requisitos para «Cupido destacado» («Recomendaciones 3 de 5», «Conexiones 1 de 2», «Calidad… Pendiente» sin número), evolución y «Cómo funciona» |
| G3 | «Insignias» | Tres secciones (Calidad, Constancia, Experiencia); «Primera conexión» conseguida con fecha; el resto bloqueadas con su condición en palabras; barra solo en las de conexiones o meses |
| G4 | Activar «Aparecer en la clasificación» | Se guarda; explica qué se muestra (nombre de pila, nivel, insignias; nunca fotos ni cifras) y qué falta («Alcanza el nivel Cupido destacado», «Necesitas más recomendaciones con resultado») |
| G5 | «Clasificación» | «Aún no hay suficientes Cupidos para una clasificación justa»; botón «Actualizar» |
| G6 | Desactivar el interruptor | Se guarda al momento |
| G7 | **Hugo** → Perfil → Mis conexiones → Lucía | Bloque «¿Te pareció una buena recomendación?» con «Sí, tenía sentido» / «No mucho» y la nota de privacidad. Elegir una: queda marcada; cambiarla se permite |
| G8 | Hugo pulsa «Sí, tenía sentido» varias veces seguidas | Una sola respuesta (no se acumula); sin errores |
| G9 | Lucía en la misma conexión | Su propia pregunta, sin ver lo que respondió Hugo |
| G10 | Panel → «Restringir evaluar» (o suspender) a Cupido1; `make reputation-process` | La tarjeta dice «Tu reputación está en pausa mientras tu cuenta tenga una medida activa» y deja de aparecer en la clasificación; al levantar la medida vuelve |
| G11 | iPhone pequeño (o zoom de pantalla) | Tarjeta, «Mi reputación», insignias y clasificación legibles; botones del pie visibles sin desplazarse |
| G12 | VoiceOver en la tarjeta, requisitos e insignias | Se leen nivel, «N de M requisitos cumplidos», estado de cada requisito e insignias conseguidas o bloqueadas; el interruptor anuncia activado/desactivado |
| G13 | (Opcional, clasificación con datos) BD aparte: `docker compose exec db psql -U cupid -d postgres -c "CREATE DATABASE cupid_e2e10"`, `… -d cupid_e2e10 -c "CREATE EXTENSION postgis"`; en `apps/api`: `DATABASE_URL=postgresql+psycopg://cupid:<clave>@localhost:5432/cupid_e2e10 uv run alembic upgrade head`, el escenario con ese `DATABASE_URL`, `… uv run python ../../infra/e2e/phase10_seed.py` y arrancar la API con ese `DATABASE_URL`; dar de alta a mm-escenario-100…105 y `make reputation-ranking` | Tres primeras posiciones destacadas con monograma, nivel, sello e insignias; posiciones compartidas con el mismo número; «Tu posición» fija abajo; al tocar una fila, perfil público sin fotos. Vuelve a tu BD normal al terminar |
| G14 | Cerrar sesión y entrar con otra cuenta | Nada de la reputación anterior |
| G15 | ~~Retirada en la Fase 14~~ (no hay modo demo) | — |
| G16 | Una cuenta solo «Busco pareja» (sin Cupido) | Sin tarjeta de reputación ni pestaña «Ranking» (barra: Para ti · Mensajes · Perfil) |

Regresión: M1–M17 de la Fase 9 (arriba) y las baterías anteriores.

## Riesgos y pendientes

- **Solo emulación:** en el contenedor cloud no se han probado Safari/WebKit real, Expo Go, iOS/Android nativos, SecureStore, Tailscale (`wss://`), el teclado de iOS ni Apple/Google reales. Eso cubre las baterías N1–N22, W1–W14, G1–G16, M1–M17, S1–S24, R1–R20, V1–V21, Q1–Q21, P1–P24 y A1–A27. Sí se probaron PostgreSQL/PostGIS, la API real (E2E con reinicios) y Chromium emulado.
- **Beta cerrada (Fase 13):** **no apta todavía**. Bloqueantes: MFA administrativa (la API admin responde 503 fuera de desarrollo), moderación operativa, textos legales y plazo de B-01 sin revisión jurídica, infraestructura/SMTP/copias automáticas sin contratar. Rendimiento medido en un proceso: p95 ≈ 3 s a 100 usuarios virtuales ([infra/load/RESULTS.md](infra/load/RESULTS.md)). Matriz completa en [phases/13](docs/phases/13-hardening-beta-readiness.md).
- **Notificaciones (Fase 12):** push real **sin probar** (necesita cuenta de Expo/EAS, credenciales APNs/FCM y una *development build*; Expo Go Android no admite push remoto); una sola instancia del bucle probada; sin benchmark de volumen; «Mi impacto» se resume a las 18:00 UTC (no en la zona de cada persona); cerrar sesión sin red deja el dispositivo vivo hasta que la sesión caduca ([phases/12 §Limitaciones](docs/phases/12-notifications.md)).
- **Recompensas (Fase 11):** solo emulación (Chromium); sin benchmark de volumen; con pocos Cupidos con visibilidad, el tope semanal deja «Descubrir» vacío parte de la semana; nombres, duraciones y textos pendientes de revisión de producto y jurídica ([phases/11 §Limitaciones](docs/phases/11-rewards-and-visibility.md)).
- **Reputación (Fase 10):** coeficientes y umbrales `rep-1` calibrados solo con ejemplos y pruebas (recalibrar con datos reales); sin benchmark de volumen; detección de multicuentas sin señales de dispositivo; el alta en la clasificación aparece en la siguiente reconstrucción (≤ 60 min); revisión jurídica pendiente de la información al usuario ([phases/10 §Limitaciones](docs/phases/10-ranking-levels-badges.md)).
- **Chat:** una sola instancia de API (varias exigirán `LISTEN/NOTIFY`); historial sin virtualizar; plazo de conservación de conversaciones bloqueadas o terminadas pendiente de revisión jurídica (no se borra nada automáticamente); sin prueba de carga de sockets ([phases/09 §Limitaciones](docs/phases/09-private-chat.md)).
- **Seguridad y moderación:**
  - sin MFA administrativa;
  - auditoría no inmune a un superusuario de la BD;
  - normas y textos legales provisionales;
  - normativa con puntos «sin verificar»;
  - rendimiento medido con la máquina cargada; D-06 y D-07 corregidos pero sin volver a medir;
  - detalle en [phases/08 §Limitaciones](docs/phases/08-trust-safety-and-moderation.md).
- **Rendimiento medido, sin capacidad afirmada:** motor de emparejamiento medido de 100 a 100.000 registrados en un contenedor pequeño, con el cliente y la BD en la misma máquina ([performance.md](docs/matchmaking/performance.md)). La búsqueda en zonas muy densas y las 57 SQL por asignación son la deuda principal. Procesado de fotos: unos 0,7 s y 340 MB por foto de 12 MP.
- **Evaluaciones:** umbrales calibrados solo con simulaciones (recalibrar con datos reales); voto inmutable por la aplicación (no por la BD); límite por minuto por instancia; `top_up` ~160 ms y ~52 SQL ([phases/06 §Limitaciones](docs/phases/06-community-evaluations.md), [performance.md](docs/evaluations/performance.md)).
- **Recomendaciones y matches:** 1M sin medir y benchmark sin HTTP; topes por persona «blandos» (+1 en carreras); riesgo residual de inferencia en «Mi impacto» con muy poca actividad ([phases/07 §Limitaciones](docs/phases/07-recommendations-and-matches.md), [performance.md](docs/connections/performance.md)).
- **Motor:** la vista la declara el cliente. Las cuentas sintéticas son solo de desarrollo. Riesgos residuales en [phases/05 §Limitaciones](docs/phases/05-matchmaking-engine.md).
- **Fotos en disco local:** una sola instancia de API hasta el adaptador S3; copias sin cifrar en el propio servidor ([phases/04 §Limitaciones](docs/phases/04-profile-persistence-and-storage.md)).
- **Antes de usuarios reales:** revisión jurídica (condiciones, privacidad, consentimiento art. 9, conservación, EIPD), exportación de datos (RGPD), un equipo de moderación operativo (`pre_review`), verificación real de edad, MFA administrativa, procedimiento CSAM con autoridades, punto de contacto DSA ([RELEASE_CHECKLIST](docs/RELEASE_CHECKLIST.md)), proveedor de correo con dominio propio, CAPTCHA o atestación de app, límites de frecuencia compartidos si hay varias réplicas, licencia de las fotos de IA. **No** se afirma cumplimiento del RGPD.
- **Parche de dependencia:** `react-native-web` 0.21.4 parcheado con `patch-package` ([ADR 0012](docs/decisions/0012-recorte-como-metadatos-y-parche-de-react-native-web.md)).
- `npm audit`: 29 avisos (22 moderados en herramientas de desarrollo y 7 altos nuevos sobre versiones que ya estaban: `parse5`/`jsdom` de Jest y `css-select`/`domutils` de `react-native-svg`; clasificados en [QUALITY](docs/QUALITY.md)). Imagen Docker de la API: en el contenedor cloud solo se construye con la CA del proxy (entorno); probada así y la valida la CI.

## Documentación

[PRODUCT](docs/PRODUCT.md) (qué; §6.1 cuenta y acceso, §6.2 perfil y fotos) · [ARCHITECTURE](docs/ARCHITECTURE.md) (cómo; §7 privacidad, §8 esquema de perfiles y fotos, §9 emparejamiento, §10 evaluaciones, §11 conexiones, §12 seguridad y moderación, §13 chat, §14 reputación, §15 recompensas, §16 notificaciones) · [Seguridad y moderación](docs/trust-safety/) · [RELEASE_CHECKLIST](docs/RELEASE_CHECKLIST.md) · [Emparejamiento](docs/matchmaking/), [Evaluaciones](docs/evaluations/) y [Conexiones](docs/connections/) (simulaciones y rendimiento) · [PROJECT_TREE](docs/PROJECT_TREE.md) (dónde) · [ROADMAP](docs/ROADMAP.md) (cuándo) · [phases/](docs/phases/INDEX.md) (histórico) · [ADR](docs/decisions/README.md) (por qué) · [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md) · [QUALITY](docs/QUALITY.md) · [CHANGELOG](docs/CHANGELOG.md) · [DEMO_CATALOG](docs/DEMO_CATALOG.md) · [API](apps/api/README.md) · [Móvil](apps/mobile/README.md)
