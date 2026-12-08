# ADR 0008 — Contratos: Python como fuente de verdad, OpenAPI y tipos TypeScript generados

**Contexto.** En la Fase 2 la app y la API empiezan a compartir modelos (perfil, preferencias, catálogo). En la Fase 4 la app debe conectarse al backend sin rehacer pantallas, y no queremos tipos ni vocabulario duplicados a mano en Python y TypeScript.

**Decisión.**
- **Fuente de verdad: `apps/api`.** Los esquemas Pydantic (`modules/profiles/presentation/schemas.py`) y el catálogo (`modules/profiles/domain/catalog.py`: enums con ids estables, etiquetas y límites) definen el contrato.
- `python -m cupid_api.contracts export` escribe `contracts/openapi.json` (con las rutas del sandbox) y `contracts/profile-catalog.json`. `check` falla si están desfasados (pytest y CI).
- **Generación en la app:** `apps/mobile/scripts/generate-contracts.mjs` produce `src/contracts/api.generated.ts` (un tipo por componente de OpenAPI) y `catalog.generated.ts` (`PROFILE_CATALOG as const`). `npm run contracts:check` en Jest y CI. `make contracts` regenera todo.
- **Generador propio, sin dependencias**, limitado al subconjunto de OpenAPI 3.1 que usa la API y que **falla ante cualquier construcción no soportada**. Alternativa descartada: `openapi-typescript` 7 declara `typescript ^5` como *peer* y el SDK 58 usa TypeScript 6; forzar la resolución (`--legacy-peer-deps`) degradaría la reproducibilidad de `npm ci`. Revisar cuando la herramienta admita TS 6.
- **Mismas reglas en cliente y servidor:** `contracts/validation-cases.json` (94 casos) lo ejecutan pytest y Jest con los dominios Python y TS; deben producir los mismos `{ field, code }` y la misma completitud.
- Los errores de reglas de negocio son 422 `application/problem+json` con `errors: [{ field, code }]` y códigos estables (`ValidationCode`); la app los traduce a español.

**Consecuencias.**
- Cambiar un contrato exige `make contracts` y revisar el diff de `contracts/` y `*.generated.ts` (archivos versionados, nunca editados a mano).
- La lógica de validación sigue escrita dos veces (Python y TS), pero los casos compartidos impiden que diverja; los límites y el vocabulario sí son únicos.
- Las etiquetas en español viven en el catálogo del servidor: la futura internacionalización se hará allí.

## Anexo — revisión del generador (2026-12-08, revisión técnica final de la Fase 2)

La decisión se mantiene; **no se cambia la implementación** (no había una mejora técnica justificada). Comprobaciones reales:

| Propiedad | Cómo se garantiza | Evidencia |
|---|---|---|
| Reproducible | Exportador Python con `json.dumps(sort_keys=True, indent=2, ensure_ascii=False)`; el generador TS es una función pura (sin fechas, rutas absolutas ni orden de hash) y su salida ya cumple Prettier | Dos regeneraciones → mismos SHA-256; prueba «is deterministic» |
| Falla ante lo no soportado | Lista blanca de palabras clave por tipo (`checkKeywords`); `$ref` solo a `#/components/schemas/*`; formatos de cadena conocidos; `required` debe estar declarado; `additionalProperties` válido; líneas > 100 columnas que no sabe partir. Error: `generate-contracts: <ruta>: <motivo>` y salida ≠ 0 | Pruebas de `oneOf`, `allOf` (con y sin `type`), tipo `tuple`, `$ref` externo, formato `binary`, `required` no declarado |
| Restricciones que se ignoran a propósito | `minLength`, `maxLength`, `pattern`, `minimum`/`maximum`, `minItems`/`maxItems`, `uniqueItems`… no cambian el tipo TS. Su cumplimiento lo garantizan el dominio TS y `contracts/validation-cases.json` (94 casos ejecutados por pytest **y** Jest) | `src/domain/profile/validationCases.test.ts`, `tests/profiles/test_validation_cases.py` |
| La CI detecta contratos desfasados | Job API: `python -m cupid_api.contracts check` (OpenAPI/catálogo frente al código). Job móvil: `npm run contracts:check` (TS frente a los JSON). `make check` ejecuta ambos | Prueba que copia el generador a un árbol temporal y comprueba que `--check` sale con 1 si falta o se edita a mano un `*.generated.ts` |
| Sin divergencia silenciosa Python ↔ TS | Tipos y catálogo **generados** (nunca a mano) + casos de validación compartidos + `PROFILE_CATALOG … satisfies DeepReadonly<ProfileCatalog>` (tsc falla si catálogo y tipos discrepan) | `make check` |

**Pruebas:** `apps/mobile/src/contracts/contracts.test.ts` (7: al día, palabras clave, tipos/`$ref`, rechazos adicionales, determinismo, `--check` con archivo desfasado, renderizado de refs/uniones/enums/arrays/opcionales).

**Límites conocidos (asumidos):** no genera tipos de rutas/operaciones (solo `components.schemas`); `integer` → `number`; no soporta `oneOf`/`allOf`/`discriminator`, tuplas, `patternProperties` ni `$ref` externos; las restricciones de valor no se reflejan en los tipos.

**Cuándo sustituirlo por una herramienta estándar** (p. ej. `openapi-typescript`) — en cuanto se cumpla cualquiera de:
1. la herramienta admite oficialmente la versión de TypeScript del SDK de Expo (sin `--legacy-peer-deps`) **y** hace falta algo que el generador propio no cubre;
2. la API necesita uniones discriminadas (`oneOf` + `discriminator`), herencia (`allOf`) u otras construcciones no soportadas — previsiblemente con mensajería o eventos (Fases 7+);
3. se quieren tipos de operaciones (rutas, parámetros, respuestas) o un cliente HTTP generado — previsiblemente al conectar la app a la API real (Fase 4);
4. el mantenimiento del script supera claramente el coste de la dependencia (cambios frecuentes del generador por cada cambio de esquema).
La sustitución debe producir tipos equivalentes (mismo `make contracts-check` en CI) y se registrará en un ADR nuevo.

> **Nota (2026-12-08, Fase 2E):** los casos de validación compartidos (`contracts/validation-cases.json`) pasan de 94 a **132** (fechas, preferencias, recorte de fotos; sin intenciones). El generador no cambia. Ver [phases/02E](../phases/02E-ux-refinement.md).
