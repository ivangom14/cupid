"""Text generation behind a small port (S1, frases de Cupido): `TextGenerator` + adapters.

The only adapter talking to an external service is `anthropic_adapter` (imported lazily by the
factory, so the SDK is loaded only when the integration is enabled). Nothing here ever logs a
prompt, a response or a key.
"""

from cupid_api.core.llm.factory import build_text_generator
from cupid_api.core.llm.fake import FakeGenerator, GenerationRequest
from cupid_api.core.llm.port import DisabledGenerator, LlmError, LlmErrorCode, TextGenerator

__all__ = [
    "DisabledGenerator",
    "FakeGenerator",
    "GenerationRequest",
    "LlmError",
    "LlmErrorCode",
    "TextGenerator",
    "build_text_generator",
]
