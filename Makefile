# cupii — comandos de desarrollo reproducibles. Ejecuta `make help`.
.DEFAULT_GOAL := help
API := apps/api
MOBILE := apps/mobile

.PHONY: help setup setup-api setup-mobile db-up db-down db-logs migrate up down \
        api-dev api-sandbox api-test api-lint api-typecheck api-format \
        mobile-dev mobile-web mobile-test mobile-lint mobile-typecheck mobile-export-web \
        check check-api check-mobile contracts contracts-check

help: ## Muestra esta ayuda
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# ---------- Instalación ----------
setup: setup-api setup-mobile ## Instala dependencias exactas (uv.lock / package-lock.json)

setup-api:
	cd $(API) && uv sync --frozen

setup-mobile:
	cd $(MOBILE) && npm ci

# ---------- Base de datos / Docker ----------
db-up: ## Arranca PostgreSQL (Docker) y espera a que esté sano
	docker compose up -d --wait db

db-down: ## Detiene los contenedores (conserva los datos)
	docker compose down

db-logs: ## Logs de PostgreSQL
	docker compose logs -f db

migrate: ## Aplica migraciones a la BD de desarrollo
	cd $(API) && uv run alembic upgrade head

up: ## Arranca BD + API en Docker (http://localhost:8000)
	docker compose up -d --build --wait

down: ## Detiene todo (conserva los datos)
	docker compose down

# ---------- Backend ----------
api-dev: migrate ## API local con recarga (requiere db-up)
	cd $(API) && uv run uvicorn cupid_api.main:app --reload --host 127.0.0.1 --port 8000

api-sandbox: migrate ## API local + sandbox /api/v1/me/* (X-Dev-User-Id; NO es autenticación)
	cd $(API) && APP_ENV=development DEV_SANDBOX_ENABLED=true uv run uvicorn cupid_api.main:app --reload --host 127.0.0.1 --port 8000

api-test: ## Pruebas del backend (requiere db-up)
	cd $(API) && uv run pytest

api-lint:
	cd $(API) && uv run ruff check . && uv run ruff format --check .

api-typecheck:
	cd $(API) && uv run mypy src tests

api-format: ## Formatea y corrige el backend
	cd $(API) && uv run ruff format . && uv run ruff check --fix .

# ---------- Móvil ----------
mobile-dev: ## Expo dev server (QR para Expo Go)
	cd $(MOBILE) && npx expo start

mobile-web: ## App en el navegador (http://localhost:8081)
	cd $(MOBILE) && npx expo start --web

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
check: check-api contracts-check check-mobile ## Todo lo que ejecuta la CI (requiere db-up)
