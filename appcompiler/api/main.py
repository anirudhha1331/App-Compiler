"""
FastAPI Backend
"""

import json
import sys
import os

# Always resolve relative to THIS file's location
THIS_FILE = os.path.abspath(__file__)
API_DIR   = os.path.dirname(THIS_FILE)
ROOT_DIR  = os.path.dirname(API_DIR)

sys.path.insert(0, ROOT_DIR)

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel
from pipeline.stages import run_pipeline
from runtime.simulator import simulate
from codegen.generator import generate_all

app = FastAPI(title="App Compiler API", version="1.0.0")

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

FRONTEND = os.path.join(ROOT_DIR, "frontend.html")

class GenerateRequest(BaseModel):
    prompt: str

@app.get("/", response_class=HTMLResponse)
def root():
    if os.path.exists(FRONTEND):
        with open(FRONTEND, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content=f"<h1>App Compiler running</h1><p>frontend.html not found at: {FRONTEND}</p>")

@app.post("/generate")
def generate(req: GenerateRequest):
    if not req.prompt or len(req.prompt.strip()) < 5:
        raise HTTPException(400, "Prompt too short")
    try:
        config = run_pipeline(req.prompt)
        try:
            sim_result = simulate(config)
        except Exception as sim_err:
            sim_result = {"success": False, "score": 0, "passed": [], "failed": [str(sim_err)], "warnings": [], "summary": f"Simulation error: {sim_err}"}
        return {
            "success": True,
            "app_name": config.app_name,
            "config": json.loads(config.model_dump_json()),
            "executable_config": config.to_executable_json(),
            "generated_files": generate_all(config),
            "simulation": sim_result,
            "validation_issues": [i.model_dump() for i in config.validation_issues],
            "assumptions": config.assumptions,
            "clarifications_needed": config.intent.clarifications_needed,
            "conflicts_detected": config.generation_metadata.get("conflicts", []),
            "metadata": config.generation_metadata
        }
    except Exception as e:
        raise HTTPException(500, f"Pipeline error: {str(e)}")

@app.get("/health")
def health():
    return {"status": "ok", "model": "llama-3.3-70b-versatile", "provider": "groq"}


class RefineRequest(BaseModel):
    original_prompt: str
    modification: str

@app.post("/refine")
def refine(req: RefineRequest):
    """Handle mid-way requirement changes by merging original + modification."""
    if not req.modification or len(req.modification.strip()) < 3:
        raise HTTPException(400, "Modification too short")
    combined = f"{req.original_prompt.strip()}. Additional requirement: {req.modification.strip()}"
    try:
        config = run_pipeline(combined)
        try:
            sim_result = simulate(config)
        except Exception as sim_err:
            sim_result = {"success": False, "score": 0, "passed": [], "failed": [str(sim_err)], "warnings": [], "summary": f"Simulation error: {sim_err}"}
        return {
            "success": True,
            "app_name": config.app_name,
            "combined_prompt": combined,
            "config": json.loads(config.model_dump_json()),
            "executable_config": config.to_executable_json(),
            "generated_files": generate_all(config),
            "simulation": sim_result,
            "validation_issues": [i.model_dump() for i in config.validation_issues],
            "assumptions": config.assumptions,
            "clarifications_needed": config.intent.clarifications_needed,
            "conflicts_detected": config.generation_metadata.get("conflicts", []),
            "metadata": config.generation_metadata
        }
    except Exception as e:
        raise HTTPException(500, f"Refinement error: {str(e)}")
