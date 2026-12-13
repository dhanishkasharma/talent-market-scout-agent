"""Interactive CLI runner for executing Talent Market Scout runs without the web UI."""

import argparse
import json
from pathlib import Path
import sys

# Ensure backend/ is importable when running directly
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.request import HiringRequest
from app.services.runner import ScoutRunner


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Talent Market Scout Agent from the command line.")
    parser.add_argument("--role", required=True, help="Target job role (e.g., 'Data Analyst' or 'Engineer')")
    parser.add_argument("--location", required=True, help="Target location (e.g., 'Bangalore' or 'Texas')")
    parser.add_argument("--seniority", default=None, help="Optional seniority level")
    parser.add_argument("--work-mode", default=None, choices=["remote", "onsite", "hybrid", "any"], help="Optional work mode")
    parser.add_argument("--currency", default=None, help="Target 3-letter currency code (e.g., USD, INR)")
    parser.add_argument("--approve-plan", action="store_true", help="Enable optional second HITL search-plan pause")
    parser.add_argument("--out-dir", default=None, help="Optional directory to write brief.json, brief.md, and run_meta.json")
    args = parser.parse_args()

    runner = ScoutRunner()
    req = HiringRequest(
        role=args.role,
        location=args.location,
        seniority=args.seniority,
        work_mode=args.work_mode,
        currency=args.currency,
        enable_plan_approval=args.approve_plan,
    )

    print(f"\nStarting Talent Market Scout for '{req.role}' in '{req.location}'...")
    result = runner.start_run(req)
    thread_id = result["thread_id"]

    while result["status"] == "interrupted":
        payload = result["interrupt_payload"] or {}
        ptype = payload.get("type")
        print(f"\n[PAUSED - thread_id={thread_id}] ({ptype})")

        if ptype == "clarification":
            answers: dict[str, str] = {}
            for idx, q in enumerate(payload.get("questions", []), start=1):
                print(f"  Q{idx}: {q}")
                answers[q] = input("  Your answer: ").strip()
            result = runner.resume_run(thread_id, answers)
        elif ptype == "plan_approval":
            print("Proposed Search Plan:")
            print(json.dumps(payload.get("search_plan", {}), indent=2))
            resp = input("Approve plan as-is? [Y/n]: ").strip().lower()
            if resp in ("", "y", "yes"):
                result = runner.resume_run(thread_id, {"approved": True})
            else:
                new_titles = input("Comma-separated title variants (blank to keep): ").strip()
                new_loc = input("Location override (blank to keep): ").strip()
                edits = {}
                if new_titles:
                    edits["title_variants"] = [t.strip() for t in new_titles.split(",") if t.strip()]
                if new_loc:
                    edits["location"] = new_loc
                result = runner.resume_run(thread_id, {"approved": True, "search_plan": edits})
        else:
            raw_input_val = input("Provide resume payload: ").strip()
            result = runner.resume_run(thread_id, raw_input_val)

    print("\n" + "=" * 70)
    print(result.get("brief_markdown") or "No Markdown brief produced.")
    print("=" * 70)

    if args.out_dir:
        out_path = Path(args.out_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        (out_path / "brief.json").write_text(json.dumps(result["market_brief"], indent=2), encoding="utf-8")
        (out_path / "brief.md").write_text(result["brief_markdown"] or "", encoding="utf-8")
        meta = {
            "thread_id": thread_id,
            "request": req.model_dump(),
            "retry_count": result["retry_count"],
            "postings_count": result["postings_count"],
            "metrics": result["metrics"],
            "run_notes": result["run_notes"],
            "error_log": result["error_log"],
        }
        (out_path / "run_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        print(f"\nSaved outputs to {out_path}")


if __name__ == "__main__":
    main()
