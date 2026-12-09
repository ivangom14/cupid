# Fase 2E — Refinamiento de la experiencia y cierre de la Fase 2

**Estado:** ✅ Implementada, pendiente de validación del propietario (2026-12-08). Forma parte del histórico de la [Fase 2](02-profiles-and-preferences.md). Base: `eac792f`. Contrato de subagentes: [contracts/02E-contract.md](contracts/02E-contract.md). Decisiones: [ADR 0011](../decisions/0011-sin-intenciones-y-preferencias-como-limites.md) y [ADR 0012](../decisions/0012-recorte-como-metadatos-y-parche-de-react-native-web.md).

**Origen:** el propietario validó la Fase 2 en Safari (iPhone) y encontró: zoom accidental y descuadres, el error «Cannot find single active touch», fechas de nacimiento con valores absurdos, intenciones sentimentales que sobran, preferencias recargadas, un gestor de fotos con paneles permanentes, ningún editor de encuadre y contornos violetas al tocar.

## Bloques

| Bloque | Responsable | Estado |
|---|---|---|
| A — API, contratos, dominio y datos | Subagente A (Sonnet) | ✅ |
| D — Web y táctil (viewport, zoom, toque, foco) | Subagente D (Sonnet) | ✅ |
| B — Asistente de 6 pasos, fecha, preferencias, retirar intenciones de la UI | Subagente B (Sonnet) | ✅ |
| C — Selector directo de fotos, menú «⋯» y editor de encuadre | Subagente C (Sonnet) | ✅ |
| Integración, accesibilidad web, pruebas y documentación | Orquestador | ✅ |

## 1. Error «Cannot find single active touch»

**Origen real (no se oculta con LogBox ni filtros).** `react-native-web` 0.21.4 normaliza `Touch.identifier` con `identifier % 20` en `createResponderEvent` para indexar su `touchBank` (tamaño fijo 20). Safari/WebKit en iOS entrega identificadores grandes y crecientes (p. ej. 1003, 1023, 1043…), así que dos dedos distintos, o un dedo nuevo mientras el anterior aún no se ha liberado, **colisionan en la misma ranura**. El `ResponderSystem` encuentra entonces `numberActiveTouches` incoherente y lanza «Cannot find single active touch» al pulsar con varios dedos, al cancelar un gesto, o al tocar rápido mientras se cambia de pantalla.

- **Reproducción automatizada:** `src/test/touchIdentifiers.test.ts` crea eventos con identificadores 1003 y 1023 (colisionan en módulo 20). Sin el parche fallan 2 de 4 casos; con el parche pasan los 4. En Playwright (CDP) se envían dos dedos con esos identificadores sobre la tarjeta de Cupido: no hay voto, ni error, ni bloqueo.
- **Corrección:** parche mínimo con `patch-package` (`apps/mobile/patches/react-native-web+0.21.4.patch`) sobre `dist` y `dist/cjs` de `createResponderEvent.js`. Asigna ranuras 0–19 estables por identificador real (un `Map`), libera las de toques que ya no están en `touches`/`changedTouches` y al terminar o cancelar, respeta los identificadores pequeños (≤ 20, como en Android/Chrome) y, si se agotan, reutiliza la más antigua. `npm ci` lo aplica en `postinstall`.
- **Mitigaciones adicionales:** `useSwipeCard` ignoraba `e.canceled`: un arrastre cancelado más allá del umbral **votaba**. Ahora vuelve al centro. Además usa `maxPointers: 1`, así que el segundo dedo no arrastra. Pruebas en `src/test/multitouch.test.tsx`: cancelación, varios dedos, toques rápidos y sin votos duplicados.
- **Al actualizar RNW:** si una versión futura corrige la normalización, se borra el parche. Si cambia el archivo, `patch-package` falla de forma visible en `npm ci`.

## 2. Zoom, viewport y foco

- `public/index.html`: `width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content`. **No** se añade `user-scalable=no` ni `maximum-scale`, así que el zoom de accesibilidad sigue disponible.
- `touch-action: manipulation` en `html`/`body` elimina el zoom por doble toque sin bloquear el pellizco. `overflow-x: hidden` impide el desplazamiento lateral.
- `input, select, textarea { font-size: max(16px, 1em) }` y `FieldInput` a 16 px en web: Safari ya no amplía al enfocar un campo.
- `installViewportGuard()` (`src/platform/viewportGuard.web.ts`): si al cerrar el teclado la ventana quedó desplazada, vuelve a (0,0). Así no queda el pie oculto.
- El editor de encuadre usa `touchAction: 'none'` solo en su lienzo: el pellizco amplía la foto, no la app.
- **Foco:** `useFocusVisible()` (`src/platform/focusVisible*.ts`) muestra el anillo solo con foco de teclado (`:focus-visible`). `pressFeedback(state, scale, focusVisible)` ya no pinta el anillo al tocar o hacer clic, y ya no fuerza `opacity: 1`. Antes eso anulaba el estilo desactivado y los botones bloqueados parecían activos.
- **Accesibilidad web:** RNW 0.21 ignora `accessibilityState`. Se migró a `aria-checked`, `aria-selected`, `aria-disabled` y `aria-expanded` en 15 componentes (chips, interruptores, pestañas, filas, deslizadores…). RN 0.88 los traduce a `accessibilityState` en nativo. Hasta ahora, los estados de selección no llegaban a VoiceOver web.

## 3. Onboarding de 6 pasos

**Pasos:** Lo básico → Fotografías → Sobre ti → Preferencias → Preguntas personales → Vista previa. «Solo Cupido» conserva el flujo reducido.

- **Fecha de nacimiento:** tres selectores, Día, Mes («Enero»…«Diciembre») y Año. Usan `<select>` nativo en web (16 px) y una lista modal en nativo. Los días válidos dependen del mes y del año, incluidos los bisiestos. Los años van del actual − 18 al actual − 99. No se aceptan fechas futuras. Si eliges un día que deja de existir (31 → febrero), el campo queda incompleto con un error visible: **nunca se corrige en silencio**. Se exigen 18 años, con la edad calculada en el dominio compartido. El servidor vuelve a validar. Los errores aparecen bajo el campo.
- **Siguiente** se desactiva si el paso no es válido, y se ve desactivado. Una línea «Para continuar: …» dice qué falta. Si tocas el botón bloqueado, se muestran los errores. Los borradores pueden guardarse incompletos.
- **Borradores v1:** se migran a v2. El paso `intent` pasa a `preferences`. Se eliminan `intent`, `intents` y `strict` sin perder nada más. La clave v1 solo se borra si la migración funciona.
- La edad declarada **no** es una verificación. Eso llegará en la Fase 3.

## 4. Intenciones sentimentales eliminadas

Se eliminan por completo «Qué buscas», «Qué buscan», «Intención imprescindible» y todos sus valores. Desaparecen de la API (modelos, validación, OpenAPI, `contracts/*.json`), de los tipos generados, del dominio, de los repositorios, de los fixtures, de la UI (asistente, edición, perfil, vista previa, tarjeta de Cupido, hoja de perfil), de las «Chispas en común» («Buscáis lo mismo»), de las recomendaciones «Para ti» y de la completitud. **No queda ningún filtro invisible.** La API ignora `intent`, `intents` y `strict` si un cliente antiguo los envía. Solo quedan menciones históricas en la documentación. Motivo y alternativas: [ADR 0011](../decisions/0011-sin-intenciones-y-preferencias-como-limites.md).

## 5. Preferencias simplificadas (límites estrictos)

`SearchPreferences { genders, anyGender, ageMin, ageMax, maxDistanceKm }`

- **«¿A quién te gustaría conocer?»:** filas con casilla para Hombres, Mujeres, Personas no binarias y Otras identidades, más «Cualquier género», que es exclusiva. Elegirla vacía la lista. Elegir un género la desmarca. Una lista vacía **no** equivale a «cualquiera»: el paso no es válido. `anyGender` con géneros a la vez da el error `conflict`. Nada se deduce del género propio, y las preferencias son privadas.
- **Edad:** deslizador de doble pulgar, de 18 a 99, con la etiqueta «25 - 38 años». No admite rangos invertidos. Tiene rol `adjustable`, flechas de teclado y botones −/+ como alternativa accesible.
- **Distancia:** deslizador de 5 a 300 km en pasos de 5, con la etiqueta «50 km».
- Edad y distancia son **siempre límites estrictos**. Desaparecen «Edad imprescindible» y «Distancia imprescindible».
- **Migración:** las preferencias v1 conservan sus valores. `anyGender` empieza en `false`. **Ningún límite se amplía en silencio.** Edad y distancia se conservan tal cual (el servidor valida los límites).

## 6. Fotografías

- **Tarjeta vacía «+ Añadir».** En web abre directamente el selector nativo de Safari (Fototeca / Hacer foto / Seleccionar archivo), sin menú propio. En nativo abre una hoja compacta con Fototeca y Hacer foto, y gestiona permisos denegados, cancelación y cámara no disponible. Las fotos de muestra solo aparecen en demo («Usar fotos de prueba (demo)»).
- **Botón «⋯»** (32 px, área táctil de 44): Ver fotografía, Ajustar encuadre, Establecer como principal (solo si no lo es), Mover antes/después (alternativa accesible para reordenar), Sustituir y Eliminar (con confirmación). La principal lleva su marca. Hay un máximo de 6 fotos y no quedan paneles permanentes.
- **Editor de encuadre** (`PhotoCropEditor`): marco vertical 4:5, igual que `ProfilePhoto`, con el exterior oscurecido. Admite arrastre y pellizco (RNGH), botones de ampliar y reducir, Restablecer, Cancelar y Guardar. La escala mínima cubre el marco (sin huecos), la máxima es ×4 y el desplazamiento queda acotado. Acepta imágenes verticales, horizontales, cuadradas y pequeñas sin deformarlas. Flujo: Añadir → elegir → editor → Guardar → la foto aparece ya encuadrada. Para reajustarla, se usa «⋯ → Ajustar encuadre».
- **Modelo:** se guarda el **original** y unos metadatos `crop {x, y, width, height}` normalizados al original (proporción 4:5 en píxeles, ±1 %). Por eso no hay doble recorte, y miniaturas, perfil, Cupido y «Para ti» muestran lo mismo. Endpoint `PATCH /api/v1/me/photos/{photoId}` (solo sandbox). No depende del editor nativo de ImagePicker, y funciona en Expo y Expo Go. Queda preparado para el almacenamiento real de la Fase 4.
- **Limitación web conocida:** en web, las fotos del dispositivo son URLs `blob:` que mueren al recargar la página. Tras recargar se ve el retrato ilustrado de respaldo y la consola registra `ERR_FILE_NOT_FOUND`. Persistirlas exige el almacenamiento de la Fase 4. No hay servicios externos.

## 7. Visual

Ya no aparecen contornos violetas al tocar. Los chips miden 40 px y tienen `hitSlop`. Las categorías de intereses tienen más espacio. Los botones desactivados se distinguen. El pie Atrás/Siguiente es fijo y queda visible a 320×568. No hay rediseño completo.

## Archivos principales

- **API:** `apps/api/src/cupid_api/modules/profiles/**` (preferencias, `PhotoCrop`, PATCH de fotos, sin intenciones), `contracts/*.json` (132 casos de validación compartidos), pruebas en `apps/api/tests/profiles/**`.
- **Dominio y datos:** `src/domain/profile/{dates,crop}.ts`, `src/data/mock/myProfileRepository.ts` (migración v1 → v2).
- **Formularios:** `src/components/form/{SelectField(.web).tsx, OptionRows, Slider, RangeSlider, SliderBase, sliderMath, DateOfBirthField}`.
- **Asistente:** `src/features/profile-editor/**` (se elimina `IntentStep`).
- **Fotos:** `src/features/profile-photos/{PhotoManager, PhotoCropEditor, cropEditorMath, photoSources}`.
- **Plataforma web:** `src/platform/**`, `public/index.html`, `patches/react-native-web+0.21.4.patch`.
- **Componentes:** `interaction.ts`, `Button`, `IconButton` (talla `xs`), `TabBar`, `Chip`, `ToggleRow` (`aria-*`).

## Resultados reales (2026-12-08)

| Prueba | Tipo | Resultado |
|---|---|---|
| `make check` (API + app + contratos) | Automatizado | ✅ código de salida 0 |
| API pytest (PostgreSQL real) | Automatizado | ✅ 243 superadas (antes 189). Ruff y mypy --strict OK |
| App Jest/RNTL | Automatizado | ✅ 601/601 en 46 suites (antes 397) |
| tsc, ESLint, Prettier, contratos sincronizados | Automatizado | ✅ |
| expo-doctor | Automatizado | ✅ 20/20 |
| Exportación web | Automatizado | ✅ |
| Playwright Chromium, UA de iPhone, toque emulado: asistente completo, fechas, fotos de 4 proporciones, editor, menú, preferencias, privacidad, borrador v1, Cupido con dos dedos, toques rápidos, foco | **Emulado** | ✅ 85/85 a 320×568, 375×667, 390×844 y 430×932. 0 errores de consola (salvo los `blob:` tras recargar). 0 peticiones externas |
| WebKit / Safari real | — | ❌ **No probado**: WebKit no está instalado en el contenedor. Los arreglos de Safari **no se dan por resueltos** hasta la batería manual del propietario |
| Expo Go, selector y cámara nativos, pellizco real, VoiceOver | Dispositivo físico | ⏳ Pendiente del propietario |

Prueba inestable corregida: `test_privacy_security` buscaba la subcadena `"77"` en JSON con UUID aleatorios. Ahora compara hojas numéricas y pasó 5 de 5 veces.

## Pendiente

- Validación personal del propietario con la batería manual del [README](../../README.md).
- Fotos web persistentes tras recargar: Fase 4 (almacenamiento).
- Reordenar fotos arrastrándolas (de momento se usa Mover antes/después).

## Anexo — Batería manual M1–M21 (trasladada desde el README en la Fase 3)


Conviene empezar con «Reiniciar demo». S = Safari del iPhone, E = Expo Go (si no se indica, vale en ambos). `npm ci` ya aplicó el parche de react-native-web (`postinstall`).

| # | Pasos | Resultado esperado |
|---|---|---|
| M1 | S: tocar cualquier campo de texto | La página **no se amplía** al enfocar; al cerrar el teclado el pie (Atrás/Siguiente) vuelve a verse entero |
| M2 | S: doble toque rápido en un botón o fondo | No hay zoom |
| M3 | S: pellizco con dos dedos sobre una pantalla de texto | El zoom de accesibilidad **sigue funcionando** |
| M4 | S: recorrer todas las pantallas arrastrando de lado | Nunca hay desplazamiento horizontal |
| M5 | Abrir y cerrar el teclado en cada paso del asistente | El pie con la acción principal siempre visible |
| M6 | S: en Cupido, dos dedos a la vez y toques rápidos sobre la tarjeta y los botones | **No aparece «Cannot find single active touch»**; un solo voto por pareja |
| M7 | Cupido: empezar a arrastrar la tarjeta y cancelar (volver al centro o interrumpir el gesto) | No se emite ningún voto; la tarjeta vuelve al centro |
| M8 | Fecha de nacimiento: elegir 31 y luego febrero | Aviso visible; **nunca** cambia el día por su cuenta; no se puede continuar |
| M9 | Fecha: 29 de febrero en año bisiesto (p. ej. 2000) y en uno no bisiesto | Bisiesto: válido. No bisiesto: no existe |
| M10 | Fecha de alguien de 17 años | Error «Debes tener al menos 18 años…»; «Siguiente» desactivado (se ve atenuado) y una línea «Para continuar: …» dice qué falta. Con 30 años: «30 años (edad declarada)» |
| M11 | Recorrer el asistente; cerrar la pestaña a mitad y volver | 6 pasos: Lo básico, Fotografías, Sobre ti, Preferencias, Preguntas personales, Vista previa. Se recupera lo escrito y el paso |
| M12 | Revisar asistente, edición, perfil, vista previa, Cupido y «Para ti» | **No aparece ninguna intención** («Qué buscas», «Buscáis lo mismo», «Intención imprescindible») |
| M13 | Preferencias → «¿A quién te gustaría conocer?» | Casillas por género; «Cualquier género» es exclusiva (al elegirla se vacía la lista; al elegir un género se desmarca). Sin ninguna opción, «Siguiente» queda desactivado |
| M14 | Preferencias → edad | Deslizador de dos pulgares 18–99 con etiqueta «25 - 38 años»; no admite rango invertido; −/+ funcionan |
| M15 | Preferencias → distancia | Deslizador 5–300 km de 5 en 5 con etiqueta «50 km». No hay interruptores «imprescindible» |
| M16 | Fotografías → «+ Añadir» | S: se abre **directamente** el selector nativo de Safari (Fototeca / Hacer foto / Archivo). E: hoja compacta con Fototeca y Hacer foto |
| M17 | Elegir una foto → editor de encuadre | Marco vertical 4:5; arrastrar y pellizcar mueven **solo la foto** (no la página); ampliar/reducir, Restablecer y Cancelar funcionan |
| M18 | Guardar en el editor | La foto aparece ya encuadrada en la rejilla, en el perfil, en Cupido y en «Para ti» (mismo encuadre) |
| M19 | Botón «⋯» de una foto | Ver fotografía, Ajustar encuadre, Establecer como principal (solo si no lo es), Mover antes/después, Sustituir, Eliminar (con confirmación). Máximo 6 fotos |
| M20 | Tocar botones, chips y filas; en un teclado externo, Tab | Al tocar **no hay contorno violeta**; con Tab sí se ve el foco |
| M21 | S: recargar la página con una foto del dispositivo | La foto pasa a retrato ilustrado y la consola registra un `blob:` perdido (limitación conocida; se resuelve en la Fase 4) |

Si algo falla, anota número, dispositivo (modelo de iPhone, iOS) y navegador. Detalle de la fase, incluido qué se probó y qué no: [phases/02E](docs/phases/02E-ux-refinement.md).

