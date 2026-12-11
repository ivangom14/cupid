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
        identity-purge identity-disable identity-enable photos-maintenance photos-check backup restore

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
		uv run uvicorn cupid_api.main:app --reload --host 127.0.0.1 --port 8000 --proxy-headers

# Alias histórico (fases 1–2).
api-dev: api

identity-purge: ## Purga retos/nonces/tokens caducados, cuentas sin verificar >7 días y eventos >180 días
	cd $(API) && uv run python -m cupid_api.modules.identity.cli purge

identity-disable: ## Deshabilita una cuenta y revoca sus sesiones: make identity-disable ID=<uuid>
	cd $(API) && uv run python -m cupid_api.modules.identity.cli disable $(ID)

identity-enable: ## Rehabilita una cuenta deshabilitada: make identity-enable ID=<uuid>
	cd $(API) && uv run python -m cupid_api.modules.identity.cli enable $(ID)

# ---------- Fotos: mantenimiento y copias ----------
# Local por defecto (uv, apps/api/var/media); con API_IN_DOCKER=1 se ejecuta dentro del contenedor `api`.
PHOTOS_CLI = $(if $(API_IN_DOCKER),docker compose exec -T api python -m cupid_api.modules.photos.cli,cd $(API) && uv run python -m cupid_api.modules.photos.cli)

# Photos of `make api` live in apps/api/var/media; with API_IN_DOCKER=1, in the `cupii_media` volume.
BACKUP_MEDIA = $(if $(API_IN_DOCKER),,CUPII_MEDIA_ROOT=$${CUPII_MEDIA_ROOT:-apps/api/var/media})

photos-maintenance: ## Caduca subidas, borra ficheros pendientes y huérfanos, reconcilia filas sin fichero
	$(PHOTOS_CLI) maintenance

photos-check: ## Informe de coherencia BD ↔ ficheros sin cambiar nada (sale con 1 si faltan ficheros)
	$(PHOTOS_CLI) check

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
