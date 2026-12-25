"""Escenario E2E de la Fase 5 (motor de emparejamiento) contra una API REAL (uvicorn + PostgreSQL).

Arranca uvicorn en 127.0.0.1 sobre una BD de pruebas PROPIA (`cupid_e2e5`, con PostGIS y las
migraciones aplicadas), siembra el escenario sintético (`devtools.matchmaking.scenario`, dataset
`escenario`, fotos de la demo por el pipeline real) y recorre con peticiones HTTP reales lo que hará
un Cupido en el iPhone: login, asignaciones, vista, fotos firmadas por asignación, invalidación al
cambiar preferencias o desactivar «Busco pareja», nuevos candidatos, votar una asignación (la ruta de salto de
prueba `preview-skip` se retiró en la Fase 6) y persistencia
tras reiniciar la API. Datos ficticios (`@example.com`); no imprime tokens ni contraseñas.

Uso (desde apps/api):
    DATABASE_URL=postgresql+psycopg://cupid:…@127.0.0.1:5432/cupid_e2e5 \
      uv run python ../../infra/e2e/phase5_matchmaking.py [--port 8765] [--keep]
Sale con 1 al primer fallo.
"""

from __future__ import annotations

import argparse
import os
import secrets
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

PASSWORD = "e2e-phase5-pass-42"
NATIVE = {"X-Cupii-Client": "native"}
API_DIR = Path(__file__).resolve().parents[2] / "apps" / "api"
FORBIDDEN_KEYS = {
    "email", "birthDate", "gender", "preferences", "latitude", "longitude", "distance",
    "distanceKm", "accountId", "photoId", "score", "bucket", "exposure", "surname", "lastName",
    "storageKey", "password",
}  # fmt: skip
STEPS: list[str] = []


class Failure(Exception):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise Failure(message)
    STEPS.append(message)
    print(f"  ✓ {message}")


def walk_keys(value: Any) -> set[str]:
    keys: set[str] = set()
    if isinstance(value, dict):
        for k, v in value.items():
            keys.add(k)
            keys |= walk_keys(v)
    elif isinstance(value, list):
        for v in value:
            keys |= walk_keys(v)
    return keys


class Api:
    """The uvicorn process (restartable) and the environment shared with the scenario tool."""

    def __init__(self, port: int, env: dict[str, str]) -> None:
        self.port, self.env = port, env
        self.proc: subprocess.Popen[bytes] | None = None
        self.base = f"http://127.0.0.1:{port}"

    def start(self) -> None:
        self.proc = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "uvicorn", "cupid_api.main:app", "--host", "127.0.0.1",
             "--port", str(self.port), "--log-level", "warning"],
            cwd=API_DIR, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        deadline = time.time() + 40
        while time.time() < deadline:
            try:
                if httpx.get(f"{self.base}/api/v1/health", timeout=2).status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.5)
        raise Failure("la API no arrancó")

    def stop(self) -> None:
        if self.proc is not None:
            self.proc.terminate()
            self.proc.wait(timeout=20)
            self.proc = None


def scenario(env: dict[str, str], *args: str) -> str:
    out = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "cupid_api.devtools.matchmaking.scenario", *args, "--yes"],
        cwd=API_DIR, env=env, capture_output=True, text=True, timeout=300, check=False,
    )  # fmt: skip
    if out.returncode != 0:
        raise Failure(f"scenario {args[0]} falló: {out.stderr[-400:]}")
    return out.stdout


class Session:
    def __init__(self, base: str, email: str) -> None:
        self.client = httpx.Client(base_url=base, headers=NATIVE, timeout=30)
        r = self.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        if r.status_code != 200:
            raise Failure(f"login de {email}: {r.status_code}")
        self.client.headers["Authorization"] = f"Bearer {r.json()['tokens']['accessToken']}"
        self.email = email

    def call(self, method: str, path: str, **kw: Any) -> httpx.Response:
        return self.client.request(method, f"/api/v1{path}", **kw)

    def vote(self, assignment_id: str, decision: str = "no_fit") -> httpx.Response:
        """Evaluate an assignment (Fase 6): the way a pair stops being open now."""
        return self.call(
            "POST",
            f"/cupid/assignments/{assignment_id}/evaluation",
            json={"decision": decision, "operationId": str(uuid.uuid4())},
        )

    def names(self, batch: dict[str, Any]) -> set[str]:
        return {m["firstName"] for it in batch["items"] for m in (it["first"], it["second"])}


def media_url(base: str, rel: str) -> str:
    return rel if rel.startswith("http") else f"{base}{rel if rel.startswith('/') else '/' + rel}"


def run(api: Api, env: dict[str, str]) -> None:
    base = api.base
    print("1. Siembra del escenario (reset) y arranque de la API")
    # Fase 6: borrar una cuenta con votos exige limpiar antes sus votos (CHECK de `evaluations`).
    subprocess.run(  # noqa: S603
        [sys.executable, "-m", "cupid_api.devtools.evaluations.clean", "--dataset", "escenario", "--yes"],
        cwd=API_DIR, env=env, capture_output=True, text=True, timeout=300, check=False,
    )  # fmt: skip
    out = scenario(env, "reset")
    check("Escenario:" in out and "pairs" in out, "escenario sembrado y motor ejecutado (parejas creadas)")
    api.start()
    check(True, "uvicorn arrancado en 127.0.0.1 con la BD de pruebas propia")

    carlos = Session(base, "mm-escenario-0@example.com")  # solo Cupido
    nuria = Session(base, "mm-escenario-5@example.com")  # ambos roles
    lucia = Session(base, "mm-escenario-6@example.com")  # solo busca pareja

    print("2. Autorización")
    check(httpx.get(f"{base}/api/v1/cupid/assignments").status_code == 401, "sin token: 401")
    r = lucia.call("GET", "/cupid/assignments")
    check(r.status_code == 403 and r.json().get("code") == "cupid_role_required",
          "quien no es Cupido: 403 cupid_role_required")

    print("3. Asignaciones de un Cupido (solo Cupido)")
    r = carlos.call("GET", "/cupid/assignments")
    check(r.status_code == 200 and r.json()["items"] == [], "GET inicial: sin asignaciones, sin efectos")
    r = carlos.call("POST", "/cupid/assignments", json={"want": 3})
    batch = r.json()
    check(r.status_code == 200 and len(batch["items"]) == 3, "POST want=3: 3 asignaciones abiertas")
    check(batch["maxOpen"] == 3 and "previewNavigation" not in batch, "maxOpen=3 y sin navegación de prueba")
    r2 = carlos.call("POST", "/cupid/assignments", json={"want": 3})
    check([i["id"] for i in r2.json()["items"]] == [i["id"] for i in batch["items"]],
          "repetir el POST es idempotente (mismas asignaciones, sin pasar del tope)")
    check(carlos.call("POST", "/cupid/assignments", json={"want": 9}).status_code == 422, "want fuera de rango: 422")
    leaked = walk_keys(batch) & FORBIDDEN_KEYS
    check(not leaked, f"la respuesta no contiene datos privados ({sorted(FORBIDDEN_KEYS)[:4]}…)")
    item = batch["items"][0]
    check(item["first"]["firstName"] != item["second"]["firstName"], "dos personas distintas en la pareja")
    check("Carlos" not in carlos.names(batch), "el Cupido nunca está en sus parejas")

    print("4. Detalle, visualización y fotos por asignación")
    aid = item["id"]
    r = carlos.call("GET", f"/cupid/assignments/{aid}")
    check(r.status_code == 200 and r.json()["status"] == "assigned", "GET de una asignación (assigned)")
    r = carlos.call("POST", f"/cupid/assignments/{aid}/view")
    check(r.status_code == 200 and r.json()["status"] == "viewed", "POST view: viewed")
    r = carlos.call("POST", f"/cupid/assignments/{aid}/view")
    check(r.status_code == 200 and r.json()["viewedAt"] is not None, "view es idempotente")
    photo = item["first"]["photos"][0]
    r = httpx.get(media_url(base, photo["urls"]["thumb"]))
    check(r.status_code == 200 and r.headers["content-type"] == "image/webp" and r.content[:4] == b"RIFF",
          "foto firmada por asignación: 200 image/webp")
    check("private" in r.headers.get("cache-control", ""), "Cache-Control privado")
    bad = media_url(base, photo["urls"]["thumb"]).replace("sig=", "sig=00")
    check(httpx.get(bad).status_code == 404, "firma alterada: 404")
    other = httpx.get(media_url(base, photo["urls"]["full"]).replace(aid, "00000000-0000-4000-8000-000000000000"))
    check(other.status_code == 404, "asignación ajena o inexistente en el medio: 404")
    r = nuria.call("GET", f"/cupid/assignments/{aid}")
    check(r.status_code == 404 and r.json().get("code") == "assignment_not_found",
          "la asignación de otro Cupido: 404 assignment_not_found")

    print("5. Ambos roles: Nuria nunca se ve a sí misma")
    seen: set[str] = set()
    for _ in range(3):
        b = nuria.call("POST", "/cupid/assignments", json={"want": 3}).json()
        seen |= nuria.names(b)
        for it in b["items"]:
            nuria.vote(it["id"])
    check("Nuria" not in seen and len(seen) > 2, f"Nuria vio {len(seen)} personas, ninguna ella misma")
    check(not ({"Pedro", "Paco", "Inés", "Sofía", "Darío"} & seen), "ninguna persona incompatible o no visible")

    print("6. Votar una asignación la cierra (sustituye al salto de prueba retirado)")
    gone = carlos.call("POST", "/cupid/assignments/00000000-0000-4000-8000-000000000000/preview-skip")
    check(gone.status_code in (404, 405), "la ruta preview-skip ya no existe")
    b = carlos.call("GET", "/cupid/assignments").json()
    victim = b["items"][-1]
    r = carlos.vote(victim["id"], "fit")
    check(r.status_code == 201, "evaluar la asignación: 201")
    check(carlos.call("GET", f"/cupid/assignments/{victim['id']}").status_code == 404,
          "una asignación evaluada ya no se puede abrir (404)")
    again = carlos.call("POST", "/cupid/assignments", json={"want": 3}).json()
    check(len(again["items"]) == 3 and victim["id"] not in [i["id"] for i in again["items"]],
          "se repone otra pareja distinta")

    print("7. Cambio de preferencias ⇒ invalidación (410)")
    open_items = again["items"]
    editable = {"Lucía", "Nuria", "Diego", "Hugo", "Marcos", "Sara", "Javier", "Álvaro", "Rocío", "Irene", "Gema", "Olga"}
    target = next(
        (i for i in open_items if {i["first"]["firstName"], i["second"]["firstName"]} & editable),
        open_items[0],
    )
    members = {target["first"]["firstName"], target["second"]["firstName"]}
    changed = sorted(members & editable)
    check(bool(changed), f"pareja con alguien editable: {sorted(members)}")
    who = changed[0]
    scenario(env, "change-prefs", "--who", who, "--age-min", "70", "--age-max", "90")
    r = carlos.call("GET", f"/cupid/assignments/{target['id']}")
    check(r.status_code == 410 and r.json().get("code") == "assignment_unavailable",
          f"tras cambiar las preferencias de {who}: 410 assignment_unavailable")
    r = carlos.call("GET", "/cupid/assignments")
    check(target["id"] not in [i["id"] for i in r.json()["items"]], "la lista ya no incluye la pareja invalidada")

    print("8. «Busco pareja» desactivado ⇒ invalidación")
    rest = [i for i in r.json()["items"]]
    check(bool(rest), "quedan asignaciones abiertas")
    t2 = rest[0]
    who2 = next((n for n in (t2["first"]["firstName"], t2["second"]["firstName"]) if n != who), None)
    assert who2 is not None
    scenario(env, "seeking-off", "--who", who2)
    r = carlos.call("GET", f"/cupid/assignments/{t2['id']}")
    check(r.status_code == 410, f"tras desactivar «Busco pareja» de {who2}: 410")

    print("9. Nuevos candidatos ⇒ nuevas parejas")
    scenario(env, "add-candidates", "--count", "4")
    scenario(env, "regenerate")
    fresh: set[str] = set()
    lucas = Session(base, "mm-escenario-1@example.com")  # solo Cupido, sin votos aún
    for _ in range(5):
        b = lucas.call("POST", "/cupid/assignments", json={"want": 3}).json()
        fresh |= lucas.names(b)
        for it in b["items"]:
            lucas.vote(it["id"])
    new_names = {"Ariadna", "Bruno", "Clara", "Dídac"}
    check(bool(fresh & new_names), f"aparecen candidatos nuevos en las parejas: {sorted(fresh & new_names)}")

    print("10. Persistencia tras reiniciar la API")
    before = carlos.call("POST", "/cupid/assignments", json={"want": 3}).json()
    ids_before = [i["id"] for i in before["items"]]
    api.stop()
    api.start()
    carlos = Session(base, "mm-escenario-0@example.com")
    after = carlos.call("GET", "/cupid/assignments").json()
    check([i["id"] for i in after["items"]] == ids_before, "las asignaciones abiertas sobreviven al reinicio")
    r = httpx.get(media_url(base, after["items"][0]["first"]["photos"][0]["urls"]["thumb"]))
    check(r.status_code == 200, "las fotos se sirven tras el reinicio (URL nueva firmada)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--keep", action="store_true", help="no borrar el directorio de medios")
    args = ap.parse_args()
    url = os.environ.get("DATABASE_URL", "")
    if "cupid_e2e" not in url and "cupid_test" not in url:
        print("RECHAZADO: DATABASE_URL debe apuntar a una BD cupid_e2e*/cupid_test (nunca a datos ajenos).")
        return 2
    media = tempfile.mkdtemp(prefix="cupii-e2e5-media-")
    env = {
        **os.environ,
        "APP_ENV": "development",
        # Phase 13 (B-03): development requires an explicit secret; random per run, never stored.
        "AUTH_TOKEN_SECRET": secrets.token_urlsafe(48),
        "SYNTHETIC_PASSWORD": PASSWORD,
        "MEDIA_ROOT": media,
        "MATCHMAKING_GENERATION_INTERVAL_SECONDS": "0",
        "PHOTO_MAINTENANCE_INTERVAL_SECONDS": "0",
        "EMAIL_BACKEND": "memory",
        "PYTHONPATH": str(API_DIR / "src"),
    }
    api = Api(args.port, env)
    started = time.time()
    try:
        run(api, env)
    except Failure as exc:
        print(f"  ✗ FALLO: {exc}")
        return 1
    finally:
        api.stop()
        if not args.keep:
            subprocess.run(["rm", "-rf", media], check=False)  # noqa: S603, S607
    print(f"\nOK: {len(STEPS)} comprobaciones en {time.time() - started:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
