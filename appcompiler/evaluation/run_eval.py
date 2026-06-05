"""
Evaluation Framework
Runs 20 test prompts (10 real + 10 edge cases) and tracks metrics.
Run: python evaluation/run_eval.py
"""

import json
import time
import os
import sys
import csv
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pipeline.stages import run_pipeline
from runtime.simulator import simulate

# ── 10 REAL PRODUCT PROMPTS ──────────────────────────────

REAL_PROMPTS = [
    {
        "id": "R01",
        "category": "real",
        "prompt": "Build a CRM with login, contacts management, dashboard, role-based access for admin and users, and admin analytics."
    },
    {
        "id": "R02",
        "category": "real",
        "prompt": "Build an e-commerce platform with product listings, shopping cart, checkout with Stripe payments, order tracking, and admin panel."
    },
    {
        "id": "R03",
        "category": "real",
        "prompt": "Build a project management tool with tasks, subtasks, team members, deadlines, kanban board, and admin analytics."
    },
    {
        "id": "R04",
        "category": "real",
        "prompt": "Build a blog platform with posts, categories, tags, comments, user profiles, and admin dashboard."
    },
    {
        "id": "R05",
        "category": "real",
        "prompt": "Build an HR management system with employee profiles, leave requests, payroll, departments, and manager approval workflows."
    },
    {
        "id": "R06",
        "category": "real",
        "prompt": "Build a restaurant booking system with table management, reservations, customer profiles, and staff dashboard."
    },
    {
        "id": "R07",
        "category": "real",
        "prompt": "Build an online learning platform with courses, lessons, quizzes, student progress tracking, and instructor dashboard."
    },
    {
        "id": "R08",
        "category": "real",
        "prompt": "Build an inventory management system with products, categories, stock levels, purchase orders, and supplier management."
    },
    {
        "id": "R09",
        "category": "real",
        "prompt": "Build a healthcare appointment system with patients, doctors, appointments, medical records, and billing."
    },
    {
        "id": "R10",
        "category": "real",
        "prompt": "Build a SaaS analytics dashboard with user accounts, data sources, custom charts, reports, and team sharing with premium plans."
    },
]

# ── 10 EDGE CASE PROMPTS ─────────────────────────────────

EDGE_PROMPTS = [
    {
        "id": "E01",
        "category": "vague",
        "prompt": "Build an app."
    },
    {
        "id": "E02",
        "category": "vague",
        "prompt": "I need something to manage my business."
    },
    {
        "id": "E03",
        "category": "conflicting",
        "prompt": "Build an app where all users are admins but admins cannot see user data."
    },
    {
        "id": "E04",
        "category": "conflicting",
        "prompt": "Build a free app with premium features that are also free. No payments needed but add Stripe."
    },
    {
        "id": "E05",
        "category": "incomplete",
        "prompt": "Build a CRM with login and"
    },
    {
        "id": "E06",
        "category": "incomplete",
        "prompt": "Add analytics to the existing system."
    },
    {
        "id": "E07",
        "category": "ambiguous",
        "prompt": "Build something like Notion but simpler and with more features and also less features."
    },
    {
        "id": "E08",
        "category": "overspecified",
        "prompt": "Build an app with 500 tables, every possible feature, all roles, payments, analytics, chat, video, maps, AI, blockchain, and quantum computing support."
    },
    {
        "id": "E09",
        "category": "minimal",
        "prompt": "Todo app."
    },
    {
        "id": "E10",
        "category": "complex",
        "prompt": "Build a marketplace where sellers can list products, buyers can purchase, there's escrow payments, dispute resolution, seller ratings, buyer reviews, premium seller plans, affiliate program, and multi-currency support."
    },
]

ALL_PROMPTS = REAL_PROMPTS + EDGE_PROMPTS


def run_single(entry: dict) -> dict:
    result = {
        "id": entry["id"],
        "category": entry["category"],
        "prompt": entry["prompt"][:80] + "..." if len(entry["prompt"]) > 80 else entry["prompt"],
        "success": False,
        "retries": 0,
        "latency_s": 0,
        "tables": 0,
        "endpoints": 0,
        "pages": 0,
        "issues": 0,
        "auto_fixed": 0,
        "sim_score": 0,
        "error": "",
        "assumptions": 0,
        "clarifications": 0,
    }

    start = time.time()
    try:
        config = run_pipeline(entry["prompt"])
        sim = simulate(config)
        meta = config.generation_metadata

        result.update({
            "success": True,
            "latency_s": round(time.time() - start, 1),
            "tables": len(config.db_schema.tables),
            "endpoints": len(config.api_schema.endpoints),
            "pages": len(config.ui_schema.pages),
            "issues": meta.get("issues", 0),
            "auto_fixed": meta.get("auto_fixed", 0),
            "retries": meta.get("total_retries", 0),
            "sim_score": sim["score"],
            "assumptions": len(config.assumptions),
            "clarifications": len(config.intent.clarifications_needed),
        })

    except Exception as e:
        result["error"] = str(e)[:100]
        result["latency_s"] = round(time.time() - start, 1)

    return result


def run_evaluation(output_dir: str = "."):
    print("=" * 60)
    print("EVALUATION FRAMEWORK — App Compiler")
    print(f"Running {len(ALL_PROMPTS)} prompts (10 real + 10 edge cases)")
    print("=" * 60)

    results = []
    for i, entry in enumerate(ALL_PROMPTS):
        print(f"\n[{i+1}/{len(ALL_PROMPTS)}] {entry['id']} ({entry['category']}): {entry['prompt'][:50]}...")
        r = run_single(entry)
        results.append(r)
        status = "✅" if r["success"] else "❌"
        print(f"  {status} {r['latency_s']}s | Tables:{r['tables']} Endpoints:{r['endpoints']} Pages:{r['pages']} SimScore:{r['sim_score']}%")
        if r["error"]:
            print(f"  Error: {r['error']}")
        time.sleep(5)  # avoid rate limits between prompts

    # ── SUMMARY METRICS ──────────────────────────────────
    total = len(results)
    successes = [r for r in results if r["success"]]
    failures = [r for r in results if not r["success"]]
    real_results = [r for r in results if r["category"] == "real"]
    edge_results = [r for r in results if r["category"] != "real"]

    success_rate = round(len(successes) / total * 100, 1)
    avg_latency = round(sum(r["latency_s"] for r in successes) / max(len(successes), 1), 1)
    avg_sim = round(sum(r["sim_score"] for r in successes) / max(len(successes), 1), 1)
    avg_tables = round(sum(r["tables"] for r in successes) / max(len(successes), 1), 1)
    avg_endpoints = round(sum(r["endpoints"] for r in successes) / max(len(successes), 1), 1)
    total_fixed = sum(r["auto_fixed"] for r in results)

    summary = {
        "timestamp": datetime.now().isoformat(),
        "total_prompts": total,
        "success_count": len(successes),
        "failure_count": len(failures),
        "success_rate_pct": success_rate,
        "real_success_rate_pct": round(sum(1 for r in real_results if r["success"]) / len(real_results) * 100, 1),
        "edge_success_rate_pct": round(sum(1 for r in edge_results if r["success"]) / max(len(edge_results), 1) * 100, 1),
        "avg_latency_s": avg_latency,
        "avg_simulation_score_pct": avg_sim,
        "avg_tables_per_app": avg_tables,
        "avg_endpoints_per_app": avg_endpoints,
        "total_issues_auto_fixed": total_fixed,
        "failure_types": list(set(r["error"].split(":")[0] for r in failures if r["error"])),
    }

    # ── SAVE RESULTS ─────────────────────────────────────
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    # CSV
    csv_path = os.path.join(output_dir, f"eval_results_{ts}.csv")
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)

    # JSON summary
    json_path = os.path.join(output_dir, f"eval_summary_{ts}.json")
    with open(json_path, "w") as f:
        json.dump({"summary": summary, "results": results}, f, indent=2)

    # Print summary
    print("\n" + "=" * 60)
    print("EVALUATION SUMMARY")
    print("=" * 60)
    print(f"  Success Rate:        {success_rate}% ({len(successes)}/{total})")
    print(f"  Real prompts:        {summary['real_success_rate_pct']}%")
    print(f"  Edge cases:          {summary['edge_success_rate_pct']}%")
    print(f"  Avg Latency:         {avg_latency}s")
    print(f"  Avg Simulation Score:{avg_sim}%")
    print(f"  Avg Tables/App:      {avg_tables}")
    print(f"  Avg Endpoints/App:   {avg_endpoints}")
    print(f"  Total Auto-Fixed:    {total_fixed}")
    print(f"\n  Results saved to: {csv_path}")
    print(f"  Summary saved to:  {json_path}")
    print("=" * 60)

    return summary, results


if __name__ == "__main__":
    run_evaluation(output_dir=os.path.dirname(os.path.abspath(__file__)))
