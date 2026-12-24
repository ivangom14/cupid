# Fase 11 — informe del subagente A (backend)

## Archivos
Nuevos: `apps/api/migrations/versions/0011_rewards.py`; `modules/reputation/application/{rewards,spotlight}.py`; `tests/reputation/db/{test_rewards,test_spotlight,test_rewards_api}.py`.
Modificados: `modules/reputation/application/{rewards_service,service,recompute,processing,store,operator,context}.py`, `cli.py`, `infrastructure/models.py`, `tests/reputation/db/{conftest,helpers,test_migration}.py`, `Makefile` (`rewards-stats`, `rewards-revoke`, `spotlight-rebuild`).
No modificados por A: `domain/rewards.py`, `domain/spotlight.py`, `presentation/{schemas,routers}.py`, `lifecycle.py` (le basta `purge_cupid`). No se creó `infra/e2e/phase11_seed.py` (opcional).

## Decisiones y desviaciones
1. `context.py` (no estaba en la lista exclusiva, pero §2.2 lo exige): `ReputationContext.rewards` con valor por defecto.
2. `_current` (ahora `current_row`) **no** recalcula por falta de recompensas: solo conceden los recálculos; la migración encola a los Cupidos existentes y mientras tanto ven `available` (C-06). No hay columna de versión del catálogo de recompensas: un cambio de catálogo lo aplica el barrido diario.
3. Corrección sobre el dominio, hecha en la capa de aplicación: una ventana por nivel solo se concede para un nivel **superior** a todos los ya premiados (antes, tras saltar 3→5, un descenso a 3 abría una ventana `level-3`).
4. Durante el enfriamiento por fraude nada figura como `available` y `nextReward` es null (también en pausa).
5. `nextReward`: primero las bloqueadas con requisito de nivel, por menos niveles restantes (empate: orden del catálogo); las de solo insignias, si no queda ninguna de nivel; las de nivel máximo ya superado, fuera.
6. `unlockedCount` cuenta recompensas distintas con alguna concesión no revocada (no concesiones).
7. `spotlight.eligibleSections` refleja las ventanas sin revocar ni vencer aunque haya pausa (`missing` incluye `paused`).
8. `revoke_reward` devuelve el número de concesiones afectadas. Solo la revocación de insignia por fraude (no `technical_error`) arrastra recompensas.
9. Funciones de `service.py` pasan a públicas (`require_cupid`, `current_row`, `earned_badges`, `as_earned`, `public_recognitions`).
10. Los tipos de cursor `spotlight` y `reward_expiry` se admiten en el CHECK pero no se usan (la última ejecución y el índice parcial bastan).

## Resultados reales
- `ruff check`: sin errores · `ruff format --check`: 587 archivos · `mypy src tests`: 573 archivos, sin errores.
- `pytest tests/reputation`: **149 passed** (BD limpia y también `cupid_test`).
- Migraciones + `tests/identity`, `safety`, `moderation`: 425 passed y 2 errores causados por ejecutar con `-p no:logging`; esas 2 pruebas pasan sin la opción. La suite completa de la API **no** se ejecutó.
- `alembic check` en BD migrada: sin operaciones pendientes. `make contracts-check`: al día. CLI `process`, `rewards-stats`, `spotlight`, `rewards-revoke` (simulacro sin concesiones) probada contra una BD de pruebas.

## Aviso de entorno
`cupid_test` estaba en `head` sin `ix_chat_conversations_last_message` ni `ix_evaluations_invalidated` (de la 0010, probablemente aplicada antes de añadirlos), lo que hacía fallar `test_migration`. Creé los dos índices en `cupid_test`. Conviene comprobar la BD de desarrollo: si está igual, `downgrade` de la 0010 y `alembic check` fallarán.
