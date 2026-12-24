"""Fase 10 — historial de FIXTURE para la prueba emulada del ranking (solo BD de E2E).

Escribe hechos de origen (oportunidad, participaciones, voto `fit` válido referenciado por
`attr-1`, match y, si procede, un mensaje de cada lado) para los Cupidos sintéticos del escenario
de la Fase 7, con personas recomendadas mínimas (cuentas sin perfil marcadas como sintéticas).
Es el mismo patrón que `tests/reputation/db/helpers.py`: construir trayectorias largas con flujos
reales (votos, respaldo, decisiones) llevaría semanas de reloj.

Se niega con cualquier BD que no sea local y se llame `cupid_e2e*`. No crea matches por la API ni
por los servicios: es un fixture de prueba, nunca datos de desarrollo ni de producción.

Uso: DATABASE_URL=postgresql+psycopg://…/cupid_e2e10 uv run python ../../infra/e2e/phase10_seed.py
"""

import os
import sys
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

import psycopg

# Cupido (correo del escenario) → (aciertos, aciertos con conversación recíproca, fallos, meses)
HISTORIES = {
    "mm-escenario-100@example.com": (9, 6, 6, 4),  # Cupido1: quien navega la app
    "mm-escenario-101@example.com": (12, 8, 10, 6),
    "mm-escenario-102@example.com": (8, 4, 8, 4),
    "mm-escenario-103@example.com": (6, 3, 8, 3),
    "mm-escenario-104@example.com": (6, 3, 8, 3),
    "mm-escenario-105@example.com": (5, 2, 10, 2),
}


def main() -> int:
    url = os.environ.get("DATABASE_URL", "")
    parsed = urlparse(url.replace("postgresql+psycopg", "postgresql"))
    db = parsed.path.lstrip("/")
    if parsed.hostname not in ("localhost", "127.0.0.1") or not db.startswith("cupid_e2e"):
        print("Me niego: solo una BD local cupid_e2e*.", file=sys.stderr)
        return 2
    now = datetime.now(UTC)
    with psycopg.connect(url.replace("postgresql+psycopg", "postgresql")) as conn:
        for email, (hits, reciprocal, misses, months) in HISTORIES.items():
            row = conn.execute("SELECT id FROM accounts WHERE email = %s", (email,)).fetchone()
            if row is None:
                print(f"Falta {email}: ejecuta antes connections-scenario.", file=sys.stderr)
                return 1
            cupid = row[0]
            for i in range(hits + misses):
                hit = i < hits
                at = now - timedelta(days=30 * (i % months) + 2)
                _recommendation(conn, cupid, hit, hit and i < reciprocal, at)
            print(f"{email}: {hits} aciertos ({reciprocal} con conversación), {misses} fallos")
        conn.commit()
    return 0


def _person(conn: psycopg.Connection) -> uuid.UUID:
    pid = uuid.uuid4()
    conn.execute(
        "INSERT INTO accounts (id, email, status, age_status, birth_date, email_verified_at,"
        " age_declared_at) VALUES (%s, %s, 'active', 'declared', '1990-01-01', now(), now())",
        (pid, f"e2e10-{pid.hex[:12]}@example.com"),
    )
    return pid


def _recommendation(
    conn: psycopg.Connection, cupid: uuid.UUID, hit: bool, reciprocal: bool, at: datetime
) -> None:
    low, high = sorted([_person(conn), _person(conn)])
    opp, match = uuid.uuid4(), uuid.uuid4()
    conn.execute(
        "INSERT INTO connection_opportunities (id, account_low, account_high, cycle, status,"
        " close_reason, rules_version, attribution_version, support_policy_version,"
        " support_valid_count, support_fits, supported_at, created_at, available_at, expires_at,"
        " closed_at, matched_at) VALUES (%s, %s, %s, 1, %s, %s, 'rec-1', 'attr-1', 'e2e', 5, 5,"
        " %s, %s, %s, %s, %s, %s)",
        (
            opp, low, high, "matched" if hit else "closed", None if hit else "declined",
            at, at, at, at + timedelta(days=14), None if hit else at, at if hit else None,
        ),
    )  # fmt: skip
    for a, b in ((low, high), (high, low)):
        declined = not hit and a == low
        conn.execute(
            "INSERT INTO connection_participants (id, opportunity_id, account_id,"
            " other_account_id, state, decided_at) VALUES (gen_random_uuid(), %s, %s, %s, %s, %s)",
            (opp, a, b, "declined" if declined else ("interested" if hit else "pending"),
             at if (declined or hit) else None),
        )  # fmt: skip
    vote = uuid.uuid4()
    conn.execute(
        "INSERT INTO evaluations (id, operation_id, cupid_account_id, cycle, decision,"
        " policy_version, cycle_policy_version, engine_version, created_at) VALUES"
        " (%s, gen_random_uuid(), %s, 1, 'fit', 'e2e', 'e2e', 'e2e', %s)",
        (vote, cupid, at),
    )
    conn.execute(
        "INSERT INTO connection_evidence (opportunity_id, evaluation_id, cupid_account_id,"
        " decision) VALUES (%s, %s, %s, 'fit')",
        (opp, vote, cupid),
    )
    if not hit:
        return
    conn.execute(
        "INSERT INTO matches (id, account_low, account_high, opportunity_id, status,"
        " rules_version, created_at) VALUES (%s, %s, %s, %s, 'active', 'e2e', %s)",
        (match, low, high, opp, at),
    )
    if reciprocal:
        conn.execute(
            "INSERT INTO chat_conversations (match_id, account_low, account_high, last_seq,"
            " last_message_at, last_activity_at) VALUES (%s, %s, %s, 2, %s, %s)",
            (match, low, high, at, at),
        )
        for seq, side in ((1, "low"), (2, "high")):
            conn.execute(
                "INSERT INTO chat_messages (id, conversation_id, seq, sender_side, body,"
                " client_message_id) VALUES (gen_random_uuid(), %s, %s, %s, 'hola',"
                " gen_random_uuid())",
                (match, seq, side),
            )


if __name__ == "__main__":
    raise SystemExit(main())
