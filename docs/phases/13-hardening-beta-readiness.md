# Fase 13 — Hardening, auditoría integral, rendimiento y preparación para beta cerrada

Estado: 🛠 **Implementación terminada (bloques 1–6, B-01 incluido); pendiente de validación del propietario y de revisión jurídica** · Inicio: 2026-12-25 · Commits: ninguno (todo en el árbol de trabajo).

Encargo del propietario (2026-12-25), tomado como autorización para empezar la Fase 13. Las Fases 10–12 **siguen sin validación individual** (G1–G16, W1–W14, N1–N22): no se marcan como aceptadas.

## Objetivo
Auditar el estado **real** (código, no documentación), corregir lo crítico/alto reproducible, medir lo que el entorno permita y dejar una matriz de preparación y un plan de beta cerrada. Sin commit, push, despliegue ni servicios externos.

## Bloque 0 — Auditoría del estado real (terminado)
Subagentes Sonnet de solo lectura con archivos exclusivos ([contrato 13](contracts/13-contract.md)): informes [A — backend/BD](contracts/13-report-A.md) · [B — seguridad/privacidad](contracts/13-report-B.md) · [C — app móvil](contracts/13-report-C.md) · [D — QA/CI](contracts/13-report-D.md).

### Comprobaciones ejecutadas (reales)
| Comprobación | Resultado | Tipo |
|---|---|---|
| Ruff lint + formato (API) | limpio (636 ficheros) | automatizado |
| mypy estricto | **1 error** en `tests/notifications/domain/test_domain.py:363` (la documentación decía «limpio») → **corregido** (`assert t is not None`), ahora 621/621 limpio | automatizado |
| CI en GitHub sobre `HEAD` | **roja** desde la Fase 12 por ese error: pytest, migraciones y contratos no llegaron a ejecutarse en CI (informe D-01) | CI |
| ESLint + `tsc` (app) | limpio | automatizado |
| Jest | 107/107 suites, 1273/1273 | automatizado |
| `expo export --platform web` | correcto; 15 MB (JS principal 576 KB + 300 KB gzip) | automatizado |
| `make contracts-check` | al día | automatizado |
| `alembic upgrade head` + `alembic check` (BD vacía) | sin deriva; 47 pruebas de migración en verde | automatizado, PostgreSQL real |
| Barrido sin token de 111 operaciones protegidas | 111 × 401 | automatizado, PostgreSQL real |
| E2E Fase 5 / chat / Fase 8 | 34/34 · 32/32 · 69/69 | API real + PostgreSQL |
| E2E Fase 6 / Fase 7 | **fallan** (scripts obsoletos, no el producto: D-02, D-03) | API real + PostgreSQL |
| `pip-audit` | 1 aviso: pillow 13.0.0 (`ImageMath`, no usado) | red (OSV) |
| `npm audit --omit=dev` | 24 (2 altas vía `react-native-svg`, ruta no usada) | red (npm) |
| Suite completa API (línea base, antes de cambios) | **2384 passed, 0 failed** (33 min; 9 avisos preexistentes) | automatizado, PostgreSQL real |

### Hallazgos consolidados y priorizados
Sin CRÍTICOS. Sin IDOR/BOLA, sin secretos en Git, sin tokens/códigos/mensajes en los logs revisados.

| ID | Sev. | Hallazgo | Propuesta |
|---|---|---|---|
| B-01 | **ALTO** | Cuenta suspendida: eliminar + re-registrar con el mismo correo elude la medida y los bloqueos (reproducido) | **Decisión del propietario + jurídico**: conservar HMAC del correo ligado a la medida vigente, con plazo; si no, bloqueante de beta documentado |
| D-01 | ALTO | CI roja; suite de la Fase 12 nunca ejecutada en CI | mypy corregido; reejecutar CI cuando se autorice push |
| B-02 | MEDIO | Con solo el correo de otra persona se le bloquea 24 h la recuperación/verificación (20 códigos erróneos) | Límite por código/desafío emitido y no por cuenta: invalidar solo el código atacado y emitir uno nuevo al pedirlo |
| B-03 | MEDIO | `APP_ENV` por defecto `development` ⇒ falla en abierto (secreto público, panel admin, sin MFA) en el contenedor | Sin valor por defecto en la imagen: `entrypoint.sh` exige `APP_ENV`; la imagen no arranca sin él |
| A-02 | MEDIO | PostgreSQL sin `statement_timeout`/`lock_timeout`/`idle_in_transaction_session_timeout` | Ajustes configurables por conexión (excluyendo la sesión «guard» de generación) |
| A-01 | MEDIO | Purgas de retención (identidad, moderación, conexiones) solo manuales | Bucle de mantenimiento ligado a las purgas existentes (o cron documentado) |
| C-01 | MEDIO | Web: «Cerrar sesión» sin red no cierra (cookie sobrevive) | Borrado local siempre + reintento; aviso honesto |
| C-02 | MEDIO | Arranque sin red trata una sesión válida como cerrada | Distinguir «sin red» de «sin sesión» y reintentar |
| C-03 | MEDIO | `ProfilePhoto` queda en respaldo para siempre tras un fallo | Reiniciar el fallo al cambiar la URL |
| C-04 | MEDIO | Chat con `ScrollView`+`map` sin virtualizar | `FlatList` invertida (mismo comportamiento de lectura) |
| C-05 | MEDIO | Build sin variables ⇒ `development`+`mock`+localhost; sin `eas.json` | Fallar el build de release sin `EXPO_PUBLIC_*` explícitos |
| C-06 | MEDIO | Texto del permiso de fotos dice «en este dispositivo» (falso en cuentas) | Corregir texto |
| D-02/D-03 | MEDIO | E2E de Fases 6 y 7 obsoletos | Corregir los scripts |
| D-04 | MEDIO | CI no ejecuta ningún E2E | Añadir el E2E de recorrido completo en pytest (se ejecuta con la suite) |
| D-05 | MEDIO | Las pruebas truncan cualquier BD de `TEST_DATABASE_URL` | Guarda: el nombre debe contener `test` |
| D-06 | MEDIO | No existe prueba de carga HTTP | Script asyncio (httpx + websockets ya instalados) con cuentas sintéticas; medir 100/250/500 lo que permita el contenedor |
| Obs-1 | MEDIO | Readiness solo comprueba la BD; un bucle de fondo que falla siempre no es visible | Latido por bucle en `/health/ready` (sin datos personales) |
| A-03…A-10, B-04…B-09, C-07…C-13 | BAJO | Ver informes | Corregir los baratos y seguros (B-05 trazas, B-07 techo de sockets, B-08 filtro de auditoría, A-08 índice, C-07 miniaturas); el resto, matriz D |

## Plan (aprobado el 2026-12-25; ampliado con la autorización de implementar B-01)
1. **Seguridad**: B-02, B-03, B-04 (guardas de producción: MFA y límites no desactivables, `openapi.json` fuera de producción), B-05, B-07, B-08 + pruebas de regresión. B-01 según tu decisión.
2. **Robustez BD/operación**: A-02 timeouts, A-01 bucle de retención, latidos en readiness, A-08 índice (con `EXPLAIN`).
3. **App**: C-01…C-07 + pruebas Jest.
4. **QA**: guarda de BD de pruebas, E2E 6/7 corregidos, nueva prueba de recorrido completo (alta → perfil → Cupido → recomendación → match único → chat → bloqueo → denuncia → suspensión) en PostgreSQL real.
5. **Carga**: script reproducible + ejecución local real (resultados medidos, sin extrapolar).
6. **Documentación**: matriz de preparación, plan de beta, guía de despliegue/backups, inventario legal, README/ROADMAP/QUALITY/CHANGELOG/INDEX/PROJECT_TREE, informe final.

Fuera de alcance sin autorización: CAPTCHA/atestación, S3, MFA real, push real, servicios de pago, actualización mayor de Expo para los avisos de `npm audit`.

## Implementación (bloques 1–6)
Subagentes Sonnet con archivos exclusivos ([contrato 13](contracts/13-contract.md)): **O** (operación BD/bucles), **M** (app), **Q** (QA/E2E/carga); el orquestador hizo B-01…B-04, B-08 e integró.

### Bloque 1 — Seguridad
| ID | Corrección | Pruebas |
|---|---|---|
| **B-01** | Guarda contra la evasión de suspensiones ([ADR 0028](../decisions/0028-endurecimiento-y-guarda-contra-evasion-de-suspensiones.md) §2): `safety/application/evasion.py`, tablas `evasion_guards`/`evasion_key_versions` (migración `0013`, reversible), oyente de eliminación, `RegistrationGuard` en identidad (correo y Apple/Google), liberación al revocar, purga en el bucle de `safety`, comprobación de versiones de clave al arrancar | `tests/safety/test_evasion_guard.py` (23), `tests/safety/test_migration_0013.py`, recorrido E2E (`tests/e2e/test_full_journey.py::assert_evasion_guard`) |
| **B-02** | Presupuesto de códigos erróneos por (cuenta, finalidad, origen) = 20/24 h + respaldo por cuenta 60/24 h; emisión 10/h por correo + 4/h por (correo, IP); el origen es un HMAC truncado (la IP no se guarda) | `tests/identity/test_code_abuse.py`, `tests/security/test_enumeration_and_bruteforce.py` (límites actualizados) |
| **B-03/B-04** | `APP_ENV` obligatorio (config, `entrypoint.sh`, CI, Makefile, E2E); secreto integrado solo en `test`; MFA admin y límites de tasa no desactivables en staging/producción; sin panel ni `openapi.json` en producción | `tests/test_config.py`, `tests/test_openapi.py`, config de identidad |
| B-05 | Bucles y rutas de error registran solo el tipo de excepción (ningún `logger.exception`/`exc_info` en `src`) | pruebas de logs existentes |
| B-07 | Los sockets sin autenticar cuentan para `chat_ws_max_connections` | `tests/chat/realtime/test_connection.py` |
| B-08 | `/admin/audit` aplica conflicto de interés y casos restringidos (`cases.audit_case_visible`) | `tests/security/phase8/test_audit_visibility.py` (3) |
| D-01 | Error de mypy que tenía la CI en rojo | `mypy src tests` limpio |

**B-01 — mapa de los 18 casos exigidos:** 1–3 eliminación + registro bloqueado (`test_deleting_a_suspended_account_…`, `test_sign_up_is_refused_…`); 4 expiración; 5 revocación; 6 permanente; 7 varias suspensiones; 8 cambio de correo: **no existe la función** (documentado; se probaron las variantes de normalización y la identidad OIDC); 9 mayúsculas/espacios/NFC; 10 registros concurrentes y carrera con la eliminación; 11 clave ausente (no arranca en staging/producción; en dev/test se deriva); 12 versión no disponible / secreto cambiado (no arranca); 13 rotación; 14 purga; 15 cuentas sin suspensión y bloqueos ordinarios sin guarda; 16 respuesta idéntica (sin enumeración); 17 logs sin correo ni HMAC; 18 integridad (FK a la restricción, CASCADE, CHECK de estados).

**B-01 — inventario para la revisión jurídica (PENDIENTE DE VALIDACIÓN JURÍDICA ANTES DE LA BETA):** base jurídica (interés legítimo en la seguridad de la comunidad / cumplimiento de condiciones); necesidad y proporcionalidad; plazo provisional de 180 días tras el fin de la suspensión (durante el cual **no** produce efectos: puede reducirse a 0); suspensiones permanentes (sin caducidad mientras sigan en vigor); medidas recurridas (bloquean hasta resolverse) y revocadas (liberación inmediata); información al usuario (texto de privacidad por redactar); compatibilidad con el derecho de supresión; seudonimización (HMAC con clave fuera de la BD, no anonimización); copias de seguridad que contienen guardas; Apple/Google `sub` incluido.

### Bloque 2 — Robustez de BD y operación (subagente O)
- A-02: `statement_timeout` 30 s, `lock_timeout` 10 s, `idle_in_transaction_session_timeout` 60 s (`DB_*_TIMEOUT_MS`); `set_local_timeouts` para las transacciones «guard» de generación y mantenimiento y las purgas (5 min).
- `core/jobs.py`: registro de bucles con latido; `/health/ready` añade `jobs` (`ok|stale|failing`); solo la BD produce 503. 11 bucles registrados (incluido `safety`).
- A-01: bucles de retención de identidad, moderación y conexiones (`RETENTION_INTERVAL_SECONDS`), aislados entre sí.
- A-08: índice parcial `ix_notification_deliveries_processing`.

### Bloque 3 — App (subagente M)
C-01 cierre de sesión sin red (borrado local primero, reintento, aviso honesto) · C-02 estado `offline` con reintento · C-03 reintento de fotos al cambiar la URL · C-04 chat con `FlatList` invertida · C-05 builds de release exigen `EXPO_PUBLIC_APP_ENV` (y en producción HTTPS + `api`) · C-06 texto de permisos · C-07 miniaturas en avatares · C-09 borrar notificaciones al eliminar la cuenta · C-10 reintento del token del socket. **Sin verificar en navegador real ni dispositivo:** posición de scroll del chat al llegar mensajes leyendo antiguos, teclado, orden del lector de pantalla en lista invertida. Pendiente: C-08, C-11…C-14.

### Bloque 4 — QA (subagente Q)
D-02/D-03 corregidos; D-05 guarda de BD (`tests/e2e/db_guard.py`); recorrido completo `tests/e2e/test_full_journey.py` (alta → perfil → Cupidos → match → chat → bloqueo/denuncia → suspensión → eliminación → B-01); `infra/e2e/run_all.sh` + `make e2e`; job `e2e` en CI (**no ejecutado**: sin push). Fase 4 sin Mailpit (`--mail-log`).

### Bloque 5 — Carga
`infra/load/` + `make load-test`; resultados medidos en [infra/load/RESULTS.md](../../infra/load/RESULTS.md): un proceso, ~50–57 req/s limitado por CPU; p95 3 s a 100 usuarios, 10 s a 250; a 500 aparecen agotamientos del pool (5+10) y timeouts. **No se extrapola.**

### Bloque 6 — Documentación
[ADR 0028](../decisions/0028-endurecimiento-y-guarda-contra-evasion-de-suspensiones.md), [DEPLOYMENT](../operations/DEPLOYMENT.md), [BACKUP_RESTORE](../operations/BACKUP_RESTORE.md) (simulacro real de copia/restauración con datos sintéticos), esta matriz y plan de beta; README, ROADMAP, QUALITY, CHANGELOG, INDEX, PROJECT_TREE, ARCHITECTURE, CLAUDE.md.

## Resultados reales
Entorno cloud (4 vCPU), PostgreSQL 16 + PostGIS real, 2026-12-25, árbol de trabajo final. **Automatizado** salvo donde se indica.
| Comprobación | Resultado |
|---|---|
| API · ruff, `ruff format` (655 ficheros), mypy estricto `src tests` (639) | ✅ limpios |
| API · suite completa (`cupid_test`) | **2449 passed, 1 failed** (31 min 43 s); el fallo (`tests/devtools/test_seed_clean.py`: el fixture de desarrollo no tenía `AUTH_TOKEN_SECRET`, consecuencia esperada de B-03) se corrigió y `tests/devtools` se repitió: **64/64**. Base de partida: 2384 |
| Seguridad nueva | B-01 `test_evasion_guard` 23/23 + migración 1/1 · B-02 `test_code_abuse` + fuerza bruta/enumeración (32) · B-08 3/3 · configuración y arranque (`test_config`, identidad) en verde |
| Migraciones | `0013_hardening`: `alembic check` sin deriva; bajada a `0012` y subida sin tocar datos existentes (`test_migration_0013`) |
| Contratos | ✅ `make contracts-check` (campo `jobs` de readiness) |
| App · ESLint, Prettier, `tsc` | ✅ limpios |
| App · Jest | ✅ **1288/1288** (109 suites; base 1273/107) |
| App · `expo export --platform web` sin variables | ✅ compila; el bundle se niega a arrancar sin `EXPO_PUBLIC_APP_ENV` (C-05) |
| E2E de API (`infra/e2e/run_all.sh`, uvicorn + PostgreSQL reales) | ✅ Fase 4: 49 + 4 + 10 · Fase 5: 34 · Fase 6: 61 · Fase 7: 83 · Fase 8: 69 · chat: 32 |
| Recorrido completo `tests/e2e` (incluida B-01) | ✅ 9/9 (BD `cupid_test_d`) |
| Carga (`make load-test`, 60 s por nivel) | ver bloque 5 y [RESULTS.md](../../infra/load/RESULTS.md) |
| Copia y restauración | ✅ simulacro local con datos sintéticos ([BACKUP_RESTORE](../operations/BACKUP_RESTORE.md)) |
| CI en GitHub | ⏳ **no ejecutada** (sin push autorizado); YAML validado |
| **Emulado** · navegador E2E de Fases 8–12 y panel admin | ⏸ no ejecutados en esta fase (solo sintaxis); sobrescribirían capturas versionadas |
| **Dispositivo físico** / Safari real / Expo Go | ⏳ pendiente (checklist manual) |

## Matriz de preparación para la beta cerrada
✅ hecho y probado aquí · 🟡 hecho, verificación parcial · ❌ bloqueante · ⏸ fuera de alcance / requiere contratación o autorización

| Área | Estado | Evidencia / bloqueo |
|---|---|---|
| Autorización entre personas, sin BOLA | ✅ | barrido 111 operaciones sin token = 401; pruebas de fases 7–12 |
| Evasión de suspensiones (B-01) | 🟡 | implementado y probado; **plazo pendiente de validación jurídica** |
| Configuración segura obligatoria (B-03) | ✅ | pruebas de arranque |
| Recuperación de contraseña resistente a bloqueo ajeno (B-02) | 🟡 | probado; residual con ≥ 3 orígenes (CAPTCHA/atestación ⏸) |
| MFA administrativa | ❌ | API admin 503 fuera de desarrollo ⇒ **no se puede moderar en staging/producción** |
| Moderación humana con personal designado | ❌ | sin equipo ni procedimiento operativo aprobado |
| Textos legales (términos, privacidad, cookies, normas) | ❌ | borradores provisionales; requieren revisión jurídica |
| Verificación de edad | ❌/⏸ | solo edad declarada ([age-verification](../trust-safety/age-verification.md)) |
| Infraestructura de staging/beta | ⏸ | no contratada ([DEPLOYMENT](../operations/DEPLOYMENT.md)) |
| Copias automáticas cifradas | ❌ | solo scripts manuales; simulacro local correcto |
| Correo transaccional (SMTP) | ⏸ | no contratado |
| Push real | ⏸ | requiere EAS, APNs/FCM y builds |
| Builds iOS/Android | ⏸ | sin cuentas de desarrollador ni `eas.json` de release |
| Rendimiento | 🟡 | adecuado para una beta pequeña en un proceso; ver carga; un solo worker |
| Observabilidad | 🟡 | logs JSON + `/health/ready` con bucles; sin plataforma externa (⏸) |
| CI | 🟡 | corregida localmente; **no ejecutada** en GitHub (sin push) |
| E2E | ✅ | scripts 4–8 + chat + recorrido completo; navegador 8–12 sin ejecutar (🟡) |
| Dependencias | 🟡 | Pillow 13.0.0 CVE (ImageMath, no usado; sin versión corregida publicada); npm avisos vía Expo/react-native-svg (actualización mayor ⏸) |
| Validación de Fases 10–12 por el propietario | ❌ | pendiente |

## Plan de beta cerrada (propuesta; nada activado)
1. **Requisitos previos** (todos ❌/⏸ de la matriz): revisión jurídica (textos, B-01, conservación del chat), MFA administrativa, equipo de moderación con turnos y procedimiento de urgencia, infraestructura elegida y contratada por el propietario, SMTP, copias automáticas cifradas con restauración probada allí.
2. **Alcance:** invitación cerrada, 30–100 personas adultas de una sola zona, conocidas por el equipo; app web (sin builds nativos) salvo que se contraten cuentas.
3. **Configuración:** `APP_ENV=staging`, `pre_review` de fotos, límites de tasa activos, push desactivado, sin devtools ni cuentas sintéticas.
4. **Seguimiento semanal:** `/health/ready`, errores en logs, denuncias y tiempos de respuesta de moderación, latencias de las rutas principales.
5. **Criterios de parada:** fallo de privacidad o de autorización, pérdida de datos, imposibilidad de atender denuncias en plazo.
6. **Salida:** eliminación de cuentas de prueba y de copias según la política aprobada.

## Riesgos y bloqueos para la beta
- **Bloqueantes:** MFA admin; revisión jurídica (textos, B-01, conservación); moderación operativa; infraestructura, SMTP y copias no contratadas; validación de las Fases 10–12.
- **Riesgos aceptables con mitigación:** un solo proceso (rendimiento y hub del chat en memoria); límites de tasa en memoria (se reinician con la API); correo en tarea en memoria (A-09: se pierde si la API cae; hay reenvío); B-02 residual distribuido; edad declarada; catálogo de demo en el bundle (C-12); C-08 (reintento tras cambio de cuenta en otra pestaña).
- **Riesgo operativo de B-01:** perder una clave de evasión necesaria impide arrancar la API (a propósito): requiere copia segura de la clave.

## Checklist de validación manual (propietario)
- [ ] `make env TS_HOST=…` y `make api`: arranca; sin `APP_ENV` o con un valor erróneo **no** arranca.
- [ ] Alta, verificación, perfil, fotos y preferencias en la app web y en el móvil (Expo Go) contra la API.
- [ ] Sin red: cerrar sesión en web (aviso de «solo en este dispositivo») y arrancar con sesión (pantalla «sin conexión», reintento).
- [ ] Chat largo: desplazamiento, «Ver mensajes anteriores», «Mensajes nuevos ↓», teclado, lector de pantalla.
- [ ] Recuperación de contraseña desde otra red tras muchos códigos erróneos desde la propia: el código legítimo funciona.
- [ ] B-01: suspender una cuenta de prueba (`make admin-grant` + panel), eliminarla, volver a registrarse con el mismo correo (respuesta igual, sin correo); revocar la medida y comprobar que el alta vuelve a funcionar.
- [ ] `/admin/audit` como sujeto de un caso: no ve sus entradas.
- [ ] `GET /api/v1/health/ready`: `jobs` con todos los bucles `ok`.
- [ ] `make backup` y `make restore` en una BD de prueba.
- [ ] Decidir el plazo de B-01 con jurídico y la elegibilidad de la beta (matriz).

## Inventario legal y de privacidad (para la revisión profesional; no afirma cumplimiento)
Marco investigado en [trust-safety/regulatory.md](../trust-safety/regulatory.md) (sin verificar por un profesional). Pendiente antes de la beta:
| Asunto | Estado en el código | Necesita |
|---|---|---|
| Términos, privacidad, normas de la comunidad, cookies | borradores marcados como provisionales (`identity/domain/documents`) | redacción y revisión jurídica |
| Datos de categoría especial (orientación vía género/preferencias) | consentimiento `sensitive_profile_data` explícito y retirable (Fase 4) | validar base del art. 9.2 RGPD y textos |
| EIPD | no hecha | evaluación de impacto (probable obligación) |
| Registro de actividades de tratamiento | no hecho | redacción |
| Conservación: chat, auditoría, denuncias, eventos, copias | plazos técnicos provisionales (ADR 0022, 0024, 0027) | aprobar plazos; borrado en copias |
| B-01 (guarda contra la evasión) | implementado; 180 días provisionales | **validación jurídica antes de la beta** (inventario arriba) |
| Derechos (acceso, rectificación, supresión, portabilidad) | eliminación en la app; **sin exportación** de datos | procedimiento de acceso/portabilidad |
| DSA (notificación y acción, motivos, reclamación interna) | denuncias, medidas con motivo general, apelación | verificar suficiencia y puntos de contacto |
| Edad | declarada, 18+ (no verificada) | decisión sobre verificación |
| Encargados (hosting, SMTP, Expo push) | ninguno contratado | contratos de encargo |

## Informe de seguridad (resumen)
- **Corregido:** B-01 (alto), B-02, B-03, B-04, B-05, B-07, B-08, D-01; todos con prueba de regresión.
- **Comprobado sin hallazgos:** IDOR/BOLA entre personas (barrido de 111 operaciones sin token y pruebas por módulo), secretos en Git, tokens/códigos/mensajes en logs, cabeceras, CORS, tamaño de cuerpos, WebSocket (token solo en el primer frame, `Origin`).
- **Residual:** B-02 distribuido (≥ 3 orígenes); B-06 (límites por IP compartidos si `TRUSTED_PROXY_HOPS` no coincide con el proxy real: configuración de despliegue, ver DEPLOYMENT); B-09 (dependencias: Pillow 13.0.0 ImageMath sin uso y sin versión corregida; npm vía Expo/react-native-svg, actualización mayor fuera de alcance); límites de tasa en memoria; sin MFA administrativa; sin CAPTCHA/atestación; no se afirma resistencia frente a un superusuario de la BD.
- Detalle por hallazgo: [informe B](contracts/13-report-B.md).
