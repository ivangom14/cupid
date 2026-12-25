# ruff: noqa: E501, S105  (E2E script: fixed synthetic password, long lines)
"""Escenario E2E de la Fase 9 (chat privado entre matches) contra una API REAL (uvicorn + PostgreSQL).

Arranca uvicorn en 127.0.0.1 (con `--ws-max-size 65536`, como `make api`) sobre una BD de pruebas
PROPIA (`cupid_e2e9`, con PostGIS y las migraciones aplicadas). Siembra el escenario sintético de la
Fase 7 con los servicios reales (Cupidos que votan hasta `supported`, generación real) y crea el match
Lucía + Hugo por la API real (dos «Me interesa»; nunca un match a mano). Después, con clientes
WebSocket reales (`websockets`) y HTTP:

  1. Sin match ⇒ no hay conversación (404) y el socket rechaza el envío.
  2. Envío Lucía → Hugo en tiempo real: `ack` + `message.created` (sentByMe por destinatario), lectura
     de Hugo ⇒ `conversation.read` para ambos con los contadores correctos.
  3. Reintento con el mismo `clientMessageId` por el socket y por HTTP ⇒ un único mensaje.
  4. Hugo sin conexión: Lucía escribe; Hugo vuelve y recupera con `GET …/messages?after=`.
  5. Reinicio de uvicorn con los sockets abiertos: se cierran, los mensajes siguen (PostgreSQL) y
     tras reconectar el chat sigue funcionando sin perder ni duplicar nada.
  6. Cierre de sesión de Lucía ⇒ su socket se cierra con 4401 al instante.
  7. Hugo bloquea ⇒ la otra persona recibe `conversation.changed` y nada más; nadie puede escribir.

Datos ficticios (`@example.com`); no imprime tokens ni contraseñas ni el texto de los mensajes.

Uso (desde apps/api):
    DATABASE_URL=postgresql+psycopg://cupid:…@127.0.0.1:5432/cupid_e2e9 \
      uv run python ../../infra/e2e/chat_e2e.py [--port 8769]
Sale con 1 al primer fallo.
"""

from __future__ import annotations

import argparse
import contextlib
import json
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
from websockets.sync.client import ClientConnection, connect

from cupid_api.devtools.matchmaking.scenario import ROSTER

logging.getLogger("httpx").setLevel(logging.WARNING)
PASSWORD = "e2e-phase9-pass-42"
NATIVE = {"X-Cupii-Client": "native"}
API_DIR = Path(__file__).resolve().parents[2] / "apps" / "api"
STEPS: list[str] = []
NAME_TO_N = {spec.name: n for n, spec in enumerate(ROSTER)}


class Failure(Exception):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise Failure(message)
    STEPS.append(message)
    print(f"  ✓ {message}")


class Api:
    """The uvicorn process (restartable) and the environment shared with the tools."""

    def __init__(self, port: int, env: dict[str, str]) -> None:
        self.port, self.env = port, env
        self.proc: subprocess.Popen[bytes] | None = None
        self.base = f"http://127.0.0.1:{port}"
        self.ws_url = f"ws://127.0.0.1:{port}/api/v1/chat/socket"

    def start(self) -> None:
        self.proc = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "uvicorn", "cupid_api.main:app", "--host", "127.0.0.1",
             "--port", str(self.port), "--log-level", "warning", "--ws-max-size", "65536"],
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
            self.proc.wait(timeout=30)
            self.proc = None


def tool(env: dict[str, str], module: str, *args: str) -> str:
    out = subprocess.run(  # noqa: S603
        [sys.executable, "-m", module, *args],
        cwd=API_DIR, env=env, capture_output=True, text=True, timeout=900, check=False,
    )  # fmt: skip
    if out.returncode != 0:
        raise Failure(f"{module} {args[:1]} falló ({out.returncode}): {out.stderr[-400:]}")
    return out.stdout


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


class User:
    def __init__(self, base: str, email: str) -> None:
        self.client = httpx.Client(base_url=base, headers=NATIVE, timeout=30)
        r = self.client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        if r.status_code != 200:
            raise Failure(f"login de {email}: {r.status_code}")
        self.token = str(r.json()["tokens"]["accessToken"])
        self.client.headers["Authorization"] = f"Bearer {self.token}"
        self.email = email

    def call(self, method: str, path: str, **kw: Any) -> httpx.Response:
        return self.client.request(method, f"/api/v1{path}", **kw)

    def decide(self, rec: str) -> httpx.Response:
        return self.call(
            "POST",
            f"/recommendations/{rec}/decision",
            json={"decision": "interested", "operationId": str(uuid.uuid4())},
        )

    def rec_id(self) -> str:
        return str(self.call("GET", "/recommendations?limit=10").json()["items"][0]["id"])

    def send_http(self, conv: str, body: str, cid: str) -> httpx.Response:
        return self.call(
            "POST", f"/conversations/{conv}/messages", json={"clientMessageId": cid, "body": body}
        )


class Sock:
    """A synchronous WebSocket client; frames are never printed."""

    def __init__(self, url: str, token: str) -> None:
        self.ws: ClientConnection = connect(url, open_timeout=10, max_size=2**20, legacy=True)
        self.ws.send(json.dumps({"type": "auth", "token": token}))
        first = self.recv()
        if first.get("type") != "ready":
            raise Failure(f"el socket no quedó listo: {first.get('type')}")

    def send(self, frame: dict[str, Any]) -> None:
        self.ws.send(json.dumps(frame))

    def recv(self, timeout: float = 5.0, *, changed: bool = False) -> dict[str, Any]:
        """Next frame. `conversation.changed` is skipped unless `changed`: the outbox reader (every
        2 s) legitimately announces the match creation to whoever is connected by then."""
        deadline = time.time() + timeout
        while True:
            data = json.loads(self.ws.recv(timeout=max(0.05, deadline - time.time())))
            assert isinstance(data, dict)  # noqa: S101
            if changed or data.get("type") != "conversation.changed":
                return data

    def quiet(self, seconds: float = 0.5) -> bool:
        """No message/read frame arrives for `seconds`."""
        try:
            self.recv(seconds)
        except TimeoutError:
            return True
        return False

    def closed_code(self, timeout: float = 8.0) -> int | None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                self.ws.recv(timeout=max(0.1, deadline - time.time()))
            except TimeoutError:
                continue
            except Exception:
                break
        return self.ws.close_code if self.ws.close_code is not None else None

    def close(self) -> None:
        with contextlib.suppress(Exception):
            self.ws.close()


def email_of(name: str) -> str:
    return f"mm-escenario-{NAME_TO_N[name]}@example.com"


def send_frame(conv: str, cid: str, body: str) -> dict[str, Any]:
    return {"type": "message.send", "conversationId": conv, "clientMessageId": cid, "body": body}


def run(api: Api, env: dict[str, str], db_url: str) -> None:
    db = Db(db_url)
    db.execute("TRUNCATE accounts, connection_events, evaluation_audit RESTART IDENTITY CASCADE")
    print("1. Siembra del escenario (servicios reales) y arranque de uvicorn")
    out = tool(env, "cupid_api.devtools.connections.scenario", "reset", "--yes")
    check("Respaldo, oportunidades y decisiones" in out, "escenario sembrado con los servicios reales")
    api.start()
    check(True, "uvicorn arrancado en 127.0.0.1 (--ws-max-size 65536)")
    lucia, hugo = User(api.base, email_of("Lucía")), User(api.base, email_of("Hugo"))

    print("2. Sin match no hay conversación")
    bogus = str(uuid.uuid4())
    sock_l = Sock(api.ws_url, lucia.token)
    sock_l.send(send_frame(bogus, str(uuid.uuid4()), "no debería salir"))
    err = sock_l.recv()
    check(
        err.get("type") == "error" and err.get("code") == "conversation_not_found",
        "enviar a una conversación inexistente por el socket ⇒ error conversation_not_found",
    )
    check(lucia.call("GET", "/conversations").json()["items"] == [], "Lucía no tiene conversaciones sin match")

    print("3. Match por la API real (dos «Me interesa»)")
    rec_l, rec_h = lucia.rec_id(), hugo.rec_id()
    check(lucia.decide(rec_l).json()["matchId"] is None, "la aceptación de Lucía no crea match")
    sock_l.send(send_frame(bogus, str(uuid.uuid4()), "tampoco"))
    check(sock_l.recv().get("code") == "conversation_not_found", "con una sola aceptación sigue sin haber chat")
    made = hugo.decide(rec_h).json()
    conv = str(made["matchId"])
    check(bool(conv) and conv != "None", "la segunda aceptación crea el match (único)")
    check(
        [c["id"] for c in lucia.call("GET", "/conversations").json()["items"]] == [conv],
        "la conversación (mismo id que el match) aparece para Lucía",
    )

    print("4. Tiempo real: envío, recepción y lectura")
    sock_h = Sock(api.ws_url, hugo.token)
    cid = str(uuid.uuid4())
    sock_l.send(send_frame(conv, cid, "Hola Hugo, ¿qué tal?"))
    frames_l = [sock_l.recv(), sock_l.recv()]
    ack = next(f for f in frames_l if f["type"] == "ack")
    check(ack["ref"] == cid and ack["replayed"] is False and ack["message"]["seq"] == 1, "ack del envío (seq 1)")
    got_h = sock_h.recv()
    check(
        got_h["type"] == "message.created"
        and got_h["message"]["sentByMe"] is False
        and got_h["message"]["clientMessageId"] is None
        and got_h["conversationId"] == conv,
        "Hugo recibe message.created (sentByMe=false, sin clientMessageId)",
    )
    check(
        hugo.call("GET", "/conversations/summary").json() == {"unreadConversations": 1, "unreadMessages": 1},
        "contador de no leídos de Hugo = 1",
    )
    sock_h.send({"type": "read", "conversationId": conv, "upToSeq": 1})
    mine = sock_h.recv()
    check(
        mine["type"] == "conversation.read" and mine["reader"] == "me" and mine["unreadCount"] == 0,
        "Hugo marca leído: conversation.read (me, unreadCount 0)",
    )
    other = sock_l.recv()
    check(
        other["type"] == "conversation.read" and other["reader"] == "other" and "unreadCount" not in other,
        "Lucía recibe conversation.read (other, sin unreadCount)",
    )

    print("5. Reintentos sin duplicados")
    sock_l.send(send_frame(conv, cid, "Hola Hugo, ¿qué tal?"))
    again = sock_l.recv()
    check(again["type"] == "ack" and again["replayed"] is True, "reintento por el socket ⇒ ack replayed")
    r = lucia.send_http(conv, "Hola Hugo, ¿qué tal?", cid)
    check(r.status_code == 200 and r.json()["replayed"] is True, "reintento por HTTP ⇒ 200 replayed")
    check(sock_h.quiet(), "Hugo no recibe duplicados")
    check(db.rows("SELECT count(*) FROM chat_messages")[0][0] == 1, "un único mensaje en PostgreSQL")

    print("6. Hugo sin conexión: recuperación por HTTP")
    sock_h.close()
    for text in ("segundo", "tercero"):
        sock_l.send(send_frame(conv, str(uuid.uuid4()), text))
        sock_l.recv()
        sock_l.recv()
    sock_h = Sock(api.ws_url, hugo.token)
    check(sock_h.quiet(), "al reconectar el socket no reenvía nada (la verdad está en PostgreSQL)")
    page = hugo.call("GET", f"/conversations/{conv}/messages?after=1").json()
    check([m["seq"] for m in page["items"]] == [2, 3], "GET messages?after=1 devuelve los mensajes 2 y 3")

    print("7. Reinicio de uvicorn con los sockets abiertos")
    api.stop()
    check(sock_l.closed_code() is not None and sock_h.closed_code() is not None, "los sockets se cierran al parar la API")
    api.start()
    lucia, hugo = User(api.base, email_of("Lucía")), User(api.base, email_of("Hugo"))
    hist = hugo.call("GET", f"/conversations/{conv}/messages").json()
    check([m["seq"] for m in hist["items"]] == [1, 2, 3], "tras el reinicio el historial está completo (1, 2, 3)")
    sock_l, sock_h = Sock(api.ws_url, lucia.token), Sock(api.ws_url, hugo.token)
    sock_h.send(send_frame(conv, str(uuid.uuid4()), "ya estoy"))
    check(sock_h.recv()["type"] in ("message.created", "ack"), "Hugo escribe tras el reinicio")
    sock_h.recv()
    got = sock_l.recv()
    check(got["type"] == "message.created" and got["message"]["seq"] == 4, "Lucía lo recibe en tiempo real (seq 4)")

    print("8. Cierre de sesión con el socket abierto")
    r = lucia.call("POST", "/auth/logout")
    check(r.status_code == 204, "logout de Lucía: 204")
    check(sock_l.closed_code(3) == 4401, "el socket de Lucía se cierra con 4401 al instante")
    check(lucia.call("GET", "/conversations").status_code == 401, "su token ya no sirve (401)")
    lucia = User(api.base, email_of("Lucía"))
    sock_l = Sock(api.ws_url, lucia.token)

    print("9. Bloqueo con los sockets abiertos")
    r = hugo.call(
        "POST",
        "/safety/blocks",
        json={"target": {"kind": "conversation", "id": conv}, "operationId": str(uuid.uuid4())},
    )
    check(r.status_code == 201, "Hugo bloquea desde el chat")
    for who, sock in (("Lucía", sock_l), ("Hugo", sock_h)):
        frame = sock.recv(8, changed=True)
        check(
            frame == {"type": "conversation.changed", "conversationId": conv},
            f"{who} recibe solo conversation.changed (sin motivo)",
        )
    sock_l.send(send_frame(conv, str(uuid.uuid4()), "¿sigues ahí?"))
    check(sock_l.recv().get("code") == "conversation_unavailable", "Lucía ya no puede escribir (conversation_unavailable)")
    check(hugo.send_http(conv, "hola", str(uuid.uuid4())).status_code == 410, "ni Hugo por HTTP (410)")
    check(db.rows("SELECT count(*) FROM chat_messages")[0][0] == 4, "el historial se conserva en PostgreSQL (4 mensajes)")
    sock_l.close()
    sock_h.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8769)
    args = ap.parse_args()
    url = os.environ.get("DATABASE_URL", "")
    if "cupid_e2e" not in url and "cupid_test" not in url:
        print("RECHAZADO: DATABASE_URL debe apuntar a una BD cupid_e2e*/cupid_test (nunca a datos ajenos).")
        return 2
    media = tempfile.mkdtemp(prefix="cupii-e2e9-media-")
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
        subprocess.run(["rm", "-rf", media], check=False)  # noqa: S603, S607
    print(f"\nOK: {len(STEPS)} comprobaciones en {time.time() - started:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
