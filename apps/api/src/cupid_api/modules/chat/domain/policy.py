"""Versioned chat policy (contract 09 §3, ADR 0024): changing a parameter needs a new version."""

from dataclasses import dataclass

CHAT_POLICY_VERSION = "chat-1"


@dataclass(frozen=True, slots=True)
class ChatPolicy:
    version: str = CHAT_POLICY_VERSION
    # Sending, per account (shared by HTTP and WebSocket).
    send_per_10s: int = 8
    send_per_minute: int = 30
    # Everything that only reads or marks as read (per account and minute).
    read_per_minute: int = 120
    # Pages.
    messages_page_default: int = 30
    messages_page_max: int = 100
    conversations_page_default: int = 20
    conversations_page_max: int = 50
    summary_max_conversations: int = 200
    # WebSocket (subagent B).
    sockets_per_account: int = 5
    connections_per_account_per_minute: int = 20
    connections_per_ip_per_minute: int = 60
    auth_timeout_seconds: int = 10
    idle_timeout_seconds: int = 75
    heartbeat_seconds: int = 25
    revalidate_every_seconds: int = 15
    max_frame_bytes: int = 16384
    max_invalid_frames: int = 5


POLICY = ChatPolicy()
