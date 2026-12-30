# ADR 0030 — Frases de Cupido generadas por un LLM: puerto de proveedor, una frase persistida por pareja y respaldo local

- Estado: propuesta (S1, 2026-12-28) · **pendiente de validación del propietario**; la generación real queda **desactivada** hasta autorización expresa y revisión de privacidad
- Relacionadas: [0016](0016-motor-de-emparejamiento-hibrido-acotado.md), [0017](0017-evaluaciones-comunitarias-y-respaldo.md), [0027](0027-notificaciones-y-comunicaciones.md) (patrón de puerto de proveedor), [0029](0029-perfil-simplificado-sin-preguntas.md) · contrato [S1](../phases/contracts/S1-contract.md) · fase [S1](../phases/S1-simplified-profile-and-quips.md)

## Contexto

La tarjeta de evaluación de Cupido mostraba «Chispas en común» (coincidencias declaradas). El propietario quiere sustituirla por una frase graciosa, estilo programa de citas, distinta para cada pareja, generada por un LLM, sin bloquear nunca la evaluación ni depender de un proveedor externo. No existía ninguna integración LLM en el repositorio.

## Decisión

1. **Puerto `core/llm`** (`TextGenerator.generate(system, prompt) → str`, errores tipados `LlmError(code)`: `disabled, missing_key, timeout, auth, rate_limited, unavailable, refused, empty, invalid_request`). Adaptadores: `disabled` (por defecto), `fake` (solo `APP_ENV=test`) y `anthropic` con el **SDK oficial `anthropic`** (única dependencia nueva, importada solo en el adaptador; reintento 1, timeout propio, sin `thinking`, `effort` configurable, `temperature` solo si se fija). Cambiar de proveedor = otro adaptador; la lógica de negocio no cambia.
2. **Configuración** (variables de entorno, nunca en el cliente): `LLM_ENABLED=false`, `LLM_PROVIDER=disabled`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_TIMEOUT_SECONDS=8`, `LLM_MAX_OUTPUT_TOKENS=1024`, `LLM_TEMPERATURE` (vacía), `LLM_EFFORT=low`, `LLM_DAILY_GENERATION_CAP=2000`, `QUIP_ENDPOINT_RATE_PER_MINUTE=30`. Activar `anthropic` exige clave y modelo; la API no arranca con una combinación incoherente.
3. **Una frase por pareja** en `matchmaking_pair_quips` (`pair_id` PK con FK en cascada a `matchmaking_pairs`, que ya es canónica `account_low < account_high` ⇒ A+B = B+A; el orden de presentación nunca interviene). Se guarda texto, huella SHA-256 del contexto, versión de la política (`quip-1`; `quip-2` desde 2026-12-30), proveedor, modelo, estado, intentos y llamadas del día; **nunca** el contexto enviado.
4. **Concurrencia**: reclamo atómico `INSERT … ON CONFLICT DO UPDATE … WHERE … RETURNING claim_token` en una transacción corta (con bloqueo consultivo para que el tope diario sea exacto), llamada al proveedor **fuera** de toda transacción y escritura condicionada por el `claim_token`; arriendo de 30 s. Quien no gana recibe el respaldo con `retryAfterSeconds=3`.
5. **Reutilización y cambios de perfil**: la huella cubre solo `bio`, `occupation` e intereses de ambas personas + la versión de la política. Cambiar foto, nombre, ciudad o preferencias no regenera; cambiar uno de esos tres campos sí (máx. 5 contextos distintos por pareja). Una frase con huella antigua no se sirve (se muestra el respaldo mientras se regenera).
6. **Fallos y respaldo**: tiempo, clave ausente, autenticación, límite, caída, negativa, salida vacía, larga, con formato incorrecto o inapropiada (validador local: 8–40 palabras, ≤ 280 caracteres, sin URL/correos/porcentajes/«compatib…», lista corta de términos vetados) ⇒ biblioteca local de 32 frases originales y neutras, elegida de forma determinista por pareja (estable). Reintentos con espera 30 s / 5 min / 1 h, máx. 3 por contexto; las negativas no se reintentan. Nunca un 5xx por el proveedor ni por la persistencia; los registros solo llevan nombre del evento y código de error.
7. **Privacidad del contexto**: por persona `bio` (≤ 300), `occupation` y etiquetas de intereses, con nombres de pila, correos, URL, alias y teléfonos redactados del texto libre. **Nunca** nombres, edad, ciudad, ubicación, género, preferencias, fotos, ids, votos, mensajes, denuncias ni moderación. El texto de usuario va delimitado como datos y el prompt ordena ignorar instrucciones incrustadas.
8. **API**: `CupidAssignment.quip` (solo si hay frase lista y vigente; una consulta en lote, nunca genera) y `GET /api/v1/cupid/assignments/{id}/quip` → `{text, source: generated|fallback, retryAfterSeconds}`, autorizada en vivo como el resto de la asignación y limitada por cuenta. La app la pide cuando falta y precarga la de la siguiente tarjeta: la generación nunca retrasa la entrega de parejas. Sin Redis, colas ni servicios nuevos.
9. **UI**: la frase sustituye a las chispas en la tarjeta de Cupido, con una leyenda que deja claro que es entretenimiento y que **decide el Cupido**. No es una puntuación ni una recomendación; las acciones no cambian.

## Consecuencias y costes (estimación, **no es un gasto realizado**)

Supuesto: ~500 tokens de entrada y ~300 de salida (incluido el razonamiento) por llamada, sin medir. Precios de lista de Anthropic consultados el 2026-12-28: Claude Haiku 5.5 0,10 $/0,50 $ por millón ⇒ ≈ 0,0002 $ por frase (≈ 2 $ por 10 000 parejas; ≈ 0,40 $/día con el tope de 2000); Claude Opus 5.6 4 $/20 $ ⇒ ≈ 0,008 $ por frase (≈ 80 $ por 10 000 parejas; ≈ 16 $/día con el tope). Peor caso por pareja: 15 llamadas (5 contextos × 3 intentos). La elección del modelo es del propietario.

Riesgos pendientes: el texto libre de la bio se envía a un tercero (requiere revisión jurídica y actualizar la política de privacidad antes de activarlo); el lenguaje neutro depende del prompt; la lista de vetos es solo una red de seguridad; una clave o modelo incorrectos agotan los intentos de las parejas afectadas hasta que cambie un perfil.

## Revisión `quip-2` (2026-12-30, aprobada por el propietario)

Con Claude Haiku 5.5 aparecieron rechazos `invalid_output` sin forma de saber qué regla fallaba. Cambios:

1. **Prompt con límites explícitos**: 12–30 palabras y **como máximo 200 caracteres**, en una sola línea y en texto plano (sin «Frase:», comillas, asteriscos, listas ni emojis). El prompt se compone desde `QuipPolicy` (`system_prompt(policy)`), así que los números salen de una sola fuente.
2. **Validación más laxa en la forma y sin cambios en el contenido**: se limpian viñetas, etiquetas («Frase:»), `* _ \` #` y comillas exteriores. Si hay varias líneas, se toma la primera con al menos 6 palabras. Se aceptan 6–45 palabras (≤ 280 caracteres, que es el CHECK de la BD). Enlaces, correos, porcentajes, «compatib…», estructura (`[ ] { } < > |`) y términos vetados se siguen rechazando.
3. **Diagnóstico**: cada rechazo lleva su regla (`empty`, `length`, `markup`, `link`, `score`, `blocked`). La regla va al log (nunca el texto) y a `make quips-stats` (`byRejectedRule`).
4. **Análisis de rechazos** (migración 0016): `rejected_output` (última salida rechazada, ≤ 1000 caracteres), `rejected_rule` y `rejected_at` en `matchmaking_pair_quips`. Solo se escriben con `QUIP_STORE_REJECTED`, que si no se fija vale `true` en development/test y `false` en staging/producción. Se conservan aunque un reintento posterior salga bien, se vacían cuando cambia el contexto y se borran con la pareja. Nunca aparecen en logs, métricas ni API.

Cambiar la versión invalida las frases `quip-1`: se regeneran al abrir cada pareja (una llamada por pareja abierta).

## Revisión `quip-3` (2026-12-30, decisión del propietario)

Sin nombres, el modelo hablaba de «él» y «ella» y se equivocaba, por ejemplo con dos hombres. La frase quedaba además impersonal. Cambios:

1. **Se envía el nombre de pila** de cada persona (≤ 30 caracteres, el mismo que ve el Cupido), y ya no se tacha del texto libre. Se siguen tachando correos, enlaces, alias y teléfonos. **Nunca** se envían apellidos, edad, ciudad, género, preferencias ni fotos.
2. **Prompt**: llamar a cada persona por su nombre de pila, sin inventar apellidos ni apodos. Prohíbe expresamente deducir el género del nombre y usar pronombres o palabras con género (él, ella, chico, chica…).
3. **Huella**: incluye el nombre. Cambiar el nombre regenera la frase.

Riesgo asumido: el nombre de pila se envía al proveedor. Hay que recogerlo en la revisión de privacidad pendiente antes de activarlo fuera de desarrollo.

## Ajuste de UI (2026-12-30, decisión del propietario)

Se retira el pie fijo «Una ocurrencia para animar la cita · decides tú» de la burbuja: se repetía igual en todas las parejas. La frase sigue sin cifras, iconos de juicio ni botones, y las acciones «¡Flechazo!» / «No encajan» no cambian.
