# Informe del subagente D — seguridad, escenario, E2E y rendimiento (Fase 7)

## Aclaración sobre las bases de datos
Al empezar, **sí ejecuté `pytest` dos veces contra `cupid_test`** por error: la variable `TEST_DATABASE_URL` no persiste entre llamadas de shell y la omití en dos comandos (los dos primeros de `tests/security/phase7/test_access.py`); de ahí los deadlocks de `TRUNCATE` del orquestador. Desde entonces todos los `pytest` llevan `TEST_DATABASE_URL=…/cupid_test_d` en el mismo comando. Bases usadas: `cupid_test_d` (pytest), `cupid_e2e7` (E2E), `cupid_bench7` (benchmark) y `cupid_scen7` (prueba del escenario; creada por mí, se puede borrar). No he borrado otras.

## Archivos (solo fila D del §8, más Makefile)
- `apps/api/tests/security/phase7/{__init__,conftest,helpers,test_access,test_privacy,test_state_abuse,test_races,test_media}.py`
- `apps/api/src/cupid_api/devtools/connections/{scenario,seed,clean,bench}.py` (+ `simulate.py` de A, intacto)
- `infra/e2e/phase7_connections.py`
- `docs/connections/performance.md`
- Makefile (objetivos nuevos): `connections-scenario`, `-scenario-show`, `-scenario-reset`, `-seed`, `-clean`, `-bench-db`, `-e2e`, `-bench`.

## 1. Revisión de seguridad
`tests/security/phase7`: **99 pruebas, 99 pasan** (167 s, `cupid_test_d`; última ejecución completa tras todos los cambios). Cubren:
- 401 en las 13 rutas; identidad solo del token (X-Dev-User-Id, X-Account-Id, query);
- campos extra en cuerpos (10 variantes) y decisiones u operationId inventados ⇒ 422 sin efecto;
- BOLA: recomendación ajena/inexistente/ids de cuenta, oportunidad o pareja ⇒ mismo 404 byte a byte; operaciones y matches ajenos ⇒ mismo 404;
- ningún camino que cree/edite matches (OpenAPI + métodos 405 + «aceptar en nombre de»);
- **privacidad**: instantáneas de Ana idénticas si Ben vio / rechazó / deshizo / aceptó (feed, detalle, errores de reversión, `matches`); recibos idénticos según lo que hizo Ben; orden del feed independiente; 410 idéntico tras caducar con un rechazo en vigor; JSON sin campos prohibidos ni ids ajenos; finalización sin «quién»; logs sin correos;
- estado: operationId (por cuenta, reutilización, replay tras retirar), undo (ventana, solo la última, tope de 3), recover (una vez), aceptación antigua nunca reutilizada tras caducidad, la generación no resucita ni recrea (memoria de rechazo), invalidación por fraude, retirada de consentimiento, cuenta deshabilitada/eliminada, conexión finalizada no se recrea, celebración por persona y única;
- carreras por HTTP (aceptaciones simultáneas ×4, retirada vs aceptación ×4, mismo operationId ×8, tormenta de 12 peticiones, finalización doble) y restricciones de BD (UNIQUE A-B ≡ B-A, autoemparejamiento, 2.º match, estados incoherentes);
- fotos: otra superficie de firma (`/media/photos`, `/media/assignments`, `/matches`), exp/firma manipulados (mismo 404), firma caducada, recomendación caducada o ya `matched`, match finalizado/deshabilitado.

### Hallazgos (ninguno bloqueante; no hay `xfail`)
| Id | Sev. | Hallazgo | Estado |
|---|---|---|---|
| D-06 | **Media (rendimiento)** | `run_generation` recorre **todas** las parejas `supported` (también las ya bloqueadas o con oportunidad): 47 s con 100.300 parejas (el bucle es de 60 s). Lineal ⇒ se pasaría del intervalo con ~130k respaldadas. | Propuesta: `supported_pairs(only_unlocked=True)` + índice parcial. Medido en `docs/connections/performance.md`. |
| D-01 | Baja | Una cuenta **deshabilitada temporalmente** hace que la revalidación en vivo de la *otra* persona cierre la oportunidad como `invalidated` para siempre (re-habilitar no la recupera). No filtra nada (410 genérico), pero se pierde una recomendación recuperable. Test que documenta: `test_finding_d01_…`. | Decisión de producto: no invalidar por `disabled`, o dejarla pausada. |
| D-05 | Baja (herramienta) | `connections reconcile` marca `wrong_participant_count` en una oportunidad `matched` cuando una de las dos cuentas se eliminó (a propósito, ADR 0020 §9) y sale con código 1. | Excluir las `matched` con cuenta eliminada del chequeo. El E2E lo acepta explícitamente. |
| D-04 | Info | La BD no impone «exactamente 2 participaciones por oportunidad» (solo UNIQUE oportunidad+cuenta); lo garantiza la aplicación y lo detecta `reconcile`. No explotable por la API. | — |
| D-02 | Info | El MAC hex de las URL firmadas se compara con `sig.lower()` (acepta mayúsculas). Mismo MAC, sin impacto. | — |
| D-03 | Info | `recover` dentro de la ventana de deshacer se comporta como `undo` (no gasta la recuperación): coincide con `rules.py`, pero el ADR podría decirlo explícitamente. | — |

Comprobado sin fallos: no hay forma de crear match directo; un 410 nunca revela el rechazo ajeno; el orden del feed no depende de la otra persona.

## 2. Escenario y herramientas
- `make connections-scenario [PRE_ACCEPT=Lucía]`: reutiliza el dataset `escenario` de las Fases 5/6 (+≥6 Cupidos «CupidoN»); los Cupidos votan «Flechazo» por `top_up` + `record_evaluation` hasta `supported` en Lucía+Hugo, Nuria+Diego y Sara+Marcos (`--also-target` añade más); la oportunidad la crea `generate_for_account` (vía perezosa real); `--pre-accept/--pre-decline` deciden por `decisions.decide`. Nunca se inserta un match ni una oportunidad a mano.
- `connections-scenario-show`, `-scenario-reset` (limpia conexiones + votos + dataset de matchmaking y rehace), `connections-seed` (DRY_RUN=1, TARGETS, PRE_ACCEPT, PRE_DECLINE), `connections-clean` (simulacro por defecto; `CONFIRM=yes` aplica).
- Guardas comprobadas: rechazan `APP_ENV=production`, BD `postgres` («no parece de desarrollo») y host no local; `clean` solo borra oportunidades/matches/operaciones donde **ambas** cuentas son sintéticas del dataset y libera los bloqueos de pareja (cuenta las conexiones con cuentas reales que conserva).
- Ejecutado en `cupid_scen7`: setup (3 parejas `supported`, 3 oportunidades, Lucía interesada), clean (dry-run, apply), reset, `reconcile` limpio.

## 3. E2E real (`make connections-e2e`, `cupid_e2e7`)
`uvicorn` + PostgreSQL reales, por HTTP: **83 comprobaciones, todas OK en ~34 s** (se vacía la BD de pruebas al empezar, porque las cuentas eliminadas dejan lápida). Cubre:
1. siembra con servicios reales (6 parejas respaldadas, 12 participaciones, 0 matches);
2. principal Lucía+Hugo: A acepta ⇒ sin match; el feed de B es idéntico; B acepta ⇒ un único match; ambos lo ven con `celebrate`; fotos 200; `already_matched`; celebrated una vez por persona (idempotente, independiente); **reinicio de uvicorn** ⇒ persiste; Cupido positivo ve su contribución sin datos privados; finalizar ⇒ la otra ve «ended» sin perfil ni quién, fotos 404; la generación no resucita la pareja;
3. rechazo (Nuria+Diego): feed idéntico, caducidad (BD desplazada + CLI `expire`) ⇒ `declined`, memoria de rechazo, no se recrea, la aceptación antigua no se reutiliza;
4. sin respuesta (Sara+Marcos): 410 `recommendation_expired` para ambos, pareja liberada;
5. retirada (Irene+Álvaro): interés retirado no cuenta; volver a aceptar ⇒ match;
6. aceptaciones simultáneas (hilos, Gema+Olga) ⇒ un `matchId`; consentimiento retirado ⇒ conexión finalizada, `consent_required`/`not_seeking` sin ítems;
7. pareja invalidada por preferencias (Berta+Biel) ⇒ 410 idéntico; cuenta eliminada (Irene) ⇒ sin participaciones colgando; `reconcile` y `stats`.
Nota: la caducidad se simula desplazando `expires_at` (el reloj de uvicorn es el real).
Latencias HTTP (p50, ms): feed 52, decisión 26, matches 18, detalle 12, impacto 30, borrar cuenta 147 (muestras pequeñas).

## 4. Rendimiento (`make connections-bench SIZES=1000,10000,100000`, `cupid_bench7`)
Ejecutado 1k, 10k y 100k (**1M no ejecutado**). Cifras completas, EXPLAIN y tamaños en `docs/connections/performance.md`. Resumen (p50/p95 ms, 1k → 100k oportunidades; 4 vCPU, 16 GB, un proceso cliente):
- feed 35/41 → 51/57; decisión nueva 15/20 → 21/27; replay 1,3 → 2,0; creación del match (2.ª aceptación) 19/24 → 29/39; lista de matches 10/13 → 13/17; «Mi impacto» 11/14 → 15/19; generación perezosa 22/30 → 31/42.
- Dos aceptaciones simultáneas sobre la misma pareja: p50 36→44 ms, **0 violaciones**, 150/150 matches únicos, 0 duplicados, 0 fallos; 180 peticiones a la vez: ~62–67 req/s (cola del único proceso).
- EXPLAIN de todas las SELECT: <0,25 ms, sin `Seq Scan` grandes. Límite honesto: volumen generado con SQL (no demuestra la aceptación mutua), sin HTTP; D-06 medido.

## Comandos
```bash
export TEST_DATABASE_URL=postgresql+psycopg://cupid:cupid_dev_password@localhost:5432/cupid_test_d
cd apps/api && uv run pytest -q tests/security/phase7            # 99 passed
make connections-bench-db && make connections-e2e                # E2E (83 comprobaciones)
make connections-bench SIZES=1000,10000,100000 BENCH_ARGS="--out /tmp/conn.json"
make connections-scenario PRE_ACCEPT=Lucía && make connections-scenario-show
make connections-clean            # simulacro;  make connections-clean CONFIRM=yes
```

## Calidad
`uv run ruff check` y `ruff format --check` limpios en mis archivos (incluido `infra/e2e/phase7_connections.py`, con `# ruff: noqa: E501, S105` como el resto de scripts E2E); `uv run mypy src` ⇒ sin errores (215 ficheros). No he ejecutado la suite completa, ni hecho commit/push.

## Pendiente / sugerencias al orquestador
- Decidir D-06 (filtro `only_unlocked`), D-01 y D-05.
- Documentar en ADR 0020 §4 que `recover` dentro de la ventana equivale a `undo`.
- Borrar `cupid_scen7`, `cupid_test_b`, `cupid_test_d` (y las `cupid_e2e7`/`cupid_bench7` si no se necesitan) cuando termine la integración.
