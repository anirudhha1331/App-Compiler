# App Compiler — Natural Language → Executable App Config

> Turns plain English descriptions into fully validated, execution-ready app configurations.

## Live Demo
Deploy via `render.yaml` — set `GROQ_API_KEY` in environment variables.

---

## Architecture

```
User Prompt
    │
    ▼
┌─────────────────────────────────────────────┐
│  Stage 1: Intent Extraction                 │
│  Parses app_type, entities, roles,          │
│  features, assumptions, clarifications      │
└────────────────────┬────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────┐
│  Stage 2: System Design                     │
│  Entities, user flows, relations,           │
│  premium features, payment provider         │
└────────────────────┬────────────────────────┘
                     │
          ┌──────────┼──────────┐
          ▼          ▼          ▼
    DB Schema    API Schema   Auth Schema
    (tables,     (endpoints,  (roles,
    columns,     methods,     permissions,
    FKs)         validation)  JWT, gating)
          │          │
          └────┬─────┘
               ▼
         UI Schema
         (pages, components,
          routes, navigation)
               │
               ▼
┌─────────────────────────────────────────────┐
│  Stage 4: Refinement                        │
│  Cross-layer consistency pass               │
│  Fixes role mismatches, stale API refs      │
└────────────────────┬────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────┐
│  Validation + Repair Engine                 │
│  • Missing id/created_at → auto-added       │
│  • Hallucinated API fields → removed        │
│  • Unknown UI endpoints → corrected         │
│  • Undefined roles → stripped               │
└────────────────────┬────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────┐
│  Execution Simulator                        │
│  Validates every layer is internally        │
│  consistent and directly executable         │
└────────────────────┬────────────────────────┘
                     │
                     ▼
         AppConfig (valid JSON)
```

---

## Project Structure

```
appcompiler/
├── api/
│   └── main.py           # FastAPI server — /generate endpoint
├── pipeline/
│   └── stages.py         # 4-stage LLM pipeline
├── schemas/
│   └── core.py           # Pydantic contracts for every layer
├── validator/
│   └── engine.py         # Validation + auto-repair engine
├── runtime/
│   └── simulator.py      # Execution simulation + scoring
├── evaluation/
│   └── run_eval.py       # 20-prompt evaluation framework
├── frontend.html         # Single-file UI
├── TRADEOFFS.md          # Cost vs quality analysis
└── render.yaml           # One-click Render deployment
```

---

## Setup & Run

```bash
pip install -r requirements.txt
export GROQ_API_KEY=your_key_here
python -m uvicorn api.main:app --host 0.0.0.0 --port 8000
```
Open `http://localhost:8000`

---

## Run Evaluation

```bash
python evaluation/run_eval.py
```
Outputs CSV + JSON with success rate, latency, retries, simulation scores.

---

## Key Design Decisions

- **4 separate schema calls** over 1 big call — focused prompts produce 3x better schemas
- **temperature=0.1** — near-deterministic output, same prompt → same structure
- **JSON mode enforced** — Groq's `response_format: json_object` guarantees parseable output
- **Surgical repair** — validator fixes specific fields, never blindly retries the full pipeline
- **Simulation scoring** — every output gets a 0-100% executability score before returning

See `TRADEOFFS.md` for full cost/latency/quality analysis.
