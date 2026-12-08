# ADR 0010 — Sandbox de desarrollo con doble activación explícita

**Estado.** Aceptada (2026-12-08, revisión técnica final de la Fase 2). Sustituye el punto «Sandbox de desarrollo» de [ADR 0009](0009-modelo-de-perfil-privacidad-y-sandbox.md) en lo relativo a **cuándo** se monta; el resto de 0009 sigue vigente.

**Contexto.** En ADR 0009 las rutas `/api/v1/me/*` se montaban por defecto en `development`/`test`, y `APP_ENV` vale `development` si no se define. Un despliegue que olvidara fijar `APP_ENV` habría expuesto un API que confía en la cabecera `X-Dev-User-Id`, que **no es autenticación** (hallazgo D-3). La seguridad no puede depender de que alguien recuerde una variable.

**Decisión.**
- `dev_sandbox_enabled` vale **`False` por defecto en todos los entornos**.
- Para montar el sandbox hacen falta **dos activaciones explícitas**: `APP_ENV` definido expresamente (no el valor por defecto) como `development` o `test`, **y** `DEV_SANDBOX_ENABLED=true`.
- El indicador es **estricto**: solo admite `true`/`false` (sin distinguir mayúsculas ni espacios) o vacío (= `false`). Cualquier otro valor (`1`, `yes`, `on`, `enabled`, errores tipográficos…) **detiene el arranque** con un error de configuración, en vez de interpretarse.
- Con el indicador activo en `staging`/`production`, o sin `APP_ENV` explícito, el arranque **falla** (validador de `Settings`).
- Al arrancar con el sandbox activo se registra un aviso (`cupid_api.sandbox`): «Development sandbox enabled… trusts X-Dev-User-Id (NOT authentication)».
- Uso local: `make api-sandbox` (fija ambas variables); `make api-dev` y `docker compose` arrancan **sin** sandbox. Las pruebas lo activan con `Settings(app_env="test", dev_sandbox_enabled=True)`; el exportador de contratos, igual, para que el OpenAPI documente las rutas.

**Consecuencias.**
- Un despliegue mal configurado nunca expone `/me`: o arranca sin sandbox o no arranca.
- Desarrollar contra `/me` requiere un comando distinto (`make api-sandbox`); coste mínimo y explícito.
- Cubierto por `apps/api/tests/profiles/test_sandbox_gating.py` (32 pruebas: valores por defecto, valores ambiguos, entornos prohibidos, rutas ausentes y aviso en el log).
- La Fase 3 sustituye la cabecera por autenticación real; el sandbox desaparecerá o quedará restringido a pruebas.
