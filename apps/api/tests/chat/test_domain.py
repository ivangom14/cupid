"""Pure rules of the chat: text normalisation, preview, read cursor, versioned policy."""

import pytest

from cupid_api.modules.chat.application.errors import ChatError
from cupid_api.modules.chat.application.messages import clean_body
from cupid_api.modules.chat.domain.policy import CHAT_POLICY_VERSION, POLICY
from cupid_api.modules.chat.domain.reading import advance_read
from cupid_api.modules.chat.domain.text import (
    MESSAGE_MAX_CHARS,
    has_visible_text,
    normalize_body,
    preview,
)


def test_line_breaks_nfc_and_ends_are_normalised_nothing_more() -> None:
    assert normalize_body("  hola\r\nque\rtal\n\n\nbien  ") == "hola\nque\ntal\n\n\nbien"
    assert normalize_body("e\u0301") == "\u00e9"  # NFC
    assert normalize_body("a  b\t c") == "a  b\t c"  # interior whitespace is never collapsed
    assert normalize_body("<b>**hola**</b> https://example.com") == (
        "<b>**hola**</b> https://example.com"  # no HTML/Markdown/link handling at all
    )


def test_controls_and_bidi_characters_are_removed_but_newline_and_tab_stay() -> None:
    assert normalize_body("a\x00b\x07c\x7fd\x85e\x9ff") == "abcdef"
    assert normalize_body("a\u202eb\u2066c\u2069d\u202ae") == "abcde"
    assert normalize_body("a\tb\nc") == "a\tb\nc"


@pytest.mark.parametrize(
    "raw", ["", " ", "   \n\t  ", "\u200b", "\u200b\u200c\u200d\ufeff\u2060", " \u200b \n"]
)
def test_text_without_visible_characters_is_empty(raw: str) -> None:
    with pytest.raises(ChatError) as caught:
        clean_body(raw)
    assert caught.value.status == 422 and caught.value.code.value == "message_empty"
    assert not has_visible_text(normalize_body(raw))


def test_length_limit_counts_normalised_characters() -> None:
    assert clean_body("a" * MESSAGE_MAX_CHARS) == "a" * MESSAGE_MAX_CHARS
    assert clean_body("  " + "a" * MESSAGE_MAX_CHARS + "  ")  # the ends do not count
    with pytest.raises(ChatError) as caught:
        clean_body("a" * (MESSAGE_MAX_CHARS + 1))
    assert caught.value.code.value == "message_too_long"
    assert "aaaa" not in str(caught.value)  # the error never echoes the text


def test_preview_is_the_first_non_empty_line_at_most_120_characters() -> None:
    assert preview("\n\n  primera \nsegunda") == "primera"
    long = preview("x" * 300)
    assert len(long) == 120 and long.endswith("…")
    assert preview("x" * 120) == "x" * 120


def test_read_cursor_is_monotonic_and_bounded_by_the_last_message() -> None:
    assert advance_read(old=3, up_to=5, last_seq=10) == 5
    assert advance_read(old=5, up_to=2, last_seq=10) == 5  # never back
    assert advance_read(old=5, up_to=99, last_seq=10) == 10  # never beyond the last message
    assert advance_read(old=0, up_to=0, last_seq=0) == 0


def test_policy_is_versioned_with_the_contract_limits() -> None:
    assert POLICY.version == CHAT_POLICY_VERSION == "chat-1"
    assert (POLICY.send_per_10s, POLICY.send_per_minute, POLICY.read_per_minute) == (8, 30, 120)
    assert (POLICY.messages_page_default, POLICY.messages_page_max) == (30, 100)
    assert (POLICY.conversations_page_default, POLICY.conversations_page_max) == (20, 50)
    assert (POLICY.sockets_per_account, POLICY.connections_per_account_per_minute) == (5, 20)
    assert (POLICY.auth_timeout_seconds, POLICY.idle_timeout_seconds) == (10, 75)
    assert (POLICY.heartbeat_seconds, POLICY.revalidate_every_seconds) == (25, 15)
    assert (POLICY.max_frame_bytes, POLICY.max_invalid_frames) == (16384, 5)
