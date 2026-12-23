#!/usr/bin/env bash
# Creates the local, gitignored configuration files for development. Never overwrites existing files.
#   .env           Docker Compose variables + TS_HOST (used by the Makefile)
#   apps/api/.env  API settings: random AUTH_TOKEN_SECRET, Secure cookie, CORS for https://<TS_HOST>
# Usage: infra/scripts/dev-env.sh [<server>.<tailnet>.ts.net]
set -euo pipefail
cd "$(dirname "$0")/../.."
TS_HOST="${1:-}"
if [[ -n "$TS_HOST" && ! "$TS_HOST" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$ ]]; then
  echo "TS_HOST no válido: usa el nombre MagicDNS completo, p. ej. ubuntu.tail1234.ts.net" >&2
  exit 1
fi

if [[ -e .env ]]; then
  echo "· .env ya existe: no se toca."
else
  cp .env.example .env
  [[ -n "$TS_HOST" ]] && printf 'TS_HOST=%s\n' "$TS_HOST" >> .env
  chmod 600 .env
  echo "✓ .env creado${TS_HOST:+ (TS_HOST=$TS_HOST)}."
fi

if [[ -e apps/api/.env ]]; then
  echo "· apps/api/.env ya existe: no se toca (revisa CORS_ORIGINS y AUTH_TOKEN_SECRET a mano)."
  # Phase 9: the iPhone (Expo Go) opens the chat socket with Origin = the API itself
  # (https://TS_HOST:8443). Older .env files (before Phase 8) lack it: the chat stays «Reconectando…».
  if [[ -n "$TS_HOST" ]] && ! grep -q "https://$TS_HOST:8443\"" apps/api/.env; then
    echo "  ⚠ CORS_ORIGINS no incluye \"https://$TS_HOST:8443\": sin él, el chat del iPhone no conecta"
    echo "    en tiempo real («Reconectando…») y el panel /admin/ falla. Añádelo a mano y reinicia la API."
  fi
else
  secret="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
  origins='"http://localhost:8081","http://localhost:19006"'
  # Phase 8: the moderation panel is served by the API itself (https://TS_HOST:8443/admin/).
  [[ -n "$TS_HOST" ]] && origins="\"https://$TS_HOST\",\"https://$TS_HOST:8443\",$origins"
  sed -e "s|^# AUTH_TOKEN_SECRET=.*|AUTH_TOKEN_SECRET=$secret|" \
      -e "s|^AUTH_COOKIE_SECURE=.*|AUTH_COOKIE_SECURE=true|" \
      -e "s|^CORS_ORIGINS=.*|CORS_ORIGINS=[$origins]|" \
      apps/api/.env.example > apps/api/.env
  chmod 600 apps/api/.env
  echo "✓ apps/api/.env creado (secreto aleatorio, cookie Secure, CORS: [$origins])."
fi
