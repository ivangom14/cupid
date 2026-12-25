"""Escenario de aceptación de la Fase 4 contra una API REAL (PostgreSQL + fotos + Mailpit).

Reproduce con peticiones HTTP reales el escenario multidispositivo del propietario: cada
«dispositivo» es una sesión independiente (cliente nativo con su propio refresh token). No usa
datos personales reales: correos `@example.com` aleatorios e imágenes generadas con Pillow.

Uso (desde apps/api, con la API y Mailpit en marcha):
    uv run python ../../infra/e2e/phase4_multidevice.py --phase setup --state /tmp/p4.json
    # … reiniciar API y PostgreSQL …
    uv run python ../../infra/e2e/phase4_multidevice.py --phase after-restart --state /tmp/p4.json
    uv run python ../../infra/e2e/phase4_multidevice.py --phase delete --state /tmp/p4.json
Sin Mailpit: arranca la API con EMAIL_BACKEND=console y PYTHONUNBUFFERED=1, redirige su salida a un
fichero y pásalo con `--mail-log <fichero>`.
Fases: setup (dispositivo A → B → A, aislamiento) · after-restart · delete · all (sin reinicio).
Sale con 1 al primer fallo e imprime solo pasos y estados (nunca tokens ni códigos).
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import httpx
from PIL import Image

PASSWORD = "lantern-orchard-river-42"
NATIVE = {"X-Cupii-Client": "native"}
DOCS = [
    {"kind": "terms_of_use", "version": "2026-12-dev"},
    {"kind": "privacy_notice", "version": "2026-12-dev"},
]
SENSITIVE = {"kind": "sensitive_profile_data", "version": "2026-12-dev", "granted": True}
MADRID = "28079"
STEPS: list[str] = []


class Failure(Exception):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise Failure(message)
    STEPS.append(message)
    print(f"  ✓ {message}")


@dataclass
class Device:
    name: str
    api: str
    access: str | None = None
    refresh: str | None = None
    client: httpx.Client = field(init=False)

    def __post_init__(self) -> None:
        self.client = httpx.Client(base_url=self.api, headers=NATIVE, timeout=30)

    def call(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        headers = dict(kwargs.pop("headers", {}))
        if self.access:
            headers["Authorization"] = f"Bearer {self.access}"
        return self.client.request(method, f"/api/v1{path}", headers=headers, **kwargs)

    def adopt(self, result: dict[str, Any]) -> None:
        self.access = result["tokens"]["accessToken"]
        self.refresh = result["tokens"]["refreshToken"]


def mail_code(mailpit: str, email: str, after: float) -> str:
    """Latest 6-digit code sent to `email`, waiting up to 15 s. `mailpit` is the Mailpit URL, or
    `log:<path>` to read the API's output when it runs with EMAIL_BACKEND=console (development)."""
    deadline = time.time() + 15
    while mailpit.startswith("log:") and time.time() < deadline:
        with open(mailpit.removeprefix("log:"), encoding="utf-8", errors="replace") as fh:
            blocks = fh.read().split("--- email (console backend) ---")
        for block in reversed(blocks):
            if re.search(rf"^To: {re.escape(email)}$", block, re.M):
                match = re.search(r"\b(\d{6})\b", block.split("\n---")[0].split("Subject:", 1)[1])
                if match:
                    return match.group(1)
        time.sleep(0.5)
    while time.time() < deadline:
        listing = httpx.get(f"{mailpit}/api/v1/search", params={"query": f"to:{email}"}).json()
        for msg in listing.get("messages", []):
            body = httpx.get(f"{mailpit}/api/v1/message/{msg['ID']}").json()
            match = re.search(r"\b(\d{6})\b", body.get("Text", ""))
            if match:
                return match.group(1)
        time.sleep(0.5)
    raise Failure(f"no verification code found for a test address (after {after:.0f})")


def image_bytes(color: tuple[int, int, int], size: tuple[int, int] = (1200, 1500)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG", quality=90)
    return buf.getvalue()


def new_account(api: str, mailpit: str, label: str) -> tuple[Device, str]:
    email = f"p4-{label}-{uuid.uuid4().hex[:10]}@example.com"
    dev = Device(f"{label}-A", api)
    started = time.time()
    r = dev.call("POST", "/auth/register", json={"email": email, "password": PASSWORD,
                                                 "acceptedDocuments": DOCS})
    check(r.status_code == 202, f"{label}: registro aceptado (202)")
    code = mail_code(mailpit, email, started)
    r = dev.call("POST", "/auth/email/verify", json={"email": email, "code": code,
                                                     "password": PASSWORD})
    check(r.status_code == 200, f"{label}: correo verificado con el código de Mailpit")
    dev.adopt(r.json())
    r = dev.call("PUT", "/account/age", json={"birthDate": "1994-05-17", "confirmsAdult": True})
    check(r.status_code == 200 and not r.json()["requirements"],
          f"{label}: edad declarada y requisitos completos")
    return dev, email


def login(api: str, email: str, name: str) -> Device:
    dev = Device(name, api)
    r = dev.call("POST", "/auth/login", json={"email": email, "password": PASSWORD})
    check(r.status_code == 200, f"{name}: inicio de sesión")
    dev.adopt(r.json())
    return dev


def logout(dev: Device) -> None:
    r = dev.call("POST", "/auth/logout", json={"refreshToken": dev.refresh})
    check(r.status_code in (200, 204), f"{dev.name}: cierre de sesión")
    dev.access = dev.refresh = None


def upload(dev: Device, color: tuple[int, int, int], crop: dict[str, float]) -> dict[str, Any]:
    payload = image_bytes(color)
    r = dev.call("POST", "/me/photos/uploads", json={
        "clientUploadId": str(uuid.uuid4()), "mimeType": "image/jpeg",
        "byteSize": len(payload), "crop": crop})
    check(r.status_code == 201, f"{dev.name}: hueco de subida reservado")
    path = r.json()["uploadPath"].removeprefix("/api/v1")
    r = dev.call("PUT", path, content=payload, headers={"Content-Type": "image/jpeg"})
    check(r.status_code == 200 and r.json()["processingStatus"] == "ready",
          f"{dev.name}: foto procesada (ready)")
    return r.json()


def phase_setup(api: str, mailpit: str, state: dict[str, Any]) -> None:
    print("Dispositivo A")
    a, email = new_account(api, mailpit, "uno")
    r = a.call("PUT", "/account/consents", json={"decisions": [SENSITIVE]})
    check(r.status_code == 200, "A: consentimiento de datos sensibles concedido")
    r = a.call("PUT", "/me/roles", json={"cupid": True, "seeking": True})
    check(r.status_code == 200 and r.json()["roles"] == {"cupid": True, "seeking": True},
          "A: ambos roles activos")
    r = a.call("PUT", "/me/onboarding-draft", json={"step": "about", "values": {"bio": "borr"}})
    check(r.status_code == 200, "A: borrador guardado en el servidor")
    r = a.call("PATCH", "/me/profile", json={
        "basics": {"firstName": "Lúa", "cityId": MADRID, "gender": "woman"},
        "about": {"bio": "Me encanta el cine de verano.", "occupation": "Diseñadora",
                  "interests": ["indie_film", "climbing", "market_cooking"], "lifestyle": [], "traits": []},
        "prompts": [{"questionId": "laugh", "answer": "Los juegos de palabras malos."}]})
    if r.status_code != 200:
        print(r.text[:400])
    check(r.status_code == 200, "A: perfil guardado (secciones)")
    crops = [
        {"x": 0.1, "y": 0.0, "width": 0.8, "height": 0.8},
        {"x": 0.0, "y": 0.1, "width": 0.8, "height": 0.8},
        {"x": 0.2, "y": 0.2, "width": 0.6, "height": 0.6},
    ]
    photos = [upload(a, c, crop) for c, crop in zip(
        [(200, 80, 60), (60, 140, 200), (90, 180, 90)], crops, strict=True)]
    ids = [p["id"] for p in photos]
    r = a.call("PUT", "/me/photos/order", json={"photoIds": [ids[2], ids[0], ids[1]]})
    check(r.status_code == 200 and r.json()[0]["id"] == ids[2], "A: foto principal elegida")
    r = a.call("PUT", "/me/preferences", json={"genders": ["man"], "anyGender": False,
                                               "ageMin": 27, "ageMax": 40, "maxDistanceKm": 50})
    check(r.status_code == 200, "A: preferencias guardadas")
    me = a.call("GET", "/me/profile").json()
    check(me["profileStatus"] == "complete" and me["eligibility"]["visible"],
          "A: perfil completo, elegible y visible para la futura selección")
    check(a.call("DELETE", "/me/onboarding-draft").status_code == 204, "A: borrador descartado")
    logout(a)

    print("Dispositivo B")
    b = login(api, email, "uno-B")
    me = b.call("GET", "/me/profile").json()
    got = b.call("GET", "/me/photos").json()
    check([p["id"] for p in got] == [ids[2], ids[0], ids[1]], "B: tres fotos en el mismo orden")
    check([p["crop"] for p in got] == [photos[2]["crop"], photos[0]["crop"], photos[1]["crop"]],
          "B: mismos encuadres")
    check(me["preferences"]["genders"] == ["man"] and me["preferences"]["ageMin"] == 27,
          "B: mismas preferencias")
    check(me["about"]["interests"] == ["indie_film", "climbing", "market_cooking"], "B: mismos intereses")
    check(me["basics"]["city"]["id"] == MADRID and me["basics"]["birthDate"] == "1994-05-17",
          "B: ciudad del catálogo y fecha de la cuenta")
    full = httpx.get(api + got[0]["urls"]["full"])
    check(full.status_code == 200 and full.headers["content-type"] == "image/webp",
          "B: la foto se descarga por su URL firmada")
    version = me["version"]
    r = b.call("PATCH", "/me/profile", json={"expectedVersion": version, "about": {
        **me["about"], "bio": "Editado desde el dispositivo B."}})
    check(r.status_code == 200, "B: biografía modificada")
    r = b.call("PUT", "/me/photos/order", json={"photoIds": [ids[0], ids[2], ids[1]]})
    check(r.status_code == 200 and r.json()[0]["id"] == ids[0], "B: cambia la foto principal")
    r = b.call("PUT", "/me/roles", json={"cupid": True, "seeking": False})
    check(r.status_code == 200 and not r.json()["eligibility"]["visible"],
          "B: «Busco pareja» desactivado ⇒ deja de ser visible")
    logout(b)

    print("Regreso al dispositivo A")
    a = login(api, email, "uno-A")
    me = a.call("GET", "/me/profile").json()
    check(me["about"]["bio"] == "Editado desde el dispositivo B.", "A: ve la biografía de B")
    check(a.call("GET", "/me/photos").json()[0]["id"] == ids[0], "A: ve la principal de B")
    check(me["roles"]["seeking"] is False, "A: ve «Busco pareja» desactivado")
    stale = a.call("PATCH", "/me/profile", json={"expectedVersion": version,
                                                 "about": {**me["about"], "bio": "viejo"}})
    check(stale.status_code == 409 and stale.json().get("code") == "version_conflict",
          "A: una pantalla antigua no sobrescribe (409 version_conflict)")
    r = a.call("PUT", "/me/roles", json={"cupid": True, "seeking": True})
    check(r.status_code == 200 and r.json()["eligibility"]["eligible"]
          and r.json()["eligibility"]["visible"], "A: reactiva «Busco pareja»; requisitos OK")
    deleted_url = a.call("GET", "/me/photos").json()[2]["urls"]["full"]
    check(a.call("DELETE", f"/me/photos/{ids[1]}").status_code == 204, "A: elimina una foto")
    b2 = login(api, email, "uno-B2")
    check(len(b2.call("GET", "/me/photos").json()) == 2, "B: la foto eliminada ya no aparece")
    check(httpx.get(api + deleted_url).status_code == 404,
          "URL firmada de la foto eliminada ⇒ 404 aunque no haya caducado")

    print("Aislamiento")
    other, other_email = new_account(api, mailpit, "dos")
    check(other.call("GET", "/me/profile").json()["profileStatus"] == "not_started",
          "Cuenta 2: empieza sin perfil (no ve datos de la 1)")
    for method, path, body in [
        ("PATCH", f"/me/photos/{ids[0]}", {"crop": {"x": 0, "y": 0, "width": 0.8, "height": 0.8}}),
        ("DELETE", f"/me/photos/{ids[0]}", None),
        ("PUT", f"/me/photos/{ids[0]}/content", None),
    ]:
        r = other.call(method, path, json=body) if body else other.call(method, path)
        check(r.status_code == 404, f"Cuenta 2: {method} sobre una foto de la 1 ⇒ 404")
    r = other.call("PUT", "/me/photos/order", json={"photoIds": [ids[0]]})
    check(r.status_code in (409, 422), "Cuenta 2: no puede reordenar fotos ajenas")
    url = a.call("GET", "/me/photos").json()[0]["urls"]["full"]
    tampered = re.sub(r"sig=[^&]+", "sig=" + "0" * 64, url)
    check(httpx.get(api + tampered).status_code == 404, "Firma manipulada ⇒ 404")
    r = other.call("GET", "/me/profile", headers={"X-Dev-User-Id": a.call(
        "GET", "/account").json()["id"]})
    check(r.json()["profileStatus"] == "not_started", "X-Dev-User-Id no suplanta identidad")
    state.update(email=email, other_email=other_email, photo_ids=[ids[0], ids[2]],
                 bio="Editado desde el dispositivo B.")


def phase_after_restart(api: str, state: dict[str, Any]) -> None:
    print("Tras reiniciar API y PostgreSQL")
    a = login(api, state["email"], "uno-tras-reinicio")
    me = a.call("GET", "/me/profile").json()
    photos = a.call("GET", "/me/photos").json()
    check(me["about"]["bio"] == state["bio"], "El perfil sobrevive al reinicio")
    check([p["id"] for p in photos] == state["photo_ids"], "Las fotos sobreviven al reinicio")
    check(all(httpx.get(api + p["urls"]["thumb"]).status_code == 200 for p in photos),
          "Los ficheros de las fotos siguen disponibles")


def phase_delete(api: str, state: dict[str, Any]) -> None:
    print("Eliminación de la cuenta 1")
    a = login(api, state["email"], "uno-final")
    other_device = login(api, state["email"], "uno-otra-sesion")
    urls = [p["urls"]["full"] for p in a.call("GET", "/me/photos").json()]
    r = a.call("POST", "/account/deletion", json={"password": PASSWORD, "confirm": "DELETE"})
    check(r.status_code == 202, "Cuenta eliminada (202)")
    print(f"    storageCleanupPending={r.json().get('storageCleanupPending')}")
    check(a.call("GET", "/me/profile").status_code == 401, "Sesión revocada: acceso ⇒ 401")
    check(other_device.call("GET", "/me/photos").status_code == 401,
          "La otra sesión también queda revocada")
    r = other_device.call("POST", "/auth/refresh", json={"refreshToken": other_device.refresh})
    check(r.status_code == 401, "El refresh de la otra sesión ya no sirve")
    check(all(httpx.get(api + u).status_code == 404 for u in urls),
          "Ninguna foto de la cuenta eliminada se puede descargar")
    r = Device("x", api).call("POST", "/auth/login", json={"email": state["email"],
                                                            "password": PASSWORD})
    check(r.status_code == 401, "No se puede iniciar sesión con la cuenta eliminada")
    two = login(api, state["other_email"], "dos")
    check(two.call("GET", "/me/profile").status_code == 200, "La cuenta 2 no se ve afectada")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--mailpit", default="http://127.0.0.1:8025")
    parser.add_argument("--mail-log", default=None, help="API output file (console email backend)")
    parser.add_argument("--phase", choices=["setup", "after-restart", "delete", "all"],
                        default="all")
    parser.add_argument("--state", default="phase4-e2e-state.json")
    args = parser.parse_args()
    state: dict[str, Any] = {}
    try:
        if args.phase in ("after-restart", "delete"):
            with open(args.state, encoding="utf-8") as fh:
                state = json.load(fh)
        if args.phase in ("setup", "all"):
            phase_setup(args.api, f"log:{args.mail_log}" if args.mail_log else args.mailpit, state)
        if args.phase in ("after-restart", "all"):
            phase_after_restart(args.api, state)
        if args.phase in ("delete", "all"):
            phase_delete(args.api, state)
    except Failure as exc:
        print(f"  ✗ {exc}")
        return 1
    finally:
        if state and args.phase == "setup":
            with open(args.state, "w", encoding="utf-8") as fh:
                json.dump(state, fh)
    print(f"OK: {len(STEPS)} comprobaciones superadas ({args.phase}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
