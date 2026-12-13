"""Evaluation cycles (ADR 0018): hashed presentation fingerprints and the material-change rule.

Implemented by subagent B (contract §2). Pure: no database.
"""

import hashlib
import re
import unicodedata
from collections.abc import Iterable
from datetime import datetime, timedelta

from cupid_api.modules.evaluations.domain.model import (
    CycleInfo,
    CycleStatus,
    Fingerprint,
    NewCycleVerdict,
    PresentationFacts,
)
from cupid_api.modules.evaluations.domain.policy import CyclePolicy

_WORD = re.compile(r"[^\W_]{2,}")


def _normalise(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _word_hashes(texts: Iterable[str]) -> frozenset[str]:
    return frozenset(
        hashlib.sha256(word.encode()).hexdigest()[:8]
        for text in texts
        for word in _WORD.findall(_normalise(text))
    )


def fingerprint(raw: PresentationFacts) -> Fingerprint:
    """Normalise and hash (sha256, 8 hex chars) bio and prompt words; keep ids. No text kept."""
    return Fingerprint(
        photo_ids=tuple(raw.photo_ids),
        bio=_word_hashes([raw.bio]),
        tags=frozenset(raw.tags),
        prompts=_word_hashes(raw.prompts),
        locality_id=raw.locality_id,
    )


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def material_change(
    baseline: Fingerprint, current: Fingerprint, policy: CyclePolicy
) -> tuple[str, ...]:
    """Reasons of a MATERIAL change ('photos', 'bio', 'tags', 'prompts', 'locality'); () = minor."""
    reasons: list[str] = []
    old_main = baseline.photo_ids[0] if baseline.photo_ids else None
    new_main = current.photo_ids[0] if current.photo_ids else None
    if old_main != new_main or (
        _jaccard(frozenset(baseline.photo_ids), frozenset(current.photo_ids))
        < policy.photo_jaccard_min
    ):
        reasons.append("photos")
    if _jaccard(baseline.bio, current.bio) < policy.bio_jaccard_min:
        reasons.append("bio")
    if _jaccard(baseline.tags, current.tags) < policy.tags_jaccard_min:
        reasons.append("tags")
    if _jaccard(baseline.prompts, current.prompts) < policy.prompts_jaccard_min:
        reasons.append("prompts")
    if baseline.locality_id != current.locality_id:
        reasons.append("locality")
    return tuple(reasons)


def new_cycle_due(cycle: CycleInfo, now: datetime, policy: CyclePolicy) -> NewCycleVerdict:
    """Whether the open cycle must close and a new one open (material change past the minimum
    interval, or the cycle is too old), honouring `max_cycles` and requiring >= 1 vote.

    Age expiry takes precedence over a material change when both apply."""
    if cycle.status is not CycleStatus.OPEN or cycle.votes < 1 or cycle.cycle >= policy.max_cycles:
        return NewCycleVerdict(False)
    age = now - cycle.opened_at
    if age >= timedelta(days=policy.max_cycle_age_days):
        return NewCycleVerdict(True, "expired", CycleStatus.EXPIRED)
    if cycle.material_change_at is not None and age >= timedelta(
        days=policy.min_cycle_interval_days
    ):
        return NewCycleVerdict(True, "material_change", CycleStatus.SUPERSEDED)
    return NewCycleVerdict(False)
