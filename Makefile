# cupii — comandos de desarrollo reproducibles. Ejecuta `make help`.
# Flujo diario en el servidor (ver README «Servidor de desarrollo»):
#   make setup && make env TS_HOST=<servidor>.<tailnet>.ts.net   (una vez)
#   make services && make migrate && make api      (terminal 1)
#   make app                                       (terminal 2)
#   make tailnet                                   (una vez; HTTPS privado a la tailnet)
#   make status · make stop                        (nunca borra volúmenes ni datos)
#   make backup · make restore DIR=backups/<fecha> (BD + fotos; ver infra/scripts/{backup,restore}.sh)
.DEFAULT_GOAL := help
API := apps/api
MOBILE := apps/mobile
# TS_HOST (nombre MagicDNS del servidor) se lee de `.env` (lo escribe `make env`) o de la línea de órdenes.
-include .env
export TS_HOST

.PHONY: help setup setup-api setup-mobile env services db-up migrate api api-dev app mobile-web \
        tailnet tailnet-off status stop up \
        api-test api-lint api-typecheck api-format mobile-test mobile-lint mobile-typecheck \
        mobile-export-web check check-api check-mobile contracts contracts-check \
        identity-purge identity-disable identity-enable identity-correct-birth-date admin-mfa-enroll admin-mfa-reset admin-mfa-status photos-maintenance photos-check backup restore \
        matchmaking-seed matchmaking-generate matchmaking-stats quips-stats quips-backfill matchmaking-reconcile matchmaking-clean \
        matchmaking-simulate matchmaking-bench matchmaking-bench-db matchmaking-scenario \
        matchmaking-scenario-reset matchmaking-scenario-show matchmaking-scenario-prefs \
        matchmaking-scenario-seeking-off matchmaking-scenario-seeking-on matchmaking-scenario-add \
        matchmaking-scenario-regenerate matchmaking-e2e \
        evaluations-stats evaluations-reconcile evaluations-cycles evaluations-invalidate \
        evaluations-policy evaluations-seed evaluations-clean evaluations-scenario evaluations-scenario-show \
        evaluations-scenario-reset evaluations-bench-db evaluations-bench evaluations-e2e \
        connections-generate connections-expire connections-stats connections-reconcile connections-purge connections-simulate \
        connections-scenario connections-scenario-show connections-scenario-reset connections-seed connections-clean connections-e2e connections-bench connections-bench-db \
        admin-grant admin-revoke admin-list admin-panel moderation-stats moderation-reconcile moderation-purge moderation-audit-verify \
        moderation-seed moderation-scenario moderation-clean moderation-bench-db moderation-bench safety-stats \
        personas personas-show personas-clean escenario-purge cuentas-prueba cuentas-prueba-show cuentas-prueba-clean \
        reputation-process reputation-reprocess reputation-ranking reputation-stats reputation-anomalies \
        reputation-dismiss-anomaly reputation-revoke-badge reputation-purge \
        rewards-stats rewards-revoke spotlight-rebuild \
        notifications-process notifications-stats notifications-failures notifications-retry \
        notifications-purge

help: ## Muestra esta ayuda
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# ---------- Instalación y configuración ----------
setup: setup-api setup-mobile ## Instala dependencias exactas (uv.lock / package-lock.json)

setup-api:
	cd $(API) && uv sync --frozen

setup-mobile:
	cd $(MOBILE) && npm ci

env: ## Crea .env y apps/api/.env (secreto aleatorio, CORS https://TS_HOST); nunca sobrescribe
	infra/scripts/dev-env.sh $(TS_HOST)

# ---------- Servicios (Docker: PostgreSQL + Mailpit, solo en 127.0.0.1) ----------
services: ## Arranca PostgreSQL y Mailpit y espera a que estén sanos (datos conservados)
	docker compose up -d --wait db mailpit

db-up: services

migrate: ## Aplica migraciones Alembic a la BD de desarrollo
	cd $(API) && uv run alembic upgrade head

stop: ## Detiene todos los contenedores (NO borra volúmenes ni datos)
	docker compose stop

up: ## Alternativa: BD + Mailpit + API en contenedores (migra al arrancar; :8000 en 127.0.0.1)
	@test -f apps/api/.env || { echo "Falta apps/api/.env (AUTH_TOKEN_SECRET obligatorio desde la Fase 13): ejecuta antes 'make env TS_HOST=…'" >&2; exit 2; }
	docker compose up -d --build --wait

status: ## Estado de contenedores, API, Mailpit y `tailscale serve`
	@docker compose ps
	@printf 'API 127.0.0.1:8000 → '; curl -fsS -m 3 http://127.0.0.1:8000/api/v1/health || echo 'no responde'
	@echo
	@printf 'Mailpit 127.0.0.1:8025 → '; curl -fsS -m 3 -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8025/readyz || echo 'no responde'
	@printf 'Metro 127.0.0.1:8081 → '; curl -fsS -m 3 http://127.0.0.1:8081/status || echo 'no responde'
	@echo
	@if command -v tailscale >/dev/null; then tailscale serve status; else echo 'tailscale no instalado'; fi

# ---------- Backend (uv, escucha solo en 127.0.0.1:8000) ----------
api: ## API con identidad real (lee apps/api/.env; correo → Mailpit; fotos en apps/api/var/media). Requiere `make services env`
	@test -f $(API)/.env || (echo "Falta apps/api/.env: ejecuta antes 'make env TS_HOST=…'" && exit 1)
	@mkdir -p -m 700 $(API)/var/media
	cd $(API) && uv run alembic upgrade head
	cd $(API) && APP_ENV=development EMAIL_BACKEND=smtp SMTP_HOST=localhost SMTP_PORT=1025 \
		uv run uvicorn cupid_api.main:app --reload --host 127.0.0.1 --port 8000 --proxy-headers --ws-max-size 65536

# Alias histórico (fases 1–2).
api-dev: api

identity-purge: ## Purga retos/nonces/tokens caducados, cuentas sin verificar >7 días y eventos >180 días
	cd $(API) && uv run python -m cupid_api.modules.identity.cli purge

identity-disable: ## Deshabilita una cuenta y revoca sus sesiones: make identity-disable ID=<uuid>
	cd $(API) && uv run python -m cupid_api.modules.identity.cli disable $(ID)

identity-enable: ## Rehabilita una cuenta deshabilitada: make identity-enable ID=<uuid>
	cd $(API) && uv run python -m cupid_api.modules.identity.cli enable $(ID)

identity-correct-birth-date: ## Soporte: corrige la fecha de nacimiento (auditado; simulacro sin CONFIRM=yes): ID= [DATE=YYYY-MM-DD] REASON=support_verified_error|support_verified_adult|support_verified_minor ACTOR=<tú> [UNLOCK_AGE=1]
	@test -n "$(ID)" -a -n "$(REASON)" -a -n "$(ACTOR)" || (echo "Uso: make identity-correct-birth-date ID=<uuid> DATE=YYYY-MM-DD REASON=… ACTOR=… [UNLOCK_AGE=1] [CONFIRM=yes]" && exit 2)
	cd $(API) && uv run python -m cupid_api.modules.identity.cli correct-birth-date --account $(ID) $(if $(DATE),--date $(DATE),) --reason $(REASON) --actor $(ACTOR) $(if $(UNLOCK_AGE),--unlock-age,) $(if $(filter yes,$(CONFIRM)),--confirm,)

# ---------- Cuentas de prueba controladas (Fase 14; ADR 0032) ----------
# Solo `*full@example.com`. Desarrollo/test: contraseña común `123456ivan`; staging solo con
# TEST_ACCOUNTS_ENABLED=true y su propia TEST_ACCOUNT_PASSWORD; producción: siempre rechazado.
test-account: ## Crea (o adopta sin duplicar) cuentas de prueba: make test-account EMAIL="anafull@example.com otrafull@example.com"
	@test -n "$(EMAIL)" || (echo 'Uso: make test-account EMAIL="xfull@example.com"' && exit 1)
	cd $(API) && uv run python -m cupid_api.modules.identity.cli test-account $(EMAIL)

test-account-password: ## Restablece la contraseña de prueba y cierra sus sesiones: make test-account-password EMAIL=…
	@test -n "$(EMAIL)" || (echo 'Uso: make test-account-password EMAIL="xfull@example.com"' && exit 1)
	cd $(API) && uv run python -m cupid_api.modules.identity.cli test-account-password $(EMAIL)

test-accounts: ## Lista las cuentas de prueba controladas
	cd $(API) && uv run python -m cupid_api.modules.identity.cli test-accounts

# ---------- Fotos: mantenimiento y copias ----------
# Local por defecto (uv, apps/api/var/media); con API_IN_DOCKER=1 se ejecuta dentro del contenedor `api`.
PHOTOS_CLI = $(if $(API_IN_DOCKER),docker compose exec -T api python -m cupid_api.modules.photos.cli,cd $(API) && uv run python -m cupid_api.modules.photos.cli)

# Photos of `make api` live in apps/api/var/media; with API_IN_DOCKER=1, in the `cupii_media` volume.
BACKUP_MEDIA = $(if $(API_IN_DOCKER),,CUPII_MEDIA_ROOT=$${CUPII_MEDIA_ROOT:-apps/api/var/media})

photos-maintenance: ## Caduca subidas, borra ficheros pendientes y huérfanos, reconcilia filas sin fichero
	$(PHOTOS_CLI) maintenance

photos-check: ## Informe de coherencia BD ↔ ficheros sin cambiar nada (sale con 1 si faltan ficheros)
	$(PHOTOS_CLI) check

# ---------- Emparejamiento (Fase 5): datos sintéticos, motor y rendimiento ----------
# Solo desarrollo/pruebas (se niegan con APP_ENV staging/production o una BD que no parezca de desarrollo).
# Usan DATABASE_URL (apps/api/.env). Cuentas sintéticas: mm-<DATASET>-<n>@example.com; contraseña aleatoria
# mostrada una vez o la de SYNTHETIC_PASSWORD. Detalle y cifras: docs/matchmaking/performance.md.
MM_CLI := cd $(API) && uv run python -m cupid_api.modules.matchmaking.cli
MM_DEV := cd $(API) && uv run python -m cupid_api.devtools.matchmaking
USERS ?= 1000
SEED ?= 1
DATASET ?= dev
PHOTOS ?= 0
BENCH_DATABASE_URL ?= postgresql+psycopg://cupid:cupid_dev_password@127.0.0.1:5432/cupid_bench
E2E_DATABASE_URL ?= postgresql+psycopg://cupid:cupid_dev_password@127.0.0.1:5432/cupid_e2e5
# Phase 13 (B-03): APP_ENV is mandatory and development needs an explicit AUTH_TOKEN_SECRET. The E2E
# and benchmark targets set both (random secret per `make` run, never stored).
DEVDB_TARGETS := matchmaking-bench-db matchmaking-bench matchmaking-e2e evaluations-bench-db evaluations-bench \
	evaluations-e2e connections-bench-db connections-bench connections-e2e chat-e2e-db chat-e2e \
	moderation-bench-db moderation-bench moderation-e2e
RUN_SECRET := $(shell python3 -c 'import secrets; print(secrets.token_urlsafe(48))')
$(DEVDB_TARGETS): export APP_ENV := development
$(DEVDB_TARGETS): export AUTH_TOKEN_SECRET := $(RUN_SECRET)

matchmaking-seed: ## Siembra cuentas sintéticas: USERS=1000 SEED=1 DATASET=dev PHOTOS=1 (ficheros reales; 0 = filas sin fichero) DRY_RUN=1 SEED_ARGS="--dense-madrid"
	$(MM_DEV).seed --users $(USERS) --seed $(SEED) --dataset $(DATASET) \
		$(if $(filter 1,$(PHOTOS)),--with-photos,--no-photo-files) $(if $(DRY_RUN),--dry-run,--yes) $(SEED_ARGS)

matchmaking-generate: ## Una pasada de generación de parejas (ARGS="--max-seeds 200")
	$(MM_CLI) generate $(ARGS)

matchmaking-stats: ## Contadores agregados del motor (nunca datos de personas)
	$(MM_CLI) stats $(ARGS)

quips-stats: ## Frases de Cupido: recuentos por estado, proveedor y error, y llamadas de hoy (nunca textos ni parejas)
	$(MM_CLI) quips-stats

quips-backfill: ## Genera las frases que faltan de las parejas con asignaciones abiertas (llamadas de pago si LLM_ENABLED=true; LIMIT=N opcional)
	$(MM_CLI) quips-backfill $(if $(LIMIT),--limit $(LIMIT))

matchmaking-reconcile: ## Relee de perfiles/cuentas el índice de candidatos hasta terminar
	$(MM_CLI) reconcile

matchmaking-clean: ## Borra SOLO el dataset sintético DATASET=… (sin CONFIRM=yes solo muestra qué borraría)
	@test "$(DATASET)" != "" || (echo "Indica DATASET=<nombre>" && exit 1)
	$(MM_DEV).clean --dataset $(DATASET) $(if $(filter yes,$(CONFIRM)),--yes,--dry-run)

matchmaking-simulate: ## Simulaciones en memoria de estrategias y parámetros (SIM_ARGS="--scenario all")
	$(MM_DEV).simulate $(SIM_ARGS)

matchmaking-bench-db: ## Crea y migra las BD cupid_bench y cupid_e2e5 (Docker; en volúmenes nuevos ya las crea infra/postgres/init/02)
	for db in cupid_bench cupid_e2e5; do \
		docker compose exec -T db psql -U $${POSTGRES_USER:-cupid} -d postgres -c "CREATE DATABASE $$db" || true; \
		docker compose exec -T db psql -U $${POSTGRES_USER:-cupid} -d $$db -c "CREATE EXTENSION IF NOT EXISTS postgis"; \
	done
	cd $(API) && DATABASE_URL=$(BENCH_DATABASE_URL) uv run alembic upgrade head
	cd $(API) && DATABASE_URL=$(E2E_DATABASE_URL) uv run alembic upgrade head

matchmaking-bench: ## Rendimiento en PostgreSQL real (cupid_bench): SIZES=100,1000,10000 SCENARIOS=dense,sparse,restrictive; borra el dataset `bench`
	cd $(API) && DATABASE_URL=$(BENCH_DATABASE_URL) uv run python -m cupid_api.devtools.matchmaking.bench \
		--sizes $(or $(SIZES),100,1000,10000) --scenarios $(or $(SCENARIOS),dense,sparse,restrictive) --yes $(BENCH_ARGS)

matchmaking-scenario: ## Escenario de aceptación del iPhone (dataset `escenario`, fotos de la demo). Fija SYNTHETIC_PASSWORD para una clave conocida
	$(MM_DEV).scenario setup --yes

matchmaking-scenario-reset: ## Borra y rehace el escenario
	$(MM_DEV).scenario reset --yes

matchmaking-scenario-show: ## Cuentas, quién es visible y parejas activas del escenario
	$(MM_DEV).scenario show

matchmaking-scenario-prefs: ## Paso: cambia preferencias de un candidato (ProfileService): WHO=Nuria ARGS="--age-min 40 --age-max 50"
	$(MM_DEV).scenario change-prefs --who $(WHO) $(ARGS) --yes

matchmaking-scenario-seeking-off: ## Paso: desactiva «Busco pareja» de WHO=Lucía
	$(MM_DEV).scenario seeking-off --who $(WHO) --yes

matchmaking-scenario-seeking-on: ## Paso: reactiva «Busco pareja» de WHO=Lucía
	$(MM_DEV).scenario seeking-on --who $(WHO) --yes

matchmaking-scenario-add: ## Paso: añade COUNT=4 candidatos nuevos (luego matchmaking-scenario-regenerate)
	$(MM_DEV).scenario add-candidates --count $(or $(COUNT),4) --yes

matchmaking-scenario-regenerate: ## Paso: genera las parejas de los candidatos nuevos
	$(MM_DEV).scenario regenerate --yes

matchmaking-e2e: ## E2E real (uvicorn + PostgreSQL cupid_e2e5 propia; antes make matchmaking-bench-db): siembra, asigna, invalida, reinicia
	cd $(API) && DATABASE_URL=$(E2E_DATABASE_URL) uv run alembic upgrade head
	cd $(API) && DATABASE_URL=$(E2E_DATABASE_URL) uv run python ../../infra/e2e/phase5_matchmaking.py

# ---------- Evaluaciones comunitarias (Fase 6; ADR 0017/0018) ----------
# Operación sobre la BD de DATABASE_URL; nunca datos de personas (solo cifras e ids).
EV_CLI := cd $(API) && uv run python -m cupid_api.modules.evaluations.cli

evaluations-stats: ## Agregados de evaluaciones: votos, ciclos, estados de respaldo, señales (ARGS="--json")
	$(EV_CLI) stats $(ARGS)

evaluations-reconcile: ## Reconstruye agregados desde los votos y compara; FIX=yes corrige (sin FIX solo informa)
	$(EV_CLI) reconcile $(if $(filter yes,$(FIX)),--fix,)

evaluations-cycles: ## Una pasada que abre los ciclos de evaluación que toquen (cambios materiales, caducidad)
	$(EV_CLI) cycles

evaluations-invalidate: ## Invalida votos: EVALUATION=<id> o CUPID=<id>, REASON=fraud_confirmed|technical_error, ACTOR=<quién>; CONFIRM=yes aplica (sin él, simulacro)
	@test "$(ACTOR)" != "" || (echo "Indica ACTOR=<operador>" && exit 1)
	@test "$(REASON)" != "" || (echo "Indica REASON=fraud_confirmed|technical_error" && exit 1)
	@test "$(EVALUATION)$(CUPID)" != "" || (echo "Indica EVALUATION=<id> o CUPID=<id>" && exit 1)
	$(EV_CLI) invalidate $(if $(EVALUATION),--evaluation $(EVALUATION),) $(if $(CUPID),--cupid $(CUPID),) \
		--reason $(REASON) --actor "$(ACTOR)" $(if $(filter yes,$(CONFIRM)),--confirm,)

evaluations-policy: ## Política de evaluaciones activa, su huella SHA-256 y el historial de versiones (REGISTER=yes la registra)
	$(EV_CLI) policy $(if $(filter yes,$(REGISTER)),--register,)

# Datos sintéticos, escenario, rendimiento y E2E de la Fase 6 (solo desarrollo; docs/evaluations/performance.md).
# Se niegan con APP_ENV staging/production o una BD que no sea local cupid*. Solo tocan votos de cuentas marcadas.
EV_DEV := cd $(API) && uv run python -m cupid_api.devtools.evaluations
EV_DATASET ?= escenario
E2E6_DATABASE_URL ?= postgresql+psycopg://cupid:cupid_dev_password@127.0.0.1:5432/cupid_e2e6

evaluations-seed: ## Votos sintéticos con los servicios reales: EV_DATASET=escenario CUPIDS=8 VOTES=10 (DRY_RUN=1 simula)
	$(EV_DEV).seed --dataset $(EV_DATASET) --cupids $(or $(CUPIDS),8) --votes-per-cupid $(or $(VOTES),10) $(if $(DRY_RUN),--dry-run,--yes)

evaluations-clean: ## Borra SOLO los votos de cuentas sintéticas de EV_DATASET (por defecto escenario) y reconcilia; sin CONFIRM=yes es un simulacro
	$(EV_DEV).clean --dataset $(EV_DATASET) $(if $(filter yes,$(CONFIRM)),--yes,--dry-run)

evaluations-scenario: ## Escenario del iPhone: dataset `escenario` + Cupidos extra + votos previos (EXTRA=6 PREFILL=4); imprime qué probar
	$(EV_DEV).scenario setup --yes --extra-cupids $(or $(EXTRA),6) --prefill $(or $(PREFILL),4)

evaluations-scenario-show: ## Parejas del escenario con sus votos y estado (vista de operador) e instrucciones
	$(EV_DEV).scenario show

evaluations-scenario-reset: ## Borra votos y escenario y lo rehace
	$(EV_DEV).scenario reset --yes --extra-cupids $(or $(EXTRA),6) --prefill $(or $(PREFILL),4)

evaluations-bench-db: ## Crea y migra cupid_bench, cupid_e2e5 y cupid_e2e6 (Docker; en volúmenes nuevos ya las crea infra/postgres/init/02)
	for db in cupid_bench cupid_e2e5 cupid_e2e6; do \
		docker compose exec -T db psql -U $${POSTGRES_USER:-cupid} -d postgres -c "CREATE DATABASE $$db" || true; \
		docker compose exec -T db psql -U $${POSTGRES_USER:-cupid} -d $$db -c "CREATE EXTENSION IF NOT EXISTS postgis"; \
	done
	for url in $(BENCH_DATABASE_URL) $(E2E_DATABASE_URL) $(E2E6_DATABASE_URL); do \
		(cd $(API) && DATABASE_URL=$$url uv run alembic upgrade head); \
	done

evaluations-bench: ## Rendimiento de evaluaciones en cupid_bench: SIZES=1000,10000,100000,1000000 (usa los pares de la base; BENCH_ARGS="--out /tmp/ev.json")
	cd $(API) && DATABASE_URL=$(BENCH_DATABASE_URL) uv run python -m cupid_api.devtools.evaluations.bench \
		--sizes $(or $(SIZES),1000,10000,100000) --yes $(BENCH_ARGS)

evaluations-e2e: ## E2E real de la Fase 6 (uvicorn + PostgreSQL cupid_e2e6 propia; antes make evaluations-bench-db)
	cd $(API) && DATABASE_URL=$(E2E6_DATABASE_URL) uv run alembic upgrade head
	cd $(API) && DATABASE_URL=$(E2E6_DATABASE_URL) uv run python ../../infra/e2e/phase6_evaluations.py

# Recomendaciones y conexiones (Fase 7B; docs/connections/simulations.md). Operaciones locales sobre la base configurada.
CONN_CLI := cd $(API) && uv run python -m cupid_api.modules.connections.cli

connections-generate: ## Una pasada de generación de oportunidades desde las parejas respaldadas (ARGS="--max-batches 5")
	$(CONN_CLI) generate $(ARGS)

connections-expire: ## Cierra las oportunidades caducadas (hasta agotarlas)
	$(CONN_CLI) expire

connections-stats: ## Embudo: parejas, oportunidades, participaciones, personas, matches y días (ARGS="--json")
	$(CONN_CLI) stats $(ARGS)

connections-reconcile: ## Detecta incoherencias (sin FIX solo informa y falla); FIX=yes crea las oportunidades que faltan, libera bloqueos huérfanos y cierra vencidas
	$(CONN_CLI) reconcile $(if $(filter yes,$(FIX)),--fix,)

connections-purge: ## Borra operaciones y eventos más viejos que su retención (30 días)
	$(CONN_CLI) purge

connections-simulate: ## Simulación sintética del ciclo completo (hipótesis, no previsiones; OUT=/tmp/conexiones.md; QUICK=1 reducida)
	cd $(API) && uv run python -m cupid_api.devtools.connections.simulate $(if $(QUICK),--quick,) $(if $(OUT),--out $(OUT),)

# Escenario, datos sintéticos, E2E y rendimiento de la Fase 7 (solo desarrollo; docs/connections/performance.md).
# Se niegan con APP_ENV staging/production o una BD que no sea local cupid*. Solo tocan cuentas marcadas.
CONN_DEV := cd $(API) && uv run python -m cupid_api.devtools.connections
E2E7_DATABASE_URL ?= postgresql+psycopg://cupid:cupid_dev_password@127.0.0.1:5432/cupid_e2e7
BENCH7_DATABASE_URL ?= postgresql+psycopg://cupid:cupid_dev_password@127.0.0.1:5432/cupid_bench7

connections-scenario: ## Escenario del iPhone: dataset `escenario` + Cupidos + 3 parejas respaldadas con su oportunidad (PRE_ACCEPT=Lucía deja a Lucía ya interesada)
	$(CONN_DEV).scenario setup --yes $(if $(PRE_ACCEPT),--pre-accept $(PRE_ACCEPT),)

connections-scenario-show: ## Parejas respaldadas, oportunidades, decisiones y matches del escenario (vista de operador)
	$(CONN_DEV).scenario show

connections-scenario-reset: ## Borra conexiones y votos del escenario y lo rehace (PRE_ACCEPT=Lucía opcional)
	$(CONN_DEV).scenario reset --yes $(if $(PRE_ACCEPT),--pre-accept $(PRE_ACCEPT),)

connections-seed: ## Respaldo + oportunidades (+ decisiones) con los servicios reales: TARGETS="Lucía:Hugo" PRE_ACCEPT=Lucía PRE_DECLINE=Nuria (DRY_RUN=1 simula)
	$(CONN_DEV).seed --dataset $(EV_DATASET) $(foreach t,$(TARGETS),--target $(t)) $(foreach p,$(PRE_ACCEPT),--pre-accept $(p)) \
		$(foreach p,$(PRE_DECLINE),--pre-decline $(p)) $(if $(DRY_RUN),--dry-run,--yes)

connections-clean: ## Borra SOLO matches/oportunidades entre cuentas sintéticas de EV_DATASET y libera los bloqueos; sin CONFIRM=yes es un simulacro
	$(CONN_DEV).clean --dataset $(EV_DATASET) $(if $(filter yes,$(CONFIRM)),--yes,--dry-run)

connections-bench-db: ## Crea y migra cupid_e2e7 y cupid_bench7 (Docker; en volúmenes nuevos conviene crearlas a mano si no existen)
	for db in cupid_e2e7 cupid_bench7; do \
		docker compose exec -T db psql -U $${POSTGRES_USER:-cupid} -d postgres -c "CREATE DATABASE $$db" || true; \
		docker compose exec -T db psql -U $${POSTGRES_USER:-cupid} -d $$db -c "CREATE EXTENSION IF NOT EXISTS postgis"; \
	done
	for url in $(E2E7_DATABASE_URL) $(BENCH7_DATABASE_URL); do \
		(cd $(API) && DATABASE_URL=$$url uv run alembic upgrade head); \
	done

connections-e2e: ## E2E real de la Fase 7 (uvicorn + PostgreSQL cupid_e2e7 propia; antes make connections-bench-db)
	cd $(API) && DATABASE_URL=$(E2E7_DATABASE_URL) uv run alembic upgrade head
	cd $(API) && DATABASE_URL=$(E2E7_DATABASE_URL) uv run python ../../infra/e2e/phase7_connections.py

connections-bench: ## Rendimiento de recomendaciones y matches en cupid_bench7: SIZES=1000,10000,100000[,1000000] (BENCH_ARGS="--out /tmp/conn.json")
	cd $(API) && DATABASE_URL=$(BENCH7_DATABASE_URL) uv run python -m cupid_api.devtools.connections.bench \
		--sizes $(or $(SIZES),1000,10000,100000) --yes $(BENCH_ARGS)

# Personas de prueba para TUS cuentas (solo desarrollo; dataset `personas`, cupid_api/devtools/people.py).
# Correos maria1@, javier1@, elena1@… (DOMINIO=example.com), contraseña SYNTHETIC_PASSWORD, ambos roles y
# fotos de la demo. Aparecen en el Cupido de PARA y, respaldadas por votos reales, en su «Para ti».
PEOPLE_DEV := cd $(API) && uv run python -m cupid_api.devtools.people

personas: ## Crea (o amplía hasta) COUNT=20 personas para PARA="tu@correo,otra@cuenta" (INTERESADAS=1: ya pulsaron «Me interesa»; DOMINIO=example.com)
	$(PEOPLE_DEV) setup --count $(or $(COUNT),20) --domain $(or $(DOMINIO),example.com) \
		$(if $(PARA),--para "$(PARA)",) $(if $(INTERESADAS),--interesados,) --yes

personas-show: ## Lista las personas de prueba y qué ve cada cuenta de PARA
	$(PEOPLE_DEV) show $(if $(PARA),--para "$(PARA)",)

personas-clean: ## Borra TODAS las personas de prueba y lo que generaron (sin CONFIRM=yes es un simulacro)
	$(PEOPLE_DEV) clean $(if $(filter yes,$(CONFIRM)),--yes,)

# Cuentas de prueba controladas *full@example.com (Fase 14, ADR 0032; docs/TEST_ACCOUNTS.md): las 10
# cuentas del propietario con actividad real (dataset `completa`, cupid_api/devtools/showcase.py).
# Solo desarrollo/test: se marcan `is_test_account`, no reciben correos y su contraseña común es la de
# TEST_ACCOUNT_PASSWORD (por defecto 123456ivan, solo fuera de producción).
SHOWCASE_DEV := cd $(API) && uv run python -m cupid_api.devtools.showcase

cuentas-prueba: ## Las 10 cuentas *full@example.com con votos, recomendaciones, matches, chats y ranking (idempotente; docs/TEST_ACCOUNTS.md)
	cd $(API) && uv run alembic upgrade head
	$(SHOWCASE_DEV) setup --yes

cuentas-prueba-show: ## Las 10 cuentas de prueba con su nivel, ranking, matches y recomendaciones
	$(SHOWCASE_DEV) show

cuentas-prueba-clean: ## Borra las 10 cuentas de prueba y todo lo que generaron (sin CONFIRM=yes es un simulacro)
	$(SHOWCASE_DEV) clean $(if $(filter yes,$(CONFIRM)),--yes,)

escenario-purge: ## Borra el escenario antiguo (cuentas mm-escenario-N, sus votos y conexiones); sin CONFIRM=yes es un simulacro
	$(PEOPLE_DEV) purge-dataset escenario $(if $(filter yes,$(CONFIRM)),--yes,)

# Chat privado (Fase 9; docs/phases/09-private-chat.md). E2E real con WebSockets sobre una BD propia (cupid_e2e9).
E2E9_DATABASE_URL ?= postgresql+psycopg://cupid:cupid_dev_password@127.0.0.1:5432/cupid_e2e9

chat-e2e-db: ## Crea y migra cupid_e2e9 (Docker; en volúmenes nuevos conviene crearla a mano si no existe)
	docker compose exec -T db psql -U $${POSTGRES_USER:-cupid} -d postgres -c "CREATE DATABASE cupid_e2e9" || true
	docker compose exec -T db psql -U $${POSTGRES_USER:-cupid} -d cupid_e2e9 -c "CREATE EXTENSION IF NOT EXISTS postgis"
	cd $(API) && DATABASE_URL=$(E2E9_DATABASE_URL) uv run alembic upgrade head

chat-e2e: ## E2E real de la Fase 9 (uvicorn + PostgreSQL cupid_e2e9 propia; antes make chat-e2e-db)
	cd $(API) && DATABASE_URL=$(E2E9_DATABASE_URL) uv run alembic upgrade head
	cd $(API) && DATABASE_URL=$(E2E9_DATABASE_URL) uv run python ../../infra/e2e/chat_e2e.py

# Reputación, niveles, insignias y ranking (Fase 10; ADR 0025). Operaciones locales; sin datos personales en la salida.
REP_CLI := cd $(API) && uv run python -m cupid_api.modules.reputation.cli

reputation-process: ## Una pasada: captura cambios, recalcula la cola y refresca el ranking
	$(REP_CLI) process

reputation-reprocess: ## Recalcula desde los datos de origen: CUPID=<id> o ALL=yes (queda en el ledger)
	$(REP_CLI) reprocess $(if $(filter yes,$(ALL)),--all,--cupid "$(CUPID)") $(if $(ACTOR),--actor "$(ACTOR)",)

reputation-ranking: ## Reconstruye la clasificación ahora
	$(REP_CLI) ranking

reputation-stats: ## Agregados por nivel, elegibles y anomalías abiertas (ARGS="--json")
	$(REP_CLI) stats $(ARGS)

reputation-anomalies: ## Anomalías antiabuso abiertas (solo ids)
	$(REP_CLI) anomalies

reputation-dismiss-anomaly: ## Descarta una anomalía: ID=<n> ACTOR=<operador>
	$(REP_CLI) dismiss-anomaly --id "$(ID)" --actor "$(ACTOR)"

reputation-revoke-badge: ## Revoca una insignia: CUPID= BADGE= REASON=fraud_confirmed|technical_error ACTOR= CONFIRM=yes (sin CONFIRM, simulacro)
	$(REP_CLI) revoke-badge --cupid "$(CUPID)" --badge "$(BADGE)" --reason "$(REASON)" --actor "$(ACTOR)" $(if $(filter yes,$(CONFIRM)),--confirm,)

reputation-purge: ## Retención: ledger (730 días), historial (400 días) y ejecuciones del ranking
	$(REP_CLI) purge

# Recompensas y «Descubrir Cupidos» (Fase 11; ADR 0026). `reputation-process` ya incluye la caducidad y las ejecuciones.
rewards-stats: ## Concesiones por recompensa, ventanas activas y distribución de apariciones (ARGS="--json")
	$(REP_CLI) rewards-stats $(ARGS)

rewards-revoke: ## Revoca una recompensa: CUPID= REWARD= [OCCURRENCE=] REASON=fraud_confirmed|technical_error ACTOR= CONFIRM=yes (sin CONFIRM, simulacro)
	$(REP_CLI) rewards-revoke --cupid "$(CUPID)" --reward "$(REWARD)" $(if $(OCCURRENCE),--occurrence "$(OCCURRENCE)",) --reason "$(REASON)" --actor "$(ACTOR)" $(if $(filter yes,$(CONFIRM)),--confirm,)

spotlight-rebuild: ## Reconstruye ya «Descubrir Cupidos»
	$(REP_CLI) spotlight

# Seguridad y moderación (Fase 8; docs/phases/08-trust-safety-and-moderation.md). Los roles SOLO se conceden aquí (nunca por API).
MOD_CLI := cd $(API) && uv run python -m cupid_api.modules.moderation.cli
MOD_DEV := cd $(API) && uv run python -m cupid_api.devtools.moderation
BENCH8_DATABASE_URL ?= postgresql+psycopg://cupid:cupid_dev_password@127.0.0.1:5432/cupid_bench8
E2E8_DATABASE_URL ?= postgresql+psycopg://cupid:cupid_dev_password@127.0.0.1:5432/cupid_e2e8

admin-grant: ## Concede un rol de moderación: ID=<accountId> ROLE=moderator|supervisor|admin [NOTE=…]
	@test -n "$(ID)" -a -n "$(ROLE)" || (echo "Uso: make admin-grant ID=<accountId> ROLE=moderator|supervisor|admin" && exit 2)
	$(MOD_CLI) grant $(ID) $(ROLE) $(if $(NOTE),--note "$(NOTE)",)

admin-mfa-enroll: ## Alta TOTP de una cuenta con rol (muestra secreto y códigos UNA vez): ID=<accountId>
	@test -n "$(ID)" || (echo "Uso: make admin-mfa-enroll ID=<accountId>" && exit 2)
	$(MOD_CLI) mfa-enroll --account $(ID)

admin-mfa-reset: ## Borra el factor TOTP, códigos y sesiones elevadas: ID=<accountId> CONFIRM=yes
	@test -n "$(ID)" -a "$(CONFIRM)" = "yes" || (echo "Uso: make admin-mfa-reset ID=<accountId> CONFIRM=yes" && exit 2)
	$(MOD_CLI) mfa-reset --account $(ID) --confirm

admin-mfa-status: ## Estado de los factores TOTP (sin secretos): [ID=<accountId>]
	$(MOD_CLI) mfa-status $(if $(ID),--account $(ID),)

admin-revoke: ## Revoca un rol (efecto en la siguiente petición): ID=<accountId> ROLE=…
	@test -n "$(ID)" -a -n "$(ROLE)" || (echo "Uso: make admin-revoke ID=<accountId> ROLE=…" && exit 2)
	$(MOD_CLI) revoke $(ID) $(ROLE) $(if $(NOTE),--note "$(NOTE)",)

admin-list: ## Roles de moderación vigentes
	$(MOD_CLI) list

admin-panel: ## Muestra la URL del panel administrativo (solo tailnet; requiere ADMIN_PANEL_ENABLED=true en el servidor)
	@echo "Panel: https://$(TS_HOST):8443/admin/   (inicia sesión con una cuenta a la que hayas concedido un rol)"

moderation-stats: ## Agregados de moderación (ARGS="--days 30 --json --include-synthetic")
	$(MOD_CLI) stats $(ARGS)

moderation-reconcile: ## Cierra medidas vencidas y reconcilia restricciones (moderación + seguridad)
	$(MOD_CLI) reconcile
	cd $(API) && uv run python -m cupid_api.modules.safety.cli reconcile

moderation-purge: ## Purga pruebas, notas y descripciones vencidas y el registro de auditoría vencido
	$(MOD_CLI) purge

moderation-audit-verify: ## Recalcula la cadena de hashes de la auditoría (sale con 1 si se ha roto)
	$(MOD_CLI) audit-verify

safety-stats: ## Agregados de bloqueos y restricciones
	cd $(API) && uv run python -m cupid_api.modules.safety.cli stats $(ARGS)

moderation-seed: ## Denuncias sintéticas con el servicio real sobre el escenario de la Fase 7 (SCENARIOS=A,B,C,D,E; DRY_RUN=1 simula)
	$(MOD_DEV).seed --dataset $(EV_DATASET) $(if $(SCENARIOS),--scenario $(SCENARIOS),) $(if $(DRY_RUN),--dry-run,--yes)

moderation-scenario: ## Escenario de moderación (denuncias A-E) sobre el dataset del iPhone
	$(MOD_DEV).scenario setup --dataset $(EV_DATASET) --yes

moderation-clean: ## Borra SOLO filas synthetic de moderación; sin CONFIRM=yes es un simulacro
	$(MOD_DEV).clean $(if $(filter yes,$(CONFIRM)),--yes,)

moderation-bench-db: ## Crea y migra cupid_bench8 y cupid_e2e8 (Docker)
	for db in cupid_bench8 cupid_e2e8; do \
		docker compose exec -T db psql -U $${POSTGRES_USER:-cupid} -d postgres -c "CREATE DATABASE $$db" || true; \
		docker compose exec -T db psql -U $${POSTGRES_USER:-cupid} -d $$db -c "CREATE EXTENSION IF NOT EXISTS postgis"; \
	done
	cd $(API) && DATABASE_URL=$(BENCH8_DATABASE_URL) uv run alembic upgrade head
	cd $(API) && DATABASE_URL=$(E2E8_DATABASE_URL) uv run alembic upgrade head

moderation-e2e: ## E2E real de la Fase 8 (uvicorn + PostgreSQL cupid_e2e8 propia; antes make moderation-bench-db)
	cd $(API) && DATABASE_URL=$(E2E8_DATABASE_URL) uv run alembic upgrade head
	cd $(API) && DATABASE_URL=$(E2E8_DATABASE_URL) uv run python ../../infra/e2e/phase8_trust_safety.py

moderation-bench: ## Rendimiento de las lecturas de moderación en cupid_bench8 (BENCH_ARGS="--out /tmp/mod.json")
	cd $(API) && DATABASE_URL=$(BENCH8_DATABASE_URL) uv run python -m cupid_api.devtools.moderation.bench $(BENCH_ARGS)

# E2E de la API y prueba de carga (Fase 13). Bases propias cupid_e2e*/cupid_load que se recrean.
.PHONY: e2e load-test
e2e: ## Todos los E2E de la API (TARGETS="phase5 chat"; E2E_ADMIN=su si `cupid` no puede crear extensiones)
	infra/e2e/run_all.sh $(TARGETS)

LOAD_USERS := $(if $(filter command line,$(origin USERS)),$(USERS),100)

load-test: ## Prueba de carga HTTP local (USERS=100 DURATION=60; BD cupid_load). Ver infra/load/README.md
	cd $(API) && uv run python ../../infra/load/load_test.py --users $(LOAD_USERS) --duration $(or $(DURATION),60) $(LOAD_ARGS)

backup: ## Copia BD (pg_dump -Fc) y después fotos + manifiesto en backups/<fecha>/ (Docker o CUPII_DB_URL)
	$(BACKUP_MEDIA) infra/scripts/backup.sh $(BACKUP_DIR)

restore: ## Restaura una copia: make restore DIR=backups/<fecha> (pide confirmar el nombre de la BD)
	@test -n "$(DIR)" || (echo "Uso: make restore DIR=backups/<fecha>" && exit 1)
	$(BACKUP_MEDIA) infra/scripts/restore.sh $(DIR)

api-test: ## Pruebas del backend (requiere `make services`)
	cd $(API) && uv run pytest

api-lint:
	cd $(API) && uv run ruff check . && uv run ruff format --check .

api-typecheck:
	cd $(API) && uv run mypy src tests

api-format: ## Formatea y corrige el backend
	cd $(API) && uv run ruff format . && uv run ruff check --fix .

# ---------- Móvil ----------
# Metro solo en 127.0.0.1:8081. Con TS_HOST, la app llama a https://TS_HOST:8443 y Expo Go descarga el
# bundle por https://TS_HOST (`tailscale serve`), sin abrir puertos en la red.
app: ## Expo (web y Expo Go) → https://TS_HOST en el iPhone; sin TS_HOST, http://localhost:8081
	cd $(MOBILE) && if [ -n "$(TS_HOST)" ]; then \
		EXPO_PUBLIC_API_URL=https://$(TS_HOST):8443 EXPO_PACKAGER_PROXY_URL=https://$(TS_HOST) \
		npx expo start --localhost --clear; \
	else npx expo start --localhost; fi

mobile-web: ## App solo en este equipo (http://localhost:8081, API http://localhost:8000)
	cd $(MOBILE) && npx expo start --localhost --web

# ---------- Tailscale (HTTPS privado a la tailnet; nunca `funnel`) ----------
tailnet: ## Publica por HTTPS en la tailnet: app :443, API :8443, Mailpit :8025 (requiere TS_HOST)
	@test -n "$(TS_HOST)" || (echo "Falta TS_HOST: make env TS_HOST=<servidor>.<tailnet>.ts.net" && exit 1)
	sudo tailscale serve --bg --https=443  http://127.0.0.1:8081
	sudo tailscale serve --bg --https=8443 http://127.0.0.1:8000
	sudo tailscale serve --bg --https=8025 http://127.0.0.1:8025
	tailscale serve status

tailnet-off: ## Retira todas las publicaciones de `tailscale serve`
	sudo tailscale serve reset

mobile-test:
	cd $(MOBILE) && npm test -- --ci

mobile-lint:
	cd $(MOBILE) && npm run lint && npm run format:check

mobile-typecheck:
	cd $(MOBILE) && npm run typecheck

mobile-export-web: ## Build web estático de verificación (dist/)
	cd $(MOBILE) && npx expo export --platform web

# ---------- Contratos (fuente de verdad: apps/api) ----------
contracts: ## Regenera contracts/*.json (OpenAPI + catálogo) y los tipos TS de la app
	cd $(API) && uv run python -m cupid_api.contracts export
	cd $(MOBILE) && npm run contracts:generate

contracts-check: ## Falla si los contratos o los tipos generados no están al día
	cd $(API) && uv run python -m cupid_api.contracts check
	cd $(MOBILE) && npm run contracts:check

# ---------- Calidad ----------
check-api: api-lint api-typecheck api-test
check-mobile: mobile-lint mobile-typecheck mobile-test
check: check-api contracts-check check-mobile ## Todo lo que ejecuta la CI (requiere `make services`)

# Notificaciones (Fase 12; ADR 0027). Nada de esto lista personas, tokens ni textos.
NTF_CLI := cd $(API) && uv run python -m cupid_api.modules.notifications.cli

notifications-process: ## Una pasada: captura eventos, procesa, envía (según PUSH_PROVIDER) y recibos
	$(NTF_CLI) process

notifications-stats: ## Eventos y envíos por estado, dispositivos activos (ARGS="--json")
	$(NTF_CLI) stats $(ARGS)

notifications-failures: ## Códigos de error de envíos fallidos (ARGS="--hours 24")
	$(NTF_CLI) failures $(ARGS)

notifications-retry: ## Reencola fallidos: WHAT=events|deliveries CONFIRM=yes (sin CONFIRM, simulacro)
	$(NTF_CLI) retry $(if $(filter deliveries,$(WHAT)),--deliveries,--events) $(if $(filter yes,$(CONFIRM)),--confirm,)

notifications-purge: ## Retención (notificaciones 180/365 días, eventos y envíos 30)
	$(NTF_CLI) purge
