# Fase 11 — Recompensas y ventajas de visibilidad

Estado: ✅🧪 Implementada y probada (automatizado + Chromium emulado) — **pendiente de validación del propietario** (batería W1–W14 en el iPhone); **no aceptada** · Inicio: 2026-12-24 (encargo del propietario «Cupii — Fase 11: recompensas y ventajas de visibilidad») · Commits: — (sin autorización)
Contrato: [11](contracts/11-contract.md) · ADR: [0026](../decisions/0026-recompensas-y-visibilidad-de-cupidos.md)

## Objetivo

Reconocer con beneficios reales dentro de cupii a los Cupidos que aportan valor, a partir de la reputación, los niveles y las insignias de la Fase 10, sin premiar volumen, sin comprar popularidad, sin economía interna y sin tocar compatibilidad, recomendaciones ni preferencias.

## Auditoría inicial (2026-12-24)

- Rama `claude/cupii-fase-1-dev-n21oq8`, árbol limpio, último commit `d23556d` (pestaña «Ranking»).
- **Fase 10**: implementada y con commit (`1495890`, `f688150`, `d23556d`); suite de la API 2199/0, app 1170/1170, E2E emulado 30/30 (registrado en su documento). **No validada por el propietario** (batería G1–G16 sin resultado). Se trata el encargo de la Fase 11 como autorización para empezarla, igual que en fases anteriores, pero la Fase 10 **sigue pendiente de validación** y así consta.
- **Fase 9**: dada por validada al encargar la 10. **Fase 8**: validada «suficientemente» al autorizar la 9.
- Disponible y reutilizable: `cupid_reputation` (nivel con histéresis, congelación, `on_hold`, opt-in y alias del ranking), `reputation_badges` (concesión única, revocación trazable), recálculo por Cupido con bloqueo consultivo y cola `reputation_dirty`, bucle en proceso, ledger solo inserción, ejecuciones materializadas del ranking con filtro en vivo, oyentes de eliminación de cuenta y restricciones, `cupid_first_names`, `restricted_accounts`, `blocked_with_select`.
- No existe: perfil público de Cupido fuera del ranking, espacio para descubrir Cupidos, economía, pagos ni notificaciones. «Para ti» y Cupido muestran parejas candidatas, no Cupidos.
- El enunciado recibido llega **cortado** en §14.3 («Antiabuso: Intentos…»); el resto (pruebas antiabuso, documentación, entregables) se completa con las convenciones de fases anteriores.

## Alcance

**Dentro:** catálogo `rewards-1` (5 recompensas: reconocimiento, visibilidad, hito), concesión automática e idempotente en el recálculo, ventanas temporales en UTC con caducidad en segundo plano, revocación trazable (CLI y automática por fraude), enfriamiento tras fraude, espacio «Descubrir Cupidos» voluntario con rotación y topes, marcas en la tarjeta pública, centro de recompensas, detalle, historial, celebración una vez, CLI de operación.

**Fuera:** monedas/«Flechas», créditos, canjes, pagos, transferencias, impulsos en el motor, «Para ti», Cupido o el ranking, notificaciones push (Fase 12), panel administrativo de recompensas (solo CLI), fotos de Cupidos.

## Bloques de trabajo

| Bloque | Contenido | Responsable | Estado |
|---|---|---|---|
| 11A | Auditoría, diseño, dominio puro (`rewards.py`, `spotlight.py`) y pruebas, esquemas y rutas, ADR 0026, contrato | Orquestador | ✅ 🧪 (24 pruebas de dominio) |
| 11B | Backend: `0011_rewards`, concesión, caducidad, revocación, «Descubrir», servicio, CLI, pruebas ([informe A](contracts/11-report-A.md)) | Subagente A | ✅ 🧪 |
| 11C | Móvil: centro, detalle, historial, celebración, «Descubrir», tarjeta pública ([informe B](contracts/11-report-B.md)) | Subagente B | ✅ 🧪 |
| 11D | Integración, E2E emulado, revisión independiente ([informe C](contracts/11-report-C.md)) y correcciones, documentación | Orquestador + C (solo lectura) | ✅ 🧪 |

## Decisiones (ADR 0026)

- **Dentro de `reputation`**, no un módulo nuevo: la concesión ocurre en `recompute_cupid` tras las insignias (mismo bloqueo consultivo y transacción), así hereda idempotencia, congelación por medidas, reprocesamiento y eliminación de cuenta. Sin segunda puntuación: condiciones solo sobre nivel actual e insignias no revocadas.
- **Catálogo `rewards-1`** (`domain/rewards.py`): `featured_frame` (permanente, nivel ≥ 3), `trusted_seal` (condicionada, nivel ≥ 5), `level_spotlight` (30 días por cada nivel nuevo ≥ 3, solo si supera a todos los ya premiados), `rising_spotlight` (14 días, «Buen ojo» con nivel ≤ 3), `sustained_quality` (permanente, «Trayectoria» + «Cupido certero»).
- **Estados** calculados al leer: `locked`, `available`, `unlocked`, `active`, `inactive`, `paused`, `expired`, `revoked`. Temporales en UTC, sin pausar ni acumular; caducidad marcada por el bucle (`expired_at`) aunque nadie abra la app.
- **Revocación**: por CLI (`fraud_confirmed`, `technical_error`) o automática si se revoca por fraude una insignia de la que depende (`badge_revoked`); nunca se reconcede; 90 días sin concesiones nuevas tras fraude (`onHold` en la API, aviso neutro en la app). Al usuario solo `integrity_review` o `technical_error`.
- **Visibilidad = «Descubrir Cupidos»** (pestaña «Ranking», rol Cupido): voluntario (`spotlight_opt_in`), ejecuciones cada 6 h, 8 + 4 huecos, rotación (nunca visto → menos reciente), tope de 7 apariciones en 7 días, nunca dos ejecuciones seguidas si otros esperan (prioridad sobre la diversidad), máximo la mitad de «destacados» por nivel entre los descansados, una sección por ejecución, orden por espectador. Filtro en vivo de consentimiento, alias, recompensa vigente, congelación, revisión, restricciones y bloqueos en ambos sentidos. Nada toca motor, Cupido, «Para ti», preferencias ni el orden del ranking.
- **Alias**: entrar en la clasificación siempre lo rota (regla de la Fase 10); entrar en «Descubrir» lo rota si no participa en la clasificación.
- **Sin economía** (monedas, «Flechas», créditos, canjes, pagos): fuera de alcance y justificado (ADR §7).

## Qué se ha construido

**Backend (`apps/api/src/cupid_api/modules/reputation/`)**
- `domain/rewards.py`, `domain/spotlight.py` (puros, 26 pruebas propias en `tests/reputation/domain/test_rewards.py`).
- `application/rewards.py` (concesión, revocación dependiente, enfriamiento, caducidad), `application/spotlight.py` (ejecuciones, historial de exposición, filtro en vivo), `application/rewards_service.py` (rutas), integración en `recompute`, `processing` (`run_once`: caducidad y «Descubrir»), `store.purge_cupid`, `operator` (`revoke_reward`, `revoke_badge` arrastra dependientes), `service` (tarjeta pública con marcas; alias), `context` (`rewards`).
- Migración **`0011_rewards`**: `reputation_rewards` (`UNIQUE (account_id, reward_id, occurrence)`, CHECK de fechas y motivo, índices parciales de caducidad y visibilidad), `reputation_spotlight_runs/entries`, columnas `spotlight_opt_in`/`spotlight_opted_in_at`, CHECK ampliados del ledger y de cursores; encola a los Cupidos existentes. Reversible: la bajada elimina solo lo de la Fase 11.
- CLI: `make rewards-stats`, `make rewards-revoke CUPID= REWARD= [OCCURRENCE=] REASON=fraud_confirmed|technical_error ACTOR= CONFIRM=yes`, `make spotlight-rebuild`; `make reputation-process` incluye caducidad y «Descubrir».

**Endpoints (`/api/v1/cupid`, rol Cupido; OpenAPI y tipos TS generados)**

| Método y ruta | Uso |
|---|---|
| `GET /rewards` | Catálogo con estado, requisitos, concesión vigente, `activeCount`, `unlockedCount`, `nextReward`, `paused`, `onHold`, celebraciones pendientes y estado de «Descubrir» |
| `GET /rewards/{rewardId}` | Detalle con todas mis concesiones (404 `reward_not_found`) |
| `GET /rewards/history?cursor&limit` | Historial paginado (422 `invalid_cursor`) |
| `PUT /rewards/seen` | Marca celebraciones vistas (idempotente; ids ajenos ⇒ 0) |
| `PUT /spotlight-participation` | Alta/baja voluntaria en «Descubrir» |
| `GET /discover` | Ejecución vigente de «Descubrir» (≤ 12 tarjetas, sin paginación) |
| `GET /public/{handle}` | Tarjeta pública por clasificación o «Descubrir» (`position` nullable, `recognitions`, `spotlight`; 404 uniforme) |

**Móvil (`apps/mobile/src/`)**: `domain/rewards.ts`, `data/api/apiRewardsRepository.ts`, `features/rewards/` (centro, detalle, historial, celebración, interruptor, «Descubrir»), rutas `app/rewards/{index,[rewardId],history}.tsx`; enlace «Recompensas» en la tarjeta de reputación y en la pestaña «Ranking»; perfil público con marcas. Sin repositorio mock: en la demo no aparece.

## Revisión independiente (subagente C) y correcciones

| Hallazgo | Gravedad | Resolución |
|---|---|---|
| C-01 El tope por nivel ganaba a «nunca dos ejecuciones seguidas si otros esperan» | Media | **Corregido** en `domain/spotlight.select`: primero los descansados (con diversidad), luego el resto. Prueba `test_resting_beats_level_diversity` |
| C-02 Con «Descubrir» activo, salir y volver a la clasificación conservaba el alias | Baja | **Corregido**: entrar en la clasificación siempre rota el alias. Pruebas `test_joining_the_ranking_always_rotates_the_handle` y `test_the_alias_is_shared_and_rotates_on_entering` |
| C-03 Durante el enfriamiento por fraude no había explicación | Baja | **Corregido**: `onHold` en `GET /rewards` y aviso neutro en la app (pruebas de API y Jest) |
| C-04 `nextReward` podía proponer una recompensa que exige una insignia revocada | Baja | **Corregido** (prueba en `test_sustained_quality_is_lost_with_a_fraudulent_badge`) |
| C-05 La eliminación de cuenta no toma el bloqueo del Cupido | Baja | Aceptado como en la Fase 10 (C-08): las FK `ON DELETE CASCADE` impiden concesiones huérfanas (el `INSERT` concurrente falla y se reintenta) |
| C-06 `IN` sin trocear en «Descubrir» | Info | **Corregido**: lotes de 5000 en `active_sections` |
| C-07 Con pocos candidatos el tope semanal deja «Descubrir» vacío varios días; forzar la reconstrucción consume tope | Info | **Aceptado y documentado**: el tope es estricto a propósito (frecuencia máxima por persona). Ajustable en `rwd-1` |
| C-08 Campos de la política sin uso | Info | **Corregido**: retirados (la política no se había publicado) |
| C-09 Comentario inexacto «Reads never grant» | Info | **Corregido** |

Además, durante la integración: la regla «una ventana por nivel solo si supera a todos los ya premiados» (que el subagente A había puesto en la aplicación) pasa al dominio puro, con prueba.

## Resultados reales (2026-12-24)

**Automatizado (entorno cloud, PostgreSQL 16 + PostGIS reales)**
- `ruff check`, `ruff format --check` y `mypy --strict` (573 ficheros): limpios. `make contracts-check`: al día. `alembic check`: sin deriva.
- `tests/reputation/`: **152 passed** (dominio + PostgreSQL), con el código final.
- Suite completa de la API: pytest **2248 passed, 0 failed** (30 min 28 s, código final)
- Migración con datos (BD `cupid_e2e11`): `0011` sube, baja a `0010` conservando reputación (6) e insignias (35) y vuelve a subir; el procesamiento reconcede las 14 recompensas.
- Móvil: ESLint, Prettier, `tsc` limpios; Jest **1199/1199** (102 suites).

**Emulado (Chromium de escritorio con ventana/UA de móvil; no es Safari ni un iPhone)**
- `infra/e2e/phase11_app_browser.js` contra la API real sobre `cupid_e2e11` recién creada (escenario de la Fase 7 + `phase10_seed.py`): **38/38**, repetido con el código final. Incluye: catálogo y estados, ventana de 30 días en UTC, celebración que se marca vista y no se repite, ninguna ruta para concederse nada (405), 404/422, `seen` con ids ajenos sin efecto, «Descubrir» solo con consentimiento, baja inmediata, no verse a uno mismo, tarjeta pública sin fotos ni posición, interruptor desde la app, detalle, historial, pestaña «Ranking», 320×568 (pie visible), iPad, revocación por CLI (simulacro, motivo general, sin reconcesión, la marca desaparece de lo público) y registro de la API sin errores 500.
- Capturas en `docs/phases/screenshots/11/`. Nota: en la captura de la celebración el botón principal muestra el anillo de foco porque Chromium aplica `:focus-visible` al foco programático del `Modal` tras cargar la página sin interacción previa (igual que «¡Habéis conectado!»); al llegar tocando no aparece.

**Dispositivo físico**: ⏳ pendiente (batería W1–W14 del README).

## Limitaciones y deuda técnica

- Sin benchmark de volumen de «Descubrir» ni de la concesión (pendiente de la Fase 13); consultas acotadas e indexadas.
- Con pocos Cupidos con visibilidad, el tope semanal deja «Descubrir» vacío parte de la semana (C-07); aparecer revela que alguien subió de nivel hace poco (dato que ya es público para quien consiente).
- Un cambio de condiciones del catálogo se aplica a todos en el barrido diario (≤ 24 h).
- Las concesiones de Cupidos existentes llegan en el primer recálculo tras la migración (≤ 60 s); mientras, ven «Se activará en unos minutos».
- Textos, nombres de recompensas y duraciones pendientes de revisión de producto; información al usuario y base jurídica pendientes de revisión jurídica.
- Recompensas y «Descubrir» solo por CLI para operadores (sin panel).

## Cómo validar

1. Automatizado: `make check` (requiere `make services`).
2. Emulado: crear `cupid_e2e11` con PostGIS, `alembic upgrade head`, `SYNTHETIC_PASSWORD=… python -m cupid_api.devtools.connections.scenario setup --yes --pre-accept Lucía`, `python ../../infra/e2e/phase10_seed.py`, `python -m cupid_api.modules.reputation.cli reprocess --all`, API con `REPUTATION_INTERVAL_SECONDS=0` sobre esa BD, web exportada (`EXPO_PUBLIC_API_URL=http://localhost:8000 npx expo export --platform web`) servida en `:8081` (con *fallback* a `index.html`), y `SYNTHETIC_PASSWORD=… node infra/e2e/phase11_app_browser.js`.
3. Dispositivo: batería W1–W14 del README.

## Registro

- **2026-12-24 · 11A.** Auditoría; dominio y 24 pruebas en verde; esquemas y rutas (`make contracts`); ADR 0026 y contrato 11. Subagentes A y B lanzados en paralelo.
- **2026-12-24 · 11B/11C.** Backend (informe A: 149 pruebas de reputación) y móvil (informe B: Jest 1198/1198) integrados; contratos al día.
- **2026-12-24 · 11D.** E2E emulado 38/38; primera suite completa con fallos por ejecución concurrente sobre `cupid_test` (chat) y un fallo real (lista cerrada de rutas de `security/phase6`, ampliada); revisión C (9 hallazgos, ninguno alto): 7 corregidos con prueba, 2 aceptados; E2E repetido 38/38. Sin commit (no autorizado). No se empieza la Fase 12.
