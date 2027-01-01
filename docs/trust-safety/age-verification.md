# Verificación de edad: estado, alternativas y propuesta

> Estudio y **recomendación**, no una decisión ni una contratación. **No se usa biometría.** Consulta inicial 2026-12-19 (marco: [regulatory.md](regulatory.md)); requisitos de tiendas: [store-requirements.md](store-requirements.md) (2026-12-31).

## Estado actual de cupii
- Edad **declarada** 18+, **no verificada** (`ageStatus = verified` no se usa). Validada solo en el servidor con la fecha UTC; la fecha no se puede cambiar desde la app; la edad pública no expone la fecha.
- **Fase 15:** un intento de declarar menos de 18 años **bloquea nuevas declaraciones** de la cuenta (`403 age_declaration_locked`; solo puede eliminarse). Las correcciones de errores las hace soporte con una CLI auditada (`make identity-correct-birth-date`); si la fecha corregida es de un menor, la cuenta se deshabilita.
- Riesgo residual: otra cuenta con otro correo o teléfono lo elude.
- Procedimiento ante menores: [procedures.md §4](procedures.md).

## Contexto verificado
- Las directrices de la Comisión sobre el art. 28 DSA (2025) no consideran suficiente la autodeclaración y citan la solución europea y la cartera EUDI como referencias; no son vinculantes.
- La Comisión declara (15-abr-2026) lista para personalizar su solución de verificación de edad («mayor de 18» sin revelar otros datos), con especificaciones comunes con las carteras EUDI, previstas por Estado miembro a finales de 2026.
- Recomendación (UE) 2026/1035: texto **sin verificar**. Proyecto de ley orgánica español 121/000052: estado **sin verificar**.
- Apple (Declared Age Range) y Google (Play Age Signals, **beta**) dan **señales** de rango de edad, no verificación; no se localizó obligación de integrarlas en España (**sin verificar** exhaustivamente). Los términos de Play solo permiten usarlas para adecuar la experiencia por edad.
- Google exige «Restrict Minor Access» en apps de citas: **no sustituye** el control del backend.

## Comparación

| Opción | Proporcionalidad / fiabilidad | Privacidad | UX | Coste | Dificultad |
|---|---|---|---|---|---|
| Declaración (actual) | Baja; elusión trivial | Mínima recogida | Muy buena | 0 | Hecha |
| Documento de identidad (+ comprobación) | Alta si se valida bien; suplantable sin prueba de titularidad | Mala: recoge documento | Fricción alta; excluye a quien no lo tenga | Por verificación (sin dato) | Media |
| Proveedor especializado (banca, operador, documento) | Media-alta según método | Media: tercero trata datos; contrato y transferencias | Media | Sin dato | Media |
| Estimación facial | Error cerca de los 18; sesgos | Baja (biometría, EIPD reforzada) | Media | Sin dato | **No recomendada** |
| Declared Age Range / Play Age Signals | Depende del origen (puede ser autodeclarada); cobertura parcial | Buena (solo rango) | Muy buena; puede no compartirse | Sin coste directo conocido (**sin verificar**) | Media (nativo, *development build*) |
| Solución UE de verificación / cartera EUDI | Alta (atributo firmado) | Alta (divulgación selectiva; no vinculabilidad **sin verificar**) | Depende de la adopción | Sin dato oficial | Media-alta |
| Doble anonimato (tercero que no conoce el servicio) | Media-alta | Alta | Media | Sin dato | Media |

## Recomendación (no aprobada)
1. **Ahora:** mantener la declaración + bloqueo tras intento de menor, moderación de menores y 18+ en las tiendas («Restrict Minor Access», clasificación 18+).
2. Añadir las **señales de las tiendas** donde existan, como señal adicional (bloquear si indican menor de 18; nunca marcar «verificada»).
3. **Antes del lanzamiento público**, evaluar la solución europea o un proveedor de doble anonimato, con asesoramiento jurídico y EIPD. No abrir a personas reales sin decidir esto.

Decisiones del propietario: territorios, presupuesto, umbral de riesgo, alternativa para quien no pueda usar el método.

## Diseño de integración (abstracto, **no implementado**)
- Puerto `AgeAssuranceProvider` en `identity`: `start(account) → desafío/redirección`, `verify(respuesta) → AgeAssuranceResult(over18: bool, method, checked_at)`. Adaptadores: `disabled` (defecto), `fake` (solo pruebas), tienda, cartera UE, tercero.
- **Solo se guarda resultado, método y fecha** (p. ej. `age_assurance_result`, `age_assurance_method`, `age_assurance_checked_at`). **Nunca** documentos, imágenes, biometría, tokens ni la prueba en bruto, tampoco en logs.
- Verificación en el servidor; anti-reutilización (nonce), límites de reintentos; el cliente no es fiable.
- Resultado «menor» ⇒ mismo tratamiento que §4 de procedimientos. `verified` solo cuando exista un procedimiento aprobado; la UI no debe afirmar «verificada» antes.
- Borrado con la cuenta; accesibilidad y alternativa no discriminatoria.

## Riesgos
Falsos positivos/negativos, exclusión de personas sin documento o sin dispositivo compatible, dependencia de proveedor, ampliación de datos y cambios normativos.
