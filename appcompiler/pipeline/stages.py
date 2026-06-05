"""
Multi-Stage Generation Pipeline
Stage 1: Intent Extraction
Stage 2: System Design
Stage 3: Schema Generation (DB + API + UI + Auth)
Stage 4: Refinement
"""

import json
import os
import time
import urllib.request
import urllib.error
from typing import Dict
from schemas.core import (
    IntentSchema, SystemDesignSchema, DBSchema, APISchema,
    UISchema, AuthSchema, AppConfig
)
from validator.engine import validate_json_structure, detect_conflicts

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "llama-3.1-8b-instant"
MAX_RETRIES = 3

# Global retry counter — reset per pipeline run
_total_retries = 0


def call_llm(system_prompt: str, user_prompt: str, retries: int = MAX_RETRIES) -> Dict:
    """Call Groq with JSON mode + retry logic."""
    global _total_retries
    for attempt in range(retries + 1):
        payload = json.dumps({
            "model": MODEL,
            "temperature": 0.1,
            "top_p": 0.1,
            "max_tokens": 4000,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
        }).encode()

        req = urllib.request.Request(
            GROQ_URL,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            },
            method="POST"
        )

        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                result = json.loads(resp.read())
                raw = result["choices"][0]["message"]["content"]
                ok, data, err = validate_json_structure(raw)
                if ok:
                    return data
                print(f"  JSON parse failed (attempt {attempt+1}): {err}")
                _total_retries += 1
                time.sleep(2)

        except urllib.error.HTTPError as e:
            body = e.read().decode()
            print(f"  HTTP {e.code}: {body[:200]}")
            if e.code == 429:
                # Try to respect the retry-after header; fall back to exponential backoff
                retry_after = e.headers.get("retry-after") or e.headers.get("x-ratelimit-reset-tokens")
                try:
                    wait = int(float(retry_after)) + 2
                except (TypeError, ValueError):
                    wait = min(30 * (2 ** attempt), 120)  # 30s, 60s, 120s cap
                print(f"  Rate limited — waiting {wait}s...")
                _total_retries += 1
                time.sleep(wait)
            else:
                if attempt == retries:
                    raise RuntimeError(f"Groq API error: HTTP {e.code} - {body[:200]}")
                time.sleep(5)

        except Exception as e:
            print(f"  Error: {e}")
            if attempt == retries:
                raise RuntimeError(f"Groq error: {e}")
            time.sleep(5)

    raise ValueError(f"Failed after {retries+1} attempts")


# ══════════════════════════════════════════
# STAGE 1 — INTENT EXTRACTION
# ══════════════════════════════════════════

S1 = """You are an intent parser for an app generation system.
Return a JSON object with EXACTLY these keys:
- app_name (string)
- app_type (string: CRM/ecommerce/dashboard/blog/etc)
- description (string)
- core_entities (array of strings, e.g. ["User","Contact","Invoice"])
- features (array of {name, description, requires_auth (bool), premium_only (bool)})
- roles (array of strings, e.g. ["admin","user"])
- has_payments (boolean)
- has_auth (boolean)
- has_analytics (boolean)
- assumptions (array of strings — document assumptions for vague input)
- clarifications_needed (array of strings — only if truly ambiguous)"""

def stage1_intent(prompt: str) -> IntentSchema:
    print("  ▶ Stage 1: Intent extraction...")
    data = call_llm(S1, f"Parse this app description: {prompt}")
    return IntentSchema(**data)


# ══════════════════════════════════════════
# STAGE 2 — SYSTEM DESIGN
# ══════════════════════════════════════════

S2 = """You are a software architect. Design the system architecture.
Return a JSON object with EXACTLY these keys:
- app_name (string)
- entities (array of {name, fields: [{name, type, required, unique}], relations: [string like "belongs_to:X" or "has_many:X"]})
- user_flows (array of {name, steps: [string], roles_allowed: [string]})
- roles (array of strings)
- premium_features (array of strings)
- payment_provider (string or null)
Valid field types: string, integer, float, boolean, date, datetime, email, uuid, text, json"""

def stage2_design(intent: IntentSchema) -> SystemDesignSchema:
    print("  ▶ Stage 2: System design...")
    data = call_llm(S2, f"Design system for: {intent.model_dump_json()}")
    return SystemDesignSchema(**data)


# ══════════════════════════════════════════
# STAGE 3 — SCHEMA GENERATION (4 sub-calls)
# ══════════════════════════════════════════

S3_DB = """You are a database architect. Generate a PostgreSQL schema.
Return a JSON object with key "tables" (array).
Each table: {name (snake_case_plural), columns (array), indexes (array of strings)}
Each column: {name, type (string/integer/float/boolean/date/datetime/email/uuid/text/json), primary_key (bool), foreign_key (null or "table.column"), nullable (bool), unique (bool), default (null or string)}
EVERY table MUST include: id (uuid, primary_key:true, unique:true) and created_at (datetime, default:"now()")"""

S3_API = """You are an API designer. Generate a REST API.
Return a JSON object with key "endpoints" (array).
Each endpoint: {path (string), method (GET/POST/PUT/PATCH/DELETE), description (string), request_body (array of fields), response_fields (array of fields), auth_required (bool), roles_allowed (array), db_table (string matching a table name)}
Each field: {name, type, required (bool)}
CRITICAL: Only use field names that exist as columns in the referenced db_table."""

S3_UI = """You are a UI architect. Generate a UI schema.
Return a JSON object with keys "pages" (array) and "navigation" (array).
Each page: {name, route (like /path), title, components (array), auth_required (bool), roles_allowed (array)}
Each component: {id (unique string), type (table/form/chart/card/list/modal/navbar/sidebar/button/input/dashboard), label, api_endpoint (string or null), fields (array of strings), roles_visible (array)}
Each navigation item: {label, route}"""

S3_AUTH = """You are a security architect. Generate an auth schema.
Return a JSON object with EXACTLY these keys:
- roles (array of {name, permissions: [{resource, actions: [string]}], inherits_from: null or string})
- jwt_enabled (boolean, always true)
- session_duration_hours (integer)
- premium_gating (array of feature name strings)"""

def stage3_schemas(design: SystemDesignSchema):
    print("  ▶ Stage 3: Generating schemas...")
    ctx = design.model_dump_json()

    print("    → DB schema...")
    db_data = call_llm(S3_DB, f"System design: {ctx}")
    time.sleep(4)

    print("    → API schema...")
    api_data = call_llm(S3_API, f"System design: {ctx}\nDB tables: {json.dumps(db_data)}")
    time.sleep(2)

    print("    → UI schema...")
    ui_data = call_llm(S3_UI, f"System design: {ctx}\nAPI endpoints: {json.dumps(api_data)}")
    time.sleep(2)

    print("    → Auth schema...")
    auth_data = call_llm(S3_AUTH, f"System design: {ctx}")

    return DBSchema(**db_data), APISchema(**api_data), UISchema(**ui_data), AuthSchema(**auth_data)


# ══════════════════════════════════════════
# STAGE 4 — REFINEMENT
# ══════════════════════════════════════════

S4 = """You are a system consistency checker. Review all schemas and fix issues.
Return a JSON object with EXACTLY these keys:
- api_schema: {endpoints: [...same structure as before...]}
- ui_schema: {pages: [...], navigation: [...]}
Fix these issues if found:
1. API fields that don't exist in their DB table — remove them
2. UI components referencing API paths that don't exist — correct them
3. Roles in API/UI that aren't defined in auth — remove them
4. Missing basic CRUD endpoints — add them
Keep all valid parts unchanged."""

def stage4_refinement(config: AppConfig) -> AppConfig:
    print("  ▶ Stage 4: Refinement...")
    from schemas.core import ValidationIssue
    refinement_errors = []
    try:
        data = call_llm(S4,
            f"DB: {config.db_schema.model_dump_json()}\n"
            f"API: {config.api_schema.model_dump_json()}\n"
            f"UI: {config.ui_schema.model_dump_json()}\n"
            f"Auth: {config.auth_schema.model_dump_json()}"
        )
        if "api_schema" in data:
            try:
                config.api_schema = APISchema(**data["api_schema"])
            except Exception as e:
                msg = f"Refinement api_schema failed: {e}"
                print(f"    {msg}")
                refinement_errors.append(msg)
                config.validation_issues.append(ValidationIssue(layer="api", severity="warning", message=msg, auto_fixed=False))
        if "ui_schema" in data:
            try:
                config.ui_schema = UISchema(**data["ui_schema"])
            except Exception as e:
                msg = f"Refinement ui_schema failed: {e}"
                print(f"    {msg}")
                refinement_errors.append(msg)
                config.validation_issues.append(ValidationIssue(layer="ui", severity="warning", message=msg, auto_fixed=False))
    except Exception as e:
        msg = f"Stage 4 refinement call failed: {e}"
        print(f"    ⚠️  {msg}")
        refinement_errors.append(msg)
        config.validation_issues.append(ValidationIssue(layer="pipeline", severity="warning", message=msg, auto_fixed=False))
    if refinement_errors:
        config.generation_metadata["refinement_errors"] = refinement_errors
        config.generation_metadata["refinement_failed"] = True
    else:
        config.generation_metadata["refinement_failed"] = False
    return config


# ══════════════════════════════════════════
# MAIN PIPELINE
# ══════════════════════════════════════════

def run_pipeline(user_prompt: str) -> AppConfig:
    global _total_retries
    _total_retries = 0
    print(f"\n🚀 Pipeline started for: {user_prompt[:60]}...")
    start = time.time()
    meta = {}

    t = time.time(); intent = stage1_intent(user_prompt); meta["stage1_s"] = round(time.time()-t, 2)
    meta["conflicts"] = detect_conflicts(user_prompt, intent)
    if meta["conflicts"]: print(f"  ⚠️  Conflicts detected: {meta['conflicts']}")
    time.sleep(2)
    t = time.time(); design = stage2_design(intent);      meta["stage2_s"] = round(time.time()-t, 2); time.sleep(2)
    t = time.time(); db, api, ui, auth = stage3_schemas(design); meta["stage3_s"] = round(time.time()-t, 2)

    config = AppConfig(
        app_name=intent.app_name,
        intent=intent, system_design=design,
        db_schema=db, api_schema=api, ui_schema=ui, auth_schema=auth,
        assumptions=intent.assumptions, generation_metadata=meta
    )

    t = time.time(); config = stage4_refinement(config); meta["stage4_s"] = round(time.time()-t, 2)

    from validator.engine import ValidationEngine
    config, issues = ValidationEngine(config).run_all()

    meta["total_s"] = round(time.time()-start, 2)
    meta["issues"] = len(issues)
    meta["auto_fixed"] = sum(1 for i in issues if i.auto_fixed)
    meta["total_retries"] = _total_retries
    config.generation_metadata = meta

    print(f"✅ Done in {meta['total_s']}s | Issues: {meta['issues']} | Fixed: {meta['auto_fixed']} | Retries: {meta['total_retries']}\n")
    return config
