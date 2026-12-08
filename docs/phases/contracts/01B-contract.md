# Fase 1B — Contrato de integración (orquestador → subagentes)

> Contrato de componentes y de la API de dominio/sesión de la Fase 1B (implementado e integrado). Sigue siendo la referencia de props de los componentes compartidos; el resumen está en DESIGN_SYSTEM.md y ARCHITECTURE.md.
> Ya definidos por el orquestador (no cambiar sin avisar): `src/domain/types.ts`, `src/design/tokens.ts`.
> Dependencias ya instaladas (SDK 58, `expo-doctor` 20/20): react-native-gesture-handler ~3.3, react-native-reanimated 4.7 + react-native-worklets 0.13, react-native-svg 15.16, expo-haptics, @expo-google-fonts/bricolage-grotesque, @expo-google-fonts/plus-jakarta-sans. **No añadir más dependencias** sin justificarlo en el informe.

## Reglas comunes
- Sin valores literales de color/tipografía/espaciado en pantallas: usar `@/design` y `@/components` (`AppText` para todo texto).
- Textos en español. Accesibilidad: `accessibilityRole/Label/State`, objetivos táctiles ≥ 44 px, sin texto < 12 px.
- Datos simulados: un indicador discreto y permanente «Demo» (cabecera) + etiqueta `SimulatedTag` solo en métricas/perfiles sintéticos donde haga falta distinguir. Las guardas de producción de la Fase 1 (`env.ts`, `createRepositories.ts`, regla ESLint) NO se tocan.
- Nunca presentar el apoyo comunitario como probabilidad. Aceptar ≠ match. Sin chat. Sin urgencia artificial ni estadísticas inventadas presentadas como reales.
- Ancho de 320 a 430 px sin scroll horizontal ni recortes; en escritorio el contenido se centra con `CONTENT_MAX_WIDTH`.
- Respetar «reducir movimiento» (`useReducedMotion` de reanimated) y háptica solo en nativo (`@/lib/haptics`).

## Componentes compartidos (`src/components`, dueño: Subagente 1 — Diseño)
| Componente | Props principales |
|---|---|
| `AppText` | `variant: TypographyVariant`, `tone?: 'default'\|'muted'\|'subtle'\|'primary'\|'accent'\|'onPrimary'\|'onNight'\|'onAccentSoft'`, resto de `TextProps` |
| `Button` | `label, onPress, variant?: 'primary'\|'accent'\|'secondary'\|'soft'\|'ghost', size?: 'md'\|'lg', icon?: IconName, disabled?, loading?, testID?, accessibilityHint?` |
| `IconButton` | `icon: IconName, label (a11y, obligatorio), onPress, tone?: 'fit'\|'no_fit'\|'unsure'\|'skip'\|'neutral'\|'primary', size?: 'sm'\|'md'\|'lg', disabled?, testID?` |
| `Icon` | `name: IconName` (subconjunto tipado de Ionicons), `size?, color?` |
| `Chip` | `label, icon?, selected?, onPress?, tone?: 'neutral'\|'primary'\|'accent'\|'lime'\|'outline', size?: 'sm'\|'md', testID?` |
| `Card` | `children, style?, padded?, testID?` |
| `Logo` | `variant?: 'wordmark'\|'mark', size?: number, tone?: 'brand'\|'light'` — las dos «i» son dos personas unidas por una flecha |
| `ConnectorMark` | `size?, tone?` — emblema (dos puntos + flecha) para unir dos perfiles |
| `Portrait` | `spec: PortraitSpec, name: string (a11y), style?, radius?, testID?` — ilustración SVG original que rellena su contenedor |
| `Screen` | `children, scroll?: boolean (def. true), header?: ReactNode, padded?, contentStyle?, testID?` — safe areas, ancho máximo, padding inferior correcto sobre la tab bar |
| `ScreenHeader` | `title?: string, right?: ReactNode, showLogo?: boolean` — incluye `DemoBadge` discreto |
| `DemoBadge`, `SimulatedTag` | indicador «Demo» / etiqueta «Ejemplo» o «Simulado» |
| `StatTile` | `value, label, icon?: IconName, tag?: 'local'\|'example'` |
| `ToggleRow` | `title, description?, value, onValueChange, icon?, disabled?, testID?` (switch accesible) |
| `EmptyState`, `ErrorState`, `LoadingState` | conservar props de Fase 1 (`title, message, actionLabel, onAction` / `onRetry` / `label`) |
| `ProfileDetailSheet` | `profile: PublicProfile \| null, visible, onClose, footer?: ReactNode, context?: string` — vista ampliada a pantalla completa: carrusel de retratos, nombre/edad/ciudad, tagline, bio, «Qué busca», intención, plan ideal, preguntas y respuestas, intereses, estilo de vida. Cierre por botón, gesto atrás (Android) y Escape (web) |

`src/lib/haptics.ts`: `haptic(kind: 'selection'|'light'|'success'|'warning')` → no-op en web y en tests.
`src/lib/motion.ts`: re-exporta `useReducedMotion` y utilidades de animación compartidas.

## Dominio y sesión (dueño: Subagente D — Datos)
- `src/domain/affinity.ts`: `sparksForPair(pair): AffinitySpark[]` (máx. 4, priorizadas, derivadas de los datos reales del par: intereses comunes, estilo de vida común, metas comunes, misma intención, cercanía) y `applicableReasons(pair): AffinityReason[]` (solo los motivos que los datos sustentan + `values` y `humor`, siempre disponibles por ser subjetivos).
- `src/domain/labels.ts`: `intentLabel(intent)`, `REASON_LABELS`, `VERDICT_LABELS`.
- `src/domain/roles.ts`: añadir `toggleRole(roles, role, enabled): Role[] | null` (null si dejaría 0 roles).
- `CupidRepository` añade `retractEvaluation(pairId: string): Promise<void>`; `submitEvaluation` es idempotente por `pairId` (sustituye, no duplica).
- `Repositories` añade `demo?: { reset(): Promise<void> }` (solo mock).
- Mock: decisiones de recomendaciones persistidas en AsyncStorage (`cupii.demo.recommendations.v1`) para que sobrevivan a la recarga.
- Sesión (`src/session/SessionProvider.tsx`), persistida (`cupii.activity.v1`, `cupii.onboarding.v1`):
  - `activity: { evaluated, fit, unsure, noFit, skipped }` derivada de un registro por `pairId` (no puede duplicarse).
  - `recordVerdict(pairId, verdict)`, `retractVerdict(pairId)`, `recordSkip()`, `retractSkip()`.
  - `onboardingSeen: boolean`, `markOnboardingSeen()`.
  - `setRoles(roles)` (roles independientes; ≥ 1), conserva `setMode`, `roles`, `mode`, `ready`.
  - `evaluationsThisSession` = `activity.evaluated` (compatibilidad).
  - `resetDemo()` borra roles, actividad, onboarding y llama a `repositories.demo?.reset()`.

## Cupido (dueño: Subagente 2)
`src/features/cupid/**`. Reductor puro `deckReducer` + hook `useEvaluationDeck()` con `decide(action: 'fit'|'no_fit'|'unsure'|'skip')`, `undo()`, bloqueo anti-duplicados; botones y gestos llaman a la MISMA función.

## Para ti y Perfil (dueño: Subagente 3)
`src/features/recommendations/**`, `src/features/profile/**`.

## Navegación y bienvenida (dueño: Subagente 1)
`src/app/**` (layouts, `+html.tsx` web, rutas), `src/features/onboarding/**`, pestañas «Cupido», «Para ti», «Perfil» según roles.

## Oleadas
1. Subagente 1 (diseño/navegación/onboarding) ∥ Subagente D (dominio, fixtures, mock, sesión).
2. Subagente 2 (Cupido) ∥ Subagente 3 (Para ti, Perfil, pruebas, accesibilidad).
3. Orquestador: integración, Playwright 320–430 px, documentación.
