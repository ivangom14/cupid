# ADR 0005 — Datos simulados detrás de repositorios intercambiables

**Contexto.** En la Fase 1 la app debe poder probarse sin backend, sin que los datos ficticios lleguen a producción ni se simulen como reales funcionalidades inexistentes.

**Decisión.** Las pantallas solo dependen de interfaces de repositorio (`src/data/repositories.ts`) inyectadas por un `DataSourceProvider`, elegido por `EXPO_PUBLIC_DATA_SOURCE` (`mock` | `api`). Los fixtures viven solo en `src/data/mock` (regla ESLint lo impone). En `EXPO_PUBLIC_APP_ENV=production` el modo `mock` aborta el arranque. Toda información simulada se etiqueta en la UI; no se simulan matches ni chat.

**Consecuencias.** En la Fase 4 se añaden implementaciones `api` sin modificar pantallas. Los fixtures sirven también para pruebas de componentes.
