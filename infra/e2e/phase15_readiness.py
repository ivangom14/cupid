# ruff: noqa: E501, S608, RUF001, RUF002
"""Batería P1–P22 de la Fase 15 (preparación para producción) contra una API REAL (uvicorn +
PostgreSQL), por HTTP y por las CLI, como lo harían la app, la web pública y el panel.

Cada paso imprime su identificador (P1…P22) para la tabla de resultados de
docs/phases/15-production-readiness.md. Lo que exige una pantalla, un dispositivo, un servicio real
o una revisión jurídica NO se da por hecho aquí: se valida el comportamiento del servidor.

Datos: escenario sintético de la Fase 7 (`devtools.connections.scenario`, `@example.com`), correo con
el backend `console` (nada sale del proceso), SMS con el proveedor `file` (solo desarrollo, a una
carpeta temporal) y un número ficticio. Sin proveedores reales. No imprime tokens, códigos, claves ni
contraseñas. El paso del tiempo (objetivos de atención, bloqueo de MFA) se emula en la BD desechable.

Uso (desde apps/api; BD propia `cupid_e2e15` con PostGIS, recreada por infra/e2e/run_all.sh phase15):
    DATABASE_URL=postgresql+psycopg://cupid:…@127.0.0.1:5432/cupid_e2e15 \
      uv run python ../../infra/e2e/phase15_readiness.py [--port 8770] [--keep]
Sale con 1 al primer fallo.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

os.environ.setdefault("SYNTHETIC_PASSWORD", secrets.token_urlsafe(18))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx
import phase8_trust_safety as p8
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP

API_DIR = p8.API_DIR
PASSWORD = p8.PASSWORD
JUSTIFICATION = "Justificación interna de la validación P1–P22 (datos sintéticos)."
NEW_CATEGORIES = (
    "impersonation",
    "extortion",
    "non_consensual_intimate",
    "child_sexual_exploitation",
)
RESTRICTED = ("non_consensual_intimate", "child_sexual_exploitation")
FAKE_PHONE = "+34 612 345 678"  # ficticio: el proveedor `file` no envía nada
RESULTS: list[tuple[str, str]] = []


def check(condition: bool, pid: str, message: str) -> None:
    p8.check(condition, f"{pid} {message}")
    RESULTS.append((pid, message))


class Api(p8.Api):
    """As in phase 8, but stdout goes to a file: the console email backend prints the codes there."""

    def __init__(self, port: int, env: dict[str, str], log: Path) -> None:
        super().__init__(port, env)
        self.log = log

    def start(self) -> None:
        out = self.log.open("ab")
        self.proc = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "uvicorn", "cupid_api.main:app", "--host", "127.0.0.1",
             "--port", str(self.port), "--log-level", "warning"],
            cwd=API_DIR, env=self.env, stdout=out, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        deadline = time.time() + 40
        while time.time() < deadline:
            try:
                if httpx.get(f"{self.base}/api/v1/health", timeout=2).status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.5)
        raise p8.Failure("la API no arrancó")


class Mail:
    """Reads the codes the console email backend printed (never shown)."""

    def __init__(self, log: Path) -> None:
        self.log = log

    def blocks_to(self, address: str) -> list[str]:
        text = self.log.read_text(encoding="utf-8", errors="replace")
        blocks = text.split("--- email (console backend) ---")[1:]
        return [b for b in blocks if f"To: {address}" in b.split("\n", 2)[1]]

    def last_code(self, address: str) -> str:
        for _ in range(40):
            for block in reversed(self.blocks_to(address)):
                found = re.search(r"\b(\d{6})\b", block)
                if found:
                    return found.group(1)
            time.sleep(0.25)
        raise p8.Failure(f"no llegó ningún código a {address.split('@')[0]}@…")


def sms_code(folder: Path, since: float) -> str:
    for _ in range(40):
        files = sorted(
            (p for p in folder.glob("*") if p.stat().st_mtime >= since),
            key=lambda p: p.stat().st_mtime,
        )
        for path in reversed(files):
            found = re.search(r"\b(\d{6})\b", path.read_text(encoding="utf-8"))
            if found:
                return found.group(1)
        time.sleep(0.25)
    raise p8.Failure("no se escribió ningún SMS en la carpeta del proveedor `file`")


class Anon:
    """A client without a session (public web, sign-up)."""

    def __init__(self, base: str) -> None:
        self.client = httpx.Client(base_url=base, headers=p8.NATIVE, timeout=30)

    def post(self, path: str, body: Any) -> httpx.Response:
        return self.client.post(f"/api/v1{path}", json=body)

    def get(self, path: str) -> httpx.Response:
        return self.client.get(f"/api/v1{path}")


def documents(anon: Anon) -> list[dict[str, str]]:
    docs = anon.get("/legal/documents").json()["documents"]
    return [{"kind": d["kind"], "version": d["version"]} for d in docs if d["required"]]


def sign_up(anon: Anon, mail: Mail, email: str, password: str) -> httpx.Client:
    r = anon.post(
        "/auth/register",
        {"email": email, "password": password, "acceptedDocuments": documents(anon)},
    )
    p8.check(r.status_code == 202, "alta aceptada")
    v = anon.post(
        "/auth/email/verify", {"email": email, "code": mail.last_code(email), "password": password}
    )
    p8.check(v.status_code == 200, f"correo verificado ({v.status_code})")
    c = httpx.Client(base_url=anon.client.base_url, headers=p8.NATIVE, timeout=30)
    c.headers["Authorization"] = f"Bearer {v.json()['tokens']['accessToken']}"
    return c


def totp(secret_base32: str, at: float | None = None, offset: int = 0) -> str:
    padded = secret_base32 + "=" * (-len(secret_base32) % 8)
    key = base64.b32decode(padded)
    return (
        TOTP(key, 6, SHA1(), 30, enforce_key_length=False)  # noqa: S303 (RFC 6238, as the app does)
        .generate(int(at or time.time()) + 30 * offset)
        .decode()
    )


def enrol(env: dict[str, str], who: p8.Person) -> tuple[str, list[str]]:
    out = p8.tool(env, "cupid_api.modules.moderation.cli", "mfa-enroll", "--account", who.id)
    secret = re.search(r"secret-base32: (\S+)", out)
    codes = re.findall(r"^\s{2}(\S+)$", out, re.MULTILINE)
    p8.check(
        secret is not None and len(codes) == 10,
        "alta de MFA por CLI con 10 códigos de recuperación",
    )
    return secret.group(1), codes  # type: ignore[union-attr]


def case_of(db: p8.Db, subject: str, category: str) -> str:
    rows = db.rows(
        "SELECT id FROM moderation_cases WHERE subject_account_id = %s AND category = %s",
        uuid.UUID(subject),
        category,
    )
    p8.check(len(rows) == 1, f"hay un caso de {category}")
    return str(rows[0][0])


def version_of(admin: p8.Person, case: str) -> int:
    return int(admin.get(f"/admin/cases/{case}").json()["case"]["version"])


def run(api: Api, env: dict[str, str], db_url: str, mail: Mail, sms_dir: Path, media: Path) -> None:
    db, base = p8.Db(db_url), api.base
    db.execute(
        "TRUNCATE accounts, connection_events, evaluation_audit, safety_events, moderation_audit_log RESTART IDENTITY CASCADE"
    )
    print("0. Siembra del escenario sintético (servicios reales) y arranque")
    out = p8.tool(env, "cupid_api.devtools.connections.scenario", "reset", "--yes",
                  *[x for t in p8.EXTRA_TARGETS for x in ("--also-target", t)])  # fmt: skip
    p8.check("Respaldo, oportunidades y decisiones" in out, "escenario sembrado")
    api.start()
    anon = Anon(base)
    lucia, hugo = p8.Person(base, "Lucía"), p8.Person(base, "Hugo")
    nuria, diego = p8.Person(base, "Nuria"), p8.Person(base, "Diego")
    sara, marcos = p8.Person(base, "Sara"), p8.Person(base, "Marcos")
    carlos = p8.Person(base, "Carlos")
    sup, sup_mfa, sup_lock = (
        p8.Person(base, "Cupido1"),
        p8.Person(base, "Cupido3"),
        p8.Person(base, "Cupido4"),
    )
    p8.grant(env, carlos, "moderator")
    for s in (sup, sup_mfa, sup_lock):
        p8.grant(env, s, "supervisor")

    # A match with a conversation (Nuria + Diego) for the message report and P18.
    rec_n, rec_d = nuria.rec(), diego.rec()
    nuria.decide(rec_n)
    match_id = diego.decide(rec_d).json()["matchId"]
    sent = diego.post(
        f"/conversations/{match_id}/messages",
        {"clientMessageId": str(uuid.uuid4()), "body": "hola (sintético)"},
    )
    p8.check(sent.status_code in (200, 201), "Diego escribe a Nuria")
    message_id = sent.json()["message"]["id"]

    print("P1. Denuncias con las categorías nuevas (perfil, foto, mensaje)")
    cats = {c["id"] for c in sara.get("/reports/categories").json()}
    check(set(NEW_CATEGORIES) <= cats, "P1", "la app recibe las 4 categorías nuevas")
    rec_s = sara.rec()
    receipts = [
        sara.report("recommendation", rec_s, "impersonation"),
        sara.report("recommendation", rec_s, "extortion"),
        sara.report("photo", rec_s, "non_consensual_intimate", via="recommendation", position=0),
        nuria.report("message", message_id, "child_sexual_exploitation"),
    ]
    check(
        all(r.status_code == 201 for r in receipts),
        "P1",
        "perfil, foto y mensaje denunciados (201)",
    )
    check(
        all("category" not in r.text or "priority" not in r.text for r in receipts)
        and all(marcos.id not in r.text and diego.id not in r.text for r in receipts),
        "P1", "acuse genérico: sin prioridad ni ids de la otra persona",
    )  # fmt: skip

    print("P2 / P21. Casos restringidos y contenido retenido")
    mod_cases = carlos.get("/admin/cases?limit=50").json()["items"]
    check(
        not any(c["category"] in RESTRICTED for c in mod_cases),
        "P2",
        "la moderadora no ve casos restringidos",
    )
    ncii, csae = (
        case_of(db, marcos.id, "non_consensual_intimate"),
        case_of(db, diego.id, "child_sexual_exploitation"),
    )
    check(
        all(carlos.get(f"/admin/cases/{c}").status_code == 404 for c in (ncii, csae)),
        "P2",
        "ruta directa: 404",
    )
    check(
        sup.get(f"/admin/cases/{ncii}").status_code == 200,
        "P2",
        "el supervisor ve el caso íntimo no consentido",
    )
    detail = sup.get(f"/admin/cases/{csae}").json()
    check(detail["contentWithheld"] is True, "P2", "el caso CSAE aparece como contenido retenido")
    withheld = [e for e in detail["evidence"] if e["kind"] == "message_snapshot"]
    r = sup.get(f"/admin/evidence/{withheld[0]['id']}")
    check(
        r.status_code == 403 and r.json()["code"] == "evidence_withheld",
        "P2",
        "ni el supervisor abre el mensaje CSAE",
    )
    check(
        "hola (sintético)" not in sup.get(f"/admin/cases/{csae}").text,
        "P2",
        "el texto del mensaje no sale en el caso",
    )
    photo = str(
        db.rows(
            "SELECT resource_ref FROM moderation_reports WHERE category = 'non_consensual_intimate'"
        )[0][0]
    )
    db.execute(f"UPDATE profile_photos SET moderation_status = 'not_reviewed' WHERE id = '{photo}'")
    check(
        photo not in carlos.get("/admin/photos/review?limit=50").text,
        "P21",
        "la foto no aparece en la cola de la moderadora",
    )
    check(photo in sup.get("/admin/photos/review?limit=50").text, "P21", "sí en la del supervisor")
    check(
        carlos.get(f"/admin/photos/{photo}/image").status_code == 404
        and carlos.post(f"/admin/photos/{photo}/review", {"status": "approved"}).status_code == 404,
        "P21", "la moderadora no puede verla ni aprobarla",
    )  # fmt: skip
    check(
        sup.post(f"/admin/photos/{photo}/review", {"status": "rejected"}).status_code == 200,
        "P21",
        "el supervisor decide",
    )

    print("P3. Justificación obligatoria")
    ext = case_of(db, marcos.id, "extortion")
    p8.check(
        carlos.post(f"/admin/cases/{ext}/assign", {"assignee": "me"}).status_code == 200, "asignado"
    )
    body = {
        "kind": "restrict_contact",
        "reasonCode": "extortion",
        "confirm": True,
        "durationHours": 24,
    }
    r = carlos.post(
        f"/admin/cases/{ext}/actions", {**body, "expectedVersion": version_of(carlos, ext)}
    )
    check(r.status_code == 422, "P3", "medida sin justificación: rechazada (422)")
    r = carlos.post(
        f"/admin/cases/{ext}/actions",
        {**body, "expectedVersion": version_of(carlos, ext), "justification": JUSTIFICATION},
    )
    check(r.status_code == 201, "P3", "con justificación: aplicada (201)")
    audit = sup.get("/admin/audit?limit=100").text
    check(JUSTIFICATION not in audit and JUSTIFICATION not in marcos.get("/me/measures").text, "P3",
          "la justificación no sale en la auditoría ni la ve la persona")  # fmt: skip
    r = carlos.post(
        f"/admin/cases/{ext}/transition",
        {"to": "resolved_actioned", "expectedVersion": version_of(carlos, ext)},
    )
    check(r.status_code == 422, "P3", "resolver sin justificación: rechazado (422)")
    r = carlos.post(f"/admin/cases/{ext}/transition",
                    {"to": "resolved_actioned", "expectedVersion": version_of(carlos, ext), "resolutionJustification": JUSTIFICATION})  # fmt: skip
    check(r.status_code == 200, "P3", "resolver con justificación (200)")

    print("P4. Antigüedad y «retrasado» (reloj emulado en la BD desechable)")
    imp = case_of(db, marcos.id, "impersonation")
    db.execute(
        f"UPDATE moderation_cases SET created_at = now() - interval '30 hours' WHERE id = '{imp}'"
    )
    items = {c["id"]: c for c in carlos.get("/admin/cases?limit=50").json()["items"]}
    check(
        items[imp]["overdue"] is True and items[imp]["ageHours"] >= 30,
        "P4",
        "suplantación (P1, 24 h) a las 30 h: retrasado",
    )
    late = [c["id"] for c in carlos.get("/admin/cases?overdue=true&limit=50").json()["items"]]
    check(
        imp in late and all(items[c]["overdue"] for c in late if c in items),
        "P4",
        "filtro «solo retrasados»",
    )
    check(
        carlos.get("/admin/overview").json()["slaPolicyVersion"] == "sla-1", "P4", "política sla-1"
    )

    print("P6. Ficha de cuenta")
    view = carlos.get(f"/admin/accounts/{marcos.id}").json()
    text = json.dumps(view)
    check(
        not any(c in view["reportsReceivedByCategory"] for c in RESTRICTED),
        "P6",
        "sin categorías restringidas para la moderadora",
    )
    check(
        sara.id not in text and sara.email not in text,
        "P6",
        "recuentos sin la identidad del denunciante",
    )
    check("non_consensual_intimate" in sup.get(f"/admin/accounts/{marcos.id}").json()["reportsReceivedByCategory"], "P6",
          "el supervisor sí ve la restringida")  # fmt: skip

    print("P5. MFA: alta por CLI, código, repetición y recuperación")
    secret, recovery = enrol(env, sup_mfa)
    check(
        sup_mfa.get("/admin/mfa/status").json()["enrolled"] is True,
        "P5",
        "factor dado de alta por CLI",
    )
    code = totp(secret)
    check(
        sup_mfa.post("/admin/mfa/verify", {"code": code}).status_code == 200,
        "P5",
        "código TOTP aceptado",
    )
    check(
        sup_mfa.get("/admin/cases?limit=1").status_code == 200,
        "P5",
        "panel accesible con la sesión elevada",
    )
    r = sup_mfa.post("/admin/mfa/verify", {"code": code})
    check(
        r.status_code == 403 and r.json()["code"] == "invalid_code",
        "P5",
        "el mismo código se rechaza (anti-repetición)",
    )
    sup_mfa.login()  # a new session: not elevated
    r = sup_mfa.get("/admin/cases?limit=1")
    check(
        r.status_code == 403 and r.json()["code"] == "admin_mfa_required",
        "P5",
        "sesión nueva sin elevar: 403 admin_mfa_required",
    )
    check(
        sup_mfa.post("/admin/mfa/recovery", {"code": recovery[0]}).status_code == 200,
        "P5",
        "código de recuperación aceptado",
    )
    sup_mfa.login()
    check(
        sup_mfa.post("/admin/mfa/recovery", {"code": recovery[0]}).status_code == 403,
        "P5",
        "y solo una vez",
    )
    check(
        secret not in sup.get("/admin/audit?limit=100").text,
        "P5",
        "el secreto no sale en la auditoría",
    )

    print("P22. MFA: bloqueo escalado (paso del tiempo emulado en la BD)")
    secret4, _ = enrol(env, sup_lock)
    p8.check(
        sup_lock.post("/admin/mfa/verify", {"code": totp(secret4)}).status_code == 200,
        "factor activado",
    )
    sup_lock.login()
    wrong = f"{(int(totp(secret4)) + 500000) % 1000000:06d}"

    def lock_minutes() -> float:
        time.sleep(
            61
        )  # past the per-minute rate limit (ADR 0034), which answers 429 rate_limited first
        for _ in range(5):
            r = sup_lock.post("/admin/mfa/verify", {"code": wrong})
        p8.check(
            r.status_code == 429 and r.json()["code"] == "mfa_locked",
            f"bloqueo (429; recibido {r.status_code} {r.json().get('code')})",
        )
        until = db.rows(
            "SELECT locked_until - now() FROM admin_mfa_factors WHERE account_id = %s",
            uuid.UUID(sup_lock.id),
        )[0][0]
        return float(until.total_seconds()) / 60

    first = lock_minutes()
    check(14 < first <= 15, "P22", f"5 fallos: bloqueo de 15 min ({first:.1f})")
    db.execute(
        f"UPDATE admin_mfa_factors SET locked_until = now() WHERE account_id = '{sup_lock.id}'"
    )
    second = lock_minutes()
    check(29 < second <= 30, "P22", f"otros 5 fallos en 24 h: 30 min ({second:.1f})")

    print("P8 / P9. Bloqueo de edad y corrección por soporte")
    young_email, young_pw = (
        f"p15-edad-{secrets.token_hex(3)}@example.com",
        secrets.token_urlsafe(18),
    )
    young = sign_up(anon, mail, young_email, young_pw)
    today = datetime.now(UTC).date()
    minor = date(today.year - 16, 6, 15).isoformat()
    r = young.put("/api/v1/account/age", json={"birthDate": minor, "confirmsAdult": True})
    check(
        r.status_code in (403, 422),
        "P8",
        f"fecha de menor rechazada ({r.status_code} {r.json().get('code')})",
    )
    r = young.put(
        "/api/v1/account/age",
        json={"birthDate": date(today.year - 30, 6, 15).isoformat(), "confirmsAdult": True},
    )
    check(
        r.status_code == 403 and r.json()["code"] == "age_declaration_locked",
        "P8",
        "otra fecha: 403 age_declaration_locked",
    )
    account = young.get("/api/v1/account").json()
    check(
        account["ageDeclarationLocked"] is True,
        "P8",
        "la app recibe ageDeclarationLocked (pantalla de bloqueo)",
    )
    young_id = str(account["id"])
    # A locked account never stored a date: support only lifts the lock (the person declares again).
    cli = [
        "correct-birth-date",
        "--account",
        young_id,
        "--reason",
        "support_verified_adult",
        "--actor",
        "soporte-p15",
        "--unlock-age",
    ]
    p8.tool(env, "cupid_api.modules.identity.cli", *cli)
    check(db.rows("SELECT age_rejected_at IS NOT NULL FROM accounts WHERE id = %s", uuid.UUID(young_id))[0][0], "P9",
          "sin --confirm: simulacro, nada cambia")  # fmt: skip
    p8.tool(env, "cupid_api.modules.identity.cli", *cli, "--confirm")
    check(
        young.get("/api/v1/account").json()["ageDeclarationLocked"] is False,
        "P9",
        "con --confirm: bloqueo retirado",
    )
    adult = date(today.year - 30, 6, 15).isoformat()
    r = young.put("/api/v1/account/age", json={"birthDate": adult, "confirmsAdult": True})
    check(
        r.status_code in (200, 204), "P9", f"la persona vuelve a declarar su edad ({r.status_code})"
    )
    fix = ["correct-birth-date", "--account", young_id, "--date", date(today.year - 31, 2, 1).isoformat(),
           "--reason", "support_verified_error", "--actor", "soporte-p15", "--confirm"]  # fmt: skip
    p8.tool(env, "cupid_api.modules.identity.cli", *fix)
    birth = db.rows("SELECT birth_date FROM accounts WHERE id = %s", uuid.UUID(young_id))[0][0]
    check(str(birth) == fix[4], "P9", "soporte corrige una fecha errónea (auditado)")
    p8.tool(env, "cupid_api.modules.identity.cli", "correct-birth-date", "--account", young_id, "--date", minor,
            "--reason", "support_verified_minor", "--actor", "soporte-p15", "--confirm")  # fmt: skip
    status = db.rows("SELECT status FROM accounts WHERE id = %s", uuid.UUID(young_id))[0][0]
    check(status == "disabled", "P9", "fecha de menor verificada: cuenta deshabilitada")
    events = json.dumps(
        [list(r) for r in db.rows("SELECT event_type, details::text FROM security_events")],
        default=str,
    )
    check(
        minor not in events and adult not in events and fix[4] not in events,
        "P9",
        "la auditoría no guarda fechas",
    )

    print("P10. Historial de consentimientos")
    hist = sara.get("/account/consents/history").json()["items"]
    sensitive = next(h for h in hist if h["kind"] == "sensitive_profile_data")
    r = sara.client.put(
        "/api/v1/account/consents",
        json={
            "decisions": [
                {
                    "kind": "sensitive_profile_data",
                    "version": sensitive["version"],
                    "granted": False,
                }
            ]
        },
    )
    check(r.status_code == 200, "P10", "retirar «datos sensibles»")
    latest = [
        h
        for h in sara.get("/account/consents/history").json()["items"]
        if h["kind"] == "sensitive_profile_data"
    ]
    check(
        len(latest) == len([h for h in hist if h["kind"] == "sensitive_profile_data"]) + 1,
        "P10",
        "nuevo registro en el historial",
    )
    newest = max(latest, key=lambda h: h["recordedAt"])
    check(
        newest["status"] == "withdrawn" and newest["context"] == "account_settings",
        "P10",
        "con su contexto (account_settings)",
    )

    print("P11. Exportación de datos")
    r = sara.post("/account/data-export", {"password": PASSWORD})
    check(
        r.status_code == 200 and "attachment" in r.headers.get("content-disposition", ""),
        "P11",
        "descarga JSON",
    )
    check(sara.email in r.text, "P11", "contiene tus datos")
    check(
        all(
            x not in r.text
            for x in (marcos.id, marcos.email, hugo.id, hugo.email, nuria.id, diego.id, lucia.email)
        ),
        "P11",
        "ningún id ni correo de otras personas",
    )

    print("P12. Contactos públicos")
    contacts = anon.get("/legal/contacts").json()
    check(set(contacts) == {"safetyEmail", "privacyEmail", "childSafetyEmail", "supportUrl"} and contacts["safetyEmail"] is None,
          "P12", "sin CONTACT_* en desarrollo: vacíos (la app muestra «pendiente de configurar»)")  # fmt: skip

    print("P13. Páginas legales")
    for page in ("privacidad", "terminos", "normas", "seguridad-infantil"):
        html = httpx.get(f"{base}/legal/{page}/", timeout=20)
        external = re.findall(r"""(?:src|href)=["'](?:https?:)?//""", html.text)
        check(html.status_code == 200 and "orrador" in html.text and "[PENDIENTE" in html.text and not external,
              "P13", f"/legal/{page}/: borrador, [PENDIENTE] y sin recursos externos")  # fmt: skip

    print("P16. Cuenta suspendida eliminada desde la web: no vuelve a registrarse")
    hcase = case_of(db, marcos.id, "impersonation")
    sup.post(f"/admin/cases/{hcase}/assign", {"assignee": "me"})
    r = sup.post(f"/admin/cases/{hcase}/actions", {"kind": "suspension_temporary", "reasonCode": "impersonation", "confirm": True,
                                                   "durationHours": 72, "expectedVersion": version_of(sup, hcase), "justification": JUSTIFICATION})  # fmt: skip
    p8.check(r.status_code == 201, f"suspensión aplicada ({r.status_code})")
    p8.check(
        anon.post("/account-deletion/requests", {"email": marcos.email}).status_code == 202,
        "solicitud web",
    )
    done = anon.post(
        "/account-deletion/confirm",
        {"email": marcos.email, "code": mail.last_code(marcos.email), "confirm": True},
    )
    check(
        done.status_code == 200 and done.json()["status"] in ("completed", "storage_pending"),
        "P16",
        "la cuenta suspendida se elimina desde la web",
    )
    check(
        db.count("SELECT count(*) FROM evasion_guards") == 1,
        "P16",
        "queda la guarda (HMAC), no el correo",
    )
    before = len(mail.blocks_to(marcos.email))
    r = anon.post(
        "/auth/register",
        {
            "email": marcos.email,
            "password": secrets.token_urlsafe(18),
            "acceptedDocuments": documents(anon),
        },
    )
    time.sleep(1.5)
    check(
        r.status_code == 202 and len(mail.blocks_to(marcos.email)) == before,
        "P16",
        "nuevo alta: misma respuesta, sin código ni cuenta",
    )

    print("P14 / P17. Eliminación desde la app y ficheros de fotos")
    rec_l = lucia.rec()
    photo_url = lucia.get(f"/recommendations/{rec_l}").json()["person"]["photos"][0]["urls"]["full"]
    p8.check(
        httpx.get(base + photo_url, timeout=20).status_code == 200, "foto de Hugo servida antes"
    )
    hugo_files = [
        r[0]
        for r in db.rows(
            "SELECT storage_key FROM profile_photos WHERE account_id = %s", uuid.UUID(hugo.id)
        )
    ]

    def count_files() -> int:
        return sum(
            1 for k in hugo_files for _ in (media / "photos" / k[:2] / k).rglob("*") if _.is_file()
        )

    p8.check(count_files() > 0, "Hugo tiene ficheros de fotos en disco")
    r = hugo.post("/account/deletion", {"confirm": "DELETE", "password": PASSWORD})
    check(
        r.status_code == 202 and len(r.json()["receiptToken"]) >= 32,
        "P14",
        "eliminación en la app con comprobante",
    )
    receipt = r.json()["receiptToken"]
    check(hugo.get("/account").status_code == 401, "P14", "el token antiguo deja de servir")
    check(
        anon.post("/account-deletion/status", {"receiptToken": receipt}).json()["status"]
        == "completed",
        "P14",
        "estado «completada»",
    )
    check(count_files() == 0, "P17", "los ficheros (original y variantes) desaparecen del disco")
    check(
        httpx.get(base + photo_url, timeout=20).status_code == 404,
        "P17",
        "la URL firmada deja de servir",
    )

    print("P18. La otra persona del match")
    r = nuria.post("/account/deletion", {"confirm": "DELETE", "password": PASSWORD})
    p8.check(r.status_code == 202, "Nuria elimina su cuenta")
    conv = diego.get(f"/conversations/{match_id}")
    check(
        conv.status_code in (404, 410),
        "P18",
        f"la conversación ya no está disponible para Diego ({conv.status_code})",
    )
    listed = diego.get("/conversations").json()["items"]
    check(all(str(c.get("id")) != str(match_id) for c in listed), "P18", "ni aparece en su lista")
    m = diego.get(f"/matches/{match_id}")
    check(
        m.status_code in (404, 410) or m.json().get("status") != "active",
        "P18",
        "la conexión figura como no disponible",
    )
    check(
        db.count("SELECT count(*) FROM chat_messages") == 0,
        "P18",
        "los mensajes se borran también para Diego (texto actual)",
    )

    print("P15. Eliminación web por correo y por teléfono; respuesta idéntica")
    email = f"p15-web-{secrets.token_hex(3)}@example.com"
    sign_up(anon, mail, email, secrets.token_urlsafe(18))
    unknown = anon.post(
        "/account-deletion/requests", {"email": f"nadie-{secrets.token_hex(3)}@example.com"}
    )
    known = anon.post("/account-deletion/requests", {"email": email})
    check(
        unknown.status_code == known.status_code == 202 and unknown.text == known.text,
        "P15",
        "correo: misma respuesta exista o no",
    )
    done = anon.post(
        "/account-deletion/confirm",
        {"email": email, "code": mail.last_code(email), "confirm": True},
    )
    check(
        done.status_code == 200 and done.json()["status"] == "completed",
        "P15",
        "correo: eliminada con comprobante",
    )
    since = time.time()
    p8.check(
        anon.post("/auth/phone/code", {"phone": FAKE_PHONE, "region": "ES"}).status_code == 202,
        "código de alta por teléfono",
    )
    v = anon.post(
        "/auth/phone/verify",
        {
            "phone": FAKE_PHONE,
            "region": "ES",
            "code": sms_code(sms_dir, since),
            "acceptedDocuments": documents(anon),
        },
    )
    p8.check(v.status_code == 200, f"alta por teléfono ({v.status_code})")
    phone_token = v.json()["tokens"]["accessToken"]
    unknown = anon.post("/account-deletion/requests", {"phone": "+34 699 000 111", "region": "ES"})
    time.sleep(1.1)
    since = time.time()
    known = anon.post("/account-deletion/requests", {"phone": FAKE_PHONE, "region": "ES"})
    check(
        unknown.status_code == known.status_code == 202 and unknown.text == known.text,
        "P15",
        "teléfono: misma respuesta exista o no",
    )
    done = anon.post(
        "/account-deletion/confirm",
        {"phone": FAKE_PHONE, "region": "ES", "code": sms_code(sms_dir, since), "confirm": True},
    )
    check(
        done.status_code == 200 and done.json()["status"] == "completed",
        "P15",
        "teléfono: eliminada con comprobante",
    )
    check(httpx.get(f"{base}/api/v1/account", headers={"Authorization": f"Bearer {phone_token}"}, timeout=20).status_code == 401,
          "P15", "la sesión de la cuenta eliminada deja de servir")  # fmt: skip
    check(
        httpx.get(f"{base}/cuenta/eliminar/", timeout=20).status_code == 200,
        "P15",
        "la página /cuenta/eliminar/ se sirve",
    )

    print(
        "Registros: sin correos, teléfonos, códigos ni justificaciones fuera del correo de consola"
    )
    log = api.log.read_text(encoding="utf-8", errors="replace")
    outside_mail = re.sub(
        r"--- email \(console backend\) ---.*?(?=\n\{|\Z)", "", log, flags=re.DOTALL
    )
    leaks = [
        x
        for x in (JUSTIFICATION, FAKE_PHONE.replace(" ", ""), "612345678", secret)
        if x in outside_mail
    ]
    check(not leaks, "Logs", "ningún dato sensible en los registros de la API")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    url = os.environ.get("DATABASE_URL", "")
    if "cupid_e2e" not in url:
        print("RECHAZADO: DATABASE_URL debe apuntar a una BD cupid_e2e* (nunca a datos ajenos).")
        return 2
    work = Path(tempfile.mkdtemp(prefix="cupii-e2e15-"))
    media, sms_dir, log = work / "media", work / "sms", work / "api.log"
    sms_dir.mkdir()
    env = {
        **os.environ,
        "APP_ENV": "development",
        "AUTH_TOKEN_SECRET": secrets.token_urlsafe(48),  # random per run, never stored
        "SYNTHETIC_PASSWORD": PASSWORD,
        "MEDIA_ROOT": str(media),
        "MATCHMAKING_GENERATION_INTERVAL_SECONDS": "0",
        "PHOTO_MAINTENANCE_INTERVAL_SECONDS": "0",
        "EMAIL_BACKEND": "console",
        "SMS_PROVIDER": "file",
        "SMS_FILE_DIR": str(sms_dir),
        "PYTHONPATH": str(API_DIR / "src"),
        "PYTHONUNBUFFERED": "1",
    }
    api = Api(args.port, env, log)
    started = time.time()
    try:
        run(api, env, url, Mail(log), sms_dir, media)
    except p8.Failure as exc:
        print(f"  ✗ FALLO: {exc}")
        return 1
    finally:
        api.stop()
        if not args.keep:
            subprocess.run(["rm", "-rf", str(work)], check=False)  # noqa: S603, S607
    ids = sorted({pid for pid, _ in RESULTS}, key=lambda s: (len(s), s))
    print(
        f"\nOK: {len(RESULTS)} comprobaciones de {', '.join(ids)} en {time.time() - started:.0f} s"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
