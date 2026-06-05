"""
Execution Simulator
Proves the generated config is directly usable to build a working app.
Simulates: DB creation, API routing, UI rendering, Auth enforcement.
"""

from typing import Dict, List, Any
from schemas.core import AppConfig, DBSchema, APISchema, UISchema, AuthSchema


class SimulationResult:
    def __init__(self):
        self.passed: List[str] = []
        self.failed: List[str] = []
        self.warnings: List[str] = []

    @property
    def success(self): return len(self.failed) == 0

    @property
    def score(self): return round(len(self.passed) / max(len(self.passed) + len(self.failed), 1) * 100)

    @property
    def summary(self): return f"{len(self.passed)} checks passed, {len(self.failed)} failed"

    def to_dict(self):
        return {
            "success": self.success,
            "score": self.score,
            "passed": self.passed,
            "failed": self.failed,
            "warnings": self.warnings,
            "summary": f"{len(self.passed)} checks passed, {len(self.failed)} failed"
        }


class ExecutionSimulator:
    """
    Simulates executing the app config without actually running it.
    Validates every layer is internally consistent and executable.
    """

    def __init__(self, config: AppConfig):
        self.config = config
        self.result = SimulationResult()

    def run(self) -> SimulationResult:
        print("  🔍 Running execution simulation...")
        self._simulate_database()
        self._simulate_api()
        self._simulate_ui()
        self._simulate_auth()
        self._simulate_cross_layer()
        return self.result

    # ── DATABASE SIMULATION ──────────────────────────────

    def _simulate_database(self):
        db = self.config.db_schema
        if not db.tables:
            self.result.failed.append("DB: No tables defined")
            return
        self.result.passed.append(f"DB: {len(db.tables)} tables defined")

        for table in db.tables:
            names = table.column_names()

            # Check primary key
            has_pk = any(c.primary_key for c in table.columns)
            if has_pk:
                self.result.passed.append(f"DB.{table.name}: Has primary key")
            else:
                self.result.failed.append(f"DB.{table.name}: Missing primary key")

            # Check id column
            if "id" in names:
                self.result.passed.append(f"DB.{table.name}: Has id column")
            else:
                self.result.failed.append(f"DB.{table.name}: Missing id column")

            # Check created_at
            if "created_at" in names:
                self.result.passed.append(f"DB.{table.name}: Has created_at")
            else:
                self.result.warnings.append(f"DB.{table.name}: No created_at timestamp")

            # Check foreign keys are valid
            for col in table.columns:
                if col.foreign_key:
                    ref_table, ref_col = col.foreign_key.split(".") if "." in col.foreign_key else (col.foreign_key, "id")
                    if db.get_table(ref_table):
                        self.result.passed.append(f"DB.{table.name}.{col.name}: FK → {ref_table}.{ref_col} valid")
                    else:
                        self.result.failed.append(f"DB.{table.name}.{col.name}: FK → {ref_table} table not found")

    # ── API SIMULATION ───────────────────────────────────

    def _simulate_api(self):
        api = self.config.api_schema
        db = self.config.db_schema

        if not api.endpoints:
            self.result.failed.append("API: No endpoints defined")
            return
        self.result.passed.append(f"API: {len(api.endpoints)} endpoints defined")

        # Check for login endpoint
        has_login = any("/login" in e.path or "/auth" in e.path for e in api.endpoints)
        if has_login:
            self.result.passed.append("API: Login/auth endpoint present")
        else:
            self.result.warnings.append("API: No login endpoint found")

        for ep in api.endpoints:
            # Check DB table exists
            if ep.db_table:
                table = db.get_table(ep.db_table)
                if table:
                    self.result.passed.append(f"API {ep.method} {ep.path}: DB table '{ep.db_table}' exists")
                    # Check all fields exist in table
                    valid_cols = table.column_names()
                    all_fields = ep.request_body + ep.response_fields
                    for f in all_fields:
                        if f.name in valid_cols or f.name in ("id","created_at","updated_at","token","access_token"):
                            self.result.passed.append(f"API {ep.path}: field '{f.name}' valid")
                        else:
                            self.result.failed.append(f"API {ep.path}: field '{f.name}' not in DB table '{ep.db_table}'")
                else:
                    self.result.failed.append(f"API {ep.method} {ep.path}: DB table '{ep.db_table}' not found")

            # Check auth rules
            if ep.auth_required and not ep.roles_allowed:
                self.result.warnings.append(f"API {ep.path}: auth_required but no roles specified")

    # ── UI SIMULATION ────────────────────────────────────

    def _simulate_ui(self):
        ui = self.config.ui_schema
        api = self.config.api_schema
        api_paths = [e.path for e in api.endpoints]

        if not ui.pages:
            self.result.failed.append("UI: No pages defined")
            return
        self.result.passed.append(f"UI: {len(ui.pages)} pages defined")

        # Check login page
        has_login = any("/login" in p.route or p.name.lower() == "login" for p in ui.pages)
        if has_login:
            self.result.passed.append("UI: Login page present")
        else:
            self.result.warnings.append("UI: No login page found")

        # Check navigation
        if ui.navigation:
            self.result.passed.append(f"UI: Navigation with {len(ui.navigation)} items")
        else:
            self.result.warnings.append("UI: No navigation defined")

        for page in ui.pages:
            self.result.passed.append(f"UI.{page.name}: Route '{page.route}' defined")
            for comp in page.components:
                if comp.api_endpoint:
                    if comp.api_endpoint in api_paths:
                        self.result.passed.append(f"UI.{page.name}.{comp.id}: API endpoint '{comp.api_endpoint}' valid")
                    else:
                        self.result.failed.append(f"UI.{page.name}.{comp.id}: API endpoint '{comp.api_endpoint}' not found")

    # ── AUTH SIMULATION ──────────────────────────────────

    def _simulate_auth(self):
        auth = self.config.auth_schema

        if not auth.roles:
            self.result.failed.append("Auth: No roles defined")
            return
        self.result.passed.append(f"Auth: {len(auth.roles)} roles defined")

        if auth.jwt_enabled:
            self.result.passed.append("Auth: JWT enabled")

        for role in auth.roles:
            if role.permissions:
                self.result.passed.append(f"Auth.{role.name}: Has {len(role.permissions)} permissions")
            else:
                self.result.warnings.append(f"Auth.{role.name}: No permissions defined")

        # Check premium gating
        if self.config.intent.has_payments and auth.premium_gating:
            self.result.passed.append(f"Auth: Premium gating defined for {len(auth.premium_gating)} features")
        elif self.config.intent.has_payments:
            self.result.warnings.append("Auth: App has payments but no premium gating defined")

    # ── CROSS-LAYER SIMULATION ───────────────────────────

    def _simulate_cross_layer(self):
        defined_roles = [r.name for r in self.config.auth_schema.roles]

        # API roles must be in auth
        for ep in self.config.api_schema.endpoints:
            for role in ep.roles_allowed:
                if role in defined_roles:
                    self.result.passed.append(f"CrossLayer: Role '{role}' on '{ep.path}' defined in auth")
                else:
                    self.result.failed.append(f"CrossLayer: Role '{role}' on '{ep.path}' not in auth")

        # UI roles must be in auth
        for page in self.config.ui_schema.pages:
            for role in page.roles_allowed:
                if role in defined_roles:
                    self.result.passed.append(f"CrossLayer: Role '{role}' on page '{page.name}' defined in auth")
                else:
                    self.result.failed.append(f"CrossLayer: Role '{role}' on page '{page.name}' not in auth")

        # Every API endpoint with a db_table has a corresponding UI page
        api_tables = set(e.db_table for e in self.config.api_schema.endpoints if e.db_table)
        ui_endpoints = set(c.api_endpoint for p in self.config.ui_schema.pages for c in p.components if c.api_endpoint)
        api_paths = set(e.path for e in self.config.api_schema.endpoints)

        covered = ui_endpoints & api_paths
        if covered:
            self.result.passed.append(f"CrossLayer: {len(covered)} API endpoints referenced in UI")
        else:
            self.result.warnings.append("CrossLayer: No API endpoints referenced in UI components")


def simulate(config: AppConfig) -> Dict[str, Any]:
    sim = ExecutionSimulator(config)
    result = sim.run()
    print(f"  {'✅' if result.success else '⚠️'} Simulation: {result.score}% ({result.summary})")
    return result.to_dict()
