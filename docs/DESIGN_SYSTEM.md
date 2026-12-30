# Sistema de diseño de cupii

> Guía breve para mantener una identidad coherente. Los valores viven en `apps/mobile/src/design/tokens.ts`; los componentes en `apps/mobile/src/components`. **Nunca** se escriben colores, tamaños de letra o espaciados literales en las pantallas.

## 1. Personalidad
Moderna, juvenil, *fashion*, elegante, social, cercana, divertida y profesional. Editorial más que corporativa: tipografía con carácter, lienzo cálido, color con intención. Evitamos los clichés del sector (rosa chicle, corazones). El protagonista es la **conexión entre dos personas**, no el atractivo individual.

## 2. Marca
- **Nombre:** `cupii`, siempre en minúsculas. Eslogan: «El amor es cosa de todos».
- **Logo provisional:** el wordmark *cupii*, en el que los puntos de las dos «i» son **dos personas unidas por el arco de la flecha de Cupido**. La variante `mark` (solo los dos puntos y la flecha) sirve como icono y como `ConnectorMark` entre los dos perfiles de una pareja.
- **Voz:** cercana, en segunda persona y con frases cortas. Se usa «¡Flechazo!» para la evaluación positiva. Nunca se presenta el apoyo comunitario como probabilidad ni se usa urgencia artificial.

## 3. Color (tokens `palette` y `colors`) · dirección «Verbena» (R2, desde 2026-12-27)
Elegida por el propietario tras el prototipo R1 ([phases/R1](phases/R1-redesign-proposal.md), [PROPUESTA](../prototypes/redesign/PROPUESTA.md)): **Verbena con fondo Lavanda**. Los nombres semánticos se conservan; cambian los valores.

| Rol | Token | Valor | Uso |
|---|---|---|---|
| Lienzo | `background` / `backgroundAlt` / `surface` | Lavanda `#F3F0FA` / `#E7E1F6` / blanco | Fondo, bloques secundarios y tarjetas |
| Marca y «¡Flechazo!» | `primary` = `accent` | Mandarina `#FF5A2C` | CTA, pestaña activa, botón y sello de «¡Flechazo!». **Texto encima siempre `onPrimary` (ciruela, 5,5:1)**; nunca blanco (3,1:1) |
| Marca como texto/icono | `primaryInk` | `#A8320C` (6:1 sobre lavanda) | Texto e iconos de marca sobre fondos claros (`tone="primary"`/`"accent"`) |
| Tinta | `ink` / `stroke` / `night` | Ciruela `#25113A` | Texto, bordes de pegatina, barra inferior y momentos noche |
| Texto sobre fuerte | `onStrong` | blanco | Sobre peligro, fotos o ciruela (antes se usaba `onPrimary`) |
| Comunidad | `lilac` / `onLilac` | `#D9CCFF` / `#3E218C` | Chips, intereses, burbuja de la frase de Cupido [S1] |
| Logro | `lime` / `onLime` | Limón `#E4F45B` / ciruela | Pegatinas puntuales, insignia de la barra, cinta de polaroid |
| No encajan | `surface` + borde `stroke` | blanco | Neutro y digno: nunca en rojo |

Contraste: `ink` 15:1 y `inkMuted` 6,9:1 sobre el lienzo; `inkSubtle` (3,6:1) solo para texto ≥ 13 px no esencial. Los foco de campos usan `stroke`. Los violetas, corales y cremas anteriores siguen en `palette` solo para los retratos ilustrados.

**Piezas tipo pegatina** (`strokes`, `shadows.sticker*`): borde de tinta de 2–2,5 px y sombra sólida desplazada sin desenfoque (`sticker` 0/4, `stickerPressed` 0/1, `stickerCorner` 4/5). Se usan en botones con relleno y secundarios, veredictos, polaroids, conector de la pareja y bloque lima de preguntas. Con moderación: el resto de superficies son planas o con `card`.

## 4. Tipografía (`typography`, `fonts`)
- **Bricolage Grotesque** (700/800) para titulares (`display`, `h1`, `h2`): da carácter editorial.
- **Plus Jakarta Sans** (400–800) para el texto y la interfaz (`title`, `body`, `bodyStrong`, `label`, `caption`, `overline`).
- Mínimos: 15 px para el cuerpo y 13 px para el texto secundario; nunca menos de 12. Si no cabe, se jerarquiza y se manda a la vista de detalle: no se reduce la letra.
- Todo el texto se escribe con `<AppText variant tone>`.

## 5. Forma, espacio y profundidad
- **Radios:** `xs 6`, `sm 10`, `md 16` (chips y controles), `lg 24` (tarjetas), `xl 28` (barra inferior, bloques de la ficha), `pill`.
- **Espaciado:** escala de 4 en 4 (`xs 4` … `huge 40`). Margen lateral de pantalla `lg` (16).
- **Sombras:** `soft` (listas), `card` (tarjetas destacadas), `floating` (barra inferior flotante) y las de pegatina (`sticker`, `stickerPressed`, `stickerCorner`), todas en ciruela.
- **Ancho:** el contenido se limita a `CONTENT_MAX_WIDTH` (480) y se centra en escritorio. Se diseña de 320 a 430 px.

## 6. Iconografía
Juego de iconos **propio** (R2 bloque 3): `<Icon name>` dibuja en SVG los glifos de `components/iconPaths.ts` (rejilla 24, trazo redondeado 1,9; los nombres sin `-outline` rellenan sus formas, p. ej. la pestaña activa). Los nombres se heredaron de Ionicons; añadir el glifo allí antes de usar un icono nuevo. Se evitan los corazones genéricos como icono de acción. Iconos propios de marca (SVG): `Logo`, `ConnectorMark` y **`FlechazoMark`** (Fase 1C): un corazón de dos curvas desiguales, en trazo redondeado, atravesado por una flecha con plumas, con color y acento configurables. Es el símbolo del botón positivo, del contador de Cupido y de la celebración.

## 7. Componentes (contratos en `docs/phases/contracts/01B-contract.md` y `docs/phases/contracts/01C-contract.md`)
`ProfilePhoto` (foto con respaldo ilustrado; es el único punto de carga de imágenes), `PhotoGallery` (indicadores de posición, toque por zonas y botones accesibles), `FlechazoMark` (símbolo de marca, ver §8 bis), `AppText`, `Button` (primary, accent, secondary, soft, ghost, **danger** [3]: solo acciones irreversibles, fondo `dangerStrong` con contraste AA), `IconButton` (fit, no_fit, neutral, primary; tallas normal y `xs` de 32 px con `hitSlop` hasta 44 px; admite un icono SVG propio), `Chip`, `Card`, `Logo`, `ConnectorMark`, `Portrait`, `Screen`, `ScreenHeader`, `DemoBadge`, `SimulatedTag`, `StatTile`, `ToggleRow`, `EmptyState`, `ErrorState`, `LoadingState` y `ProfileDetailSheet`.

**Formularios (Fase 2, `components/form`):** `TextField` (contador y error), `DateOfBirthField` (tres `SelectField`: Día, Mes con nombre y Año; muestra «N años (edad declarada)», nunca «verificada»; nunca corrige en silencio una fecha imposible), `SelectField` (`<select>` nativo de 16 px en web, lista modal en nativo), `OptionRows` (filas con casilla; admite opción exclusiva como «Cualquier género»), `Slider` y `RangeSlider` (rol `adjustable`, flechas de teclado y botones −/+; edad 18–99 y distancia 5–300 km), `ChoiceChips` (única o múltiple, máximo y grupos exclusivos), `NumberStepper`, `StepProgress`, `FormSection`, `FieldErrorText`. Los errores llegan como códigos del dominio y se traducen en `features/profile-editor/messages.ts`. `PhotoManager` (`features/profile-photos`) gestiona fotos con la tarjeta «+ Añadir» (selector nativo directo en web) y un menú «⋯» (ver, encuadre, principal, mover, sustituir, eliminar con confirmación); sin paneles permanentes ni arrastrar. `PhotoCropEditor` es el editor de encuadre: marco 4:5 igual que `ProfilePhoto`, exterior oscurecido, arrastre y pellizco, ampliar/reducir, Restablecer, Cancelar y Guardar; guarda metadatos `crop` sobre el original ([ADR 0012](decisions/0012-recorte-como-metadatos-y-parche-de-react-native-web.md)). Los datos privados llevan la marca «Privado» con escudo.

**Estados obligatorios** en cualquier control interactivo:
- reposo, pulsado (escala ≈ 0,96 y/o opacidad), deshabilitado (opacidad 0,4, sin respuesta) y foco visible en web (anillo violeta **solo con teclado**: `useFocusVisible` / `pressFeedback(state, scale, focusVisible)`; nunca al tocar ni al hacer clic; un botón desactivado no fuerza `opacity: 1`);
- seleccionado: relleno de marca, sin depender solo del color, con estado accesible mediante props `aria-*` (`aria-checked`, `aria-selected`, `aria-disabled`, `aria-expanded`), porque `react-native-web` ignora `accessibilityState`.
- Web: campos a 16 px como mínimo (Safari no amplía al enfocar) y chips de 40 px con `hitSlop`.

**Patrones de pantalla:**
- `Screen` gestiona las zonas seguras y el ancho máximo. Su `footer` es una barra fija para las acciones principales (por ejemplo «Siguiente» en el tutorial o «Descartar / Me interesa» en Para ti), que quedan visibles a 320×568 sin hacer scroll.
- `ScreenHeader` lleva el título y el indicador «Demo». Todo texto usa `AppText`. Cupido usa una cabecera propia más compacta: el título y «Demo» en una fila, y el contador en la siguiente.
- **Hojas de perfil:** barra superior fija con «Cerrar» fuera del scroll; nunca hay un botón flotante sobre el texto.
- **Menos cajas:** las secciones se separan con títulos y líneas finas. `Card` se reserva para lo que debe destacar.
- En la baraja de Cupido, el par siguiente se dibuja **real e inerte** debajo de la tarjeta (sin botones, `aria-hidden` y oculto a lectores de pantalla). Así, al salir la tarjeta nunca queda un hueco vacío.

### 7.1 Acceso y cuenta (Fase 3)

- **Pantalla de acceso:** logo, eslogan, aviso 18+ y enlace a documentos arriba; demo (si existe) como opción secundaria etiquetada «Demo»; «Continuar con Apple/Google» solo si están configurados (nunca botones que no funcionan); «Continuar con correo» como acción principal y «Ya tengo cuenta» en el pie. Nada de formularios largos en la primera pantalla.
- **Formularios de acceso:** un objetivo por pantalla (registro, código, requisitos), acción principal en el pie visible a 320×568, `PasswordField` con «Mostrar/Ocultar» y autocompletado de gestores (`password` / `new-password` / `one-time-code`), campos ≥ 16 px.
- **Errores:** siempre en español, sin detalles técnicos ni pistas de si un correo existe; los de formulario en el pie, encima de la acción.
- **Consentimientos:** una casilla por documento obligatorio; los opcionales aparte, desmarcados y revocables desde «Privacidad»; versión visible y marca «borrador» mientras los textos sean provisionales.
- **Acciones destructivas** (eliminar cuenta): explicación honesta de qué se borra y qué se conserva, confirmación con contraseña y `Button variant="danger"`.

### 7.2 Recomendaciones y conexiones (Fase 7)

- **«Para ti»:** una persona por tarjeta con `PhotoGallery`; el origen comunitario se muestra como contexto («Los Cupidos creen que podríais encajar», con `FlechazoMark`); solo nombre, edad y municipio, sin distancia, **sin cifras ni porcentajes**. Acciones «Descartar» y «Me interesa» en el `Screen footer` (visibles a 320×568). «Me interesa» nunca se presenta como un match. Deshacer breve tras decidir y «Recuperar» en Revisadas, según la política del servidor.
- **`MatchMoment` («¡Habéis conectado!»):** solo aparece si el servidor creó el match, una vez por persona. Entrada breve con `motion.slow` (las dos fotos se acercan y aparece el símbolo); con «reducir movimiento», sin desplazamientos. Sin confeti, sin rosa ni corazones, sin botón «Enviar mensaje» en la celebración (desde la Fase 9 está en el detalle de la conexión). Acciones: «Ver conexión» y «Seguir descubriendo».
- **Mis conexiones:** lista con foto, nombre y fecha; detalle con perfil público y «Finalizar conexión» (`Button variant="danger"` con confirmación honesta). Una conexión no disponible se muestra neutra, sin explicar por qué.
- **«Mi impacto»** (Perfil del Cupido): solo agregados (conexiones en las que participó); nunca nombres, parejas concretas ni porcentajes.

### 7.4 Mensajes (Fase 9)

- **Pestaña «Mensajes»** (entre «Para ti» y Perfil, solo para quien busca pareja) con insignia de no leídos («9+» como máximo). En la demo, estado vacío con `DemoBadge`: no hay conversaciones simuladas.
- **Lista:** foto (`ProfilePhoto`), nombre y edad, vista previa de una línea («Tú: …» si es tuyo), hora o fecha relativa y punto/contador de no leídos en violeta. Sin apellidos ni distancia.
- **Conversación:** cabecera con foto y nombre (abre el perfil de la conexión) y «⋯» con Denunciar/Bloquear (`SafetyMenu`). Burbujas propias a la derecha en violeta con texto claro; recibidas a la izquierda sobre superficie clara. Separadores «Hoy», «Ayer» o fecha; hora en cada mensaje; estado solo en el último propio («Enviando…», «Enviado», «Leído», «No se ha enviado · Reintentar»). Texto siempre plano: ni enlaces automáticos ni formato.
- **Compositor** en el pie con área segura: campo multilínea (≥ 16 px en web), contador cerca del límite y botón Enviar accesible; el teclado nunca lo tapa. Sin animaciones decorativas; «Mensajes nuevos ↓» si estás leyendo más arriba.

### 7.3 Seguridad (Fase 8)

- **Menú «⋯» (`SafetyMenu`):** va en la cabecera, nunca en la tarjeta, para que no compita con las acciones principales. En Cupido se elige primero a la persona, con su nombre (A o B). Las opciones son siempre «Bloquear» y «Denunciar»; en la conexión se añade «Finalizar conexión». Mientras está abierto, los atajos de teclado de Cupido se pausan.
- **Hoja (`SafetySheet`):**
  - acciones en el pie (visibles a 320×568) y «Cancelar» en cualquier paso;
  - con la etiqueta «Demo» en la demostración;
  - el contenido se retira de la pantalla **al cerrar** la hoja, no al confirmar.
- **Bloquear:** la confirmación explica los efectos en lenguaje claro. Nunca dice «te han bloqueado», ni en ese flujo ni en lo que ve la otra persona. Los contenidos no disponibles se muestran neutros.
- **Denunciar:** motivo → detalle opcional (contador hasta 1000) → revisión → enviar → «Hemos recibido tu denuncia». Después se ofrece bloquear, sin obligar. No se promete ningún resultado ni se informa de las medidas sobre otras personas.
- **Centro de seguridad (`SafetyPage`):** tono sereno e informativo; textos provisionales marcados como borrador. El 112 aparece como texto, sin botón de emergencia ni GPS.
- **Cuenta suspendida (`SuspendedScreen`):** explica la medida y su duración y ofrece la apelación. Mantiene el acceso al centro, a la cuenta y a cerrar sesión. Sin rojo alarmante ni lenguaje acusatorio.
- **Panel de moderación (`apps/admin`):** herramienta interna y sobria con la paleta de la app (crema y violeta, alto contraste) y densidad de información mayor; sin rosas ni corazones. Las fotos denunciadas no se cargan hasta pulsar «Ver». Las medidas graves piden confirmación explícita.

### 7.5 Verbena (R2)
- **Botones** (`Button`): `primary`/`accent` mandarina con texto ciruela, `secondary` blanco con texto ciruela; los tres con borde y sombra de pegatina que se aplasta al pulsar. `soft` (mandarina suave) y `ghost` sin borde; `danger` con texto blanco.
- **Barra inferior** (`TabBar`): dock ciruela flotante (radio `xl`, sombra `floating`) sobre el lienzo; la pestaña activa es una píldora mandarina con icono ciruela; inactivas en `onNight`. Insignia de no leídos en limón con borde ciruela.
- **Veredictos** (`ActionBar`): dos botones anchos con icono y texto (`No encajan` blanco, `¡Flechazo!` mandarina y 1,25× más ancho), borde y sombra de tinta. Binario y sin deshacer.
- **Tarjeta de pareja** (`PairCard`): dos copias tipo polaroid sueltas y giradas (−3° / +2,6°), marco blanco con borde de tinta, cinta lila/limón, nombre, ciudad y «Ver perfil» en el pie; conector en círculo limón. Debajo, desde S1, la **frase de Cupido**: burbuja lila con borde de tinta, texto en `body` y pie en `caption` «Una ocurrencia para animar la cita · decides tú» (nunca parece una puntuación); esqueleto que conserva el alto mientras carga; modo compacto en pantallas bajas (fotos algo más bajas, sin comillas).
- **Selector de intereses** (`InterestPicker`, S1): los 10 intereses a la vista en rejilla de 2 columnas, icono propio, marca de selección en la esquina, contador «N/5» en el título; con 5 elegidos los demás quedan `aria-disabled` y aparece «Ya tienes 5. Quita alguno para elegir otro.»; con menos de 3, sugerencia que no bloquea. Sin categorías ni desplegables.
- **Ficha de persona** (`ProfileDetailSheet`): galería con borde de tinta, nombre en `display` y datos en píldoras (ciudad, profesión), frase de presentación en bloque noche con comilla mandarina, fotos 2 y 3 en polaroid (decorativas, ocultas a lectores), intereses en chips de contorno (las preguntas desaparecen en S1). En Cupido (`pair` + `onSelectProfile`): pestañas para comparar a las dos personas, acceso «Ver a …» y el veredicto en el pie («Valoras a la pareja, no a la persona»); votar cierra la ficha y registra un único voto definitivo. Sin distancias, apellidos ni porcentajes.

## 8. Movimiento y microinteracciones (`motion`)
- Duraciones `fast 150`, `base 250` y `slow 420`, con muelles suaves (`motion.spring`).
- **Swipe:** la tarjeta sigue al dedo con una rotación máxima de 10°. La decisión se toma al llegar al 28 % del ancho o al superar 900 px/s. Si no se alcanza el umbral, vuelve con un muelle; si se alcanza, sale de la pantalla en 260 ms y entra la siguiente pareja.
- **«¡Flechazo!»** (≈ 700 ms, sin texto de celebración): el corazón se expande (0–170 ms), una flecha cruza y une las dos fotos (120–380), destello (340–520) y la tarjeta sale (460–700). El voto se registra al instante y la siguiente pareja ya responde; la animación es una instantánea inerte. Con movimiento reducido, solo un fundido del corazón.
- **Galerías:** las fotos cambian con un fundido de 180 ms (`motion.gallery`).
- **Para ti:** el swipe usa los mismos umbrales. Tras decidir aparece un aviso no intrusivo con «Deshacer» en la zona de acciones.
- **Reducir movimiento:** sin rotaciones ni trayectorias; transiciones por opacidad.
- **Háptica:** solo en nativo (`@/lib/haptics`) y siempre opcional.

## 8 bis. Símbolo de «¡Flechazo!» (`FlechazoMark`)
- **Forma:** corazón **sólido** atravesado en diagonal por una flecha de Cupido con **una sola punta** triangular y **plumas en hoja** en la cola, más un destello de cuatro puntas en el hueco superior. Todo relleno y redondeado (viewBox 48); bajo 22 px se simplifica a un par de plumas.
- **Por qué:** el símbolo anterior (corazón de contorno + flecha de trazo con esquinas en L) se leía como un icono de redimensionar. Lo resuelven el relleno, la punta triangular distinta de las plumas y que la flecha pase *detrás* del corazón.
- **Tonos** (`tone`): `onAccent` (corazón blanco, flecha ciruela y destello limón sobre la mandarina del botón), `onLight` (corazón mandarina, flecha ciruela y destello lila) y `onNight`.
- **Uso:** botón y sello de Cupido, contador, animación, tutorial, resumen y «Flechazos enviados». `FLECHAZO_PATHS` permite animar las piezas sin duplicar geometría. No sustituye al logotipo.

## 9. Imágenes de perfil
- **Fotos protagonistas** con degradado inferior (`scrimTop` → `scrimBottom`) para leer «Nombre, edad» encima. Indicadores en barras arriba (`galleryDot`), uno por foto real (2 o 3; nunca se repiten fotos para rellenar).
  - **Cupido:** la tarjeta mide la altura real de su contenedor (no la de la ventana, por la barra de Safari). Las fotos se llevan el espacio sobrante (≈ 67–85 % de la tarjeta según la pantalla, proporción alto/ancho entre 1,1 y 3) y, si no cabe, se permite scroll.
  - **Para ti:** la altura se ajusta al espacio visible para que el nombre y el primer motivo se vean sin scroll.
- **Encuadre sin deformar** (`components/photoCrop.ts`): escala uniforme tipo *cover* y desplazamiento para dejar la cara (`focus` del manifiesto) a ~38 % de altura, sin huecos. Las miniaturas (`crop="head"`) amplían hasta que la cara ocupa ~55 % del ancho. Sin dimensiones (futuras fotos remotas), recorte centrado.
- **Carga:** solo se monta la foto visible y se precarga la siguiente; sin red para la demo.
- **Fotos de demostración:** 26 fotos sintéticas (IA, externas) de 10 identidades ficticias. Manifiesto y reglas en [DEMO_CATALOG](DEMO_CATALOG.md) y [ADR 0007](decisions/0007-perfiles-sinteticos-e-imagenes.md).
  - Sin foto, o si una foto falla, se muestra el **retrato ilustrado** del mismo índice.
  - Las ilustraciones se mantienen como elemento de marca en la bienvenida, el tutorial y el avatar de la persona usuaria.
- Nunca se usarán fotos de personas reales ni de bancos de imágenes con personas identificables.

## 10. Transparencia de los datos de demostración
- Indicador **«Demo»** discreto y permanente en la cabecera.
- `SimulatedTag` solo donde hay que distinguir métricas o perfiles sintéticos (por ejemplo, «Ejemplo» frente a «Tu actividad»).
- Las protecciones técnicas de la Fase 1 siguen intactas: no hay datos simulados en producción.

## 11. Referencias de mercado (Fase 1B, resumen)
Se analizaron patrones de interacción, no interfaces que copiar.

| Producto | Patrón útil | Cómo lo aplicamos |
|---|---|---|
| Tinder, Badoo (*Encounters*) | Pila de tarjetas con swipe binario, botones que replican el gesto, deshacer | Swipe de la **pareja completa**; dos botones siempre visibles con la misma lógica; deshacer solo en «Para ti» |
| Hinge | Perfil compuesto de fotos y **preguntas con respuesta**; decisiones más pausadas | Preguntas y respuestas en la vista ampliada para valorar afinidad, no aspecto |
| Bumble | Insignias de estilo de vida con icono; identidad de color fuerte y amable | Chips con icono y «Chispas en común» compactas |
| Instagram y redes sociales | Cabecera de perfil social, carrusel con puntos de página, barra inferior compacta | Perfil tipo red social, carrusel de retratos y pestañas cortas |
| Rivet ([Digital Trends](https://www.digitaltrends.com/social-media/rivet-is-a-new-kind-of-dating-app-where-strangers-play-the-matchmaker/), [Axios](https://www.axios.com/local/charlotte/2026/06/11/charlotte-dating-app-rivet-social-matching-singles-events)) | Según la prensa, la comunidad y desconocidos valoran si dos personas encajan; el matchmaker gana «karma»; ambas personas deciden | **Concepto muy cercano al de cupii.** Diferenciación a cuidar en producto: calidad sobre cantidad en la reputación, sin recompensas canjeables por dinero en el diseño actual y transparencia del apoyo comunitario |
| Wove | No se encontró información verificable con ese nombre | Sin conclusiones |

Conclusiones aplicadas: una sola decisión visible a la vez, acciones al alcance del pulgar, detalle bajo demanda, onboarding corto y saltable, feedback inmediato y estados vacíos y de error con personalidad.

## 12. Reputación, niveles, insignias y ranking (Fase 10)
La gamificación transmite confianza y reconocimiento, no competición; tiene pestaña propia, pero sin presión por volumen. Componentes en `features/reputation/parts.tsx` sobre los tokens existentes (sin colores ni tamaños literales):

- **Pestaña «Logros»** (R3, [ADR 0031](decisions/0031-pestana-logros-y-catalogo-rewards-2.md); antes «Ranking»): barra inferior, solo cuentas con Cupido, entre «Mensajes» y «Perfil», icono `trophy`/`trophy-outline` (único trofeo permitido). Raíz `/reputation` sin «Atrás»; cabecera con «⋯» (Ajustes de Logros: interruptores de clasificación y «Descubrir», historial de recompensas) y campana. Cuatro bloques y nada más: **nivel y meta** (tarjeta `night` con `LevelMedallion`, «Nivel N de 6», nombre, conexiones nacidas, «Para ser … te falta:» solo con lo pendiente, «N requisitos ya cumplidos» y la franja lima «Al subir consigues …»), un consejo en una línea, **Tu camino** (`LinkCard` + `PathTrack`), **Insignias** (`LinkCard` + vitrina de 3 + la siguiente) y **Clasificación** (secundaria). «¿Cómo se gana reputación?» abre una hoja. Sin pie fijo: los bloques son enlaces. A 320 px el medallón pasa a 88 px y el nombre a `h2` para que la meta quede a la vista.
- **`ReputationCard`** (Perfil → «Mi actividad como Cupido», debajo de «Mi impacto»): «Nivel N de 6», nombre del nivel, mensaje de progreso, próximo objetivo, `ProgressBar` (violeta sobre lavanda, pasos del 5 %), hasta tres `BadgeTag` (chip lima con icono) y enlaces. Oculta en la demo y para cuentas sin Cupido.
- **Calidad** (`tier`): chip lavanda «Calidad: Buena/Alta/Muy alta/Excelente/En construcción», solo en la tarjeta pública (R3: «Sello» queda para la recompensa «Sello de confianza»). Nunca una cifra, porcentaje ni estrellas.
- **`RequirementRow`**: icono de reloj de arena (pendiente) o check (cumplido), etiqueta y «3 de 5»; los requisitos ocultos muestran solo «Cumplido/Pendiente».
- **`Monogram`**: círculo lavanda con la inicial en violeta; con `level`, el borde lleva el color del nivel (`levelColors`). Sustituye a las fotos en el ranking y en el perfil público (nunca fotos de Cupidos).
- **`LevelMedallion`** (R3): moneda con la cifra del nivel en su color (`levelColors[1–6]`: lila, limón suave, mandarina, violeta, horchata y ciruela con limón) y anillo SVG con un segmento por requisito del siguiente nivel (`ring.stroke`, `ring.gap`; pista `ring.track` sobre noche): cumplido = color del nivel, parcial solo si el requisito tiene cifras, pendiente = pista. Es una `progressbar` («N de M requisitos cumplidos para …»), sin porcentajes visibles. Apagado (`muted`) con la cuenta en pausa.
- **`BadgeMedal` / `BadgeTile`** (R3): conseguida = pegatina lima con borde de tinta y `stickerCorner`; la siguiente = borde mandarina discontinuo; bloqueada = gris discontinuo con candado. La cuadrícula de `/reputation/badges` va en 3 columnas por categoría y abre el detalle en `Sheet`.
- **`PathTrack`** (R3): los 6 niveles en línea, conseguidos en su color, el actual algo mayor con «Tú», los demás discontinuos.
- **`Sheet`** (componente común, R3): hoja inferior con título, cierre, contenido con scroll y pie fijo; `SafetySheet` la reutiliza.
- **Clasificación** (`/reputation/ranking`, R3): pestañas «General | Descubrir» (segmentado `night`, `role=tab`). «General»: filas compactas (número, `Monogram` con el color del nivel, nombre de pila, nivel, «Nuevo» o «Sube N» —las bajadas no se destacan— y hasta 2 insignias como iconos lima); la fila propia en mandarina suave; sin podio ni calidad; posición propia fija en el `Screen footer` («Tu posición: 1.º de 5 (compartida)»); «Actualizar» además del gesto.
- **`HistoryChart`**: retirada en R3 (la evolución se resume en las fechas de «Tu camino»).
- **`RecommendationFeedback`** (detalle de la conexión): dos botones secundarios «Sí, tenía sentido» / «No mucho» con `aria-pressed` y nota de privacidad.
- Coral sigue reservado a «¡Flechazo!»; sin rosas ni corazones. Microanimaciones (R3, `react-native-reanimated`, ninguna con «reducir movimiento»): el segmento del anillo recién cumplido se enciende (`motion.slow`), el medallón hace un «pop» de 1,08 al subir de nivel y la insignia nueva entra como pegatina (escala y giro breves). Sin confeti ni sonidos.

Huecos aún reservados para fases futuras: rachas y Flechas (aplazadas, ADR 0026 §7).

## 13. Recompensas y «Descubrir Cupidos» (Fase 11)
Reconocimiento sobrio, no un videojuego: sin monedas, cofres, confeti, contadores animados ni oro/plata/bronce. Componentes en `features/rewards/` sobre los tokens existentes.

- **«Tu camino»** (`/rewards`, R3; antes «Centro de recompensas»): resumen («N beneficios activos», «Próxima: … Te falta: …»), avisos `alert` de pausa o de espera tras una revisión, los 6 niveles en vertical (nodo en el color del nivel, «Tu nivel / Conseguido / Siguiente / Por llegar», «Desde el …», requisitos del siguiente y las `RewardCard` que da cada nivel, una sola vez) y aparte «También con insignias»; pie fijo «Historial de recompensas». `RewardCard`: icono en círculo lavanda, nombre, «Categoría · Estado» y la fecha relevante.
- **Detalle**: qué obtienes (`benefitText`), condiciones con cumplido/pendiente (nivel o insignia en palabras, nunca cifras de puntuación), tipo (permanente, mientras mantengas el nivel, temporal), «No se acumula», fechas y motivo general de una retirada.
- **Celebración única** (`RewardCelebration`, R3): un `Modal` con fondo `overlay` que agrupa en una tarjeta la subida de nivel («¡Ya eres …!»), las insignias nuevas y las recompensas sin ver («N novedades desde tu última visita»), con «Seguir» y, si hay recompensas, «Ver recompensa / Ver tu camino»; un solo `PUT /seen` para todas. Solo en «Logros» o en «Tu camino», con la pantalla enfocada (nunca sobre una votación, una decisión o el chat); fundido solo sin *reduce motion*.
- **Marcas públicas** (tarjeta pública y «Descubrir»): `public_frame` («Marco de nivel») = anillo alrededor del `Monogram`; `public_seal` = chip lima «De confianza»; `public_ribbon` = chip lima «Calidad sostenida». Nunca fotos de Cupidos.
- **«Descubrir»** (R3: pestaña de la clasificación, `/reputation/ranking?tab=discover`): secciones «En temporada» y «Promesas» con tarjetas (monograma con el color del nivel, nombre de pila, nivel, marcas e insignias destacadas; sin calidad) y un estado vacío propio.
- **Interruptor «Aparecer en Descubrir Cupidos»** (`ToggleRow` en «⋯ Ajustes de Logros», R3) con lo que se muestra y lo que nunca, y el estado («Ahora apareces en «En temporada», en Descubrir», o qué falta).

## 14. Notificaciones (Fase 12)
Informar sin saturar: nada de sonidos propios, contadores animados, rojos de alarma ni «urgencias» artificiales. Componentes en `features/notifications/` sobre los tokens existentes (nuevos solo `iconSizes` y `countBadge`).

- **Campana** (`NotificationBell`): icono `notifications-outline` a la derecha de la cabecera de las pestañas (`ScreenHeader` y las raíces de Cupido y Logros), objetivo táctil `MIN_TOUCH`; insignia coral (`accentPressed`) con la cifra o «99+»; etiqueta accesible «Notificaciones, N sin leer». Solo en cuentas: la demo no la muestra.
- **Centro** (`/notifications`): filas (`NotificationRow`) en tarjeta blanca con icono de categoría en círculo lavanda, título en negrita, cuerpo, hora relativa y un punto violeta si no está leída; «Ya no está disponible» en lugar del destino cuando la otra parte ya no es accesible (sin decir por qué). Estados: cargando, vacío («Aquí verás tus avisos…»), error con «Reintentar», sin conexión con lo ya cargado. Pie fijo con «Marcar todas como leídas» (secundario) y «Preferencias»; visible a 320×568.
- **Preferencias** (`/notifications/settings`): «En este dispositivo» (estado del permiso y del soporte: navegador, versión sin push, servidor sin push, activadas, desactivadas con «Abrir Ajustes»), contenido del push con tres opciones (`RadioRow`: genérico recomendado, detallado, sin push), un `ToggleRow` por categoría (in-app y push donde procede; «Seguridad y cuenta» sin poder apagar el centro), horario de silencio y pausa.
- **Permiso contextual** (`PushPrompt`): una tarjeta, una sola vez y solo con algo que avisar (pestaña «Mensajes» con al menos una conversación): «¿Te avisamos cuando te escriban?» + «Activar notificaciones» / «Ahora no». Nunca al abrir la app ni durante una votación o una decisión.
- **Push**: título `cupii`, cuerpo genérico por defecto; en primer plano los mensajes no muestran banner (ya está la insignia). Canales de Android = categorías (`account` con importancia alta).
