"""Compose must never start 1.41 on an unverified data directory."""

import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
GUARD = ROOT / "scripts/check-weaviate-volume.sh"
MARKER = ".onerag-weaviate-1.41"


def start(data):
    return subprocess.run(
        ["sh", str(GUARD), "printf", "%s", "launched"],
        env={**os.environ, "PERSISTENCE_DATA_PATH": str(data)},
        text=True, capture_output=True, check=False,
    )


@pytest.mark.parametrize("filename", ["docker-compose.yml", "docker-compose.prod.yml",
                                     "docker-compose.weaviate.yml", "docker-compose.verify.yml"])
def test_all_compose_profiles_run_guard(filename):
    service = yaml.safe_load((ROOT / filename).read_text())["services"]["weaviate"]
    assert service["image"].endswith("/weaviate:1.41.3")
    assert service["entrypoint"] == ["/bin/sh", "/onerag/check-weaviate-volume.sh"]
    assert "./scripts/check-weaviate-volume.sh:/onerag/check-weaviate-volume.sh:ro" in service["volumes"]
    assert service["command"] == ["/bin/weaviate", "--host", "0.0.0.0", "--port", "8080", "--scheme", "http"]
    assert service["environment"]["PERSISTENCE_DATA_PATH"] == "/var/lib/weaviate"
    assert any(v.endswith(":/var/lib/weaviate") for v in service["volumes"])


def test_empty_volume_then_restart(tmp_path):
    assert start(tmp_path).stdout == "launched"
    assert (tmp_path / MARKER).is_file()
    (tmp_path / "raft").mkdir()
    assert start(tmp_path).stdout == "launched"


@pytest.mark.parametrize("entry", ["raft", ".old", "name with spaces"])
def test_existing_volume_intact_until_migration_confirmed(tmp_path, entry):
    (tmp_path / entry).write_text("existing")
    result = start(tmp_path)
    assert result.returncode == 78 and not result.stdout
    assert "weaviate-upgrade.md" in result.stderr
    assert list(tmp_path.iterdir()) == [tmp_path / entry]
    assert (tmp_path / entry).read_text() == "existing"
    (tmp_path / MARKER).touch()
    assert start(tmp_path).stdout == "launched"


def test_missing_volume_or_symlink_does_not_bypass_guard(tmp_path):
    assert start(tmp_path / "missing").returncode == 78
    (tmp_path / "data").touch()
    (tmp_path / MARKER).symlink_to(tmp_path / "data")
    assert start(tmp_path).returncode == 78
