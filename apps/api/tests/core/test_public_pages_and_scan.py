"""Phase 15: public static pages (headers, disabled, missing folder) and the scanner port."""

from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from cupid_api.core.config import Settings
from cupid_api.core.content_scan import (
    DisabledScanner,
    FakeScanner,
    build_content_scanner,
)
from tests.conftest import ClientFactory

PAGES = ("/legal/privacidad/", "/cuenta/eliminar/", "/assets/public.css")


@pytest.fixture
def pages(tmp_path: Path) -> Path:
    for name in ("legal/privacidad/index.html", "cuenta/eliminar/index.html", "assets/public.css"):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("<!DOCTYPE html><p>prueba</p>")
    (tmp_path / "secret.txt").write_text("no")
    return tmp_path


def settings(**overrides: object) -> Settings:
    return Settings(app_env="test", database_url=Settings().test_database_url, **overrides)  # type: ignore[arg-type]


async def test_pages_are_served_with_strict_headers(
    make_client: ClientFactory, pages: Path
) -> None:
    client = make_client(settings(public_pages_dir=pages))
    for path in PAGES:
        r = await client.get(path)
        assert r.status_code == 200, path
        csp = r.headers["content-security-policy"]
        for part in (
            "default-src 'self'",
            "script-src 'self'",
            "style-src 'self'",
            "img-src 'self' data:",
            "frame-ancestors 'none'",
            "base-uri 'none'",
            "form-action 'self'",
        ):
            assert part in csp
        assert "unsafe" not in csp
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["referrer-policy"] == "no-referrer"
    assert (await client.get("/legal/no-existe/")).status_code == 404
    assert (await client.get("/legal/%2e%2e/secret.txt")).status_code == 404


async def test_disabled_or_missing_pages_are_404(
    make_client: ClientFactory, pages: Path, tmp_path: Path
) -> None:
    off = make_client(settings(public_pages_dir=pages, public_pages_enabled=False))
    missing = make_client(settings(public_pages_dir=tmp_path / "nothing"))
    for client in (off, missing):
        for path in PAGES:
            assert (await client.get(path)).status_code == 404


async def test_pages_are_served_in_production(pages: Path) -> None:
    from cupid_api.main import create_app
    from cupid_api.modules.photos.application.queries import (
        configure_publication_policy,
        publication_policy,
    )

    # A production app sets the process-wide publication policy to `pre_review`: restore it, or
    # every later test that publishes photos without review (devtools seeds) would see none.
    previous = publication_policy()
    try:
        app = create_app(
            Settings(
                app_env="production",
                public_pages_dir=pages,
                auth_token_secret=SecretStr("p" * 64),
                database_url=SecretStr(
                    "postgresql+psycopg://app:s3cr3t-value@db.invalid:5432/cupii"
                ),
                email_backend="smtp",
                email_from="cupii <no-reply@cupii.invalid>",
                photo_publication_policy="pre_review",
            )
        )
        assert any(getattr(r, "path", "") == "/legal" for r in app.routes)
        await app.state.engine.dispose()
    finally:
        configure_publication_policy(previous)


@pytest.mark.parametrize("env", ["staging", "production"])
def test_deployed_app_refuses_to_start_without_the_pages(tmp_path: Path, env: str) -> None:
    from fastapi import FastAPI

    from cupid_api.core.public_pages import mount_public_pages

    cfg = settings(public_pages_dir=tmp_path / "missing").model_copy(update={"app_env": env})
    with pytest.raises(RuntimeError, match="PUBLIC_PAGES_DIR"):
        mount_public_pages(FastAPI(), cfg)
    off = cfg.model_copy(update={"public_pages_enabled": False})
    assert mount_public_pages(FastAPI(), off) == []


async def test_scanner_port() -> None:
    assert isinstance(build_content_scanner(settings()), DisabledScanner)
    fake = build_content_scanner(settings(content_scan_provider="fake"))
    assert isinstance(fake, FakeScanner)
    assert (await fake.scan_image(b"x CUPII-TEST-FLAG", content_type="image/webp")).flagged
    assert not (await fake.scan_image(b"x", content_type="image/webp")).flagged
    assert (await fake.scan_text("hola cupii-test-flag")).flagged
    assert not (await DisabledScanner().scan_text("cupii-test-flag")).flagged
    with pytest.raises(ValidationError):
        Settings(app_env="development", content_scan_provider="fake")
