"""Recompute observed outcomes from content-free task-budget traces."""
import argparse
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from policy import threshold


def evaluate(trace):
    events = trace["events"]
    initial = events[0]["used"]
    targets = {key: threshold(value, trace["budget"]) for key, value in initial.items()}
    readings = [event for event in events if "used" in event]
    excess = {key: max(Decimal(event["used"][key]) - target for event in readings)
              for key, target in targets.items()}
    first = next((event for event in readings[1:] if any(
        Decimal(event["used"][key]) >= target for key, target in targets.items())), None)
    if first is None:
        timing = "unreached"
    elif first["kind"] == "read":
        timing = "after_turn"
    else:
        timing = "during_turn"
    last = events[-1]
    complete = last["kind"] == "finish"
    verified = trace.get("verified")
    success = (complete and verified is True and last["status"] == "completed"
               and last["turn"] == trace["planned"] and max(excess.values()) <= 0)
    return {
        "timing": timing, "excess_pp": {key: str(max(0, value)) for key, value in excess.items()},
        "complete": complete, "verified": verified, "success": success,
        "notifications": sum(event["kind"] == "quota" for event in events),
        "interrupts": sum(event["kind"] == "interrupt" and event["cause"] == "quota" for event in events),
        "confirmed": any(event["kind"] == "interrupt" and event["cause"] == "quota"
                         for event in events) and last.get("status") == "interrupted",
    }


def summarize(traces):
    results = [evaluate(trace) for trace in traces]
    timing = Counter(result["timing"] for result in results)
    return {
        "runs": len(results), "threshold_reached": timing["during_turn"] + timing["after_turn"],
        "first_seen_during_turn": timing["during_turn"], "first_seen_after_turn": timing["after_turn"],
        "quota_interrupts_requested": sum(result["interrupts"] for result in results),
        "quota_interrupts_confirmed": sum(result["confirmed"] for result in results),
        "overshoots": sum(any(Decimal(v) > 0 for v in result["excess_pp"].values()) for result in results),
        "verified_within_budget": sum(result["success"] for result in results),
        "unverified": sum(result["verified"] is None for result in results),
        "incomplete_traces": sum(not result["complete"] for result in results),
        "per_run": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("traces", type=Path, nargs="*")
    parser.add_argument("--historical", action="store_true")
    args = parser.parse_args()
    if args.historical:
        if args.traces:
            parser.error("Use --historical alone")
        args.traces = sorted(Path(__file__).with_name("results").glob("*.json"))
    if not args.traces:
        parser.error("Select traces or --historical")
    print(json.dumps(summarize([json.loads(path.read_text()) for path in args.traces]), indent=2))
