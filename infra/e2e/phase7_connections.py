# ruff: noqa: E501, S105  (E2E script: long CLI/SQL lines, fixed synthetic password)
"""Escenario E2E de la Fase 7 (recomendaciones comunitarias, aceptación mutua y matches) contra una
API REAL (uvicorn + PostgreSQL).

Arranca uvicorn en 127.0.0.1 sobre una BD de pruebas PROPIA (`cupid_e2e7`, con PostGIS y las
migraciones aplicadas), siembra el escenario sintético con los servicios reales
(`devtools.connections.scenario` + `devtools.connections.seed`: Cupidos que votan hasta `supported`
y generación real de las oportunidades; nunca un match ni una oportunidad a mano) y recorre por HTTP,
como la app, el escenario principal y los alternativos del enunciado:

  Lucía + Hugo   aceptación mutua: A acepta (sin match) → B ve a A sin saber nada, acepta → un único
                 match; ambos lo ven con `celebrate`; celebrado una vez; reinicio de uvicorn → persiste;
                 el Cupido positivo ve su contribución en `/cupid/impact` sin datos privados; finalizar.
  Nuria + Diego  rechazo: quien rechaza no cambia nada para la otra persona; caducidad → `declined`.
  Sara + Marcos  sin respuesta: caducidad → `expired`, 410 idéntico para ambos.
  Irene + Álvaro retirada del interés (la aceptación posterior no crea match) y pareja invalidada por
                 preferencias (410, oportunidad cerrada).
  Gema + Olga    aceptaciones simultáneas (hilos) → un único match; retirada del consentimiento → finalizado.
  Berta + Biel   cuenta eliminada → la otra persona no recibe nada ni puede decidir.

La caducidad se simula desplazando `expires_at` en la BD de pruebas (el reloj de uvicorn es el real)
y ejecutando la CLI real (`connections expire`). Datos ficticios (`@example.com`); no imprime tokens
ni contraseñas.

Uso (desde apps/api):
    DATABASE_URL=postgresql+psycopg://cupid:…@127.0.0.1:5432/cupid_e2e7 \
      uv run python ../../infra/e2e/phase7_connections.py [--port 8767] [--keep]
Sale con 1 al primer fallo.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import secrets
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
PASSWORD = "e2e-phase7-pass-42"
NATIVE = {"X-Cupii-Client": "native"}
API_DIR = Path(__file__).resolve().parents[2] / "apps" / "api"
STEPS: list[str] = []
NAME_TO_N = {spec.name: n for n, spec in enumerate(ROSTER)}
EXTRA_N = {f"Cupido{k}": 100 + k - 1 for k in range(1, 13)}
FORBIDDEN = {
    "gender", "email", "birthDate", "distance", "distanceKm", "fits", "noFits", "validCount",
    "supportFits", "supportValidCount", "supportState", "confidence", "accountId", "accountLow",
    "accountHigh", "otherAccountId", "otherDecision", "opportunityId", "endedBy", "pairId",
    "cupidAccountId", "evaluationId", "photoId", "storageKey", "closeReason", "invalidReason",
}  # fmt: skip
EXTRA_TARGETS = ("Irene:Álvaro", "Gema:Olga", "Berta:Biel")
METRICS: dict[str, Any] = {}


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


def scrub(doc: Any) -> Any:
    """A response without the per-request noise (signed URLs and times)."""
    noise = {"urls", "mediaExpiresAt", "recordedAt", "viewedAt", "deliveredAt"}
    if isinstance(doc, dict):
        return {k: scrub(v) for k, v in doc.items() if k not in noise}
    if isinstance(doc, list):
        return [scrub(v) for v in doc]
    return doc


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
        cwd=API_DIR, env=env, capture_output=True, text=True, timeout=900, check=False,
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
        self.client.headers["Authorization"] = f"Bearer {r.json()['tokens']['accessToken']}"
        self.email = email

    def call(self, method: str, path: str, **kw: Any) -> httpx.Response:
        t0 = time.perf_counter()
        r = self.client.request(method, f"/api/v1{path}", **kw)
        METRICS.setdefault("latencies_ms", {}).setdefault(f"{method} {_shape(path)}", []).append(
            (time.perf_counter() - t0) * 1000
        )
        return r

    def feed(self, limit: int = 10) -> dict[str, Any]:
        r = self.call("GET", f"/recommendations?limit={limit}")
        if r.status_code != 200:
            raise Failure(f"feed de {self.email}: {r.status_code} {r.text[:200]}")
        data: dict[str, Any] = r.json()
        return data

    def rec_id(self) -> str:
        items = self.feed()["items"]
        if len(items) != 1:
            raise Failure(f"{self.email}: se esperaba 1 recomendación, hay {len(items)}")
        return str(items[0]["id"])

    def decide(self, rec: str, decision: str, op: str | None = None) -> httpx.Response:
        return self.call(
            "POST",
            f"/recommendations/{rec}/decision",
            json={"decision": decision, "operationId": op or str(uuid.uuid4())},
        )

    def revert(self, rec: str, kind: str) -> httpx.Response:
        return self.call(
            "POST", f"/recommendations/{rec}/{kind}", json={"operationId": str(uuid.uuid4())}
        )


def _shape(path: str) -> str:
    parts = [
        ("{id}" if len(p) == 36 and p.count("-") == 4 else p) for p in path.split("?")[0].split("/")
    ]
    return "/".join(parts)


class Db:
    """Direct read-only queries (sync psycopg) to check what the API never exposes."""

    def __init__(self, url: str) -> None:
        self.url = url.replace("+psycopg", "")

    def rows(self, sql: str, *params: Any) -> list[tuple[Any, ...]]:
        with psycopg.connect(self.url) as conn, conn.cursor() as cur:
            cur.execute(sql, params)  # type: ignore[arg-type]
            return cur.fetchall()

    def execute(self, sql: str, *params: Any) -> None:
        with psycopg.connect(self.url) as conn, conn.cursor() as cur:
            cur.execute(sql, params)  # type: ignore[arg-type]
            conn.commit()

    def opp(self, a: str, b: str) -> dict[str, Any]:
        rows = self.rows(
            "SELECT o.id::text, o.status, o.close_reason, mp.recommendation_lock, "
            "(SELECT count(*) FROM matches m WHERE m.opportunity_id = o.id) "
            "FROM connection_opportunities o JOIN matchmaking_pairs mp ON mp.id = o.pair_id "
            "JOIN profiles x ON x.account_id = o.account_low JOIN profiles y ON y.account_id = o.account_high "
            "WHERE (x.first_name = %s AND y.first_name = %s) OR (x.first_name = %s AND y.first_name = %s)",
            a, b, b, a,
        )  # fmt: skip
        if not rows:
            return {}
        i, st, why, lock, m = rows[0]
        return {"id": i, "status": st, "reason": why, "lock": lock, "matches": m}

    def expire(self, opp_id: str) -> None:
        """Time passes: the opportunity's whole life is moved into the past."""
        self.execute(
            "UPDATE connection_opportunities SET available_at = now() - interval '20 days', "
            "created_at = now() - interval '20 days', expires_at = now() - interval '1 hour' WHERE id = %s",
            opp_id,
        )

    def counts(self) -> dict[str, int]:
        out = {}
        for table in (
            "connection_opportunities",
            "connection_participants",
            "matches",
            "connection_evidence",
        ):
            out[table] = self.rows(f"SELECT count(*) FROM {table}")[0][0]  # noqa: S608
        return out

    def cupids_of(self, opp_id: str) -> list[str]:
        rows = self.rows(
            "SELECT p.first_name FROM connection_evidence e JOIN profiles p ON p.account_id = e.cupid_account_id "
            "WHERE e.opportunity_id = %s AND e.decision = 'fit' ORDER BY 1",
            opp_id,
        )
        return [r[0] for r in rows]


def email_of(name: str) -> str:
    n = NAME_TO_N.get(name, EXTRA_N.get(name))
    return f"mm-escenario-{n}@example.com"


def photo_urls(person: dict[str, Any]) -> list[str]:
    return [str(p["urls"]["full"]) for p in person.get("photos", [])]


def run(api: Api, env: dict[str, str], db_url: str) -> None:
    base = api.base
    db = Db(db_url)

    if (
        "cupid_e2e" in db_url
    ):  # BD de pruebas propia: arranque limpio (las cuentas eliminadas dejan lápida)
        db.execute(
            "TRUNCATE accounts, connection_events, evaluation_audit RESTART IDENTITY CASCADE"
        )
    print("1. Siembra: Cupidos votan por los servicios reales hasta `supported`; generación real")
    out = tool(
        env, "cupid_api.devtools.connections.scenario", "reset", "--yes",
        *[x for t in EXTRA_TARGETS for x in ("--also-target", t)],
    )  # fmt: skip
    check(
        "Respaldo, oportunidades y decisiones" in out and out.count("'supported'") == 6,
        "escenario sembrado: 6 parejas respaldadas con sus oportunidades (servicios reales)",
    )
    counts = db.counts()
    check(
        counts["connection_opportunities"] == 6
        and counts["connection_participants"] == 12
        and counts["matches"] == 0,
        "6 oportunidades bilaterales (12 participaciones) y ningún match tras sembrar",
    )
    api.start()
    check(True, "uvicorn arrancado en 127.0.0.1 con la BD de pruebas propia")

    print("2. Autorización y forma de las respuestas")
    for method, path in (
        ("GET", "/recommendations"),
        ("GET", "/matches"),
        ("GET", "/cupid/impact"),
    ):
        check(
            httpx.request(method, f"{base}/api/v1{path}").status_code == 401,
            f"{method} {path} sin token: 401",
        )
    lucia, hugo = Session(base, email_of("Lucía")), Session(base, email_of("Hugo"))
    feed_l, feed_h = lucia.feed(), hugo.feed()
    check(
        feed_l["eligibility"] == feed_h["eligibility"] == "ready"
        and len(feed_l["items"]) == len(feed_h["items"]) == 1,
        "Lucía y Hugo reciben cada uno UNA recomendación (elegibilidad ready)",
    )
    rec_l, rec_h = feed_l["items"][0]["id"], feed_h["items"][0]["id"]
    check(rec_l != rec_h, "cada persona tiene su propio identificador de recomendación")
    check(
        not (walk_keys(feed_l) | walk_keys(feed_h)) & FORBIDDEN, "el feed no trae campos prohibidos"
    )
    person_h = feed_l["items"][0]["person"]
    check(
        person_h["firstName"] == "Hugo" and "lastName" not in person_h,
        "Lucía ve a Hugo (solo nombre, sin apellidos)",
    )
    check(
        all(httpx.get(base + u, timeout=20).status_code == 200 for u in photo_urls(person_h)[:2])
        and photo_urls(person_h),
        "las fotos de la recomendación se sirven por URL firmada (200)",
    )
    ajena = hugo.decide(rec_l, "interested")
    inexistente = hugo.decide(str(uuid.uuid4()), "interested")
    check(
        ajena.status_code == inexistente.status_code == 404
        and ajena.json()["code"] == inexistente.json()["code"] == "recommendation_not_found",
        "la recomendación ajena y la inexistente dan el mismo 404",
    )
    check(
        lucia.call("GET", "/cupid/impact").status_code == 403,
        "quien no es Cupido: 403 en «Mi impacto»",
    )

    print(
        "3. Principal (Lucía + Hugo): A acepta → sin match; B ve a A sin saber nada; B acepta → un match"
    )
    before_h = scrub(hugo.feed())
    op1 = str(uuid.uuid4())
    r = lucia.decide(rec_l, "interested", op1)
    check(
        r.status_code == 201 and r.json()["matchId"] is None and r.json()["state"] == "interested",
        "Lucía acepta: 201, sin match",
    )
    check(lucia.call("GET", "/matches").json()["items"] == [], "Lucía no tiene conexiones todavía")
    check(db.counts()["matches"] == 0, "ningún match en la BD tras una sola aceptación")
    check(
        scrub(hugo.feed()) == before_h,
        "el feed de Hugo es idéntico tras la aceptación de Lucía (no sabe nada)",
    )
    one_h = hugo.call("GET", f"/recommendations/{rec_h}").json()
    check(
        one_h["state"] == "pending" and not (walk_keys(one_h) & FORBIDDEN),
        "Hugo ve su recomendación pendiente, sin pistas",
    )
    r = lucia.decide(rec_l, "interested", op1)
    check(
        r.status_code == 200 and r.json()["replayed"] is True,
        "respuesta perdida: el reintento da 200 replayed",
    )
    r = lucia.decide(rec_l, "declined")
    check(
        r.status_code == 409 and r.json()["code"] == "decision_conflict",
        "otra decisión sin deshacer: 409 decision_conflict",
    )
    r = hugo.decide(rec_h, "interested")
    match_id = r.json()["matchId"]
    check(
        r.status_code == 201 and match_id and r.json()["matchStatus"] == "active",
        "Hugo acepta: 201 con match activo",
    )
    check(db.counts()["matches"] == 1, "exactamente un match en la BD")
    opp = db.opp("Lucía", "Hugo")
    check(
        opp["status"] == "matched" and opp["lock"] == "matched" and opp["matches"] == 1,
        "oportunidad `matched` y pareja bloqueada como `matched`",
    )
    ml, mh = lucia.call("GET", "/matches").json(), hugo.call("GET", "/matches").json()
    check(
        [m["id"] for m in ml["items"]] == [match_id] == [m["id"] for m in mh["items"]]
        and ml["items"][0]["celebrate"] is True
        and mh["items"][0]["celebrate"] is True,
        "ambos ven la conexión en /matches con `celebrate`",
    )
    check(
        ml["items"][0]["person"]["firstName"] == "Hugo"
        and mh["items"][0]["person"]["firstName"] == "Lucía",
        "cada persona ve a la otra (no a sí misma)",
    )
    check(not (walk_keys(ml) | walk_keys(mh)) & FORBIDDEN, "/matches sin campos prohibidos")
    detail = lucia.call("GET", f"/matches/{match_id}").json()
    check(
        detail["status"] == "active" and detail["chat"]["available"] is True,
        "detalle activo con el chat disponible (Fase 9)",
    )
    check(
        all(
            httpx.get(base + u, timeout=20).status_code == 200
            for u in photo_urls(detail["person"])[:2]
        )
        and photo_urls(detail["person"]),
        "las fotos de la conexión se sirven (200)",
    )
    r = lucia.revert(rec_l, "withdraw")
    check(
        r.status_code == 409
        and r.json()["code"] == "already_matched"
        and r.json()["matchId"] == match_id,
        "retirar tras el match: 409 already_matched",
    )
    r = hugo.decide(rec_h, "interested")
    check(
        r.status_code == 200 and r.json()["replayed"] is True and r.json()["matchId"] == match_id,
        "repetir la aceptación: mismo match, sin duplicar",
    )
    check(db.counts()["matches"] == 1, "sigue habiendo un único match")

    print("4. Celebración una vez por persona")
    check(
        lucia.call("POST", f"/matches/{match_id}/celebrated").status_code == 204,
        "Lucía marca la celebración (204)",
    )
    check(
        lucia.call("POST", f"/matches/{match_id}/celebrated").status_code == 204,
        "repetirlo es idempotente (204)",
    )
    check(
        lucia.call("GET", "/matches").json()["items"][0]["celebrate"] is False,
        "para Lucía ya no se celebra",
    )
    check(
        hugo.call("GET", "/matches").json()["items"][0]["celebrate"] is True,
        "para Hugo sigue pendiente",
    )
    check(
        hugo.feed()["pendingCelebrations"] == 1, "Hugo tiene 1 celebración pendiente en «Para ti»"
    )

    print("5. Persistencia tras reiniciar uvicorn")
    api.stop()
    api.start()
    lucia, hugo = Session(base, email_of("Lucía")), Session(base, email_of("Hugo"))
    ml, mh = lucia.call("GET", "/matches").json(), hugo.call("GET", "/matches").json()
    check(
        [m["id"] for m in ml["items"]] == [match_id] == [m["id"] for m in mh["items"]]
        and ml["items"][0]["celebrate"] is False
        and mh["items"][0]["celebrate"] is True,
        "el match y el estado de celebración persisten",
    )
    r = lucia.call("GET", f"/connections/operations/{op1}")
    check(
        r.status_code == 200 and r.json()["state"] == "interested",
        "la operación original sigue consultable tras el reinicio",
    )
    check(db.counts()["matches"] == 1, "un único match tras el reinicio")

    print("6. Cupido positivo: «Mi impacto» sin datos privados")
    cupids = db.cupids_of(opp["id"])
    check(len(cupids) >= 5, f"{len(cupids)} Cupidos contribuyeron con Flechazo a la pareja")
    cupid = Session(base, email_of(cupids[0]))
    imp = cupid.call("GET", "/cupid/impact")
    body = imp.json()
    check(
        imp.status_code == 200 and body["connections"] >= 1 and body["recommendations"] >= 1,
        "el Cupido positivo cuenta ≥ 1 recomendación y ≥ 1 conexión",
    )
    text = json.dumps(body)
    check(
        "Lucía" not in text
        and "Hugo" not in text
        and not (
            walk_keys(body) & (FORBIDDEN - {"fits", "noFits"})
            | walk_keys(body) & {"matchId", "pair", "people"}
        ),
        "«Mi impacto» no trae nombres, ids de match ni datos de las personas",
    )
    check(
        cupid.call("GET", "/matches").json()["items"] == [],
        "el Cupido no ve ninguna conexión ajena",
    )
    check(
        cupid.call("GET", f"/matches/{match_id}").status_code == 404,
        "ni puede abrir el match por su id (404)",
    )

    print("7. Finalizar la conexión (la otra persona no sabe quién)")
    r = hugo.call("POST", f"/matches/{match_id}/end", json={"operationId": str(uuid.uuid4())})
    check(r.status_code == 201 and r.json()["matchStatus"] == "ended", "Hugo finaliza la conexión")
    seen = lucia.call("GET", f"/matches/{match_id}").json()
    check(
        seen["status"] == "ended" and not seen.get("person") and "endedBy" not in walk_keys(seen),
        "Lucía ve «finalizada» sin saber quién ni perfil",
    )
    check(
        lucia.call("GET", "/matches").json()["items"] == [], "la conexión finalizada ya no se lista"
    )
    check(
        all(
            httpx.get(base + u, timeout=20).status_code == 404
            for u in photo_urls(detail["person"])[:2]
        ),
        "las fotos de la conexión finalizada ya no se sirven (404)",
    )
    check(
        db.opp("Lucía", "Hugo")["status"] == "matched" and db.counts()["matches"] == 1,
        "el match finalizado no se recrea ni se borra",
    )
    tool(env, "cupid_api.modules.connections.cli", "generate")
    check(
        db.counts()["matches"] == 1 and db.counts()["connection_opportunities"] == 6,
        "una pasada de generación no resucita la pareja",
    )

    print("8. Rechazo (Nuria + Diego): quien rechaza no cambia nada para la otra persona")
    nuria, diego = Session(base, email_of("Nuria")), Session(base, email_of("Diego"))
    rec_n, rec_d = nuria.rec_id(), diego.rec_id()
    snap_n = scrub(nuria.feed())
    r = diego.decide(rec_d, "declined")
    check(r.status_code == 201 and r.json()["state"] == "declined", "Diego descarta")
    check(scrub(nuria.feed()) == snap_n, "el feed de Nuria es idéntico tras el descarte de Diego")
    check(
        nuria.call("GET", f"/recommendations/{rec_n}").status_code == 200,
        "la recomendación de Nuria sigue ahí (un rechazo no la cierra)",
    )
    r = nuria.decide(rec_n, "interested")
    check(r.status_code == 201 and r.json()["matchId"] is None, "Nuria acepta: no hay match")
    check(
        db.opp("Nuria", "Diego")["status"] == "open" and db.counts()["matches"] == 1,
        "la oportunidad sigue abierta, sin match nuevo",
    )
    nd = db.opp("Nuria", "Diego")
    db.expire(nd["id"])
    r = nuria.call("GET", f"/recommendations/{rec_n}")
    r2 = diego.call("GET", f"/recommendations/{rec_d}")
    check(
        r.status_code == r2.status_code == 410 and r.json()["code"] == r2.json()["code"],
        "caducada: 410 idéntico para ambos",
    )
    tool(env, "cupid_api.modules.connections.cli", "expire")
    nd = db.opp("Nuria", "Diego")
    check(
        nd["status"] == "closed" and nd["reason"] == "declined" and nd["lock"] == "declined",
        "cerrada como `declined`, memoria de rechazo en la pareja",
    )
    check(nuria.feed()["items"] == [] and diego.feed()["items"] == [], "ninguno la recibe de nuevo")
    tool(env, "cupid_api.modules.connections.cli", "generate")
    check(
        db.opp("Nuria", "Diego")["status"] == "closed"
        and db.counts()["connection_opportunities"] == 6,
        "la generación no la recrea (memoria de rechazo)",
    )
    r = nuria.decide(rec_n, "interested")
    check(
        r.status_code == 410,
        "la aceptación antigua de Nuria no se reutiliza tras la caducidad (410)",
    )

    print("9. Sin respuesta (Sara + Marcos): caducidad")
    sara, marcos = Session(base, email_of("Sara")), Session(base, email_of("Marcos"))
    rec_s, rec_m = sara.rec_id(), marcos.rec_id()
    sm = db.opp("Sara", "Marcos")
    db.expire(sm["id"])
    a = sara.decide(rec_s, "interested")
    b = marcos.decide(rec_m, "interested")
    check(
        a.status_code == b.status_code == 410
        and a.json()["code"] == b.json()["code"] == "recommendation_expired",
        "tras caducar, aceptar da 410 recommendation_expired a ambos",
    )
    sm = db.opp("Sara", "Marcos")
    check(
        sm["status"] == "closed" and sm["reason"] == "expired" and sm["lock"] is None,
        "cerrada como `expired`, pareja liberada",
    )
    check(db.counts()["matches"] == 1, "ninguna caducidad crea un match")
    tool(env, "cupid_api.modules.connections.cli", "generate")
    check(
        db.counts()["connection_opportunities"] == 6, "no hay oportunidad nueva para el mismo ciclo"
    )

    print("10. Retirada y pareja invalidada por preferencias (Irene + Álvaro)")
    irene, alvaro = Session(base, email_of("Irene")), Session(base, email_of("Álvaro"))
    rec_i, rec_a = irene.rec_id(), alvaro.rec_id()
    check(irene.decide(rec_i, "interested").status_code == 201, "Irene acepta")
    r = irene.revert(rec_i, "withdraw")
    check(r.status_code == 201 and r.json()["state"] == "pending", "Irene retira su interés")
    r = alvaro.decide(rec_a, "interested")
    check(
        r.status_code == 201 and r.json()["matchId"] is None,
        "Álvaro acepta después: sin match (el interés retirado no cuenta)",
    )
    check(irene.revert(rec_i, "withdraw").status_code == 409, "retirar sin interés vigente: 409")
    check(
        irene.decide(rec_i, "interested").json()["matchId"] is not None,
        "si Irene vuelve a aceptar, ahora sí hay match",
    )
    # Segunda tanda sobre otra pareja: sin match, invalidación por preferencias.
    # (Álvaro ya está conectado: se usa la propia oportunidad de Gema + Olga más abajo; aquí, retirada y undo.)
    check(
        db.counts()["matches"] == 2,
        "dos matches en total (Lucía+Hugo finalizado, Irene+Álvaro activo)",
    )

    print("11. Aceptaciones simultáneas (Gema + Olga): un único match; retirada del consentimiento")
    gema, olga = Session(base, email_of("Gema")), Session(base, email_of("Olga"))
    rec_g, rec_o = gema.rec_id(), olga.rec_id()
    results: list[httpx.Response] = []

    def go(s: Session, rec: str) -> None:
        results.append(s.decide(rec, "interested"))

    threads = [
        threading.Thread(target=go, args=(gema, rec_g)),
        threading.Thread(target=go, args=(olga, rec_o)),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    ids = {r.json().get("matchId") for r in results if r.json().get("matchId")}
    check(
        all(r.status_code == 201 for r in results) and len(ids) == 1,
        "dos aceptaciones a la vez: un único `matchId`",
    )
    check(
        db.opp("Gema", "Olga")["matches"] == 1 and db.counts()["matches"] == 3,
        "un único match de Gema + Olga en la BD",
    )
    version = BY_KIND[ConsentKind.SENSITIVE_PROFILE_DATA].version
    r = gema.call(
        "PUT",
        "/account/consents",
        json={
            "decisions": [{"kind": "sensitive_profile_data", "version": version, "granted": False}]
        },
    )
    check(r.status_code == 200, "Gema retira el consentimiento sensible")
    seen = olga.call("GET", f"/matches/{ids.pop()}").json()
    check(
        seen["status"] == "ended" and olga.call("GET", "/matches").json()["items"] == [],
        "la conexión pasa a finalizada para Olga",
    )
    after = gema.feed()
    check(
        after["eligibility"] in ("consent_required", "not_seeking") and after["items"] == [],
        f"Gema, sin consentimiento, ve el estado `{after['eligibility']}` y ninguna recomendación",
    )

    print("12. Pareja invalidada por preferencias y cuenta eliminada (Berta + Biel)")
    berta, biel = Session(base, email_of("Berta")), Session(base, email_of("Biel"))
    rec_b, rec_bi = berta.rec_id(), biel.rec_id()
    tool(
        env,
        "cupid_api.devtools.matchmaking.scenario",
        "change-prefs",
        "--who",
        "Biel",
        "--age-min",
        "70",
        "--age-max",
        "90",
        "--yes",
    )
    r = berta.decide(rec_b, "interested")
    check(
        r.status_code == 410 and r.json()["code"] == "recommendation_unavailable",
        "preferencias que rompen la compatibilidad: 410 recommendation_unavailable",
    )
    check(
        db.opp("Berta", "Biel")["status"] == "closed" and db.counts()["matches"] == 3,
        "oportunidad cerrada y ningún match",
    )
    check(
        biel.decide(rec_bi, "interested").status_code == 410, "la otra persona recibe el mismo 410"
    )

    print("13. Cuenta eliminada")
    r = irene.call("POST", "/account/deletion", json={"password": PASSWORD, "confirm": "DELETE"})
    check(r.status_code == 202, f"Irene elimina su cuenta ({r.status_code} {r.text[:150]})")
    r = alvaro.call("GET", "/matches").json()
    check(r["items"] == [], "Álvaro ya no ve la conexión con la cuenta eliminada")
    check(
        not db.rows(
            "SELECT 1 FROM connection_participants cp JOIN accounts a ON a.id = cp.account_id WHERE a.email IS NULL"
        ),
        "sin participaciones colgando de cuentas eliminadas",
    )

    print("14. Reconciliación y estadísticas")
    # La eliminación de Irene deja la oportunidad `matched` con UNA participación (a propósito,
    # ADR 0020 §9); desde la corrección D-05 `reconcile` lo reconoce y queda limpio.
    out = tool(env, "cupid_api.modules.connections.cli", "reconcile", ok=(0,))
    check(
        '"missing_opportunities": 0' in out
        and '"matched_without_match": 0' in out
        and '"orphan_locks": 0' in out
        and '"wrong_participant_count": 0' in out,
        "make connections-reconcile limpio (la cuenta eliminada no da falso positivo, D-05)",
    )
    out = tool(env, "cupid_api.modules.connections.cli", "stats", "--json")
    check('"withMatch"' in out, "make connections-stats responde")
    api.stop()
    METRICS["summary"] = {
        key: {"n": len(v), "p50": sorted(v)[len(v) // 2], "max": max(v)}
        for key, v in METRICS.get("latencies_ms", {}).items()
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--keep", action="store_true", help="no borrar el directorio de medios")
    ap.add_argument("--metrics-out", default=None)
    args = ap.parse_args()
    url = os.environ.get("DATABASE_URL", "")
    if "cupid_e2e" not in url and "cupid_test" not in url:
        print(
            "RECHAZADO: DATABASE_URL debe apuntar a una BD cupid_e2e*/cupid_test (nunca a datos ajenos)."
        )
        return 2
    media = tempfile.mkdtemp(prefix="cupii-e2e7-media-")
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
        run(api, env, url)
    except Failure as exc:
        print(f"  ✗ FALLO: {exc}")
        return 1
    finally:
        api.stop()
        if not args.keep:
            subprocess.run(["rm", "-rf", media], check=False)  # noqa: S603, S607
    if args.metrics_out:
        Path(args.metrics_out).write_text(json.dumps(METRICS.get("summary", {}), indent=1))
    print(f"\nOK: {len(STEPS)} comprobaciones en {time.time() - started:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
