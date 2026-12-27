# Rediseño UX/UI integral de cupii — Propuesta de dirección de diseño

> **Estado:** propuesta para decidir · 2026-12-27 · prototipo navegable en `prototypes/redesign/` (`npm run dev`).
> **Nada de esto modifica la app real**: ni componentes, ni tokens, ni backend. Todas las personas y fotos son las identidades **ficticias** de la demo.

## 0. Resumen y decisión recomendada

**Recomiendo la dirección B · Verbena** («social, festiva y con criterio»), con dos préstamos de las otras: los **momentos en modo noche** (revelación, fin de ronda) que en C funcionan muy bien, y la **contención tipográfica** de A (una sola familia display, pocos tamaños).

Por qué, en una frase: cupii no es una app de citas con un extra social; es **un juego de amigos que termina en citas**. Verbena es la única dirección que expresa esa mecánica (comunidad, complicidad, sellos de «¡Flechazo!») sin parecer infantil ni parecerse a Tinder, Bumble o Hinge, y es la evolución más natural de lo que ya existe (mantiene Bricolage Grotesque + Plus Jakarta Sans y el lienzo cálido).

Los cinco cambios que más mejoran el producto, por este orden:

1. **Una marca, un color de acción:** mandarina = marca = «¡Flechazo!». Se acaba la competencia entre violeta, coral y lima.
2. **La pareja como protagonista en Cupido:** una tarjeta, un conector, nombres sobre la foto, sello al arrastrar y **rondas cortas con final** en lugar de un contador infinito.
3. **La revelación del emparejamiento como momento de marca** en tres tiempos (expectación → unión → «Os unió la comunidad»).
4. **Invitar amigos y «Tu equipo de Cupidos»**: la pieza de crecimiento que hoy no existe y que hace atractiva cupii a quien ya tiene pareja.
5. **Cuatro pestañas** (Cupido · Para ti · Mensajes · Tú), con el progreso de Cupido dentro de «Tú».

## 1. Evaluación crítica del diseño actual

Capturas reales tomadas el 2026-12-27 de la demo web (390 px) y de las fases 9–12: están en el prototipo (dirección «Actual» y vista «Actual vs. nueva»).

| Pregunta | Diagnóstico | Veredicto |
|---|---|---|
| ¿La paleta transmite la personalidad adecuada? | Violeta 600 como marca + crema + coral + lima + ámbar. Cada color tiene un uso, pero **ninguno manda**: el violeta (botón «Empezar», segmentados, pestaña) compite con el coral («¡Flechazo!», «Me interesa», sello de Cupidos) y la lima aparece en chips sueltos. El violeta saturado sobre crema es el «violeta de startup» de 2020. | ❌ Sin jerarquía |
| ¿Violeta, crema, coral y lima funcionan juntos? | Por pares sí (violeta+lima, coral+crema); los cuatro a la vez, no: son tres saturados de temperatura distinta sobre un cuarto cálido. El resultado es alegre pero **ruidoso**, y por eso cuesta que algo destaque de verdad. | ❌ |
| ¿Parece moderna, atractiva y profesional? | Profesional y limpia sí; atractiva a medias. Las pantallas son correctas pero planas: listas, tarjetas blancas y mucho texto gris. | 🟡 |
| ¿Tiene personalidad propia o parece plantilla? | El wordmark con las dos íes unidas y el `FlechazoMark` son propios y buenos. El resto (segmentados, tarjetas, filas de ajustes, iconos Ionicons) es **plantilla**. | 🟡 |
| ¿Son atractivas las tarjetas de perfil? | En «Para ti», sí (foto grande). En Cupido, no: dos fotos estrechas con velo y una banda de chips; la pareja se lee como «dos tarjetas pegadas». | 🟡/❌ |
| ¿Las fotos tienen protagonismo? | En «Para ti» sí; en Cupido, en el perfil (miniatura de 80 px) y en el chat, no. | 🟡 |
| ¿Los botones tienen personalidad? | Círculos genéricos en Cupido; pastillas violeta en el resto. «¡Flechazo!» —la acción más importante de la app— es un círculo de 64 px. | ❌ |
| ¿La navegación es intuitiva? | Sí en lo básico. Pero con «Ranking» son **cinco pestañas** a 320 px, y hay dos maneras de llegar a lo mismo (Ranking como pestaña y como sección del Perfil). | 🟡 |
| ¿Espacios, márgenes y proporciones? | Escala de 4 bien aplicada; el problema es de **densidad**: el perfil y las notificaciones son listas largas con poca jerarquía; la tarjeta de deshacer de «Para ti» desplaza el contenido. | 🟡 |
| ¿Tipografía adecuada? | Bricolage Grotesque + Plus Jakarta Sans es una **buena elección** y se conserva. Se usa demasiado tamaño intermedio y muy poco display. | ✅ (uso mejorable) |
| ¿Iconos coherentes? | Ionicons de trazo + símbolos SVG propios con relleno + emojis de chispa: tres lenguajes. | ❌ |
| ¿Las animaciones aportan valor? | La del Flechazo es la única con intención, pero vela las fotos y no recompensa. No hay feedback de progreso ni transiciones entre pantallas. | 🟡 |
| ¿Transmite diversión, confianza y ganas de conocer gente? | Confianza, sí (tono, privacidad, textos honestos). Diversión y ganas, poco: la experiencia de Cupido parece una tarea («0 evaluadas · 0 flechazos»). | 🟡 |

**Conclusión:** la base funcional y ética es muy sólida (reglas de privacidad, binario sin deshacer, sin porcentajes). El problema es de **dirección artística y de ritmo**: falta un color que mande, una forma propia de presentar a la pareja y momentos que se recuerden. Merece un **cambio de dirección artística**, no un retoque.

## 2. Investigación visual de la competencia

> Nota de honestidad: el informe de las 26 aplicaciones mencionado no está en el repositorio. Esta síntesis se apoya en el análisis de mercado de la Fase 1B ([DESIGN_SYSTEM §11](../../docs/DESIGN_SYSTEM.md)) y en el conocimiento público y general de estas apps; no se han hecho capturas nuevas de terceros ni se copia ninguna identidad.

### 2.1 Las mejores soluciones, comparadas

| App | Paleta y tipografía | Fotos y tarjetas | Navegación y CTA | Microinteracciones | Qué la hace reconocible |
|---|---|---|---|---|---|
| **Hinge** | Blanco/negro, serif editorial, casi sin color | Fotos grandes intercaladas con preguntas; se reacciona a una parte concreta | CTA discreto («me gusta» sobre cada bloque) | Mínimas, sobrias | El perfil como **conversación**; la serif |
| **Bumble** | Amarillo propio + negro, sans redonda | Tarjeta vertical con secciones | Botones grandes, muy claros | Suaves | **Un color propietario** que se ve a 10 m |
| **Tinder** | Degradado rojo-naranja, sans geométrica | Foto a sangre; información mínima | Fila de botones circulares | El swipe y el sello «LIKE/NOPE» | El **gesto** y su sello |
| **Feeld** | Oscuro, tipografía editorial, imágenes artísticas | Fotos tratadas, más moda que catálogo | Sobria | Lentas, elegantes | Atmósfera **adulta y curada** |
| **Raya** | Negro + blanco, minimalismo de lujo | Retratos casi de revista | Muy contenida | Transiciones precisas | **Exclusividad** |
| **Timeleft** | Colores planos cálidos, ilustración | Poca foto; grupos y mesas | Un CTA por pantalla | Revelaciones por pasos | La **cita como evento** con expectación |
| **Partiful** | Saturado, pegatinas, tipografías expresivas | Invitaciones como objeto | Compartir en primer plano | Confeti, pegatinas | La **invitación bonita que se comparte sola** |
| **Duolingo** | Verde propio, ilustración gruesa | — | Rondas con final, rachas | Celebraciones breves y frecuentes | **Progreso** como identidad |
| **Strava** | Naranja + blanco | Datos visuales | — | Logros y segmentos | **Reconocimiento entre pares** |
| **BeReal** | Negro + blanco | Doble foto | Ritmo diario | Notificación-evento | **Doble foto** y ritual |
| **Rivet** (concepto más cercano) | — | Desconocidos valoran si dos personas encajan | — | «Karma» del matchmaker | Es la referencia funcional directa: cupii se diferencia por **amistades + calidad sobre cantidad** |

### 2.2 Qué hace reconocible a una app (y qué tomamos)

1. **Un color propietario dominante** (Bumble, Tinder, Strava) → cupii: **mandarina** como color único de acción y marca.
2. **Un gesto o momento propio** (sello de Tinder, doble foto de BeReal) → cupii: **la pareja unida por la flecha** y el sello «¡Flechazo!».
3. **Un objeto que se comparte** (Partiful) → cupii: la **invitación «Sé mi Cupido»** y, en el futuro, la historia de la conexión.
4. **Progreso con final** (Duolingo) → cupii: **rondas de 5 parejas**; reputación por aciertos, nunca por volumen.
5. **Contexto antes que puntuación** (Hinge) → cupii: **«Por qué podríais encajar»** sin porcentajes.

Lo que **no** tomamos: degradados rojos y corazones genéricos (cliché del sector, prohibido por nuestra guía), oscuridad por defecto (asocia la app a «ligar de noche»), confeti en el match (regla vigente), puntos por acción y rachas que castigan (contrarios a la política de reputación).

## 3. Tres direcciones artísticas

Las tres están construidas completas en el prototipo (14 pantallas cada una, misma navegación) y se pueden comparar a la vez en la vista **«3 direcciones»**. Tokens exactos en la vista **«Sistema»**.

### A · Sobremesa — natural, editorial y cercana

- **Personalidad:** una sobremesa con amigos; pausada, cálida y de confianza. Papel, tinta y fotos con marco de copia.
- **Público:** 28–45 años que huyen del swipe; Cupidos con pareja que ayudan con calma.
- **Paleta:** Papel `#F3EDE2` (fondo), Bosque `#2E5A4C` (acción y marca), Terracota `#C95B3A` («¡Flechazo!»), Mostaza `#E0A42E` (logros), Salvia `#DCE6DA` (chips), Tinta `#1E2A22` (texto y noche).
- **Tipografía:** Fraunces (titulares, con itálicas expresivas) + Instrument Sans (texto).
- **Forma:** radios contenidos (botón 14, tarjeta 20), sombras de papel, **fotos enmarcadas y ligeramente giradas** en Cupido; arcos en la bienvenida.
- **Iconografía e ilustración:** trazo fino; ilustración de línea.
- **A favor:** máxima confianza y madurez; las fotos parecen recuerdos; envejece bien. **En contra:** poca energía para el juego de Cupido; cercana al tono de Hinge; serif delicada en tamaños pequeños.

### B · Verbena — social, festiva y con criterio ★ recomendada

- **Personalidad:** la energía de una verbena de barrio: gente, color y complicidad, con oficio. Pegatinas y sellos con borde de tinta, y una ciruela profunda que da seriedad.
- **Público:** 22–38 años y, sobre todo, **sus amistades**: Cupidos con o sin pareja que quieren pasarlo bien ayudando.
- **Paleta:** Mandarina `#FF5A2C` (marca, CTA y «¡Flechazo!»), Ciruela `#25113A` (texto, bordes, noche), fondo **Lavanda** `#F3F0FA` (revisado: sustituye a Horchata `#FFF5EA`; ver «Fondos alternativos» abajo), Lila `#D9CCFF` (comunidad), Limón `#E4F45B` (pegatinas de logro, con moderación), Blanco (tarjetas).

**Fondos alternativos (revisión tras la primera validación).** Horchata tiñe todo de melocotón y resta contraste al mandarina. En el prototipo, el panel «Fondo de Verbena» de la barra lateral cambia el lienzo en vivo (solo `bg`, `bg2`, `surface2` y `line`; mandarina, ciruela, lila y limón se mantienen):

| Fondo | `bg` / `bg2` | Carácter | Valoración |
|---|---|---|---|
| Horchata | `#FFF5EA` / `#FBE7D3` | Crema melocotón (original) | Cálido, pero empasta con el mandarina |
| Hueso | `#F6F4EF` / `#EBE7DF` | Blanco roto casi neutro | La opción más segura y «producto»; las fotos mandan |
| Arena | `#EFE7DA` / `#E3D8C7` | Beige papel | Tarjetas blancas muy visibles; tono editorial, cercano a Sobremesa |
| **Lavanda ★** | `#F3F0FA` / `#E7E1F6` | Lila muy pálido, primo de la ciruela | **Recomendado**: el mandarina vibra por contraste complementario y la marca se reconoce al instante |
| Salvia | `#EFF2EA` / `#E2E8DA` | Verde grisáceo | Fresco y natural; menos festivo |

Con Lavanda, las chispas lilas pierden algo de contraste con el lienzo; si se elige, las chispas pasan a borde de tinta fino o a blanco con icono lila (a decidir en la implementación).

**Tarjeta de pareja (revisión).** Verbena adopta las dos copias tipo polaroid sueltas y torcidas de Sobremesa, con su propio acento: cinta lila/limón, borde de tinta de 2 px, sombra sólida desplazada y el sello «¡Flechazo!» como conector.

**Ficha de persona (revisión).** La hoja anterior era una foto y bloques de texto iguales. La nueva ficha alterna ritmo visual y es útil para decidir como Cupido: pestañas con las dos personas de la pareja, foto grande con nombre, ciudad y profesión, la frase de presentación en un bloque noche con comilla mandarina, «N chispas con…» con las coincidencias resaltadas, fotos en polaroid intercaladas con las preguntas en bloques de color (lila y limón), «Además le gusta», un acceso a la otra persona y el veredicto en el pie («Valoras a la pareja, no a la persona»). Sin distancias, apellidos ni porcentajes.
- **Tipografía:** Bricolage Grotesque 700–800 + Plus Jakarta Sans 400–800 (**se conservan**).
- **Forma:** pastillas con **borde de tinta de 2 px y sombra desplazada** («pegatina»), tarjetas de 28, fotos de 22, barra de pestañas **flotante** en ciruela con la pestaña activa en mandarina.
- **Iconografía e ilustración:** trazo redondeado de 1,9 px; pegatinas y sellos giradas ±3°; ilustración = fotos recortadas como pegatinas.
- **A favor:** expresa la mecánica diferencial; muy reconocible sin parecerse a nadie; atractiva para Cupidos con pareja; evolución natural de lo actual. **En contra:** exige disciplina (si se abusa de pegatinas y limón, se vuelve infantil); el mandarina exige texto ciruela, nunca blanco.

### C · Nocturna — moderna, tecnológica y premium

- **Personalidad:** una noche en la ciudad: oscura, precisa y brillante.
- **Público:** 20–32 años urbanos que asocian lo oscuro a lo premium.
- **Paleta:** Medianoche `#0A0C18`, Grafito `#161A33`, Lima ácido `#D4FF3F` (único acento), Pervinca `#8C8CFF`, Agua `#52E3D4`, Luz `#F2F1FF`.
- **Tipografía:** Unbounded (ancha, tecnológica) + Manrope.
- **Forma:** fotos a sangre con anillos luminosos, pareja **apilada en vertical**, dock flotante con Cupido en el centro.
- **A favor:** las fotos brillan; aspecto premium inmediato; un solo acento muy fácil de mantener. **En contra:** fría y nocturna (contradice «tus amigos te presentan a alguien»); muy vista en producto tecnológico; peor a pleno sol y en textos largos; obliga a mantener un tema claro paralelo.

### Comparación y decisión

| Criterio (peso) | A Sobremesa | B Verbena | C Nocturna |
|---|---|---|---|
| Expresa la mecánica social de Cupido (30 %) | 2/5 | **5/5** | 3/5 |
| Diferenciación en el mercado (20 %) | 3/5 | **5/5** | 2/5 |
| Confianza y madurez (15 %) | **5/5** | 4/5 | 3/5 |
| Protagonismo de la foto (15 %) | 4/5 | 4/5 | **5/5** |
| Coste de migración desde lo actual (10 %) | 2/5 | **4/5** | 2/5 |
| Accesibilidad y legibilidad (10 %) | 4/5 | 4/5 | 3/5 |
| **Total ponderado** | 3,2 | **4,5** | 3,0 |

No propongo una cuarta dirección: B con los momentos noche de C y la contención tipográfica de A cubre lo que faltaba. Si el propietario prefiriera más madurez, la alternativa sería **A con la mecánica de sellos de B**, no C.

## 4. Rediseño de la experiencia, pantalla a pantalla

Formato: **Problema → Cambio → Por qué → Composición → Componentes.** Las marcadas con ▶ están en el prototipo; el resto se describe.

### ▶ Onboarding y bienvenida
- **Problema:** pantalla de texto con cuatro opciones del mismo peso (demo, correo, cuenta, documentos); no muestra personas ni la mecánica.
- **Cambio:** héroe con 3 fotos-pegatina y sellos («¡Flechazo!», «9 Cupidos»), promesa en una frase, un CTA («Empezar») y uno secundario («Ya tengo cuenta»); demo y documentos como enlaces.
- **Por qué:** 5 segundos para entender qué es y por qué es distinta.
- **Composición:** collage 55 % → wordmark + titular + subtítulo → pie con CTA (visible a 320×568).
- **Componentes:** `HeroCollage`, `Wordmark`, `Button`, `LegalFootnote`.

### ▶ Elegir cómo usar cupii
- **Problema:** filas de lista con iconos de colores sin significado; no habla a quien ya tiene pareja.
- **Cambio:** 3 `ChoiceCard` grandes (radio accesible) con beneficio; «Ser Cupido · ideal si ya tienes pareja»; «Continuar» en el pie.
- **Componentes:** `ChoiceCard`, `StickerIcon`, `Screen footer`.

### Registro e inicio de sesión (descrito)
- **Problema:** correcto y seguro, pero visualmente es un formulario genérico.
- **Cambio:** mantener «un objetivo por pantalla», con cabecera ilustrada mínima (pegatina del paso), campos de 56 px con borde de 2 px ciruela al enfocar, `PasswordField` con «Mostrar», códigos en 6 casillas grandes, errores en el pie encima del CTA. Sin enumeración de cuentas (regla vigente).
- **Componentes:** `TextField`, `PasswordField`, `CodeField`, `StepHeader`, `InlineError`.

### Configuración del perfil (descrito; asistente actual de 6 pasos)
- **Problema:** 6 pasos largos con todo en scroll (nombre, fecha, ciudad y género en el paso 1); «Siguiente» deshabilitado sin decir qué falta hasta el final del formulario.
- **Cambio:** pasos más cortos (una pregunta por pantalla para lo obligatorio), progreso segmentado como las rondas, **vista previa en vivo de tu tarjeta** en el paso de fotos y en el final («Así te verán»), y lo opcional (preguntas, estilo de vida) como «Mejorar mi perfil» después.
- **Por qué:** cuanto antes se llega a Cupido (que no requiere perfil completo), antes se engancha.
- **Componentes:** `StepProgress` segmentado, `PhotoGrid`, `LivePreviewCard`, `ChoiceChips`.

### Preferencias (descrito)
- **Problema:** bien resueltas en reglas (límites estrictos, `anyGender` explícito) pero densas.
- **Cambio:** tarjeta «Solo tú ves esto» con candado, géneros como chips grandes, `RangeSlider` con burbujas de valor y texto en vivo («Personas de 27 a 38 años, a menos de 30 km»). Sin intenciones sentimentales (ADR 0011).
- **Componentes:** `PrivateBadge`, `ChoiceChips`, `RangeSlider`, `SummaryLine`.

### Pantalla principal
- **Decisión:** no hay «home» genérica: la pestaña inicial es **Cupido** para quien es Cupido y **Para ti** para quien solo busca pareja. Una pantalla de inicio con resúmenes sería otra capa entre la persona y la acción.

### ▶ Descubrimiento («Para ti») y tarjetas de perfil
- **Problema:** píldora coral con «12 Cupidos» compite con la cara; muestra la distancia; «En común» cortado; el deshacer empuja el contenido; segmentado violeta.
- **Cambio:** foto a sangre con barras de galería y toque por zonas; sello de comunidad con monogramas; solo nombre, edad, ciudad y profesión; chispas + «Por qué podríais encajar»; «Descartar / Me interesa» en el pie; **deshacer como aviso flotante**; «Revisadas» como icono de cabecera. Gesto igual que en Cupido, con sellos «Me interesa / Descartar».
- **Componentes:** `PersonCard`, `GalleryBars`, `CommunityStamp`, `SparkChip`, `UndoToast`.

### ▶ Evaluación como Cupido y acciones «¡Flechazo!» / «No encajan»
Ver §5.1. Componentes: `PairCard`, `PairConnector`, `SwipeStamp`, `RoundProgress`, `VerdictButton`, `ProfileSheet`.

### ▶ Fin de ronda (nueva)
Ver §5.1. Componentes: `Moment`, `StatTrio`, `LevelProgress`, `BadgeSticker`.

### ▶ Invitaciones a amigos (nueva)
Ver §5.3. Componentes: `ShareCard`, `ChannelButton`, `TeamRow`, `Monogram`.

### ▶ Resultados de compatibilidad («Por qué podríais encajar»)
- **Problema:** hoy solo hay una lista de texto en el detalle; no se explica el porqué.
- **Cambio:** retratos unidos por el símbolo, «Lo que compartís» agrupado, **respuestas enfrentadas** (la química se ve) y la comunidad en lenguaje natural. **Nunca porcentajes ni puntuaciones** (política de afinidad).
- **Componentes:** `DuoPortrait`, `SparkGroup`, `PromptPair`, `CommunityBlock`.

### ▶ Emparejamientos y descubrimiento de quién os emparejó
Ver §5.2. Componentes: `RevealMoment`, `DuoPortrait`, `CupidSignature`.

### ▶ Conexión (detalle del match)
- **Problema:** es un perfil más con «Enviar mensaje».
- **Cambio:** portada con «Conectasteis hoy», **3 rompehielos** basados en vuestras chispas que abren el chat con el texto listo (editable, nunca se envía solo), respuesta destacada, feedback privado «¿Te pareció una buena recomendación?», «Enviar mensaje» en el pie.
- **Componentes:** `ConnectionHeader`, `IcebreakerCard`, `FeedbackChoice`.

### ▶ Mensajes y chat
- **Problema:** lista sin jerarquía; chat sin contexto y con compositor apagado.
- **Cambio:** carril de **«Nuevas conexiones»** arriba (con anillo mandarina) y conversaciones debajo; en el chat, banda de origen («Os conectó la comunidad · Juegos de mesa y café»), sugerencias encima del compositor mientras no hay mensajes, burbujas propias en mandarina con texto ciruela, botón enviar icónico. Sin «escribiendo», «en línea», fotos ni reacciones (reglas vigentes).
- **Componentes:** `NewMatchesRail`, `ConversationRow`, `OriginBanner`, `Bubble`, `SuggestionChips`, `Composer`.

### ▶ Notificaciones
- **Cambio:** agrupadas por «Hoy / Esta semana», icono por tipo con su color, punto de no leída, «Marcar leídas» en la cabecera, toque al destino. Textos siempre neutros (nunca el texto de un mensaje, bloqueos ni descartes).
- **Componentes:** `NotificationRow`, `TypeIcon`.

### ▶ Perfil personal («Tú») y configuración
- **Problema:** el perfil es una lista de tareas («Completa tu perfil 55 %»); Ranking y recompensas dispersos; 5 pestañas.
- **Cambio:** portada con tu foto; «Cómo me ven» / «Editar»; tarjeta **«Tu Cupido»** en ciruela (nivel con anillo, insignias como pegatinas, conexiones con tu ayuda, tu equipo, Clasificación, Invitar); sugerencia compacta «Te faltan 3 detalles»; ajustes en una lista agrupada (Preferencias · Notificaciones · Centro de seguridad · Cuenta y privacidad).
- **Componentes:** `ProfileCover`, `CupidCard`, `LevelRing`, `BadgeSticker`, `SettingsRow`.

### ▶ Estados vacíos, de carga, errores y confirmaciones
- **Cambio:** esqueletos con la forma real de las tarjetas; vacíos con ilustración de marca **y una acción útil** (invitar amigos); errores humanos con «Reintentar» y tranquilidad («tu voto anterior está guardado»); confirmaciones destructivas honestas (`Button danger`) y avisos breves.
- **Componentes:** `Skeleton`, `EmptyState`, `ErrorState`, `ConfirmSheet`, `Toast`.

### Suscripciones y monetización (descrito)
- **Decisión:** **no en esta etapa.** Las reglas vigentes prohíben monedas, compras y visibilidad pagada (ADR 0026), y cobrar antes de tener densidad de comunidad destruye la propuesta.
- **Futuro (si se aprueba):** «cupii Plus» solo con **comodidad**, nunca con ventaja sobre otras personas: más rondas de Cupido al día, ver tus «Revisadas» sin límite de tiempo, temas de la tarjeta de invitación. **Descartado:** pagar por aparecer más, ver quién te ha dicho que sí, o «superflechazos».

## 5. Mecánicas diferenciales

### 5.1 Experiencia de Cupido

| Aspecto | Propuesta | Regla que respeta |
|---|---|---|
| Presentación | Una **tarjeta de pareja** con las dos fotos a la misma altura, nombre y ciudad sobre la foto y un **conector** (pegatina con el símbolo) en la unión. Debajo, 2–3 chispas en común | Sin apellidos ni distancias en Cupido |
| Fotos | Foto principal grande; toque en una persona ⇒ **hoja** con sus fotos y respuestas | Fotos solo de la asignación |
| Acciones | Dos botones grandes en el pie: «No encajan» (blanco, neutro, nunca rojo) y «¡Flechazo!» (mandarina, más ancho). Gesto con umbral 28 % / 900 px/s. Atajos ← → | Binario y **sin deshacer**; no penalizar «No encajan» |
| Animación | Al arrastrar aparece el **sello** «¡FLECHAZO!» o «NO ENCAJAN». Al votar «¡Flechazo!», una **flecha cruza la pareja** y el símbolo estalla en el conector (≈ 640 ms); la tarjeta sale y la siguiente, que ya asomaba, sube con un muelle | Voto registrado al instante; animación inerte |
| Feedback | Contador de Flechazos con rebote; barra de ronda que se rellena | La app solo suma con confirmación del servidor |
| Progresión | **Rondas de 5 parejas** con final y pantalla de cierre: «Buen ojo», tu nivel (que sube **por aciertos**, no por votar), insignia nueva si procede | Sin puntos por acción (ADR 0025) |
| Participación | «Mi impacto» agregado (conexiones con tu ayuda), equipo de amigos, «Volver mañana» | Nunca parejas concretas ni estados |

### 5.2 Experiencia de emparejamiento

1. **Expectación:** al nacer el match, la persona ve una pantalla noche con el símbolo latiendo: «Tenemos algo para ti · Toca para descubrirlo».
2. **Revelación:** las dos fotos llegan desde los lados y se unen; el símbolo aparece en el centro; «¡Habéis conectado!».
3. **Origen:** «Os unió la comunidad: 9 Cupidos dijeron ¡Flechazo! al veros juntos» y, si alguno eligió **firmar** su Flechazo, su nombre de pila con monograma.
4. **Acción:** «Ver conexión» (donde están los rompehielos y «Enviar mensaje») o «Seguir descubriendo». Sin confeti, sin rosa y sin «Enviar mensaje» en la celebración (regla vigente).
5. **Compatibilidad:** siempre explicada con chispas y respuestas, nunca con cifras.

> ⚠️ **La firma de Cupidos es nueva y requiere aprobación y ADR**: hoy los candidatos no ven a los Cupidos. Propuesta: firma **voluntaria y por voto**, solo nombre de pila y monograma, nunca entre personas bloqueadas, y nunca revela quién votó «No encajan». Sin firma, el bloque muestra solo el número.

### 5.3 Experiencia social

- **Invitar amigos:** «Tu equipo de Cupidos» con una **tarjeta compartible** («Alex quiere que seas su Cupido») sin datos privados; canales: copiar enlace, WhatsApp, hoja del sistema; lista de quién se ha unido y pendientes. *(Requiere backend nuevo: invitaciones con caducidad, sin vincular cuentas por correo.)*
- **Compartir resultados:** compartir **la invitación y tus logros de Cupido** (nivel, insignia); **nunca** parejas concretas ni capturas de perfiles ajenos.
- **Dinámicas de grupo (futuro):** «Rondas en grupo»: un grupo de amigos valora las mismas parejas en una quedada y al final comparan cuántos Flechazos coincidieron (agregado, sin revelar votos individuales a las parejas).
- **Reconocer a los mejores Cupidos:** niveles, insignias y clasificación **voluntaria** con alias (ya existen, Fases 10–11) presentados como pegatinas en «Tu Cupido»; «Descubrir Cupidos» se mantiene en la clasificación.
- **Gamificación adulta:** rondas con final, logros por **acierto**, celebraciones breves; nada de rachas que castigan, monedas, cofres ni sonidos de tragaperras.

## 6. Prototipo navegable

- **Ejecutar:** `cd prototypes/redesign && npm run dev` → **http://127.0.0.1:5180**. Sin dependencias (solo Node ≥ 18), sin backend ni cuentas. Las fotos se leen de `apps/mobile/assets/demo-photos` sin copiarlas. `npm run build` genera `dist/` autocontenido.
- **Selector de diseño** (barra superior): Actual · A · B (recomendada) · C. Cambiar de dirección **conserva la pantalla y el estado** (ronda, decisiones, chat). Atajos 1–4.
- **Vistas:** Prototipo · **Actual vs. nueva** (captura real a la izquierda, propuesta interactiva a la derecha, diferencias visuales, de UX y motivo) · **3 direcciones** a la vez · **Sistema** · **Documento** (este texto).
- **Recorrido sugerido:** Inicio → Empezar → elegir «Ser Cupido» → votar 5 parejas (arrastrando o con botones) → fin de ronda → Invitar amigos → pestaña Para ti → «Me interesa» en Nuria → «Demo: simular…» → tocar para revelar → Ver conexión → rompehielos → enviar → Tú → campana.
- **Teléfono a 390×844** (proporción real), escalado para caber en pantalla.

| Criterio de aceptación | Dónde |
|---|---|
| Abrir en el navegador | `npm run dev` |
| Ver las tres direcciones | Selector superior y vista «3 direcciones» |
| Cambiar de una a otra | Selector o teclas 1–4, sin perder la navegación |
| Comparar actual y nuevo | Dirección «Actual» y vista «Actual vs. nueva» |
| Recorrer los flujos | Barra lateral y botones dentro del teléfono |
| Interactuar con tarjetas y botones | Arrastre, toques por zonas, hojas, avisos con deshacer |
| Ver animaciones y transiciones | Flechazo, sellos, entrada de tarjetas, revelación, burbujas, transiciones |
| Saber qué recomienda Claude y por qué | Insignia «Recomendada», botón lateral y §0 / §3 |

## 7. Sistema de diseño definitivo (dirección B · Verbena)

Pensado para trasladarse a `apps/mobile/src/design/tokens.ts` **conservando los nombres semánticos actuales** (cambian los valores, no las claves), de modo que la migración sea por fases.

### 7.1 Color

| Token (actual → nuevo valor) | Valor | Uso |
|---|---|---|
| `background` | `#F3F0FA` Lavanda (alternativas: Hueso `#F6F4EF`, Arena `#EFE7DA`, Salvia `#EFF2EA`, Horchata `#FFF5EA`) | Lienzo |
| `backgroundAlt` | `#FBE7D3` | Bloques secundarios, sugerencias |
| `surface` | `#FFFFFF` | Tarjetas |
| `surfaceRaised` | `#FFF9F3` | Chips neutros |
| `ink` | `#25113A` Ciruela | Texto principal, bordes de pegatina (≥ 15:1 sobre cualquiera de los fondos propuestos) |
| `inkMuted` | `#5B4C6C` | Texto secundario (≥ 7:1) |
| `inkSubtle` | `#958AA3` | Pies y marcas de tiempo (solo ≥ 13 px y no esencial) |
| `border` | `#EEDFD0` | Líneas |
| `primary` = `accent` | `#FF5A2C` Mandarina | Marca, CTA, «¡Flechazo!», activo. **Texto encima siempre `ink`** (5,5:1); nunca blanco (3,1:1) |
| `primarySoft` / `accentSoft` | `#FFE1D4` / texto `#8E2A0B` | Fondos suaves de marca |
| `lilac` (nuevo) | `#D9CCFF` / texto `#3E218C` | Comunidad, Cupidos, chispas |
| `lime` | `#E4F45B` / texto `ink` | Solo pegatinas de logro (máx. 1 por pantalla) |
| `night` | `#25113A` / `nightSoft` `#3A2353` / `onNight` `#FFF5EA` | Momentos: revelación, fin de ronda, «Tu Cupido» |
| `success` / `danger` | `#1A9A68` / `#C23A3A` | Estados; `danger` solo para lo irreversible |
| `no_fit` | `surface` + borde `ink` | «No encajan»: neutro y digno |

### 7.2 Tipografía

| Estilo | Fuente | Tamaño / interlínea | Uso |
|---|---|---|---|
| `display` | Bricolage Grotesque 800 | 34–38 / 1,05, −2 % | Bienvenida y momentos |
| `h1` | Bricolage 800 | 28–30 / 1,1 | Títulos de pestaña |
| `h2` | Bricolage 700 | 22 / 1,2 | Títulos de pantalla interna |
| `title` | Bricolage 700 | 17 / 1,3 | Secciones |
| `name` | Bricolage 800 | 19 (pareja) · 30 (persona) | Nombre y edad sobre foto |
| `body` | Plus Jakarta Sans 400 | 15 / 1,45 | Texto |
| `bodyStrong` / `label` | Jakarta 700–800 | 15–16 | Botones, etiquetas |
| `caption` | Jakarta 600 | 13 | Secundario |
| `overline` | Jakarta 800, +8 %, mayúsculas | 12 | Sobretítulos |

Mínimos: 15 cuerpo, 13 secundario, nunca < 12; campos web ≥ 16 px.

### 7.3 Espaciado, radios y sombras
- **Espaciado:** escala de 4 (`4 8 12 16 20 24 32 40`); margen lateral **20** (antes 16) y 16 dentro de tarjetas.
- **Radios:** botón y chip `pill`; tarjeta **28**; foto **22**; hoja **28**; campo 16.
- **Sombras:** `card` `0 14 34 rgba(37,17,58,.14)`; `sticker` **`0 4 0 #25113A`** (desplazada, sin desenfoque) para botones y pegatinas; `float` `0 16 34 rgba(37,17,58,.28)` para la barra de pestañas.

### 7.4 Componentes
- **Botones:** `primary` (mandarina + borde y sombra ciruela; pulsado = baja 3 px y pierde la sombra), `secondary` (blanco + borde ciruela), `ghost`, `danger`. Alto 54 (42 en `sm`).
- **VerdictButton:** `fit` (mandarina, 1,25× ancho) y `no_fit` (blanco), 62 px, icono + texto.
- **Inputs:** 56 px, fondo blanco, borde 2 px `border` → `ink` al enfocar; ayuda y contador debajo; error en `danger` con icono.
- **Tarjetas:** `PairCard`, `PersonCard` (blanco, 28, padding 8), `CupidCard` (noche), `ShareCard` (noche + sombra mandarina).
- **Avatares:** foto circular (40/58/70) con anillo mandarina si es nueva; `Monogram` lila para Cupidos (nunca fotos de Cupidos).
- **Etiquetas:** `SparkChip` (lila, icono por categoría), `Tag` (mayúsculas 11 px), `Sticker` (borde 2 px, sombra 2 px, giro ±3°).
- **Iconos:** un solo set de trazo redondeado 1,9 px en rejilla de 24 (sustituye a Ionicons); relleno solo en activo; único símbolo propio: «¡Flechazo!» (corazón sólido + flecha). Sin otros corazones.
- **Navegación:** barra flotante ciruela de 64 px, 4 pestañas; activa en mandarina con etiqueta; inactivas solo icono con `aria-label`.
- **Feedback:** `Toast` (ciruela, acción en limón), `RoundProgress`, `LevelRing`, `Skeleton`, `EmptyState`, `ErrorState`, `ConfirmSheet`.

### 7.5 Movimiento

| Token | Valor | Uso |
|---|---|---|
| `fast` | 150 ms | Pulsado, chips |
| `base` | 260 ms | Entrada de pantallas, siguiente tarjeta |
| `slow` | 420 ms | Hojas, revelación |
| `spring` | `cubic-bezier(.3,1.5,.5,1)` | Sellos, contadores, insignias |
| `swipe` | 28 % del ancho o 900 px/s; giro ≤ 10° | Cupido y «Para ti» |
| `flechazo` | ≈ 640 ms (flecha 0–460, símbolo 180–600, sello 260–500) + salida 320 | Voto positivo |
| `reveal` | fotos 800 ms, símbolo +450, textos escalonados +500/+650/+1100 | Match |
| `reduced` | solo opacidad | `prefers-reduced-motion` / «Reducir movimiento» |

## 8. Decisiones y priorización

### Imprescindibles (siguiente fase de implementación)
1. **Nueva paleta B y tokens** con los nombres actuales (mandarina = marca = Flechazo; ciruela; lila; limón restringido). *Base de todo lo demás.*
2. **PairCard + sellos + nueva animación del Flechazo** en Cupido. *Es la mecánica diferencial.*
3. **Botones con personalidad** (`primary`, `secondary`, `VerdictButton`) y **barra de 4 pestañas** (Ranking dentro de «Tú»).
4. **Para ti sin distancia**, sello de comunidad discreto y deshacer flotante. *Corrige incoherencias con la propia guía.*
5. **Revelación del match en tres tiempos** (sin firma de Cupidos hasta su ADR).
6. **Un solo set de iconos** y retirada de emojis/Ionicons mezclados.

### Muy recomendables
7. **Rondas de 5 parejas y pantalla de fin de ronda** (requiere decidir con el motor el tamaño de ronda; sin puntos por acción).
8. **Conexión con rompehielos** y chat con banda de origen y sugerencias.
9. **«Tu Cupido»** en el perfil y perfil con portada.
10. **Invitar amigos / Tu equipo** (requiere backend de invitaciones y ADR).
11. Estados de carga, vacío y error con el nuevo estilo.

### Interesantes para futuras versiones
12. Firma voluntaria de Cupidos en la revelación (ADR de privacidad).
13. Rondas en grupo.
14. Historia compartible de una conexión (solo con el consentimiento de ambos).
15. Modo oscuro completo derivado de los tokens noche.
16. cupii Plus de comodidad (si se aprueba monetizar).

### Descartadas
- **Porcentajes o puntuaciones de compatibilidad** (prohibido y engañoso).
- **Confeti, corazones genéricos y rosa** en el match.
- **Rachas que castigan, monedas, cofres, «superflechazos»** y pagar por visibilidad.
- **Modo oscuro por defecto** (dirección C): contradice el tono social y diurno.
- **Deshacer en Cupido** o un tercer botón de duda (votos definitivos, regla vigente).
- **Mostrar quién te descartó** o cualquier rechazo individual.

### Qué conservaría
Bricolage Grotesque + Plus Jakarta Sans · el wordmark con las íes unidas · el símbolo «¡Flechazo!» · el lienzo cálido · el binario sin deshacer · «Chispas en común» · la honestidad de los textos y la etiqueta «Demo» · las acciones en el pie visibles a 320×568 · las reglas de foco y accesibilidad.

### Qué eliminaría
El violeta como color de marca · la lima en chips de uso diario · el ámbar de «dudas» (ya sin uso) · el contador «N evaluadas · N flechazos» · el segmentado «Nuevas/Revisadas» · la pestaña Ranking · los retratos ilustrados como respaldo principal en la bienvenida (se sustituyen por fotos de demo; se mantienen solo como respaldo si falla una foto) · Ionicons.

## 9. Impacto sobre las reglas del proyecto (para tu aprobación)

| Cambio | Regla o documento afectado | Necesita |
|---|---|---|
| Mandarina como marca **y** como «¡Flechazo!» | DESIGN_SYSTEM §3 («coral reservado a Flechazo») | Tu aprobación + actualizar la guía |
| Ranking dentro de «Tú» (4 pestañas) | Decisión del 2026-12-24 (pestaña propia) | Tu aprobación |
| Rondas de 5 parejas | Motor y política de asignación (Fase 5–6) | ADR |
| Firma voluntaria de Cupidos | «Los candidatos no ven a los Cupidos» (Fase 6) | ADR de privacidad |
| Invitaciones y equipo | Identidad (sin vincular por correo), nuevo módulo | ADR + backend |
| Rompehielos en la conexión | Chat (texto plano, nunca se envía solo) | Compatible; sin cambios de regla |
| Revelación sin «Enviar mensaje» | Regla vigente | Se respeta |

## 10. Siguientes pasos propuestos

1. **Tú:** revisar el prototipo y elegir dirección (o pedir ajustes sobre B).
2. Con la dirección aprobada: fase «R2 — Migración visual» en la app real, por capas: tokens → componentes base (`Button`, `IconButton`, `Chip`, `TabBar`, iconos) → Cupido → Para ti → match/conexión → perfil → estados. Cada capa con `make check`, capturas a 320/390 y sin tocar reglas de negocio.
3. ADR para rondas, firma de Cupidos e invitaciones antes de implementarlas.
