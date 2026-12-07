"""Regenerate the OpenAPI document and the frontend types from the backend."""

import shutil
import subprocess

from check import BACKEND, FRONTEND, backend_python

subprocess.run(
    [backend_python(), "-E", "-s", "scripts/export_openapi.py", str(FRONTEND / "openapi.json")],
    cwd=BACKEND,
    check=True,
)
subprocess.run([shutil.which("npm") or "npm", "run", "generate:api"], cwd=FRONTEND, check=True)
