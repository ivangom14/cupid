# ADR 0006 — Gestos y animación nativos, retratos ilustrados y plantilla web «single»

**Contexto.** La Fase 1B pide un swipe de parejas fluido (gesto, botones, teclado y ratón con la misma lógica), «reducir movimiento», háptica, perfiles con imagen sin usar fotos reales, y que la barra inferior no se recorte en Safari de iOS.

**Decisión.**
- **Gestos y animación:** `react-native-gesture-handler` 3 (API de hooks `usePanGesture`) y `react-native-reanimated` 4 con `react-native-worklets`. Son el estándar del ecosistema Expo, están incluidos en Expo Go y funcionan en web con el ratón. No se usa ninguna librería de «cartas swipe» de terceros.
  - La decisión del swipe es una función pura (`resolveSwipe`) y la baraja es un reductor puro (`deckReducer`), ambos probados sin animación.
- **Retratos:** ilustraciones SVG originales (`react-native-svg`) descritas por un `PortraitSpec`. No incluyen fotos ni recursos externos. Las fotos sintéticas con licencia quedan para antes de la beta.
- **Háptica:** `expo-haptics` detrás de `@/lib/haptics`, que no hace nada en web.
- **Fuentes:** Bricolage Grotesque y Plus Jakarta Sans, vía `@expo-google-fonts` (licencia OFL). Se empaquetan con la app.
- **Web:**
  - Se mantiene `web.output: "single"`. La salida `static` provocaba el error de hidratación #418 de React.
  - Se usa una plantilla `apps/mobile/public/index.html` con `viewport-fit=cover`, `100dvh` y `overscroll-behavior: none`. Corrige el recorte de la barra inferior en la raíz, junto con las zonas seguras de la `TabBar` propia.

**Consecuencias.**
- Hay 8 dependencias nuevas, justificadas en el CHANGELOG; `expo-doctor` da 20/20.
- En Jest, Reanimated y Worklets se simulan en `jest.setup.ts`, así que la animación real solo se verifica en navegador o dispositivo.
- El gesto táctil frente al scroll vertical, la háptica y los lectores de pantalla requieren pruebas en dispositivo físico.
- Expo CLI reescribe `tsconfig.json`, por lo que se excluye de Prettier.
