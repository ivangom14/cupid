# Marco normativo y de tiendas (investigación Fase 8 · D1)

> **No es asesoramiento jurídico y no afirma que cupii cumpla nada.** Consulta realizada el 2026-12-19 con búsqueda web y lectura de fuentes. Todo lo marcado **sin verificar** no se ha podido leer en la fuente oficial en esta consulta (varias páginas de EUR-Lex/AEPD/Congreso no devolvieron texto legible) y debe contrastarse antes de usarlo.
> Leyenda de **tipo**: **L** obligación legal aplicable · **L-tam** depende del tamaño/naturaleza · **T** requisito de tienda · **BP** buena práctica · **DP** decisión de producto.

## 1. Resumen por bloque

| Bloque | Tipo | Qué dice la fuente | Estado de verificación | Fuente |
|---|---|---|---|---|
| LOPDGDD art. 7 | L | El consentimiento de un menor es válido a partir de **14 años**; por debajo, requiere titular de la patria potestad. cupii es **18+** por decisión de producto: el art. 7 no autoriza ni exige admitir a menores; sirve para saber que un 14–17 no es «menor sin capacidad» en términos de consentimiento, pero **cupii no los admite** (DP/T). | Verificado (BOE) | BOE-A-2018-16673 |
| RGPD art. 9 | L | Orientación sexual y otros datos de categoría especial: tratamiento prohibido salvo base del art. 9.2 (p. ej. consentimiento explícito). Ya implementado como consentimiento `sensitive_profile_data`. | Conocimiento general; **sin verificar en esta consulta** | EUR-Lex 32016R0679 |
| RGPD arts. 5, 6, 12-22, 25, 30, 32-35 | L | Minimización, limitación de conservación, bases, derechos, protección desde el diseño, registro de actividades, seguridad, brechas, EIPD. | **Sin verificar** (no se obtuvo texto) | EUR-Lex 32016R0679 |
| EIPD / listas AEPD | L-tam | La AEPD publica la lista de tratamientos que requieren EIPD (art. 35.4). Una app de citas con datos de categoría especial y perfilado a escala probablemente la requiere; **confirmar con el texto de la lista**. | **Sin verificar** (PDF ilegible/500) | aepd.es/guias |
| DSA arts. 16, 17, 18 | L (hosting) | 16: mecanismo de notificación y acción electrónico; 17: exposición de motivos al retirar/restringir/suspender; 18: informar a autoridades de sospecha de delito que amenace la vida o seguridad. | **Verificado** (EUR-Lex EN, resumen) | CELEX:32022R2065 |
| DSA art. 19 | L-tam | Las obligaciones de plataformas en línea (arts. 19-28) **no se aplican** a microempresas y pequeñas empresas (Rec. 2003/361/CE), salvo art. 24(3); se pierde 12 meses tras dejar de serlo; no aplica a VLOP. | **Verificado** | CELEX:32022R2065 |
| DSA arts. 20, 21, 23 | L-tam | 20: reclamaciones internas (≥ 6 meses, gratuito, no solo automatizado); 21: resolución extrajudicial; 23: suspensión por abuso tras advertencia. **Excluidos** para micro/pequeñas (art. 19). | Verificado | CELEX:32022R2065 |
| DSA art. 28 | L-tam | Protección de menores en plataformas accesibles a menores. Dentro de la sección 3 ⇒ excluido para micro/pequeñas según art. 19; las **directrices** de la Comisión (oct. 2025) lo desarrollan y no son vinculantes. cupii es 18+, pero con edad **solo declarada** puede haber menores: riesgo a evaluar. | Parcial | CELEX:32022R2065; EC directrices |
| DSA arts. 11, 12, 14, 24 | L | 11/12: puntos de contacto para autoridades y para usuarios; 14: condiciones claras. 24(3) se mantiene aun para micro/pequeñas. | **Sin verificar** (no leído en esta consulta) | CELEX:32022R2065 |
| LSSI (Ley 34/2002) | L | Información general del prestador, responsabilidad de intermediarios (retirada con conocimiento efectivo). | **Sin verificar** | BOE-A-2002-13758 |
| Ley orgánica de protección de menores en entornos digitales | L (futura) | Existe el **proyecto de ley 121/000052**, admitido a trámite en el Congreso (abril 2025), tramitado por urgencia; texto prevé elevar a 16 la edad mínima de registro en redes sociales y exigir verificación de edad. **No se confirmó aprobación ni texto final**. | Estado: **sin verificar** (consultar la ficha en congreso.es) | Min. Justicia; Congreso |
| Directrices art. 28 DSA | BP / referencia de supervisión | Publicadas por la Comisión (14-jul-2025 con prototipo de app; versión final oct-2025). Distinguen estimación y verificación de edad; la **autodeclaración no se considera suficiente**; no vinculantes pero se usarán para evaluar cumplimiento. | Verificado vía fuentes secundarias + EC | digital-strategy.ec.europa.eu |
| Recomendación (UE) 2026/1035 | BP | Marco común para tecnologías de verificación de edad (adoptada 29-abr-2026 según prensa). | Verificar texto en el DOUE | boe.es/doue/2026/1035 |

## 2. Tiendas

| Tienda | Requisito | Tipo | Verificado |
|---|---|---|---|
| Apple 1.2 | UGC: método de filtrado de material objetable, mecanismo de **denuncia con respuesta puntual**, **bloqueo** de usuarios abusivos, **contacto publicado**. Responsabilidad de retirar contenido infractor. | T | Sí (texto literal) |
| Apple 5.1.1(v) | Si la app crea cuentas, debe ofrecer **eliminación de cuenta dentro de la app**. | T | Sí |
| Apple 4.3(b) | Las apps de citas son categoría saturada: solo se aceptan nuevas si aportan una experiencia significativamente diferente. | T | Sí |
| Apple 1.1.4 | Apps de «ligue» que faciliten pornografía/prostitución/trata: rechazo. | T | Sí |
| Apple 2.3.6 | Clasificación de edad respondida con honestidad. | T | Sí |
| Google Play UGC | Aceptación de términos antes de subir UGC, moderación continua, denuncia en la app; bloqueo en interacción 1:1. | T | Sí |
| Google Play cuenta | Eliminación dentro de la app (puede enlazar a web) **y** enlace web de eliminación válido; informar de datos retenidos; formulario Data safety. | T | Sí |
| Google Play Child Safety Standards | Apps Social/Dating: autocertificación en Play Console, **contacto de seguridad infantil**, recurso web público sobre CSAE, proceso para reportar CSAM confirmado (NCMEC en la fuente) conforme a la ley aplicable. | T | Sí (resumen de búsqueda; releer la página oficial 14747720) |
| Google Play dating | Función «Restrict Minor Access» de Play Console para apps de citas. | T | Parcial (vista previa jul-2026) |

## 3. Aplicación a cupii (hipótesis a validar)

| Asunto | Lectura provisional | Tipo |
|---|---|---|
| ¿Es «plataforma en línea» DSA? | Perfiles y fotos visibles a otros usuarios apuntan a alojamiento y difusión; si la difusión es solo a un destinatario concreto (match), su calificación es discutible. **Jurídico.** | L-tam |
| ¿Micro/pequeña empresa? | Si lo es, arts. 20, 21, 23, 28 no aplican, pero 16-18 (hosting) sí. Aun así, la tienda y la buena práctica piden apelación y trazabilidad: ADR 0022 ya las implementa. | L-tam / DP |
| Plazos de respuesta a denuncias | DSA art. 16 pide «oportuna»; **no hay plazo numérico verificado**. Apple pide «timely». Objetivos internos = **DP**. | T/DP |
| Conservación de evidencias | Debe justificarse y minimizarse (RGPD art. 5): sin verificar plazos; decisión de producto con revisión jurídica. | L/DP |
| Contenido ilegal grave (CSAM, amenazas a la vida) | Art. 18 DSA y procedimiento ante autoridades; **procedimiento restringido** ya previsto para `underage`. Definir contacto con fuerzas de seguridad y requerimientos. | L / T |

## 4. Asuntos para asesoramiento jurídico

1. Calificación de cupii bajo el DSA (hosting/plataforma/tamaño) y punto de contacto (arts. 11-12).
2. Base y texto del consentimiento art. 9 y de la política de privacidad; EIPD obligatoria; registro de actividades; encargados (almacenamiento, correo).
3. Plazos de conservación de denuncias, evidencias, auditoría y registros de bloqueo tras eliminación de cuenta.
4. Edad: suficiencia de la autodeclaración (directrices art. 28; ley en trámite); obligaciones si se detecta un menor.
5. Procedimiento ante contenido ilegal/CSAM, requerimientos judiciales y notificación art. 18.
6. Términos y condiciones, normas de la comunidad, exposición de motivos (art. 17) y apelaciones.
7. Representante legal/establecimiento, LSSI, consumo.
8. Transferencias internacionales si algún proveedor está fuera del EEE.

## 5. Fuentes consultadas (2026-12-19)

- Reglamento (UE) 2022/2065 (DSA): https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32022R2065 (arts. 16-21, 23 leídos; resto sin verificar)
- LOPDGDD, BOE-A-2018-16673: https://www.boe.es/buscar/act.php?id=BOE-A-2018-16673 (art. 7)
- Ministerio de Justicia, tramitación de la LO de menores en entornos digitales: https://www.mjusticia.gob.es/es/institucional/gabinete-comunicacion/noticias-ministerio/100925-tramitacion-lo-proteccion-menores-entornos
- Congreso, expediente 121/000052 (dosier no legible; consultar ficha)
- Comisión Europea, verificación de edad: https://digital-strategy.ec.europa.eu/en/policies/eu-age-verification
- Comisión, directrices y prototipo: https://digital-strategy.ec.europa.eu/es/news/commission-presents-guidelines-and-age-verification-app-prototype-safer-online-space-children
- AEPD, art. 28 DSA: https://www.aepd.es/prensa-y-comunicacion/blog/descifrar-articulo-28-dsa-garantia-edad-y-diseno-servicios-plataformas
- Apple App Store Review Guidelines: https://developer.apple.com/app-store/review/guidelines/ (parcial: primeros 100 000 caracteres)
- Google Play, eliminación de cuenta: https://support.google.com/googleplay/android-developer/answer/13327111
- Google Play, UGC: https://support.google.com/googleplay/android-developer/answer/9876937
- Google Play, Child Safety Standards: https://support.google.com/googleplay/android-developer/answer/14747720
- No leídos con éxito: RGPD en EUR-Lex, lista EIPD y guía de la AEPD, LSSI.
