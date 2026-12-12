# ADR 0016 — Motor de emparejamiento: índice de candidatos, generación híbrida acotada y asignaciones temporales

- Estado: aceptada (Fase 5A, 2026-12-11)
- Relacionadas: [0001](0001-monolito-modular-y-monorepo.md), [0004](0004-postgresql-fuente-de-verdad.md), [0011](0011-sin-intenciones-y-preferencias-como-limites.md), [0014](0014-almacenamiento-de-fotos.md), [0015](0015-persistencia-de-perfiles-y-sincronizacion.md) · contrato [05](../phases/contracts/05-contract.md)

## Contexto

La Fase 5 genera parejas candidatas entre personas que buscan pareja y las asigna a Cupidos, sin votos (Fase 6) ni matches (Fase 7). Debe ser determinista, explicable, configurable, sin IA, recíproco en género/edad/distancia y acotado: con 100.000 personas habría ~5.000 millones de pares posibles, que no se pueden comparar ni almacenar. Los datos de elegibilidad están repartidos entre `identity` (cuenta, fecha de nacimiento, consentimiento), `profiles` (rol, género, preferencias, municipio) y `photos` (fotos listas), y la regla del monolito modular impide leer tablas de otro módulo.

## Alternativas de generación

| | A · Bajo demanda | B · Periódica | C · Híbrida (reserva acotada) |
|---|---|---|---|
| Latencia para el Cupido | Peor (busca y genera en la petición) | Mejor (ya hay parejas) | Buena: casi siempre hay reserva; solo se genera en línea, acotado, si se agota |
| Complejidad | Baja | Media (proceso y planificación) | Media: el mismo generador idempotente se usa desde el bucle, la CLI y la reposición |
| Recursos | Picos por petición; repetido por cada Cupido | Constantes, aunque nadie use la app | Proporcional al uso, con presupuestos por ejecución |
| Frescura | Alta | Depende del intervalo | Alta: la sincronización por eventos invalida al instante y el bucle completa |
| Escalabilidad | Mala con muchos Cupidos concurrentes | Buena | Buena; el bucle puede pasar a un *worker* aparte sin cambiar el modelo |
| Mantenimiento | Sencillo | Sencillo | Sencillo si el generador es una única función idempotente |

## Decisión

1. **Modelo híbrido acotado (C)**: `run_generation` es una única función idempotente con presupuestos (semillas por ejecución, filas examinadas por semilla, parejas por semilla, parejas activas por persona). La llaman un bucle dentro de la API (como el mantenimiento de fotos; intervalo configurable, 0 lo desactiva), `make matchmaking-generate` y, de forma acotada y sin esperar a otro proceso, la reposición bajo demanda de un Cupido sin parejas. Exclusión mutua con `pg_try_advisory_xact_lock`; la unicidad del par canónico protege además frente a carreras. Sin Redis, colas, Celery ni Kubernetes: no hay mediciones que los justifiquen.
2. **Índice de candidatos propio** (`matchmaking_candidates`): una fila por persona **visible** con lo mínimo para buscar (género, fecha de nacimiento, preferencias, municipio y su `geography`, ids de intereses/estilo/rasgos, versiones y contadores). Lo escribe solo `matchmaking` a partir de la interfaz pública de `profiles` (`matchmaking_facts`, que reutiliza `compute_eligibility`: la regla de elegibilidad sigue centralizada). Permite consultas indexadas en una sola tabla sin romper los límites entre módulos y facilita extraer el motor en el futuro. Contiene datos sensibles (género, preferencias): mismo tratamiento que `profiles` (solo servidor; se borra con la cuenta o al retirar el consentimiento).
3. **Sincronización en la misma transacción** mediante un hub de cambios en `core` (`AccountChangeHub`) al que publican `profiles` y `photos`, y los oyentes de ciclo de vida de `identity` (eliminación, consentimiento). Una reconciliación por lotes cubre lo que no publica (deshabilitar por CLI, cumpleaños que sacan a alguien del rango global). Además, **toda entrega revalida en vivo** con los datos de origen: el índice puede quedarse corto, nunca autorizar de más.
4. **Búsqueda por semilla, acotada y rotatoria**: una consulta con todos los filtros recíprocos (géneros en ambos sentidos con lista vacía ≠ cualquiera, ventanas de fecha de nacimiento calculadas en Python con la misma regla de cumpleaños, `ST_DWithin` con la menor de las dos distancias), un presupuesto de filas examinadas y un cursor por semilla que continúa en la siguiente ejecución, de modo que ningún límite excluye a nadie para siempre. Las semillas se eligen por menos parejas activas y más antigüedad desde la última búsqueda.
5. **Parejas con identidad estable**: par canónico `(account_low < account_high)` con `UNIQUE`; estados explícitos (`active`/`invalidated`) y `revision`; una pareja que deja de cumplir se invalida (nunca se borra por regenerarla) y se reactiva en la misma fila si vuelve a cumplir. Base para un único match por pareja (Fase 7).
6. **Afinidad interna versionada** (0–1000, solo para priorizar, nunca mostrada ni presentada como probabilidad) y **mezcla de cubos** (afinidad alta, moderada, exploración determinista por hash con semilla, exposición) para no mostrar solo coincidencias evidentes; todo lo explorado cumple las restricciones. Proporciones iniciales justificadas por simulación (Fase 5E).
7. **Asignaciones temporales**: reserva con caducidad, límite de abiertas por Cupido (actual + precarga), `UNIQUE (pareja, Cupido)`, tope estricto de asignaciones por pareja y de exposición por persona y periodo; «generada», «asignada/entregada», «visualizada» (confirmada por la app) y «evaluada» (Fase 6) son estados distintos.
8. **Fotos de terceros solo a través de la asignación**: URL firmadas de corta duración ligadas a la asignación (sin id de foto ni clave de almacenamiento) y comprobación en BD en cada petición (asignación abierta, pareja activa, cuenta activa, foto lista).
9. **Configuración en código y versionada** (`EngineConfig.version` en cada pareja y asignación; JSON opcional): sin tabla mientras no exista un panel de administración.

## Consecuencias

- El coste de un cambio de perfil es O(parejas de esa persona), acotado por configuración; nunca se recalcula todo el sistema.
- Duplicamos datos sensibles en un índice interno: obliga a borrarlos con la cuenta y con la retirada del consentimiento (oyentes y pruebas).
- Las distancias son **entre centros de municipio**: aproximadas; dos personas del mismo municipio están a 0 km.
- Los límites de frecuencia siguen en memoria por instancia; con varias réplicas habrá que llevarlos a PostgreSQL o Redis (ADR futuro).
- La Fase 6 registrará votos sobre una asignación autorizada (`authorize_assignment`) y marcará `completed`; la Fase 11 podrá ajustar la prioridad de exposición (participación como Cupido) desde la configuración sin cambiar el modelo.
