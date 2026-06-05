"""
Core Pydantic schemas — the strict contract for every layer.
Every stage produces and consumes these models.
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Literal
from enum import Enum


class HTTPMethod(str, Enum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"

class FieldType(str, Enum):
    STRING = "string"
    INTEGER = "integer"
    FLOAT = "float"
    BOOLEAN = "boolean"
    DATE = "date"
    DATETIME = "datetime"
    EMAIL = "email"
    UUID = "uuid"
    TEXT = "text"
    JSON = "json"

class ComponentType(str, Enum):
    TABLE = "table"
    FORM = "form"
    CHART = "chart"
    CARD = "card"
    LIST = "list"
    MODAL = "modal"
    NAVBAR = "navbar"
    SIDEBAR = "sidebar"
    BUTTON = "button"
    INPUT = "input"
    DASHBOARD = "dashboard"


# ── STAGE 1: INTENT ──────────────────────────────────────

class AppFeature(BaseModel):
    name: str
    description: str
    requires_auth: bool = True
    premium_only: bool = False

class IntentSchema(BaseModel):
    app_name: str
    app_type: str
    description: str
    core_entities: List[str]
    features: List[AppFeature]
    roles: List[str]
    has_payments: bool = False
    has_auth: bool = True
    has_analytics: bool = False
    assumptions: List[str] = []
    clarifications_needed: List[str] = []


# ── STAGE 2: SYSTEM DESIGN ───────────────────────────────

class EntityField(BaseModel):
    name: str
    type: FieldType
    required: bool = True
    unique: bool = False
    default: Optional[Any] = None

class Entity(BaseModel):
    name: str
    fields: List[EntityField]
    relations: List[str] = []

class UserFlow(BaseModel):
    name: str
    steps: List[str]
    roles_allowed: List[str]

class SystemDesignSchema(BaseModel):
    app_name: str
    entities: List[Entity]
    user_flows: List[UserFlow]
    roles: List[str]
    premium_features: List[str] = []
    payment_provider: Optional[str] = None


# ── STAGE 3A: DATABASE ───────────────────────────────────

class DBColumn(BaseModel):
    name: str
    type: FieldType
    primary_key: bool = False
    foreign_key: Optional[str] = None
    nullable: bool = False
    unique: bool = False
    default: Optional[Any] = None

class DBTable(BaseModel):
    name: str
    columns: List[DBColumn]
    indexes: List[str] = []

    def column_names(self) -> List[str]:
        return [c.name for c in self.columns]

class DBSchema(BaseModel):
    tables: List[DBTable]

    def get_table(self, name: str) -> Optional[DBTable]:
        return next((t for t in self.tables if t.name == name), None)


# ── STAGE 3B: API ────────────────────────────────────────

class APIField(BaseModel):
    name: str
    type: FieldType
    required: bool = True

class APIEndpoint(BaseModel):
    path: str
    method: HTTPMethod
    description: str
    request_body: List[APIField] = []
    response_fields: List[APIField] = []
    auth_required: bool = True
    roles_allowed: List[str] = []
    db_table: Optional[str] = None

class APISchema(BaseModel):
    endpoints: List[APIEndpoint]


# ── STAGE 3C: UI ─────────────────────────────────────────

class UIComponent(BaseModel):
    id: str
    type: ComponentType
    label: str
    api_endpoint: Optional[str] = None
    fields: List[str] = []
    roles_visible: List[str] = []

class UIPage(BaseModel):
    name: str
    route: str
    title: str
    components: List[UIComponent]
    auth_required: bool = True
    roles_allowed: List[str] = []

class UISchema(BaseModel):
    pages: List[UIPage]
    navigation: List[Dict[str, str]] = []


# ── STAGE 3D: AUTH ───────────────────────────────────────

class Permission(BaseModel):
    resource: str
    actions: List[str]

class RoleDefinition(BaseModel):
    name: str
    permissions: List[Permission]
    inherits_from: Optional[str] = None

class AuthSchema(BaseModel):
    roles: List[RoleDefinition]
    jwt_enabled: bool = True
    session_duration_hours: int = 24
    premium_gating: List[str] = []


# ── FINAL OUTPUT ─────────────────────────────────────────

class ValidationIssue(BaseModel):
    layer: str
    severity: Literal["error", "warning"]
    message: str
    auto_fixed: bool = False

class AppConfig(BaseModel):
    app_name: str
    version: str = "1.0.0"
    intent: IntentSchema
    system_design: SystemDesignSchema
    db_schema: DBSchema
    api_schema: APISchema
    ui_schema: UISchema
    auth_schema: AuthSchema
    validation_issues: List[ValidationIssue] = []
    assumptions: List[str] = []
    generation_metadata: Dict[str, Any] = {}

    def to_executable_json(self) -> Dict[str, Any]:
        return {
            "app_name": self.app_name,
            "version": self.version,
            "database": self.db_schema.model_dump(),
            "api": self.api_schema.model_dump(),
            "ui": self.ui_schema.model_dump(),
            "auth": self.auth_schema.model_dump(),
        }
