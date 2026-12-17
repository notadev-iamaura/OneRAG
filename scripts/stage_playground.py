"""Stage a committed demo snapshot for a Railway service rooted at /frontend."""

import argparse
import io
import subprocess
import tarfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = (
    "src",
    "public",
    "scripts",
    "package.json",
    "package-lock.json",
    "index.html",
    "vite.config.ts",
    "tsconfig.json",
    "tsconfig.app.json",
    "tsconfig.node.json",
    "tailwind.config.cjs",
    "postcss.config.cjs",
)
SERVER = (
    "app/__init__.py",
    "app/api/playground_offline.py",
    "app/lib/request_cost.py",
    "app/modules/core/evaluation/playground.py",
    "app/modules/core/evaluation/playground_search.py",
    "scripts/public_playground.py",
    "pyproject.toml",
)


def stage(destination: Path) -> str:
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    paths = {
        **{f"frontend/{p}": f"web/{p}" for p in WEB},
        **{p: p for p in SERVER},
        "deploy/playground/Dockerfile": "Dockerfile",
        "deploy/playground/railway.toml": "railway.toml",
    }
    archive = subprocess.check_output(
        ["git", "archive", "--format=tar", revision, "--", *paths, "uv.lock"],
        cwd=ROOT,
    )
    root = destination / "frontend"
    root.mkdir(parents=True, exist_ok=False)
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        for entry in bundle:
            if entry.isdir():
                continue
            name = entry.name
            if not entry.isfile() or ".." in Path(name).parts or Path(name).name.startswith(".env"):
                raise ValueError(f"Unexpected archive member {name}")
            content = bundle.extractfile(entry)
            if content is None:
                raise ValueError(name)
            if name == "uv.lock":
                packages = tomllib.loads(content.read().decode())["package"]
                pins = []
                for package in packages:
                    if "registry" not in package["source"]:
                        continue
                    pin = f"{package['name']}=={package['version']}"
                    markers = package.get("resolution-markers", [])
                    if markers:
                        pin += " ; " + " or ".join(f"({marker})" for marker in markers)
                    pins.append(pin)
                (root / "constraints.txt").write_text("\n".join(pins) + "\n")
            else:
                key = next(k for k in paths if name == k or name.startswith(k + "/"))
                target = root / paths[key] / Path(name).relative_to(key)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content.read())
    (root / "REVISION").write_text(revision + "\n")
    return revision


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    print(stage(parser.parse_args().destination))
