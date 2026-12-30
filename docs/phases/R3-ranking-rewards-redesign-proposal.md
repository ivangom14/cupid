# R3 — Rediseño de «Logros» (antes «Ranking»): insignias, recompensas y clasificación

**Estado:** ✅ implementada y 🧪 probada automáticamente. Las capturas se tomaron en Chromium emulado. Todo está en el árbol de trabajo, **sin commit**, y **pendiente de tu validación**. La fase 2 está **aplazada** y no se empieza sin autorización.

- Decisión: [ADR 0031](../decisions/0031-pestana-logros-y-catalogo-rewards-2.md).
- Estudio previo: `prototypes/ranking-redesign/index.html`, también como artefacto privado en claude.ai.

## Objetivo
La pestaña «Ranking» tenía 12 bloques que competían entre sí. El objetivo es convertirla en una experiencia que motive a ser mejor Cupido premiando el **acierto**, no el volumen. El alcance es solo de frontend, más la versión nueva de los nombres del catálogo.

## Decisiones del propietario (2026-12-29)
1. Se aprueba la alternativa **A · «Tu camino»**, y la pestaña pasa a llamarse **«Logros»**.
2. La pestaña tiene cuatro bloques: **Nivel y meta**, **Tu camino**, **Insignias** y **Clasificación**.
3. La clasificación sigue siendo voluntaria y se desbloquea desde el nivel 3 con 10 resultados mínimos. Son las reglas actuales.
4. «Cupidos destacados» pasa a su propia pantalla, en la pestaña **«Descubrir»**.
5. Se renombran tres recompensas, con la tabla validada antes de cambiar nada. Los nombres aprobados son «En temporada», «Promesas» y «Calidad: Buena».
6. La **fase 2** («en juego» y resumen mensual) queda **aplazada**. Sin cambios en la API, la BD ni la lógica de negocio.

## Tabla de renombrado validada (`rewards-1` → `rewards-2`)

| Id | Antes | Ahora | Qué significa |
|---|---|---|---|
| `featured_frame` | Marco de Cupido destacado | **Marco de nivel** | Marco del monograma en la tarjeta pública desde el nivel 3 |
| `level_spotlight` | Cupido destacado del mes | **Temporada en Descubrir** | 30 días de turnos en «En temporada» por cada nivel nuevo ≥ 3 |
| `rising_spotlight` | Nuevo Cupido con potencial | **Promesa de Cupido** | 14 días de turnos en «Promesas» (insignia «Buen ojo», nivel ≤ 3) |
| Secciones `featured` / `rising` | Cupidos destacados / Nuevos Cupidos con potencial | **En temporada / Promesas** | Títulos en la app; los ids no cambian |
| Tramo de calidad (`tier`) | Sello: Buena | **Calidad: Buena** | Solo en la tarjeta pública; «Sello» queda para «Sello de confianza» |

No cambian: ids, categorías, tipos, beneficios, requisitos, duraciones, repetibilidad, `howTo`, `rwd-1`, `rep-1`, `badges-1`, elegibilidad ni orden del ranking, BD, contratos ni rutas.

## Qué se ha hecho

### Backend (solo textos)
- `reputation/domain/rewards.py`: `CATALOG_VERSION = "rewards-2"` y los tres nombres, descripciones y beneficios nuevos.
- `domain/spotlight.py`: solo comentarios.
- Pruebas: `tests/reputation/domain/test_rewards.py` y `tests/reputation/db/test_rewards_api.py` comprueban `rewards-2`. `tests/notifications/db/test_capture.py` mantiene `rewards-1` a propósito, porque prueba datos históricos.

### App móvil

**Pestaña «Logros»** (`features/reputation/ReputationScreen.tsx`)

La cabecera lleva «⋯ Ajustes de Logros» y la campana. Debajo, cuatro bloques:

- **Nivel y meta.** Bloque noche con `LevelMedallion`: moneda en el color del nivel y anillo SVG con un segmento por requisito. Incluye:
  - «Nivel N de 6», el nombre del nivel y «N conexiones han nacido de tus recomendaciones».
  - «Para ser … te falta:», solo con los requisitos pendientes.
  - «N requisitos ya cumplidos».
  - La franja lima «Al subir consigues «…»», deducida del catálogo.
- Un consejo de una línea: «Da «¡Flechazo!» solo cuando lo veas claro: «No encajan» nunca te resta.»
- **Tu camino**: `PathTrack` con los 6 nodos y lo que ya se tiene o la próxima recompensa.
- **Insignias**: vitrina con las 3 últimas y la siguiente, más «N de 11».
- **Clasificación**. Tiene cuatro estados:
  - bloqueada, con cuándo se abre;
  - invitación «Unirme a la clasificación»;
  - posición «1.º de 5 · Compartido con Álvaro y Pablo · Subes N puestos», donde solo se anuncian las subidas;
  - qué falta o espera.
- Enlace «¿Cómo se gana reputación?», que abre una hoja.

Se retiran de la portada: la tarjeta «Tu posición», el chip «Sello» y la tendencia, las cifras sueltas, el botón «Recompensas», «Descubrir Cupidos», el interruptor, la gráfica `HistoryChart` (borrada), «Cómo funciona» en línea y el pie «Insignias / Clasificación».

**Pantallas secundarias**

- **«Tu camino»** (`/rewards`, `features/rewards/RewardsScreen.tsx`): los 6 niveles en vertical.
  - Cada nivel muestra su estado (Tu nivel, Conseguido, Siguiente o Por llegar), «Desde el …» y los requisitos del siguiente.
  - Cada recompensa aparece una sola vez, en el primer nivel que la da.
  - Aparte va «También con insignias». En el pie, «Historial de recompensas».
  - Las rutas `/rewards/[id]` y `/rewards/history` se conservan, igual que los destinos de las notificaciones.
- **Insignias** (`BadgesScreen.tsx`): cuadrícula de 3 columnas por categoría con `BadgeMedal`. Las conseguidas en lima, la siguiente con borde mandarina y el resto con candado. El detalle se abre en una hoja (`Sheet`) con la fecha o cómo conseguirla y el avance visible.
- **Clasificación** (`RankingScreen.tsx`): pestañas «General | Descubrir».
  - «General» usa filas compactas sin calidad, con 2 insignias como máximo, la fila propia resaltada, sin podio y con las posiciones compartidas en la etiqueta accesible.
  - El pie es fijo: «Tu posición: 1.º de 5 (compartida)».
  - «Descubrir» muestra «En temporada» y «Promesas» con un estado vacío y reintento. También se abre con `/reputation/ranking?tab=discover`.
- **Ajustes de Logros** (`LogrosSheets.tsx`): interruptores «Aparecer en la clasificación» y «Aparecer en Descubrir Cupidos», e «Historial de recompensas». Al lado, la hoja «Cómo se gana reputación» con los 6 niveles.

**Celebración única** (`features/rewards/RewardCelebration.tsx`)

- Una sola tarjeta agrupa la subida de nivel, las insignias nuevas y las recompensas sin ver. Tiene un «Seguir» y un único `PUT /cupid/rewards/seen` con todos los ids.
- El nivel y las insignias se detectan en el cliente con una instantánea local por cuenta, `cupii.scope.<cuenta>.logros.seen.v1` (`features/reputation/recognitions.ts`). La primera visita no celebra nada y una bajada nunca se anuncia.
- Microanimaciones con Reanimated, ninguna con «reducir movimiento»:
  - el segmento recién cumplido se enciende;
  - el medallón hace un «pop» al subir de nivel;
  - la insignia nueva entra como una pegatina.

**Textos y diseño**
- `MARK_LABEL.public_frame` pasa a «Marco de nivel», y `SECTION_TITLE` a «En temporada» y «Promesas».
- La tarjeta pública muestra «Calidad: …» y «En Descubrir: «…»».
- Requisitos: «Flechazos tuyos que llegan a «Para ti»» y «Acierto de tus recomendaciones».
- Tokens nuevos: `levelColors` (1–6), `ring`, `palette.plum700`, `colors.onNightMuted` y el tono `AppText` `onNightMuted`.
- Componente común `Sheet`: `SafetySheet` lo reutiliza sin cambiar su comportamiento.

**Archivos**
- Nuevos:
  - `components/Sheet.tsx`
  - `features/reputation/{LevelMedallion,BadgeMedal,PathTrack,LogrosSheets}.tsx`
  - `features/reputation/recognitions.ts`
  - `domain/logros.test.ts`
- Borrado: `features/reputation/HistoryChart.tsx`.
- Modificados: `tabMeta.ts`, `tokens.ts`, `AppText.tsx`, `domain/{reputation,rewards}.ts` y las pantallas citadas, además de `app/reputation/ranking.tsx`.

### Sin dependencias nuevas
Se usan `react-native-svg` y `react-native-reanimated`, que ya estaban.

## Resultados reales

**Automatizado**
- App móvil:
  - Prettier, ESLint (`--max-warnings 0`) y `tsc` ✅.
  - Jest **1300/1300** (112 suites; antes 1284/111). Las pruebas de Logros, Novedades, Insignias, Clasificación, Tu camino, Celebración y Descubrir se rehicieron, y hay un archivo nuevo de dominio puro.
- API:
  - `uv run pytest -q tests/reputation tests/notifications` → **288 passed** tras el cambio de catálogo.
  - `make check` (2026-12-29/30): Ruff y formato (680 ficheros) ✅, mypy `--strict` (662) ✅ y `make contracts-check` ✅ («Contratos al día»; sin cambios de contrato).
  - `pytest` completo: **2538/2538** sin fallos. La ejecución de `make check` se cortó por el límite de tiempo del entorno al 83 % con 1951 pruebas en verde; las 587 restantes (`tests/security` y las de la raíz) se ejecutaron aparte: 587 passed.
  - `expo export --platform web` ✅.

**Emulado: Chromium con Playwright, API y web locales, demo `make demo-completa`**
- Nuria (nivel 3, 1.ª compartida), Juan (nivel 1) y Laura (nivel 2, sin conexiones) a **320×568, 375×812, 390×844 y 400×860**.
- Pantallas secundarias, celebración, hojas y «Descubrir» a 390 y 320.
- Ningún error de página ni de consola.
- A 320 px el nivel, lo que falta y lo que se gana al subir caben sin desplazar. A ningún ancho se parte una palabra (se corrigió un corte a 375 px).

**Capturas comparativas** en `docs/phases/screenshots/R3/`:
- `01-pestana-nuria-anchos.png`
- `02-pestana-nuria-desplazamiento.png`
- `03-otros-niveles.png`
- `04-pantallas-secundarias.png`
- `05-estados-nuevos-320.png`

**Sin ejecutar**
- Dispositivo físico, Safari/iOS real y lectores de pantalla reales.
- Los e2e de navegador de las Fases 10 y 11 se adaptaron a los flujos nuevos, pero no se ejecutaron: necesitan sus BD `cupid_e2e10/11` y el export web. Ahora tienen la participación en «⋯», «Tu camino», «Descubrir» como pestaña y el medallón a 320.

## Limitaciones conocidas
- La celebración del nivel y de las insignias depende del dispositivo. En uno nuevo, la primera visita no celebra hitos ya vividos; las recompensas sí, porque su estado «vista» está en el servidor.
- «Al subir consigues …» se deduce del catálogo (el `min_level` de cada recompensa). Si una recompensa futura dependiera de otra condición, habría que revisarlo.
- Las fechas de «Tu camino» dependen de `levelChanges`. Si un nivel se alcanzó antes de que existiera el historial, se muestra su descripción en lugar de la fecha.
- Las notificaciones ya enviadas conservan los nombres antiguos de las recompensas. Es lo correcto, porque se guardan al capturarse.

## Batería manual L1–L14
Con la demo completa (`make services`, `make demo-completa`, `make api`, `make app`); contraseña de las cuentas ficticias en [DEMO_USERS](../DEMO_USERS.md).

| # | Pasos | Resultado esperado |
|---|---|---|
| L1 | **Nuria** (`nuriafull@example.com`) → pestaña **«Logros»** | Título «Logros» sin «Atrás»; «⋯» y campana; bloque noche con el medallón «3» mandarina y el anillo en 4 segmentos (2 llenos, 1 a medias); «Para ser Cupido experto te falta:» con meses (1 de 2) y acierto (Pendiente); «2 requisitos ya cumplidos»; franja lima «Al subir consigues «Temporada en Descubrir»» |
| L2 | Desplazar | Consejo «No encajan» nunca te resta; «Tu camino» (6 nodos, «Tú» en el 3, «Tienes «Marco de nivel»…»); «Insignias 3 de 11» con 3 medallas lima y «Siguiente: Cinco conexiones»; «Clasificación 1.º de 5 · Compartido con Álvaro y Pablo»; «¿Cómo se gana reputación?». Sin «Sello», tendencia, gráfica ni «Descubrir» |
| L3 | Tocar «Tu camino» | Seis niveles en vertical: 1–2 «Conseguido», 3 «Tu nivel» con «Desde el …», «Marco de nivel» y «Temporada en Descubrir» (Hasta el …); 4 «Siguiente» con sus requisitos; «También con insignias» con «Promesa de Cupido»; pie «Historial de recompensas» |
| L4 | Tocar una recompensa | El detalle de siempre (beneficio, condiciones, duración, fechas) con el nombre nuevo |
| L5 | «Insignias» | Cuadrícula de 3 columnas por categoría; tocar una bloqueada abre la hoja con cómo conseguirla; una conseguida, con su fecha |
| L6 | «Clasificación» | Pestañas «General | Descubrir»; filas compactas sin «Sello», la tuya en mandarina suave; pie «Tu posición: 1.º de 5 (compartida)» y «Ver cómo me ven» |
| L7 | «Descubrir» | «En temporada» (y «Promesas» si hay alguien) con tarjetas sin fotos ni calidad; tocar una abre la tarjeta pública con «Calidad: …» y «Marco de nivel» |
| L8 | «⋯» | «Ajustes de Logros»: «Aparecer en la clasificación», «Aparecer en Descubrir Cupidos» e «Historial de recompensas»; los cambios se guardan al momento |
| L9 | «¿Cómo se gana reputación?» | Hoja con lo que cuenta, lo que no y los 6 niveles; «Entendido» la cierra |
| L10 | **Juan** (nivel 1) y **Laura** (nivel 2) | Juan: anillo de 1 segmento a 2/3, «Siguiente: Primera conexión», clasificación «Se abre en el nivel 3…». Laura: «Aún no ha nacido ninguna conexión…», sin botón para unirse |
| L11 | Tras subir de nivel o conseguir una insignia de verdad, volver a «Logros». En la web se puede simular: en las herramientas del navegador, editar la clave local `cupii.scope.<cuenta>.logros.seen.v1` con un `level` menor y un `badges` sin la última insignia, y recargar | Al volver a «Logros», **una** tarjeta «¡Ya eres …!» / «Nueva insignia» con todo junto y «Seguir»; no vuelve a salir; el segmento o el medallón se animan una vez |
| L12 | Ajustes del sistema → reducir movimiento | La celebración aparece sin fundido y nada se anima |
| L13 | iPhone SE o 320×568 | En la primera pantalla de «Logros» se ven el nivel, lo que falta y la franja «Al subir…»; ninguna palabra partida a 375, 390 o 400 |
| L14 | VoiceOver | El anillo se lee como «Avance hacia el siguiente nivel, N de M requisitos cumplidos para …»; cada bloque es un botón con su resumen; las pestañas de la clasificación anuncian «seleccionada» |

## Pendiente y decisiones abiertas
1. Tu validación visual y en dispositivo con la batería L1–L14.
2. La **fase 2** («recomendaciones en juego» y resumen mensual) está aplazada. Necesitaría API nueva, un ADR y tu autorización.
3. Decide si se mantiene «Unirme a la clasificación» en la tarjeta para quien ya puede entrar. La alternativa es dejarlo solo en «⋯».
4. Commit y push solo con tu autorización.
