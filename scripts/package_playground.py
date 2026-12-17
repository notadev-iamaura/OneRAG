"""Build the local Playground from a fresh frontend build and a reviewed file allowlist."""

import argparse
import subprocess
import tomllib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "LICENSE",
    "app/__init__.py",
    "app/api/playground_offline.py",
    "app/lib/request_cost.py",
    "app/modules/core/evaluation/playground.py",
    "app/modules/core/evaluation/playground_search.py",
    "scripts/playground_server.py",
    "scripts/playground_eval.py",
    "frontend/dist/index.html",
    "frontend/dist/chatbot.svg",
    "data/sample_corpus_golden_ko.json",
    "data/sample_corpus/quarterly_report.txt",
    "data/sample_corpus/product_spec.md",
)
GUIDE = """# OneRAG Playground

Python 3.11+와 uv가 필요합니다. 압축을 풀고 이 파일이 있는 폴더에서 아래 명령을 실행하세요.
처음에는 의존성을 설치할 인터넷 연결이 필요합니다. 실행 뒤 http://127.0.0.1:5017/playground 에 접속하세요.
브라우저와 로컬 서버 사이에서만 입력 문서를 처리합니다. 종료할 때는 터미널에서 Ctrl+C를 누르세요.

Install Python 3.11+ and uv. Extract the ZIP and run this command in the folder containing this file.
The first run downloads dependencies. Open http://127.0.0.1:5017/playground and select English.
The server only listens on loopback. Press Ctrl+C to stop.

```sh
uv run --no-project --with-requirements requirements.txt python -m scripts.playground_server
```

CLI

```sh
uv run --no-project --with-requirements requirements.txt python -m scripts.playground_eval --sample-corpus --min-pass 1
```
"""


def build(destination: Path) -> Path:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    packages = tomllib.loads((ROOT / "uv.lock").read_text())["package"]
    needed = {"pydantic", "uvicorn", "fastapi"}
    pins = [f"{p['name']}=={p['version']}" for p in packages if p["name"] in needed]
    if len(pins) != len(needed):
        raise ValueError("Unexpected Playground dependency versions")
    prefix = f"onerag-playground-{version}"
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    assets = list((ROOT / "frontend/dist/assets").glob("*"))
    if not any(p.suffix == ".js" and p.name.startswith("Playground-") for p in assets):
        raise ValueError("Build the frontend first")
    examples = [
        ROOT / f"frontend/src/playground/{name}.json"
        for name in ("sample", "counterexamples", "support", "specs", "policy")
    ]
    inputs = [ROOT / path for path in FILES] + examples + assets
    for path in inputs:
        if path.is_symlink() or not path.is_file() or path.suffix in {".map", ".env"}:
            raise ValueError(f"Invalid package input {path.name}")
    destination.mkdir(parents=True, exist_ok=True)
    result = destination / f"{prefix}.zip"
    with ZipFile(result, "x", compression=ZIP_DEFLATED) as archive:
        for path in sorted(inputs):
            archive.write(path, prefix + "/" + path.relative_to(ROOT).as_posix())
        archive.writestr(prefix + "/README.md", GUIDE)
        archive.writestr(prefix + "/requirements.txt", "\n".join(sorted(pins)) + "\n")
        archive.writestr(prefix + "/REVISION", revision + "\n")
        archive.writestr(
            prefix + "/pyproject.toml",
            f'[project]\nname = "onerag-playground"\nversion = "{version}"\n',
        )
        for name in (
            "app/api",
            "app/lib",
            "app/modules",
            "app/modules/core",
            "app/modules/core/evaluation",
            "scripts",
        ):
            archive.writestr(f"{prefix}/{name}/__init__.py", "")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    print(build(parser.parse_args().destination))
