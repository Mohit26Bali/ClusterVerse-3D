"""Write the OpenAPI document used to generate the frontend types."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import create_app

target = Path(sys.argv[1])
target.parent.mkdir(parents=True, exist_ok=True)
schema = create_app().openapi()
target.write_text(
    json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
)
print(f"Wrote {target}")
