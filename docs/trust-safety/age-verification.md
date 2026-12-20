# Verificación de edad: alternativas futuras (estudio, sin recomendación de contratación)

Estado actual de cupii: edad **declarada** 18+, no verificada (CLAUDE.md). Este documento solo describe opciones; **no recomienda contratar nada ni usar biometría**. Consulta: 2026-12-19. Marco: ver [regulatory.md](regulatory.md).

## Contexto verificado
- Las directrices de la Comisión sobre el art. 28 DSA (jul/oct 2025) no consideran suficiente la autodeclaración y señalan la solución europea y la cartera EUDI como referencias; no son vinculantes.
- La Comisión declara (15-abr-2026) lista para personalizar su solución de verificación de edad: permite probar «mayor de 18» sin revelar otros datos; comparte especificaciones con las carteras EUDI, previstas por Estado miembro a finales de 2026 (fuente: digital-strategy.ec.europa.eu/en/policies/eu-age-verification). Que exista no implica obligación para cupii.
- Recomendación (UE) 2026/1035 sobre marco común: **sin verificar** el texto.
- Proyecto de ley orgánica español (121/000052) con verificación de edad: estado **sin verificar**.

## Alternativas

| Opción | Cómo funciona | Privacidad | Fraude / elusión | Integración | Coste |
|---|---|---|---|---|---|
| Autodeclaración (actual) | Fecha de nacimiento en el registro | Mínima | Alta (trivial) | Hecha | 0 |
| Prueba de edad por app/cartera de la UE (EUDI / app de verificación) | Atributo «mayor de 18» firmado por emisor; la app solo recibe la prueba | Alta (divulgación selectiva; anonimidad según diseño, sin verificar unlinkability) | Depende del emisor; menor | Verificar presentación, validar firma/lista de confianza, guardar solo resultado+fecha | Sin dato oficial |
| Acreditación de mayoría de edad / doble anonimato (modelo CNIL/ AEPD-style) | Un tercero emite prueba sin saber el servicio; el servicio no ve identidad | Alta | Medio | Protocolo estándar de emisor/relying party | Sin dato oficial |
| Proveedores especializados (genérico) | Documento, banca, operador móvil, etc. vía API | Media: el proveedor trata datos; exigir minimización y encargo RGPD | Medio | SDK/redirección, webhook con resultado | Sin dato oficial |
| Estimación facial / biometría | Fuera de alcance: **no se recomienda** (art. 9 RGPD, sesgos, EIPD reforzada) | Baja | — | — | — |

## Principios si se adopta
1. **Minimizar**: guardar solo `ageVerifiedAt`, método y resultado, nunca el documento ni la prueba bruta.
2. **Conservación mínima** y borrado con la cuenta; evitar vinculabilidad entre servicios.
3. Verificación en el servidor; el cliente no es fiable. Control de reintentos y reutilización de pruebas (fraude).
4. Alternativa para quien no pueda usar un método (accesibilidad/no discriminación).
5. EIPD previa y asesoramiento jurídico (ver regulatory.md §4).
6. Mantener «declarada ≠ verificada» en la UI hasta que exista un procedimiento aprobado.

## Riesgos
Falsos negativos/positivos, exclusión de personas sin documento, dependencia de un proveedor, ampliación de datos personales, y expectativa legal futura (ley española, directrices) aún incierta.
