# Fase 5 — Motor de emparejamiento y generación de parejas candidatas

Estado: ✅ validada «suficientemente» por el propietario al autorizar la Fase 6 (2026-12-12; no consta el registro individual de Q1–Q21)
Fechas: 2026-12-11 → 2026-12-12 · Rama `claude/cupii-fase-1-dev-n21oq8` (base `8b4d865`) · Commits: `2c9f91e` (autorizado por el propietario el 2026-12-12; CI de GitHub ✅)
Contrato de trabajo: [contracts/05](contracts/05-contract.md) · Decisión: [ADR 0016](../decisions/0016-motor-de-emparejamiento-hibrido-acotado.md)

## Objetivo

Generar parejas candidatas reales entre personas que buscan pareja (compatibilidad **recíproca** y estricta de género, edad y distancia) y asignarlas a Cupidos de forma acotada, equilibrada, segura y explicable, con la app conectada al backend. Sin votos reales (Fase 6), recomendaciones ni matches (Fase 7).

## Estado inicial verificado (2026-12-11)

- Rama `claude/cupii-fase-1-dev-n21oq8`, árbol limpio, último commit `8b4d865` (Fase 4: no pedir roles con requisitos pendientes). CI de GitHub Actions: `8b4d865` ✅ y `ee5c87b` ✅ (`3e98ecc` cancelada por el *push* siguiente).
- Línea base real (`make check`, salida 0): API **926 passed**, contratos al día, app **837/837** (76 suites). Entorno: contenedor cloud, PostgreSQL 16 + PostGIS local (4 CPU, 15 GB RAM); Docker no disponible en este contenedor.
- **Fase 4:** el propietario la valida de forma suficiente al autorizar la Fase 5 (2026-12-11); no consta el registro individual de P1–P24.
- **Implementado de verdad antes de empezar:** perfiles, roles, preferencias (límites estrictos), municipios con `geography` + GiST, fotos con URL firmadas, elegibilidad calculada (`compute_eligibility`), proyecciones `to_cupid_view`/`to_recipient_view`, consentimiento `sensitive_profile_data`, oyentes de ciclo de vida de `identity`. **No existía** ningún código de emparejamiento: Cupido y «Para ti» mostraban estados vacíos en cuentas; las parejas, chispas y evaluaciones eran solo de la demo.
- **Discrepancias detectadas:** ARCHITECTURE §4 describía la asignación como «cola de trabajo con `SKIP LOCKED`»: se sustituye por reservas temporales por Cupido (varios Cupidos deben poder evaluar la misma pareja). `ProfileService` no publicaba cambios hacia otros módulos (solo `identity` tenía oyentes): se añade un hub de cambios. La deshabilitación por CLI no notifica a ningún módulo.

## Alcance

Dentro: bloques 5A–5E. Fuera: votos reales, agregación, umbrales comunitarios, «Para ti» real, aceptación mutua, matches, chat, rankings, reputación, niveles, insignias, recompensas, *boosts*, notificaciones, monetización, IA, despliegue público e infraestructura distribuida.

## Dependencias

Fase 4 (perfiles, preferencias, municipios, fotos, elegibilidad, oyentes de ciclo de vida), Fase 3 (identidad, `require_ready_account`, consentimientos, límites de frecuencia), Fase 2E (preferencias como límites, sin intenciones).

## Bloques

| Bloque | Contenido | Criterios de aceptación | Estado |
|---|---|---|---|
| 5A | Diseño: ADR 0016, contrato, esquemas y rutas (OpenAPI → TS), tipos de dominio, reparto | Contratos generados; contrato de subagentes | ✅ |
| 5B | Generación: índice de candidatos, consulta acotada PostGIS, persistencia, invalidación, concurrencia | Recíproco siempre; EXPLAIN real; pruebas con PostgreSQL | 🧪 |
| 5C | Asignación a Cupidos: reservas, límites, exposición, API, media ligada a la asignación | Sin duplicados ni autoevaluación; privacidad | 🧪 |
| 5D | Integración móvil: repositorio real, baraja de cuentas, precarga, estados, sin votos | Jest; sin mock en cuentas; demo intacta | 🧪 (Chromium emulado) |
| 5E | Datos sintéticos, simulaciones, rendimiento, seguridad, documentación | Informes reales; hallazgos corregidos | 🧪 |

🧪 = implementado y probado de forma automatizada y emulada; **pendiente de tu validación en el iPhone** (batería Q1–Q21).

## Decisiones (resumen; detalle en el [ADR 0016](../decisions/0016-motor-de-emparejamiento-hibrido-acotado.md))

- **Generación híbrida acotada.** Se comparó con dos alternativas: generar al vuelo en cada petición y un lote periódico de todos contra todos. Se eligió una combinación de tres mecanismos:
  - un bucle en la API cada 60 s (`MATCHMAKING_GENERATION_INTERVAL_SECONDS`);
  - la CLI `make matchmaking-generate`;
  - una reposición **bajo demanda y acotada** (`on_demand_seeds=10`) cuando un Cupido pide parejas y no quedan.

  Un solo generador a la vez, con `pg_try_advisory_xact_lock`: la reposición bajo demanda nunca espera a otro generador.
- **Nunca todos contra todos.**
  - Cada pasada procesa como mucho `seeds_per_run=200` «semillas»: las personas con menos parejas activas y la siembra más antigua.
  - Para cada semilla, **una** consulta SQL recíproca examina como mucho `scan_budget_rows=400` filas, con un cursor rotatorio, y se quedan `pairs_per_seed=6`.
  - Nadie pasa de `max_active_pairs_per_person=30` parejas activas.
- **Compatibilidad recíproca y estricta** en un único predicado SQL (`infrastructure/search.py`), equivalente al dominio (`check_pair`):
  - géneros en ambos sentidos; `anyGender` explícito; una lista vacía no encaja con nadie;
  - edad calculada con la fecha de nacimiento, con la ventana de fechas en Python (`birth_date_window`: cumpleaños y 29 de febrero);
  - distancia `ST_DWithin` sobre `geography` con el **mínimo** de los dos límites.

  Nunca se relaja una restricción. Toda entrega revalida en vivo.
- **Índice interno `matchmaking_candidates`.**
  - Contiene datos sensibles (género, preferencias, fecha de nacimiento, ubicación del municipio) y nunca sale de la API.
  - Se sincroniza **en la misma transacción** mediante el hub `core.account_changes`: profiles y photos publican, matchmaking escucha, y nadie importa `matchmaking`.
  - También lo sincronizan los oyentes del ciclo de vida de identity, y `reconcile` recoge lo que se escape.
  - Se borra con la cuenta y con la retirada del consentimiento.
- **Pareja canónica.**
  - `account_low < account_high`, con `UNIQUE`; idempotente (`ON CONFLICT`).
  - Estados `active` e `invalidated`, con `revision` y motivo; invalidación **dirigida** a las parejas de la persona que cambia.
  - Reactivación si vuelve a encajar.
- **Asignaciones temporales.**
  - Reservas por Cupido con TTL de 30 min (`assigned → viewed`; caducan o se sueltan); `UNIQUE (pair_id, cupid_account_id)`.
  - Como mucho 3 abiertas por Cupido; topes por pareja (12) y por persona y periodo (150 en 7 días) con `UPDATE … WHERE count < cap RETURNING`.
  - Un Cupido nunca recibe su propia pareja ni a la misma persona dos veces en un lote. Bloqueo por Cupido `pg_advisory_xact_lock(50_002, …)`.
  - No se usa `SKIP LOCKED`: varios Cupidos deben poder evaluar la misma pareja. El estado `completed` queda reservado para la Fase 6 (`authorize_assignment`).
- **Selección.**
  - Una ventana de `selection_window=200` parejas, en orden de índice (`assigned_count`, `score DESC`), pasa por `rank_for_cupid`.
  - Prioridades, en orden: personas por debajo del objetivo de vistas (5 por periodo, objetivo blando que nunca relaja nada), menor exposición, perfiles nuevos (7 días), menos asignaciones, mayor afinidad y desempate determinista por sha256.
  - La ventana pasó de 60 a 200 por la simulación de D1: el porcentaje de personas vistas subió del 67,4 % al 76,1 % y el de perfiles nuevos vistos, del 60,3 % al 71,6 %. Cuesta unos 8 ms más por petición (medido).
- **Afinidad `aff-1`, interna y versionada.**
  - Fórmula: `round(1000·Σw·v/Σw)` solo sobre los componentes conocidos en ambos lados.
  - Pesos: intereses 0,40, estilo de vida 0,20, rasgos 0,15, proximidad 0,25.
  - Solapamiento suavizado `min(1, comunes/(min(len)+1))`; proximidad `1 − d/min(límites)`.
  - **No usa** fotos, nombres, edad, género ni características protegidas. Nunca se muestra como porcentaje.
- **Mezcla de cubetas** (estrategia C, recomendada por la simulación): afinidad 35 %, moderada 15 %, exploración 25 % (determinista por sha256) y exposición 25 %. Una exploración de 0,4 empeora la equidad.
- **Chispas** solo con datos reales en común: intereses, estilo de vida, rasgos y «cerca» (≤ 10 km, sin mostrar la distancia). Sin datos en común, la lista va vacía y la app muestra «Dos formas diferentes de ver la vida. ¿Crees que podrían encajar?».
- **Fotos de terceros.**
  - Solo por `/media/assignments/{id}/{slot}/{position}/{variant}?exp&sig`, con HMAC y una clave derivada distinta de `/media/photos`.
  - La firma liga la asignación, el hueco y el id de foto. Caduca en 15 min o antes si se cierra la asignación.
  - Comprobación en la BD: asignación abierta, foto `ready`, cuentas activas del miembro **y** del Cupido.
- **Sin votos en cuentas.** El control «Ver otra pareja · prueba, no cuenta» (`preview-skip`) existe solo en desarrollo y pruebas. Activarlo en producción hace fallar el arranque, y la API responde 403 en producción.
- **Exposición** por persona y periodo: se distinguen *generada* (pareja activa), *asignada*, *entregada*, *vista* (`POST …/view`, idempotente) y *evaluada* (Fase 6).
- **Cuentas sintéticas** solo con `devtools/matchmaking`, marcadas en `dev_synthetic_accounts`. En producción quedan fuera del índice.

## Registro progresivo

- **2026-12-11 · 5A.** Contexto recuperado (README, CLAUDE, INDEX, fases 2E/3/4, ARCHITECTURE, ADR 0011/0014/0015, código de `profiles`, `photos`, `identity` y Cupido móvil). Línea base 926 + 837. ADR 0016 (comparación A/B/C, decisión híbrida acotada). Contrato [05](contracts/05-contract.md). Módulo `modules/matchmaking/` con `domain/model.py`, `presentation/{schemas,routers}.py` (firmas), rutas registradas y `make contracts`. Subagentes A (dominio), B (persistencia/API) y C (móvil) lanzados en paralelo.
- **2026-12-11 · 5B/5C (subagente B).** Migración `0005_matchmaking`, índice de candidatos y su sincronización (hub `core.account_changes`, oyentes de identity, `reconcile`), búsqueda SQL recíproca, generación, asignación, servicio de medios ligado a la asignación, CLI (`generate|stats|reconcile|expire`) y rutas reales. Desviaciones aceptadas: `GET /cupid/assignments` también revalida, y la reactivación ocurre también al refrescar. EXPLAIN real con 5.000 candidatos: búsqueda de 1,15 a 6,1 ms por GiST y antijoin, sin *seq scan*.
- **2026-12-11 · 5A dominio (subagente A).** Compatibilidad, afinidad `aff-1`, selección, exposición y chispas, con 84 pruebas de dominio. Incluye casos frontera: cumpleaños, 29 de febrero, límite exacto de distancia, `anyGender` y lista vacía.
- **2026-12-11 · 5D (subagente C).** Repositorio `apiCupidRepository`, `useAssignmentDeck` (precarga de la siguiente pareja, renovación de URL), `AssignmentScreen` con todos sus estados, chispas del servidor y estado vacío con el texto pedido. La demo no cambia.
- **2026-12-11 · 5E simulaciones (D1).** Informe [simulations.md](../matchmaking/simulations.md): estrategias A, B y C, de 10 a 5.000 candidatos, siempre con 0 duplicados, 0 autoemparejamientos y 0 violaciones. Recomendaciones aplicadas: ventana 200 y exploración 0,25.
- **2026-12-11 · 5E seguridad (D3).** 4 hallazgos corregidos y 16 pruebas adversariales ([informe D3](contracts/05-report-D3.md)).
- **2026-12-11 · Orquestador.** Añadida la prueba del caso D del enunciado (pareja sin intereses comunes ⇒ chispas vacías); `selection_window` 60 → 200.
- **2026-12-12 · Validación final.** `make check` en verde (1161 + 869), E2E 33/33, Chromium emulado, export web y Expo Doctor (19/20). Corregido el orden inestable de las asignaciones (prueba de regresión).
- **2026-12-11/12 · 5E datos sintéticos, escenario, E2E y rendimiento (D2 + orquestador).** D2 se detuvo por un límite de uso y el orquestador terminó su trabajo ([informe D2](contracts/05-report-D2.md)). El benchmark destapó una clave foránea sin índice de la Fase 4 (`profile_photos.replaces_photo_id`), que hacía el borrado de cuentas O(fotos²); se corrigió con un índice parcial en la 0005. Rendimiento real de 100 a 10.000 registrados, más la tanda de 100.000: [performance.md](../matchmaking/performance.md).

## Funcionalidades implementadas

**API (`/api/v1`; identidad solo del token, con `require_ready_account` más el rol de Cupido activo):**

| Método y ruta | Qué hace | Errores |
|---|---|---|
| `GET /cupid/assignments` | Asignaciones abiertas del Cupido, revalidadas en vivo; incluye `previewNavigation` y `maxOpen` | 403 `cupid_role_required` |
| `POST /cupid/assignments` `{want: 1..5}` | Completa hasta `min(want, 3)` asignaciones abiertas (idempotente: no crea si ya hay); si no queda nada, reposición acotada bajo demanda; `exhausted` si no hay más | 403, 422, 429 (20/min) |
| `GET /cupid/assignments/{id}` | Una asignación propia, revalidada | 404 (ajena o desconocida, idéntico), 410 `assignment_expired` o `assignment_unavailable` |
| `POST /cupid/assignments/{id}/view` | Confirma la vista una sola vez (exposición «vista») | 404, 410 |
| `POST /cupid/assignments/{id}/preview-skip` | **Solo pruebas**: suelta la asignación sin evaluarla (devuelve la plaza) | 403 `preview_navigation_disabled` (producción), 404, 410 |
| `GET /media/assignments/{id}/{slot}/{position}/{variant}?exp&sig` | Foto de un miembro, por URL firmada ligada a la asignación abierta | 404 idéntico ante cualquier fallo |

**Respuesta (`CupidAssignment`):** `id`, `status` (`assigned`/`viewed`), fechas, `first`/`second` (`PairMember`: nombre de pila, edad, municipio, bio, intereses, estilo de vida, rasgos, preguntas, fotos con encuadre), `sparks` y `mediaExpiresAt`. **Nunca** incluye ids de cuenta o foto, apellidos, fecha de nacimiento, género, preferencias, distancia, coordenadas, puntuación, cubeta ni exposición; hay una prueba de lista blanca de claves.

**App (cuentas):**
- La pestaña Cupido usa `AssignmentScreen`, que muestra la pareja con fotos, chispas y ficha de cada persona («Personalidad»).
- Estados: cargando; disponible; sin parejas («Todavía no hay parejas disponibles para evaluar»); error con reintento; caducada o no disponible (aviso «Esta pareja ya no está disponible» y siguiente); sin rol de Cupido («Cupido no está activado en tu cuenta»); demasiadas peticiones.
- Precarga de las fotos de la siguiente pareja y renovación de URL 60 s antes de que caduquen.
- Pie de pantalla: «Las valoraciones llegarán pronto: todavía no cuentan.» y, solo si el servidor lo permite, «Ver otra pareja · prueba, no cuenta».
- No hay botones de voto en cuentas. La demo (sin cuenta) sigue igual, con sus votos locales.

**Operación:** `make matchmaking-generate | -stats | -reconcile` (CLI `cupid_api.modules.matchmaking.cli`); el bucle de la API también caduca asignaciones.

## Módulos y archivos relevantes

- `apps/api/src/cupid_api/modules/matchmaking/`:
  - `domain/`: `model`, `config`, `compatibility`, `affinity`, `selection`, `exposure`, `sparks`.
  - `infrastructure/`: `models`, `search`.
  - `application/`: `context`, `errors`, `sync`, `pairs`, `generation`, `assignment`, `serving`, `media`, `queries`.
  - `presentation/`: `schemas`, `routers`, `mapping`, `errors`.
  - `bootstrap.py`, `cli.py`.
- Integración con otros módulos:
  - `core/account_changes.py` (hub) y `core/config.py`;
  - `profiles/application/matchmaking_facts.py`;
  - `identity/application/facts.py` (`account_facts_many`);
  - `photos/application/queries.py` (consultas de fotos para matchmaking) y publicación en el hub desde profiles y photos.
- `apps/api/src/cupid_api/devtools/matchmaking/`: `population`, `simulate`, `common`, `seed`, `clean`, `scenario`, `bench` (solo desarrollo).
- `apps/api/migrations/versions/0005_matchmaking.py`.
- Pruebas: `tests/matchmaking/**` (dominio, sincronización, generación, asignación, API, medios, concurrencia, migración, casos), `tests/security/phase5/`, `tests/devtools/`.
- `infra/e2e/phase5_matchmaking.py` e `infra/postgres/init/02-create-bench-db.sql`.
- `apps/mobile/src/`:
  - `data/api/apiCupidRepository.ts`, `domain/assignments.ts`;
  - `features/cupid/{AssignmentScreen.tsx,useAssignmentDeck.ts}`;
  - cambios en `CupidScreen`, `PairCard`, `ProfileDetailSheet`, `domain/{types,affinity}`, `data/{repositories,api/*}`.
- Documentación: [ADR 0016](../decisions/0016-motor-de-emparejamiento-hibrido-acotado.md), [contrato 05](contracts/05-contract.md), informes A, B, C, D1, D2 y D3, [simulations.md](../matchmaking/simulations.md), [performance.md](../matchmaking/performance.md).

## Cambios en contratos de API

Nuevos esquemas: `CupidAssignment`, `CupidAssignmentBatch`, `PairMember`, `PairSlot`, `Spark`, `AssignmentPhoto(Urls)`, `MemberPrompt`, `AssignmentRequest`, `MatchmakingProblem` y `MatchmakingErrorCode`. Hay seis rutas nuevas (ver arriba). Los tipos TS se regeneraron con `make contracts`. No cambia ningún contrato existente.

## Cambios en el modelo de datos (`0005_matchmaking`)

- `matchmaking_candidates`: índice interno, una fila por persona elegible. Guarda género, géneros buscados, `any_gender`, ventana de edad, límite de distancia, fecha de nacimiento, municipio y `geography`, intereses, estilo de vida y rasgos, `joined_at`, cursor y última siembra. Lleva un GiST sobre la ubicación.
- `matchmaking_pairs`: `account_low < account_high` con `UNIQUE`. Guarda `status`, `revision`, `score`, `bucket`, versiones de fórmula y configuración, `assigned_count`, `viewed_count` y motivo de invalidación. Lleva el índice de selección `(assigned_count, score DESC) WHERE active`.
- `matchmaking_assignments`: `UNIQUE (pair_id, cupid_account_id)`, `status` (`assigned`, `viewed`, `expired`, `released`, `invalidated`, `withdrawn`; `completed` queda para la Fase 6), `pair_revision`, `expires_at`. Lleva índices parciales de asignaciones abiertas.
- `matchmaking_exposure`: `(account_id, period_start)` con `assigned` y `viewed`.
- `dev_synthetic_accounts`: marca de las cuentas sintéticas (`dataset`, `seed`).
- `ix_profile_photos_replaces_photo_id`: índice parcial de la clave foránea de la Fase 4 (hallazgo del benchmark).
- Todas las referencias a `accounts` son `ON DELETE CASCADE`. Además, la eliminación de cuenta (que deja una lápida, sin cascada) borra explícitamente lo de la persona (D3-01).

## Dependencias nuevas

Ninguna (ni Python ni npm). No hay Redis, colas, Celery, Kafka ni Kubernetes: PostgreSQL basta en todo lo medido ([ADR 0016](../decisions/0016-motor-de-emparejamiento-hibrido-acotado.md)).

## Revisión de seguridad (D3) — hallazgos y correcciones

| Id | Gravedad | Hallazgo | Corrección |
|---|---|---|---|
| D3-01 | Media | Al eliminar una cuenta quedaban sus parejas, asignaciones y exposición, con su id enlazado a terceros | `on_account_deleted` borra todo lo de la persona y recuenta las contrapartes |
| D3-02 | Baja | `/media/assignments` consultaba la BD antes de validar firmas basura | Rechazo previo, sin BD, de firmas mal formadas o caducidades fuera de ventana |
| D3-03 | Baja/media | La foto seguía sirviéndose tras deshabilitar al Cupido | Se exige también la cuenta activa del Cupido |
| D3-04 | Baja (app) | Las URL firmadas caducaban antes que la asignación | La baraja renueva 60 s antes |
| D2-01 | Rendimiento (Fase 4) | Clave foránea `replaces_photo_id` sin índice: borrado de cuentas O(fotos²) | Índice parcial en la 0005 |

Verificado sin hallazgos: BOLA y enumeración (404 idéntico), manipulación de URL de medios, lista blanca de claves y logs limpios, cuerpos inválidos, imposibilidad en producción, carreras de asignación contra invalidación, autoevaluación imposible. Riesgos residuales en el [informe D3](contracts/05-report-D3.md) (§Riesgos residuales) y en «Limitaciones».

## Simulaciones (resumen; [simulations.md](../matchmaking/simulations.md))

- Simulador en memoria con las funciones reales del dominio y poblaciones de 10 a 5.000 candidatos. Escenarios: muchos o pocos Cupidos, Madrid denso, preferencias restrictivas y nuevos perfiles.
- En todos los escenarios y estrategias hubo **0 duplicados, 0 autoemparejamientos y 0 violaciones de compatibilidad**.
- Con 1.000 candidatos:
  - **A (solo afinidad):** Gini de exposición 0,24, mediana de afinidad 506.
  - **C (mezcla):** Gini 0,35, mediana 467, perfiles nuevos vistos 100 %.

  Con demanda escasa, C reparte mejor (más personas vistas al menos una vez y más perfiles nuevos vistos). Por eso es la recomendada: sacrifica algo de afinidad media por equidad y descubrimiento.
- Pocos Cupidos (1.000 candidatos y 5 Cupidos): solo el 9–11 % de las personas llega a verse en el periodo. **La oferta de Cupidos es el límite, no el motor.**

## Rendimiento (resumen; [performance.md](../matchmaking/performance.md))

Medido en un contenedor de 4 vCPU y 15 GB, con PostgreSQL 16 local sin ajustes y el cliente en el mismo equipo; capa de aplicación, sin HTTP.

- **Búsqueda por semilla:** una sola sentencia SQL.
  - 9.012 candidatos, escenario denso: p50/p95/p99 de 19/27/90 ms.
  - Escenario disperso: 4,5/13/16 ms.
  - Escenario restrictivo: 3,7/9,6/12 ms.
  - Usa GiST y antijoin; no hay *seq scan* salvo en tablas diminutas.
- **Generación (9.012, denso):** 50,6 ms y 12,8 SQL por semilla. Una pasada completa (todas las semillas) son 375 s **reales** para el escenario denso, 134 s para el disperso y 178 s para el restrictivo; el bucle procesa 200 semillas por pasada.
- **Asignación** (`POST`, `want=3`, ventana 200): 72–76 ms p50 con **57 SQL** por llamada (deuda: agrupar).
- **Concurrencia en un solo proceso cliente:** 9–16 operaciones por segundo, con el cliente al 99 % de CPU. Con 10 peticiones simultáneas, unos 520 ms p50; con 50, unos 3 s p50. 0 errores.
- **Tamaños (9.012, denso):** pairs 58 MB con 38.812 parejas activas; candidates 12 MB.
- **100.000 registrados (89.813 candidatos, escenario denso):**
  - Búsqueda: 43/93/104 ms (p50/p95/p99), con unas 55.000 filas descartadas por filtro; es la deuda principal.
  - Generación: 96,5 ms por semilla; pasada completa **proyectada** de 8.166 s.
  - Asignación: 60 ms p50 con ventana 200.
  - Concurrencia: 13–16 operaciones por segundo y 0 errores.
  - Índice de candidatos: 93 MB.
- **No se afirma ninguna capacidad en usuarios simultáneos ni en RPS de producción.**

## Escenario de aceptación (dataset `escenario`)

`make matchmaking-scenario` crea 21 personas ficticias con fotos de la demo (ilustraciones generadas, nunca personas reales), ejecuta el motor e imprime credenciales y lo que cada Cupido debería ver. Contraseña: la de `SYNTHETIC_PASSWORD` si la fijas; si no, una aleatoria que imprime una vez. Correos `mm-escenario-<n>@example.com`.

| Persona | Rol / situación | Debe |
|---|---|---|
| Carlos, Lucas | Solo Cupido | Recibir parejas; nunca aparecer en ellas |
| Darío | Cupido, «Busco pareja» desactivado | Ser Cupido; no aparecer como candidato |
| Inés | Busca pareja sin foto (incompleta) | No aparecer (no elegible) |
| Sofía | Busca pareja sin consentimiento sensible | No aparecer |
| Nuria, Diego | Ambos roles | Evaluar parejas ajenas, nunca la suya |
| Lucía, Rocío, Irene (`anyGender`), Sara, Javier, Hugo, Álvaro, Marcos | Compatibles en Madrid, Getafe y Alcobendas | Formar parejas entre sí según edad y distancia |
| Gema, Olga | Mujeres que buscan mujeres | Pareja entre ellas |
| Berta, Biel | Barcelona | Pareja entre ellos, nunca con Madrid |
| Pedro (55), Paco (Sevilla) | Incompatibles por edad o distancia | Ninguna pareja |

Cambios (pasan por los servicios reales, como haría la app):
- `make matchmaking-scenario-show`;
- `make matchmaking-scenario-prefs WHO=Nuria ARGS="--age-min 40"`;
- `make matchmaking-scenario-seeking-off WHO=Lucía` y `-seeking-on`;
- `make matchmaking-scenario-add COUNT=4`;
- `make matchmaking-scenario-regenerate`;
- `make matchmaking-scenario-reset`, que solo borra el dataset `escenario`.

## Pruebas ejecutadas y resultados reales

Todo ejecutado en el contenedor cloud (4 vCPU, PostgreSQL 16 + PostGIS reales, sin Docker) el 2026-12-12. **Automatizado** salvo donde se indica **emulado**. Nada en dispositivo físico.

| Comprobación | Resultado real |
|---|---|
| `make check` | ✅ salida 0 |
| API: Ruff, formato, mypy estricto (`src` + `tests`, 227 ficheros) | ✅ |
| API: pytest (PostgreSQL real) | ✅ **1161 passed**, 0 fallos (línea base 926). Incluye 84 de dominio, `tests/matchmaking/**` (sincronización, generación, invalidación, asignación, API, medios, concurrencia, migración, casos A–D bis), 16 adversariales de `tests/security/phase5/` y `tests/devtools/` (generador, limpieza, guardas, simulación) |
| Contratos (`make contracts-check`) | ✅ al día |
| App: ESLint, Prettier, `tsc`, Jest | ✅ **869/869** (78 suites; línea base 837/76). Aviso de Jest «A worker process has failed to exit gracefully» sin fallos |
| Migraciones | ✅ `base→head→base→head`, subida desde 0004 conservando datos y `alembic check` sin deriva (dentro de pytest) |
| Export web (`make mobile-export-web`) | ✅ |
| `npx expo-doctor` | ⚠️ 19/20: `expo-router` 58.0.35 frente a ~58.1.0 y `expo` 58.1.2 frente a ~58.1.3 (versiones publicadas después; la Fase 5 no toca dependencias; queda pendiente) |
| **E2E real** (`make matchmaking-e2e`: uvicorn + PostgreSQL `cupid_e2e5`, escenario sintético) | ✅ **33/33 comprobaciones**: 401 y 403; idempotencia y orden estable; tope 3; 422; sin datos privados; el Cupido nunca en su pareja; vista idempotente; foto firmada WebP con `Cache-Control` privado y 404 con firma alterada o asignación ajena; ambos roles; *preview-skip*; invalidación por preferencias (410) y por «Busco pareja» desactivado (410); nuevos candidatos ⇒ nuevas parejas; persistencia tras reiniciar la API |
| **Emulado** · Playwright Chromium (iPhone 13) contra la API real y el export web | ✅ Carlos (solo Cupido) ve una pareja real con fotos por `/media/assignments`, chispas reales, el aviso «Las valoraciones llegarán pronto…» y el botón de prueba, sin porcentajes ni distancias ni él mismo. «Ver otra pareja» cambia de pareja. Lucía (solo busca) no tiene pestaña Cupido. La demo no llama a `/cupid`. Capturas en el *scratchpad* de la sesión (no versionadas) |
| Simulaciones (D1) | ✅ 0 duplicados, 0 autoemparejamientos y 0 violaciones en todos los escenarios ([simulations.md](../matchmaking/simulations.md)) |
| Rendimiento | ✅ medido de 100 a 10.000 (3 escenarios) y 100.000 (denso) ([performance.md](../matchmaking/performance.md)) |
| Safari/WebKit real, Expo Go, iPhone | ⏳ pendiente: batería Q1–Q21 (anexo) |
| CI de GitHub | ✅ `2c9f91e` |

**Incidencias encontradas y corregidas durante la validación:**
1. **Orden inestable de las asignaciones.** Repetir `POST /cupid/assignments` devolvía las mismas asignaciones en otro orden, así que la pareja visible podía cambiar al recargar. Ahora se ordenan como en la relectura (`assigned_at`, `id`). Prueba de regresión `test_repeating_the_request_keeps_the_same_assignments_in_the_same_order`, que falla sin el arreglo.
2. **Clave foránea sin índice (deuda de la Fase 4)**, detectada por el benchmark. El `downgrade` de la 0005 tolera el índice ausente en bases migradas antes del cambio.
3. **E2E:** elegía siempre la primera pareja abierta para cambiar preferencias. Ahora busca una con alguien editable.

## Instrucciones de validación

### Preparación en tu servidor Ubuntu

Sigue «Probar la Fase 5 en tu servidor Ubuntu» del [README](../../README.md). Resumen:

1. `git pull`, `make setup` y `make services`.
2. `make api`: aplica la 0005 y, cada 60 s, genera parejas y caduca asignaciones.
3. `SYNTHETIC_PASSWORD=<clave inventada> make matchmaking-scenario`.
4. `make app`.

Las cuentas sintéticas se borran con `make matchmaking-clean DATASET=escenario CONFIRM=yes`. Nunca se tocan cuentas no marcadas.

### Batería manual Fase 5

Q1–Q21 en el [anexo](#anexo--batería-manual-q1q21-iphone-safari-por-https-y-expo-go) (antes en el README); comandos del servidor en el README.

## Limitaciones

- **Sin votos:** las asignaciones solo se ven. `confirm_view` lo declara el cliente; la Fase 6 lo atará al voto.
- **Plazas no devueltas al invalidar:** `invalidate_pairs` no devuelve las plazas de asignaciones no vistas, lo que puede agotar topes antes de tiempo. No hay fuga de datos.
- **Deshabilitar por CLI no publica en el hub:** lo cubren la revalidación en vivo y la comprobación de cuentas en medios.
- **`joined_at` se reinicia** al alternar «Busco pareja», lo que permite repetir la prioridad de «nuevo»; el impacto es bajo.
- **URL firmadas en *query*:** pueden quedar en logs de un proxy. Son de vida corta (≤ 15 min) y están ligadas a la asignación.
- **Un solo generador:** con varias réplicas de la API solo una genera (*advisory lock*). Los límites de frecuencia son en memoria, por proceso.
- **Rendimiento:** medido en un contenedor, con cliente y servidor en la misma máquina y sin HTTP. La concurrencia la limita la CPU del proceso cliente de la prueba. Sin cifras de capacidad.
- **Solo emulación:** Chromium emulado. Safari/WebKit real y Expo Go quedan pendientes de la batería Q1–Q21.

## Deuda técnica

- `top_up` hace 57 SQL por llamada: agrupar lecturas (personas, fotos, hechos) en consultas por lote.
- La búsqueda densa filtra miles de filas por semilla (el `LIMIT` no acota las descartadas): estudiar índices compuestos (género, fecha de nacimiento) o particionar por municipio cuando se mida en producción.
- El 85 % de las visitas a semillas en régimen estable no encuentra nada: espaciar semillas con `last_found_count = 0`.
- El planificador subestima las filas de candidatos (estadísticas extendidas).
- `matchmaking_candidates.locality_id` no tiene índice (catálogo que no se borra).

## Tareas pendientes

- Tu validación en el iPhone (Q1–Q21) y en el servidor Ubuntu.
- Revisión jurídica (uso de datos sensibles en el índice interno, EIPD) antes de usuarios reales.
- Fase 6 (votos reales), **solo tras tu validación**.

## Impacto sobre fases posteriores

- **Fase 6:** `authorize_assignment` y el estado `completed`; el voto cerrará la asignación y contará la exposición «evaluada»; `preview-skip` deja de ser necesario.
- **Fase 7:** las recomendaciones parten de parejas `active` con votos.
- **Fase 11:** las métricas de exposición ya existen por persona y periodo.

## Anexo — Batería manual Q1–Q21 (iPhone: Safari por HTTPS y Expo Go)

> Movida desde el README al cerrar la Fase 6. **Q5 y Q6 quedaron obsoletas en la Fase 6:** ya no existe «Ver otra pareja · prueba, no cuenta»; ahora se vota de verdad (batería V1–V20 del README).

| # | Pasos | Resultado esperado |
|---|---|---|
| Q1 | En el servidor: `make matchmaking-scenario` y `make matchmaking-scenario-show` | Lista de personas, credenciales y parejas activas; Pedro y Paco sin pareja; Inés, Sofía, Carlos, Lucas y Darío no aparecen como candidatos |
| Q2 | Iniciar sesión como **Carlos** (solo Cupido) → pestaña Cupido | Una pareja con nombres, edad, municipio y fotos; sin apellidos, distancias ni porcentajes |
| Q3 | Tocar cada persona | Ficha con bio, intereses, estilo de vida, «Personalidad» y preguntas; sin «Perfil ficticio» (no es la demo) |
| Q4 | Mirar las chispas | Solo coincidencias reales; si no hay ninguna: «Dos formas diferentes de ver la vida. ¿Crees que podrían encajar?» |
| Q5 | Pie de pantalla | «Las valoraciones llegarán pronto: todavía no cuentan.» y «Ver otra pareja · prueba, no cuenta»; **no** hay botones de voto |
| Q6 | «Ver otra pareja · prueba, no cuenta» varias veces | Cambia de pareja al instante (la siguiente ya estaba precargada); nunca aparece Carlos, Pedro ni Paco |
| Q7 | Comprobar que no se mezclan Madrid y Barcelona | Berta y Biel solo juntos; Gema y Olga solo juntas |
| Q8 | Iniciar sesión como **Nuria** (ambos roles) → Cupido | Parejas ajenas; nunca una en la que esté Nuria |
| Q9 | Iniciar sesión como **Inés** (sin foto) → Cupido | Parejas para evaluar (es Cupido); Inés no aparece en las de nadie |
| Q10 | Iniciar sesión como **Lucía** (solo busca pareja) | Solo las pestañas «Para ti» y Perfil (sin Cupido); «Para ti» vacío hasta la Fase 7 |
| Q11 | Con Carlos viendo una pareja con **Rocío**: en el servidor, `make matchmaking-scenario-prefs WHO=Rocío ARGS="--age-min 40 --age-max 45"` | Al pasar de pareja o recargar: «Esta pareja ya no está disponible» y otra pareja; Rocío ya no sale con hombres de menos de 40 |
| Q12 | `make matchmaking-scenario-seeking-off WHO=Hugo` | Hugo desaparece de las parejas (también de una abierta, al recargar); sus fotos de asignación dejan de cargar |
| Q13 | `make matchmaking-scenario-seeking-on WHO=Hugo` y esperar 1 min (o `make matchmaking-scenario-regenerate`) | Hugo vuelve a aparecer en parejas |
| Q14 | `make matchmaking-scenario-add COUNT=4` y esperar 1 min | Aparecen personas nuevas en las parejas (prioridad de perfiles nuevos) |
| Q15 | Con la app en una pareja: en el servidor, Ctrl+C a la API, `docker compose restart db` y `make api` | Al recargar, la misma asignación abierta (si no han pasado 30 min) o una nueva; nada se pierde |
| Q16 | Dejar una pareja abierta más de 30 min y volver | Aviso de no disponible y otra pareja (la asignación caducó) |
| Q17 | Safari: abrir en una pestaña nueva la dirección de una foto de la pareja; luego pasar de pareja | Tras soltarla, esa dirección responde 404 (puede quedar en la caché de la pestaña unos minutos) |
| Q18 | Cerrar sesión con Carlos y entrar con Diego en el mismo dispositivo | Diego no ve las parejas de Carlos (se vacía la caché) |
| Q19 | «Probar la demo sin cuenta» → Cupido | La demo de siempre (etiquetada DEMO, con votos locales); no toca las cuentas |
| Q20 | Expo Go: repetir Q2, Q5 y Q6 | Igual que en Safari; fotos con su encuadre, sin deformar |
| Q21 | En el servidor: `make matchmaking-clean DATASET=escenario` y después con `CONFIRM=yes` | La primera ejecución solo cuenta (no borra nada); la segunda borra **solo** las cuentas del escenario y sus fotos; tus cuentas siguen intactas |

Regresión: P1–P24 de la Fase 4 ([anexo de phases/04](04-profile-persistence-and-storage.md)) y A1–A27 de la Fase 3 ([anexo de phases/03](03-identity-and-authentication.md)). Anota el número, el dispositivo (modelo, iOS) y el navegador si algo falla.
