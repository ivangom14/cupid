# Requisitos de App Store y Google Play para cupii

> **No es asesoramiento jurídico. Cumplir esta lista no garantiza la aprobación** de Apple ni de Google, ni el cumplimiento legal. Las tiendas cambian sus políticas: releer las fuentes antes de cada envío. Marco legal (RGPD, DSA, etc.) en [regulatory.md](regulatory.md); este documento solo trata requisitos de tienda.
> **Fecha de consulta: 2026-12-31**, solo páginas oficiales.

## 0. Alcance y cómo leer

Supuestos: app de citas solo 18+, España/UE; perfiles, fotos y chat de texto 1:1 entre matches; «Cupidos» que votan si dos personas encajan; sin anuncios, pagos ni SDK de analítica; push desactivado; frases LLM desactivadas; accesos visibles por correo y teléfono (Apple/Google ocultos).

Nivel de verificación:

| Marca | Significado |
|---|---|
| **V** | Página oficial leída hoy y texto reproducido literalmente (citas de las App Review Guidelines). |
| **R** | Página oficial leída hoy a través de un extractor que **resume**: releer el original antes de declarar nada. |
| **B** | Solo visto en resultados de búsqueda (fragmentos): **no confirmado en la fuente**. |
| **SV** | **Sin verificar**. |

La columna de implementación parte de `CLAUDE.md` y de una búsqueda superficial del código; **no es una auditoría**. «Ver auditoría» = no comprobado.

### Edad: declarar no es verificar

- **Declarada** (cupii hoy): fecha de nacimiento que escribe la persona. No prueba nada.
- **Señal de la tienda** (Apple Declared Age Range, Google Play Age Signals): rango de edad que facilita la tienda, con o sin comprobación según el método y la región. No equivale a que cupii haya verificado la edad.
- **Verificada**: comprobación con un método fiable (documento, identidad digital, etc.). cupii **no** la tiene y no debe afirmarlo.

## 1. Apple — App Review Guidelines

Fuente: <https://developer.apple.com/app-store/review/guidelines/> (la fecha de última revisión de las guías no se pudo leer: SV).

### 1.1 Contenido y UGC

| § | Exigencia | Relevancia para cupii | Ver. |
|---|---|---|---|
| 1.1.4 | Prohíbe material sexual explícito, incluidas apps «hookup» y otras que puedan contener pornografía o facilitar prostitución o trata. | Normas, moderación y fichas sin contenido sexual; no presentarse como app de encuentros sexuales. | V |
| 1.2 | Las apps con UGC deben incluir: **filtrado** de material objetable antes de publicarse; **denuncia** de contenido ofensivo **con respuesta oportuna**; **bloqueo** de usuarios abusivos; **contacto publicado**. El desarrollador debe retirar el contenido infractor; los incumplimientos graves o reiterados permiten la retirada inmediata. | Ver desglose abajo. | V |
| 1.2.1 | «Creator content». Su apartado (a) pide identificar contenido que supere la clasificación y restringir por edad verificada **o declarada**. | **No parece aplicable**: cupii no tiene comunidad de «creadores» que publiquen experiencias. Interpretación propia. | V |

Desglose de 1.2:

| Elemento | cupii | Hueco |
|---|---|---|
| Filtrado | Fotos: `pre_review` obligatorio en staging/producción (ADR 0023). Texto (bio, ocupación, chat): no se localizó filtro en una búsqueda superficial → ver auditoría. | «Método de filtrado» para **texto**; capacidad humana real para revisar fotos. |
| Denuncia | Denuncias de perfil, foto y mensaje, con cola de moderación (ADR 0022). | «Respuesta oportuna»: la guía **no fija plazo**. Falta objetivo interno, guardia y comunicación. |
| Bloqueo | Bloqueo transversal (ADR 0021). | Comprobar que es accesible desde perfil, recomendación y chat. |
| Contacto | La pantalla de cuenta deshabilitada menciona «soporte» sin dar un dato de contacto (búsqueda superficial). | Publicar contacto real en la app y en la ficha. |

**Riesgo específico — votos de Cupido.** 1.2 dice que no tienen cabida las apps cuyo uso principal sea, entre otros, la cosificación de personas reales (**«such as "hot-or-not" voting»**) o el chat aleatorio o anónimo. Los Cupidos votan sobre parejas de personas reales: un revisor podría asimilarlo. Mitigaciones que ya existen y conviene explicar en las notas de revisión: se vota **encaje de una pareja**, no atractivo; el voto es binario y privado; nadie ve votos, contadores ni rechazos; no hay ranking de atractivo. Consentimiento o exclusión de quien es evaluado: ver auditoría. La aceptación **no está asegurada**.

### 1.2 Categoría saturada y clasificación

- **4.3(b)** (V): citas es una categoría ya muy poblada; Apple no acepta envíos nuevos salvo que ofrezcan una experiencia **significativamente diferente o mejorada**, y puede retirar las que no se actualicen o no atraigan usuarios. Para cupii: explicar el modelo Cupido en notas de revisión, capturas y descripción, y que se pueda probar de extremo a extremo.
- **2.3.6** (V): responder el cuestionario de edad con honestidad.
- **Clasificación 2025** (verificado):
  - Niveles 4+, 9+, **13+, 16+, 18+** ([noticia 2025-07-24](https://developer.apple.com/news/?id=ks775ehf), R). Cuestionario nuevo exigido desde el 2026-01-31 para poder enviar actualizaciones ([próximos requisitos](https://developer.apple.com/news/upcoming-requirements/), R).
  - [Valores y definiciones](https://developer.apple.com/help/app-store-connect/reference/app-information/age-ratings-values-and-definitions/) (R, página leída solo en parte): **«Dating and Relationships»** (conectar personas reales: perfiles, emparejamiento, presentaciones) figura en **18+** cuando es frecuente. UGC y mensajería son capacidades que hay que declarar.
  - [Ajustar la clasificación](https://developer.apple.com/help/app-store-connect/manage-app-information/set-an-app-age-rating) (R): permite **forzar 18+**; obligatorio si el EULA fija una edad mínima superior a la calculada.
  - Una noticia posterior sobre declarar «social media» en el cuestionario (desde julio 2026): **B**.

### 1.3 Información, revisión y privacidad

- **1.5** (V): forma fácil de contacto en la app y en la URL de soporte.
- **2.1(a)** (V): versión final, sin textos provisionales ni URL vacías; backend encendido y **cuenta de demostración** en las notas. Un modo demo integrado solo con aprobación previa (cupii no tiene demo: ADR 0032). Los textos legales «borrador» actuales **bloquearían** este punto.
- **5.1.1(i)** (V): enlace a la política de privacidad en App Store Connect **y dentro de la app**; debe decir qué datos, cómo y para qué; confirmar que los terceros dan igual protección; explicar conservación, borrado, retirada del consentimiento y cómo pedir la eliminación.
- **5.1.1(ii)** (V): consentimiento para recoger datos y forma sencilla de retirarlo; textos de permisos claros. Quien use interés legítimo del RGPD debe cumplir toda la norma.
- **5.1.1(iii)-(iv)** (V): minimización; respetar permisos; usar el selector de fotos del sistema cuando sea posible.
- **5.1.1(ix)** (V): las apps de sectores muy regulados **o que requieran información sensible** deben publicarlas entidades legales, no desarrolladores individuales. cupii trata datos que revelan orientación sexual: **recomendado publicar como organización** (lectura prudente; la aplicación concreta la decide Apple).
- **5.1.2(i)** (V): no compartir datos personales sin permiso; **informar y obtener permiso explícito antes de compartirlos con IA de terceros**. Si se activa `LLM_ENABLED` con un proveedor externo (nombre de pila, bio, ocupación, intereses de **otras dos personas**), hace falta divulgación y consentimiento previo, además de actualizar política y etiquetas. Hoy desactivado.
- **5.1.2(i)** también: no exigir activar notificaciones, ubicación o seguimiento para usar la app; ATT solo si hay seguimiento (hoy no lo hay).

### 1.4 Eliminación de cuenta — 5.1.1(v)

Guía (V) y página [Offering account deletion in your app](https://developer.apple.com/support/offering-account-deletion-in-your-app/) (R):

- Iniciable **dentro de la app** y fácil de encontrar (ajustes de cuenta).
- Borra el registro y los datos asociados que no haya obligación legal de conservar, **incluido el UGC compartido con otros** (fotos, textos). Desactivar no basta.
- Si se termina en web, enlace **directo** a la página. Informar de plazos, de qué se conserva y confirmar al finalizar.
- Se puede reautenticar o confirmar con un código, sin poner trabas; no exigir llamada, correo o soporte.
- Con Sign in with Apple: revocar tokens con la API REST y tratar las notificaciones servidor a servidor.

cupii: eliminación en la app existente. Revisar en auditoría: borrado de fotos y ficheros, destino de los mensajes en conversaciones ajenas, denuncias, auditoría y el HMAC antievasión (ADR 0028), y que todo quede **declarado** en la política. La web de eliminación la exige Google (§3.3), no Apple.

### 1.5 Inicio de sesión — 4.8

(V) Si se usa un login de terceros o social para la cuenta principal, hay que ofrecer otro equivalente que limite los datos a nombre y correo, permita ocultar el correo y no recoja interacciones con fines publicitarios sin consentimiento. **No se exige** si la app usa **exclusivamente** su propio sistema de cuentas.

- Hoy (solo correo y teléfono propios; Apple/Google ocultos): **4.8 no se activa**.
- Si se hace visible Google: se activa; Sign in with Apple es la vía habitual para cumplirlo, con revocación de tokens al eliminar la cuenta.
- El código oculto no debe poder activarse sin revisión, y la ficha no debe mencionarlo.

### 1.6 Etiquetas de privacidad (App Privacy)

Fuente: <https://developer.apple.com/app-store/app-privacy-details/> (R). «Recoger» = transmitir fuera del dispositivo con acceso más allá de lo necesario para atender la petición. Exige **URL de política de privacidad**; la URL de «privacy choices» es opcional.

Borrador a validar contra la app compilada (no es la declaración final):

| Tipo de Apple | cupii |
|---|---|
| Contact Info: nombre, correo, teléfono | Sí |
| **Sensitive Info**: orientación sexual | Sí (derivada de género + «busco pareja») |
| Location (Coarse / Precise) | Ver auditoría (qué se envía al servidor y con qué precisión) |
| User Content: fotos, mensajes, otro contenido (bio, denuncias) | Sí |
| Identifiers: User ID; Device ID o token push | User ID sí; dispositivo: ver auditoría |
| Usage Data / Diagnostics | Ver auditoría (incluidos SDK de Expo) |
| Tracking | No, mientras no haya publicidad ni intercambio con *data brokers* |

Además, razones aprobadas para las «required reason APIs» y compilación con Xcode 26 / SDK iOS 26 o posterior desde el 2026-04-28 ([próximos requisitos](https://developer.apple.com/news/upcoming-requirements/), R).

### 1.7 Declared Age Range API y leyes de tiendas en EE. UU.

- La API devuelve una **categoría de edad** (menor de 13, 13-15, 16-17, 18 o más), no la fecha de nacimiento, e indica el método de garantía ([noticia 2025-11-04](https://developer.apple.com/news/?id=2ezb6jhj), R). La [documentación de la API](https://developer.apple.com/documentation/declaredagerange) no se pudo leer (SV).
- Apple vincula esta API y la Significant Change API a **Texas** (cuentas nuevas desde 2026-01-01, misma noticia) y a **Utah** (2026-05-06), **Luisiana** (2026-07-01) y **Brasil** ([noticia 2026-02-24](https://developer.apple.com/news/?id=f5zj08ey), R). En Australia, Singapur y Brasil Apple bloquea la descarga de apps 18+ sin mayoría de edad confirmada, y advierte de que el desarrollador puede tener obligaciones propias.
- **España/UE:** ninguna fuente de Apple consultada impone usar la API. Si se distribuye en esos territorios, hay que reevaluar. La situación judicial o las fechas vigentes de las leyes estatales: **SV** (fuentes de terceros discrepan).
- Recomendación (no requisito): **limitar la distribución a España/UE** en el lanzamiento y evaluar la API como señal adicional.

### 1.8 DSA: estado de «trader» (UE)

Sin estado de comerciante declarado y verificado, Apple retira la app del App Store en la UE desde el 2025-02-17 y no admite actualizaciones ([próximos requisitos](https://developer.apple.com/news/upcoming-requirements/), R). La autoevaluación de si se es «trader» es del titular; los datos de contacto se publican.

## 2. Google Play — contenido, menores y seguridad infantil

### 2.1 Contenido generado por usuarios

Fuente: <https://support.google.com/googleplay/android-developer/answer/9876937> (R).

- Aceptar **términos o política de uso antes** de publicar o subir contenido. cupii: aceptación de condiciones y privacidad en el alta (textos **provisionales**, versión `2026-12-dev`).
- Los términos deben **definir y prohibir** contenido y conductas objetables.
- Moderación continua y proporcionada, con **denuncia y bloqueo** de contenido y usuarios dentro de la app.
- Contacto 1:1 (chat): **bloqueo en la app** obligatorio.
- Contenido sexual solo incidental, oculto por defecto; declarar el UGC correctamente en el cuestionario de clasificación.
- No permitir acoso, amenazas ni contenido para ridiculizar a personas; atender las reclamaciones.

### 2.2 Contenido sexual

Fuente: <https://support.google.com/googleplay/android-developer/answer/9878810> (R). Prohíbe pornografía y contenido de gratificación sexual, la solicitación de actos sexuales a cambio de pago (incluido «sugar dating»), el contenido sexual no consentido (también *deepfakes*) y términos explícitos en la ficha. Aplica a normas, moderación de fotos, capturas y descripción.

### 2.3 Apps de citas: restringir menores

Fuentes: [Age-Restricted Content and Functionality](https://support.google.com/googleplay/android-developer/answer/16302250) (R), [funciones de citas incidentales](https://support.google.com/googleplay/android-developer/answer/16838200) (R), [Target audience and content](https://support.google.com/googleplay/android-developer/answer/9867159) (R).

- Las apps cuya función principal es **emparejar o citas deben usar «Restrict Minor Access»** en Play Console.
- Configuración: **Target audience and content** → **18 y más como único grupo** → marcar la restricción en la misma pantalla. Antes hay que declarar anuncios, acceso a la app y política de privacidad.
- Efecto: quienes Google determine menores no pueden buscarla, descargarla ni comprar. Quien ya la tenga instalada puede seguir usándola: **la restricción de la tienda no sustituye al control de edad en el backend** ni verifica la edad.
- La excepción para citas «incidentales» **no aplica** a cupii.
- El anuncio inicial es de [30-10-2025](https://support.google.com/googleplay/android-developer/answer/16550159) (B).

### 2.4 Child Safety Standards (CSAE)

Fuente: <https://support.google.com/googleplay/android-developer/answer/14747720> (R). Aplica a apps de las categorías **Social o Dating** (y de chat anónimo o aleatorio), **haya o no menores**.

1. **Normas publicadas** contra la explotación y el abuso sexual infantil: recurso **web** accesible globalmente, que cargue, que mencione CSAE y **el nombre de la app o del desarrollador** tal como aparece en Play; enlace en Play Console.
2. **Mecanismo en la app** para enviar comentarios, preocupaciones o denuncias sin salir de ella (autocertificado).
3. **Actuar ante CSAM** al tener conocimiento efectivo, según las normas y la ley aplicable (incluida su retirada).
4. Cumplir las leyes de protección infantil.
5. **Punto de contacto de seguridad infantil** (persona designada en Play Console) capaz de explicar prácticas y cumplimiento.
6. **Autocertificación** en Play Console.

No se pudo confirmar en esta lectura la mención a NCMEC ni a una autoridad concreta: definir con asesoramiento jurídico a quién se reporta en España (SV). El incumplimiento puede acarrear medidas de Google.

### 2.5 Play Age Signals API

Fuentes: [visión general y términos](https://developer.android.com/google/play/age-signals/overview), [solicitud](https://developer.android.com/google/play/age-signals/request-age-signals), [respuestas](https://developer.android.com/google/play/age-signals/understand-age-signals-responses) (R).

- Sigue rotulada **beta** (biblioteca `0.0.6`). Devuelve rangos (0-12, 13-15, 16-17, 18+) y el origen de la señal (`TIER_A` incluye edad aportada por el usuario, **no necesariamente confirmada**).
- El reparto es obligatorio en regiones con leyes específicas; en el resto depende de la elección de la persona, que puede no compartir nada.
- Términos: solo para ofrecer experiencias apropiadas a la edad conforme a la ley; **prohibido** usarla para publicidad, perfilado o analítica.
- Calendario mundial (respuestas para todos los usuarios antes del 2026-12-11): **B**, sin confirmar.
- Para España no se encontró obligación de integrarla (SV de forma exhaustiva). Opcional como señal adicional; no convierte la edad en «verificada» por sí sola.

### 2.6 Público objetivo, Familias y clasificación

- Público objetivo: **solo 18+** (§2.3). La política de **Familias no aplica** al no dirigirse a menores; no marcar grupos infantiles ni usar recursos atractivos para niños en la ficha.
- **Clasificación IARC** ([ayuda](https://support.google.com/googleplay/android-developer/answer/9898843), B): cuestionario obligatorio, honesto sobre UGC e interacción social, y repetido si cambian las funciones. Las apps sin clasificación no se admiten ([anuncio 2026-07-15](https://support.google.com/googleplay/android-developer/answer/17134731), R). La clasificación resultante la asignan las entidades IARC: no prometer un valor.

## 3. Google Play — datos, cuenta y revisión

### 3.1 Data safety

Fuente: <https://support.google.com/googleplay/android-developer/answer/10787469> (R).

- Obligatorio en pistas cerrada, abierta y producción (exentas las apps solo en prueba interna). Requiere **política de privacidad**.
- «Recoger» incluye lo que envían SDK de terceros; «compartir» excluye, en general, a proveedores que procesan solo por cuenta del desarrollador. Lo efímero se declara en el formulario.
- **Orientación sexual** es un tipo de dato propio; identidad de género y fecha de nacimiento van en «Other info».
- Declarar cifrado en tránsito, si cada dato es obligatorio u opcional y si se puede pedir el borrado.
- El formulario es único por paquete y debe coincidir con la realidad; una declaración inexacta puede bloquear actualizaciones o retirar la app.

### 3.2 Datos de usuario e IA de terceros

El anuncio de julio de 2026 aclara que los requisitos de User Data **también cubren integraciones de IA de terceros** (R). Afecta a las frases LLM si se activan.

### 3.3 Eliminación de cuenta

Fuente: <https://support.google.com/googleplay/android-developer/answer/13327111> (R).

- Ruta **visible en la app** (ajustes) **y** un **enlace web** donde pedir la eliminación **sin reinstalar**.
- La página debe funcionar, mostrar el **nombre de la app o del desarrollador** de la ficha y dar la opción de forma destacada, explicando pasos adicionales.
- Se borran la cuenta y los datos asociados (incluidos los declarados en Data safety), también en proveedores. Lo conservado (seguridad, fraude, obligación legal) se **declara**, p. ej. en la política de privacidad.
- Se rellenan las preguntas de borrado de Data safety con el enlace.

cupii: la web **se está añadiendo; URL y dominio sin definir**. Para quien ya no tiene la app necesita probar la titularidad (correo o teléfono) sin enumerar cuentas. Bloquea la publicación hasta estar desplegada en HTTPS.

### 3.4 Acceso para revisión

Fuente: <https://support.google.com/googleplay/android-developer/answer/15748846> (R).

- Credenciales **reutilizables, siempre disponibles, válidas desde cualquier lugar** y con instrucciones en inglés.
- Si hay códigos de un solo uso (SMS), dar credenciales que **no dependan de ellos**.
- Para cupii: cuentas `*full@example.com` con contraseña (ADR 0032) **no habilitadas en producción** y en cohorte cerrada. Hace falta decidir cómo accede el revisor (entorno de revisión, o excepción aprobada en ADR) con al menos **dos perfiles con match** y rol Cupido con parejas que evaluar. No relajar las guardas sin decisión del propietario. Lo mismo vale para Apple 2.1(a).

### 3.5 Cuenta de desarrollador y publicación

- Cuentas **personales** creadas tras el 2023-11-13: prueba cerrada con **12 testers durante 14 días seguidos** antes de producción ([fuente](https://support.google.com/googleplay/android-developer/answer/14151465), R).
- Cuenta de **organización**: exige número **D-U-N-S**, web y teléfono público ([fuente](https://support.google.com/googleplay/android-developer/answer/13628312), R). No se confirmó si Google obliga a las apps de citas a usar cuenta de organización (SV).
- Estado de comerciante (*trader*) donde se requiera (misma fuente, R).
- Nivel de API objetivo vigente (plazo anual 2026-08-31, anuncio de julio, R) y registro de la app para la verificación de desarrolladores Android (R).

## 4. Matriz

Estados: **Hecho** (según documentación del repo, sin auditar aquí) · **Parcial** · **Falta** · **Ver auditoría** · **Declaración** (la hace el titular en la consola) · **N/A**.

| Requisito | Apple | Google Play | Implementación cupii | Estado | Pendiente |
|---|---|---|---|---|---|
| Filtrado de contenido | 1.2 | UGC 9876937 | Fotos `pre_review`; texto: ver auditoría | Parcial | Filtro o revisión de texto |
| Denuncia y respuesta oportuna | 1.2 | UGC | ADR 0022 + `mod-2` (ADR 0035): categorías graves, objetivos `sla-1` provisionales y «retrasado» en la cola | Parcial | Aprobar objetivos, equipo y guardias |
| Bloqueo | 1.2 | UGC (chat 1:1) | ADR 0021 | Hecho | Probar en dispositivo |
| Retirada de contenido y sanciones | 1.2 | UGC | ADR 0022; justificación interna obligatoria; MFA TOTP (ADR 0034) | Hecho (automatizado) | Operación real; alojamiento del panel en producción |
| Contacto publicado | 1.2, 1.5 | UGC / ficha | Contactos configurables (`CONTACT_*`) mostrados en la app y en las páginas públicas; producción no arranca sin ellos | Implementado; **faltan las direcciones** | El propietario aporta correo de seguridad, privacidad y seguridad infantil, y URL de soporte |
| Aceptar términos antes de publicar | 1.2 (normas propias) | UGC | Alta con aceptación | Parcial | Textos definitivos con prohibiciones |
| Sin contenido sexual/prostitución | 1.1.4 | 9878810 | Moderación; normas provisionales | Parcial | Normas y criterios de moderación |
| No «hot-or-not» | 1.2 | — | Voto de pareja, privado | Riesgo | Notas de revisión |
| Diferenciación | 4.3(b) | — | Modelo Cupido | Riesgo | Explicarlo en ficha y notas |
| Clasificación de edad | 2.3.6 (18+) | IARC | — | Declaración | Cuestionarios; forzar 18+ en Apple |
| Solo adultos en la tienda | Clasificación 18+ | Restrict Minor Access | — | Declaración | Activar ambas |
| Control de edad propio | EULA/18+ | 18+ | Edad declarada en servidor | Parcial | No es verificación; procedimiento ante menores |
| API de señales de edad | Declared Age Range (según territorio) | Age Signals (beta) | No integrada | N/A (España, a revisar) | Decidir territorios |
| CSAE publicado y contacto | 1.2 (general) | 14747720 | Borrador `/legal/seguridad-infantil/`; categoría `child_sexual_exploitation` restringida con evidencia retenida; procedimiento en [procedures.md](procedures.md) | Parcial | Contacto real, revisión jurídica, comunicación a autoridades, autocertificación |
| Eliminación en la app | 5.1.1(v) | 13327111 | Existe | Hecho | Auditar alcance del borrado |
| Eliminación por web | Enlace solo si se completa allí | Obligatoria | `/cuenta/eliminar/` con código por correo o SMS y recibo (ADR 0036); E2E real en navegador local | Implementado | Dominio HTTPS público, SMTP/SMS reales, URL en Play Console |
| Política de privacidad (web y app) | 5.1.1(i) | Data safety | Borrador completo en `/legal/privacidad/` con campos `[PENDIENTE]`, enlazado desde la app | Parcial | Revisión jurídica, datos del responsable, URL definitiva |
| Consentimiento y retirada | 5.1.1(ii) | User Data | `sensitive_profile_data` | Parcial | Revisión jurídica |
| Etiquetas / Data safety | App Privacy | 10787469 | — | Declaración | Inventario de datos y SDK |
| IA de terceros | 5.1.2(i) | User Data | LLM desactivado | N/A hoy | Consentimiento previo si se activa |
| Login de terceros | 4.8 | — | Ocultos | N/A hoy | Reevaluar si se muestran |
| Cuenta de revisión | 2.1(a) | 15748846 | Cuentas de prueba no válidas en producción | Falta | Estrategia de acceso |
| Comerciante DSA | Obligatorio en UE | Donde se requiera | — | Declaración | Datos legales |
| Publicador | 5.1.1(ix): entidad legal recomendada | D-U-N-S si organización | — | Declaración | Decidir entidad |
| Push | Permiso no obligatorio para usar la app (5.1.2) | — | Desactivado | N/A hoy | Probar antes de anunciarlo |

## 5. Pendientes por tipo

### 5.1 Técnicos

- Página web de eliminación de cuenta (backend y verificación sin enumeración), en HTTPS con dominio propio.
- Método de filtrado de texto de perfil y chat (o justificar el control alternativo).
- Auditar el borrado completo (ficheros, mensajes, copias, proveedores) y la retención.
- Acceso de revisión para las tiendas sin debilitar las guardas de producción.
- Inventario de datos y SDK de la compilación final (etiquetas, Data safety, *required reason APIs*).
- Compilación con SDK/API objetivo vigentes.
- Decidir sobre Declared Age Range / Age Signals según territorios.

### 5.2 De interfaz

- Contacto de soporte visible (también con la cuenta suspendida o deshabilitada).
- Enlaces a privacidad, condiciones, normas y estándares CSAE dentro de la app.
- Denuncia y bloqueo accesibles desde cada superficie con contenido ajeno; opción de motivo relativo a menores.
- Eliminación de cuenta fácil de encontrar, con plazos y datos retenidos.
- Consentimiento previo antes de activar frases de un proveedor externo.
- Retirar rótulos «borrador»/textos provisionales solo tras la revisión jurídica.

### 5.3 Documentales

- Política de privacidad, condiciones y normas de la comunidad definitivas.
- Estándares CSAE publicados en web.
- Notas de revisión en inglés: modelo Cupido, diferencias con «hot-or-not», moderación, acceso.
- Ficha y capturas sin contenido sexual, sin personas reales sin permiso y sin prometer verificación de edad.

### 5.4 Operativos

- Personas y horario de moderación; objetivos de respuesta; escalado urgente.
- Procedimiento CSAM y menores detectados, con reporte a autoridades.
- Punto de contacto de seguridad infantil con buzón atendido.
- Atención de solicitudes de eliminación y de derechos.
- Prueba cerrada de 12 testers/14 días si la cuenta es personal.

### 5.5 Declaraciones del titular de la cuenta de desarrollador

- Tipo de cuenta, identidad legal, D-U-N-S si procede; estado de comerciante (Apple y Google).
- Cuestionario de edad de Apple (con 18+) y clasificación IARC.
- Público objetivo 18+ y «Restrict Minor Access»; declaración de sin anuncios.
- Autocertificación CSAE y contacto designado.
- App Privacy y Data safety (con enlace de eliminación).
- Credenciales de revisión; cumplimiento de exportación por cifrado (SV); territorios de distribución.

## 6. Sin verificar

- Fecha de última revisión de las App Review Guidelines y el tramo final de esa página.
- Documentación de la Declared Age Range API (no legible) y estado vigente de las leyes estatales de EE. UU.
- Calendario de despliegue mundial de Play Age Signals.
- Cambio de Apple sobre «social media» en el cuestionario (julio 2026).
- Texto completo del cuestionario IARC y su resultado para cupii.
- Destinatario concreto de los reportes de CSAM según la política de Google y la ley española.
- Si Google exige cuenta de organización para apps de citas.
- Cumplimiento de exportación (cifrado): no consultado.
- Los resúmenes marcados **R** y los fragmentos **B** deben contrastarse con el original antes de firmar declaraciones.
