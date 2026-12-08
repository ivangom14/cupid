# ADR 0012 — Encuadre de fotos como metadatos y parche de react-native-web

**Estado.** Aceptada (2026-12-08, Fase 2E).

**Contexto.** Dos problemas surgidos de la validación en Safari: no existía forma de encuadrar las fotos de perfil, y Cupido lanzaba «Cannot find single active touch» con varios dedos o toques rápidos. Detalle en [phases/02E](../phases/02E-ux-refinement.md).

**Decisión 1 — encuadre como metadatos sobre el original.**
- Se guarda el **original** y `crop {x, y, width, height}` normalizado al original, en proporción 4:5 (±1 %). No se hornea ningún recorte: así no hay doble recorte y miniatura, perfil, Cupido y «Para ti» (todos 4:5 con `ProfilePhoto`) muestran lo mismo.
- Editor propio (`PhotoCropEditor`, RNGH) en lugar del editor nativo de `expo-image-picker`: funciona igual en web, Expo y Expo Go, y no depende de la plataforma.
- Endpoint `PATCH /api/v1/me/photos/{photoId}` (solo sandbox). Compatible con el almacenamiento real de la Fase 4 (se podrán generar derivados desde original + `crop`).

**Decisión 2 — parche con `patch-package` a `react-native-web` 0.21.4.**
- Causa real: RNW normaliza `Touch.identifier % 20` para indexar su `touchBank`; Safari iOS entrega identificadores grandes y crecientes (1003, 1023…) que colisionan. Parche mínimo (`apps/mobile/patches/react-native-web+0.21.4.patch`) con ranuras estables por identificador real.
- **Dependencia nueva justificada:** `patch-package` 8.0.1 (versión exacta, `devDependency`) y `"postinstall": "patch-package"`. Es la única dependencia añadida en la 2E.
- Se descartó ocultar el error (LogBox/filtros): el defecto es real y bloqueaba gestos. También se descartó bifurcar RNW o cambiar de librería (coste desproporcionado).

**Consecuencias.**
- El parche se retira solo al actualizar RNW si la versión nueva corrige la normalización, verificándolo con `src/test/touchIdentifiers.test.ts`. Si el archivo cambia, `patch-package` falla de forma visible en `npm ci`.
- Fotos de web con `blob:` se pierden al recargar (se muestra el respaldo ilustrado): limitación hasta la Fase 4.
- El editor es de uso propio y debe mantenerse (pruebas en `cropEditorMath`).
