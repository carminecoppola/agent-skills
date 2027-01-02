#!/bin/sh
set -eu
cd -P "$(dirname "$0")/.."
command -v python3 >/dev/null || { echo 'FAIL Python 3.10+ required'; exit 1; }
python3 -I -B - "$@" <<'PY'
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

root = Path.cwd()
skill = root / "skills/task-budget"
evals = skill / "evals"
py = [sys.executable, "-B"]
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(*cmd, cwd=root, expected=0):
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=120)
    if result.returncode != expected:
        detail = result.stderr.decode(errors="replace").strip().splitlines()
        raise RuntimeError(f"exit {result.returncode} ({cmd[0]})\n" + "\n".join(detail[-12:]))
    return result.stdout


def prerequisites():
    require(sys.version_info >= (3, 10), "Python 3.10+ required")
    require(not sys.flags.optimize, "Disable PYTHONOPTIMIZE for assertion checks")
    require(shutil.which("git"), "Git required for patch replay")
    require(os.name == "posix" and hasattr(os, "waitid"), "POSIX waitid required (macOS Python 3.13+)")
    if sys.platform == "darwin":
        require(Path("/usr/bin/sandbox-exec").is_file(), "Missing macOS sandbox-exec")
    run("sh", "-n", "scripts/check.sh")


def integrity():
    require(hashlib.sha256(Path("LICENSE").read_bytes()).hexdigest() ==
            "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4", "License changed")
    files = sorted(p for p in evals.rglob("*") if p.is_file() and
                   (p.suffix in (".json", ".txt", ".patch") or "fixtures" in p.parts
                    or ("runs" in p.parts and p.suffix == ".py")))
    # Freeze the public fixtures, traces and patches from be5ac2e, including filenames.
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    require(digest.hexdigest() == "bb58f781f99c5b6ed26c9ccfa4f5a1b6fb953fb188b9a0ea710796ee75e342d6",
            "Experimental evidence changed")
    for path in skill.rglob("*.py"):
        compile(path.read_bytes(), str(path), "exec")
    if (root / ".git").exists():
        run("git", "diff", "--check", "HEAD")
        run("git", "diff", "--exit-code", "HEAD", "--", "LICENSE", "skills/task-budget/scripts",
            "skills/task-budget/SKILL.md")


def privacy():
    # Scan release files, including ignored artifacts in the skill tree.
    sensitive = re.compile(rb"(?i)(?:/Users/|/home/|/private/tmp/|/var/folders/|"
                           rb"-----BEGIN [A-Z ]*PRIVATE KEY|github_pat_|gh[pousr]_[a-z0-9_]{20,}|"
                           rb"sk-[a-z0-9_-]{18,}|AKIA[A-Z0-9]{16}|"
                           rb"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}|"
                           rb"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})")
    paths = list(root.glob("*.md")) + list(skill.rglob("*"))
    if (root / ".git").exists():
        paths.extend(root / path for path in run("git", "ls-files", "-z").decode().split("\0")
                     if path and not path.startswith("skills/task-budget/") and not path.endswith(".md")
                     and path not in {"scripts/check.sh", "LICENSE", ".gitignore", ".github/workflows/validate.yml"})
    for path in paths:
        require(not path.is_symlink(), f"Unexpected link: {path.name}")
        if not path.is_file():
            continue
        ci_files = {".github/workflows/m8-native-budget.yml", ".github/m8/Dockerfile",
                    ".github/m8/inside.sh", ".github/m8/isolated.sh", ".github/m8/prepare.sh",
                    ".github/m8/m8_native_budget.rs", ".github/m8/native-budget.patch"}
        require((path.suffix in {".md", ".py", ".html", ".json", ".patch", ".txt"}
                 or path == skill / "scripts/task-budget" or path.relative_to(root).as_posix() in ci_files)
                and path.name not in {"resume.md", "resume.json", "budget.html"},
                f"Unexpected artifact: {path.name}")
        data = path.read_bytes()
        require(not sensitive.search(data), f"Private data signature: {path.name}")
        if path.suffix == ".json":
            require(not re.search(rb'"(?:used|targets|resetsAt|usedPercent|threadId|accountId|cwd|path|prompt|workspace|goal)"\s*:', data),
                    f"Private telemetry: {path.name}")
            if path.name == "metrics.json" or path.parent.name == "results":
                require(json.loads(data).get("quota_redacted") == {"timing": "unreached", "final_read": True},
                        f"Unreviewed trace: {path.name}")


def tests(pattern):
    run(*py, "-m", "unittest", "discover", "-s", str(evals), "-p", pattern, "-v")


def evidence():
    historical = json.loads(run(*py, str(evals / "analyze.py"), "--historical"))
    require(historical["verified_within_budget"] == 4, "Historical verdict mismatch")
    smoke = evals / "runs/smoke-1bed670"
    pair = json.loads(run(*py, str(evals / "compare.py"), str(smoke / "A"), str(smoke / "C")))
    result = pair["paired_vs_A"][0]
    require(result["both_verified_in_budget"] and result["saving_pct"] == 84.28
            and result["delta_tokens"] == -46327, "Decimal smoke mismatch")
    for name, total in (("stop-9104de5", 2255), ("preventive-5f0ffae", 281)):
        row = json.loads(run(*py, str(evals / "compare.py"), str(evals / "runs" / name)))["runs"][0]
        require(row["total"] == total and row["interrupt_confirmed"] and not row["success"],
                f"Interruption verdict mismatch: {name}")
    # The full suite also replays the four refactor patches and their original oracles.
    run(*py, str(evals / "demo.py"))


def install():
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp).resolve()
        target = project / ".agents/skills/task-budget"
        shutil.copytree(skill, target)
        shutil.copyfile("LICENSE", target / "LICENSE")
        manifest = (target / "SKILL.md").read_text().split("---", 2)[1]
        require("name: task-budget\n" in manifest and "description: " in manifest
                and "license: Apache-2.0" in manifest, "Invalid manifest")
        for path in skill.rglob("*"):
            if path.is_file():
                require(path.read_bytes() == (target / path.relative_to(skill)).read_bytes(), "Copy mismatch")
        cli = [*py, str(target / "scripts/budget.py")]
        entry = [*py, str(target / "scripts/task-budget")]
        require(b"Advisory" in run(*entry, "advisory", "--percent", "5", cwd=project),
                "Advisory preview failed")
        run(*entry, "managed", "--help", cwd=project)
        run(*entry, "advisory", "--percent", "0", cwd=project, expected=2)
        run(*entry, "codex", "--percent", "5", cwd=project, expected=3)
        run(*entry, "codex", "--help", cwd=project)
        (project / "app.py").write_text("def clamp(x): return x\n")
        run(*cli, "--help", cwd=project)
        for opts in (["--adaptive", "text"], ["--edit-file", "app.py"], ["--write"]):
            run(*cli, "--preflight", "--percent", "5", "--max-tokens", "15000", "--max-seconds", "120",
                *opts, "Check the change", cwd=project)
        run(*cli, "--preflight", "--edit-file", "missing.py", "Check", cwd=project, expected=1)
        run(*cli, "--preflight", "--max-tokens", "0", "Check", cwd=project, expected=2)
        shutil.move(target, project / "removed")
        require(not target.exists() and (project / "removed/SKILL.md").is_file(), "Uninstall failed")


def ci():
    require(shutil.which("gh"), "GitHub CLI required")
    sha = run("git", "rev-parse", "HEAD").decode().strip()
    repo = "carminecoppola/agent-skills"
    runs = json.loads(run("gh", "run", "list", "--repo", repo, "--commit", sha,
                          "--workflow", "validate.yml", "--json", "databaseId,event,headSha,status,conclusion,url"))
    require(runs, f"No CI for {sha}")
    matrix = {"test (macos-latest, 3.13)", "test (ubuntu-latest, 3.10)",
              "test (ubuntu-latest, 3.13)", "test (windows-latest, 3.13)"}
    for item in runs:
        print(item["event"], item["status"], item["conclusion"] or "pending", item["url"])
        require(item["headSha"] == sha and item["conclusion"] == "success", "CI pending or unsuccessful")
        jobs = json.loads(run("gh", "run", "view", str(item["databaseId"]), "--repo", repo,
                              "--json", "jobs"))["jobs"]
        require({job["name"] for job in jobs if job["conclusion"] == "success"} == matrix,
                "Incomplete CI matrix")


args = sys.argv[1:]
if args == ["--ci"]:
    checks = [("GitHub Actions", ci)]
elif not args:
    checks = [("Prerequisites", prerequisites), ("Syntax and integrity", integrity),
              ("Privacy", privacy), ("Watchdog", lambda: tests("test_watchdog.py")),
              ("Offline suite", lambda: tests("test*.py")), ("Evidence and demo", evidence),
              ("Install, diagnostics and uninstall", install)]
else:
    sys.exit("Usage: scripts/check.sh [--ci]")
for name, check in checks:
    try:
        check()
    except Exception as error:
        sys.exit(f"FAIL {name}: {error}")
    print("PASS", name, flush=True)
print(f"PASS {len(checks)}/{len(checks)}")
PY
