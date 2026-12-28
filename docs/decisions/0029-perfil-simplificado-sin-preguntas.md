# ADR 0029 — Perfil simplificado: «Sobre ti» con bio, ocupación y 10 intereses planos; sin preguntas, estilo de vida ni rasgos

- Estado: propuesta (S1, 2026-12-28) · **pendiente de validación del propietario**
- Relacionadas: [0009](0009-modelo-de-perfil-privacidad-y-sandbox.md), [0011](0011-sin-intenciones-y-preferencias-como-limites.md), [0015](0015-persistencia-de-perfiles-y-sincronizacion.md), [0016](0016-motor-de-emparejamiento-hibrido-acotado.md), [0018](0018-ciclos-de-evaluacion.md), [0023](0023-publicacion-y-moderacion-de-fotos-y-perfiles.md) · contrato [S1](../phases/contracts/S1-contract.md) · fase [S1](../phases/S1-simplified-profile-and-quips.md)

## Contexto

Hasta la Fase 13 el perfil tenía, además de información básica, fotos y preferencias: bio, profesión, **60 intereses en 12 categorías** (máx. 10), **13 opciones de estilo de vida** en 9 grupos (algunos exclusivos, máx. 6), **10 rasgos** (máx. 3) y **6 preguntas** con respuesta libre (máx. 3). Todo se guardaba en tablas propias (`profile_interests`, `profile_lifestyle`, `profile_traits`, `profile_prompts`), se copiaba al índice del motor (`matchmaking_candidates.lifestyle/traits`), alimentaba la afinidad `aff-1`, las «chispas», la huella de presentación de los ciclos (`cyc-1`: `tags` y `prompts`) y la moderación (`answer:<id>` como campo retirable). El propietario pide un perfil mucho más rápido de completar.

## Decisión

1. **Modelo**: información básica, fotos y preferencias **sin cambios**. «Sobre ti» = `bio` (≤ 300, opcional, con contador), `occupation` («A qué te dedicas», ≤ 50, libre, opcional) e `interests`.
2. **Catálogo `interests-2`** (única fuente: `profiles/domain/catalog.py`, exportado a `contracts/profile-catalog.json` y a los tipos TS): 10 ids estables `sport, music, travel, food, film_series, nature, technology, art_culture, reading, plans`, sin categorías; **máximo 5** (el sexto ⇒ 422 `too_many`); recomendados ≥ 3. Los textos visibles nunca son ids.
3. **Se eliminan** preguntas, estilo de vida y rasgos en todas las capas: tablas, columnas, índices, enumeraciones, validaciones, endpoints/campos (los cuerpos con esos campos ⇒ 422 por `extra="forbid"`), paso `prompts` del asistente, requisitos `prompts`/`lifestyle`, `exclusive_conflict`, campos retirables `answer:*`, generadores sintéticos, fixtures y pruebas.
4. **Requisitos**: obligatorios iguales; recomendados `bio`, `occupation` (nuevo), `interests` (≥ 3), `more_photos`.
5. **Motor**: afinidad **`aff-2`** = solapamiento de intereses (0,60) + proximidad (0,40), solo componentes conocidos para ambos; la compatibilidad recíproca y estricta (género, edad, distancia, consentimiento, elegibilidad, bloqueos, restricciones) **no cambia** y los intereses nunca filtran. «Chispas» solo en «Para ti»/conexiones: hasta 3 intereses comunes + «Viven cerca».
6. **Ciclos `cyc-2`**: huella sin `prompts`; `tags` = intereses.
7. **Migración `0014`** transforma, no descarta, lo que tiene equivalente: intereses antiguos → nuevos por su categoría (animales: «observar aves» → naturaleza; perros, gatos y protectoras se descartan), deduplicados, truncados a 5; mismo mapeo en el índice, en los borradores y en las huellas de los ciclos. Se borran avisos de moderación **abiertos** de `answer:*`. **No** se tocan evidencias ni auditoría de moderación (históricas, ADR 0022). `downgrade` recrea estructuras vacías: la pérdida de preguntas, estilo de vida y rasgos es **irreversible** (hacer `make backup` antes de migrar una instalación con datos).

## Consecuencias

- Onboarding más corto (un paso menos y un formulario «Sobre ti» de tres campos).
- Base de datos más ligera: −3 tablas (con sus índices) y −2 columnas del índice de candidatos.
- Un caso de moderación aún abierto sobre `answer:*` ya no puede aplicar «retirar campo» (el campo no existe): se cierra sin esa medida.
- Los ciclos marcados como cambio material **solo** por `prompts` antes de migrar conservan `material_change_at` y pueden abrir un ciclo nuevo.
- Las simulaciones y benchmarks anteriores del motor no son comparables (otra población sintética).
