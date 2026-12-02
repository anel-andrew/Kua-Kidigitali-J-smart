"""Generate the Postman collection and environment from docs/openapi.json.

    python scripts/export_postman.py

Writes docs/postman/kua-kidijitali.postman_collection.json (Postman v2.1) and
docs/postman/local.postman_environment.json. Re-run after any route or schema change, right
after scripts/export_openapi.py; tests/test_foundation.py fails if the committed file is stale.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OPENAPI = ROOT / "docs" / "openapi.json"
OUT_DIR = ROOT / "docs" / "postman"
COLLECTION = OUT_DIR / "kua-kidijitali.postman_collection.json"
ENVIRONMENT = OUT_DIR / "local.postman_environment.json"
API_PREFIX = "/api/v1"

# First path segment -> collection variable used for its `{id}`.
ID_VARIABLES = {
    "courses": "courseId",
    "versions": "versionId",
    "units": "unitId",
    "resources": "resourceId",
    "tools": "toolId",
    "files": "fileId",
    "assessments": "assessmentId",
    "submissions": "submissionId",
    "payments": "paymentId",
    "notifications": "notificationId",
    "users": "userId",
}

# Folders in walkthrough order (OpenAPI tags).
FOLDER_ORDER = [
    "system",
    "auth",
    "users",
    "courses",
    "content",
    "files",
    "enrollment",
    "assessments",
    "submissions",
    "grading",
    "notifications",
    "payments",
    "ai",
    "analytics",
]

# Requests that need no Authorization header.
PUBLIC = {
    ("POST", "/auth/register"),
    ("POST", "/auth/login"),
    ("POST", "/auth/refresh"),
    ("GET", "/health"),
    ("POST", "/payments/snippe/webhook"),
}

# Hand-written bodies for the main walkthrough (synthetic data only).
EXAMPLES: dict[tuple[str, str], Any] = {
    ("POST", "/auth/register"): {
        "name": "Mwanafunzi Mfano",
        "email": "{{learnerEmail}}",
        "password": "{{password}}",
    },
    ("POST", "/auth/login"): {"email": "{{loginEmail}}", "password": "{{password}}"},
    ("POST", "/users"): {
        "name": "Mkufunzi Mfano",
        "email": "{{tutorEmail}}",
        "role": "tutor",
        "password": "{{password}}",
    },
    ("POST", "/courses"): {
        "title": "Excel kwa Biashara",
        "description": "Jifunze kutumia Excel kwenye biashara yako.",
        "tags": ["excel", "biashara"],
        "structure": "modular",
        "access_type": "free",
        "price_tzs": 0,
    },
    ("PATCH", "/versions/{id}"): {"description": "Maelezo mapya ya kozi."},
    ("POST", "/versions/{id}/units"): {"title": "Utangulizi", "required": True},
    ("POST", "/units/{id}/resources"): {
        "type": "text",
        "title": "Somo la kwanza",
        "text": "Fomula ya SUM inajumlisha namba kwenye Excel.",
    },
    ("POST", "/units/{id}/assessments"): {
        "type": "mcq",
        "title": "Jaribio la Excel",
        "pass_mark": 60,
        "max_attempts": 3,
        "questions": [
            {
                "text": "Fomula ipi inajumlisha namba?",
                "points": 1,
                "options": [{"text": "SUM", "correct": True}, {"text": "COUNT"}],
            }
        ],
    },
    ("POST", "/assessments/{id}/submissions"): {
        "revision_id": "{{revisionId}}",
        "answers": [{"question_id": "{{questionId}}", "option_ids": ["{{optionId}}"]}],
    },
    ("PATCH", "/submissions/{id}/review"): {
        "action": "publish",
        "score_percent": 80,
        "feedback": "Kazi nzuri!",
    },
    ("POST", "/notifications/targeted"): {
        "version_id": "{{versionId}}",
        "learner_ids": ["{{learnerId}}"],
        "title": "Msaada",
        "message": "Tuonane Jumanne saa nne asubuhi.",
    },
    ("POST", "/payments"): {"version_id": "{{versionId}}"},
    ("POST", "/ai/chat"): {"message": "Fomula ya SUM inafanya nini?", "version_id": None},
    ("POST", "/payments/snippe/webhook"): {
        "id": "evt_{{$timestamp}}",
        "type": "payment.completed",
        "api_version": "2026-01-25",
        "created_at": "2026-12-02T10:30:00Z",
        "data": {
            "reference": "pi_local_test",
            "status": "completed",
            "amount": {"value": 15000, "currency": "TZS"},
            "metadata": {"payment_id": "{{paymentId}}"},
        },
    },
}

# Save IDs from responses into collection variables so later requests just work.
CAPTURE: dict[tuple[str, str], dict[str, str]] = {
    ("POST", "/auth/register"): {"learnerId": "id"},  # returns the User; then log in
    ("POST", "/auth/login"): {"accessToken": "access_token"},
    ("POST", "/auth/refresh"): {"accessToken": "access_token"},
    ("POST", "/users"): {"userId": "id"},
    ("POST", "/courses"): {"versionId": "id", "courseId": "course_id"},
    ("POST", "/courses/{id}/versions"): {"versionId": "id"},
    ("POST", "/versions/{id}/units"): {"unitId": "id"},
    ("POST", "/units/{id}/resources"): {"resourceId": "id"},
    ("POST", "/tools"): {"toolId": "id"},
    ("POST", "/files"): {"fileId": "id"},
    ("POST", "/units/{id}/assessments"): {
        "assessmentId": "id",
        "revisionId": "revision_id",
        "questionId": "questions.0.id",
        "optionId": "questions.0.options.0.id",
    },
    ("POST", "/assessments/{id}/submissions"): {"submissionId": "id"},
    ("POST", "/payments"): {"paymentId": "id"},
}

CSRF_SCRIPT = [
    "// Double-submit CSRF: copy the CSRF cookie set at login into the header.",
    "const csrf = pm.cookies.get('kk_csrf_token');",
    "if (csrf) { pm.request.headers.upsert({ key: 'X-CSRF-Token', value: csrf }); }",
]

WEBHOOK_SCRIPT = [
    "// Sign like Snippe: hex(HMAC-SHA256(secret, `${timestamp}.${rawBody}`)).",
    "// Set snippeWebhookSecret to the backend's SNIPPE_WEBHOOK_SECRET (local only).",
    "const ts = Math.floor(Date.now() / 1000).toString();",
    "const body = pm.variables.replaceIn(pm.request.body.raw);",
    "pm.request.body.raw = body;",
    "const secret = pm.environment.get('snippeWebhookSecret') || '';",
    "const sig = CryptoJS.HmacSHA256(ts + '.' + body, secret).toString(CryptoJS.enc.Hex);",
    "pm.request.headers.upsert({ key: 'X-Webhook-Timestamp', value: ts });",
    "pm.request.headers.upsert({ key: 'X-Webhook-Signature', value: sig });",
]

DESCRIPTION = """Kua Kidijitali backend API (FastAPI, `/api/v1`). Generated from \
docs/openapi.json by backend/scripts/export_postman.py; do not edit by hand.

1. Import this collection and `local.postman_environment.json`, then select the environment.
2. Start the API (`uvicorn app.main:app --reload --loop asyncio:SelectorEventLoop`).
3. Create the first super admin with `python scripts/create_admin.py`, set `loginEmail` and \
`password`, and run **auth > Log in**. The access token is saved to `accessToken` for every \
other request.
4. Requests that create things (course, unit, resource, assessment, submission, payment...) save \
their IDs into collection variables, so you can walk the flow top to bottom.

Errors always look like `{"error": {"code", "message", "field_errors"}}`. Lists look like \
`{"items", "total", "page", "page_size"}`. See docs/API_CONTRACT.md."""


def resolve(spec: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    while "$ref" in schema:
        schema = spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]]
    return schema


def to_variable(field: str) -> str:
    head, *rest = field.removesuffix("_id").split("_")
    return head + "".join(part.title() for part in rest) + "Id"


def sample(spec: dict[str, Any], schema: dict[str, Any], name: str = "", depth: int = 0) -> Any:
    """A readable example value for a JSON schema (required fields only for objects)."""
    schema = resolve(spec, schema)
    if depth > 4:
        return None
    if "anyOf" in schema:
        options = [item for item in schema["anyOf"] if item.get("type") != "null"]
        return sample(spec, options[0], name, depth) if options else None
    if "default" in schema and schema["default"] is not None:
        return schema["default"]
    if "enum" in schema:
        return schema["enum"][0]
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        props = schema.get("properties", {})
        keys = schema.get("required") or list(props)
        return {key: sample(spec, props[key], key, depth + 1) for key in keys if key in props}
    if kind == "array":
        item = sample(spec, schema.get("items", {}), name.removesuffix("s"), depth + 1)
        return [] if item is None else [item]
    if kind == "string":
        fmt = schema.get("format", "")
        if fmt == "uuid" or name.endswith("_id"):
            return "{{" + to_variable(name or "id") + "}}"
        if fmt == "email" or "email" in name:
            return "mfano@example.com"
        if fmt == "date-time":
            return "2026-12-31T12:00:00Z"
        if fmt in ("uri", "url") or name.endswith("url"):
            return "https://example.com"
        if name == "password":
            return "{{password}}"
        return "Mfano"
    if kind == "integer":
        return schema.get("minimum", 1)
    if kind == "number":
        return schema.get("minimum", 1)
    if kind == "boolean":
        return False
    return None


def url_for(path: str, params: list[dict[str, Any]], spec: dict[str, Any]) -> dict[str, Any]:
    first = path.strip("/").split("/")[0]
    variable = ID_VARIABLES.get(first, "id")
    concrete = path.replace("{id}", "{{" + variable + "}}")
    query = []
    for param in params:
        if param.get("in") != "query":
            continue
        schema = resolve(spec, param.get("schema", {}))
        value = sample(spec, schema, param["name"])
        query.append(
            {
                "key": param["name"],
                "value": "" if value is None else str(value),
                "description": param.get("description", ""),
                "disabled": not param.get("required", False),
            }
        )
    url: dict[str, Any] = {
        "raw": "{{baseUrl}}" + concrete,
        "host": ["{{baseUrl}}"],
        "path": [segment for segment in concrete.strip("/").split("/") if segment],
    }
    if query:
        url["query"] = query
        url["raw"] += "?" + "&".join(f"{q['key']}={q['value']}" for q in query if not q["disabled"])
        url["raw"] = url["raw"].rstrip("?")
    return url


def capture_script(fields: dict[str, str]) -> list[str]:
    lines = [
        "if (pm.response.code >= 200 && pm.response.code < 300) {",
        "  const body = pm.response.json();",
        "  const pick = (obj, path) =>",
        "    path.split('.').reduce((o, k) => (o == null ? o : o[k]), obj);",
    ]
    for variable, field in fields.items():
        lines.append(
            f"  if (pick(body, '{field}') != null) "
            f"pm.collectionVariables.set('{variable}', pick(body, '{field}'));"
        )
    lines.append("}")
    return lines


def build_request(
    spec: dict[str, Any], method: str, path: str, operation: dict[str, Any]
) -> dict[str, Any]:
    key = (method, path)
    params = operation.get("parameters", [])
    request: dict[str, Any] = {
        "method": method,
        "header": [],
        "url": url_for(path, params, spec),
        "description": operation.get("summary", ""),
    }
    for param in params:
        if param.get("in") == "header" and param["name"].lower() == "idempotency-key":
            request["header"].append(
                {"key": "Idempotency-Key", "value": "{{$guid}}", "description": "Retry-safe key"}
            )
    if key in PUBLIC:
        request["auth"] = {"type": "noauth"}

    body = operation.get("requestBody", {}).get("content", {})
    if "multipart/form-data" in body:
        schema = resolve(spec, body["multipart/form-data"]["schema"])
        form = []
        for name, prop in schema.get("properties", {}).items():
            prop = resolve(spec, prop)
            if prop.get("format") == "binary" or prop.get("contentMediaType"):
                form.append({"key": name, "type": "file", "src": []})
            else:
                form.append({"key": name, "type": "text", "value": str(sample(spec, prop, name))})
        request["body"] = {"mode": "formdata", "formdata": form}
    elif "application/json" in body:
        example = EXAMPLES.get(key)
        if example is None:
            example = sample(spec, body["application/json"]["schema"])
        request["header"].append({"key": "Content-Type", "value": "application/json"})
        request["body"] = {
            "mode": "raw",
            "raw": json.dumps(example, indent=2, ensure_ascii=False),
            "options": {"raw": {"language": "json"}},
        }

    item: dict[str, Any] = {"name": operation.get("summary") or f"{method} {path}"}
    events = []
    if key in (("POST", "/auth/refresh"), ("POST", "/auth/logout")):
        events.append(
            {"listen": "prerequest", "script": {"type": "text/javascript", "exec": CSRF_SCRIPT}}
        )
    if key == ("POST", "/payments/snippe/webhook"):
        events.append(
            {"listen": "prerequest", "script": {"type": "text/javascript", "exec": WEBHOOK_SCRIPT}}
        )
    if key in CAPTURE:
        events.append(
            {
                "listen": "test",
                "script": {"type": "text/javascript", "exec": capture_script(CAPTURE[key])},
            }
        )
    if events:
        item["event"] = events
    item["request"] = request
    return item


def _folder_rank(tag: str) -> tuple[int, str]:
    return (FOLDER_ORDER.index(tag) if tag in FOLDER_ORDER else len(FOLDER_ORDER), tag)


def build_collection(spec: dict[str, Any]) -> dict[str, Any]:
    folders: dict[str, list[dict[str, Any]]] = {}
    for full_path, operations in spec["paths"].items():
        if not full_path.startswith(API_PREFIX):
            continue  # the root /health duplicate
        path = full_path.removeprefix(API_PREFIX)
        for method, operation in operations.items():
            if method not in ("get", "post", "put", "patch", "delete"):
                continue
            tag = (operation.get("tags") or ["system"])[0]
            folders.setdefault(tag, []).append(build_request(spec, method.upper(), path, operation))
    variables = [{"key": "baseUrl", "value": "http://localhost:8000/api/v1"}]
    variables.append({"key": "accessToken", "value": ""})
    for name in sorted(
        {*ID_VARIABLES.values(), "learnerId", "revisionId", "questionId", "optionId"}
    ):
        variables.append({"key": name, "value": ""})
    return {
        "info": {
            "name": "Kua Kidijitali API",
            "description": DESCRIPTION,
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "auth": {
            "type": "bearer",
            "bearer": [{"key": "token", "value": "{{accessToken}}", "type": "string"}],
        },
        "item": [
            {"name": f"{index:02d} {tag}", "item": folders[tag]}
            for index, tag in enumerate(sorted(folders, key=_folder_rank), start=1)
        ],
        "variable": variables,
    }


def build_environment() -> dict[str, Any]:
    values = {
        "baseUrl": "http://localhost:8000/api/v1",
        "loginEmail": "admin@example.com",
        "learnerEmail": "mwanafunzi@example.com",
        "tutorEmail": "mkufunzi@example.com",
        "password": "",
        "snippeWebhookSecret": "",
    }
    return {
        "name": "Kua Kidijitali (local)",
        "values": [
            {
                "key": key,
                "value": value,
                "type": "secret" if key in ("password", "snippeWebhookSecret") else "default",
                "enabled": True,
            }
            for key, value in values.items()
        ],
    }


def render(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    spec = json.loads(OPENAPI.read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    COLLECTION.write_text(render(build_collection(spec)), encoding="utf-8")
    ENVIRONMENT.write_text(render(build_environment()), encoding="utf-8")
    print(f"Wrote {COLLECTION} and {ENVIRONMENT}")


if __name__ == "__main__":
    sys.exit(main())
