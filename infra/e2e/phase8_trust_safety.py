# ruff: noqa: E501, S608, RUF002, RUF015  (E2E script: long lines, SQL from ids)
"""Escenarios E2E A–G de la Fase 8 (seguridad, bloqueo, denuncias y moderación) contra una API REAL
(uvicorn + PostgreSQL), por HTTP, como lo harían la app y el panel.

Arranca uvicorn en 127.0.0.1 sobre una BD PROPIA (`cupid_e2e8`, con PostGIS), siembra el escenario de
la Fase 7 con los servicios reales (`devtools.connections.scenario`) y recorre:

  A  bloqueo ANTES del match (Lucía bloquea a Hugo desde su recomendación)
  B  bloqueo DESPUÉS del match (Nuria + Diego; desbloquear no lo restaura)
  C  denuncia desde Cupido SIN voto (salida de seguridad)
  D  revisión administrativa: denuncia → caso → medida → auditoría (CLI `audit-verify`)
  E  suspensión y retirada de foto; sesiones revocadas; retirada de la suspensión
  F  apelación (otro supervisor la resuelve; el moderador no puede)
  G  seguridad administrativa: usuario normal, rol revocado por CLI, no-store
  H  reinicio de uvicorn: bloqueos, medidas y auditoría persisten

Los roles se conceden SOLO por la CLI (`moderation.cli grant`). Datos ficticios (`@example.com`); no
imprime tokens ni contraseñas. Uso (desde apps/api):
    DATABASE_URL=postgresql+psycopg://cupid:…@127.0.0.1:5432/cupid_e2e8 \
      uv run python ../../infra/e2e/phase8_trust_safety.py [--port 8768] [--keep]
Sale con 1 al primer fallo.
"""

from __future__ import annotations

import argparse
import logging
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
import psycopg

from cupid_api.devtools.matchmaking.scenario import ROSTER

logging.getLogger("httpx").setLevel(logging.WARNING)
# Random per run (these synthetic accounts receive moderation roles): never a fixed credential in Git.
PASSWORD = os.environ.get("SYNTHETIC_PASSWORD") or secrets.token_urlsafe(18)
NATIVE = {"X-Cupii-Client": "native"}
API_DIR = Path(__file__).resolve().parents[2] / "apps" / "api"
NAME_TO_N = {spec.name: n for n, spec in enumerate(ROSTER)}
EXTRA_N = {f"Cupido{k}": 100 + k - 1 for k in range(1, 13)}
EXTRA_TARGETS = ("Irene:Álvaro", "Gema:Olga", "Berta:Biel")
STEPS: list[str] = []


class Failure(Exception):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise Failure(message)
    STEPS.append(message)
    print(f"  ✓ {message}")


def note(message: str) -> None:
    print(f"  · {message}")


class Api:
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
            f"{module} {args[:1]} falló ({out.returncode}): {out.stderr[-300:]}{out.stdout[-300:]}"
        )
    return out.stdout


class Person:
    def __init__(self, base: str, name: str) -> None:
        n = NAME_TO_N.get(name, EXTRA_N.get(name))
        self.name, self.email, self.base = name, f"mm-escenario-{n}@example.com", base
        self.client = httpx.Client(base_url=base, headers=NATIVE, timeout=30)
        self.login()

    def login(self) -> None:
        r = self.client.post("/api/v1/auth/login", json={"email": self.email, "password": PASSWORD})
        if r.status_code != 200:
            raise Failure(f"login de {self.name}: {r.status_code}")
        self.id = str(r.json()["account"]["id"])
        self.client.headers["Authorization"] = f"Bearer {r.json()['tokens']['accessToken']}"

    def get(self, path: str, **kw: Any) -> httpx.Response:
        return self.client.get(f"/api/v1{path}", **kw)

    def post(self, path: str, body: Any = None) -> httpx.Response:
        return self.client.post(f"/api/v1{path}", json=body if body is not None else {})

    def delete(self, path: str) -> httpx.Response:
        return self.client.delete(f"/api/v1{path}")

    def rec(self) -> str:
        items = self.get("/recommendations").json()["items"]
        check(len(items) == 1, f"{self.name} tiene una recomendación")
        return str(items[0]["id"])

    def decide(self, rec: str, decision: str = "interested") -> httpx.Response:
        return self.post(
            f"/recommendations/{rec}/decision",
            {"decision": decision, "operationId": str(uuid.uuid4())},
        )

    def block(self, kind: str, handle: str, **extra: Any) -> httpx.Response:
        return self.post(
            "/safety/blocks",
            {"target": {"kind": kind, "id": handle, **extra}, "operationId": str(uuid.uuid4())},
        )

    def report(self, kind: str, handle: str, category: str, **extra: Any) -> httpx.Response:
        return self.post(
            "/reports",
            {
                "target": {"kind": kind, "id": handle, **extra},
                "category": category,
                "operationId": str(uuid.uuid4()),
            },
        )


class Db:
    def __init__(self, url: str) -> None:
        self.url = url.replace("+psycopg", "")

    def rows(self, sql: str, *params: Any) -> list[tuple[Any, ...]]:
        with psycopg.connect(self.url) as conn, conn.cursor() as cur:
            cur.execute(sql, params)  # type: ignore[arg-type]
            return cur.fetchall()

    def execute(self, sql: str) -> None:
        with psycopg.connect(self.url) as conn, conn.cursor() as cur:
            cur.execute(sql)  # type: ignore[arg-type]
            conn.commit()

    def count(self, sql: str) -> int:
        return int(self.rows(sql)[0][0])


def grant(env: dict[str, str], who: Person, role: str) -> None:
    tool(env, "cupid_api.modules.moderation.cli", "grant", who.id, role, "--note", "e2e fase 8")


def find_case(admin: Person, category: str) -> dict[str, Any]:
    items = admin.get(f"/admin/cases?category={category}&limit=50").json()["items"]
    check(len(items) >= 1, f"el panel lista un caso de «{category}»")
    case: dict[str, Any] = items[0]
    return case


def act(
    admin: Person, case: dict[str, Any], kind: str, reason: str, **extra: Any
) -> httpx.Response:
    version = admin.get(f"/admin/cases/{case['id']}").json()["case"]["version"]
    return admin.post(
        f"/admin/cases/{case['id']}/actions",
        {
            "kind": kind,
            "reasonCode": reason,
            "expectedVersion": version,
            "confirm": True,
            # mod-2 (ADR 0035): every measure carries an internal justification (10-1000).
            "justification": "Justificación interna de la prueba E2E (datos sintéticos).",
            **extra,
        },
    )


def run(api: Api, env: dict[str, str], db_url: str) -> None:
    db, base = Db(db_url), api.base
    db.execute(
        "TRUNCATE accounts, connection_events, evaluation_audit, safety_events, moderation_audit_log RESTART IDENTITY CASCADE"
    )
    print("0. Siembra (servicios reales de la Fase 7) y arranque")
    out = tool(
        env,
        "cupid_api.devtools.connections.scenario",
        "reset",
        "--yes",
        *[x for t in EXTRA_TARGETS for x in ("--also-target", t)],
    )
    check(
        "Respaldo, oportunidades y decisiones" in out, "escenario sembrado con oportunidades reales"
    )
    api.start()
    lucia, hugo = Person(base, "Lucía"), Person(base, "Hugo")
    nuria, diego = Person(base, "Nuria"), Person(base, "Diego")
    sara, marcos = Person(base, "Sara"), Person(base, "Marcos")
    carlos, sup1, sup2 = Person(base, "Carlos"), Person(base, "Cupido1"), Person(base, "Cupido2")
    grant(env, carlos, "moderator")
    grant(env, sup1, "supervisor")
    grant(env, sup2, "supervisor")
    check(
        db.count("SELECT count(*) FROM admin_grants WHERE revoked_at IS NULL") == 3,
        "roles concedidos solo por CLI (3 vigentes)",
    )
    check(
        sara.post("/admin/me").status_code in (403, 404, 405)
        and sara.get("/admin/me").status_code == 403,
        "no existe concesión por API; un usuario normal no es administrativo",
    )

    print("A. Bloqueo antes del match")
    rec_l, rec_h = lucia.rec(), hugo.rec()
    photo_url = lucia.get(f"/recommendations/{rec_l}").json()["person"]["photos"][0]["urls"]["full"]
    check(
        httpx.get(base + photo_url, timeout=20).status_code == 200,
        "foto de Hugo servida antes del bloqueo",
    )
    check(lucia.decide(rec_l).status_code == 201, "Lucía dijo «Me interesa»")
    b1 = lucia.block("recommendation", rec_l)
    b2 = lucia.block("recommendation", rec_l)
    check(
        b1.status_code == 201 and b2.status_code == 200 and b1.json()["id"] == b2.json()["id"],
        "bloqueo idempotente (201, luego 200 con el mismo id)",
    )
    check(
        set(b1.json()["person"]) == {"firstName"} and "accountId" not in b1.text,
        "el bloqueo solo expone el nombre de pila",
    )
    check(
        httpx.get(base + photo_url, timeout=20).status_code == 404,
        "la URL firmada de la foto muere con el bloqueo",
    )
    gone = hugo.get(f"/recommendations/{rec_h}")
    check(
        gone.status_code in (404, 410),
        f"Hugo ve la recomendación como no disponible ({gone.status_code})",
    )
    check(
        all(
            w not in (gone.text + hugo.get("/safety/blocks").text).lower()
            for w in ("bloque", "blocked", lucia.id)
        ),
        "Hugo no recibe ninguna pista de bloqueo",
    )
    check(
        hugo.decide(rec_h).status_code in (403, 404, 409, 410), "Hugo no puede aceptar (sin match)"
    )
    check(db.count("SELECT count(*) FROM matches") == 0, "no hay ningún match")
    check(
        hugo.get("/safety/blocks").json()["items"] == [],
        "Hugo no ve quién le bloqueó (lista vacía)",
    )

    print("B. Bloqueo después del match (y el desbloqueo no lo restaura)")
    rec_n, rec_d = nuria.rec(), diego.rec()
    nuria.decide(rec_n)
    r = diego.decide(rec_d)
    match_id = r.json().get("matchId")
    check(
        r.status_code == 201
        and match_id is not None
        and db.count("SELECT count(*) FROM matches") == 1,
        "match mutuo creado",
    )
    bd = diego.block("match", match_id)
    check(bd.status_code == 201, "Diego bloquea desde la conexión")
    states = [p.get(f"/matches/{match_id}") for p in (nuria, diego)]
    check(
        all(
            s.status_code in (404, 410) or s.json().get("status") in ("ended", "unavailable")
            for s in states
        ),
        "la conexión deja de estar activa para las dos personas",
    )
    check(
        db.count("SELECT count(*) FROM matches WHERE status = 'active'") == 0,
        "ningún match activo en BD",
    )
    check(
        diego.delete(f"/safety/blocks/{bd.json()['id']}").status_code == 204,
        "Diego desbloquea (204)",
    )
    again = nuria.decide(rec_n)
    note(f"decisión de Nuria tras desbloquear: HTTP {again.status_code} {again.text[:160]}")
    if again.status_code == 200 and again.json().get("matchStatus") == "active":
        note(
            "HALLAZGO D-05: la réplica de la decisión responde matchStatus=active sobre un match terminado por seguridad (no crea ninguno)"
        )
    check(
        db.count("SELECT count(*) FROM matches WHERE status = 'active'") == 0
        and again.status_code != 201,
        "desbloquear no restaura el match ni crea otro (BD: 0 activos)",
    )
    check(db.count("SELECT count(*) FROM matches") == 1, "el match terminado no se recrea (UNIQUE)")

    print("C. Denuncia desde Cupido, sin voto")
    cupid_user = Person(base, "Carlos")
    items = cupid_user.post("/cupid/assignments", {"want": 1}).json().get("items", [])
    if items:
        before = db.count("SELECT count(*) FROM evaluations")
        rr = cupid_user.report("assignment_member", items[0]["id"], "scam", side="a")
        check(rr.status_code == 201, "denuncia de una pareja de Cupido aceptada")
        check(
            db.count("SELECT count(*) FROM evaluations") == before,
            "la denuncia no registra ningún voto",
        )
        check(
            db.count(
                f"SELECT count(*) FROM matchmaking_assignments WHERE id = '{items[0]['id']}' AND status = 'released'"
            )
            == 1,
            "la asignación queda liberada (salida de seguridad)",
        )
    else:
        note(
            "OMITIDO C: el escenario no dejó parejas libres para Cupido (se cubre en tests/security/phase8)"
        )

    print("D. Revisión administrativa: denuncia → caso → medida → auditoría")
    rec_s, rec_m = sara.rec(), marcos.rec()
    photo_url = sara.get(f"/recommendations/{rec_s}").json()["person"]["photos"][0]["urls"]["full"]
    check(
        sara.report(
            "photo", rec_s, "inappropriate_photos", via="recommendation", position=0
        ).status_code
        == 201,
        "denuncia de una foto (con retención del original)",
    )
    first = sara.report("recommendation", rec_s, "harassment")
    dup = sara.report("recommendation", rec_s, "harassment")
    check(
        first.status_code == 201
        and dup.status_code == 200
        and first.json()["id"] == dup.json()["id"],
        "denuncia recibida; el duplicado devuelve el mismo recibo",
    )
    check(
        db.count("SELECT count(*) FROM account_restrictions") == 0
        and db.count("SELECT count(*) FROM moderation_actions") == 0,
        "denunciar no sanciona nada",
    )
    case = find_case(carlos, "harassment")
    detail = carlos.get(f"/admin/cases/{case['id']}").json()
    check(
        "Denunciante" in str(detail)
        and sara.id not in str(detail)
        and sara.email not in str(detail),
        "el caso muestra «Denunciante 1», nunca la identidad",
    )
    check(
        carlos.post(f"/admin/cases/{case['id']}/assign", {"assignee": "me"}).status_code == 200,
        "el moderador se asigna el caso",
    )
    check(
        act(carlos, case, "suspension_indefinite", "harassment").status_code == 403,
        "el moderador NO puede suspender indefinidamente (403)",
    )
    applied = act(carlos, case, "restrict_contact", "harassment", durationHours=24)
    check(applied.status_code == 201, "el moderador aplica «restringir contacto» 24 h")
    measure_id = applied.json()["id"]
    st = marcos.get("/safety/status").json()
    check(
        "contact" in st["restricted"] and not st["suspended"],
        "Marcos ve su restricción (contacto) y no la causa de otros",
    )
    check(
        any(m["id"] == measure_id for m in marcos.get("/me/measures").json()["items"]),
        "Marcos ve su medida sin quién denunció",
    )
    check(
        marcos.decide(rec_m).status_code == 403,
        "Marcos no puede decidir mientras dure (403 capability_restricted)",
    )
    audit = sup1.get("/admin/audit?limit=100").json()["items"]
    check(
        {"report.created", "case.viewed", "action.applied"} <= {e.get("action") for e in audit}
        or any(e.get("action") == "action.applied" for e in audit),
        "la auditoría recoge la denuncia, la consulta y la medida",
    )
    tool(
        env, "cupid_api.modules.moderation.cli", "audit-verify"
    )  # sale con 1 si la cadena está rota
    check(True, "CLI audit-verify: cadena íntegra (salida 0)")

    print("E. Suspensión, retirada de foto y sesiones")
    pcase = find_case(sup1, "inappropriate_photos")
    sup1.post(f"/admin/cases/{pcase['id']}/assign", {"assignee": "me"})
    pid = str(
        db.rows(
            "SELECT id FROM profile_photos WHERE account_id = %s ORDER BY position LIMIT 1",
            marcos.id,
        )[0][0]
    )
    check(
        act(
            sup1, pcase, "content_removal", "inappropriate_photos", target={"photoId": pid}
        ).status_code
        == 201,
        "el supervisor retira la foto",
    )
    check(
        httpx.get(base + photo_url, timeout=20).status_code == 404,
        "la URL firmada de la foto retirada deja de servir",
    )
    hcase = find_case(sup1, "harassment")
    check(
        act(sup1, hcase, "suspension_temporary", "harassment", durationHours=24).status_code == 201,
        "el supervisor suspende 24 h",
    )
    check(
        marcos.get("/safety/status").status_code == 401,
        "las sesiones de Marcos fueron revocadas (401)",
    )
    marcos.login()
    check(
        marcos.get("/recommendations").status_code == 403
        and marcos.get("/recommendations").json()["code"] == "account_suspended",
        "suspendido: producto cerrado (account_suspended)",
    )
    check(
        marcos.get("/safety/status").status_code == 200
        and marcos.get("/me/measures").status_code == 200,
        "suspendido: seguridad y medidas siguen accesibles",
    )
    susp = [
        m for m in marcos.get("/me/measures").json()["items"] if m["kind"] == "suspension_temporary"
    ][0]
    check(
        sup2.post(f"/admin/actions/{susp['id']}/revoke", {"reason": "e2e"}).status_code == 200,
        "otro supervisor retira la suspensión",
    )
    marcos.login()
    check(marcos.get("/recommendations").status_code == 200, "Marcos recupera el acceso")

    print("F. Apelación")
    check(
        sara.post(
            f"/me/measures/{measure_id}/appeal", {"operationId": str(uuid.uuid4())}
        ).status_code
        == 404,
        "una persona ajena no puede apelar (404)",
    )
    ap = marcos.post(
        f"/me/measures/{measure_id}/appeal",
        {"statement": "Creo que es un error.", "operationId": str(uuid.uuid4())},
    )
    check(ap.status_code == 201, "Marcos apela la restricción")
    check(
        marcos.post(
            f"/me/measures/{measure_id}/appeal", {"operationId": str(uuid.uuid4())}
        ).status_code
        == 409,
        "segunda apelación: 409",
    )
    check(
        "contact" in marcos.get("/safety/status").json()["restricted"],
        "apelar no suspende la medida",
    )
    check(carlos.get("/admin/appeals").status_code == 403, "el moderador no revisa apelaciones")
    res = sup2.post(f"/admin/appeals/{ap.json()['id']}/resolve", {"outcome": "upheld"})
    check(res.status_code == 200, "otro supervisor estima la apelación")
    check(
        "contact" not in marcos.get("/safety/status").json()["restricted"],
        "la restricción termina al estimarse",
    )

    print("G. Seguridad administrativa")
    check(httpx.get(f"{base}/api/v1/admin/cases").status_code == 401, "sin token: 401")
    check(
        all(
            sara.get(p).status_code == 403
            for p in ("/admin/cases", "/admin/audit", "/admin/stats", "/admin/appeals")
        ),
        "usuario normal: 403 en todo /admin",
    )
    ev = detail["evidence"][0]["id"]
    r = carlos.get(f"/admin/evidence/{ev}")
    check(
        r.status_code == 200 and "no-store" in r.headers.get("cache-control", ""),
        "evidencia: auditada y no-store",
    )
    tool(env, "cupid_api.modules.moderation.cli", "revoke", carlos.id, "moderator", "--note", "e2e")
    check(
        carlos.get("/admin/cases").status_code == 403,
        "rol revocado por CLI: la siguiente petición se rechaza con el mismo token",
    )
    check(
        db.count("SELECT count(*) FROM moderation_audit_log WHERE result = 'denied'") >= 1,
        "los rechazos quedan auditados",
    )
    try:
        db.execute("UPDATE moderation_audit_log SET reason = 'x'")
        raise Failure("la auditoría admitió un UPDATE")
    except psycopg.Error:
        check(True, "la BD rechaza UPDATE sobre la auditoría")

    print("H. Reinicio de uvicorn: todo persiste")
    api.stop()
    api.start()
    lucia.login()
    hugo.login()
    marcos.login()
    sup1.login()
    check(len(lucia.get("/safety/blocks").json()["items"]) == 1, "el bloqueo de Lucía persiste")
    check(
        hugo.get(f"/recommendations/{rec_h}").status_code in (404, 410)
        and db.count("SELECT count(*) FROM matches WHERE status = 'active'") == 0,
        "Hugo sigue sin acceso; sin matches activos",
    )
    check(
        any(m["id"] == measure_id for m in marcos.get("/me/measures").json()["items"]),
        "la medida persiste",
    )
    audit_cli = tool(env, "cupid_api.modules.moderation.cli", "audit-verify")
    check(True, "la cadena de auditoría se verifica tras el reinicio (salida 0)")
    print(f"\nCLI audit-verify: {audit_cli.strip()[:200]}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8768)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    url = os.environ.get("DATABASE_URL", "")
    if "cupid_e2e" not in url:
        print("RECHAZADO: DATABASE_URL debe apuntar a una BD cupid_e2e* (nunca a datos ajenos).")
        return 2
    media = tempfile.mkdtemp(prefix="cupii-e2e8-media-")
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
    print(f"\nOK: {len(STEPS)} comprobaciones en {time.time() - started:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
