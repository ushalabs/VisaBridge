"""Generate docs/api/openapi.json and docs/api/README.md from the FastAPI app (no database needed).

    cd services/api && python ../../scripts/gen_api_docs.py
"""
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("VB_ENV", "development")
os.environ.setdefault("VB_ENABLE_DEV_ENDPOINTS", "false")
sys.path.insert(0, str(Path.cwd()))

from app.main import create_app

root = Path(__file__).resolve().parents[1]
out = root / "docs" / "api"
out.mkdir(parents=True, exist_ok=True)
spec = create_app().openapi()
(out / "openapi.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")

groups = defaultdict(list)
for path, ops in spec["paths"].items():
    for method, op in ops.items():
        tag = (op.get("tags") or ["other"])[0]
        summary = (op.get("summary") or op.get("operationId", "")).replace("|", "\\|")
        groups[tag].append((path, method.upper(), summary))

lines = [
    "# VisaBridge API reference",
    "",
    "Generated from the FastAPI OpenAPI schema by `scripts/gen_api_docs.py`; do not edit by hand.",
    f"Full machine-readable schema: [openapi.json](openapi.json) (OpenAPI {spec['openapi']}). In development the API also",
    "serves interactive docs at `http://localhost:8000/api/docs`.",
    "",
    "Conventions:",
    "",
    "- Base path `/api`. The browser calls the web tier (`/api/*` is proxied to the API), so the API itself is never public.",
    "- Authentication: session cookie `vb_session` set by `POST /api/auth/login` (HttpOnly, `Secure` in hosted environments).",
    "- CSRF: every POST/PUT/PATCH/DELETE must send header `x-csrf-token` equal to the `vb_csrf` cookie",
    "  (get one from `GET /api/auth/csrf`).",
    "- Errors: `{\"error\": {\"code\": \"...\", \"message\": \"...\", \"details\": ...}}` with a matching HTTP status.",
    "- Every response carries `x-request-id` (send your own to correlate with the logs).",
    "- Ops endpoints (`/health/live`, `/health/ready`, `/version`, `/metrics`) are on the API pod port only.",
    "- `dev` endpoints answer 404 unless `VB_ENV` is development/test and `VB_ENABLE_DEV_ENDPOINTS=true`.",
    "",
    f"{sum(len(v) for v in groups.values())} operations in {len(groups)} groups.",
    "",
]
for tag in sorted(groups):
    lines += [f"## {tag}", "", "| Method | Path | Summary |", "|---|---|---|"]
    for path, method, summary in sorted(groups[tag]):
        lines.append(f"| {method} | `{path}` | {summary} |")
    lines.append("")
(out / "README.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
print(f"wrote {out}/README.md and openapi.json")
