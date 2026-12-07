# ADR 0007 — Perfiles sintéticos, fotos de demostración y decisión binaria

**Contexto.** En la Fase 1C, cupii debe parecer una app de citas real:
- perfiles creíbles con fotos protagonistas;
- una evaluación más simple que la de la Fase 1B (dudas, saltos y motivos opcionales);
- todo sin datos personales reales, sin servicios de pago y sin que los datos ficticios lleguen a producción.

**Decisión.**
- **Decisión binaria.** `EvaluationVerdict = 'fit' | 'no_fit'`. Desaparecen «Tengo dudas», «Saltar» y los motivos opcionales.
  - Los registros locales antiguos con `unsure` o `skipped` se **ignoran** al leerlos; nunca se convierten en votos negativos.
  - El repositorio de evaluaciones sigue siendo idempotente por par.
- **Modelo de imagen.** `PublicProfile.photos: ProfilePhoto[]`, donde `source` es `{ uri }` (remoto, futuro) o un módulo empaquetado (demo).
  - `ProfilePhoto` (componente) es el **único punto de carga**. Si una foto falta o falla, muestra el retrato ilustrado del mismo índice (`portraits`).
  - Las pantallas no saben si la imagen es local o remota. Para pasar a URL firmadas, a caché o a `expo-image` solo hay que cambiar ese componente.
- **Catálogo sintético.** 24 identidades ficticias en `src/data/mock/catalog`. Tienen datos públicos y datos internos de elegibilidad (género, a quién busca, rango de edad, distancia máxima).
  - Los datos internos no forman parte de `PublicProfile`.
  - Las pruebas comprueban la elegibilidad mutua de cada pareja y la variedad de escenarios.
- **Fotos de demostración.**
  - Viven en `apps/mobile/assets/demo-photos/<id>/<n>.jpg` y se describen en `manifest.json`, que recoge para cada una:
    - la apariencia fija de la identidad, la escena y el texto alternativo;
    - el prompt, el estado y la procedencia (herramienta, modelo y licencia, fecha, semilla).
  - `npm run demo-photos:sync` genera `photos.generated.ts` con `require` estáticos, porque Metro necesita rutas fijas. `--check` lo valida en las pruebas.
  - Nada de URL externas temporales.
- **Fotos aún no generadas.** En esta sesión no había ninguna herramienta adecuada: sin GPU, y los modelos ejecutables en CPU tienen licencia no comercial o no mantienen la misma cara entre fotos. Mientras tanto se usa el respaldo ilustrado. Procedimiento y requisitos: [DEMO_CATALOG](../DEMO_CATALOG.md).
- **Fuera de producción.** Se aplican tres capas:
  1. `parseEnv` rechaza `mock` con `APP_ENV=production`;
  2. `createMockRepositories` vuelve a comprobarlo;
  3. una prueba impide importar `data/mock` fuera de `src/data`.
  - Cada perfil lleva `isSynthetic: true` y la interfaz muestra «Demo» / «Perfil ficticio».

**Consecuencias.**
- Sin dependencias nuevas: se usa `Image` de React Native. `expo-image` queda como opción cuando haya fotos remotas.
- Cuando existan fotos, el bundle de desarrollo crecerá (≤ 300 KB por foto, unas 70 fotos). Antes de la beta, los datos de demostración deben excluirse en tiempo de compilación (carga condicionada por `EXPO_PUBLIC_DATA_SOURCE`).
- Al sustituir a la Fase 1B, este ADR deja sin efecto la parte de «retratos» del ADR 0006 como solución final: los retratos pasan a ser el respaldo.
