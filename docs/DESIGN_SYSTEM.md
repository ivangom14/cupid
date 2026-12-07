# Sistema de diseño de cupii

> Guía breve para mantener una identidad coherente. Los valores viven en `apps/mobile/src/design/tokens.ts`; los componentes en `apps/mobile/src/components`. **Nunca** se escriben colores, tamaños de letra o espaciados literales en las pantallas.

## 1. Personalidad
Moderna, juvenil, *fashion*, elegante, social, cercana, divertida y profesional. Editorial más que corporativa: tipografía con carácter, lienzo cálido, color con intención. Evitamos los clichés del sector (rosa chicle, corazones). El protagonista es la **conexión entre dos personas**, no el atractivo individual.

## 2. Marca
- **Nombre:** `cupii`, siempre en minúsculas. Eslogan: «El amor es cosa de todos».
- **Logo provisional:** el wordmark *cupii*, en el que los puntos de las dos «i» son **dos personas unidas por el arco de la flecha de Cupido**. La variante `mark` (solo los dos puntos y la flecha) sirve como icono y como `ConnectorMark` entre los dos perfiles de una pareja.
- **Voz:** cercana, en segunda persona y con frases cortas. Se usa «¡Flechazo!» para la evaluación positiva. Nunca se presenta el apoyo comunitario como probabilidad ni se usa urgencia artificial.

## 3. Color (tokens `palette` y `colors`)
| Rol | Token | Uso |
|---|---|---|
| Marca | `primary` (violeta 600) | Acciones principales, pestaña activa y elementos de marca |
| Lienzo | `background` (crema) / `surface` (blanco) | Fondo cálido y tarjetas |
| Noche | `night` (violeta 900) | Fondos inmersivos (tarjeta de pareja, vista ampliada) |
| «¡Flechazo!» | `accent` (coral) | Evaluación positiva e indicador de swipe a la derecha |
| Chispas | `lime` | «Chispas en común» y logros |
| Dudas | `warning` (ámbar) | Acción «Tengo dudas» |
| No encajan | `inkMuted` (neutro) | Swipe a la izquierda: nunca en rojo, para no avergonzar |

Contraste: el texto principal supera 12:1 sobre el lienzo y el secundario 6:1. Las etiquetas sobre colores suaves usan sus tokens `on*`.

## 4. Tipografía (`typography`, `fonts`)
- **Bricolage Grotesque** (700/800) para titulares (`display`, `h1`, `h2`): da carácter editorial.
- **Plus Jakarta Sans** (400–800) para el texto y la interfaz (`title`, `body`, `bodyStrong`, `label`, `caption`, `overline`).
- Mínimos: 15 px para el cuerpo y 13 px para el texto secundario; nunca menos de 12. Si no cabe, se jerarquiza y se manda a la vista de detalle: no se reduce la letra.
- Todo el texto se escribe con `<AppText variant tone>`.

## 5. Forma, espacio y profundidad
- **Radios:** `xs 6`, `sm 10`, `md 16` (chips y controles), `lg 24` (tarjetas), `xl 32` (tarjeta de pareja y hojas), `pill`.
- **Espaciado:** escala de 4 en 4 (`xs 4` … `huge 40`). Margen lateral de pantalla `lg` (16).
- **Sombras:** `soft` (listas), `card` (tarjetas destacadas) y `floating` (botones de acción y barra inferior), todas teñidas de violeta.
- **Ancho:** el contenido se limita a `CONTENT_MAX_WIDTH` (480) y se centra en escritorio. Se diseña de 320 a 430 px.

## 6. Iconografía
Se usa Ionicons (`@expo/vector-icons`) mediante `<Icon name>`, con un subconjunto tipado y trazo redondeado. Se evitan los corazones genéricos como icono de acción. Iconos propios de marca (SVG): `Logo`, `ConnectorMark` y **`FlechazoMark`** (Fase 1C): un corazón de dos curvas desiguales, en trazo redondeado, atravesado por una flecha con plumas, con color y acento configurables. Es el símbolo del botón positivo, del contador de Cupido y de la celebración.

## 7. Componentes (contratos en `docs/phase-1b-contract.md` y `docs/phase-1c-contract.md`)
`ProfilePhoto` (foto con respaldo ilustrado; es el único punto de carga de imágenes), `PhotoGallery` (indicadores de posición, toque por zonas y botones accesibles), `FlechazoMark`, `AppText`, `Button` (primary, accent, secondary, soft, ghost), `IconButton` (fit, no_fit, neutral, primary; admite un icono SVG propio), `Chip`, `Card`, `Logo`, `ConnectorMark`, `Portrait`, `Screen`, `ScreenHeader`, `DemoBadge`, `SimulatedTag`, `StatTile`, `ToggleRow`, `EmptyState`, `ErrorState`, `LoadingState` y `ProfileDetailSheet`.

**Estados obligatorios** en cualquier control interactivo:
- reposo, pulsado (escala ≈ 0,96 y/o opacidad), deshabilitado (opacidad 0,4, sin respuesta) y foco visible en web (anillo violeta);
- seleccionado: relleno de marca, sin depender solo del color, con estado accesible `selected`.

**Patrones de pantalla:**
- `Screen` gestiona las zonas seguras y el ancho máximo. Su `footer` es una barra fija para las acciones principales (por ejemplo «Siguiente» en el tutorial o «Descartar / Me interesa» en Para ti), que quedan visibles a 320×568 sin hacer scroll.
- `ScreenHeader` lleva el título y el indicador «Demo». Todo texto usa `AppText`. Cupido usa una cabecera propia más compacta: el título y «Demo» en una fila, y el contador en la siguiente.
- **Hojas de perfil:** barra superior fija con «Cerrar» fuera del scroll; nunca hay un botón flotante sobre el texto.
- **Menos cajas:** las secciones se separan con títulos y líneas finas. `Card` se reserva para lo que debe destacar.
- En la baraja de Cupido, el par siguiente se dibuja **real e inerte** debajo de la tarjeta (sin botones, `aria-hidden` y oculto a lectores de pantalla). Así, al salir la tarjeta nunca queda un hueco vacío.

## 8. Movimiento y microinteracciones (`motion`)
- Duraciones `fast 150`, `base 250` y `slow 420`, con muelles suaves (`motion.spring`).
- **Swipe:** la tarjeta sigue al dedo con una rotación máxima de 10°. La decisión se toma al llegar al 28 % del ancho o al superar 900 px/s. Si no se alcanza el umbral, vuelve con un muelle; si se alcanza, sale de la pantalla en 260 ms y entra la siguiente pareja.
- **«¡Flechazo!»** (`motion.flechazo`, unos 900 ms): la flecha recorre un arco entre las dos fotos y estalla en un destello coral/lima/violeta con «¡Flechazo!». El subtítulo aclara que no es un match. No bloquea: la siguiente pareja ya está debajo.
- **Galerías:** las fotos cambian con un fundido de 180 ms (`motion.gallery`).
- **Para ti:** el swipe usa los mismos umbrales. Tras decidir aparece un aviso no intrusivo con «Deshacer» en la zona de acciones.
- **Reducir movimiento:** sin rotaciones ni trayectorias; transiciones por opacidad.
- **Háptica:** solo en nativo (`@/lib/haptics`) y siempre opcional.

## 9. Imágenes de perfil
- **Fotos protagonistas** en proporción 4:5 (`PHOTO_ASPECT`), con degradado inferior (`scrimTop` → `scrimBottom`) para leer «Nombre, edad» encima. Indicadores en barras arriba (`galleryDot`).
  - En Para ti, la altura se ajusta al espacio visible para que el nombre y el primer motivo se vean sin scroll.
- **Fotos de demostración** fotorrealistas generadas por IA (personas ficticias, estilo foto de móvil, escenas cotidianas): manifiesto y reglas en [DEMO_CATALOG](DEMO_CATALOG.md) y [ADR 0007](decisions/0007-perfiles-sinteticos-e-imagenes.md).
  - Hasta tenerlas, y siempre que una foto falle, se muestra el **retrato ilustrado** del mismo índice.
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
| Tinder, Badoo (*Encounters*) | Pila de tarjetas con swipe binario, botones que replican el gesto, deshacer | Swipe de la **pareja completa**; botones siempre visibles con la misma lógica; deshacer local |
| Hinge | Perfil compuesto de fotos y **preguntas con respuesta**; decisiones más pausadas | Preguntas y respuestas en la vista ampliada para valorar afinidad, no aspecto |
| Bumble | Insignias de estilo de vida con icono; identidad de color fuerte y amable | Chips con icono y «Chispas en común» compactas |
| Instagram y redes sociales | Cabecera de perfil social, carrusel con puntos de página, barra inferior compacta | Perfil tipo red social, carrusel de retratos y pestañas cortas |
| Rivet ([Digital Trends](https://www.digitaltrends.com/social-media/rivet-is-a-new-kind-of-dating-app-where-strangers-play-the-matchmaker/), [Axios](https://www.axios.com/local/charlotte/2026/06/11/charlotte-dating-app-rivet-social-matching-singles-events)) | Según la prensa, la comunidad y desconocidos valoran si dos personas encajan; el matchmaker gana «karma»; ambas personas deciden | **Concepto muy cercano al de cupii.** Diferenciación a cuidar en producto: calidad sobre cantidad en la reputación, sin recompensas canjeables por dinero en el diseño actual y transparencia del apoyo comunitario |
| Wove | No se encontró información verificable con ese nombre | Sin conclusiones |

Conclusiones aplicadas: una sola decisión visible a la vez, acciones al alcance del pulgar, detalle bajo demanda, onboarding corto y saltable, feedback inmediato y estados vacíos y de error con personalidad.

## 12. Gamificación futura (preparada, no implementada)
Huecos de diseño reservados (evolución y principios en ROADMAP, Fase 9):
- «Mi actividad como Cupido» en el perfil (hoy, actividad local).
- Contador de actividad en Cupido.
- Pantalla de fin de parejas.

Futuras fases añadirán niveles, insignias, rachas, Flechas y rankings sobre estos mismos componentes (`StatTile`, `Chip` con tono `lime`, `ConnectorMark`). No se mostrarán cifras inventadas como reales.
