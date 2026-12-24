"""Static checks for the production container/Compose deployment files."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(name: str) -> str:
    return (ROOT / name).read_text()


def test_dockerfile_runs_non_root_with_healthcheck():
    dockerfile = read("Dockerfile")
    assert "USER appuser" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "http://127.0.0.1:8000/api/health" in dockerfile
    assert 'CMD ["python", "-m", "uvicorn", "app.main:app"' in dockerfile
    assert "--proxy-headers" in dockerfile


def test_dockerignore_excludes_local_runtime_state_and_secrets():
    ignore = read(".dockerignore").splitlines()
    for rule in (
        "**/.venv*",
        "backend/data/*.db",
        "backend/data/*.db-*",
        "backend/data/dataset.json",
        ".env",
        ".env.*",
    ):
        assert rule in ignore
    # The example env file is intentionally excluded from image builds too.
    assert ".env.*" in ignore


def test_compose_is_hardened_and_checks_health():
    compose = read("docker-compose.yml")
    assert '127.0.0.1:8000:8000' in compose
    assert "restart: unless-stopped" in compose
    assert "read_only: true" in compose
    assert "no-new-privileges:true" in compose
    assert "cap_drop:" in compose
    assert "healthcheck:" in compose
    assert "/api/health" in compose
    assert "kramagrid-data:/app/backend/data" in compose
    for env_name in (
        "KRAMAGRID_API_TOKEN",
        "KRAMAGRID_BASIC_AUTH_USER",
        "KRAMAGRID_BASIC_AUTH_PASSWORD",
        "FORWARDED_ALLOW_IPS",
        "KRAMAGRID_DISABLE_DOCS",
        "KRAMAGRID_VERSION_RETENTION",
    ):
        assert env_name in compose


def test_env_example_is_placeholder_only():
    example = read(".env.example")
    for line in example.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        if key in {
            "KRAMAGRID_API_TOKEN",
            "KRAMAGRID_BASIC_AUTH_USER",
            "KRAMAGRID_BASIC_AUTH_PASSWORD",
            "KRAMAGRID_CORS_ORIGINS",
        }:
            assert value == "", f"{key} must stay blank in .env.example"
