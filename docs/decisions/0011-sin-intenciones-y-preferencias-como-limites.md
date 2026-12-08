# ADR 0011 — Sin intenciones sentimentales y preferencias como límites estrictos

**Estado.** Aceptada (2026-12-08, Fase 2E). Sustituye en [ADR 0009](0009-modelo-de-perfil-privacidad-y-sandbox.md) la sección `intent` del perfil, las intenciones de `preferences` y las preferencias «flexibles» (`strict.*`); el resto de 0009 sigue vigente.

**Contexto.** El propietario validó la Fase 2 en Safari (iPhone). Las intenciones («Qué buscas», «Qué buscan», «Intención imprescindible») sobraban y las preferencias resultaban recargadas: seis controles y tres interruptores de «imprescindible» que obligaban a decidir qué era flexible. Detalle en [phases/02E](../phases/02E-ux-refinement.md).

**Decisión.**
- **Se eliminan por completo las intenciones sentimentales:** modelo, validación, OpenAPI y contratos, tipos TS generados, dominio, repositorios, fixtures, asistente, edición, perfil, vista previa, tarjeta de Cupido, «Chispas en común», recomendaciones «Para ti» y completitud. **No queda ningún filtro invisible** que use datos que la persona ya no ve ni controla.
- **Preferencias:** `SearchPreferences { genders, anyGender, ageMin, ageMax, maxDistanceKm }`.
  - `genders` admite varios valores; `anyGender` («Cualquier género») es **exclusivo** con ellos (ambos a la vez → error `conflict`).
  - **Lista vacía ≠ «cualquiera»:** sin género elegido ni `anyGender`, las preferencias no son válidas. Nada se deduce del género propio.
  - **Edad (18–99) y distancia (5–300 km, de 5 en 5) son siempre límites estrictos.** Desaparece «imprescindible»: lo que se configura se respeta siempre, sin puntuación blanda que lo relativice.
- **Migración v1 → v2** (borradores y perfil propio en AsyncStorage): se conservan géneros, edad y distancia; `anyGender` empieza en `false`; se descartan `intent`, `intents` y `strict`. **Nunca se amplía un límite en silencio.**
- **Compatibilidad:** la API **ignora** `intent`, `intents` y `strict` si un cliente antiguo los envía (no falla ni los almacena).
- Los casos de validación compartidos pasan de 94 a 132 ([ADR 0008](0008-contratos-openapi-y-tipos-generados.md)).

**Alternativas descartadas.**
- *Mantener las intenciones como dato opcional no visible:* crea un filtro invisible y datos personales sin finalidad clara.
- *Conservar «imprescindible» solo para edad/distancia:* complejidad de UI sin beneficio; el modelo de límites estrictos es más simple y predecible.
- *Tratar la lista vacía como «cualquiera»:* un olvido ampliaría silenciosamente el alcance (sensible: género buscado revela orientación, art. 9 RGPD). Se exige elección explícita.

**Consecuencias.**
- Menos pasos (asistente de 6) y superficie de datos sensibles más pequeña; la Fase 5 solo implementa límites duros en SQL (sin puntuación blanda por intención).
- Reintroducir intenciones o preferencias blandas exige aprobación del propietario y un ADR nuevo.
- Los clientes antiguos siguen funcionando, pero sus campos obsoletos se pierden.
