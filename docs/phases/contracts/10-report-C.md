# Informe del revisor C (independiente, solo lectura) — Fase 10

Revisión del código sin confirmar (2026-12-24). Ejecutado: `uv run pytest tests/reputation/domain -q -p no:cacheprovider` → **48 passed**. No se ejecutaron pruebas con base de datos. Los escenarios salen de la lectura del código, no de una reproducción en ejecución.
Rutas relativas a `apps/api/src/cupid_api/modules/` salvo indicación.

## Alta

### C-01 — La barra `progress.fraction` revela los requisitos ocultos (conversaciones y calidad)
`reputation/domain/levels.py:135-143` (con `:67-90`).
`fraction` promedia la fracción continua de cada requisito, incluidos `conversations` (`reciprocal/target`) y `quality` (`score/min_score`); el redondeo al 5 % no lo oculta.
Escenario: Cupid nivel 4 con todo lo demás cumplido para el nivel 5. 0, 1, 2 y 3 conversaciones recíprocas dan 0,80 / 0,85 / 0,95 / 1,00. El Cupid sabe el número exacto y, mirando antes y después, qué pareja ha empezado a hablar. La calidad se estima igual (cada 5 % ≈ 0,048 de puntuación en el nivel 5). Contradice ADR §3/§9. La UI además lo expone en `aria-valuenow`.
Corrección: los requisitos de `HIDDEN_REQUIREMENTS` aportan solo 0 o 1 (`met`), o la fracción usa solo los visibles. Añadir prueba: la fracción no cambia al variar `reciprocal`/`score` sin cruzar el umbral. Es dominio: decide el orquestador.

## Media

### C-02 — Eliminar la cuenta de una persona recomendada cambia de forma observable la reputación del Cupid
`chat/application/lifecycle.py:24-35`, `reputation/application/lifecycle.py:29-37`, `connections` (borra las oportunidades sin match).
El match se conserva como acierto, pero se borran la conversación y el feedback de quien se va: el acierto baja (p. ej. 1,0 → 0,675), `reciprocal`/`mutual_feedback` bajan y el requisito puede pasar a «Pendiente». Los fallos con esa persona desaparecen (la puntuación sube). El ADR §2 prohíbe que el estado posterior cambie el valor, porque lo delata.
Corrección: congelar en una tabla de `reputation` (sin datos personales) los booleanos `reciprocal`/`mutual_feedback` ya observados por oportunidad, o documentar el riesgo y aceptarlo en el ADR.

### C-03 — El cursor de la clasificación no está ligado a la ejecución
`reputation/application/service.py:322-371` (`_encode`, `ranking_page`), `application/ranking.py:118-139`.
El cursor es `(position, handle)` y cada página lee `latest_run`. Si hay una reconstrucción entre la página 1 y la 2 (cada 60 min o por CLI), se saltan o repiten Cupids. El ADR §6 promete consistencia entre páginas. El cliente deduplica repetidos, pero no recupera los saltados, y las páginas mezclan posiciones de dos ejecuciones.
Corrección: incluir `run_id` en el cursor; conservar al menos la ejecución anterior en `purge_runs` (hoy borra las del mismo día); si ya no existe, 422 `invalid_cursor` (la app ya recarga).

### C-04 — La captura por cursor puede perder cambios confirmados fuera de orden
`reputation/application/processing.py:65-120`; `connections/application/events.py:23-37`; `chat/application/messages.py:~105`; `evaluations/application/invalidation.py:~80`.
El id de identidad y las marcas `now` se asignan antes del commit. Tx A obtiene el evento 10, tx B el 11 y confirma antes; la captura avanza a 11 y el 10 no se lee nunca. Igual con `last_message_at` e `invalidated_at`. Lo recoge el barrido diario (≤ 24 h), pero el ADR §7 afirma que ningún evento confirmado se pierde.
Corrección: releer un margen de solapamiento (p. ej. eventos o marcas de los últimos minutos; marcar es idempotente) o corregir el ADR.

### C-05 — La revocación automática «por fraude» no comprueba que el fraude cause la pérdida
`reputation/application/recompute.py:~262-280`; `evaluations/application/reputation_facts.py:34-47`.
Basta con **cualquier** voto del Cupid invalidado por fraude después de la concesión (también un `no_fit` o uno sin evidencia) para revocar toda insignia que hoy no se cumpla por cualquier motivo. Ejemplo: se invalida un voto ajeno; meses después la puntuación baja por fallos normales, o el nivel cae, y se revocan `sharp` o `trajectory` para siempre como `fraud_recalculation`. Contradice «las concedidas se conservan» (ADR §5).
Corrección: revocar solo si la insignia se cumple contando los votos invalidados y no sin contarlos, o evaluar solo en el recálculo que consume esa invalidación y contra votos que estaban en la evidencia.

### C-06 — La respuesta a un cambio privado es inmediata, no diferida
`reputation/application/service.py:83-106` (`_current`) y `put_feedback` (`mark_dirty`).
El feedback marca al Cupid y su siguiente GET recalcula en línea. Junto con C-01 (y los escalones de `tier`/`trend`/insignias), el Cupid puede correlacionar el cambio con la respuesta de una pareja en el minuto. El ADR §9 cita «el recálculo es diferido» como mitigación.
Corrección: para motivos `feedback`/`chat`, no recalcular en línea (dejarlo al bucle, idealmente con retardo), o retirar esa mitigación del ADR.

## Baja

### C-07 — Las reglas antiabuso no se reevalúan cuando cambia la relación del propio Cupid
`processing.py:_capture_events`. Un `match_created` marca a quienes votaron esa pareja, no a sus miembros como Cupids (`close_contact`), ni a la contraparte de un `reciprocal_credit`. Hasta el barrido (≤ 24 h) siguen contando, pueden entrar en el ranking y ganar insignias, que son históricas y no se retiran.
Corrección: marcar también `account_low/high` del match y los Cupids de oportunidades donde participan.

### C-08 — Recálculo en carrera con la eliminación de cuenta
`lifecycle.py:28-37`, `store.purge_cupid`. El oyente no toma `lock_cupid`; un recálculo concurrente que aún ve la cuenta activa puede recrear fila, insignias o snapshot tras el borrado (hasta el barrido; A ya lo señala).
Corrección: `await store.lock_cupid(session, account_id)` al inicio de `on_account_deleted`.

### C-09 — Congelación y descongelación solo cuando algo más provoca un recálculo
Poner o levantar una restricción `evaluate` no marca al Cupid. Una medida de menos de 24 h puede no registrarse; tras levantarla, `frozen=True` lo excluye del ranking hasta el barrido y `_unfreeze` cuenta como congelado ese tiempo extra. Además, lo acumulado durante la medida se concede al descongelar (revisar que coincida con «no gana ni pierde»).
Corrección: registrar un oyente o capturar cambios de restricciones; usar el fin real de la medida.

### C-10 — El barrido tiene un techo de parámetros
`store.py:45-62`: un único `INSERT … VALUES` con 3 parámetros por Cupid; por encima de ~21.800 supera los 65.535 parámetros de PostgreSQL y el barrido falla siempre (y con él `run_once`, antes de procesar la cola).
Corrección: insertar por lotes.

### C-11 — Consultas completas cada 60 s
`processing.py:104-120`: `cupids_with_evidence` y todos los ids de `cupid_reputation` se cargan en cada tick aunque no haya invalidaciones. `chat_conversations.last_message_at` y `evaluations.invalidated_at` no tienen índice (no lo vi en sus modelos).
Corrección: salir pronto si `marked` está vacío, filtrar por `IN (marked)` y añadir los dos índices.

### C-12 — El desempate «quién alcanzó antes la banda» no se respeta al leer
`domain/ranking.py:74-85` ordena por `band_since`; `service.py` pagina por `(position, handle)`, así que dentro de una posición compartida el orden es el del handle aleatorio (ADR §6).
Corrección: guardar un ordinal por entrada y paginar por él (resuelve parte de C-03).

### C-13 — La fila de la clasificación oculta información al lector de pantalla
`apps/mobile/src/features/reputation/RankingScreen.tsx:~68`: `accessibilityLabel` del `Pressable` sustituye el contenido y omite la variación de puestos, «Nuevo en la clasificación» y las insignias. Corrección: incluirlos en la etiqueta.

## Informativas
- **C-14** `RecommendationFeedback.tsx`: cualquier error de carga (también de red) oculta la pregunta sin reintento; el contrato pide ocultarla en 404/410.
- **C-15** Filtrar por bloqueo en el ranking (`live_entries`) deja huecos en posiciones y un `total` distinto, de lo que se puede inferir un bloqueo. Además `total` cuenta cuentas inactivas que no se listan.
- **C-16** `policy.feedback_rate_per_minute` no se usa (20 fijo en `routers.py`).

## Sin hallazgos en
Identidad solo del token y rol Cupido en las rutas de lectura; feedback de no miembro (404) y miembro sin acceso (410) con `lock_interaction`; sin ids de cuenta ni `score` en los esquemas; logs y ledger sin contenido; concesión única de insignias (lock + PK) y sin reconcesión de revocadas; recálculo concurrente y cola sin interbloqueos aparentes; perfil público exige ejecución vigente y filtros en vivo. No revisé a fondo las pruebas de `tests/reputation/db` ni las de Jest.
