# Cuentas de prueba controladas `*full@example.com` (Fase 14)

Cuentas del propietario para probar cupii de punta a punta sin datos de personas reales. Decisión y alcance: [ADR 0032](decisions/0032-cuentas-de-prueba-controladas-y-retirada-de-la-demo.md). El modo demo de la app **ya no existe**: estas cuentas son cuentas normales (mismo registro en BD, Argon2id, sesiones, autorización) con una marca interna `accounts.is_test_account`.

## Qué cuenta es «de prueba»

- **Patrón** (tras normalizar el correo: minúsculas y sin espacios): la parte local **termina** en `full` y el dominio es **exactamente** `example.com`. Implementación única: `identity/domain/test_accounts.py` (`is_test_account_email`, `SQL_PATTERN`), usada por la API, la migración y la restricción `ck_accounts_test_account_pattern` de PostgreSQL.
- Entran automáticamente las nuevas (`anafull@example.com`, `x.full@example.com`, `full@example.com`): **no hay lista en el código**.
- **No** entran: `fullnuria@example.com`, `nuria.fuller@example.com`, `nuriafull+x@example.com`, `nuriafull@example.org`, `nuriafull@mail.example.com`, `nuriafull@example.com.evil`, variantes con letras Unicode parecidas…
- El patrón **no da ningún privilegio** por sí solo: la marca solo la pone la CLI de operación o la migración (relleno de las cuentas existentes), y la BD impide marcar una dirección fuera del patrón.

## Qué tienen de especial

| Aspecto | Comportamiento |
|---|---|
| Alta pública | **Rechazada** en todos los entornos (`422 email_reserved`, también por Google/Apple). Nadie puede registrar ni apropiarse de una de estas direcciones. |
| Creación | Solo `make test-account EMAIL=…` (CLI) o `make cuentas-prueba` (las 10 con actividad), y solo si `TEST_ACCOUNTS_ENABLED` lo permite. Si la cuenta ya existe, se **adopta** sin duplicar ni perder datos (se marca, se verifica y se cierra cualquier sesión previa). |
| Verificación | Se crean verificadas (no hay código que recibir). |
| Contraseña | `TEST_ACCOUNT_PASSWORD` o, en desarrollo/test, la común `123456ivan`. Siempre guardada como hash Argon2id. Restablecer: `make test-account-password EMAIL=…` (cierra sus sesiones). |
| Correos | **Ninguno** (verificación, recuperación, avisos, cambios de contraseña…). Supresión central en dos capas: `drain_outbox` y el remitente `SuppressingEmailSender`. «Olvidé mi contraseña» y el reenvío no emiten códigos. |
| Notificaciones | No hay correos de actividad; el push sigue las reglas generales (desactivado por defecto). |
| Aislamiento | Forman una **cohorte cerrada**: solo se emparejan, evalúan, recomiendan, bloquean/denuncian, chatean y compiten en el ranking y en «Descubrir Cupidos» **entre ellas**. Nunca aparecen a usuarios reales ni al revés (`safety.application.policy`, `same_cohort`). |
| Estadísticas | Excluidas de las estadísticas de negocio de emparejamiento, evaluaciones y conexiones (`testAccountsExcluded`). Ranking y recompensas se calculan normalmente dentro de su cohorte. |
| Producción | **Desactivadas siempre**: `TEST_ACCOUNTS_ENABLED=true` hace que la API no arranque; una cuenta marcada no puede iniciar sesión ni refrescar (403). No existe contraseña compartida. |
| Staging | Solo con `TEST_ACCOUNTS_ENABLED=true` **y** una `TEST_ACCOUNT_PASSWORD` propia distinta de la común. |

## Operación

```bash
make test-account EMAIL="anafull@example.com otrafull@example.com"   # crea o adopta (idempotente)
make test-account-password EMAIL=anafull@example.com               # restablece la contraseña y cierra sesiones
make test-accounts                                                 # lista las cuentas marcadas
```

## Las 10 cuentas con actividad (`make cuentas-prueba`)

Diez personas **ficticias** del propietario con perfil completo y actividad real generada por los servicios del producto. Herramienta: `apps/api/src/cupid_api/devtools/showcase.py` (dataset `completa`, marcado en `dev_synthetic_accounts` y en `is_test_account`). Pruebas: `apps/api/tests/devtools/test_showcase.py`.

> **Solo desarrollo y pruebas locales.** La herramienta se niega con `APP_ENV` staging/production y con cualquier BD que no sea local `cupid*`. Las fotos son las identidades ficticias autorizadas ([DEMO_CATALOG.md](DEMO_CATALOG.md)); `example.com` es un dominio reservado que no recibe correo.

```bash
make services             # PostgreSQL (si no está en marcha)
make cuentas-prueba       # migra y carga; idempotente: repetirlo no duplica nada
make cuentas-prueba-show  # cuentas, niveles, ranking, parejas por evaluar, matches y recomendaciones
make api                  # y la app: make app / make mobile-web
make cuentas-prueba-clean CONFIRM=yes   # borra las 10 y todo lo que generaron (irreversible)
```

Tarda menos de un minuto. Se recomienda cargarla con la API parada: si está en marcha también funciona, pero su generador periódico podría crear alguna recomendación con la fecha real en vez de la fecha simulada.

## Credenciales

Contraseña común de las 10 cuentas: **`123456ivan`** (guardada solo como hash Argon2id, con el mismo hasher que el registro).

| Correo | Nombre | Edad | Ocupación | Intereses | Busca |
|---|---|---|---|---|---|
| nuriafull@example.com | Nuria | 31 | Bióloga en un laboratorio de aguas | Naturaleza, Música, Gastronomía, Viajar | Hombres, 29-45 |
| laurafull@example.com | Laura | 32 | Fisioterapeuta deportiva | Deporte, Viajar, Planes y ocio, Cine y series | Hombres, 30-45 |
| marta.full@example.com | Marta | 37 | Ceramista y profesora de torno | Arte y cultura, Lectura, Planes y ocio, Gastronomía | Cualquier género, 30-48 |
| elenafull@example.com | Elena | 33 | Fotógrafa | Viajar, Arte y cultura, Cine y series, Gastronomía, Naturaleza | Hombres, 30-45 |
| sofiafull@example.com | Sofía | 30 | Ingeniera de software | Tecnología, Lectura, Música, Deporte | Hombres y mujeres, 28-44 |
| juanfull@example.com | Juan | 34 | Enfermero de urgencias | Deporte, Gastronomía, Naturaleza, Planes y ocio | Mujeres, 28-44 |
| carlosfull@example.com | Carlos | 43 | Profesor de historia en un instituto | Lectura, Arte y cultura, Viajar, Gastronomía | Mujeres, 30-46 |
| pablofull@example.com | Pablo | 36 | Cocinero en un restaurante de barrio | Gastronomía, Cine y series, Música, Viajar, Planes y ocio | Cualquier género, 29-45 |
| davidfull@example.com | David | 35 | Arquitecto técnico | Naturaleza, Deporte, Gastronomía, Tecnología | Mujeres, 29-42 |
| alvarofull@example.com | Álvaro | 30 | Ingeniero de energías renovables | Deporte, Naturaleza, Tecnología, Cine y series | Hombres y mujeres, 28-45 |

Todas: Madrid, cuenta verificada, mayoría de edad declarada, consentimientos aceptados, Cupido y «Busco pareja» activos, perfil al 100 %, visibles y elegibles, 2-3 fotos listas. La bio termina con «(Perfil ficticio de prueba.)» (los datos simulados siempre van etiquetados).

## Cómo se genera (sin atajos)

Las cuentas, los consentimientos y las filas de perfil se escriben como en las otras herramientas sintéticas (`insert_people`, con el pipeline real de fotos). **Todo lo demás pasa por los servicios del producto:** el motor crea las parejas compatibles (27), los Cupidos votan mediante asignaciones reales (`top_up` → `confirm_view` → `record_evaluation`), las recomendaciones se generan con el propio generador (`plan_batch` + `generate_one`), las decisiones con `decisions.decide` (el match nace solo de dos «Me interesa»), los mensajes con `send_message`/`mark_read`, las valoraciones con `put_feedback`, la caducidad con `expire_due`. Reputación, niveles, insignias, recompensas, ranking y «Descubrir Cupidos» **se calculan** con el pipeline de reputación; no se escribe ninguna puntuación.

La actividad se reproduce con un reloj simulado: votos hace unos 18 días, recomendaciones descartadas hace 17 (caducan hoy, porque duran 14), matches y chats en los últimos 5 días. Las fechas son relativas al momento de la carga.

## Qué hay entre ellos

**Matches y conversaciones:**

| Match | Desde | Conversación |
|---|---|---|
| Laura ↔ Juan | hace 5 días | Avanzada: 12 mensajes, han quedado para un café el jueves. Ambos valoraron la recomendación («Sí, tenía sentido»). |
| Sofía ↔ David | hace 4 días | En marcha: 6 mensajes; Sofía tiene 3 sin leer (la última propuesta de David espera respuesta). Sofía valoró la recomendación. |
| Marta ↔ David | hace 3 días | Sin respuesta: Marta escribió y David aún no ha leído ni contestado. |
| Juan ↔ Marta | hace unas horas | Reciente: 3 mensajes; Marta tiene 2 sin leer. |

**«Para ti» (recomendaciones abiertas):** Nuria–Álvaro (Álvaro ya pulsó «Me interesa»; Nuria pendiente), Marta–Álvaro (Marta interesada; Álvaro pendiente), Marta–Carlos y Elena–Pablo (ambos pendientes). Así se ve el caso «aceptar crea el match» y el caso pendiente.

**Recomendaciones cerradas** (caducaron con al menos un «Descartar», nunca se revela a la otra persona): Nuria–Juan, Nuria–Pablo, Laura–Carlos, Laura–David, Laura–Álvaro, Elena–Juan, Sofía–Pablo y Sofía–Álvaro.

**Cupido:** quedan 11 parejas por evaluar entre estas cuentas (4 ya con votos en curso). Durante la carga cada Cupido ve y deja sin votar las parejas que el motor le ofrece y no le tocan (el flujo real), y esas no se le vuelven a ofrecer en el ciclo actual. Por eso cuántas le quedan a cada cuenta varía entre cargas: casi todas tienen entre 1 y 6, y alguna puede quedarse sin ninguna. La columna «Cupido» de `make cuentas-prueba-show` lo indica. La frase de Cupido usa el respaldo local mientras el proveedor LLM siga desactivado.

**Votos:** 87 (80 «¡Flechazo!» que respaldaron las 16 recomendaciones y 7 votos en curso, 2 de ellos «No encajan»). Ninguna señal antiabuso ni anomalía de reputación.

## Ranking y niveles

El reparto lo decide el cálculo real (`rep-1`); el plan de votos se comprobó con las mismas funciones de dominio para que las reglas antiabuso (contacto cercano, crédito recíproco, concentración) no anulen nada. Los Cupidos destacados no tienen matches propios: en un grupo de 10, un match propio anula como evidencia las recomendaciones de esa persona y las de quienes la respaldaron.

| Cupido | Nivel | Recomendaciones / resueltas / aciertos | Ranking | Insignias | Recompensas |
|---|---|---|---|---|---|
| Nuria | Destacado | 12 / 10 / 4 | 1.º (compartido) | Primera conexión, Buen ojo, Conector | Marco de nivel, Temporada en Descubrir, Promesa de Cupido |
| Pablo | Destacado | 13 / 10 / 4 | 1.º (compartido) | ídem | ídem |
| Álvaro | Destacado | 11 / 10 / 4 | 1.º (compartido) | ídem | ídem |
| Elena | Destacado | 12 / 11 / 4 | 4.º (compartido) | ídem | ídem |
| Carlos | Destacado | 13 / 11 / 4 | 4.º (compartido) | ídem | ídem |
| Marta | En prácticas | 6 / 4 / 0 | Participa, aún sin nivel ni resultados suficientes | - | - |
| Laura | En prácticas | 3 / 1 / 0 | Participa, aún sin nivel ni resultados suficientes | - | - |
| Sofía | En prácticas | 5 / 1 / 0 | No participa | - | - |
| David | En prácticas | 3 / 2 / 0 | No participa | - | - |
| Juan | Nuevo | 2 / 0 / 0 | No participa | - | - |

Las posiciones se comparten por bandas de puntuación (decisión de producto del ranking). Nuria, Elena y Carlos participan además en «Descubrir Cupidos». Niveles superiores (Experto en adelante) exigen meses de trayectoria y no se alcanzan con una actividad simulada de días.

## Limitaciones

- Las recomendaciones abiertas caducan 14 días después de la carga. Para refrescar los datos: `make cuentas-prueba-clean CONFIRM=yes && make cuentas-prueba`.
- Si usas la app con estas cuentas (votar, decidir, escribir), el ranking y los contadores cambian con normalidad. Volver a ejecutar `make cuentas-prueba` no deshace esos cambios: solo completa lo que falte del plan.
- Los avisos internos de la app (bandeja de notificaciones) se generan con normalidad a partir de esta actividad; los push siguen desactivados (`PUSH_PROVIDER=disabled`) y no se envían correos.
