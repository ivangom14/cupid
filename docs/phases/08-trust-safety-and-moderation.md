# Fase 8 — Seguridad, bloqueo, denuncias y moderación

Estado: ✅ 🧪 implementada y probada automáticamente (API real; app y panel en Chromium emulado; sin dispositivo) · validada «suficientemente» al autorizar la Fase 9 (2026-12-20; sin registro individual de S1–S24) · commits `69677b5`, `e64b63c`
Fechas: 2026-12-19 → 2026-12-20 · Rama `claude/cupii-fase-1-dev-n21oq8` (base `483864f`) · Commits: — (sin autorización de commit todavía)
Contrato: [contracts/08](contracts/08-contract.md) · Informes: [A](contracts/08-report-A.md) (integración) · [B](contracts/08-report-B.md) (moderación) · [C1](contracts/08-report-C1.md) (app) · [C2](contracts/08-report-C2.md) (panel) · [D2](contracts/08-report-D2.md) (revisión de seguridad, E2E y rendimiento) · Investigación de D1: [trust-safety/](../trust-safety/) y [RELEASE_CHECKLIST](../RELEASE_CHECKLIST.md)
Decisiones:
- [ADR 0021](../decisions/0021-seguridad-transversal-y-bloqueos.md): política central, bloqueos y restricciones.
- [ADR 0022](../decisions/0022-moderacion-denuncias-medidas-y-administracion.md): denuncias, casos, medidas, apelaciones, administración y auditoría.
- [ADR 0023](../decisions/0023-publicacion-y-moderacion-de-fotos-y-perfiles.md): fotos y perfiles.

## Objetivo

Una capa transversal de seguridad, privacidad y moderación:
- **Para las personas usuarias:** bloquear, denunciar, centro de seguridad, medidas y apelaciones.
- **Para el equipo:** casos, medidas proporcionadas, revisión de apelaciones, auditoría encadenada y estadísticas, desde un panel ligero solo para la tailnet.
- Sin servicios externos, IA, biometría ni reconocimiento facial.

## Estado inicial verificado (2026-12-19)

- **Autorización:** el propietario dio la Fase 7 por «validada suficientemente» y autorizó la Fase 8. Anunció resultados de R1–R20 pero no llegó a enviarlos.
- **Rama:** limpia en `483864f`; CI de la Fase 7 en verde en `150551d`. Contenedor cloud con PostgreSQL 16 + PostGIS, sin Docker.
- **Línea base:**
  - API: 1771 passed y 2 fallos de deriva, provocados por las primeras ediciones del esqueleto mientras corría la suite.
  - App: Jest 998/998.
- **Ya existía:**
  - `can_connect`, que solo comprobaba que las cuentas estuvieran activas;
  - `matches.end_reason` con `safety` y `operator`, sin uso;
  - `profile_photos.moderation_status`, siempre `not_reviewed`;
  - `identity-disable` como única «suspensión».
- **No existía:** ninguna tabla de bloqueos, denuncias, casos, medidas, apelaciones, permisos administrativos ni auditoría administrativa.

## Alcance

**Dentro:** bloques 8A–8E del enunciado.

**Fuera:** chat y mensajes, tiempo real, llamadas, IA de moderación, reconocimiento facial, biometría, estimación de edad, verificación documental, ubicación, botón de emergencia, rankings, reputación, insignias, recompensas, push, monetización y despliegue público.

## Bloques

| Bloque | Contenido | Estado |
|---|---|---|
| 8A | ADR 0021–0023, contrato 08, migración `0008`, vocabularios y núcleo `safety` (política, bloqueos, restricciones, bloqueos consultivos, resolutores, oyentes) | ✅ |
| 8B | Denuncias, casos, evidencias, medidas, apelaciones, auditoría, API administrativa y CLI (B) | ✅ |
| 8C | Integración con identidad, perfiles, fotos, motor, evaluaciones, recomendaciones, matches y consentimientos (A) | ✅ |
| 8D | App: bloquear, denunciar, centro, medidas y apelación (C1). Panel `apps/admin` (C2) | ✅ |
| 8E | Normativa (D1); revisión adversarial, E2E y rendimiento (D2); correcciones D-01..D-07, integración y documentación | ✅ |

## Funcionalidades implementadas

### Bloqueo (ADR 0021)

**Restricciones en la BD (`user_blocks`):**
- CHECK contra el autobloqueo y un único bloqueo activo por par, con índice parcial.
- Idempotente: 201 la primera vez y 200 al repetir.
- 6 bloqueos simultáneos por HTTP dejan 1 fila; bloqueos mutuos simultáneos, sin interbloqueo.

**Manijas, nunca ids de cuenta:** el cliente no envía ids de otras personas. Se bloquea desde:
- una asignación de Cupido más su lado;
- una recomendación;
- un match;
- una foto o un perfil, siempre a través de una de las anteriores;
- `message` y `conversation` quedan reservadas para la Fase 9.

Valen en vivo o durante 30 días después de la interacción. Una manija desconocida, ajena o caducada da el mismo 404.

**Efectos en la misma transacción** (oyentes de cada módulo):
- el match pasa a `ended` (`end_reason=safety`) para siempre;
- la oportunidad se cierra como `invalidated`;
- la pareja queda invalidada y fuera de nuevos ciclos;
- se cierran las asignaciones de Cupido incompatibles; la del Cupido que bloquea queda `released/safety_exit`, **sin voto**;
- las fotos se revalidan en cada petición, así que las URL firmadas dejan de servirse;
- las evaluaciones legítimas anteriores se conservan.

**Sin elusión:** toda autorización entre personas pasa por `safety.application.policy`, sin caché y en vivo. Por eso, aunque la pantalla esté desactualizada o se llame a la API directamente, todo esto responde 403/404/409/410 si hay un bloqueo de por medio:
- decidir, deshacer, recuperar y retirar;
- las fotos;
- las parejas y recomendaciones nuevas;
- las asignaciones;
- `authorize_match`.

**Desbloquear no restaura nada:** ni match, ni aceptación, ni oportunidad, ni medida.
- Si el bloqueo era mutuo, el del otro lado sigue.
- **Política de nueva recomendación:** 90 días de enfriamiento (`UNBLOCK_COOLDOWN`) para generar, recomendar y decidir. Pasado ese plazo, la pareja solo puede volver a surgir por el flujo normal, sin reabrir lo anterior.

**Privacidad:**
- Nadie recibe aviso.
- Lo que ve la persona bloqueada no contiene «bloque», ids ni correos, y no se distingue de otros cierres: la retirada del consentimiento devuelve el mismo 410.
- `BlockOut` solo devuelve `{id, createdAt, person.firstName, source}`.

### Política central y restricciones

- **Funciones:** `authorize_pairs`, `authorize_pair`, `authorize_cupid_members`, `safety_of_many`, `blocked_pairs`, `is_blocked` y `has_capability`, más los fragmentos SQL `not_blocked` y `restricted_accounts`.
- **Consultas:** por lotes y en número constante (sin N+1). La vigencia se evalúa al leer y no depende de cron.
- **Restricciones** (`account_restrictions`):

  | Tipo | Efecto |
  |---|---|
  | `publish` | No puede publicar |
  | `evaluate` | No puede evaluar |
  | `discover` | No puede descubrir |
  | `contact` | Pierde CONTACT y DISCOVER |
  | `suspension` | Pierde todas las capacidades y se revocan sus sesiones |

  Pueden ser temporales o indefinidas, y varias a la vez se suman. Se comprueban en rutas (`member(capability)`) **y** en servicios.
- **Orden de bloqueos:** primero los consultivos de `safety`, exclusivos para quien escribe y compartidos para las operaciones protegidas; después los de fila.
- **Dependencias:** `identity ← safety ← {profiles, photos, matchmaking, evaluations, connections} ← moderation`.

### Denuncias (ADR 0022)

- **Catálogo:** 13 categorías con id estable, prioridad, familia de agrupación y objetivos admitidos (`GET /reports/categories`). `underage` y `csam_or_minor_sexual` son críticas y abren casos restringidos, visibles solo para supervisores.
- **Qué se puede denunciar:** solo lo que la persona estaba autorizada a ver, en vivo o dentro de la ventana de 30 días. Descripción opcional, ≤ 1000 caracteres.
- **Flujo en la app:** motivo → detalle → revisión → confirmar → «Hemos recibido tu denuncia» → opción de bloquear.
  - Desde Cupido se elige a la persona por su nombre y la asignación se libera **sin voto**. Es una salida de seguridad, no un «saltar» general.
- **Abuso de denuncias:**
  - topes de 5 por minuto, 20 al día y 10 críticas al día;
  - señales de ráfaga y de coordinación, solo informativas;
  - **ninguna sanción automática** por recuento.
- **Privacidad del denunciante:** aparece como «Denunciante n» también para moderación y nunca es visible para la persona denunciada. Si elimina su cuenta, `reporter_id` pasa a NULL.

### Moderación

**Casos:**
- Agrupación por (sujeto, tipo, referencia, familia), con un solo caso abierto (unicidad parcial en BD).
- Prioridades 0–3 (Crítica, Alta, Normal, Baja).
- Estados `open → in_review → awaiting_info/escalated → resolved/dismissed/closed`, validados en el servidor con `expectedVersion`. Un caso escalado solo admite medidas de supervisor.

**Medidas:** advertencia, sin infracción, petición de corrección, retirada de contenido, restricciones de publicar/evaluar/descubrir/contactar (la preventiva de contacto, ≤ 72 h), suspensión temporal, suspensión indefinida e inhabilitación permanente.
- Cada una guarda motivo, categoría, quién la aplicó, duración, versión de la política y la marca `synthetic`.
- Límites del moderador: suspensión ≤ 7 días y restricción ≤ 30 días. Más allá decide el supervisor, que es también quien revoca medidas de otros.
- Se aplican solo mediante `safety.application.restrictions`.

**Apelaciones:**
- Una por medida: `pending → upheld/rejected/closed`.
- Apelar no suspende la medida.
- Si hay otro supervisor, revisa él; si no, el mismo, con `same_reviewer` en la auditoría.
- **Nunca** se resuelve la apelación de una medida sobre uno mismo (D-02).

**Conflicto de interés (D-01):** nadie del equipo ve, anota ni actúa sobre casos de los que es sujeto o denunciante, ni consulta su propia cuenta en el panel. Recibe el mismo 404.

**Fotos y perfiles (ADR 0023):**
- **Publicación:** `post_review` solo en desarrollo; en staging/producción la configuración exige `pre_review` al arrancar.
- **Estados:** `rejected`, `restricted`, `removed` y `needs_review` nunca son visibles para terceros, y el propietario ve un aviso.
- **Cola de revisión:** solo abre y decide fotos pendientes (D-03). Puede degradar una foto aprobada, pero **no** reinstaura una rechazada, restringida o retirada (D-04).
- **Textos públicos:** se rechazan enlaces y correos (422 `profile_text_not_allowed`), sin listas de palabras.
- **Retirada de contenido:** el original se conserva como evidencia (`moderation_hold_until`).

**Evidencias y retención:**
- Captura mínima: referencias y textos públicos del momento.
- Cada acceso exige permiso, queda auditado y se sirve con `no-store`.
- Plazos: 180 días tras el cierre, 730 si el caso sigue abierto; auditoría, 730 días. Purga con `make moderation-purge`.
- CSAM e ilegales: procedimiento aparte en [operations](../trust-safety/operations.md). En pruebas solo se usan fixtures inocuos.

### Administración, panel y auditoría

- **Roles:** `moderator`, `supervisor` y `admin` (técnico, sin acceso al contenido).
  - Se conceden **solo por CLI** (`make admin-grant/revoke/list`), con `granted_via='cli'` comprobado por la BD y auditado.
  - No hay endpoints de concesión, correos fijados, cabeceras de desarrollo ni parámetros del frontal. El rol de Cupido no da permisos administrativos.
- **`require_admin`:**
  - consulta la BD en cada petición: un rol revocado deja de valer en la siguiente;
  - para medidas de alto impacto exige haber iniciado sesión hace menos de 15 min;
  - sin MFA, responde 503 `admin_mfa_required` en staging/producción.
  - Estrategia de MFA en [operations](../trust-safety/operations.md).
- **Panel `apps/admin`:** SPA estática servida por la propia API en `/admin/`; no hay segundo backend.
  - CSP estricta, solo `textContent`, token en memoria y refresh por cookie `HttpOnly`.
  - Pantallas: resumen, cola, caso, cuenta, apelaciones, fotos, auditoría y estadísticas.
  - Las fotos denunciadas no se cargan solas. Sin exportaciones masivas.
  - Solo dentro de la tailnet (`https://<TS_HOST>:8443/admin/`). Tailscale **no** sustituye a la autenticación.
- **Auditoría:**
  - solo inserción (trigger), encadenada con SHA-256 y verificable con `make moderation-audit-verify`;
  - sin datos personales, tokens ni contenido;
  - registra también los rechazos;
  - no es inmune a un superusuario de la BD.

### App (C1)

- **Menú «⋯»** en la cabecera de Cupido (eligiendo persona A o B), de «Para ti» (cabecera y detalle) y del detalle de una conexión.
- **Hojas de bloqueo y denuncia:** sin «te han bloqueado» y con `operationId` reutilizado en los reintentos.
- **Centro de seguridad (`/safety`):**
  - bloqueados, con desbloqueo confirmado;
  - normas, consejos y ayuda, con el 112 y marcados como borrador;
  - mis denuncias;
  - mis medidas, con apelación.
- **`SuspensionGuard`:** con la cuenta suspendida siguen accesibles centro, cuenta, privacidad, eliminación y apelación.
- **Otros avisos:** genérico ante `capability_restricted`, error de campo con el 422 de texto, y aviso de fotos propias no visibles.
- **Demo** local etiquetada. Sin dependencias nuevas.

### Normas y normativa

- **Normas comunitarias:** versionadas y provisionales (`safety/domain/content.py`, servidas en `/safety/center`), pendientes de revisión jurídica.
- **Normativa (D1, con fuentes y fechas):**
  - RGPD y LOPDGDD (art. 7, 14 años: verificado);
  - DSA: arts. 16–18 aplicables, y las micro y pequeñas empresas están exentas de los arts. 19–28;
  - LSSI, menores, App Store 1.2 y Google Play UGC.
  - Lo que no se pudo comprobar figura como «sin verificar».
- **Checklist de la Fase 13:** [RELEASE_CHECKLIST](../RELEASE_CHECKLIST.md). Verificación de edad: [age-verification](../trust-safety/age-verification.md).
- **Estafas y perfiles falsos:** solo categorías e interfaces.

### Eliminación de cuenta (por tipo de dato)

Las cuentas se marcan como eliminadas (no se borra la fila), así que los listeners de cada módulo hacen el trabajo:
- **bloqueos hechos o recibidos:** se borran (`SafetyLifecycle`, añadido en la integración; antes quedaban porque el CASCADE nunca actúa);
- **denuncias que hizo:** se conservan sin denunciante;
- **casos sobre ella:** se conservan con el evento `subject_deleted` hasta su retención; si moderaba, sus casos quedan sin asignar;
- **medidas y restricciones:** se conservan como registro;
- **apelaciones pendientes:** se cierran;
- **roles:** se revocan;
- **auditoría:** intacta (no tiene datos personales);
- **fotos retenidas como evidencia:** hasta `moderation_hold_until`.

### Métricas

`make safety-stats` y `make moderation-stats` dan agregados:
- bloqueos por origen y restricciones vigentes;
- denuncias por categoría;
- tiempos de casos, medidas y apelaciones.

Los datos sintéticos se excluyen salvo con `--include-synthetic`. Nada sale a servicios externos.

## Módulos y archivos relevantes

Árbol completo en [PROJECT_TREE](../PROJECT_TREE.md).
- **API:**
  - `modules/safety/**`, `modules/moderation/**`;
  - ganchos en `matchmaking/application/{safety_hooks,safety_locks}.py` y `connections/application/safety_hooks.py`;
  - `photos/application/{moderation,queries,maintenance,lifecycle}.py`;
  - `profiles/application/moderation.py`, `profiles/domain/text_rules.py`;
  - `identity/application/sessions.py`;
  - migración `0008_trust_safety.py`;
  - `devtools/moderation/{seed,scenario,clean,bench}`.
- **Panel:** `apps/admin/**`.
- **App:** `domain/safety.ts`, `data/{api,mock}/*SafetyRepository.ts`, `features/safety/**`, `app/safety/**`.
- **Pruebas:** `tests/safety`, `tests/moderation`, `tests/security/phase8`, `infra/e2e/phase8_{trust_safety,bench}.py`, `apps/admin/tests/admin.e2e.mjs`.

## Decisiones técnicas

Las principales están en las ADR 0021–0023. Durante la integración se añadieron:
- `candidate_facts_many` aplica **siempre** el filtro de seguridad: si falla, falla del lado seguro. El diseño inicial lo omitía cuando no recibía `now`.
- La cola de fotos solo trata fotos pendientes o degrada fotos aprobadas. Para reinstaurar una foto hay que revocar la medida.
- La réplica de una decisión lee el match en vivo y solo responde `active` o `ended`.
- El voto repetido (mismo `operationId`, asignación y decisión) se responde sin bloqueos, porque el voto es inmutable.
- Al eliminar una cuenta se borran sus bloqueos, por minimización de datos.

## Cambios en contratos de API

Generados con `make contracts`.

**Usuario:**
- `POST/GET /safety/blocks`, `DELETE /safety/blocks/{id}`;
- `GET /safety/status`, `GET /safety/center`;
- `GET /reports/categories`, `POST/GET /reports`;
- `GET /me/measures`, `POST /me/measures/{id}/appeal`.

**Administración (`/admin`):**
- generales: `me`, `overview`, `stats`, `audit`;
- casos: `cases`, `cases/{id}` y, sobre un caso, `assign`, `transition`, `notes`, `actions`;
- evidencias: `evidence/{id}`, `evidence/{id}/photo`;
- medidas: `actions/{id}/revoke`;
- apelaciones: `appeals`, `appeals/{id}`, `appeals/{id}/resolve`;
- cuentas: `accounts/{id}`;
- fotos: `photos/review`, `photos/{id}/image`, `photos/{id}/review`.

**Errores nuevos:**

| Código | HTTP |
|---|---|
| `account_suspended`, `capability_restricted` | 403 |
| `profile_text_not_allowed` | 422 |
| `reauthentication_required`, `reviewer_conflict` | 403 |
| `admin_mfa_required` | 503 |

## Cambios en el modelo de datos (`0008_trust_safety`)

- **Tablas nuevas:** `user_blocks`, `account_restrictions`, `safety_events`, `admin_grants`, `moderation_cases`, `moderation_reports`, `moderation_case_events`, `moderation_case_notes`, `moderation_evidence`, `moderation_actions`, `moderation_appeals`, `moderation_audit_log` (trigger de solo inserción) y `profile_moderation_notices`.
- **`profile_photos`:** columnas `moderated_at` y `moderation_hold_until`, CHECK ampliado e índice de la cola.
- **Índices D-06:** `ix_moderation_cases_order` e `ix_moderation_cases_open_order`.
- **Pruebas reales de la migración:**
  - **BD `cupid_mig8`:** instalación limpia hasta head → `alembic check` sin deriva → bajada a `0007` → nueva subida → `alembic check` sin deriva.
  - **Actualización con datos (BD `cupid_up8`):** sembrada con el código del commit de la Fase 7 (escenario completo: 29 cuentas, 54 fotos, 22 parejas, 109 votos, 3 oportunidades) y migrada con el de la Fase 8.
    - Recuentos idénticos, `connections reconcile` limpio y `alembic check` sin deriva.
    - Sobre esa misma base funcionan `moderation-scenario` (8 denuncias, 7 casos) y `audit-verify` (ok).

## Dependencias nuevas

Ninguna. El panel es JS nativo sin compilación y sus pruebas usan el Playwright preinstalado.

## Revisión de seguridad independiente (D2, [informe](contracts/08-report-D2.md))

57 pruebas adversariales reproducibles en `tests/security/phase8`.

| ID | Sev. | Hallazgo | Estado |
|---|---|---|---|
| D-01 | Alta | Un moderador operaba sobre un caso del que era sujeto | ✅ 404 uniforme para el sujeto y para quien denunció; la cola los excluye; tampoco puede ver su cuenta ni revocar sus medidas. Con regresión |
| D-02 | Alta | Un supervisor resolvía la apelación de su propia medida | ✅ `reviewer_conflict` siempre; no ve sus apelaciones. Con regresión |
| D-03 | Media | `/admin/photos/{id}/image` servía cualquier foto | ✅ Solo fotos pendientes y nunca las propias; el resto, como evidencia de un caso. Regresión ajustada a `post_review`: se abre mientras está en la cola y deja de abrirse al decidirla |
| D-04 | Alta | La cola reinstauraba una foto retirada por medida | ✅ Con regresión |
| D-05 | Media-baja | La réplica de decisión decía `matchStatus=active` sobre un match terminado | ✅ Estado en vivo; 410 si el match no está activo. Con regresión |
| D-06 | Baja (rend.) | Cola sin filtros y resumen con `Seq Scan` | ✅ Índices añadidos; **sin volver a medir** |
| D-07 | Baja (rend.) | El voto repetido pasaba de 3 a 10 consultas | ✅ Lectura previa sin bloqueos; **sin volver a medir** |

Lo que se verificó sin fallos (privacidad, elusión, carreras, todas las rutas `/admin/*`, auditoría, caché) está en el informe.

## Pruebas ejecutadas y resultados reales

| Qué | Dónde | Resultado |
|---|---|---|
| `make check` final: ruff, mypy, pytest de la API, contratos, eslint, prettier, tsc, Jest | PostgreSQL real `cupid_test`, recreada | ✅ **salida 0**. Ruff y mypy estricto (462 ficheros). Pytest **1965 passed** en 27 min 43 s. Contratos al día. ESLint, Prettier, tsc y Jest **1033/1033** (89 suites) |
| `tests/security/phase8` + `tests/moderation/test_publication_and_text.py` tras D-01..D-05 | `cupid_test` | 75 passed |
| E2E `infra/e2e/phase8_trust_safety.py`: escenarios A–H, uvicorn real, roles por CLI, reinicio | `cupid_e2e8` | **OK, 69 comprobaciones** (repetido tras D-01..D-05) |
| E2E del panel `apps/admin/tests/admin.e2e.mjs` | Chromium emulado contra uvicorn real | 25/25 (C2), **repetido tras D-01..D-04: 25/25**. Foto, 403 de reautenticación, 409 y 503 simulados |
| App, Jest | Node | 1033/1033, 89 suites |
| `make mobile-export-web` | Contenedor | OK |
| Migraciones | `cupid_mig8`, `cupid_up8` | OK (ver arriba) |
| Herramientas: `connections-scenario`, `moderation-scenario`, `moderation-stats`, `moderation-audit-verify`, `safety-stats` | `cupid_scen8`, `cupid_up8` | OK |
| Benchmark de 1k/10k/100k bloqueos ([performance](../trust-safety/performance.md)) | `cupid_bench8` | Comprobación de bloqueos y restricciones plana con el volumen. Feed, decisión y voto entre 1,2× y 1,9× la Fase 7, con la máquina cargada (no aislado) |
| **App en Chromium emulado** (iPhone 13; export web contra la API real; `infra/e2e/phase8_app_browser.js`) | `cupid_scen8` con `connections-scenario PRE_ACCEPT=Lucía` | **21/21**. Hugo bloquea a Lucía desde «Para ti»: hoja con efectos, sin «te han bloqueado», «Bloquear» visible a 320×568, un solo POST, Lucía desaparece. Centro, bloqueados y normas (112, borrador) correctos. Lucía no ve a Hugo y nada menciona el bloqueo. Carlos (Cupido) denuncia a Diego: elige persona, motivo, detalle, revisión (visible a 320×568), «Hemos recibido…», opción de bloquear, un solo POST y **ningún voto**; aparece en «Mis denuncias». En BD: 0 matches, la oportunidad cerrada por `safety` y la asignación `released`. Capturas en `docs/phases/screenshots/08/app-*.png` |
| App en dispositivo | — | **No ejecutado.** Pendiente de ti: S1–S24 |
| Safari/WebKit real, Expo Go, iOS/Android nativos | — | **No ejecutado** |

Todo es automatizado o emulado en el contenedor. No hay ninguna prueba en dispositivo físico.

## Escenarios de aceptación A–G

El E2E de D2 los cubre contra la API real:

| Escenario | Qué comprueba |
|---|---|
| A | Bloqueo antes del match |
| B | Bloqueo después del match; desbloquear no restaura nada |
| C | Denuncia desde Cupido sin voto |
| D | Denuncia → caso → medida → auditoría |
| E | Retirada de foto; suspensión con sesiones revocadas; levantamiento |
| F | Apelación resuelta por otro supervisor |
| G | Seguridad administrativa |
| H | Persistencia tras reiniciar |

La versión manual es la batería S1–S24 (anexo al final).

## Instrucciones de validación

En el README: «Novedades de la Fase 8 en el servidor»; la batería **S1–S24** está en el anexo de este documento. Primera cuenta de moderación y flujo de trabajo: [trust-safety/operations.md](../trust-safety/operations.md).

## Limitaciones

- **App:**
  - bloquear, denunciar y el centro están probados en Chromium emulado;
  - la pantalla de suspensión, las medidas y la apelación, y los flujos de conexión y demo, solo con Jest/RNTL;
  - denunciar una foto concreta desde la galería no tiene punto de entrada, aunque los tipos lo admiten.
- **Administración:** sin MFA, por eso responde 503 en staging/producción. La reautenticación está probada en la API, no con un navegador real.
- **Auditoría:** un superusuario de la BD puede desactivar el trigger. La cadena de hashes lo detecta, pero no lo impide.
- **Rendimiento:** máquina cargada; D-06 y D-07 sin volver a medir; votos solo hasta 1.249; sin la escala de 1M.
- **Topes de denuncias:** por instancia de API.
- **Textos:** normas y textos legales provisionales. La normativa marcada «sin verificar» requiere revisión profesional.

## Deuda técnica

- Repetir el benchmark en reposo con las Fases 7 y 8, y volver a medir D-06 y D-07.
- `POST /safety/blocks` acepta `operationId` pero no lo persiste: la idempotencia sale de la unicidad del bloqueo activo.
- `EvidenceSummaryOut` no lleva `hasPhoto`.
- Riesgo residual de un interbloqueo raro en `top_up`, con 3 reintentos (informe A).

## Tareas pendientes

- **Tu validación:** batería S1–S24 (iPhone, Safari por HTTPS y Expo Go) y el panel desde la tailnet.
- **Antes de usuarios reales:**
  - MFA administrativa;
  - revisión jurídica;
  - procedimiento de CSAM con las autoridades;
  - punto de contacto de la DSA;
  - verificación real de edad;
  - [RELEASE_CHECKLIST](../RELEASE_CHECKLIST.md).

## Impacto sobre fases posteriores

- **Fase 9 (chat)**, contrato en [operations](../trust-safety/operations.md):
  - autorizar con `authorize_match` + `authorize_pairs(InteractionContext.MATCH)`;
  - las manijas `message` y `conversation` ya están reservadas;
  - registrar un `TargetResolver` de mensajes;
  - `contact` ya quita el chat, y un bloqueo termina el match.
- **Fase 12:** nunca notificar bloqueos, denuncias ni medidas a terceros.
- **Fase 13:** `pre_review` obligatorio y [RELEASE_CHECKLIST](../RELEASE_CHECKLIST.md).

## Registro progresivo

- **2026-12-19, 8A:** ADR, contrato, migración (verificada) y núcleo `safety`.
- **2026-12-19, 8B/8C:**
  - entregas de A (46 pruebas) y B;
  - filtro de candidatos corregido para fallar del lado seguro;
  - `make contracts`.
- **2026-12-19 → 20, 8D:** C2 (E2E 25/25), C1 (Jest 1033/1033) y D1.
- **Incidencia:** una ejecución completa de la API dio 18 fallos y 7 errores porque D2 truncó `cupid_test` a la vez. Repetidos los archivos afectados: 98 passed.
- **2026-12-20, 8E:**
  - D2: 57 pruebas, E2E 69/69 y benchmark;
  - corregidos D-01..D-07; las regresiones ya no son `xfail`;
  - nuevo `SafetyLifecycle` para la eliminación de cuenta, con su prueba;
  - el escenario E de `moderation-seed` reutiliza al participante 0, porque el del iPhone solo tiene 6;
  - probada la actualización con datos desde la Fase 7;
  - `cupid_test` recreada: estaba en `0008` sin los índices nuevos;
  - app en Chromium emulado: 21/21; panel repetido: 25/25; `make moderation-e2e`: 69/69;
  - las contraseñas fijas de los E2E pasan a `SYNTHETIC_PASSWORD` o a una clave aleatoria por ejecución (las cuentas sintéticas reciben roles);
  - `make check` final con salida 0 (1965 y 1033);
  - documentación.

## Anexo — Batería manual S1–S24 (movida del README al empezar la Fase 9) (iPhone: Safari por HTTPS y Expo Go; panel en Safari o en el ordenador)

**Preparación en el servidor** (con `make services` y `make api` en marcha):
1. `SYNTHETIC_PASSWORD=<clave inventada> make connections-scenario PRE_ACCEPT=Lucía` (si ya existe: `make connections-scenario-reset PRE_ACCEPT=Lucía`).
2. Tu cuenta de moderación: regístrate en la app con un correo inventado (no del escenario), mira su id con
   `docker compose exec db psql -U cupid cupid -c "SELECT id FROM accounts WHERE email = '<correo>';"`
   y ejecuta `make admin-grant ID=<id> ROLE=supervisor NOTE="pruebas"`. Repite con una segunda cuenta y `ROLE=moderator`.
3. Panel: `https://<TS_HOST>:8443/admin/`. Solo funciona dentro de la tailnet, y aun así exige iniciar sesión y tener un rol.

Las cuentas del escenario son `mm-escenario-<n>@example.com`; `make connections-scenario-show` las imprime.

| # | Pasos | Resultado esperado |
|---|---|---|
| S1 | **Hugo** → «Para ti» → «⋯» en Lucía → «Bloquear» → confirmar | La hoja explica los efectos. Lucía desaparece y **no** nace un match, aunque ella ya había pulsado «Me interesa» |
| S2 | Entrar como **Lucía** → «Para ti» | Hugo ya no aparece. Ningún texto dice «te han bloqueado» ni da motivos |
| S3 | Hugo → Perfil → **Centro de seguridad** → Bloqueados → Lucía → «Desbloquear» → confirmar | Sale de la lista. Lucía **no** vuelve a «Para ti» y no se restaura nada (enfriamiento de 90 días) |
| S4 | **Cupido1** → Cupido → «⋯» → elige una persona por su nombre → «Bloquear» | La pareja sale **sin voto**: «Mi actividad» no suma. Esa pareja no vuelve |
| S5 | **Cupido2** → «⋯» → «Denunciar» → persona → motivo → detalle (opcional) → revisar → enviar | «Hemos recibido tu denuncia» y la opción de bloquear también, sin obligar. La pareja sale sin voto |
| S6 | Empieza otra denuncia y cancélala en cada paso | No se registra nada: Mis denuncias no cambia |
| S7 | **Nuria** y **Diego**: «Me interesa» el uno al otro (match). Diego → Mis conexiones → Nuria → «⋯» → Denunciar «Acoso» → al final, «Bloquear» | La conexión desaparece para los dos. Nuria no ve por qué. Diego vuelve a la lista |
| S8 | Diego → Centro de seguridad → **Mis denuncias** | La denuncia aparece como «Recibida», sin datos de medidas sobre Nuria |
| S9 | Centro de seguridad → Normas, Consejos y Ayuda | Textos marcados como borrador. 112 para emergencias, sin GPS ni botón de emergencia |
| S10 | En el panel, entra con la cuenta **supervisor** | Resumen con contadores. Cola con la denuncia de S7 (prioridad alta) y las de S5 |
| S11 | Entra en el panel con una cuenta del escenario (sin rol) | Acceso denegado, sin ver datos. Tailscale no basta |
| S12 | `make moderation-scenario` → recargar la cola | 7 casos sintéticos. «Spam» y «Estafa» sobre la misma persona se agrupan en **un** caso con 2 denuncias. El caso «Menor de edad» (prioridad crítica) solo lo ve el supervisor, no el moderador |
| S13 | Abre el caso de S7 | Denunciante seudónimo (nunca su nombre). Las fotos solo se cargan al pulsar «Ver». Cada vista queda en Auditoría |
| S14 | Asígnatelo → «Restringir contacto» 7 días, con motivo, a Nuria → confirmar. Después, Nuria abre la app | Nuria ve en «Para ti» un aviso de restricción y en Centro → **Mis medidas** la medida con su motivo |
| S15 | Nuria → Mis medidas → «Apelar» con un texto. Panel → Apelaciones → «Aceptar» (con el supervisor) | Apelación «pendiente» y después «aceptada»; la restricción se levanta. El supervisor no puede resolver apelaciones de medidas sobre sí mismo |
| S16 | **Marcos** denuncia a **Sara** («Para ti» → ⋯ → Denunciar). Panel: «Suspensión 7 días» a Sara | Sara pierde la sesión. Al volver a entrar ve «Cuenta suspendida» con la medida, la apelación, el Centro, la cuenta y cerrar sesión. Ni Cupido ni «Para ti» |
| S17 | Supervisor con la sesión iniciada hace más de 15 min: intenta otra suspensión | El panel pide volver a iniciar sesión antes de aplicarla |
| S18 | `make admin-revoke ID=<id moderador> ROLE=moderator` y el moderador recarga el panel | Acceso denegado en la siguiente petición |
| S19 | Panel → Fotos → «Rechazar» una foto de **Marcos**. Marcos abre Perfil → Fotos | Marcos ve el aviso de foto no visible. Quien lo tenga en Cupido o «Para ti» ya no ve esa foto |
| S20 | En tu perfil, escribe una web o un correo en la biografía | Error en el campo («No incluyas enlaces ni correos electrónicos en tu perfil público»); no se guarda |
| S21 | Doble toque muy rápido en «Bloquear» o «Enviar denuncia» | Una sola acción (`make safety-stats` y `make moderation-stats ARGS=--include-synthetic`) |
| S22 | Reinicia la API (Ctrl+C y `make api`) y `docker compose restart db` | Bloqueos, casos, medidas y apelaciones intactos. `make moderation-reconcile` sin cambios y `make moderation-audit-verify` → ok |
| S23 | «Probar la demo sin cuenta» → Cupido o «Para ti» → «⋯» | Hoja marcada «Demo»; no llama a la API |
| S24 | `make moderation-clean` y después `CONFIRM=yes` | El simulacro no borra nada. Con `CONFIRM=yes` solo se borran filas sintéticas; tus denuncias y medidas siguen. En un iPhone pequeño o con zoom, los botones del pie de las hojas se ven sin desplazarse |

Regresión:
- R1–R20 de la Fase 7 ([anexo de phases/07](07-recommendations-and-matches.md));
- V1–V21 de la Fase 6 y Q1–Q21 de la Fase 5 (anexos de sus fases);
- P1–P24 de la Fase 4 y A1–A27 de la Fase 3.

Anota el número, el dispositivo (modelo, iOS) y el navegador si algo falla.
