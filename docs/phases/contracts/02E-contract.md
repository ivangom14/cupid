# Contrato de trabajo — Fase 2E (refinamiento UX y cierre de la Fase 2)

Orquestador: sesión principal. Subagentes Sonnet A, B, C, D con **archivos exclusivos**. Base: commit `eac792f` (app 397, API 189, CI verde). Fuera de alcance: Fase 3 (auth), persistencia real, subida de fotos, motor de emparejamiento, servicios externos.

Reglas comunes: CLAUDE.md (tokens de `@/design`, `AppText`, acciones en `Screen footer` visibles a 320×568, textos en español, sin datos reales). No tocar archivos de otro subagente; si hace falta un cambio fuera de tu lista, descríbelo en el informe. No commit. No `playwright install`. No ocultar errores con LogBox/filtros de consola. Ejecutar realmente lo que se declare probado.

## 1. Decisiones de producto (vinculantes)

1. **Sin intenciones sentimentales.** Se eliminan del comportamiento activo: `RelationshipIntent` (catálogo, perfil, preferencias `intents`, `StrictPreferences.intent`), requisito de completitud `intent`, paso «Qué buscas», sección «Qué buscan», «Qué busca» (`relationshipIntent` y `lookingFor` del catálogo de demo), chispa `intent` y razón «Buscáis lo mismo». Se conservan intereses, estilo de vida, rasgos, preguntas y `goals` (objetivos vitales), quitando de los fixtures los objetivos de tipo relación («Formar una familia»…). No queda ningún filtro oculto por intención.
2. **Asistente de 6 pasos** (busca pareja): `basics` → `photos` → `about` → `preferences` → `prompts` → `preview`. Solo Cupido: solo `basics`.
3. **Preferencias** (privadas) = 3 bloques:
   - `genders: Gender[]` + `anyGender: boolean`. Exclusivos: `anyGender=true` ⇒ `genders=[]`. Vacío y `anyGender=false` ⇒ sin elegir (bloquea continuar y la completitud `preference_genders`); nunca se interpreta como «cualquiera». Opciones UI: Hombres (`man`), Mujeres (`woman`), Personas no binarias (`nonbinary`), Otras identidades (`another`), Cualquier género (`anyGender`).
   - `ageMin`/`ageMax`: 18–99, `ageMin ≤ ageMax`; **límite estricto** siempre.
   - `maxDistanceKm`: 1–300 en el servidor; la UI desliza de 5 a 300 en pasos de 5 (`distanceStepKm=5`, `distanceSliderMinKm=5`); **límite estricto** siempre.
   - Se eliminan `strict` (age/distance/intent) e `intents`.
4. **Fecha de nacimiento** con tres selectores (Día, Mes en texto español, Año). Años: de `año_actual−18` a `año_actual−99` (descendente). Días válidos según mes/año (bisiestos). Nunca se corrige en silencio: si el cambio de mes/año deja un día imposible, se conserva la selección y se muestra el error «Ese día no existe en <mes> de <año>». Errores bajo el campo: incompleta (`required`), inexistente (`invalid_date`), futura (`future_date`), menor de 18 (`underage`), > 99 (`too_old`). Edad **declarada** (no verificación; Fase 3).
5. **Botón Siguiente**: deshabilitado (visual y `accessibilityState.disabled`) mientras el paso tenga errores bloqueantes, con una línea de ayuda que dice qué falta. «Guardar y seguir luego» guarda siempre el borrador incompleto.
6. **Fotos**: 6 tarjetas 4:5 (`PHOTO_ASPECT`). Vacía = «+ Añadir» que abre **directamente** el selector (web: `<input type=file accept="image/*">` del navegador, que en Safari ofrece Fototeca / Hacer foto / Seleccionar archivo; nativo: hoja compacta propia «Fototeca» / «Hacer foto»). Fotos de prueba: solo en demo (`isDemoPhotoSourceEnabled()`), como enlace discreto, nunca en el flujo de producción. Con foto: botón «⋯» en la esquina superior con Ver · Ajustar encuadre · Establecer como principal (no en la principal) · Mover antes/después · Sustituir · Eliminar (con confirmación). Sin paneles permanentes ni bloque «Añadir foto» bajo la rejilla. Principal señalizada.
7. **Editor de encuadre** (modal propio): marco 4:5 con exterior oscurecido; arrastrar, pellizcar, botones/deslizador de zoom (alternativa accesible), restablecer, cancelar, guardar. Tras elegir una foto del dispositivo se abre siempre; Cancelar no añade la foto. Reajustable desde «⋯». Sin deformar, sin huecos dentro del marco, orientación respetada (el selector ya entrega píxeles orientados; usar `width`/`height` del resultado). La imagen original se conserva; el encuadre se guarda como **metadato** (rectángulo normalizado) → nunca doble recorte.
8. **Web/táctil**: `touch-action: manipulation` global (sin zoom por doble toque; el pellizco de accesibilidad se mantiene), campos ≥ 16 px CSS en web, el área del editor con `touch-action: none` (el pellizco mueve la foto, no la página), sin scroll horizontal, restaurar el scroll de la ventana al cerrar el teclado, pie fijo visible. Error «Cannot find single active touch»: corregir la causa (ver §5-D).

## 2. Modelo y contratos (A es dueño; B y C lo consumen)

API (`apps/api`, fuente de verdad) → `contracts/*.json` → `src/contracts/*.generated.ts`:

```text
SearchPreferences / SearchPreferencesInput:
  genders: Gender[]; anyGender: bool; ageMin: int; ageMax: int; maxDistanceKm: int
  validación: ids conocidos; anyGender && genders≠[] → preferences.genders `conflict`;
              18≤age≤99; ageMin≤ageMax (`invalid_range`); 1≤km≤300
PhotoCrop: { x: float, y: float, width: float, height: float }   # fracciones 0–1 de la imagen original
  validación: x,y ≥ 0; width,height > 0; x+width ≤ 1; y+height ≤ 1 (tolerancia 1e-6);
              (width·imgW)/(height·imgH) = 4/5 ± 1 % (`invalid_crop`)
PhotoRegistration: + crop?: PhotoCrop        PhotoMeta / PublicPhotoView: + crop: PhotoCrop | null
PATCH /api/v1/me/photos/{photoId}  body { crop: PhotoCrop } → PhotoMeta   (solo sandbox, mismas guardas)
Eliminados: RelationshipIntent, Profile.intent, PublicProfile.intent, ProfileUpdate.intent,
            StrictPreferences, preferences.intents, RequirementId.INTENT
ProfileLimits: − distanceOptionsKm; + distanceStepKm=5, distanceSliderMinKm=5, photoAspect=0.8
ValidationCode: + conflict, + invalid_crop
```

App (`src/domain/profile/types.ts`): `MyPhoto.crop?: PhotoCrop` (sin `crop` ⇒ encuadre por defecto derivado de `focus` o centrado); `WizardStepId` sin `intent`; `ProfileFormValues`/`MyProfile` sin `intent`; `RawPreferences` con `anyGender`. Mock `domain/types.ts`: `ProfilePhoto.crop?: PhotoCrop`; `PublicProfile` sin `relationshipIntent`/`lookingFor`; `SparkKind` sin `intent`. Funciones puras compartidas en `src/domain/profile/` (A): `daysInMonth(year, month)`, `birthDateFromParts`/`partsFromBirthDate`, `validateBirthDateParts(parts, today)` → `ValidationCode | null`, `birthYearRange(today)`, `MONTH_NAMES_ES`, `defaultCrop(width, height, focus?)` (rect 4:5 máximo centrado en el foco), `isValidCrop`.

**Migración de datos locales (A):** claves `cupii.demo.my-profile.v2` y `cupii.demo.profile-draft.v2`; al leer, si no hay v2 se migra v1 y se borra v1: se descarta `intent`, `preferences.intents` y `strict`; `anyGender=false` y `genders` sin cambios (nunca se amplía); `maxDistanceKm` y edades sin cambios; borrador con `step: 'intent'` → `'preferences'`; fotos conservadas (sin `crop` ⇒ por defecto). Resto de datos intactos. Pruebas de migración.

Casos compartidos `contracts/validation-cases.json`: adaptar (quitar intención/strict, añadir anyGender/conflict, fechas: 31-02, 29-02 bisiesto/no bisiesto, día 58, mes 25, año 2222, futura, 17/18 años el día del cumpleaños, recorte válido/fuera de rango/proporción).

## 3. Componentes nuevos (interfaces)

- `components/form/SelectField` (B): `{ label, value: string|null, options: {value,label,disabled?}[], placeholder, onChange, error?, testID }`. Web (`SelectField.web.tsx`): `<select>` nativo (font-size ≥ 16 px; en iOS abre la rueda del sistema). Nativo: botón + hoja modal con lista. testID: `${testID}` en el control, opciones `${testID}-option-${value}` (nativo).
- `components/form/DateOfBirthField` (B) reescrito con 3 `SelectField` (`field-birthDate-day|month|year`), valor `BirthDateParts` (`day`,`month` 1–12, `year` como cadenas).
- `components/form/RangeSlider` y `Slider` (B): RNGH `Gesture.Pan` (pointer events en web, no el sistema responder), `accessibilityRole="adjustable"` con acciones increment/decrement, teclado (flechas, Inicio/Fin) en web, pulsar en la pista mueve el control más cercano, botones finos −/+ por control para precisión. Valor visible: «25 – 38 años», «50 km». testIDs: `pref-age-range`, `pref-age-min`, `pref-age-max`, `pref-distance`.
- `components/form/OptionRows` (B): filas compactas con indicador radio/checkbox; usado por el género (radio, «Tu género») y por «¿A quién te gustaría conocer?» (checkbox + «Cualquier género» exclusiva). testIDs: `gender-<id>`, `pref-gender-<id>`, `pref-gender-any`.
- `features/profile-photos/PhotoCropEditor` (C): `{ visible, image: { uri|source, width, height }, initialCrop?, onCancel, onSave(crop: PhotoCrop) }`; matemática pura en `features/profile-photos/cropEditorMath.ts`. testIDs `crop-editor`, `crop-editor-save|cancel|reset|zoom-in|zoom-out`.
- `components/photoCrop.ts` (C): `computeCrop` acepta `crop?: PhotoCrop`; para el contenedor 4:5 el resultado coincide exactamente con el rectángulo guardado; en otras proporciones usa el centro y tamaño del rectángulo (sin huecos, sin deformar).

## 4. Reparto de archivos exclusivos

| Subagente | Archivos |
|---|---|
| **A** — API, contratos, dominio, datos | `apps/api/**`, `contracts/**`, `apps/mobile/src/contracts/**` (solo regenerando), `apps/mobile/scripts/generate-contracts.mjs` (solo si imprescindible), `apps/mobile/src/domain/**`, `apps/mobile/src/data/**` |
| **B** — formularios y asistente | `apps/mobile/src/components/form/**`, `apps/mobile/src/features/profile-editor/**`, `apps/mobile/src/features/profile/**`, `apps/mobile/src/features/cupid/**`, `apps/mobile/src/features/recommendations/**`, `apps/mobile/src/components/ProfileDetailSheet*` , `apps/mobile/src/components/Chip.tsx`, `apps/mobile/src/components/ToggleRow.tsx` |
| **C** — fotos | `apps/mobile/src/features/profile-photos/**`, `apps/mobile/src/components/photoCrop*`, `apps/mobile/src/components/ProfilePhoto*`, `apps/mobile/src/components/PhotoGallery*`, `apps/mobile/app.config.ts` |
| **D** — web y táctil | `apps/mobile/public/index.html`, `apps/mobile/patches/**`, `apps/mobile/package.json` + `package-lock.json` (solo patch-package), `apps/mobile/src/components/{Button,IconButton,interaction}.ts*`, `apps/mobile/src/lib/**`, `apps/mobile/src/app/_layout.tsx`, `apps/mobile/src/test/**`, nuevos `apps/mobile/src/platform/**` |
| Orquestador | `docs/**`, `README.md`, `CLAUDE.md`, `Makefile`, `.github/**`, integración final |

Orden: A y D en paralelo → B y C en paralelo (sobre el modelo de A) → integración.

## 5. Encargos específicos

- **A**: §1.1, §1.3, §2 completos en API y app (dominio puro, mock, repositorio con migración v1→v2, completitud sin `intent`, vista pública sin intención, afinidad sin intención). `make contracts`. Pruebas pytest + Jest de dominio/datos. No tocar pantallas (B/C adaptan); dejar `tsc` con errores solo en archivos de B/C e informar la lista.
- **B**: §1.2, §1.4, §1.5, §1.3 (UI), §3 (SelectField, DateOfBirthField, sliders, OptionRows), quitar intención de Perfil/PairCard/RecommendationCard/ProfileDetailSheet/vista previa/completitud; foco: sin contornos al tocar (solo `:focus-visible` de teclado) en Chip/ToggleRow/controles de formulario; revisar alturas y separación de categorías de intereses; campos de texto ≥ 16 px en web. Pruebas RNTL.
- **C**: §1.6, §1.7, §3 (editor, `computeCrop` con `crop`), adaptación de `ProfilePhoto`/`PhotoGallery` (miniaturas, perfil, Cupido y Para ti usan el mismo encuadre), permisos/cancelaciones del selector, cámara nativa (`app.config.ts`: texto de permiso de cámara en español), aviso web de recarga conservado. Pruebas: fotos vertical/horizontal/cuadrada, cancelar editor, cambiar principal, acciones del menú.
- **D**: §1.8. Causa del error táctil: `react-native-web@0.21.4` normaliza los `Touch.identifier` grandes de Safari con `identifier % 20` (`createResponderEvent.js`), de modo que dos dedos simultáneos pueden compartir hueco en `touchBank`; al levantar uno, el otro queda marcado inactivo → `console.error('Cannot find single active touch.')` (solo en desarrollo) y un historial táctil incorrecto para el sistema responder. Reproducir con una prueba (jsdom, eventos táctiles con identificadores que colisionan módulo 20), corregir con `patch-package` (asignación estable de huecos libres por identificador, liberados al terminar/cancelar) y prueba de regresión que falle sin el parche. Pruebas de gestos múltiples/cancelados en Cupido y Para ti (sin votos duplicados ni bloqueos) en `src/test/**`. `index.html`: `touch-action: manipulation`, `overflow-x: hidden`, restauración de scroll tras teclado (módulo `src/platform/`), mantener `viewport-fit=cover` y **no** usar `user-scalable=no`/`maximum-scale`. Foco visible solo con teclado en `Button`/`IconButton`.
