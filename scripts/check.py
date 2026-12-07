"""Run every project check. Usage: python scripts/check.py [--e2e]

Set CLUSTERVERSE_PYTHON to the interpreter of the `clusterverse` conda environment
if it is not in the default location.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
DEFAULT_PYTHON = Path("C:/ProgramData/anaconda3/envs/clusterverse/python.exe")


def backend_python() -> str:
    configured = os.environ.get("CLUSTERVERSE_PYTHON")
    if configured:
        return configured
    return str(DEFAULT_PYTHON) if DEFAULT_PYTHON.exists() else sys.executable


def run(title: str, command: list[str], cwd: Path) -> bool:
    print(f"\n=== {title}", flush=True)
    return subprocess.run(command, cwd=cwd).returncode == 0


def api_types_are_current(python: str, npx: str) -> bool:
    print("\n=== API types match the backend", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        schema, types = Path(tmp) / "openapi.json", Path(tmp) / "schema.d.ts"
        subprocess.run(
            [python, "-E", "-s", "scripts/export_openapi.py", str(schema)], cwd=BACKEND, check=True
        )
        subprocess.run(
            [npx, "openapi-typescript", str(schema), "-o", str(types)], cwd=FRONTEND, check=True
        )
        stale = [
            committed.name
            for fresh, committed in (
                (schema, FRONTEND / "openapi.json"),
                (types, FRONTEND / "src/lib/api/schema.d.ts"),
            )
            if fresh.read_text("utf-8").splitlines() != committed.read_text("utf-8").splitlines()
        ]
    if stale:
        print(f"Out of date: {', '.join(stale)}. Run: python scripts/generate_api.py")
    return not stale


def main() -> int:
    python = backend_python()
    npm, npx = shutil.which("npm"), shutil.which("npx")
    if not npm or not npx:
        print("npm was not found on PATH.")
        return 1

    # -E -s keeps machine-wide PYTHONPATH and per-user packages out of the environment.
    py = [python, "-E", "-s", "-m"]
    results = {
        "ruff format": run("ruff format", [*py, "ruff", "format", "--check", "."], BACKEND),
        "ruff": run("ruff", [*py, "ruff", "check", "."], BACKEND),
        "mypy": run("mypy", [*py, "mypy"], BACKEND),
        "pytest": run("pytest", [*py, "pytest", "-q"], BACKEND),
        "api types": api_types_are_current(python, npx),
        "typecheck": run("typecheck", [npm, "run", "typecheck"], FRONTEND),
        "eslint": run("eslint", [npm, "run", "lint"], FRONTEND),
        "vitest": run("vitest", [npm, "test"], FRONTEND),
        "build": run("build", [npm, "run", "build"], FRONTEND),
    }
    if "--e2e" in sys.argv:
        results["playwright"] = run("playwright", [npm, "run", "test:e2e"], FRONTEND)

    print("\n=== Summary")
    for name, passed in results.items():
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
