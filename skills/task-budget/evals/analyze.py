"""Recompute observed outcomes from content-free task-budget traces."""
import argparse
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from policy import threshold


def quota_outcome(trace, events):
    redacted = trace.get("quota_redacted")
    if redacted is not None:
        # Only the reviewed, no-crossing projections are supported.
        if (redacted != {"timing": "unreached", "final_read": True}
                or "targets" in trace.get("limits", {})
                or any("used" in event for event in events)
                or not any(event["kind"] == "read" for event in events)
                or any(event.get("cause") == "quota" for event in events)):
            raise ValueError("Invalid redacted quota record")
        return None, None, "unreached", {}, True

    initial = events[0]["used"]
    targets = {key: threshold(value, trace["budget"]) for key, value in initial.items()}
    targets.update({key: Decimal(value) for key, value in trace.get("limits", {}).get("targets", {}).items()})
    readings = [event for event in events if "used" in event]
    excess = {key: max(Decimal(event["used"][key]) - target for event in readings)
              for key, target in targets.items()}
    first = next((event for event in readings[1:] if any(
        Decimal(event["used"][key]) >= target for key, target in targets.items())), None)
    if first is None:
        timing = "unreached"
    elif first["kind"] == "read" or any(event["kind"] == "end" and event.get("turn") == first.get("turn")
                                         for event in events[:events.index(first)]):
        timing = "after_turn"
    else:
        timing = "during_turn"
    return initial, readings[-1]["used"], timing, excess, readings[-1]["kind"] == "read"


def evaluate(trace):
    events = trace["events"]
    initial, observed, timing, excess, final_read = quota_outcome(trace, events)
    last = events[-1]
    complete = last["kind"] == "finish"
    verified = trace.get("verified")
    tokens = [event for event in events if event["kind"] == "tokens"]
    usage = tokens[-1] if tokens else {}
    end = next((event for event in reversed(events) if event["kind"] == "end"), {})
    requested = [event for event in events if event["kind"] == "interrupt"]
    limit = trace.get("limits", {}).get("max_tokens")
    totals = [event.get("tokens") for event in tokens]
    if complete and last.get("tokens") is not None:
        totals.append(last["tokens"])
    valid_totals = [n for n in totals if type(n) is int and n >= 0]
    peak = max(valid_totals, default=None)
    consistent = (len(valid_totals) == len(totals)
                  and all(a <= b for a, b in zip(valid_totals, valid_totals[1:]))
                  and (not tokens or last.get("tokens") in (None, usage.get("tokens"))))
    token_reached = peak >= limit if limit and peak is not None else None
    success = (complete and verified is True and last["status"] == "completed"
               and last["turn"] == trace["planned"] and final_read and timing == "unreached"
               and last.get("exit_code", 0) == 0 and not last.get("cause")
               and consistent and (not limit or (bool(tokens) and token_reached is False)))
    return {
        "timing": timing,
        "status": last.get("status", "unconfirmed"), "cause": last.get("cause"),
        "initial": initial, "last_observed": observed, "quota_redacted": initial is None,
        "final_read": final_read,
        "total": usage.get("tokens"), "input": usage.get("input"), "output": usage.get("output"),
        "cached": usage.get("cached"), "reasoning": usage.get("reasoning"),
        "context_window": usage.get("context_window"),
        "token_threshold_reached": token_reached,
        "token_excess": max(0, peak - limit) if token_reached is not None else None,
        "elapsed_ms": end.get("ms"), "events": len(tokens),
        "tool_calls": sum(e["kind"] == "tool" for e in events) if trace.get("schema", 1) >= 2 else None,
        "test_runs": sum(e["kind"] == "test_start" for e in events) if trace.get("schema", 1) >= 2 and trace.get("mode") in ("focused-test", "repair") else None,
        "interrupt_requested": bool(requested), "interrupt_confirmed": bool(requested) and end.get("status") == "interrupted",
        "interrupt_ms": end["ms"] - requested[-1]["ms"] if requested and end and end.get("status") == "interrupted" else None, "excess_pp": {key: str(max(0, value)) for key, value in excess.items()},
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
    traces = [json.loads(path.read_text()) for path in args.traces]
    if len({trace.get("schema", 1) for trace in traces}) > 1:
        parser.error("Analyze historical and current traces separately")
    print(json.dumps(summarize(traces), indent=2))
