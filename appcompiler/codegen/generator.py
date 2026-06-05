"""
Code Generator — turns AppConfig into runnable file skeletons.
Produces: SQL DDL, Express route stubs, React page skeleton.
"""
from schemas.core import AppConfig, DBTable, APIEndpoint


def _sql_type(t: str) -> str:
    return {
        "uuid": "UUID DEFAULT gen_random_uuid()",
        "string": "VARCHAR(255)",
        "email": "VARCHAR(255)",
        "text": "TEXT",
        "integer": "INTEGER",
        "float": "NUMERIC(10,2)",
        "boolean": "BOOLEAN DEFAULT FALSE",
        "date": "DATE",
        "datetime": "TIMESTAMPTZ",
        "json": "JSONB",
    }.get(t, "TEXT")


def gen_sql(config: AppConfig) -> str:
    lines = ["-- Generated SQL DDL", "-- Enable uuid extension", "CREATE EXTENSION IF NOT EXISTS pgcrypto;", ""]
    for table in config.db_schema.tables:
        lines.append(f"CREATE TABLE IF NOT EXISTS {table.name} (")
        col_lines = []
        for col in table.columns:
            parts = [f"  {col.name}", _sql_type(col.type.value if hasattr(col.type, 'value') else col.type)]
            if col.primary_key:
                parts.append("PRIMARY KEY")
            if col.unique and not col.primary_key:
                parts.append("UNIQUE")
            if not col.nullable and not col.primary_key:
                parts.append("NOT NULL")
            if col.foreign_key:
                ref_table, ref_col = col.foreign_key.split(".")
                parts.append(f"REFERENCES {ref_table}({ref_col})")
            col_lines.append(" ".join(parts))
        lines.append(",\n".join(col_lines))
        lines.append(");\n")
        for idx in (table.indexes or []):
            lines.append(f"CREATE INDEX IF NOT EXISTS idx_{table.name}_{idx} ON {table.name}({idx});")
        lines.append("")
    return "\n".join(lines)


def gen_express(config: AppConfig) -> str:
    lines = [
        "// Generated Express routes",
        "const express = require('express');",
        "const router = express.Router();",
        "const { authenticate, authorize } = require('../middleware/auth');",
        "",
    ]
    for ep in config.api_schema.endpoints:
        method = ep.method.value.lower() if hasattr(ep.method, 'value') else ep.method.lower()
        path = ep.path
        auth_chain = ""
        if ep.auth_required:
            if ep.roles_allowed:
                roles_str = ", ".join(f'"{r}"' for r in ep.roles_allowed)
                auth_chain = f"authenticate, authorize([{roles_str}]), "
            else:
                auth_chain = "authenticate, "
        body_fields = ", ".join(f.name for f in (ep.request_body or []) if f.required)
        lines.append(f"// {ep.description}")
        lines.append(f"router.{method}('{path}', {auth_chain}async (req, res) => {{")
        if body_fields:
            lines.append(f"  const {{ {body_fields} }} = req.body;")
        lines.append(f"  // TODO: implement {ep.description}")
        lines.append("  res.json({ success: true });")
        lines.append("});\n")
    lines.append("module.exports = router;")
    return "\n".join(lines)


def gen_react(config: AppConfig) -> str:
    pages = config.ui_schema.pages or []
    nav_items = config.ui_schema.navigation or []

    nav_links = "\n      ".join(
        f'<a href="{n.route}" className="nav-link">{n.label}</a>'
        for n in nav_items
    )

    page_components = []
    for page in pages:
        comps = "\n        ".join(
            f'<div className="component" data-type="{c.type}">{c.label}</div>'
            for c in (page.components or [])
        )
        page_components.append(
            f"""
function {page.name.replace(' ', '')}Page() {{
  return (
    <div className="page">
      <h1>{page.title}</h1>
      {comps}
    </div>
  );
}}"""
        )

    first_route = pages[0].route if pages else "/"
    first_page = pages[0].name.replace(' ', '') if pages else "Home"

    route_cases = "\n      ".join(
        f'case "{p.route}": return <{p.name.replace(" ", "")}Page />;'
        for p in pages
    )

    return f"""// Generated React App — {config.app_name}
import React, {{ useState }} from 'react';

{''.join(page_components)}

export default function App() {{
  const [route, setRoute] = useState('{first_route}');
  return (
    <div>
      <nav>
        {nav_links}
      </nav>
      {{(() => {{
        switch(route) {{
          {route_cases}
          default: return <{first_page}Page />;
        }}
      }})()}}
    </div>
  );
}}
"""


def generate_all(config: AppConfig) -> dict:
    """Return all generated file skeletons."""
    try:
        sql = gen_sql(config)
    except Exception as e:
        sql = f"-- SQL generation error: {e}"
    try:
        express = gen_express(config)
    except Exception as e:
        express = f"// Express generation error: {e}"
    try:
        react = gen_react(config)
    except Exception as e:
        react = f"// React generation error: {e}"
    return {
        "schema.sql": sql,
        "routes.js": express,
        "App.jsx": react,
    }
