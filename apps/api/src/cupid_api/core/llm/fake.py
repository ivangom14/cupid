"""Scripted generator for tests (never wired outside APP_ENV=test): records every request."""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass

from cupid_api.core.llm.port import LlmError, LlmErrorCode

DEFAULT_FAKE_TEXT = (
    "Aquí hay plan de sobra: alguien propone ruta y alguien negocia la parada para merendar."
)


@dataclass(frozen=True)
class GenerationRequest:
    system: str
    prompt: str


class FakeGenerator:
    """`script` items are returned (str) or raised (LlmError / code) in order; once exhausted,
    `default` is returned. `delay` (seconds) simulates a slow provider."""

    def __init__(
        self,
        script: Iterable[str | LlmError | LlmErrorCode | Exception] = (),
        *,
        default: str = DEFAULT_FAKE_TEXT,
        delay: float = 0.0,
    ) -> None:
        self.script = list(script)
        self.default = default
        self.delay = delay
        self.requests: list[GenerationRequest] = []

    @property
    def calls(self) -> int:
        return len(self.requests)

    async def generate(self, system: str, prompt: str) -> str:
        self.requests.append(GenerationRequest(system, prompt))
        item = self.script.pop(0) if self.script else self.default
        if self.delay:
            await asyncio.sleep(self.delay)
        if isinstance(item, LlmErrorCode):
            raise LlmError(item)
        if isinstance(item, Exception):
            raise item
        return item
