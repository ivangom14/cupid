# ADR 0031: Pestaña «Logros», catálogo `rewards-2` (solo nombres) y celebración única

- Estado: propuesta (R3, 2026-12-29), **pendiente de validación del propietario**. Implementa la alternativa A · «Tu camino», aprobada el 2026-12-29.
- Relacionadas: [0025](0025-reputacion-niveles-insignias-y-ranking.md) (reputación, niveles, insignias y ranking), [0026](0026-recompensas-y-visibilidad-de-cupidos.md) (recompensas y «Descubrir Cupidos») y [0027](0027-notificaciones-y-comunicaciones.md) (notificaciones). Fase: [R3](../phases/R3-ranking-rewards-redesign-proposal.md).

## Contexto

La pestaña «Ranking» tenía 12 bloques compitiendo entre sí: posición, nivel con sello y tendencia, mensaje, cifras, recompensas, «Descubrir Cupidos», interruptor, requisitos, gráfica y «Cómo funciona». El siguiente paso quedaba a dos desplazamientos.

Tres nombres chocaban entre sí:

- «Cupido destacado» era a la vez el nivel 3, una sección de «Descubrir» y parte del nombre de dos recompensas.
- «Sello» era a la vez el tramo de calidad (`tier`) y la recompensa «Sello de confianza».

Además, al entrar se encadenaba un modal por recompensa sin ver.

El propietario aprobó estas decisiones:

- Rediseñar la pestaña con el nombre «Logros» y cuatro bloques: nivel y meta, tu camino, insignias y clasificación.
- Llevar «Cupidos destacados» a una pestaña «Descubrir» propia.
- Renombrar tres recompensas con «En temporada», «Promesas» y «Calidad: Buena».
- **No** cambiar el cálculo de reputación, el algoritmo del ranking, los niveles, los requisitos, las condiciones de desbloqueo, las reglas de recompensas, la BD ni la API.

## Decisión

1. **Catálogo `rewards-2`.** Sustituye a `rewards-1` y solo cambia textos de presentación. Los ids, categorías, tipos, beneficios, iconos, requisitos, duraciones, repetibilidad y `howTo` son idénticos, y la política sigue siendo `rwd-1`.

   | Id | `rewards-1` | `rewards-2` | Qué significa |
   |---|---|---|---|
   | `featured_frame` | Marco de Cupido destacado | **Marco de nivel** | Marco del monograma en la tarjeta pública al llegar al nivel 3 |
   | `level_spotlight` | Cupido destacado del mes | **Temporada en Descubrir** | 30 días de turnos en la sección «En temporada» por cada nivel nuevo ≥ 3 |
   | `rising_spotlight` | Nuevo Cupido con potencial | **Promesa de Cupido** | 14 días de turnos en la sección «Promesas» (insignia «Buen ojo», nivel ≤ 3) |

   Los ids de sección de «Descubrir» (`featured`, `rising`) no cambian. Sus títulos sí, en la app: «En temporada» y «Promesas».

   Las notificaciones guardan el nombre de la recompensa al capturarse (ADR 0027), así que las antiguas conservan el nombre anterior. Es correcto: el registro histórico no se reescribe.

2. **El tramo de calidad se muestra como «Calidad: …».** Por ejemplo «Calidad: Buena» en la tarjeta pública, y nunca como «Sello: …». En la pantalla principal y en las filas del ranking no se muestra. «Sello» queda solo para la recompensa «Sello de confianza» y su marca.

3. **Pestaña «Logros»** (`/reputation`, misma ruta), con cuatro bloques en este orden:
   - **Nivel y meta.** Bloque noche con un medallón en el color del nivel y un anillo de un segmento por requisito del siguiente nivel. Un segmento puede estar cumplido, parcial (solo los requisitos con cifras) o pendiente. Debajo, solo los requisitos que faltan, cuántos se cumplen y lo que se consigue al subir. Esto último se deduce del catálogo: las recompensas cuyo `min_level` es el siguiente nivel y las repetibles desde su mínimo.
   - **Tu camino** (`/rewards`). Los seis niveles en vertical, cada recompensa en el primer nivel que la da y aparte las que llegan con insignias.
   - **Insignias.** La vitrina muestra las tres últimas y la siguiente (la pendiente con más avance visible). La pantalla `/reputation/badges` es una cuadrícula de medallas con el detalle en una hoja.
   - **Clasificación.** Bloque secundario: posición, con quién se comparte y solo las subidas. Si aún no se puede entrar, explica cuándo se abre (nivel ≥ 3 y ≥ 10 resultados, las reglas vigentes). Si se puede, invita a entrar sin entrar solo.

   La pantalla `/reputation/ranking` tiene dos pestañas:
   - «General»: filas compactas sin calidad y con dos insignias como máximo.
   - «Descubrir»: las secciones «En temporada» y «Promesas».

   Los interruptores voluntarios (clasificación y «Descubrir») y el historial de recompensas van en «⋯ Ajustes de Logros». «Cómo se gana reputación» va en una hoja.

4. **Celebración única.** Las recompensas sin ver (`celebrate`), la subida de nivel y las insignias nuevas se agrupan en **una** tarjeta con un solo «Seguir», que envía **un** `PUT /cupid/rewards/seen` con todos los ids. Solo se muestra con la pestaña enfocada. Las microanimaciones son breves: el segmento del anillo recién cumplido se enciende, el medallón hace un «pop» al subir y la insignia nueva entra como una pegatina. Con «reducir movimiento» no hay ninguna.

   - La subida de nivel y las insignias nuevas se detectan **en el cliente**. Se comparan con una instantánea local, guardada por cuenta en `cupii.scope.<cuenta>.logros.seen.v1`, que solo contiene el nivel, el siguiente nivel, los ids de insignias recientes y los ids de requisitos cumplidos (ningún dato de terceros).
   - Sin instantánea previa (primera visita o dispositivo nuevo) no se celebra nada. Una bajada de nivel nunca se anuncia.
   - Es solo presentación: no crea notificaciones, eventos ni datos en el servidor. Por eso no exige cambios de API.

## Consecuencias

- La API solo cambia en los textos del catálogo y en su versión. Las pruebas de API comprueban `rewards-2`; las que comprueban notificaciones históricas siguen usando `rewards-1` a propósito.
- Las rutas `/rewards`, `/rewards/[id]` y `/rewards/history` se conservan, así que los destinos de las notificaciones siguen siendo válidos.
- Si un Cupido cambia de dispositivo, la primera visita no celebra hitos ya vividos. Las recompensas sí se celebran, porque su estado «vista» está en el servidor.
- Aplazado, a la espera de autorización (fase 2 de R3): «recomendaciones en juego» y el resumen mensual. Ambos requerirían API nueva y un ADR propio.
