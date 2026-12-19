# Fase 6 — Evaluaciones comunitarias, votaciones y respaldo de parejas

Estado: 🧪 implementada y validada en automatizado y emulado; pendiente de la validación del propietario (iPhone)
Fechas: 2026-12-12 → · Rama `claude/cupii-fase-1-dev-n21oq8` (base `241608b`) · Commits: `53ae7ad`
Contrato de trabajo: [contracts/06](contracts/06-contract.md) · Decisiones: [ADR 0017](../decisions/0017-evaluaciones-comunitarias-y-respaldo.md) (registro, agregados, respaldo), [ADR 0018](../decisions/0018-ciclos-de-evaluacion.md) (ciclos)

## Objetivo

Que un Cupido reciba una pareja real autorizada, la evalúe («¡Flechazo!» o «No encajan») con gesto o botones, que el voto se registre **una sola vez** en PostgreSQL y que reciba la siguiente pareja al instante; que el servidor agregue los votos de Cupidos distintos y decida, con una regla explicable y configurable, cuándo una pareja tiene **respaldo comunitario** suficiente. Un Flechazo nunca crea un match; la aceptación mutua es de la Fase 7.

## Estado inicial verificado (2026-12-12)

- Autorización del propietario para la Fase 6 (Fase 5 «validada suficientemente»; no consta el registro individual de Q1–Q21).
- Rama `claude/cupii-fase-1-dev-n21oq8`, árbol limpio, último commit `241608b`. CI de GitHub Actions: `241608b` ✅, `2c9f91e` ✅, `8b4d865` ✅.
- Línea base real (`make check`, salida 0): API **1161 passed** (6 min 42 s), contratos al día, app **869/869** (78 suites). Entorno: contenedor cloud, PostgreSQL 16 + PostGIS local, sin Docker.
- **Implementado de verdad antes de empezar:** motor de la Fase 5 (parejas `active`/`invalidated` con `revision`, asignaciones con TTL, `authorize_assignment`, estado `completed` reservado pero sin uso, exposición `assigned`/`viewed`), `preview-skip` de prueba. **No existía** ningún voto real: en cuentas, Cupido solo mostraba parejas; los votos, contadores y «Mi actividad» eran locales de la demo.
- **Discrepancias detectadas:**
  - El ROADMAP numera la reputación como Fase 9 y los rankings/recompensas como Fase 10; el enunciado de la Fase 6 los sitúa en las Fases 10 y 11. Se actualiza el ROADMAP con la numeración del propietario al cerrar la fase.
  - El ROADMAP ponía la agregación y los umbrales en la Fase 7; el enunciado los trae a la Fase 6 (la Fase 7 solo consume el respaldo).
  - `max_assignments_per_pair` (12) era un tope de por vida de la pareja; con ciclos pasa a ser por ciclo y debe coincidir con el máximo de evaluaciones de la política.
  - Una asignación vista y caducada sin voto retenía la plaza de la pareja: con votos, la plaza se devuelve (la exposición «vista» se conserva).
- **Enunciado recibido truncado** en el §36 (organización de subagentes, a partir de «Subagente B — Motor de respaldo · Agregación · Estados»). Se completa con el reparto del contrato 06 (A persistencia/API, B respaldo/simulaciones, C móvil, D seguridad/rendimiento/E2E), coherente con lo recibido.

## Alcance

Dentro: bloques 6A–6E. Fuera: recomendaciones a candidatos, aceptaciones, matches, chat, notificaciones (Fase 7+), reputación, rankings, niveles e insignias (Fase 10), recompensas y visibilidad (Fase 11), panel de administración, IA, infraestructura distribuida, despliegue público.

## Bloques

| Bloque | Contenido | Estado |
|---|---|---|
| 6A | Dominio y diseño: ADR 0017/0018, contrato 06, tipos de dominio, esquemas y rutas → OpenAPI → TS | ✅ |
| 6B | Persistencia y registro: `0006_evaluations`, voto idempotente y transaccional, integración con la asignación | 🧪 (suite integrada y E2E reales) |
| 6C | Motor de respaldo: regla híbrida (Wilson), estados, ciclos, simulaciones | 🧪 (dominio, simulaciones, BD y benchmark) |
| 6D | Integración móvil: gesto y botones reales, cola de envío, contadores confirmados, Mi actividad | 🧪 (Jest + Chromium emulado contra la API real; falta iPhone) |
| 6E | Seguridad, rendimiento, E2E, documentación | 🧪 |

## Registro progresivo

- **2026-12-12 · 6A.** Contexto recuperado (README, CLAUDE, INDEX, fase 5, ROADMAP, ADR 0016, código de `matchmaking` y Cupido móvil). Línea base `make check`. ADR 0017 y 0018, contrato 06, módulo `modules/evaluations/` con tipos de dominio (`domain/model.py`), firmas (`policy`, `support`, `cycles`), esquemas y rutas; códigos de error nuevos en `MatchmakingErrorCode`.
- **2026-12-12 · 6A cerrado.** `make contracts` con el esqueleto (rutas y tipos TS nuevos). Subagentes Sonnet lanzados en paralelo: A (persistencia, API, integración con matchmaking), B (dominio del respaldo y simulaciones), C (móvil).
- **2026-12-12 · 6D (subagente C).** Repositorio (`evaluate`, `getOperation`, `getActivity`, `listHistory`; `previewSkip` retirado), cola de envío en memoria por ámbito (`features/cupid/evaluationQueue.ts`: una operación por tarjeta, reintentos solo red/5xx con el mismo `operationId`), avance optimista con precarga, contadores solo con el recibo del servidor, `AssignmentScreen` con gesto/botones/animación/háptica y todos los estados, «Mi actividad» real (`CupidActivityCard`, `useCupidActivity`). Sin dependencias nuevas (`src/lib/uuid.ts` extraído de una utilidad existente). Jest **919/919** (80 suites), lint, Prettier y `tsc` limpios. [Informe C](contracts/06-report-C.md).
- **2026-12-12 · 6C (subagente B).** `policy.py`, `support.py` y `cycles.py` con 180 pruebas puras, entre ellas la equivalencia de `apply_vote` encadenado con `replay` en 80 secuencias aleatorias. Simulador `devtools/evaluations/simulate.py` e [informe](../evaluations/simulations.md); los datos son sintéticos y la afinidad es artificial.
  - **Configuración recomendada `sup-1`:** mínimo 5 evaluaciones, 3 Flechazos, umbral 0,6, z 1,28 y máximo 15 por ciclo.
  - **Preset `sup-1-small`:** 3 evaluaciones, 2 Flechazos, umbral 0,6, z 1,0 y máximo 10.
  - **Resultados con 30×10:** falsos positivos 2,7 %, falsos negativos 9,3 %, unas 5,8 asignaciones por pareja decidida.
  - **Hallazgos:**
    - con menos Cupidos que el mínimo no se decide nada (para eso está el preset pequeño);
    - la parada temprana sobreestima algo el apoyo, así que la confianza nunca se muestra;
    - un grupo coordinado sube poco los falsos positivos globales;
    - la prioridad por votos solo debe actuar como desempate dentro de la exposición.
  - **Indicaciones pasadas a A:** el tope de asignaciones por pareja sale de la política activa; la prioridad actúa como desempate. [Informe B](contracts/06-report-B.md).
- **2026-12-12 · 6B (subagente A).**
  - **Migración y aplicación:** migración `0006_evaluations`, reversible y sin deriva en `alembic check`. Aplicación `evaluations`:
    - registro del voto idempotente y transaccional (`record`);
    - ciclos (oyente y barrido), actividad, consultas para la Fase 7 y ciclo de vida;
    - reconciliación, invalidación auditada y registro de políticas;
    - señales y límites por minuto y diario;
    - CLI y objetivos `make evaluations-*`.
  - **Matchmaking:**
    - `evaluation_hooks.py`;
    - la plaza de la pareja se devuelve siempre;
    - la selección tiene en cuenta la recogida, el ciclo y la prioridad (como desempate);
    - el tope por pareja sale de la política activa (`apply_policy_cap`);
    - `preview-skip` retirado por completo.
  - **Pruebas:** suite completa de A con 1421 passed antes de los dos ajustes finales.
  - **Desviaciones:** se quita el CHECK `pair_with_assignment`, porque la FK `SET NULL` pone a nulo `pair_id` antes que `assignment_id`; se añade el índice de prioridad; se retira el código `preview_navigation_disabled`. [Informe A](contracts/06-report-A.md).
- **2026-12-12 · 6E lanzado.** D1 hace la revisión de seguridad independiente. D2 se encarga de los datos sintéticos, el escenario del iPhone, el benchmark y el E2E real, y adapta el E2E de la Fase 5.
- **2026-12-12 · Integración (orquestador).**
  - Primer `make check` integrado: 1419 passed y 2 fallos. Los fallos venían de una base `cupid_test` con una versión anterior de la 0006: el esquema se migra una vez y la misma revisión no se reaplica.
  - El contenedor se reinició (PostgreSQL parado). Se arrancó de nuevo y se reanudaron D1 y D2, que se habían detenido por un límite de uso.
  - Corrección de frontera de módulos: la señal `new_account` leía `accounts` por SQL directo. Ahora usa `AccountFacts.created_at`, nuevo campo de la interfaz pública de `identity`. Tras el cambio, `tests/evaluations` y `tests/identity` dan 522 passed.
- **2026-12-12 · 6E seguridad (D1).** 52 pruebas adversariales en `tests/security/phase6/` y 4 de Jest. Ningún hallazgo de gravedad media o alta. Se corrigieron dos de gravedad baja:
  - D1-01: `EvaluationRequest` con `extra="forbid"`;
  - D1-02: CHECK `ck_evaluations_pair_needs_assignment`, porque las FK compuestas MATCH SIMPLE no protegían filas con NULL por SQL directo.

  Las bases locales ya migradas a 0006 deben re-migrarse (`downgrade 0005` + `upgrade head`); `cupid_test` ya está hecha. [Informe D1](contracts/06-report-D1-security.md).
- **2026-12-13 · 6E datos, escenario, E2E y rendimiento (D2 + orquestador).**
  - D2 escribió las herramientas y se detuvo por límites de uso; el orquestador las ejecutó y completó el benchmark.
  - Resultados: `make evaluations-e2e` 61/61; `make matchmaking-e2e` 34/34 sin `preview-skip`; escenario, `stats`, `reconcile` y `clean` correctos en una BD aparte.
  - El benchmark destapó un fallo real de orden (2 ciclos con `decided_at` distinto en µs). Corregido en `record.py` (bloqueo del ciclo antes del voto e instante monótono) con prueba de regresión. Segunda ejecución hasta **1M votos**: conciliación final de 82.717 ciclos sin diferencias.
  - La selección de la siguiente pareja ya tiene índice útil (restricción única); no se añade otro. Detalle en [performance.md](../evaluations/performance.md) e [informe D2](contracts/06-report-D2.md).
- **2026-12-13 · Prueba emulada (Chromium, iPhone 13) del export web contra la API real** (BD `cupid_scen6`, escenario sembrado): **13/13**.
  - El tutorial (EJEMPLO) no envía votos; tras «Empezar», `GET /cupid/assignments` real.
  - Pareja real sin porcentajes ni restos de la Fase 5; Flechazo y «No encajan» envían `POST …/evaluation` con un único `operationId` por asignación.
  - «Mi actividad» refleja 3 evaluadas / 2 Flechazos, igual tras recargar y en otro contexto (otro «dispositivo»).
  - Lucía (solo busca) no ve Cupido; la demo no llama a `/cupid`.
  - En BD: 3 votos, 3 asignaciones y 3 operaciones distintas; `reconcile` limpio. WebKit no está instalado en el contenedor: **Safari no se ha probado**.
  - Corrección del propio script: la primera versión daba por buena la tarjeta del tutorial; se rehízo para exigir la petición real.
- **2026-12-19 · Ajuste tras la primera prueba del propietario (iPhone, Expo Go).**
  - **Síntoma:** con `prueba@gmail.com`, Cupido mostraba «Has evaluado todas las parejas disponibles por ahora» aunque ya había parejas nuevas en el servidor.
  - **Diagnóstico:** la cuenta era válida y la consulta del servidor dio 0 parejas posibles en ese momento, así que el «agotado» era correcto. El fallo estaba en la app: guardaba ese estado sin volver a preguntar hasta recargar.
  - **Cambio (`useAssignmentDeck`, `AssignmentScreen`):** sin parejas, la app vuelve a preguntar cada 60 s (`EMPTY_RECHECK_MS`), solo con la pestaña visible y la app en primer plano. También pregunta al momento al volver a la pestaña o a la app. Añade «deslizar hacia abajo» (`RefreshControl`, solo en el estado vacío, porque con parejas el gesto es votar) y el botón «Buscar parejas», que es accesible y sirve en web.
  - **Resultados:** Jest 926/926 (3 pruebas nuevas). En Chromium emulado contra la API real, 5/5: estado vacío, botón, nueva petición, y pareja real tras reabrir parejas en el servidor.

## Funcionalidades implementadas

| Método y ruta (`/api/v1`) | Qué hace | Errores |
|---|---|---|
| `POST /cupid/assignments/{id}/evaluation` `{decision: fit\|no_fit, operationId}` | Registra el voto sobre una asignación abierta y autorizada en vivo: voto, asignación `completed`, agregado del ciclo y actividad en una transacción. 201 nuevo, 200 repetición idempotente (mismo `operationId`, o misma decisión sobre la misma asignación) | 404 (ajena o desconocida, idéntico), 409 `evaluation_conflict` (otra decisión ya registrada), 409 `operation_id_reused`, 410 `assignment_expired` / `assignment_unavailable`, 422, 429 (por minuto y `daily_limit_reached`) |
| `GET /cupid/evaluations/operations/{operationId}` | Estado de una operación propia (para reintentos tras perder la respuesta) | 404 `operation_not_found` |
| `GET /cupid/activity` | «Mi actividad»: totales, hoy, 7 y 30 días (solo contadores propios) | 403 `cupid_role_required` |
| `GET /cupid/evaluations?cursor&limit` | Historial propio paginado por cursor (decisión y fecha, sin datos de la pareja ni su estado) | 422 cursor inválido |
| `POST /cupid/assignments/{id}/preview-skip` | **Retirado** | — |

**Herramientas de operación:**
- **CLI** (`python -m cupid_api.modules.evaluations.cli`):
  - `stats` y `reconcile [--fix]`;
  - `cycles` (barrido de ciclos);
  - `invalidate`: auditada, exige motivo y actor, y es un simulacro salvo con `--confirm`;
  - `policy` (muestra y registra la versión activa).
- **Make:** `make evaluations-{stats,reconcile,cycles,invalidate,policy}`.
- **Desarrollo:** `make evaluations-{seed,clean,scenario,scenario-show,scenario-reset,bench-db,bench,e2e}`.

**Interfaz para la Fase 7** (`evaluations.application.support_queries`):
- `supported_pairs`: parejas `supported` del ciclo vigente, paginadas por `supported_at`;
- `contributing_evaluations`: los votos válidos de un ciclo (para la Fase 10).

Solo lectura e interna, sin rutas HTTP; la Fase 7 debe revalidar todo antes de proponer.

**App:**
- **Cupido real en cuentas:** gesto y botones; cola en memoria por ámbito con reintento del mismo `operationId` solo ante red o 5xx; avance optimista; contadores solo con el recibo.
- **«Mi actividad» real** en el perfil.
- **La demo sigue local.**

## Modelo de datos (`0006_evaluations`)

| Tabla | Contenido |
|---|---|
| `evaluations` | El voto: pareja, Cupido, ciclo, asignación, decisión, `operation_id`, estado (`valid` / `invalidated` con motivo y autoría) |
| `evaluation_pair_cycles` | El agregado por pareja y ciclo: contadores, estado de respaldo, `confidence` interna, versión de política, fechas de decisión y huella del ciclo |
| `evaluation_cupid_daily` | Contadores diarios por Cupido |
| `evaluation_signals` | Señales antiabuso, que nunca bloquean por sí solas |
| `evaluation_audit` | Auditoría de invalidaciones |
| `evaluation_policies` | Versiones de política con sha256 |

**Restricciones del voto (`evaluations`):**
- **Unicidad:**
  - `UNIQUE (pair_id, cupid_account_id, cycle)`;
  - `UNIQUE (assignment_id)`;
  - `UNIQUE (cupid_account_id, operation_id)`.
- **Integridad:**
  - FK compuesta a la asignación exacta;
  - CHECK sin autoevaluación;
  - CHECK `ck_evaluations_pair_needs_assignment`.

**Columnas nuevas en `matchmaking_pairs` y `matchmaking_assignments`:**
- `evaluation_cycle`;
- `evaluation_open`;
- `evaluation_priority`.

Las escribe solo `evaluation_hooks`.

La migración es reversible y `alembic check` no detecta deriva.

## Pruebas y resultados reales

| Ámbito | Tipo | Resultado |
|---|---|---|
| `make check` final (ruff, mypy, pytest con PostgreSQL real, contratos, ESLint, Prettier, tsc, Jest) | Automatizado | ✅ salida 0: Ruff y mypy (287 ficheros) limpios, pytest **1480 passed** (8 min 48 s), contratos al día, Jest **923/923** (81 suites) |
| Dominio del respaldo y ciclos | Automatizado | 180 pruebas puras (incluida la equivalencia `apply_vote` ≡ `replay`) |
| Seguridad adversarial (D1) | Automatizado | 52 pytest + 4 Jest |
| E2E Fase 6 (`make evaluations-e2e`) | Automatizado con uvicorn y PostgreSQL reales | 61/61 |
| E2E Fase 5 (`make matchmaking-e2e`) | Igual | 34/34 |
| Benchmark de 1k a 1M votos | Automatizado | Ver [performance.md](../evaluations/performance.md); conciliación final limpia |
| Simulaciones | Automatizado, datos sintéticos | Ver [simulations.md](../evaluations/simulations.md) |
| Export web en Chromium (iPhone 13) contra la API real | **Emulado** | 13/13 |
| iPhone / Safari reales | **Dispositivo físico** | **No ejecutado**: batería V1–V21 (anexo) para el propietario |

## Incidencias y cómo se resolvieron

1. **Base de pruebas con una 0006 antigua.** Una base `cupid_test` con una 0006 antigua produjo 2 fallos falsos. Se re-migraron las bases locales, porque la misma revisión no se reaplica.
2. **Lectura que saltaba la frontera de módulos.** `new_account` leía `accounts` directamente; ahora usa `AccountFacts.created_at`.
3. **Hallazgos D1-01 y D1-02 (gravedad baja).** Corregidos.
4. **Orden de votos concurrentes.** Corregido con una prueba de regresión.
5. **Script emulado con un falso positivo.** Rehecho (ver registro).
6. **Limitaciones del entorno.**
   - El contenedor se reinició y PostgreSQL se arrancó de nuevo a mano.
   - Los subagentes D1 y D2 se detuvieron por límites de uso; el orquestador terminó el trabajo de D2.

## Limitaciones conocidas y deuda

- **Inmutabilidad del voto en la aplicación, no en la BD.** El Cupido no tiene ninguna ruta para cambiarlo. Un `UPDATE` por SQL directo sí podría cambiarlo, aunque la conciliación lo detectaría si altera agregados.
- **Límite por minuto por instancia.** Vive en memoria, igual que el de identidad. El tope diario sí está en la BD.
- **Datos en el log de acceso.** Incluye `assignmentId` y `operationId` en la ruta. No son datos personales, pero se registra como riesgo residual (D1).
- **Repetición de un voto invalidado.** Responde 200 sin decir que se invalidó, a propósito: el Cupido nunca ve el estado.
- **Coste de `top_up`.** Unos 160 ms y ~52 SQL. Conciliar 1M votos tarda unos 10 min. Ver performance.md.
- **Textos y umbrales provisionales.**
  - Los textos de la app («Flechazo enviado»…) son provisionales.
  - Los umbrales `sup-1` salen de simulaciones con datos sintéticos y hay que recalibrarlos con datos reales; cambiarlos exige subir la versión de la política.
- **Sin Safari ni iPhone probados por el orquestador.**
- **El enunciado llegó truncado en el §36** (ver «Estado inicial»).
- **Numeración del ROADMAP pendiente de confirmar:** reputación y rankings en la Fase 10, recompensas en la 11.

## Impacto en la Fase 7

- **Interfaz:** la Fase 7 consume `support_queries` (parejas `supported` del ciclo vigente).
- **Revalidación:** un `supported` **no** es un match ni una recomendación. Antes de proponer a los candidatos hay que revalidar en vivo:
  - elegibilidad y compatibilidad recíproca (`compute_eligibility`, `check_pair`);
  - consentimientos;
  - bloqueos y estado de las cuentas.
- **Cambios de ciclo:** un cambio material de perfil abre un ciclo nuevo y retira el respaldo del anterior para la Fase 7.

## Cómo validar (propietario)

Comandos de Ubuntu en el README; escenario `make evaluations-scenario` y batería V1–V21 en el anexo de este documento.

## Anexo — Batería manual V1–V21 (iPhone: Safari por HTTPS y Expo Go)

(Movida del README al abrir la Fase 7. En la Fase 7, V15 cambia: Lucía ve sus recomendaciones reales en «Para ti».)

Preparación en el servidor: `SYNTHETIC_PASSWORD=<clave inventada> make evaluations-scenario` (escenario de la Fase 5 + 6 Cupidos extra «Cupido1..6» + votos previos de 4 de ellos). `make evaluations-scenario-show` muestra parejas, votos y estado (vista de operador; la app nunca muestra esto).

| # | Pasos | Resultado esperado |
|---|---|---|
| V1 | Entrar como **Carlos** (Cupido) → Cupido | Si es la primera vez, el tutorial con la pareja EJEMPLO (no guarda nada); tras «Empezar», una pareja real; sin porcentajes, apellidos ni distancias; sin «Ver otra pareja · prueba» |
| V2 | Pulsar **¡Flechazo!** | Animación y «¡Flechazo enviado!»; la siguiente pareja aparece al instante (estaba precargada) |
| V3 | Deslizar a la izquierda (**No encajan**) en la siguiente | «Evaluación guardada» y la siguiente pareja; no hay deshacer, ni «no lo sé», ni motivos |
| V4 | Perfil → «Mi actividad» | 2 parejas evaluadas, 1 Flechazo, 1 No encajan; «Hoy», 7 y 30 días coherentes; sin «parejas unidas», rankings ni aciertos |
| V5 | Doble toque muy rápido en ¡Flechazo! | Nunca dos votos para la misma pareja (el segundo toque, si llega, vota la siguiente pareja); el contador sube de 1 en 1 |
| V6 | Activar modo avión y votar; esperar unos 6 s; quitar el modo avión y pulsar «Reintentar» | Reintenta sola unos segundos y después muestra «No se ha podido guardar tu evaluación» con «Reintentar» (la tarjeta vuelve); al reintentar con red se guarda sin duplicar; el contador solo sube con la confirmación |
| V7 | Cerrar del todo Safari/Expo Go y reabrir | «Mi actividad» igual (viene del servidor); la pareja ya votada no vuelve |
| V8 | Entrar con Carlos en **otro dispositivo** (Safari y Expo Go a la vez) | Mismos contadores; nunca la misma pareja ya votada |
| V9 | Entrar como **Cupido1** (otra cuenta) | Parejas propias; si coincide alguna con Carlos, su voto cuenta aparte; nunca ve votos ni estado de nadie |
| V10 | En el servidor: `make evaluations-stats` y `make evaluations-reconcile` | Recuentos por estado; `reconcile` limpio (`clean: true`) |
| V11 | Votar con varias cuentas la misma pareja hasta 5 Flechazos (mirar `make evaluations-scenario-show`) | La pareja pasa a `supported` y deja de asignarse («Recoge» = no). **No** aparece ningún match ni aviso en la app de los candidatos |
| V12 | Votar una pareja con mayoría de «No encajan» (≥ 5 votos) | `not_supported` y deja de asignarse; nadie ve el resultado en la app |
| V13 | Con Carlos viendo una pareja con **Nuria**: `make matchmaking-scenario-prefs WHO=Nuria ARGS="--age-min 70 --age-max 90"` y votar | «Esta pareja ya no está disponible» y otra pareja; el contador no sube |
| V14 | `make matchmaking-scenario-seeking-off WHO=Lucía` con una pareja de Lucía abierta, y votarla | Igual que V13 (410); después `-seeking-on WHO=Lucía` |
| V15 | Entrar como **Lucía** (solo busca pareja) | Sin pestaña Cupido; «Para ti» vacío (Fase 7) |
| V16 | Reiniciar la API (Ctrl+C y `make api`) y `docker compose restart db` | Actividad, votos y agregados iguales; `make evaluations-reconcile` limpio |
| V17 | Cerrar sesión con Carlos y entrar con Diego en el mismo dispositivo | Diego no ve contadores ni parejas de Carlos |
| V18 | «Probar la demo sin cuenta» → Cupido | La demo de siempre (DEMO, votos locales); no llama a la API de Cupido ni cambia tus contadores reales |
| V19 | Expo Go: repetir V1–V4 | Igual que en Safari; gesto y vibración en el voto |
| V20 | `make evaluations-clean` y luego `make evaluations-clean CONFIRM=yes` | El simulacro no borra nada; con `CONFIRM=yes` borra **solo** los votos de las cuentas sintéticas del escenario y reconcilia; tus cuentas y sus votos siguen |
| V21 | Votar hasta ver «Has evaluado todas las parejas disponibles por ahora»; en el servidor, `make matchmaking-scenario-add COUNT=6`; esperar ~1–2 min sin tocar nada (o deslizar hacia abajo / pulsar «Buscar parejas») | Aparecen parejas nuevas sin recargar la app; con la app en segundo plano no se consulta |

Regresión: Q1–Q21 de la Fase 5 ([anexo de phases/05](../phases/05-matchmaking-engine.md); Q5 y Q6 ya no aplican), P1–P24 de la Fase 4 ([anexo de phases/04](../phases/04-profile-persistence-and-storage.md)) y A1–A27 de la Fase 3 ([anexo de phases/03](../phases/03-identity-and-authentication.md)). Anota el número, el dispositivo (modelo, iOS) y el navegador si algo falla.
