"""Escenario E2E de la Fase 6 (evaluaciones comunitarias) contra una API REAL (uvicorn + PostgreSQL).

Arranca uvicorn en 127.0.0.1 sobre una BD de pruebas PROPIA (`cupid_e2e6`, con PostGIS y las
migraciones aplicadas), siembra el escenario sintético (`devtools.evaluations.scenario`: dataset
`escenario` de la Fase 5 + Cupidos extra, fotos de la demo por el pipeline real) y recorre con
peticiones HTTP reales el criterio de aceptación: votar («¡Flechazo!»), repetir (200 replayed, el
contador no sube), otra decisión (409), varios Cupidos sobre la misma pareja hasta el umbral
(`supported`, comprobado con una consulta SQL y con la CLI de operación), la pareja deja de
asignarse, envíos concurrentes, respuesta perdida, invalidación (preferencias, «Busco pareja»,
consentimiento ⇒ 410), persistencia tras reiniciar y `reconcile` sin diferencias. Datos ficticios
(`@example.com`); no imprime tokens ni contraseñas.

Uso (desde apps/api):
    DATABASE_URL=postgresql+psycopg://cupid:…@127.0.0.1:5432/cupid_e2e6 \
      uv run python ../../infra/e2e/phase6_evaluations.py [--port 8766] [--keep]
Sale con 1 al primer fallo.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import httpx
import psycopg

from cupid_api.devtools.matchmaking.scenario import ROSTER
from cupid_api.modules.identity.domain.documents import BY_KIND
from cupid_api.modules.identity.domain.vocabulary import ConsentKind

logging.getLogger("httpx").setLevel(logging.WARNING)
PASSWORD = "e2e-phase6-pass-42"
NATIVE = {"X-Cupii-Client": "native"}
API_DIR = Path(__file__).resolve().parents[2] / "apps" / "api"
RECEIPT_KEYS = {"operationId", "assignmentId", "decision", "recordedAt", "replayed", "activity"}
PAIR_WORDS = {
    "pairId", "pair", "members", "firstName", "supportState", "support", "state",
    "confidence", "cupids", "distinctCupids", "validCount", "score", "bucket", "cycle",
}  # fmt: skip
STEPS: list[str] = []
NAME_TO_N = {spec.name: n for n, spec in enumerate(ROSTER)}
EXTRA_N = {f"Cupido{k}": 100 + k - 1 for k in range(1, 9)}
EDITABLE = {
    "Lucía",
    "Nuria",
    "Diego",
    "Hugo",
    "Marcos",
    "Sara",
    "Javier",
    "Álvaro",
    "Rocío",
    "Irene",
    "Gema",
    "Olga",
}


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
    """The uvicorn process (restartable) and the environment shared with the tools."""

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


def tool(env: dict[str, str], module: str, *args: str, ok: tuple[int, ...] = (0,)) -> str:
    out = subprocess.run(  # noqa: S603
        [sys.executable, "-m", module, *args],
        cwd=API_DIR, env=env, capture_output=True, text=True, timeout=600, check=False,
    )  # fmt: skip
    if out.returncode not in ok:
        raise Failure(
            f"{module} {args[:1]} falló ({out.returncode}): {out.stderr[-400:]}{out.stdout[-300:]}"
        )
    return out.stdout


class Session:
    def __init__(self, base: str, email: str) -> None:
        self.base = base
        self.client = httpx.Client(base_url=base, headers=NATIVE, timeout=30)
        r = self.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        if r.status_code != 200:
            raise Failure(f"login de {email}: {r.status_code}")
        self.token = r.json()["tokens"]["accessToken"]
        self.client.headers["Authorization"] = f"Bearer {self.token}"
        self.email = email

    def call(self, method: str, path: str, **kw: Any) -> httpx.Response:
        return self.client.request(method, f"/api/v1{path}", **kw)

    def batch(self, want: int = 3) -> list[dict[str, Any]]:
        r = self.call("POST", "/cupid/assignments", json={"want": want})
        if r.status_code != 200:
            raise Failure(f"asignaciones: {r.status_code} {r.text[:200]}")
        items: list[dict[str, Any]] = r.json()["items"]
        return items

    def vote(self, aid: str, decision: str = "fit", op: str | None = None) -> httpx.Response:
        return self.call(
            "POST",
            f"/cupid/assignments/{aid}/evaluation",
            json={"decision": decision, "operationId": op or str(uuid.uuid4())},
        )

    def activity(self) -> dict[str, Any]:
        r = self.call("GET", "/cupid/activity")
        if r.status_code != 200:
            raise Failure(f"actividad: {r.status_code}")
        data: dict[str, Any] = r.json()
        return data

    def total(self) -> int:
        return int(self.activity()["totals"]["evaluated"])


def key_of(item: dict[str, Any]) -> frozenset[str]:
    return frozenset({item["first"]["firstName"], item["second"]["firstName"]})


def walk_to(cupid: Session, target: frozenset[str], rng_tag: str) -> dict[str, Any]:
    """Request assignments until `target` is among them; vote (hash-decided) every OTHER pair seen
    on the way. The target is never voted here. Raises when the Cupid runs out of pairs."""
    for _ in range(40):
        items = cupid.batch()
        for it in items:
            if key_of(it) == target:
                return it
        if not items:
            break
        for it in items:
            d = (
                "fit"
                if hashlib.sha256(f"{rng_tag}{it['id']}".encode()).digest()[0] % 2
                else "no_fit"
            )
            r = cupid.vote(it["id"], d)
            if r.status_code == 429:
                time.sleep(int(r.json().get("retryAfterSeconds", 5)))
                cupid.vote(it["id"], d)
    raise Failure(f"{cupid.email} no llegó a recibir la pareja {sorted(target)}")


class Db:
    """Direct read-only queries (sync psycopg) to check the aggregates the API never exposes."""

    def __init__(self, url: str) -> None:
        self.url = url.replace("+psycopg", "")

    def rows(self, sql: str, *params: Any) -> list[tuple[Any, ...]]:
        with psycopg.connect(self.url) as conn, conn.cursor() as cur:
            cur.execute(sql, params)  # type: ignore[arg-type]
            return cur.fetchall()

    def pair(self, key: frozenset[str]) -> dict[str, Any]:
        a, b = sorted(key)
        rows = self.rows(
            "SELECT c.fits, c.no_fits, c.valid_count, c.support_state, c.distinct_cupids, mp.evaluation_open "
            "FROM matchmaking_pairs mp JOIN profiles x ON x.account_id = mp.account_low "
            "JOIN profiles y ON y.account_id = mp.account_high "
            "LEFT JOIN evaluation_pair_cycles c ON c.pair_id = mp.id AND c.cycle = mp.evaluation_cycle "
            "WHERE (x.first_name = %s AND y.first_name = %s) OR (x.first_name = %s AND y.first_name = %s)",
            a, b, b, a,
        )  # fmt: skip
        if not rows:
            return {}
        f, n, v, st, dc, op = rows[0]
        return {"fits": f or 0, "noFits": n or 0, "valid": v or 0, "state": st or "pending",
                "cupids": dc or 0, "open": op}  # fmt: skip

    def snapshot(self) -> dict[str, Any]:
        cyc = self.rows(
            "SELECT pair_id::text, cycle, fits, no_fits, valid_count, distinct_cupids, support_state, "
            "supported_at IS NOT NULL FROM evaluation_pair_cycles ORDER BY 1, 2"
        )
        daily = self.rows(
            "SELECT cupid_account_id::text, day::text, fits, no_fits FROM evaluation_cupid_daily ORDER BY 1, 2"
        )
        votes = self.rows(
            "SELECT count(*), count(*) FILTER (WHERE status='valid') FROM evaluations"
        )
        return {"cycles": cyc, "daily": daily, "votes": votes}


def email_of(name: str) -> str:
    n = NAME_TO_N.get(name, EXTRA_N.get(name))
    return f"mm-escenario-{n}@example.com"


def run(api: Api, env: dict[str, str], db_url: str) -> None:
    base = api.base
    db = Db(db_url)
    print("1. Siembra del escenario (reset, sin votos previos) y arranque de la API")
    out = tool(env, "cupid_api.devtools.evaluations.scenario", "reset", "--yes",
               "--extra-cupids", "8", "--prefill", "0")  # fmt: skip
    check(
        "Escenario base" in out and "Cupidos extra" in out,
        "escenario sembrado: Cupidos y candidatas, sin votos previos",
    )
    api.start()
    check(True, "uvicorn arrancado en 127.0.0.1 con la BD de pruebas propia")
    S = {n: Session(base, email_of(n)) for n in (
        "Carlos", "Lucas", "Nuria", "Diego", "Cupido1", "Cupido2", "Cupido3", "Cupido4",
        "Cupido5", "Cupido6", "Cupido7", "Cupido8")}  # fmt: skip
    A, B = S["Carlos"], S["Lucas"]
    lucia = Session(base, email_of("Lucía"))  # solo busca pareja

    print("2. Autorización (401 / 403)")
    check(httpx.get(f"{base}/api/v1/cupid/activity").status_code == 401, "actividad sin token: 401")
    r = httpx.post(f"{base}/api/v1/cupid/assignments/{uuid.uuid4()}/evaluation",
                   json={"decision": "fit", "operationId": str(uuid.uuid4())})  # fmt: skip
    check(r.status_code == 401, "evaluar sin token: 401")
    bad = httpx.get(
        f"{base}/api/v1/cupid/activity", headers={"Authorization": "Bearer abc.def.ghi"}
    )
    check(bad.status_code == 401, "token inválido: 401")
    r = lucia.call("GET", "/cupid/activity")
    check(
        r.status_code == 403 and r.json().get("code") == "cupid_role_required",
        "quien no es Cupido: 403 en la actividad",
    )
    r = lucia.vote(str(uuid.uuid4()))
    check(
        r.status_code in (403, 404),
        f"quien no es Cupido no puede evaluar ({r.status_code}: sin asignaciones propias, 404 idéntico al de una ajena)",
    )

    print("3. Cupido A recibe una pareja y la evalúa: ¡Flechazo!")
    act0 = A.activity()
    check(
        act0["totals"] == {"evaluated": 0, "fits": 0, "noFits": 0} and act0["dailyLimit"] > 0,
        "actividad inicial a cero",
    )
    items = A.batch()
    check(len(items) == 3, "A recibe 3 parejas")
    p_item = items[0]
    P = key_of(p_item)
    op1 = str(uuid.uuid4())
    r = A.vote(p_item["id"], "fit", op1)
    body = r.json()
    check(
        r.status_code == 201 and body["replayed"] is False and body["decision"] == "fit",
        "Flechazo: 201 y replayed=false",
    )
    check(
        body["activity"] == {"evaluated": 1, "fits": 1, "noFits": 0},
        "el recibo trae el contador +1",
    )
    check(
        set(body) == RECEIPT_KEYS and not (walk_keys(body) & PAIR_WORDS),
        "el recibo no trae datos de la pareja (solo la actividad propia)",
    )
    check(A.total() == 1, "GET /cupid/activity: contador = 1")

    print("4. Repetir, conflicto y operaciones")
    r = A.vote(p_item["id"], "fit", op1)
    check(
        r.status_code == 200 and r.json()["replayed"] is True,
        "repetir la misma operación: 200 replayed",
    )
    check(r.json()["activity"]["evaluated"] == 1 and A.total() == 1, "el contador sigue en 1")
    r = A.vote(p_item["id"], "fit")
    check(
        r.status_code == 200 and r.json()["replayed"] is True and A.total() == 1,
        "otro operationId, misma decisión: 200 replayed, contador igual",
    )
    r = A.vote(p_item["id"], "no_fit")
    check(
        r.status_code == 409 and r.json().get("code") == "evaluation_conflict",
        "otra decisión sobre la misma pareja: 409 evaluation_conflict",
    )
    r = A.vote(items[1]["id"], "fit", op1)
    check(
        r.status_code == 409 and r.json().get("code") == "operation_id_reused",
        "mismo operationId con otra asignación: 409 operation_id_reused",
    )
    check(A.total() == 1, "ningún 409 cambia el contador")
    r = A.call("GET", f"/cupid/evaluations/operations/{op1}")
    check(
        r.status_code == 200 and r.json()["replayed"] is True and r.json()["decision"] == "fit",
        "GET de la operación: 200 replayed",
    )
    check(
        B.call("GET", f"/cupid/evaluations/operations/{op1}").status_code == 404,
        "la operación de otro Cupido: 404",
    )
    check(
        A.call("GET", f"/cupid/assignments/{p_item['id']}").status_code == 404,
        "una asignación evaluada ya no se abre (404)",
    )
    r = A.call("GET", "/cupid/evaluations")
    page = r.json()
    check(r.status_code == 200 and len(page["items"]) == 1 and set(page["items"][0]) == {"id", "decision", "evaluatedAt"},
          "historial: solo decisión y fecha, sin perfiles")  # fmt: skip
    check(
        B.vote(p_item["id"], "fit").status_code == 404, "evaluar la asignación de otro Cupido: 404"
    )
    check(
        db.pair(P)["valid"] == 1 and db.pair(P)["fits"] == 1,
        "agregado de la pareja: 1 voto válido, 1 Flechazo",
    )

    print("5. Más Cupidos sobre la misma pareja hasta el umbral")
    voters = [
        ("Lucas", B),
        ("Cupido1", S["Cupido1"]),
        ("Cupido2", S["Cupido2"]),
        ("Cupido3", S["Cupido3"]),
    ]
    for i, (name, who) in enumerate(voters):
        item = walk_to(who, P, name)
        before = who.total()
        r = who.vote(item["id"], "fit")
        check(
            r.status_code == 201 and who.total() == before + 1,
            f"{name} evalúa la misma pareja: 201 y su contador +1",
        )
        st = db.pair(P)
        if i < 3:
            check(
                st["valid"] == i + 2 and st["state"] in ("collecting", "pending") and st["open"],
                f"{i + 2} votos: sigue recogiendo ({st['state']})",
            )
    st = db.pair(P)
    check(
        st["fits"] == 5 and st["valid"] == 5 and st["cupids"] == 5,
        "5 Cupidos distintos, 5 Flechazos",
    )
    check(
        st["state"] == "supported" and st["open"] is False,
        "estado `supported` (consulta SQL) y la recogida se cierra",
    )
    stats = json.loads(tool(env_global[0], "cupid_api.modules.evaluations.cli", "stats", "--json"))
    check(
        stats["cycles"]["openBySupportState"].get("supported", 0) >= 1,
        "CLI stats: hay un ciclo `supported`",
    )
    check(stats["votes"]["byDecision"].get("fit", 0) >= 5, "CLI stats: votos válidos contados")
    sixth = S["Cupido4"]
    seen_p = False
    first = sixth.batch()
    check(
        len(first) > 0,
        "otras parejas siguen recibiendo oportunidades (el Cupido 6 recibe asignaciones)",
    )
    for _ in range(30):
        its = sixth.batch()
        if any(key_of(i) == P for i in its):
            seen_p = True
        if not its:
            break
        for it in its:
            sixth.vote(it["id"], "no_fit")
            time.sleep(0.01)
    check(not seen_p, "la pareja respaldada deja de asignarse (ni siquiera tras agotar las demás)")
    check(db.pair(P)["valid"] == 5, "la pareja respaldada no recibió más votos")

    print("6. Envío concurrente")
    g = S["Cupido5"]
    q_item = g.batch()[0]
    op = str(uuid.uuid4())
    results: list[int] = []
    totals_before = g.total()
    valid_before = db.pair(key_of(q_item))["valid"]

    def same_op() -> None:
        results.append(g.vote(q_item["id"], "fit", op).status_code)

    threads = [threading.Thread(target=same_op) for _ in range(10)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    check(
        sorted(results) == [200] * 9 + [201],
        f"misma operación ×10 a la vez: un 201 y nueve 200 ({sorted(results)[:2]}…)",
    )
    check(g.total() == totals_before + 1, "el contador subió exactamente 1")
    check(
        db.pair(key_of(q_item))["valid"] == valid_before + 1,
        "un único voto nuevo en la base de datos",
    )
    # varios Cupidos a la vez sobre la misma pareja
    racers = [S["Cupido6"], S["Cupido7"], S["Cupido8"], S["Diego"]]
    # The raced pair must not contain any racer (a member is never offered their own pair).
    racer_names = {"Cupido6", "Cupido7", "Cupido8", "Diego"}
    target = None
    for _ in range(10):
        batch = racers[0].batch()
        target = next((key_of(i) for i in batch if not key_of(i) & racer_names), None)
        if target is not None or not batch:
            break
        for it in batch:
            racers[0].vote(it["id"], "no_fit")
    if target is None:
        raise Failure("no hay una pareja sin participantes de la carrera")
    for rc in racers[1:]:
        walk_to(rc, target, "race")
    open_items = {}
    for rc in racers:
        for it in rc.batch():
            if key_of(it) == target:
                open_items[rc.email] = it
    check(len(open_items) == len(racers), "4 Cupidos tienen asignada la misma pareja")
    pre = db.pair(target)
    before = {rc.email: rc.total() for rc in racers}
    decisions = {
        racers[0].email: "fit",
        racers[1].email: "fit",
        racers[2].email: "no_fit",
        racers[3].email: "fit",
    }
    statuses: dict[str, int] = {}

    def cast(rc: Session) -> None:
        statuses[rc.email] = rc.vote(open_items[rc.email]["id"], decisions[rc.email]).status_code

    threads = [threading.Thread(target=cast, args=(rc,)) for rc in racers]
    [t.start() for t in threads]
    [t.join() for t in threads]
    post = db.pair(target)
    check(all(v == 201 for v in statuses.values()), "4 Cupidos simultáneos: todos 201")
    check(post["fits"] - pre["fits"] == 3 and post["noFits"] - pre["noFits"] == 1 and post["valid"] - pre["valid"] == 4,
          "agregados exactos tras la carrera: +3 Flechazos, +1 No encajan")  # fmt: skip
    check(all(rc.total() == before[rc.email] + 1 for rc in racers), "cada contador +1 exacto")

    print("7. Respuesta perdida: el cliente corta la conexión y reintenta")
    d = S["Diego"]
    lost = next((it for it in d.batch() if key_of(it) != target), None) or d.batch()[0]
    op_lost = str(uuid.uuid4())
    payload = json.dumps({"decision": "no_fit", "operationId": op_lost}).encode()
    before_d = d.total()
    sock = socket.create_connection(("127.0.0.1", api.port), timeout=5)
    head = (f"POST /api/v1/cupid/assignments/{lost['id']}/evaluation HTTP/1.1\r\nHost: 127.0.0.1\r\n"
            f"Authorization: Bearer {d.token}\r\nX-Cupii-Client: native\r\nContent-Type: application/json\r\n"
            f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n").encode()  # fmt: skip
    sock.sendall(head + payload)
    sock.close()  # sin leer la respuesta
    time.sleep(1.5)
    r = d.vote(lost["id"], "no_fit", op_lost)
    check(
        r.status_code == 200 and r.json()["replayed"] is True,
        "el reintento tras la respuesta perdida: 200 replayed",
    )
    check(d.total() == before_d + 1, "el voto se registró una sola vez (contador +1)")

    print("8. Invalidación: preferencias, «Busco pareja» y consentimiento ⇒ 410")
    used: set[str] = set()

    def open_with_editable() -> tuple[dict[str, Any], str]:
        for _ in range(8):
            for it in A.batch():
                names = {it["first"]["firstName"], it["second"]["firstName"]} & (EDITABLE - used)
                if names:
                    return it, sorted(names)[0]
            for it in A.batch():
                A.vote(it["id"], "no_fit")
        raise Failure("A no recibió una pareja con alguien editable")

    it, who = open_with_editable()
    used.add(who)
    n_before = A.total()
    tool(
        env_global[0],
        "cupid_api.devtools.matchmaking.scenario",
        "change-prefs",
        "--who",
        who,
        "--age-min",
        "70",
        "--age-max",
        "90",
        "--yes",
    )
    r = A.vote(it["id"], "fit")
    check(
        r.status_code == 410 and r.json().get("code") == "assignment_unavailable",
        f"cambio de preferencias de {who}: evaluar da 410",
    )
    check(A.total() == n_before, "el voto rechazado no cuenta")
    it, who = open_with_editable()
    used.add(who)
    m = Session(base, email_of(who))
    r = m.call("PUT", "/me/roles", json={"cupid": True, "seeking": False})
    check(r.status_code == 200, f"{who} desactiva «Busco pareja»")
    check(A.vote(it["id"], "fit").status_code == 410, "«Busco pareja» desactivado: evaluar da 410")
    it, who = open_with_editable()
    used.add(who)
    m = Session(base, email_of(who))
    version = BY_KIND[ConsentKind.SENSITIVE_PROFILE_DATA].version
    r = m.call(
        "PUT",
        "/account/consents",
        json={
            "decisions": [{"kind": "sensitive_profile_data", "version": version, "granted": False}]
        },
    )
    check(r.status_code == 200, f"{who} retira el consentimiento sensible")
    check(A.vote(it["id"], "fit").status_code == 410, "consentimiento retirado: evaluar da 410")
    check(A.total() == n_before, "ninguna evaluación invalidada contó")

    print("9. Persistencia tras reiniciar la API; reconcile sin diferencias")
    snap = db.snapshot()
    acts = {n: S[n].activity() for n in ("Carlos", "Lucas", "Cupido1", "Cupido5", "Diego")}
    api.stop()
    api.start()
    S2 = {n: Session(base, email_of(n)) for n in acts}
    check(
        all(S2[n].activity()["totals"] == acts[n]["totals"] for n in acts),
        "actividad idéntica tras reiniciar",
    )
    check(
        db.snapshot() == snap,
        "agregados de ciclos, actividad diaria y votos idénticos tras reiniciar",
    )
    r = S2["Carlos"].vote(p_item["id"], "fit", op1)
    check(
        r.status_code == 200 and r.json()["replayed"] is True,
        "la operación original sigue repitiéndose (200 replayed)",
    )
    out = tool(env_global[0], "cupid_api.modules.evaluations.cli", "reconcile")
    check('"clean": true' in out, "make evaluations-reconcile: sin diferencias")
    st = db.pair(P)
    check(st["state"] == "supported" and st["valid"] == 5, "`supported` persiste (5 votos)")
    check(
        S2["Cupido1"].call("GET", "/cupid/activity").status_code == 200,
        "los Cupidos siguen autorizados tras el reinicio",
    )


env_global: list[dict[str, str]] = []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--keep", action="store_true", help="no borrar el directorio de medios")
    args = ap.parse_args()
    url = os.environ.get("DATABASE_URL", "")
    if "cupid_e2e" not in url and "cupid_test" not in url:
        print(
            "RECHAZADO: DATABASE_URL debe apuntar a una BD cupid_e2e*/cupid_test (nunca a datos ajenos)."
        )
        return 2
    media = tempfile.mkdtemp(prefix="cupii-e2e6-media-")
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
    env_global.append(env)
    api = Api(args.port, env)
    started = time.time()
    try:
        # Borrar cuentas con votos exige limpiar antes sus votos (CHECK de `evaluations`).
        tool(env, "cupid_api.devtools.evaluations.clean", "--dataset", "escenario", "--yes")
        run(api, env, url)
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
