# Fotos de la demo

Fotos sintéticas (generadas por IA, personas ficticias) para el catálogo de desarrollo. Todavía no hay ninguna: la app usa los retratos ilustrados como respaldo.

Cómo añadir una foto (detalle y reglas en [docs/DEMO_CATALOG.md](../../../../docs/DEMO_CATALOG.md)):

1. Genera la imagen con el `prompt` y la `appearance` de `manifest.json`.
2. Cópiala a `assets/demo-photos/<id>/<n>.jpg` (JPEG o WebP 4:5, ≤ 300 KB, sin EXIF/GPS).
3. En `manifest.json`: rellena `provenance` y cambia `status` a `generated`.
4. Ejecuta `npm run demo-photos:sync` (regenera `src/data/mock/photos.generated.ts`).

`node scripts/sync-demo-photos.mjs --check` falla si falta sincronizar o hay fotos sin registrar.
