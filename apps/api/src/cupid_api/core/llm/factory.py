"""Build the generator from the settings (disabled unless explicitly configured)."""

from cupid_api.core.config import Settings
from cupid_api.core.llm.fake import FakeGenerator
from cupid_api.core.llm.port import DisabledGenerator, TextGenerator


def build_text_generator(settings: Settings) -> TextGenerator:
    if not settings.llm_enabled or settings.llm_provider == "disabled":
        return DisabledGenerator()
    if settings.llm_provider == "fake":
        return FakeGenerator()
    from cupid_api.core.llm.anthropic_adapter import AnthropicGenerator

    return AnthropicGenerator.from_settings(settings)
