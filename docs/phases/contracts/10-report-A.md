# Informe del subagente A (backend) — Fase 10

Resumen del informe entregado al orquestador (2026-12-23/24). Contrato: [10](10-contract.md) §2.

## Archivos
- Nuevos: `apps/api/migrations/versions/0010_reputation.py`; `modules/reputation/infrastructure/models.py`; `application/{store,recompute,ranking,processing,lifecycle,operator}.py`; `cli.py`; `service.py` (esbozos sustituidos) y `bootstrap.py` reescritos.
- Fachadas nuevas de solo lectura: `modules/{connections,chat,evaluations,profiles}/application/reputation_facts.py`.
- Ediciones pequeñas: `main.py` (lifespan), `core/config.py` (`reputation_interval_seconds=60`), `.env.example`, `Makefile` (8 objetivos `reputation-*`).
- Fuera de su lista, revisadas por el orquestador y aceptadas: `migrations/env.py` (import de modelos para la comprobación sin deriva), `tests/security/phase6/test_requests.py` y `tests/security/phase7/test_access.py` (inventario de rutas permitidas).
- Pruebas: `tests/reputation/db/` (50, PostgreSQL real).

## Desviaciones del contrato (aceptadas)
1. La fachada de conexiones devuelve su propio `ContributionRow` (connections no importa `reputation`); `recompute.py` lo convierte en `ContributionFact`.
2. El oyente de identidad se inserta justo antes de `ConnectionsLifecycle`, no en la posición 0 (el oyente del socket del chat sigue primero).
3. El ranking y el perfil público ocultan también a quien tenga un bloqueo en cualquier sentido con quien mira (más estricto).
4. `reputation_ranking_entries` tiene una columna extra `is_new`.
5. La revocación automática solo cuenta las invalidaciones por fraude posteriores a la concesión de esa insignia (`fraud_invalidations(since=…)`).
6. Al descongelar, `below_since` y `sustained_since` se desplazan lo que duró la congelación (ni envejece un descenso ni cuenta para «Trayectoria»).
7. La comparación «hace ~7 días» usa la ejecución más cercana entre las de al menos 6 días; sin ninguna, delta nulo.
8. Añadidos `cupids_with_evidence` (barrido) y `feedback_access` (en lugar de `feedback_side`).

## Resultados declarados
- Suite completa de la API: 2192 passed, 2 failed (inventarios de rutas); tras actualizarlos, esos dos ficheros + `tests/reputation`: 177 passed. Ruff, formato y mypy limpios; `make contracts` sin cambios.
- La verificación definitiva es la del orquestador (`make check`, ver el documento de la fase).

## Riesgos señalados
- El cursor del outbox avanza por id: un evento confirmado fuera de orden podría saltarse; el barrido diario lo recoge (≤ 24 h).
- `total` del ranking puede contar de más brevemente a cuentas deshabilitadas o sin rol (nunca se listan) hasta la siguiente ejecución.
- Un alta en el ranking aparece en la siguiente ejecución (≤ 60 min).
- Una anomalía queda abierta aunque su contribución desaparezca; la descarta un operador.
- El ledger conserva el id de una cuenta eliminada (solo códigos) hasta la purga de 730 días.
- Una lectura que recalcula en línea en carrera con la eliminación de la cuenta podría dejar una fila huérfana; el barrido la elimina.
- Sin benchmark de volumen.
