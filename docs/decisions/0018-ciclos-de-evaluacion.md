# ADR 0018 — Ciclos de evaluación: identidad estable de la pareja y reevaluación por cambios materiales

- Estado: aceptada (Fase 6A, 2026-12-12)
- Relacionadas: [0016](0016-motor-de-emparejamiento-hibrido-acotado.md), [0017](0017-evaluaciones-comunitarias-y-respaldo.md) · contrato [06](../phases/contracts/06-contract.md)

## Contexto

Los perfiles cambian. Una pareja no debe conservar para siempre votos sobre perfiles completamente distintos, pero cambiar una palabra de la biografía (o alternar «Busco pareja») tampoco debe borrar los votos negativos. La pareja A–B conserva su identidad (`matchmaking_pairs`, par canónico): no se crean parejas nuevas por editar un perfil.

## Decisión

1. **Ciclo** = periodo de evaluación de una pareja. `matchmaking_pairs.evaluation_cycle` (empieza en 1) es el ciclo vigente; cada ciclo tiene su fila en `evaluation_pair_cycles` (agregados, estado) y los votos y asignaciones llevan su ciclo. `UNIQUE (pareja, Cupido, ciclo)` en asignaciones y votos: un Cupido evalúa una pareja **una vez por ciclo**.
2. **Tres clases de cambio** (política `cyc-1`, versionada en `CyclePolicy`):

| Clase | Ejemplos | Efecto |
|---|---|---|
| **Invalidante** | Preferencias o edad que rompen la compatibilidad recíproca, distancia fuera de límites, «Busco pareja» desactivado, consentimiento retirado, sin foto, cuenta deshabilitada/eliminada | `matchmaking` invalida la pareja (ya existía). El ciclo **no** se reinicia: si la pareja vuelve a ser compatible, se reactiva en el **mismo** ciclo con sus votos |
| **Material** | Foto principal distinta o conjunto de fotos con Jaccard < 0,5; biografía con Jaccard de palabras < 0,5; intereses + estilo de vida + rasgos con Jaccard < 0,5; preguntas con Jaccard < 0,5; cambio de municipio | Puede abrir un **nuevo ciclo** si se cumplen las condiciones del punto 3 |
| **Menor** | Retocar unas palabras, reordenar o reencuadrar fotos, añadir un interés, cambiar preferencias que siguen siendo compatibles, cumplir años | Nada: los votos siguen valiendo |

3. **Condiciones para abrir un ciclo nuevo** (todas): el ciclo vigente tiene al menos un voto (si no, no hay nada que reevaluar), han pasado `min_cycle_interval_days` (14) desde su apertura, el número de ciclos no supera `max_cycles` (3) y la pareja está activa. Si el cambio llega antes del plazo, se anota `material_change_at` y la comprobación periódica abre el ciclo cuando toca. Además, un ciclo con votos **caduca** a los `max_cycle_age_days` (180): se cierra como `expired` y, si quedan ciclos, se abre otro.
4. **Huella de presentación** («lo que vieron los Cupidos»): se captura por miembro al **primer voto** del ciclo (`baseline`) y se compara con la actual. Guarda solo identificadores y *hashes*: ids de fotos listas en orden, *hashes* truncados (SHA-256, 8 hex) de las palabras normalizadas de la biografía y de las preguntas, ids de etiquetas y municipio. No guarda texto.
5. **Al abrir un ciclo**: el anterior pasa a `superseded` (o `expired`) y se conserva entero (histórico); sus asignaciones abiertas se cierran (`new_cycle`); `assigned_count` de la pareja vuelve a 0 (el tope por pareja es por ciclo); el nuevo ciclo empieza `pending`. Los Cupidos del ciclo anterior pueden volver a recibir la pareja.
6. **Detección**: un oyente de `evaluations` en el hub `core.account_changes` (O(parejas de esa persona) ≤ 30) y la comprobación periódica del bucle de la API (`make evaluations-cycles` en la CLI).

## Por qué es difícil de manipular

- Alternar roles, consentimiento o preferencias invalida y reactiva en el **mismo** ciclo.
- Un cambio material solo reinicia tras 14 días, como mucho 2 veces (3 ciclos), y el histórico queda.
- Los umbrales de Jaccard exigen cambiar al menos la mitad de lo que se veía.

## Consecuencias

- Los Cupidos pueden volver a evaluar una pareja en un ciclo nuevo; el histórico permite auditar qué cambió y cuándo.
- La Fase 7 solo considera el ciclo vigente.
