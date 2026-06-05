"""
Validation + Repair Engine
Detects and fixes cross-layer inconsistencies automatically.
This is the most important part of the system.
"""

import json
from typing import List, Tuple, Dict, Any
from schemas.core import (
    AppConfig, DBSchema, APISchema, UISchema, AuthSchema,
    ValidationIssue, DBColumn, DBTable, APIEndpoint, APIField,
    RoleDefinition, Permission, FieldType, HTTPMethod
)


class ValidationEngine:

    def __init__(self, config: AppConfig):
        self.config = config
        self.issues: List[ValidationIssue] = []

    def run_all(self) -> Tuple[AppConfig, List[ValidationIssue]]:
        self._check_missing_keys()
        self._check_db_required_fields()
        self._check_api_db_consistency()
        self._check_ui_api_consistency()
        self._check_auth_role_consistency()
        self._check_logical_inconsistencies()
        self.config.validation_issues = self.issues
        return self.config, self.issues

    # ── CHECK 0: Missing required keys / empty critical structures ──
    def _check_missing_keys(self):
        # DB must have tables
        if not self.config.db_schema.tables:
            self._add("db", "error", "DB schema has no tables — creating placeholder users table", True)
            self.config.db_schema.tables.append(DBTable(
                name="users",
                columns=[
                    DBColumn(name="id", type=FieldType.UUID, primary_key=True, unique=True, nullable=False),
                    DBColumn(name="email", type=FieldType.EMAIL, unique=True, nullable=False),
                    DBColumn(name="created_at", type=FieldType.DATETIME, nullable=False, default="now()"),
                ]
            ))

        # API must have endpoints
        if not self.config.api_schema.endpoints:
            self._add("api", "error", "API schema has no endpoints — adding default health check", True)
            self.config.api_schema.endpoints.append(APIEndpoint(
                path="/health",
                method=HTTPMethod.GET,
                description="Health check",
                auth_required=False,
                roles_allowed=[]
            ))

        # UI must have pages
        if not self.config.ui_schema.pages:
            self._add("ui", "error", "UI schema has no pages — pipeline output was empty", False)

        # Auth must have roles
        if not self.config.auth_schema.roles:
            self._add("auth", "error", "Auth schema has no roles — adding default user role", True)
            self.config.auth_schema.roles.append(RoleDefinition(
                name="user",
                permissions=[Permission(resource="*", actions=["read"])]
            ))

        # Every endpoint needs a method
        for ep in self.config.api_schema.endpoints:
            if not ep.method:
                self._add("api", "error", f"Endpoint '{ep.path}' missing HTTP method — defaulting to GET", True)
                ep.method = HTTPMethod.GET

            if not ep.path or not ep.path.startswith("/"):
                self._add("api", "error", f"Endpoint has invalid path '{ep.path}' — skipped", False)

    # ── CHECK 1: Every DB table must have id + created_at ──────────
    def _check_db_required_fields(self):
        for table in self.config.db_schema.tables:
            names = table.column_names()
            if "id" not in names:
                self._add("db", "error", f"Table '{table.name}' missing 'id' — added", True)
                table.columns.insert(0, DBColumn(
                    name="id", type=FieldType.UUID,
                    primary_key=True, nullable=False, unique=True
                ))
            if "created_at" not in names:
                self._add("db", "warning", f"Table '{table.name}' missing 'created_at' — added", True)
                table.columns.append(DBColumn(
                    name="created_at", type=FieldType.DATETIME,
                    nullable=False, default="now()"
                ))

    # ── CHECK 2: API fields must exist in DB ────────────────────────
    def _check_api_db_consistency(self):
        for endpoint in self.config.api_schema.endpoints:
            if not endpoint.db_table:
                continue
            table = self.config.db_schema.get_table(endpoint.db_table)
            if not table:
                self._add("api", "error",
                    f"Endpoint '{endpoint.path}' references missing table '{endpoint.db_table}' — created", True)
                self._create_table_from_endpoint(endpoint)
                continue
            valid_cols = table.column_names()
            exempt = {"id", "created_at", "updated_at", "token", "access_token", "password", "refresh_token"}
            for field_list in [endpoint.request_body, endpoint.response_fields]:
                to_remove = [
                    f for f in field_list
                    if f.name not in valid_cols and f.name not in exempt
                ]
                for f in to_remove:
                    self._add("api", "warning",
                        f"Hallucinated field '{f.name}' on '{endpoint.path}' not in DB '{endpoint.db_table}' — removed", True)
                    field_list.remove(f)

    # ── CHECK 3: UI api_endpoint must exist in API ──────────────────
    def _check_ui_api_consistency(self):
        api_paths = [e.path for e in self.config.api_schema.endpoints]
        for page in self.config.ui_schema.pages:
            for comp in page.components:
                if comp.api_endpoint and comp.api_endpoint not in api_paths:
                    best = self._closest(comp.api_endpoint, api_paths)
                    if best:
                        self._add("ui", "warning",
                            f"Component '{comp.id}' references unknown endpoint '{comp.api_endpoint}' — corrected to '{best}'", True)
                        comp.api_endpoint = best
                    else:
                        self._add("ui", "warning",
                            f"Component '{comp.id}' references unknown endpoint '{comp.api_endpoint}' — cleared", True)
                        comp.api_endpoint = None

    # ── CHECK 4: Roles must be defined in auth ──────────────────────
    def _check_auth_role_consistency(self):
        defined = [r.name for r in self.config.auth_schema.roles]
        for endpoint in self.config.api_schema.endpoints:
            invalid = [r for r in endpoint.roles_allowed if r not in defined]
            for r in invalid:
                self._add("auth", "warning",
                    f"Undefined role '{r}' on endpoint '{endpoint.path}' — removed", True)
                endpoint.roles_allowed.remove(r)
        for page in self.config.ui_schema.pages:
            invalid = [r for r in page.roles_allowed if r not in defined]
            for r in invalid:
                self._add("auth", "warning",
                    f"Undefined role '{r}' on page '{page.name}' — removed", True)
                page.roles_allowed.remove(r)

    # ── CHECK 5: Logical inconsistencies ───────────────────────────
    def _check_logical_inconsistencies(self):
        table_names = [t.name for t in self.config.db_schema.tables]
        role_names  = [r.name for r in self.config.auth_schema.roles]

        # 5a: App has payments but no payments/orders table
        if self.config.intent.has_payments:
            has_payment_table = any(
                name in table_names for name in
                ["payments", "orders", "subscriptions", "transactions", "invoices"]
            )
            if not has_payment_table:
                self._add("db", "warning",
                    "App has payments=true but no payments/orders table found — consider adding one", False)

        # 5b: Premium features defined but no premium_gating in auth
        premium_features = self.config.system_design.premium_features
        if premium_features and not self.config.auth_schema.premium_gating:
            self._add("auth", "warning",
                f"Premium features {premium_features} defined but auth has no premium_gating — copying over", True)
            self.config.auth_schema.premium_gating = premium_features

        # 5c: Auth has premium_gating but intent says no payments
        if self.config.auth_schema.premium_gating and not self.config.intent.has_payments:
            self._add("auth", "warning",
                "Auth has premium_gating but intent has no payments — may be intentional", False)

        # 5d: Role exists but has zero permissions
        for role in self.config.auth_schema.roles:
            if not role.permissions:
                self._add("auth", "warning",
                    f"Role '{role.name}' has no permissions defined — adding wildcard read", True)
                role.permissions = [Permission(resource="*", actions=["read"])]

        # 5e: App has analytics but no analytics/events table
        if self.config.intent.has_analytics:
            has_analytics_table = any(
                name in table_names for name in
                ["analytics", "events", "logs", "audit_logs", "activity_logs"]
            )
            if not has_analytics_table:
                self._add("db", "warning",
                    "App has analytics=true but no analytics/events table found", False)

        # 5f: Auth-required endpoints exist but no login endpoint in API
        protected = [e for e in self.config.api_schema.endpoints if e.auth_required]
        if protected:
            has_login = any("/login" in e.path or "/auth" in e.path or "/token" in e.path
                            for e in self.config.api_schema.endpoints)
            if not has_login:
                self._add("api", "warning",
                    f"{len(protected)} auth-required endpoints exist but no login endpoint found — adding", True)
                self.config.api_schema.endpoints.insert(0, APIEndpoint(
                    path="/auth/login",
                    method=HTTPMethod.POST,
                    description="User login — returns JWT token",
                    request_body=[
                        APIField(name="email", type=FieldType.EMAIL, required=True),
                        APIField(name="password", type=FieldType.STRING, required=True),
                    ],
                    response_fields=[
                        APIField(name="access_token", type=FieldType.STRING, required=True),
                    ],
                    auth_required=False,
                    roles_allowed=[],
                    db_table="users"
                ))

    # ── HELPERS ────────────────────────────────────────────────────
    def _add(self, layer, severity, message, auto_fixed=False):
        self.issues.append(ValidationIssue(
            layer=layer, severity=severity,
            message=message, auto_fixed=auto_fixed
        ))

    def _create_table_from_endpoint(self, endpoint):
        cols = (
            [DBColumn(name="id", type=FieldType.UUID, primary_key=True, unique=True)] +
            [DBColumn(name=f.name, type=f.type, nullable=not f.required)
             for f in endpoint.request_body] +
            [DBColumn(name="created_at", type=FieldType.DATETIME, default="now()")]
        )
        self.config.db_schema.tables.append(
            DBTable(name=endpoint.db_table, columns=cols)
        )

    def _closest(self, target: str, paths: List[str]) -> str:
        t = set(target.strip("/").split("/"))
        best, score = None, 0
        for p in paths:
            s = len(t & set(p.strip("/").split("/")))
            if s > score:
                best, score = p, s
        return best


def validate_json_structure(raw: str):
    """
    Try to parse JSON, attempt 3-strategy repair if needed.
    Returns (ok, dict, error_message)
    """
    # Strategy 1: direct parse
    try:
        return True, json.loads(raw), ""
    except json.JSONDecodeError:
        pass

    cleaned = raw.strip()

    # Strategy 2: strip markdown fences (```json ... ```)
    if "```" in cleaned:
        parts = cleaned.split("```")
        for part in parts:
            p = part.strip()
            if p.startswith("json"):
                p = p[4:]
            try:
                return True, json.loads(p.strip()), ""
            except Exception:
                pass

    # Strategy 3: extract first { ... } block
    try:
        start = cleaned.index("{")
        end   = cleaned.rindex("}") + 1
        return True, json.loads(cleaned[start:end]), ""
    except Exception as e:
        return False, {}, str(e)


def detect_conflicts(prompt: str, intent) -> List[str]:
    """
    Detect logical conflicts in the user prompt before pipeline runs.
    Returns list of conflict descriptions.
    """
    conflicts = []
    p = prompt.lower()

    # Conflict: free + payments
    if ("free" in p or "no payment" in p or "no cost" in p) and intent.has_payments:
        conflicts.append("Conflict: prompt mentions 'free' but also requires payments")

    # Conflict: all users are admins
    if ("all users" in p and "admin" in p) or ("everyone is admin" in p):
        conflicts.append("Conflict: 'all users are admins' contradicts role-based access control")

    # Conflict: simple + every feature
    if ("simple" in p or "minimal" in p) and len(intent.features) > 8:
        conflicts.append(f"Conflict: prompt says 'simple' but {len(intent.features)} features were extracted — may be overspecified")

    # Conflict: no auth + role-based access
    if not intent.has_auth and len(intent.roles) > 1:
        conflicts.append("Conflict: no auth specified but multiple roles defined")

    # Conflict: no payments + premium features
    if not intent.has_payments and any(
        f.premium_only for f in intent.features
    ):
        conflicts.append("Conflict: premium-only features defined but has_payments=false")

    return conflicts
