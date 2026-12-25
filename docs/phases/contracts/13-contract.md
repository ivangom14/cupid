# Contrato de trabajo — Fase 13 (auditoría integral y preparación para beta cerrada)

Orquestador: agente principal. Subagentes Sonnet de **solo auditoría** en el bloque 0 (no modifican código).

## Reglas comunes
- Verificar el **código real**; la documentación no es evidencia. Citar `ruta:línea` en cada hallazgo.
- Clasificar: CRÍTICO · ALTO · MEDIO · BAJO · INFORMATIVO, con escenario de explotación o fallo concreto y si es **reproducible** (y cómo).
- No ejecutar la suite completa de la API (la línea base la ejecuta el orquestador sobre `cupid_test`). Pruebas puntuales: `uv run pytest <ruta> -q` con `TEST_DATABASE_URL` apuntando a la BD asignada.
- Nada de red salvo registros de paquetes (auditoría de dependencias). Ningún commit, push, correo, push real ni servicio externo.
- Informe conciso en el archivo exclusivo asignado: resumen, tabla de hallazgos, falsos positivos descartados, lo que **no** se pudo verificar.

## Reparto (archivos exclusivos)
| Subagente | Alcance | Archivo exclusivo | BD de pruebas |
|---|---|---|---|
| A — Backend y BD | módulos, capas, transacciones, consultas N+1, índices frente a consultas reales, migraciones, retención, pool | `docs/phases/contracts/13-report-A.md` | `cupid_test_a` |
| B — Seguridad y privacidad | ASVS: autenticación, sesiones, autorización/IDOR/BOLA por ruta, WebSocket, fotos, exposición de campos, logs, secretos, configuración de producción, eliminación de cuenta | `docs/phases/contracts/13-report-B.md` | `cupid_test_b` |
| C — App móvil | MASVS: almacenamiento local, tokens, demo vs. cuenta, rendimiento de listas/imágenes, caché, accesibilidad, errores de red | `docs/phases/contracts/13-report-C.md` | — |
| D — QA y CI | cobertura de recorridos E2E, casos negativos, aislamiento y fragilidad, CI, contratos, preparación de pruebas de carga | `docs/phases/contracts/13-report-D.md` | `cupid_test_d` |

## Bloques siguientes (tras aprobar el plan)
Correcciones por el orquestador (o subagentes con archivos exclusivos que se asignarán aquí), pruebas de regresión, carga, documentación e informe final en [13-hardening-beta-readiness.md](../13-hardening-beta-readiness.md).

## Bloques 1–6 (implementación, autorizada el 2026-12-25 incluida B-01)
Bases de datos de prueba propias por agente; **nadie** ejecuta la suite completa salvo el orquestador al final.

| Agente | Alcance | Archivos exclusivos | BD |
|---|---|---|---|
| Orquestador | B-01, B-02, B-03/B-04 (hecho), B-08, migración `0013` (B-01 + índice A-08), integración, documentación | `core/config.py`, `main.py`, `entrypoint.sh`, `modules/identity/**` salvo `maintenance.py`/`bootstrap.py`, `modules/safety/**`, `modules/moderation/presentation/**`, `migrations/**`, `tests/settings_helpers.py`, `tests/safety/**`, `tests/identity/**`, `tests/test_config.py`, `docs/**` | `cupid_test` |
| O — Operación BD | A-02 timeouts, latidos de bucles + `/health/ready`, bucle de retención (A-01), B-05 (trazas en bucles), B-07 (techo de sockets sin autenticar) | `core/db.py`, `core/jobs.py` (nuevo), `health/**`, `modules/*/bootstrap.py` salvo `safety` e `identity` (O puede crear `identity/retention.py`), `modules/chat/realtime/**`, `modules/moderation/bootstrap.py`, `modules/moderation/application/retention.py`, `modules/connections/application/{retention,purge}*.py`, `tests/ops/**` (nuevo), pruebas de chat realtime | `cupid_test_a` |
| M — App | C-01…C-07 (+C-09/C-10 si es barato) | `apps/mobile/**` | — |
| Q — QA y carga | D-02/D-03, guarda de BD de pruebas (D-05), recorrido completo E2E en pytest, E2E en CI, script de carga | `infra/e2e/**`, `infra/load/**` (nuevo), `tests/conftest.py` (solo la guarda), `tests/e2e/**` (nuevo), `.github/**`, `Makefile` | `cupid_test_d`, `cupid_e2e*` |
