# cupii — Definición de producto y reglas de negocio

> Nombre comercial: **cupii** (siempre en minúsculas). Nombre técnico: `cupid`.
> Eslogan provisional: «El amor es cosa de todos».
> Este documento define *qué* hace el producto. El *cómo* está en [ARCHITECTURE.md](ARCHITECTURE.md) y el *cuándo* en [ROADMAP.md](ROADMAP.md).

## 1. Concepto

Aplicación móvil de citas (iOS y Android) en la que **la comunidad propone y evalúa los posibles emparejamientos**. Las personas candidatas deciden siempre: un match solo existe si ambas aceptan.

## 2. Roles

Dos roles independientes, combinables en una cuenta y activables/desactivables por separado.

| Rol | Puede |
|---|---|
| **Cupido** | Evaluar parejas, proponer emparejamientos, ganar puntos/experiencia, reputación, insignias, rankings, estadísticas agregadas. |
| **Candidato** | Crear perfil, configurar preferencias, recibir y consultar recomendaciones, aceptar/rechazar propuestas, chatear tras aceptación mutua. |

- Una persona con pareja puede ser **solo Cupido** y nunca aparece como candidata.
- Modo combinado: participar con calidad como Cupido puede dar oportunidades adicionales de ser emparejado.
- **Exposición mínima garantizada** para candidatos que no participan como Cupidos.
- Desactivar un rol retira inmediatamente sus permisos y su visibilidad (p. ej. desactivar Candidato ⇒ deja de aparecer en parejas nuevas y pendientes).
- **Perfil (Fase 2):** para ser Cupido basta con nombre de pila y fecha de nacimiento (edad declarada ≥ 18; la verificación es de la Fase 3). Para buscar pareja hacen falta además ciudad, género, ≥ 1 foto y preferencias de búsqueda (géneros —o «cualquier género»—, rango de edad 18–99 y distancia máxima, siempre límites estrictos; sin «intenciones» sentimentales desde la 2E); hasta completarlo no se aparece como candidato. La fecha exacta, el género y las preferencias son privados; la ubicación nunca es exacta. Detalle: ADR 0009, ADR 0011 y ARCHITECTURE §7.
- **Perfil simplificado (S1, [ADR 0029](decisions/0029-perfil-simplificado-sin-preguntas.md)):** el asistente tiene 5 pasos (información básica → fotos → sobre ti → preferencias → vista previa). «Sobre ti» son solo tres cosas: una bio breve (≤ 300, opcional), a qué te dedicas (texto libre, ≤ 50, opcional) y hasta **5 de 10 intereses** sin categorías (Deporte, Música, Viajar, Gastronomía, Cine y series, Naturaleza, Tecnología, Arte y cultura, Lectura, Planes y ocio). No hay preguntas, estilo de vida ni rasgos.

## 3. Mecánicas de emparejamiento

| Modalidad | Descripción | Estado |
|---|---|---|
| **A — Evaluación de parejas** | Dos perfiles en una sola tarjeta; el Cupido responde **«¡Flechazo!»** (*creo que encajan*) o **«No encajan»** (decisión binaria desde la Fase 1C). | Fase 1–1C (UI simulada), Fase 6 (real ✅) |
| B — Selección entre candidatos | Un perfil principal y varios candidatos; el Cupido elige el más adecuado. | Futuro |
| C — Creación de propuestas | El Cupido explora candidatos compatibles y crea propuestas. | Futuro |

La evaluación se centra en la **afinidad entre personas**, nunca en el atractivo físico individual.

**Reglas de interacción (Fase 1C, sustituyen a las de la 1B):**
- **Dos decisiones, una tarjeta.** La pareja se decide como unidad:
  - derecha = **«¡Flechazo!»**, la recomendación del Cupido, **nunca un match**;
  - izquierda = **«No encajan»**.
  - No hay «Tengo dudas», «Saltar» ni motivos opcionales. Para no votar, basta con salir de la pantalla.
- **Sin deshacer en Cupido** (cierre 1C): cada voto es definitivo y solo hay dos botones. «Para ti» sí conserva «Deshacer» y «Recuperar».
- **Gesto, botones, teclado y ratón** producen la misma acción. Nunca hay dos votos por pareja, ni siquiera con gestos rápidos o durante una animación.
- **Tras recargar** no reaparecen las parejas ya evaluadas en este dispositivo. Los contadores de Cupido y de Perfil salen del mismo registro.
- **Información visible en la tarjeta:**
  - nombre de pila y edad (sin apellidos);
  - 1–2 intereses propios por persona;
  - una **frase graciosa** sobre la posible dinámica de la pareja (S1, [ADR 0030](decisions/0030-frases-de-cupido-generadas-por-llm.md)), generada una vez por pareja por un LLM desde el servidor o, si no está disponible, de una biblioteca local. Es entretenimiento, no una puntuación ni una recomendación: decide el Cupido.
  - Las distancias respecto a quien evalúa no se muestran en el modo Cupido, porque serían ambiguas.
- **Para ti:**
  - **Gestos:** swipe a la derecha = «Me interesa»; a la izquierda = «Descartar». Hay botones equivalentes.
  - **Deshacer y recuperar:** se puede deshacer la última decisión, y las propuestas descartadas se recuperan desde «Revisadas».
  - **Orden:** las propuestas se ordenan por apoyo comunitario.
  - **Motivos:** solo los derivados de los datos de ambas personas, sin porcentajes.
  - **«Me interesa»** registra solo la decisión propia y muestra «Esperando su respuesta». Nunca se simula la respuesta de la otra persona.
- **Mi perfil.** Secciones *Mi actividad como Cupido* (evaluadas, flechazos enviados), *Mis conexiones* (recomendaciones recibidas, propuestas que me interesan), *Mis modos* y *Configuración*. Los datos de citas se ocultan a quien solo es Cupido.
- **Gamificación ligera.** Sin rachas, cuentas atrás, urgencia artificial ni estadísticas inventadas presentadas como reales.
- **Perfiles de demostración.** Son ficticios, van etiquetados y nunca están en producción (ver [ADR 0007](decisions/0007-perfiles-sinteticos-e-imagenes.md)).

## 4. Recomendaciones y matches

Señales de recomendación: preferencias recíprocas, edad, ubicación/distancia, orientación, intereses, número de evaluaciones, apoyo comunitario, reputación de los Cupidos y equilibrio de exposición.

Señales del motor de la Fase 5 (solo para **priorizar** qué parejas se generan y asignan; las preferencias recíprocas de género, edad y distancia son **filtros estrictos**, nunca señales): intereses declarados por ambas personas (desde S1, afinidad `aff-2`), cercanía aproximada entre municipios, exploración determinista y equilibrio de exposición. Nunca fotos, nombres, apariencia ni características protegidas; nunca porcentajes en la interfaz ([ADR 0016](decisions/0016-motor-de-emparejamiento-hibrido-acotado.md)). Con poca masa crítica el motor no inventa parejas ni amplía preferencias: muestra un estado vacío natural y genera más cuando llegan personas nuevas.

Reglas invariantes (se validan siempre en el servidor):

1. **R-MATCH-1** Un match solo se crea cuando ambas personas aceptan voluntariamente la misma propuesta.
2. **R-MATCH-2** Existe como máximo **un** match por par de personas (independiente del orden), garantizado por PostgreSQL; uno finalizado no se recrea automáticamente [7].
3. **R-CHAT-1** El chat se desbloquea exclusivamente tras la aceptación mutua.
4. **R-PAIR-1** Sin autoemparejamientos ni parejas duplicadas (par no ordenado único).
5. **R-PAIR-2** Las parejas respetan preferencias recíprocas actualizadas y bloqueos en el momento de usarse, no solo al generarse.
6. **R-EVAL-1** Un Cupido no evalúa parejas en las que participa ni parejas de personas que le han bloqueado o a las que ha bloqueado.
7. **R-EVAL-2** Un único voto válido por Cupido y pareja (idempotente).
8. **R-PRIV-1** El apoyo comunitario se presenta como opinión de la comunidad, **nunca como probabilidad de compatibilidad**.
9. **R-PRIV-2** No se exponen rechazos individuales ni rankings públicos de atractivo.
10. **R-PAIR-3** [5] La compatibilidad es **recíproca**: cada persona acepta el género, la edad y la distancia de la otra; nunca se relaja para tener más parejas ni para cumplir objetivos de exposición.
11. **R-EXPO-1** [5] La exposición se mide por persona y periodo (asignada ≠ entregada ≠ vista ≠ evaluada); los objetivos mínimos priorizan, nunca garantizan una pareja inexistente.
12. **R-EVAL-3** [6] Tres decisiones distintas: el **algoritmo** decide si dos personas *pueden* ser pareja, los **Cupidos** opinan si *podrían encajar* y los **candidatos** deciden. Ni un Flechazo ni una pareja con respaldo suficiente crean un match.
13. **R-EVAL-4** [6] El voto es definitivo para el Cupido (sin deshacer ni cambiar la decisión); se registra una sola vez aunque se repita el envío; todos los votos pesan lo mismo y votar «No encajan» nunca se penaliza.
14. **R-EVAL-5** [6] El Cupido evalúa sin ver votos, contadores ni estado de la pareja, ni nada de otros Cupidos (sin presión de mayoría). Su actividad («Mi actividad») sale del servidor y solo muestra cifras propias reales: nunca «parejas unidas», aciertos ni rankings mientras no existan.
15. **R-EVAL-6** [6] El **respaldo comunitario** exige participación mínima de Cupidos distintos y un apoyo prudente (límite inferior de Wilson) por encima del umbral de una política versionada; nunca se presenta como probabilidad de éxito sentimental. Una pareja deja de pedir evaluaciones al decidirse o al llegar al máximo del ciclo.
16. **R-PRIV-3** Las personas emparejadas pueden consultar las recomendaciones con mayor respaldo comunitario (agregado, sin identificar votantes). *(Pendiente: en la Fase 7 el respaldo se comunica solo con «Los Cupidos creen que podríais encajar», sin cifras.)*
17. **R-REC-1** [7] Las recomendaciones reales proceden **solo** de parejas con respaldo comunitario real, revalidadas en vivo (elegibilidad, compatibilidad recíproca, consentimiento, cuentas activas, seguridad). Si no hay, estado vacío honesto; nunca perfiles sintéticos, ampliación de preferencias ni avisos falsos.
18. **R-REC-2** [7] Ambas personas reciben la recomendación y deciden por separado («Me interesa» / «Descartar»). Ninguna conoce la decisión de la otra antes del match (ni por respuestas, orden, contadores, errores o tiempos razonables). Sin «le gustas», «te han rechazado» ni presión.
19. **R-REC-3** [7] Un rechazo es privado, sin motivo ni penalización, y no se vuelve a recomendar esa pareja aunque cambien perfiles o ciclos; solo se recupera con una acción explícita mientras la recomendación sigue abierta. Deshacer en «Para ti» es limitado (última decisión, 10 min; retirar interés; una recuperación) y nunca borra un match.
20. **R-REC-4** [7] Las recomendaciones caducan (14 días por defecto) sin cuentas atrás; una aceptación caducada no se reutiliza jamás.
21. **R-CONN-1** [7] Una conexión se puede finalizar unilateralmente; la otra persona no sabe quién lo hizo. Los cambios normales de preferencias no la rompen; la eliminación de cuenta, la retirada del consentimiento y (Fase 8) las medidas de seguridad sí.
22. **R-IMPACT-1** [7] «Mi impacto» muestra solo cifras agregadas propias («Has contribuido a 3 conexiones»), nunca perfiles, nombres, estado de las conexiones ni quién las finalizó; un match no se presenta como relación sentimental.

## 5. Gamificación (progresiva, no en las primeras fases)

Visión a largo plazo: experiencia, niveles, rankings, insignias, retos, reputación, estadísticas, moneda virtual «Flechas» (nombre provisional) y recompensas de visibilidad. **Implementado en la Fase 10** (ADR 0025): reputación, niveles, insignias y ranking general voluntario. **Implementado en la Fase 11** (ADR 0026): recompensas de reconocimiento, hitos y visibilidad acotada («Descubrir Cupidos»). **Pendiente:** Flechas/moneda (aplazada, ADR 0026 §7), retos, rankings por periodo, locales o de amigos (sin aprobar).

- La **reputación valora calidad sobre cantidad** — «en cupii importa más acertar que recomendar mucho» —: emparejamientos aceptados mutuamente, conversaciones recíprocas (solo el hecho de que ambas personas escribieron) y feedback voluntario de las personas que conectaron.
- **Nunca** se usa el contenido privado de los chats para puntuar.
- Antiabuso: evaluaciones (Fase 6: límites, señales que nunca bloquean solas, invalidación auditada) y reputación (Fase 10: sin puntos por acción, neutralización de contribuciones no independientes, revisión humana, congelación con medidas). Pendiente: señales de dispositivo y detección de clústeres a gran escala, abuso de recompensas (Fase 11: concesión idempotente, enfriamiento tras fraude, topes de exposición).

### 5.1 Reputación, niveles, insignias y ranking (Fase 10)

1. **R-REP-1** La reputación la calcula solo el servidor a partir de resultados verificables de las recomendaciones del Cupido (votos «¡Flechazo!» válidos que acabaron en recomendación): aceptación mutua, conversación recíproca y feedback voluntario. Votar, dar Flechazos o escribir mensajes no suma puntos por sí mismo. «No encajan» nunca penaliza.
2. **R-REP-2** La puntuación interna nunca se muestra. El Cupido ve su **nivel**, un **sello** cualitativo (En construcción, Buena, Alta, Muy alta, Excelente), requisitos del siguiente nivel, insignias y su evolución mensual.
3. **R-REP-3** Seis niveles: Nuevo Cupido, Cupido en prácticas, Cupido destacado, Cupido experto, Cupido de confianza y Cupido referente. Se sube al cumplir todos los requisitos; se baja solo si el nivel deja de sostenerse durante 14 días seguidos; nunca por inactividad. Un único acierto no da un nivel alto y un mal comienzo no condena.
4. **R-REP-4** Insignias por calidad, constancia y experiencia, concedidas una vez y con fecha; se conservan aunque cambien los criterios, salvo revocación justificada (fraude o error) y trazable. Ninguna premia la actividad bruta ni depende del contenido del chat.
5. **R-REP-5** El **ranking es voluntario y revocable** (desactivado por defecto). Muestra nombre de pila, inicial, nivel, sello, insignias destacadas y posición; **nunca** fotos, cifras, votos, parejas ni personas recomendadas. Ordena por calidad (bandas con empates compartidos), exige nivel Cupido destacado y al menos 10 resultados, y no existe con menos de 5 participantes elegibles.
6. **R-REP-6** Feedback opcional en el detalle de una conexión: «¿Te pareció una buena recomendación?». Es privado, editable, solo suma (decir «No mucho» no castiga al Cupido) y no es una denuncia.
7. **R-REP-7** Las medidas de seguridad congelan la reputación (sin ganancias ni ranking). Las contribuciones sospechosas (relación directa con las personas recomendadas, créditos recíprocos, concentración) no cuentan y pueden dejar al Cupido fuera del ranking «en revisión», sin sanción automática.
8. **R-REP-8** Los mensajes de progreso animan a cuidar la calidad («Mantén la calidad de tus recomendaciones para avanzar»), nunca a recomendar más ni a forzar conversaciones.

### 5.2 Recompensas y visibilidad (Fase 11, [ADR 0026](decisions/0026-recompensas-y-visibilidad-de-cupidos.md))

1. **R-RWD-1** Las recompensas dependen solo del **nivel** y de las **insignias** de la Fase 10 (que ya resumen calidad y trayectoria verificadas). Nunca de votos, Flechazos, recomendaciones, mensajes, perfiles visitados ni tiempo conectado.
2. **R-RWD-2** Catálogo inicial pequeño (`rewards-2`, R3: solo cambian los nombres): «Marco de nivel» (permanente), «Sello de confianza» (mientras se mantenga el nivel), «Temporada en Descubrir» (30 días por cada nivel nuevo desde Cupido destacado), «Promesa de Cupido» (14 días, con «Buen ojo») y «Calidad sostenida» (permanente). Cada una explica qué da, cómo se consigue, cuánto dura y por qué está activa, pendiente, bloqueada, caducada o retirada.
3. **R-RWD-3** Las recompensas se conceden solas en el servidor y una sola vez; no se compran, transfieren, regalan ni canjean. Sin monedas, «Flechas», créditos ni pagos en esta fase.
4. **R-RWD-4** La visibilidad nunca toca la compatibilidad, las parejas candidatas, «Para ti», las preferencias ni el orden del ranking: es un espacio aparte, **«Descubrir Cupidos»** (pestaña «Descubrir» de la clasificación en «Logros», para Cupidos), con «En temporada» y «Promesas». Aparecer es **voluntario** («Aparecer en Descubrir Cupidos», desactivado por defecto), por turnos y con topes (nadie monopoliza los huecos); la recompensa da la posibilidad de aparecer, no la garantiza.
5. **R-RWD-5** Lo público es la tarjeta de Cupido (nombre de pila, inicial, nivel, calidad —«Calidad: …»—, insignias y marcas de reconocimiento), nunca fotos, cifras, parejas ni personas recomendadas; los bloqueos se respetan siempre.
6. **R-RWD-6** Una bajada de nivel no quita lo permanente; lo condicionado se desactiva hasta recuperar el nivel; lo temporal termina en su fecha. Una medida de seguridad pone todo en pausa; el fraude confirmado retira las recompensas afectadas (motivo general, sin detalles) y congela concesiones nuevas 90 días.
7. **R-RWD-7** Un desbloqueo se celebra una vez, dentro de la app y sin interrumpir votaciones, decisiones ni el chat. Las notificaciones push llegan en la Fase 12.

## 6. Seguridad y privacidad (requisitos de producto)

- Solo mayores de 18 años.
- Bloqueo y denuncia disponibles antes de cualquier beta con usuarios reales (implementados en la Fase 8, §6.3).
- Eliminación de cuenta y exportación de datos (RGPD).
- Consentimiento explícito para datos sensibles (orientación sexual, etc.).
- Ubicación exacta nunca expuesta: solo distancia aproximada o ciudad.
- Información pública del perfil separada de preferencias privadas y datos internos.

### 6.1 Cuenta y acceso (Fase 3)

- Registro con correo y contraseña; verificación del correo con un código de 6 dígitos; recuperación con código. Inicio de sesión persistente; cierre de sesión que invalida la sesión en el servidor; sesiones activas revocables.
- «Continuar con Apple» y «Continuar con Google» solo se muestran cuando están configurados (en esta fase no lo están). Nunca se unen cuentas automáticamente porque compartan correo: la vinculación es explícita desde «Cuenta y seguridad».
- Requisitos para usar cupii: correo verificado, condiciones de uso aceptadas, aviso de privacidad leído y **edad declarada** (18+). La edad declarada **no** es una edad verificada; el estado `verified` queda reservado para un procedimiento real futuro.
- Consentimientos separados: obligatorios para prestar el servicio (condiciones, aviso de privacidad, declaración de mayoría de edad) y opcionales revocables (datos sensibles del perfil, novedades por correo). Textos **provisionales**, marcados como borrador.
- Eliminación de cuenta real: cierra todas las sesiones y borra los datos de identidad; se conserva un registro sin datos personales (política en [phases/03](phases/03-identity-and-authentication.md)).
- Modo demostración sin cuenta, separado de las cuentas reales y nunca disponible en producción.

### 6.2 Perfil y fotos en tu cuenta (Fase 4)

- Con una cuenta, el perfil, los modos (Cupido / Busco pareja), las preferencias, los intereses, el borrador del asistente y las fotos se guardan **en el servidor**: se recuperan en cualquier dispositivo y sobreviven a reinicios. La demo sigue siendo local y separada.
- La fecha de nacimiento es la declarada en la cuenta (solo lectura en el perfil). La ciudad se elige de un catálogo de municipios de España; nunca se usa el GPS ni se muestra la ubicación exacta.
- «Busco pareja» pide antes el permiso de **datos sensibles** (género y a quién quieres conocer). Sin él puedes ser Cupido. Retirarlo desactiva «Busco pareja» y borra género y preferencias. Texto provisional, pendiente de revisión jurídica.
- Hasta 6 fotos; se guardan sin datos de ubicación ni de la cámara, con el encuadre como ajuste (la foto original no se recorta); solo se ven a través de enlaces temporales comprobados por el servidor.
- Si editas en dos dispositivos a la vez, el segundo guardado avisa del conflicto en lugar de pisar los cambios. Si tenías un perfil de prueba local de antes, la app ofrece usarlo para rellenar el asistente (sin fotos).
- Eliminar la cuenta borra también el perfil, las preferencias, el borrador y los ficheros de las fotos.
- Cupido y «Para ti» muestran estados vacíos en cuentas reales hasta las Fases 5–7 (no hay parejas reales todavía).

### 6.3 Seguridad, bloqueo, denuncias y moderación (Fase 8)

- **Bloquear** a cualquier persona que hayas visto (en una pareja de Cupido, en «Para ti» o en Mis conexiones), sin necesidad de match. Desde ese momento no podéis ser propuestos ni conectar; si había conexión, termina para siempre; no aparece en las parejas que evalúas ni tú en las suyas. La otra persona **no** recibe ningún aviso. Se desbloquea desde el Centro de seguridad, pero desbloquear no restaura nada y durante 90 días no se os vuelve a proponer.
- **Denunciar** un perfil, una foto o un comportamiento con un motivo y, si quieres, una descripción. Es rápido y discreto, no obliga a bloquear, no registra ningún voto y, desde Cupido, te saca de esa pareja sin votar. Una denuncia se revisa: **no** es una infracción confirmada.
- **Centro de seguridad:** personas bloqueadas, normas de la comunidad (borrador), consejos para conocer gente, vías de ayuda y 112 ante un peligro inmediato, estado de tus denuncias y tus medidas con apelación. cupii no es un servicio de emergencias.
- **Medidas proporcionadas:** advertencia, corrección, retirada de contenido, restricciones (publicar, evaluar, ser propuesto, contactar) y suspensiones. Todas se pueden apelar y una persona distinta revisa la apelación. Nunca se sanciona automáticamente por número de denuncias.
- **Fotos:** se publican tras validarse y entran en una cola de revisión. Antes de usuarios externos, solo se publicarán las aprobadas (ADR 0023). Los textos públicos no admiten enlaces ni correos.
- **Administración:** panel web privado para moderar, con roles separados de los de la app, concedidos solo desde el servidor y auditados.

### 6.4 Mensajes privados (Fase 9)

- **Solo con un match:** únicamente las dos personas que se han dicho «Me interesa» mutuamente pueden escribirse. Ni un Cupido, ni una recomendación, ni un Flechazo, ni un interés de una sola parte abren una conversación. Una conversación por conexión.
- **Mensajes de texto** (hasta 2000 caracteres), en tiempo real cuando las dos personas tienen la app abierta y recuperados siempre del servidor al volver. Se ve «Enviado» y «Leído» en tus propios mensajes y los no leídos en la lista y en la pestaña «Mensajes». Un mensaje solo cuenta como leído si lo has tenido en pantalla.
- **Seguridad:** desde la conversación puedes denunciar a la persona o un mensaje concreto (solo ese mensaje llega a moderación, nunca la conversación entera) y bloquearla. Bloquear, finalizar la conexión, una restricción de contacto o una suspensión cierran la conversación al instante para los dos; nadie recibe el motivo («Esta conversación ya no está disponible»).
- **Privacidad:** el chat no revela qué Cupidos propusieron la pareja ni ningún voto. No hay «en línea», «escribiendo…» ni última conexión. El contenido nunca se usa para puntuar ni aparece en registros. No está cifrado de extremo a extremo (sí en tránsito).
- **Conservación:** el historial se conserva aunque la conversación se cierre; se borra entero si cualquiera de las dos personas elimina su cuenta. El plazo máximo de conservación está pendiente de revisión jurídica.
- **Aún no:** fotos, audio, vídeo, GIF, ubicación, archivos, grupos, editar o borrar mensajes, reacciones y búsqueda. Desde la Fase 12 hay notificaciones push de mensajes (§6.5).

### 6.5 Notificaciones (Fase 12, [ADR 0027](decisions/0027-notificaciones-y-comunicaciones.md))

- **Principio:** avisar cuando algo importa, no cada vez que pasa algo. Un aviso por acontecimiento (un match es una sola notificación, no «aceptación mutua» + «match»), agrupado cuando se repite y con topes diarios para lo secundario.
- **Qué se notifica:** nuevas recomendaciones en «Para ti» (sin decir de quién), nuevas conexiones (solo cuando el match existe de verdad), mensajes (solo push: la pestaña «Mensajes» ya es su aviso dentro de la app), que una pareja que recomendaste ha conectado (sin decir cuál y en un resumen diario, para que la hora no delate a nadie), subidas de nivel, insignias, entrar entre los primeros de la clasificación (como mucho una vez al mes), recompensas desbloqueadas, a punto de terminar o retiradas, avisos de seguridad (nuevo inicio de sesión, contraseña cambiada, sesiones cerradas) y avisos de la cuenta (aviso, limitación, suspensión, contenido retirado, apelación revisada).
- **Qué nunca se notifica:** que alguien te descartó, te bloqueó, terminó la conexión o te denunció; votos; cambios pequeños de puntuación o de posición; evaluaciones pendientes (no existe ese evento).
- **Centro de notificaciones** (campana en la cabecera): historial con leídas y no leídas, «Marcar todas como leídas», agrupación («Tienes 3 recomendaciones nuevas») y acceso directo al contenido; si ya no está disponible, se dice sin explicar por qué.
- **Preferencias** sincronizadas entre dispositivos: por categoría (push y, cuando tiene sentido, centro), contenido de los push (genérico por defecto, detallado —solo añade el nombre de pila en mensajes y conexiones— o sin push), horario de silencio con tu zona horaria y pausa de 1, 8 o 24 h. Los avisos de seguridad y de la cuenta siempre quedan en el centro y los correos de seguridad siempre se envían.
- **Push:** el permiso del sistema se pide solo después de explicar para qué sirve; la app funciona igual sin él. El texto de un mensaje **nunca** aparece en un push. Requiere una versión instalable de la app con credenciales de Apple/Google (pendiente; no disponible en el navegador).

**Pendiente antes de usuarios reales (además de lo de abajo):** exportación de datos (RGPD), MFA administrativa, procedimientos jurídicos de moderación (menores, contenido ilegal, art. 18 DSA),  textos legales definitivos y su versión, base legal y consentimiento explícito para género/preferencias (art. 9), mecanismo de verificación de edad adecuado (los requisitos de tiendas y de la normativa aplicable, p. ej. guías de verificación de edad), proveedor de correo con dominio propio (SPF/DKIM/DMARC), credenciales de Apple/Google, política de conservación aprobada, CAPTCHA o atestación de app frente a registros automatizados.

**Requiere asesoramiento jurídico profesional** (no resuelto por el equipo técnico): base legal y consentimiento para datos de categoría especial (art. 9 RGPD: orientación sexual), verificación de edad, términos y política de privacidad, evaluación de impacto (EIPD/DPIA), transferencias internacionales según proveedor cloud, conservación de datos, obligaciones de moderación (DSA), normativa de consumo si se monetiza, y requisitos específicos de App Store / Google Play para apps de citas y contenido generado por usuarios.

### 6.6 Preparación para usuarios reales (Fase 15, ADR [0034](decisions/0034-mfa-administrativa-totp.md)–[0036](decisions/0036-privacidad-exportacion-contactos-y-eliminacion-web.md))
- **Denuncias** con categorías graves propias: suplantación, extorsión, contenido sexual sin consentimiento y explotación sexual de menores (estas dos solo las ve un supervisor; el contenido de explotación infantil no se muestra a nadie en el panel).
- **Equipo de moderación** con segundo factor (TOTP), justificación interna obligatoria en cada medida y resolución, y antigüedad y retrasos visibles en la cola (objetivos provisionales).
- **Edad:** si alguien declara una fecha de menor, esa cuenta ya no puede volver a declararla (solo eliminarla o pedir a soporte una corrección verificada). La edad sigue siendo **declarada**, no verificada.
- **Privacidad:** historial de consentimientos, «Descargar mis datos» (web), contactos de seguridad y privacidad configurables (sin inventar direcciones) y páginas públicas de privacidad, términos, normas y seguridad infantil (borradores pendientes de revisión jurídica).
- **Eliminación de la cuenta** desde la app (consecuencias explicadas y comprobante) y desde la web sin la app (`/cuenta/eliminar/`, con código al correo o al teléfono).

## 7. Fuera de alcance actual

Estudios de mercado, estrategia comercial, monetización, publicidad y captación de usuarios.
