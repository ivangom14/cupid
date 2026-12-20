# Fase 7 — Recomendaciones comunitarias, aceptación mutua y matches reales

Estado: ✅ 🧪 implementada y probada automáticamente (API real + Chromium emulado) · **pendiente de tu validación** (Safari en iPhone por HTTPS y Expo Go)
Fechas: 2026-12-19 · Rama `claude/cupii-fase-1-dev-n21oq8` (base `8e20d63`) · Commits: `1517ca0` y `150551d` (límite de la CI de la API a 30 min) · CI ✅ en `150551d`
Contrato de trabajo: [contracts/07](contracts/07-contract.md) · Decisiones: [ADR 0019](../decisions/0019-oportunidades-de-conexion-y-recomendaciones.md) (oportunidad compartida, generación, priorización, caducidad, atribución), [ADR 0020](../decisions/0020-decisiones-matches-y-conexiones.md) (decisiones, deshacer, matches, conexiones, eventos, eliminación, impacto)

## Objetivo

Completar el ciclo diferencial de cupii:
1. el algoritmo genera parejas compatibles (Fase 5);
2. la comunidad las respalda (Fase 6);
3. cada persona recibe en «Para ti» a la otra, con el origen comunitario visible, y decide en privado («Me interesa» / «Descartar»);
4. **solo la aceptación de ambas** crea, de forma atómica e idempotente, un **match** (conexión) único por pareja.

Las conexiones se consultan desde cualquier dispositivo y se pueden finalizar; los Cupidos ven su impacto agregado.

## Estado inicial verificado (2026-12-19)

- Autorización del propietario: Fase 6 «validada suficientemente».
- Rama limpia en `8e20d63`.
- GitHub Actions no consultado desde el contenedor; consta en verde hasta `53ae7ad` en la Fase 6.
- Contenedor cloud: PostgreSQL 16 + PostGIS local (arrancado a mano), sin Docker.
- **Línea base** (`make check`):
  - API **1478 passed** y 2 fallos de migración. Los fallos los causó el propio orquestador al crear `0007` mientras corría la suite; al repetirlas, 9/9;
  - app: Jest **926/926** (81 suites), lint, Prettier y `tsc` limpios.
- **Implementado de verdad antes de empezar:**
  - parejas con ciclos y respaldo `supported` (Wilson, `sup-1`);
  - `support_queries.supported_pairs()` y `contributing_evaluations()`, sin ningún consumidor;
  - «Para ti» en cuentas devolvía una lista vacía real, y el repositorio `api` rechazaba `respond`;
  - «Mis conexiones» del Perfil mostraba contadores de la demo;
  - no existía ninguna tabla de recomendaciones, decisiones ni matches.
- **Discrepancias detectadas:**
  - **ROADMAP:** numeraba la Fase 8 como «Matches y chat», la 9 como reputación y la 10 como rankings. El enunciado fija 8 = seguridad/bloqueo/denuncias/moderación, 9 = chat, 10 = reputación/rankings, 11 = recompensas y 12 = notificaciones. Se actualiza el ROADMAP.
  - **Cuenta deshabilitada:** `identity-disable` no publica en el hub de cambios, así que el índice del motor no se entera al instante. La Fase 7 no depende de eso: revalida en vivo el estado de la cuenta en cada entrega, decisión, match y foto.
  - **Ciclo nuevo:** un ciclo nuevo retiraba el respaldo de la pareja (ADR 0018). Para que no desaparezca una recomendación a mitad de la decisión, `matchmaking_pairs.recommendation_lock` congela la pareja: sin asignaciones ni ciclos nuevos mientras hay oportunidad, match o rechazo.

## Alcance

**Dentro:** bloques 7A–7E del enunciado.

**Fuera:**
- bloqueo, denuncia y moderación completos (Fase 8);
- chat (Fase 9);
- reputación y rankings (Fase 10);
- recompensas y visibilidad (Fase 11);
- notificaciones push (Fase 12);
- monetización, IA, despliegue público e infraestructura distribuida.

## Bloques

| Bloque | Contenido | Estado |
|---|---|---|
| 7A | Dominio y arquitectura: ADR 0019/0020, contrato 07, migración `0007`, modelos, reglas puras, esquemas, rutas, puertas entre módulos y revalidación | ✅ 🧪 |
| 7B | Motor: generación híbrida, distribución bilateral, priorización, caducidad, reconciliación, simulaciones (subagente A) | ✅ 🧪 |
| 7C | Decisiones, deshacer, matches, conexiones, atribución, ciclo de vida, fotos (subagente B) | ✅ 🧪 |
| 7D | App: Para ti real, pantalla de match, Mis conexiones, Mi impacto (subagente C) | ✅ 🧪 (Jest + Chromium emulado contra la API real) |
| 7E | Seguridad, E2E, escenario, rendimiento (subagente D) e integración, correcciones y documentación (orquestador) | ✅ 🧪 |

## Funcionalidades implementadas

- **Recomendación bilateral compartida:** una oportunidad por (pareja, ciclo) con dos participaciones. Cada persona ve a la otra en «Para ti» con el origen comunitario («Los Cupidos creen que podríais encajar»), sin cifras, porcentajes ni distancia.
- **Generación híbrida:**
  - el bucle periódico (con candado consultivo) recorre solo las parejas `supported` **sin bloquear** (D-06);
  - generación perezosa al abrir «Para ti»;
  - topes de 10 pendientes y 20 abiertas por persona (diferidas, nunca descartadas);
  - prioridad `rec-1` (Wilson, antigüedad, exposición).
- **Revalidación en vivo** en cada entrega, decisión, match y foto: cuentas activas, compatibilidad estricta, respaldo vigente y `can_connect`.
  - Una cuenta **inactiva** es un motivo transitorio: la oportunidad se pausa sin cerrarse (D-01).
- **Decisiones privadas** «Me interesa» / «Descartar», idempotentes por `operationId`. Ninguna respuesta, orden ni cierre revela lo que hizo la otra persona.
- **Deshacer** en «Para ti»:
  - la última decisión, durante 10 min;
  - retirar el interés en cualquier momento;
  - una recuperación de un descarte;
  - un máximo de 3 reversiones.
  - Cupido sigue sin deshacer.
- **Caducidad** a los 14 días (21 con `small-community`). Memoria de rechazo: una pareja descartada no se vuelve a proponer.
- **Match atómico e idempotente:** nace en la transacción de la segunda aceptación, con `UNIQUE(account_low, account_high)` para siempre. `recommendation_lock` saca la pareja de Cupido y de nuevos ciclos.
- **Conexiones:**
  - lista y detalle;
  - celebración «¡Habéis conectado!» una vez por persona (no por dispositivo);
  - «Finalizar conexión» unilateral, sin decir quién la finalizó;
  - estados `active | ended | unavailable | restricted`;
  - `authorize_match` preparado para el chat (Fase 9).
- **Atribución `attr-1`** (`connection_evidence` → votos válidos) y **«Mi impacto»** del Cupido, solo con agregados.
- **Ciclo de vida:**
  - eliminación de cuenta ⇒ match `unavailable` y borrado de lo no emparejado;
  - retirada del consentimiento ⇒ matches `ended` (`consent_withdrawn`).
- **Fotos firmadas** `/media/connections/…` con clave propia y comprobación en BD en cada petición.
- **Outbox mínima** `connection_events` (solo ids) y herramientas de operador: `generate`, `expire`, `stats`, `reconcile [--fix]`, `purge`.
- **Desarrollo:** simulación, escenario del iPhone, semilla, limpieza (solo sintéticas), E2E y benchmark. Ninguna herramienta inserta matches: todo pasa por los servicios reales.

## Módulos y archivos relevantes

- **API:**
  - `apps/api/src/cupid_api/modules/connections/` (domain, application, infrastructure, presentation, bootstrap, cli);
  - `matchmaking/application/connection_hooks.py`;
  - `evaluations/application/support_queries.py` (`cycle_support`, `supported_pairs[_of]`, `cupid_supported_pairs`, `only_unlocked`);
  - `matchmaking/application/assignment.py` y `evaluations/application/cycles.py` (ignoran las parejas bloqueadas);
  - `core/config.py` (`connections_policy_preset`, `connection_media_signing_key`);
  - migración `0007_connections`.
- **Desarrollo y pruebas:**
  - `devtools/connections/` (simulate, scenario, seed, clean, bench);
  - `tests/connections/`, `tests/security/phase7/`, `tests/devtools/test_connections_simulate.py`;
  - `infra/e2e/phase7_connections.py`.
- **App:**
  - `src/features/connections/` (MatchMoment, ConnectionsScreen, ConnectionDetailScreen, ImpactCard, ConnectionsSummary, decisionQueue, hooks, useCelebration);
  - `src/features/recommendations/` (Para ti real);
  - `src/data/api/apiConnectionsRepository.ts`;
  - `src/domain/connections.ts`;
  - rutas `src/app/connections/`.
- **Documentación:**
  - ADR 0019 y 0020;
  - contrato 07 e informes A–D;
  - `docs/connections/simulations.md` y `performance.md`.

## Modelo de datos (migración `0007_connections`)

| Tabla | Contenido | Garantías |
|---|---|---|
| `connection_opportunities` | Una por (pareja, ciclo): estado `open/matched/closed`, `close_reason`, `invalid_reason`, `expires_at`, política, instantánea de respaldo | Índice único parcial: una sola abierta por pareja de personas; `account_low < account_high` |
| `connection_participants` | Dos por oportunidad; su id es el identificador público de la recomendación. Estado `pending/interested/declined`, `decided_at`, vistas, reversiones, recuperación, celebración | UNIQUE (oportunidad, cuenta) |
| `matches` | `active/ended/unavailable/restricted`, `end_reason`, `ended_by` (interno), `rules_version` | **UNIQUE (account_low, account_high)** para siempre; sin autoemparejamiento |
| `connection_evidence` | Atribución: oportunidad → votos válidos del ciclo (Cupido, decisión) | Se borra con la cuenta del Cupido |
| `connection_operations` | Idempotencia de decisiones y reversiones (`operationId` por cuenta) | Retención de 30 días (`purge`) |
| `connection_events` | Outbox: `recommendation_created`, `decision_recorded`, `match_created`, `match_ended`… (solo ids) | Retención de 30 días |
| `matchmaking_pairs.recommendation_lock` | `recommended / matched / declined` | CHECK; congela la pareja |

- Orden de bloqueo: oportunidad → participaciones → match → pareja.
- Verificado:
  - instalación limpia: la suite crea el esquema con `alembic upgrade head`;
  - actualización desde `0006` con datos (parejas, asignaciones, ciclo): `tests/connections/test_migration.py`. Conserva los datos, deja `recommendation_lock` nulo, el CHECK rechaza valores inválidos y el downgrade conserva parejas y asignaciones;
  - ida y vuelta general: `tests/test_migrations.py`;
  - downgrade y re-upgrade en una BD aparte;
  - `alembic check` sin deriva.

## Endpoints (`/api/v1`, identidad solo del token)

| Método y ruta | Uso |
|---|---|
| `GET /recommendations` | Feed «Para ti» (cursor, `limit` ≤ 10) con `eligibility` (`ok`, `not_seeking`, `profile_incomplete`, `consent_required`) |
| `GET /recommendations/{id}` | Detalle de una recomendación propia (404 ajena = inexistente) |
| `POST /recommendations/{id}/decision` | `{decision, operationId}` → recibo (201 nueva, 200 réplica; `matchId` solo si crea el match) |
| `POST /recommendations/{id}/undo` · `/withdraw` · `/recover` | Reversiones `{operationId}` |
| `POST /recommendations/{id}/view` | Vista (métrica; nunca se revela) |
| `GET /matches` · `GET /matches/{id}` | Mis conexiones (cursor) y detalle |
| `POST /matches/{id}/celebrated` · `POST /matches/{id}/end` | Celebración vista (204) y finalizar (idempotente) |
| `GET /cupid/impact` | «Mi impacto» (solo agregados; requiere modo Cupido) |
| `GET /media/connections/{recommendations\|matches}/{handle}/{side}/{pos}/{variant}` | Fotos firmadas de la otra persona |

Errores `problem+json`:
- `recommendation_not_found` (404);
- `recommendation_expired` y `recommendation_unavailable` (410);
- `decision_conflict`, `undo_not_allowed`, `already_matched` con `matchId`, y `operation_id_reused` (409);
- `rate_limited` (429).

## Estrategias

- **Generación:** el estado `supported` persistido es el registro duradero. El bucle (60 s) y la vía perezosa llaman a la misma `generate_one`, que revalida bajo bloqueo. `reconcile --fix` recupera lo que falte.
- **Priorización (`rec-1`):** cota inferior de Wilson del respaldo, antigüedad y menor exposición de las dos personas. Nunca depende de lo que haya decidido la otra persona.
- **Caducidad:** 7, 14 y 30 días simulados; se elige 14 (ADR 0019).

## Simulaciones (hipótesis sintéticas, no previsiones)

Detalle en [docs/connections/simulations.md](../connections/simulations.md). Parámetros: 84 días, 300 personas, 60 Cupidos y 3 semillas.

- 327 de 1.544 parejas respaldadas generan 327 oportunidades y 53 matches:
  - 16,3 % de las oportunidades;
  - 17,6 matches por cada 100 personas;
  - el 28,8 % de las personas consigue algún match.
- Por duración de la recomendación: 7 / 14 / 30 días → 35 / 53 / 75 matches.
- Los topes de 5, 10 o 20 apenas cambian el resultado; solo actúan en comunidades densas.
- Con 15 Cupidos, `sup-1` no respalda nada; `small-community` respalda 261 parejas.
- Recomendaciones por persona: p90 4, máximo 7, Gini 0,36.

## Rendimiento (real, `cupid_bench7`; 4 vCPU, 16 GB, un proceso cliente, sin HTTP)

Detalle en [docs/connections/performance.md](../connections/performance.md). p50/p95 en ms, de 1k a 100k oportunidades:
- feed: 35/41 → 51/57;
- decisión nueva: 15/20 → 21/27;
- creación del match: 19/24 → 29/39;
- lista de matches: 10/13 → 13/17;
- «Mi impacto»: 11/14 → 15/19.

Concurrencia: 60 parejas con dos aceptaciones simultáneas por tamaño, 0 matches duplicados. EXPLAIN de todas las consultas por debajo de 0,25 ms y sin `Seq Scan` grandes. **1M no se ha ejecutado.**

D-06: con 100.300 parejas (86.215 bloqueadas) la pasada completa recorría todas: 47 s en la ejecución de D y 37,3 s al repetirla. Ahora las omite en SQL: **5,5–6,0 s**, con 14.085 parejas recorridas ([performance.md](../connections/performance.md)). El benchmark completo no se repitió tras la corrección.

## Pruebas ejecutadas y resultados reales

| Qué | Tipo | Resultado |
|---|---|---|
| `make check` (Ruff, format, mypy `src tests`, pytest completo, contratos, ESLint, Prettier, tsc, Jest) | Automatizado | **Salida 0.** API **1770 passed** (19 min 17 s). App **998/998** (87 suites). Contratos al día. Después se añadieron 3 pruebas de migración (`tests/connections/test_migration.py`), ejecutadas aparte: 4/4 con `tests/test_migrations.py` |
| Ajuste posterior de la app (texto de la Fase 6 y el icono de «Mis conexiones») | Automatizado | Ver el registro: Jest completo, tsc, ESLint y Prettier repetidos |
| `tests/security/phase7` (99 pruebas: BOLA, enumeración, identidad, carreras, restricciones de BD, fotos firmadas, privacidad de decisiones) | Automatizado | 99/99 (en `make check`) |
| E2E real `make connections-e2e` (uvicorn + PostgreSQL, por HTTP, incluye reinicio de uvicorn) | Automatizado | **83/83** (26 s), repetido tras las correcciones D-01/D-05/D-06 |
| Escenario `connections-scenario` + reconcile/stats en `cupid_scen7` | Automatizado | Correcto; reconcile limpio |
| Export web en Chromium (iPhone 13) contra la API real con el escenario | **Emulado** | Ver el registro (aceptación mutua, celebración única, persistencia, otro dispositivo, descarte sin revelar, «Mi impacto») |
| Benchmark 1k/10k/100k | Automatizado | Ver «Rendimiento» |
| Safari en iPhone y Expo Go | **Dispositivo físico** | **No ejecutado** (pendiente de ti: batería R1–R20 del README) |

## Hallazgos de seguridad (revisión D, [informe](contracts/07-report-D.md))

| Id | Severidad | Hallazgo | Estado |
|---|---|---|---|
| D-06 | Media (rendimiento) | La generación periódica recorría todas las parejas `supported` (47 s con 100k) | **Corregido:** `supported_pairs(only_unlocked=True)` |
| D-01 | Baja | Una cuenta deshabilitada temporalmente cerraba para siempre la recomendación de la otra persona | **Corregido:** motivo transitorio `account_inactive`. Prueba actualizada y ADR 0020 §6 |
| D-05 | Baja (herramienta) | `reconcile` daba un falso positivo tras eliminar una cuenta con match | **Corregido** (también en el E2E) |
| D-04 | Informativo | La BD no impone exactamente 2 participaciones por oportunidad; lo garantiza la aplicación y lo detecta `reconcile` | Aceptado |
| D-02 | Informativo | La firma hexadecimal se compara en minúsculas (mismo MAC) | Aceptado |
| D-03 | Informativo | `recover` dentro de la ventana equivale a `undo` | Documentado en ADR 0020 §4 |

Comprobado sin fallos:
- no hay forma de crear un match directamente;
- un 410 nunca revela el rechazo ajeno;
- el orden del feed no depende de la otra persona;
- las fotos dejan de servirse al cerrarse o finalizarse.

## Instrucciones de validación

Comandos en el README («Probar la Fase 7 en tu servidor Ubuntu») y batería manual **R1–R20**.

## Limitaciones

- Safari y Expo Go no se han probado en el contenedor: WebKit no está instalado y no hay dispositivo.
- 1M no se ha medido.
- El benchmark no incluye HTTP.
- Los límites por minuto no tienen prueba específica.
- Los topes por persona son «blandos»: en carreras se pueden superar en 1.
- Un Cupido con muy poca actividad podría deducir del contador de «Mi impacto» que una pareja concreta conectó. Es un riesgo residual documentado en ADR 0020 §10.
- Una cuenta inactiva pausa la recomendación de la otra persona, que deja de verla sin explicación mientras dura la pausa. Es neutro: no revela el motivo.
- Textos legales provisionales; la revisión jurídica sigue pendiente.

## Deuda técnica (clasificada)

| Prioridad | Deuda |
|---|---|
| Media | Índice parcial para `supported_pairs(only_unlocked)` si las parejas respaldadas sin bloquear crecen mucho (hoy el filtro se aplica en SQL sobre el índice existente) |
| Media | La fábrica de pruebas de B inserta oportunidades equivalentes a la generación; migrarla a `generation.generate_one` |
| Baja | `cycles.py` usa su vista local de bloqueos; unificarla con `PAIRS_VIEW` |
| Baja | Prueba específica de los límites por minuto de decisiones |
| Baja | Aviso de Jest «worker process has failed to exit gracefully» (temporizadores; ya existía) |
| Baja | Propuesta de demo con `MatchMoment` (opcional, no hecha) |

## Impacto sobre fases posteriores

- **Fase 8 (seguridad y moderación):** bloqueos, denuncias y suspensiones se añaden en `connections/application/safety.can_connect` y en `authorize_match`. Un bloqueo cierra y nunca se recupera.
- **Fase 9 (chat):** solo a través de `authorize_match`; el estado `restricted` ya existe.
- **Fase 12 (notificaciones):** consumir `connection_events`.

## Registro progresivo

- **2026-12-19 · 7A.**
  - Contexto recuperado: README, CLAUDE, INDEX, fase 6, ROADMAP y código de `matchmaking`, `evaluations`, `identity` y «Para ti».
  - Línea base ejecutada.
  - Diseño (ADR 0019 y 0020):
    - **oportunidad compartida** con dos participaciones; el id de la participación es el identificador público de cada persona;
    - **generación híbrida**: el estado `supported` es el registro duradero; distribución por bucle con candado y generación perezosa al abrir «Para ti»; reconciliación;
    - **match** en la transacción de la segunda aceptación, con `UNIQUE (account_low, account_high)`;
    - **deshacer** solo de la última decisión en 10 min, retirada de interés en cualquier momento, una recuperación; **memoria de rechazo**; caducidad de 14 días;
    - **atribución** por referencias a votos válidos;
    - **outbox** mínima.
  - Esqueleto escrito y verificado:
    - migración `0007`: upgrade, `alembic check` sin deriva, downgrade y re-upgrade en una base aparte;
    - Ruff y mypy limpios (204 ficheros);
    - `make contracts` con las rutas nuevas.
- **2026-12-19 · 7B/7C/7D lanzados.** Subagentes Sonnet en paralelo con archivos exclusivos (contrato §8): A (motor), B (decisiones, matches, atribución, ciclo de vida, fotos) y C (móvil). Mientras tanto, el orquestador actualiza el ROADMAP (numeración 8–14 confirmada), PRODUCT (R-REC-1…4, R-CONN-1, R-IMPACT-1) y ARCHITECTURE (§4 y §11).
- **2026-12-19 · 7B/7C/7D integrados.**
  - Informes: [A](contracts/07-report-A.md), [B](contracts/07-report-B.md) y [C](contracts/07-report-C.md).
  - Revisión del orquestador de la creación del match (`decisions.py`) y de la privacidad del feed (`feed.py`): sin cambios.
  - Integración: Ruff y mypy limpios; `tests/connections` 191 passed.
  - Ajuste: la prueba de la Fase 6 que enumera las rutas de Cupido incluye ahora `GET /cupid/impact`.
  - Incidencia de pruebas: el subagente D ejecutó dos veces pytest sobre `cupid_test` mientras corría la suite completa, lo que provocó deadlocks de `TRUNCATE` y 21 fallos espurios. Al repetirlo en solitario: 211/211.
- **2026-12-19 · 7E: revisión D e integración final.** Informe [D](contracts/07-report-D.md): 99 pruebas adversarias, escenario, E2E y benchmark.
  - Correcciones del orquestador:
    - **D-06:** `supported_pairs(only_unlocked=True)` en la pasada periódica;
    - **D-01:** `account_inactive` transitorio en `revalidation`/`feed`; prueba reescrita y ADR 0020 §6;
    - **D-05:** `reconcile` acepta oportunidades `matched` cuya cuenta se eliminó; E2E actualizado;
    - ADR 0020 §4: `recover` dentro de la ventana equivale a `undo`.
  - mypy sobre `tests`: 16 errores de tipos en las pruebas de A, B y D, corregidos sin cambiar lo que comprueban.
  - `make check`: **salida 0**, API 1770 passed y app 998/998.
  - `make connections-e2e`: 83/83 tras las correcciones.
  - **Chromium emulado** (export web, iPhone 13, API real sobre `cupid_scen7` con `connections-scenario-reset PRE_ACCEPT=Lucía`): **25/25**.
    - Hugo ve a Lucía sin cifras ni distancia; una sola decisión crea el match y aparece «¡Habéis conectado!»; `celebrated` 204.
    - Detalle con «Finalizar conexión». Mis conexiones persiste tras recargar, sin repetir la celebración.
    - Lucía ve la celebración una vez. Otro contexto de Hugo ve la conexión.
    - Diego descarta y Nuria sigue viendo a Diego; cuando ella acepta, no hay match.
    - «Mi impacto» de Cupido1 («Has contribuido a 1 conexión») sin nombres.
    - A 320×568, los pies de «Para ti» y del match son visibles.
    - En BD, 1 match y `reconcile` limpio.
  - La primera pasada destapó dos detalles visuales, ya corregidos (Jest 998/998, lint, tsc y Prettier limpios):
    - el texto provisional de la Fase 6 («Cuando haya parejas que se conozcan…») contradecía «Mi impacto»;
    - un icono de corazón en «Mis conexiones», que ahora es `link-outline`.
  - D-06 medido sobre el volumen de 100k: la pasada de generación baja de 37,3 s a 5,5–6,0 s.
  - Prueba nueva de migración desde `0006` con datos (`tests/connections/test_migration.py`): 3 pruebas, que pasan junto con `tests/test_migrations.py` (4/4).
  - Documentación: README (estado y batería R1–R20; V1–V21 pasa al anexo de phases/06), CLAUDE.md, INDEX, ROADMAP, PROJECT_TREE, ARCHITECTURE §11, DESIGN_SYSTEM §7.2, QUALITY y CHANGELOG.

## Pendiente

- Tu validación en el iPhone (Safari por HTTPS y Expo Go), con la batería R1–R20 del README.
- Tu autorización para el commit y el push (y luego la CI de GitHub).
- No empezar la Fase 8 hasta tu validación.

## Anexo — Batería manual R1–R20 (iPhone: Safari por HTTPS y Expo Go)

(Movida del README al abrir la Fase 8. Tras la Fase 8, R13 también se puede hacer con «Bloquear» en lugar de «Finalizar conexión».)

Preparación en el servidor: `SYNTHETIC_PASSWORD=<clave inventada> make connections-scenario PRE_ACCEPT=Lucía`. Usa el escenario de las Fases 5 y 6: los Cupidos votan por los servicios reales hasta respaldar Lucía+Hugo, Nuria+Diego y Sara+Marcos, y la generación real crea sus recomendaciones; Lucía ya ha pulsado «Me interesa». `make connections-scenario-show` es la vista de operador; la app nunca muestra esto. Rehacerlo: `make connections-scenario-reset PRE_ACCEPT=Lucía`. Las cuentas son `mm-escenario-<n>@example.com` (las imprime el escenario).

| # | Pasos | Resultado esperado |
|---|---|---|
| R1 | Entrar como **Hugo** → «Para ti» | Lucía, con «Los Cupidos creen que podríais encajar»; nombre, edad y municipio; sin porcentajes, distancia ni apellidos; sin «Enviar mensaje» |
| R2 | Pulsar **Me interesa** | «¡Habéis conectado!» con las dos fotos (Lucía ya estaba interesada); «Ver conexión» y «Seguir descubriendo» |
| R3 | «Ver conexión» | Detalle de Lucía con su perfil público, «El chat llegará pronto» (sin botón) y «Finalizar conexión» |
| R4 | Cerrar del todo Safari/Expo Go y reabrir; Perfil → Mis conexiones | Lucía sigue ahí; la celebración **no** se repite |
| R5 | Entrar como **Lucía** (otro dispositivo o tras cerrar sesión) | Ve «¡Habéis conectado!» una sola vez al abrir; al recargar ya no sale; Lucía en Mis conexiones |
| R6 | Entrar con Hugo en Safari **y** en Expo Go a la vez | La misma conexión en los dos; ninguna celebración repetida |
| R7 | Entrar como **Diego** → «Para ti» → **Descartar** a Nuria | La tarjeta pasa a «Revisadas»; aviso con «Deshacer» durante un rato |
| R8 | Entrar como **Nuria** | Sigue viendo a Diego igual que antes (nada revela el descarte); «Me interesa» ⇒ «Le avisaremos si también le interesas», **sin** match |
| R9 | Como Diego, en Revisadas: «Recuperar» a Nuria y después «Me interesa» | Ahora sí: «¡Habéis conectado!» (Nuria ya estaba interesada) |
| R10 | Como **Sara**: «Me interesa» a Marcos y, al momento, «Deshacer» | Vuelve a «Nuevas»; en Revisadas, con una aceptación, aparece «Retirar interés» |
| R11 | Doble toque muy rápido en «Me interesa» (Marcos con Sara) | Una sola decisión (`make connections-stats`: sin duplicados) |
| R12 | Modo avión, «Me interesa», esperar unos 6 s, quitarlo y «Reintentar» | La tarjeta vuelve con el aviso; al reintentar se guarda una sola vez |
| R13 | Hugo → Mis conexiones → Lucía → «Finalizar conexión» → confirmar | Desaparece de Mis conexiones de los dos; nada dice quién la finalizó y sus fotos dejan de servirse; la pareja no vuelve a proponerse |
| R14 | Entrar como **Cupido1** → Perfil | «Has contribuido a N conexiones», parejas respaldadas y recomendaciones; sin nombres, parejas ni porcentajes |
| R15 | `make matchmaking-scenario-seeking-off WHO=Marcos` y Sara abre «Para ti» | Marcos ya no aparece (sin explicar por qué); después `-seeking-on WHO=Marcos` |
| R16 | Como **Nuria** (conectada con Diego en R9): Perfil → Privacidad → retirar el consentimiento de datos sensibles | Su conexión se finaliza (desaparece para los dos); «Para ti» le indica que no está buscando pareja, sin recomendaciones |
| R17 | Reiniciar la API (Ctrl+C y `make api`) y `docker compose restart db` | Conexiones, decisiones y celebraciones iguales; `make connections-reconcile` limpio |
| R18 | iPhone pequeño o Safari con zoom: «Para ti» y la pantalla de match | Los botones del pie se ven sin desplazarse |
| R19 | «Probar la demo sin cuenta» → «Para ti» | La demo de siempre (etiquetada «Demo»); no llama a la API de recomendaciones |
| R20 | `make connections-clean` y después `CONFIRM=yes` | El simulacro no borra nada; con `CONFIRM=yes` solo las conexiones entre cuentas sintéticas del escenario; tus cuentas siguen |

Regresión:
- V1–V21 de la Fase 6 ([anexo de phases/06](docs/phases/06-community-evaluations.md)); V15 cambia: Lucía ya ve recomendaciones reales;
- Q1–Q21 de la Fase 5 ([anexo de phases/05](docs/phases/05-matchmaking-engine.md));
- P1–P24 de la Fase 4 y A1–A27 de la Fase 3.

Anota el número, el dispositivo (modelo, iOS) y el navegador si algo falla.
