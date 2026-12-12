# Informe D2 — datos sintéticos, escenario de aceptación, E2E y rendimiento (Fase 5)

El subagente D2 se detuvo a mitad del trabajo por un límite de uso de la API. El orquestador terminó, revisó y validó todo lo que se describe aquí. Los archivos son exclusivos según el contrato §9.

## Archivos

- `apps/api/src/cupid_api/devtools/matchmaking/common.py`: guardas, conexión, contexto y utilidades de siembra.
- `seed.py`: generador masivo. Usa `COPY` y la población de `population.py`.
- `clean.py`: limpieza selectiva por dataset.
- `scenario.py`: escenario del iPhone y sus cambios.
- `bench.py`: rendimiento sobre PostgreSQL real.
- `apps/api/tests/devtools/{conftest.py,test_seed_clean.py}`: 12 pruebas con PostgreSQL real.
- `infra/e2e/phase5_matchmaking.py`: E2E contra uvicorn y PostgreSQL reales.
- `infra/postgres/init/02-create-bench-db.sql`: crea `cupid_bench` y `cupid_e2e5` con PostGIS, solo en volúmenes nuevos.
- Objetivos `matchmaking-*` del `Makefile`.
- [docs/matchmaking/performance.md](../../matchmaking/performance.md).

## Generador y limpieza

- **Solo desarrollo.** `check_target` se niega en estos casos, antes de conectar:
  - `APP_ENV` es staging o producción;
  - el host de la base no es de loopback;
  - el nombre de la base no sigue el patrón `cupid*`, o contiene prod/live/staging.

  Siempre imprime la base de destino.
- **Confirmación.** Sin `--yes` no escribe nada (código de salida 2). `--dry-run` calcula y muestra lo que haría sin escribir.
- **Marcado e idempotencia.**
  - Cada cuenta queda marcada en `dev_synthetic_accounts(dataset, seed)`.
  - Las direcciones son `mm-<dataset>-<n>@example.com`; los nombres de pila son ficticios.
  - Volver a sembrar con la misma semilla no duplica nada y da lo mismo.
  - Las fotos son las de la demo (ilustraciones ficticias de `assets/demo-photos`) y pasan por el pipeline real (WebP sin metadatos). También se puede sembrar sin fotos.
- **Limpieza selectiva.** `clean --dataset X` borra solo las cuentas de ese dataset: la condición `id IN (SELECT … dev_synthetic_accounts WHERE dataset = X)` va dentro del propio `DELETE`. Borra también sus ficheros de foto y recuenta las parejas de las personas que siguen. Nunca toca cuentas no marcadas; hay prueba de ello.
- **Escenario `escenario`.** Lo forman 21 personas ficticias (detalle en el documento de fase, §Escenario):
  - Cupido solo: 2.
  - Busca pareja con «Busco pareja» desactivado: 1.
  - Sin foto: 1.
  - Sin consentimiento: 1.
  - Compatibles en Madrid: 10.
  - Mujeres que buscan mujeres: 2.
  - Barcelona: 2.
  - Incompatibles por edad o distancia: 2.

  Los cambios del escenario (`prefs`, `seeking-off/on`, `add`) pasan por los servicios de aplicación reales (`ProfileService`), así que publican en el hub e invalidan como lo haría la app.

## Hallazgo de rendimiento corregido

- **Deuda de la Fase 4.** La clave foránea autorreferente `profile_photos.replaces_photo_id` (`ON DELETE SET NULL`) no tenía índice. Al borrar una cuenta, cada foto borrada recorría toda la tabla `profile_photos`, así que borrar cuentas crecía como O(fotos²).
- **Cómo se vio.** Limpiar 30.000 cuentas sintéticas con unas 54.000 fotos tardaba unos 106 s por cada lote de 1.000 cuentas. Con el índice, las 26.000 cuentas restantes se borraron en menos de 20 s.
- **Corrección.** Índice parcial `ix_profile_photos_replaces_photo_id … WHERE replaces_photo_id IS NOT NULL`, en la migración 0005 y en el modelo.
- **Sin corregir.** La otra clave foránea sin índice es `matchmaking_candidates.locality_id`, que apunta a un catálogo que no se borra. No se cambia.

## Rendimiento

Resultados, entorno, límites y cómo repetir las mediciones: [performance.md](../../matchmaking/performance.md).

## Validación

Los resultados de las pruebas del bloque se recogen en el documento de fase (§Resultados), con el número real de cada ejecución.
