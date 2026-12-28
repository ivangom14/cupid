"""LLM settings: disabled by default; enabling requires a complete configuration."""

from typing import Any

import pytest
from pydantic import ValidationError

from cupid_api.core.config import Settings
from cupid_api.core.llm import DisabledGenerator, FakeGenerator, build_text_generator
from cupid_api.core.llm.anthropic_adapter import AnthropicGenerator

COMPLETE: dict[str, Any] = {
    "llm_enabled": True,
    "llm_provider": "anthropic",
    "llm_api_key": "sk-test-not-a-real-key",
    "llm_model": "claude-haiku-5-5",
}


@pytest.fixture(autouse=True)
def _no_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(__import__("os").environ):
        if name.startswith("LLM_"):
            monkeypatch.delenv(name)


def make(**values: Any) -> Settings:
    return Settings(_env_file=None, app_env=values.pop("app_env", "test"), **values)


def test_disabled_by_default() -> None:
    settings = make()
    assert settings.llm_enabled is False and settings.llm_provider == "disabled"
    assert settings.llm_api_key is None and settings.llm_temperature is None
    assert settings.llm_effort == "low" and settings.llm_daily_generation_cap == 2000
    assert settings.quip_endpoint_rate_per_minute == 30
    assert isinstance(build_text_generator(settings), DisabledGenerator)


def test_empty_values_mean_unset() -> None:
    settings = make(llm_model="", llm_api_key="", llm_temperature="")
    assert (settings.llm_model, settings.llm_api_key, settings.llm_temperature) == (None,) * 3


@pytest.mark.parametrize(
    "changes",
    [
        {"llm_provider": "disabled"},
        {"llm_api_key": None},
        {"llm_api_key": "  "},
        {"llm_model": None},
    ],
)
def test_enabling_requires_provider_key_and_model(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make(**{**COMPLETE, **changes})


def test_complete_configuration_builds_the_adapter_and_hides_the_key() -> None:
    settings = make(**COMPLETE)
    generator = build_text_generator(settings)
    assert isinstance(generator, AnthropicGenerator) and generator.model == "claude-haiku-5-5"
    assert "sk-test" not in repr(settings)


def test_key_without_enabling_stays_disabled() -> None:
    settings = make(llm_api_key="sk-test-not-a-real-key", llm_provider="anthropic")
    assert isinstance(build_text_generator(settings), DisabledGenerator)


def test_fake_is_only_for_tests() -> None:
    settings = make(llm_enabled=True, llm_provider="fake")
    assert isinstance(build_text_generator(settings), FakeGenerator)
    with pytest.raises(ValidationError, match="only allowed in tests"):
        make(
            app_env="development",
            llm_provider="fake",
            auth_token_secret="x" * 40,
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"llm_timeout_seconds": 0},
        {"llm_timeout_seconds": 60},
        {"llm_max_output_tokens": 1},
        {"llm_effort": "max"},
        {"llm_temperature": 2},
        {"quip_endpoint_rate_per_minute": 0},
    ],
)
def test_bounds(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make(**changes)
