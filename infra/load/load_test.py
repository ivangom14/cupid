"""Reproducible HTTP load test of the cupii API (Phase 13). SYNTHETIC DATA ONLY, local only.

    make load-test USERS=100 DURATION=60        (see infra/load/README.md)

Steps: (1) drop/create/migrate a dedicated database (`cupid_load*`); (2) create a small set of
compatible couples and Cupids (devtools `insert_people`), generate pairs, and let them reach a
real match THROUGH THE API (votes, «Me interesa», messages); (3) seed the population with
`devtools.matchmaking.seed`; (4) start one uvicorn worker (random secret, console email,
rate limiting OFF: every virtual user comes from 127.0.0.1 and would share the per-IP budgets);
(5) sign every virtual user in and run the scenario mix for the requested time, sampling the API
process (CPU, RSS from /proc) and PostgreSQL connections (pg_stat_activity).

Results are written as JSON + Markdown. They describe THIS machine and data set only.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import platform
import random
import secrets
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import psycopg
from websockets.asyncio.client import ClientConnection, connect

REPO = Path(__file__).resolve().parents[2]
API_DIR = REPO / "apps" / "api"
NATIVE = {"X-Cupii-Client": "native"}
COUPLES = 25  # 50 matched people (chat); 6 Cupids vote each couple (30 votes/min/Cupid policy)
COUPLE_CUPIDS = 6
TIMEOUT = 30.0
SLOW_QUERY_MS = 500
WEIGHTS = {
    "profile": 25,
    "cupid": 20,
    "para_ti": 15,
    "connections": 8,
    "chat": 22,
    "notifications": 10,
}


# ------------------------------------------------------------------ measurements
class Stats:
    def __init__(self) -> None:
        self.latency: dict[str, list[float]] = defaultdict(list)
        self.status: dict[str, Counter[str]] = defaultdict(Counter)

    def add(self, name: str, ms: float, status: str) -> None:
        self.latency[name].append(ms)
        self.status[name][status] += 1

    def summary(self, elapsed: float) -> dict[str, Any]:
        rows: dict[str, Any] = {}
        for name in sorted(n for n in self.latency if n != "setup"):
            values = sorted(self.latency[name])
            codes = self.status[name]
            rows[name] = {
                "n": len(values),
                "rps": round(len(values) / elapsed, 2),
                "p50Ms": round(pct(values, 50), 1),
                "p95Ms": round(pct(values, 95), 1),
                "p99Ms": round(pct(values, 99), 1),
                "maxMs": round(values[-1], 1),
                "statuses": dict(sorted(codes.items())),
                "errors": sum(v for k, v in codes.items() if is_error(k)),
                "rateLimited": codes.get("429", 0),
                "timeouts": codes.get("timeout", 0),
            }
        return rows


def pct(values: list[float], p: int) -> float:
    if not values:
        return 0.0
    return values[min(len(values) - 1, round(p / 100 * (len(values) - 1)))]


def is_error(status: str) -> bool:
    """Server failures and transport problems. 4xx other than 429 are counted as errors too,
    except the business answers a concurrent scenario legitimately gets (409/410)."""
    if status in ("timeout", "transport", "no_ack"):
        return True
    if not status.isdigit():
        return False
    code = int(status)
    return code >= 400 and code not in (409, 410, 429)


class Sampler:
    """API process CPU/RSS and database connections, once per second."""

    def __init__(self, pid: int | None, dsn: str) -> None:
        self.pid, self.dsn = pid, dsn
        self.cpu: list[float] = []
        self.rss_mb: list[float] = []
        self.client_cpu: list[float] = []
        self.db_total: list[int] = []
        self.db_active: list[int] = []
        self.slow_seen: set[tuple[int, str]] = set()

    @staticmethod
    def _ticks(pid: int) -> float:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")

    async def run(self, stop: asyncio.Event) -> None:
        conn = await psycopg.AsyncConnection.connect(self.dsn, autocommit=True)
        last = time.monotonic()
        api = self._ticks(self.pid) if self.pid else 0.0
        own = self._ticks(os.getpid())
        while not stop.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), 1.0)
            now = time.monotonic()
            step, last = now - last, now
            current = self._ticks(os.getpid())
            self.client_cpu.append(100 * (current - own) / step)
            own = current
            if self.pid:
                current = self._ticks(self.pid)
                self.cpu.append(100 * (current - api) / step)
                api = current
                status = Path(f"/proc/{self.pid}/status").read_text()  # noqa: ASYNC240
                kb = next(x for x in status.splitlines() if x.startswith("VmRSS:")).split()[1]
                self.rss_mb.append(int(kb) / 1024)
            cursor = await conn.execute(
                "SELECT pid, state, query_start::text,"
                " extract(epoch FROM clock_timestamp() - query_start) * 1000"
                " FROM pg_stat_activity"
                " WHERE datname = current_database() AND pid <> pg_backend_pid()"
            )
            rows = await cursor.fetchall()
            self.db_total.append(len(rows))
            self.db_active.append(sum(1 for r in rows if r[1] == "active"))
            for r in rows:
                if r[1] == "active" and r[3] is not None and r[3] > SLOW_QUERY_MS:
                    self.slow_seen.add((r[0], r[2]))
        await conn.close()

    def summary(self) -> dict[str, Any]:
        def agg(values: list[float] | list[int]) -> dict[str, float]:
            if not values:
                return {}
            return {"avg": round(statistics.fmean(values), 1), "max": round(max(values), 1)}

        return {
            "apiCpuPercentOfOneCore": agg(self.cpu),
            "apiRssMb": agg(self.rss_mb),
            "loadGeneratorCpuPercentOfOneCore": agg(self.client_cpu),
            "dbConnections": agg(self.db_total),
            "dbActiveConnections": agg(self.db_active),
            f"queriesSeenRunningOver{SLOW_QUERY_MS}ms": len(self.slow_seen),
        }


# ------------------------------------------------------------------ set-up
def admin_sql(args: argparse.Namespace, database: str, sql: str) -> None:
    if os.environ.get("E2E_ADMIN") == "su":
        command = ["su", "postgres", "-c", f'psql -q -v ON_ERROR_STOP=1 -d {database} -c "{sql}"']
    else:
        command = ["psql", "-q", "-v", "ON_ERROR_STOP=1", f"{args.db_base}/{database}", "-c", sql]
    subprocess.run(command, check=True, capture_output=True)  # noqa: S603


def tool(env: dict[str, str], *args: str) -> str:
    out = subprocess.run(  # noqa: S603
        [sys.executable, "-m", *args],
        cwd=API_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=3600,
        check=False,
    )
    if out.returncode != 0:
        raise SystemExit(f"{args[0]} failed: {out.stderr[-600:]} {out.stdout[-300:]}")
    return out.stdout


def reset_database(args: argparse.Namespace, env: dict[str, str]) -> None:
    admin_sql(args, "postgres", f"DROP DATABASE IF EXISTS {args.database} WITH (FORCE)")
    admin_sql(args, "postgres", f"CREATE DATABASE {args.database} OWNER cupid")
    admin_sql(args, args.database, "CREATE EXTENSION IF NOT EXISTS postgis")
    tool(env, "alembic", "upgrade", "head")


async def insert_couples(password: str) -> tuple[list[tuple[str, str]], list[str]]:
    """COUPLES compatible couples, each isolated in its own municipality with a 1 km limit (so
    nobody else is compatible with them), plus Cupid-only accounts. Returns their emails."""
    import sqlalchemy as sa

    from cupid_api.devtools.matchmaking.common import (
        Person,
        hash_password,
        index_people_parallel,
        insert_people,
        load_settings,
        open_db,
        synthetic_id,
        utcnow,
    )

    settings = load_settings(None)
    couples: list[tuple[str, str]] = []
    people: list[Person] = []
    async with open_db(settings) as (_engine, sm):
        async with sm() as session:
            rows = await session.execute(
                sa.text(
                    "SELECT id FROM localities ORDER BY population DESC, id LIMIT :n OFFSET 300"
                ),
                {"n": COUPLES * 3},
            )
            cities = [r[0] for r in rows.all()][::3]
        year = utcnow().year

        def person(n: int, name: str, city: str, **kw: Any) -> Person:
            return Person(
                account_id=synthetic_id("loadc", 1, n),
                email=f"mm-loadc-{n}@example.com",
                first_name=name,
                birth_date=date(year - 30, 3, 1),
                city=city,
                bio="Cuenta sintética de carga.",
                occupation="Docente",
                **kw,
            )

        for i, city in enumerate(cities):
            pair = []
            for offset, (name, gender, wants) in enumerate(
                (("Ana", "woman", "man"), ("Leo", "man", "woman"))
            ):
                p = person(
                    2 * i + offset,
                    name,
                    city,
                    cupid=False,
                    seeking=True,
                    gender=gender,
                    genders=(wants,),
                    age_min=25,
                    age_max=40,
                    km=1,
                    photos=1,
                    interests=("indie_film", "climbing", "market_cooking"),
                    prompts=(("laugh", "Los juegos de palabras malos."),),
                    sensitive_consent=True,
                    preferences=True,
                )
                people.append(p)
                pair.append(p.email)
            couples.append((pair[0], pair[1]))
        cupids = [
            person(1000 + k, "Carla", cities[0], cupid=True, seeking=False)
            for k in range(COUPLE_CUPIDS)
        ]
        people += cupids
        password_hash = await hash_password(settings, password)
        async with sm() as session:
            await insert_people(
                session,
                people,
                dataset="loadc",
                seed=1,
                password_hash=password_hash,
                photos="rows",
                factory=None,
                now=utcnow(),
                rng_seed="loadc",
            )
            await session.commit()
        await index_people_parallel(
            settings, [p.account_id for p in people if p.seeking], utcnow(), workers=2
        )
    return couples, [p.email for p in cupids]


class User:
    def __init__(self, client: httpx.AsyncClient, stats: Stats, email: str) -> None:
        self.client, self.stats, self.email = client, stats, email
        self.token = ""
        self.cupid = False
        self.matches: list[str] = []

    async def call(self, name: str, method: str, path: str, **kw: Any) -> httpx.Response | None:
        headers = dict(NATIVE)
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        started = time.perf_counter()
        try:
            response = await self.client.request(method, f"/api/v1{path}", headers=headers, **kw)
        except httpx.TimeoutException:
            self.stats.add(name, (time.perf_counter() - started) * 1000, "timeout")
            return None
        except httpx.HTTPError:
            self.stats.add(name, (time.perf_counter() - started) * 1000, "transport")
            return None
        ms = (time.perf_counter() - started) * 1000
        self.stats.add(name, ms, str(response.status_code))
        return response

    async def login(self, password: str) -> None:
        r = await self.call(
            "POST /auth/login",
            "POST",
            "/auth/login",
            json={"email": self.email, "password": password},
        )
        if r is None or r.status_code != 200:
            code = None if r is None else r.status_code
            raise SystemExit(f"login failed for a synthetic account ({code})")
        self.token = r.json()["tokens"]["accessToken"]


def decision(value: str) -> dict[str, str]:
    return {"decision": value, "operationId": str(uuid.uuid4())}


async def make_matches(
    client: httpx.AsyncClient, couples: list[tuple[str, str]], cupids: list[str], password: str
) -> list[str]:
    """Votes, mutual acceptance and first messages over HTTP. Returns the matched emails."""
    throwaway = Stats()
    voters = [User(client, throwaway, e) for e in cupids]
    for voter in voters:
        await voter.login(password)
        for _ in range(COUPLES):
            r = await voter.call("setup", "POST", "/cupid/assignments", json={"want": 3})
            items = r.json()["items"] if r is not None and r.status_code == 200 else []
            if not items:
                break
            for item in items:
                path = f"/cupid/assignments/{item['id']}/evaluation"
                await voter.call("setup", "POST", path, json=decision("fit"))
    matched: list[str] = []
    for email_a, email_b in couples:
        pair = [User(client, throwaway, email_a), User(client, throwaway, email_b)]
        match_id = None
        for person in pair:
            await person.login(password)
        for person in pair:
            r = await person.call("setup", "GET", "/recommendations")
            items = r.json()["items"] if r is not None and r.status_code == 200 else []
            if not items:
                break
            path = f"/recommendations/{items[0]['id']}/decision"
            r = await person.call("setup", "POST", path, json=decision("interested"))
            match_id = r.json().get("matchId") if r is not None else None
        if match_id:
            for person in pair:
                body = {"clientMessageId": str(uuid.uuid4()), "body": "Hola (mensaje sintético)"}
                path = f"/conversations/{match_id}/messages"
                await person.call("setup", "POST", path, json=body)
            matched += [email_a, email_b]
    return matched


# ------------------------------------------------------------------ scenarios
async def act(user: User, kind: str, rng: random.Random) -> None:
    if kind == "profile":
        await user.call("GET /me/profile", "GET", "/me/profile")
        await user.call("GET /account", "GET", "/account")
    elif kind == "cupid":
        r = await user.call(
            "POST /cupid/assignments", "POST", "/cupid/assignments", json={"want": 3}
        )
        if r is not None and r.status_code == 200 and r.json()["items"]:
            item = rng.choice(r.json()["items"])
            await user.call(
                "POST /cupid/assignments/{id}/evaluation",
                "POST",
                f"/cupid/assignments/{item['id']}/evaluation",
                json=decision(rng.choice(("fit", "no_fit"))),
            )
        await user.call("GET /cupid/activity", "GET", "/cupid/activity")
    elif kind == "para_ti":
        await user.call("GET /recommendations", "GET", "/recommendations")
    elif kind == "connections":
        await user.call("GET /matches", "GET", "/matches")
        if user.cupid:
            await user.call("GET /cupid/impact", "GET", "/cupid/impact")
    elif kind == "chat":
        r = await user.call("GET /conversations", "GET", "/conversations")
        await user.call("GET /conversations/summary", "GET", "/conversations/summary")
        if r is None or r.status_code != 200 or not r.json()["items"]:
            return
        conversation = r.json()["items"][0]["id"]
        base = f"/conversations/{conversation}"
        await user.call("GET /conversations/{id}", "GET", base)
        r = await user.call("GET /conversations/{id}/messages", "GET", f"{base}/messages")
        body = {"clientMessageId": str(uuid.uuid4()), "body": "Mensaje sintético de carga"}
        await user.call("POST /conversations/{id}/messages", "POST", f"{base}/messages", json=body)
        if r is not None and r.status_code == 200 and r.json()["items"]:
            seq = r.json()["items"][-1]["seq"]
            await user.call(
                "POST /conversations/{id}/read", "POST", f"{base}/read", json={"upToSeq": seq}
            )
    else:
        await user.call("GET /me/notifications", "GET", "/me/notifications")
        await user.call(
            "GET /me/notifications/unread-count", "GET", "/me/notifications/unread-count"
        )


async def virtual_user(
    user: User, deadline: float, think: float, seed: int, roles: tuple[bool, bool]
) -> None:
    rng = random.Random(seed)  # noqa: S311 - load mix, not security
    cupid, chats = roles
    weights = {
        k: v
        for k, v in WEIGHTS.items()
        if not (k == "cupid" and not cupid) and not (k == "chat" and not chats)
    }
    await asyncio.sleep(rng.random() * think)
    while time.monotonic() < deadline:
        kind = rng.choices(list(weights), weights=list(weights.values()))[0]
        await act(user, kind, rng)
        await asyncio.sleep(think * rng.uniform(0.5, 1.5))


async def socket_delivery(
    ws_url: str, a: User, b: User, deadline: float, think: float, stats: Stats
) -> None:
    """One matched couple over two real chat sockets: send from A, time until B receives it."""

    async def open_socket(user: User) -> ClientConnection:
        ws = await connect(ws_url, open_timeout=TIMEOUT)
        await ws.send(json.dumps({"type": "auth", "token": user.token}))
        ready = json.loads(await asyncio.wait_for(ws.recv(), TIMEOUT))
        if ready.get("type") != "ready":
            raise OSError("socket not ready")
        return ws

    async def wait_for(ws: ClientConnection, wanted: str, body: str) -> None:
        while True:
            frame = json.loads(await ws.recv())
            if frame.get("type") == wanted and frame.get("message", {}).get("body") == body:
                return

    started = time.perf_counter()
    try:
        conversations = await a.call("setup", "GET", "/conversations")
        if conversations is None or not conversations.json()["items"]:
            return
        conversation = conversations.json()["items"][0]["id"]
        sock_a, sock_b = await open_socket(a), await open_socket(b)
        async with sock_a, sock_b:
            while time.monotonic() < deadline:
                body = f"ws {uuid.uuid4().hex}"
                started = time.perf_counter()
                await sock_a.send(
                    json.dumps(
                        {
                            "type": "message.send",
                            "conversationId": conversation,
                            "clientMessageId": str(uuid.uuid4()),
                            "body": body,
                        }
                    )
                )
                await asyncio.wait_for(wait_for(sock_b, "message.created", body), TIMEOUT)
                stats.add("WS message delivery", (time.perf_counter() - started) * 1000, "ok")
                await asyncio.sleep(think * 3)
    except TimeoutError:
        stats.add("WS message delivery", (time.perf_counter() - started) * 1000, "timeout")
    except Exception:  # any socket failure is a counted transport error, not a crash
        stats.add("WS message delivery", (time.perf_counter() - started) * 1000, "transport")


# ------------------------------------------------------------------ run
def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


async def start_api(env: dict[str, str], port: int, log: Path) -> subprocess.Popen[bytes]:
    with log.open("wb") as out:
        proc = subprocess.Popen(  # noqa: S603, ASYNC220
            [sys.executable, "-m", "uvicorn", "cupid_api.main:app", "--host", "127.0.0.1",
             "--port", str(port), "--workers", "1", "--ws-max-size", "65536", "--no-access-log"],
            cwd=API_DIR, env=env, stdout=out, stderr=subprocess.STDOUT,
        )  # fmt: skip
    async with httpx.AsyncClient() as client:
        for _ in range(120):
            try:
                if (await client.get(f"http://127.0.0.1:{port}/api/v1/health")).status_code == 200:
                    return proc
            except httpx.HTTPError:
                await asyncio.sleep(0.5)
    proc.kill()
    raise SystemExit(f"API did not start:\n{log.read_text()[-2000:]}")  # noqa: ASYNC240


def count_log_errors(log: Path) -> int:
    with log.open(errors="replace") as fh:
        return sum(1 for line in fh if '"level": "ERROR"' in line)


async def run(args: argparse.Namespace) -> dict[str, Any]:
    password = secrets.token_urlsafe(18)
    workdir = Path(tempfile.mkdtemp(prefix="cupii-load-"))
    env = {
        **os.environ,
        "APP_ENV": "development",
        "AUTH_TOKEN_SECRET": secrets.token_urlsafe(48),
        "DATABASE_URL": f"postgresql+psycopg://{args.db_base.split('://', 1)[1]}/{args.database}",
        "EMAIL_BACKEND": "console",
        "RATE_LIMIT_ENABLED": "false",
        "AUTH_COOKIE_SECURE": "false",
        "ACCESS_TOKEN_TTL_SECONDS": "3600",
        "MEDIA_ROOT": str(workdir / "media"),
        # Synthetic photos are rows without files: the maintenance loop would mark them as lost.
        "PHOTO_MAINTENANCE_INTERVAL_SECONDS": "0",
        "SYNTHETIC_PASSWORD": password,
    }
    os.environ.update(env)
    print(f"reset {args.database}; population {args.population}")
    reset_database(args, env)
    couples, cupids = await insert_couples(password)
    tool(env, "cupid_api.modules.matchmaking.cli", "generate")

    port = free_port()
    log = workdir / "api.log"
    proc = await start_api(env, port, log)
    print(f"API log: {log}")
    base = f"http://127.0.0.1:{port}"
    limits = httpx.Limits(
        max_connections=args.users + 10, max_keepalive_connections=args.users + 10
    )
    try:
        async with httpx.AsyncClient(base_url=base, timeout=TIMEOUT, limits=limits) as client:
            matched = await make_matches(client, couples, cupids, password)
            print(f"matches: {len(matched) // 2} couples")
            seeding = time.monotonic()
            tool(
                env,
                "cupid_api.devtools.matchmaking.seed",
                "--users", str(args.population), "--dataset", "load", "--seed", "1",
                "--both", "0.6", "--cupid-only", "0.1", "--no-photo-files", "--yes",
            )  # fmt: skip
            tool(env, "cupid_api.modules.matchmaking.cli", "generate")
            seed_seconds = time.monotonic() - seeding

            # Virtual users: the matched people first (they can chat), then the population.
            emails = matched[: args.users]
            emails += [f"mm-load-{n}@example.com" for n in range(args.users - len(emails))]
            login_stats, stats = Stats(), Stats()
            users = [User(client, login_stats, e) for e in emails]
            gate = asyncio.Semaphore(args.login_concurrency)

            async def sign_in(user: User) -> None:
                async with gate:
                    await user.login(password)

            started = time.monotonic()
            await asyncio.gather(*(sign_in(u) for u in users))
            login_elapsed = time.monotonic() - started
            roles: list[tuple[bool, bool]] = []
            for user in users:
                r = await user.call("setup", "GET", "/me/profile")
                user.cupid = bool(r is not None and r.json().get("roles", {}).get("cupid"))
                roles.append((user.cupid, user.email in matched))
                user.stats = stats

            sockets = min(args.sockets, len([e for e in matched if e in emails]) // 2)
            sampler = Sampler(proc.pid, env["DATABASE_URL"].replace("+psycopg", ""))
            stop = asyncio.Event()
            sampling = asyncio.create_task(sampler.run(stop))
            print(f"load: {len(users)} virtual users, {sockets} socket pairs, {args.duration}s")
            started = time.monotonic()
            deadline = started + args.duration
            tasks = [
                virtual_user(u, deadline, args.think, i, roles[i]) for i, u in enumerate(users)
            ]
            by_email = {u.email: u for u in users}
            ws_url = f"ws://127.0.0.1:{port}/api/v1/chat/socket"
            for i in range(sockets):
                a, b = by_email[matched[2 * i]], by_email[matched[2 * i + 1]]
                tasks.append(socket_delivery(ws_url, a, b, deadline, args.think, stats))
            await asyncio.gather(*tasks)
            elapsed = time.monotonic() - started
            stop.set()
            await sampling
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()

    endpoints = stats.summary(elapsed)
    all_values = sorted(
        v for k, x in stats.latency.items() if k in endpoints and not k.startswith("WS") for v in x
    )
    http_rows = [v for k, v in endpoints.items() if not k.startswith("WS")]
    return {
        "parameters": {
            "virtualUsers": len(users),
            "durationSeconds": args.duration,
            "thinkSeconds": args.think,
            "populationSeeded": args.population,
            "matchedCouples": len(matched) // 2,
            "socketPairs": sockets,
            "loginConcurrency": args.login_concurrency,
        },
        "environment": {
            "cpus": os.cpu_count(),
            "ramGb": round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1),
            "python": platform.python_version(),
            "uvicornWorkers": 1,
            "note": "API, PostgreSQL and load generator share this machine",
        },
        "seedSeconds": round(seed_seconds, 1),
        "login": login_stats.summary(login_elapsed)["POST /auth/login"],
        "total": {
            "requests": len(all_values),
            "rps": round(len(all_values) / elapsed, 1),
            "p50Ms": round(pct(all_values, 50), 1),
            "p95Ms": round(pct(all_values, 95), 1),
            "p99Ms": round(pct(all_values, 99), 1),
            "errors": sum(r["errors"] for r in endpoints.values()),
            "rateLimited": sum(r["rateLimited"] for r in http_rows),
            "timeouts": sum(r["timeouts"] for r in endpoints.values()),
            "apiLogErrorLines": count_log_errors(log),
        },
        "endpoints": endpoints,
        "resources": sampler.summary(),
    }


def markdown(result: dict[str, Any]) -> str:
    p, t, login = result["parameters"], result["total"], result["login"]
    lines = [
        f"## {p['virtualUsers']} virtual users, {p['durationSeconds']} s",
        "",
        f"Parameters: `{json.dumps(p)}`",
        f"Environment: `{json.dumps(result['environment'])}`",
        "",
        f"HTTP: {t['requests']} requests, {t['rps']} req/s, p50 {t['p50Ms']} ms, "
        f"p95 {t['p95Ms']} ms, p99 {t['p99Ms']} ms; errors {t['errors']}, "
        f"429 {t['rateLimited']}, timeouts {t['timeouts']}, API log ERROR lines "
        f"{t['apiLogErrorLines']}.",
        f"Sign-in (Argon2, {p['loginConcurrency']} at a time): n={login['n']}, "
        f"{login['rps']}/s, p50 {login['p50Ms']} ms, p95 {login['p95Ms']} ms.",
        f"Resources: `{json.dumps(result['resources'])}`",
        "",
        "| Operation | n | req/s | p50 ms | p95 ms | p99 ms | errors | 429 | timeouts |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, row in result["endpoints"].items():
        lines.append(
            f"| {name} | {row['n']} | {row['rps']} | {row['p50Ms']} | {row['p95Ms']} "
            f"| {row['p99Ms']} | {row['errors']} | {row['rateLimited']} | {row['timeouts']} |"
        )
    failures = {
        name: row["statuses"]
        for name, row in result["endpoints"].items()
        if row["errors"] or row["rateLimited"]
    }
    if failures:
        lines += ["", f"Statuses of operations with errors/429: `{json.dumps(failures)}`"]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0] if __doc__ else None)
    ap.add_argument("--users", type=int, default=100, help="concurrent virtual users")
    ap.add_argument("--duration", type=int, default=60, help="seconds of load")
    ap.add_argument("--think", type=float, default=1.0, help="mean pause between actions (s)")
    ap.add_argument("--population", type=int, default=0, help="seeded accounts (0 = users + 500)")
    ap.add_argument("--sockets", type=int, default=10, help="couples chatting over WebSocket")
    ap.add_argument("--login-concurrency", type=int, default=8)
    ap.add_argument("--database", default="cupid_load")
    ap.add_argument(
        "--db-base",
        default=os.environ.get(
            "E2E_DB_BASE", "postgresql://cupid:cupid_dev_password@127.0.0.1:5432"
        ),
    )
    ap.add_argument("--out", type=Path, default=REPO / "infra" / "load" / "out")
    args = ap.parse_args()
    if not args.database.startswith("cupid_load") or urlsplit(args.db_base).hostname not in (
        "127.0.0.1",
        "localhost",
    ):
        print("refusing: only a local cupid_load* database (it is dropped)", file=sys.stderr)
        return 2
    args.population = args.population or args.users + 500
    result = asyncio.run(run(args))
    args.out.mkdir(parents=True, exist_ok=True)
    stem = args.out / f"load-{args.users}u"
    stem.with_suffix(".json").write_text(json.dumps(result, indent=1))
    stem.with_suffix(".md").write_text(markdown(result))
    print(markdown(result))
    print(f"written: {stem}.json / .md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
