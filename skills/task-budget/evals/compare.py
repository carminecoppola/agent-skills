"""Compare current benchmark folders. Never edit traces or pool different controllers."""
import argparse
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import median

from analyze import evaluate


def distribution(values):
    sample = sorted(value for value in values if value is not None)
    if not sample:
        return None
    return {"n": len(sample), "median": median(sample), "min": sample[0], "max": sample[-1],
            "median_absolute_deviation": median(abs(x - median(sample)) for x in sample)}


def read_run(folder):
    meta = json.loads((folder / "run.json").read_text())
    path = folder / "metrics.json"
    if not path.exists():
        return meta, {"status": "missing_trace", "success": False, "verified": meta.get("verified")}
    trace = json.loads(path.read_text())
    if trace["schema"] != 2 or trace["model"] != meta["model_requested"]:
        raise ValueError("Incompatible trace or model")
    trace["verified"] = meta.get("verified")
    result = evaluate(trace)
    result["preflight_ns"] = trace["preflight_ns"]
    result["limits"] = trace["limits"]
    result["success"] = result["success"] and meta.get("exit_code") == 0
    return meta, result


def compare(runs):
    groups = defaultdict(list)
    pairs = defaultdict(dict)
    observations = []
    versions = set()
    for meta, result in runs:
        versions.add(json.dumps([meta["controller_sha256"], meta["cli"], meta["os"],
                                 meta["model_requested"], meta["python"]], sort_keys=True))
        case, arm, repeat = meta["case"], meta["arm"], meta["repeat"]
        group = groups[case, arm]
        group.append(result)
        if arm in pairs[case, repeat]:
            raise ValueError("Duplicate arm in paired comparison")
        pairs[case, repeat][arm] = meta, result
        observations.append({"case": case, "arm": arm, "repeat": repeat, "order": meta["order"],
                             "concurrent": meta["concurrent"], "wall_ms": meta.get("elapsed_ms"), **result})
    if len(versions) > 1:
        raise ValueError("Separate incompatible controller, CLI, platform or model versions")
    summaries = []
    for (case, arm), rows in sorted(groups.items()):
        stats = {field: distribution([row.get(field) for row in rows]) for field in
                 ("input", "cached", "output", "reasoning", "total", "elapsed_ms", "preflight_ns",
                  "events", "tool_calls", "test_runs", "interrupt_ms", "token_excess")}
        crossings = [row for row in rows if row.get("timing") in ("during_turn", "after_turn")]
        stats["quota_excess_pp"] = {key: distribution([float(Decimal(row["excess_pp"][key]))
                                      for row in crossings if key in row["excess_pp"]])
                                    for key in ("primary", "secondary")}
        summaries.append({"case": case, "arm": arm, "n": len(rows),
                          "completed": sum(row["status"] == "completed" for row in rows),
                          "interrupt_requested": sum(bool(row.get("interrupt_requested")) for row in rows),
                          "interrupt_confirmed": sum(bool(row.get("interrupt_confirmed")) for row in rows),
                          "verified": sum(row["verified"] is True for row in rows),
                          "unknown": sum(row["verified"] is None for row in rows),
                          "verified_in_budget": sum(row["success"] for row in rows),
                          "failed_verification": sum(row["verified"] is False for row in rows),
                          "status": Counter(row["status"] for row in rows),
                          "causes": Counter(row.get("cause") or "none" for row in rows),
                          "observations": stats})
    differences = []
    for (case, repeat), arms in sorted(pairs.items()):
        if "A" not in arms:
            continue
        base, left = arms["A"]
        for arm, (meta, right) in sorted(arms.items()):
            if arm == "A":
                continue
            fields = ["oracle_sha256", "input_sha256", "max_tokens"]
            if arm != "B":
                fields.append("prompt_sha256")
            if any(meta[field] != base[field] for field in fields):
                raise ValueError("Pair has different inputs, prompt, oracle or token threshold")
            comparable = left["success"] and right["success"] and left.get("total") and right.get("total")
            differences.append({"case": case, "repeat": repeat, "arm": arm,
                                "both_verified_in_budget": bool(comparable),
                                "delta_tokens": right["total"] - left["total"] if comparable else None,
                                "saving_pct": round(100 * (1 - right["total"] / left["total"]), 2)
                                if comparable else None})
    return {"runs": observations, "groups": summaries, "paired_vs_A": differences}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps(compare([read_run(path) for path in args.folders]), indent=2))
