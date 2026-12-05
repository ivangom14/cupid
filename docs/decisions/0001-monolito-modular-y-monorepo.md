# ADR 0001 — Monolito modular en monorepo

**Contexto.** Equipo pequeño, producto en validación, necesidad de crecer sin reescrituras. Microservicios añadirían coste operativo sin beneficio actual.

**Decisión.** Un único backend desplegable (monolito modular) con módulos de negocio aislados por capas (`domain`, `application`, `infrastructure`, `presentation`) y comunicación entre módulos solo por su capa `application`. Monorepo con `apps/mobile`, `apps/api`, `infra/`, `docs/`. Sin workspace JS raíz mientras no exista `packages/` compartido; cada app gestiona sus dependencias (npm / uv) con lockfile.

**Consecuencias.** Despliegue y pruebas sencillos; transacciones locales para reglas críticas (match único). La extracción futura de matchmaking, mensajería o notificaciones es posible porque sus límites ya existen. Requiere disciplina de imports entre módulos (se reforzará con pruebas de arquitectura cuando haya varios módulos).
