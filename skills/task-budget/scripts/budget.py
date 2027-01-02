#!/usr/bin/env python3
"""Run a budgeted Codex session. Quota readings are account-wide."""
import argparse
import json
import queue
import subprocess
import sys
import threading
import tempfile
import shutil
import time
from pathlib import Path

from policy import Budget, percent
from guard import Guard
import staging
import recovery
from focused import Focused
from repair import Repair
from record import Record, preview
from summary import display, save_report


def report(*args):
    print(*args, file=sys.stderr, flush=True)


class Client:
    def __init__(self, focused=None):
        self.focused = focused
        self.repair = None
        self.process = subprocess.Popen(
            ["codex", "app-server", "--listen", "stdio://"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8",
        )
        self.messages = queue.Queue()
        self.sequence = 0
        self.isolated = False
        self.receiver = threading.Thread(target=self.receive, daemon=True)
        self.receiver.start()

    def receive(self):
        try:
            for line in self.process.stdout:
                frame = json.loads(line)
                if not isinstance(frame, dict) or not ("method" in frame or "id" in frame):
                    return
                frame.pop("local_result", None)
                self.messages.put(frame)
        except (ValueError, OSError):
            return
        finally:
            self.messages.put(None)

    def send(self, method, params, *, notify=False):
        message = {"method": method, "params": params}
        if not notify:
            self.sequence += 1
            message["id"] = self.sequence
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()
        return self.sequence

    def next(self, timeout):
        message = self.messages.get(timeout=timeout)
        if isinstance(message, tuple):
            return {"local_result": message[0]}
        if message is None:
            raise RuntimeError("Codex disconnected or invalid frame")
        if "method" in message and "id" in message:
            if message["method"] != "item/tool/call":
                self.reply(message["id"], error={"code": -32601, "message": "Unsupported request"})
                return {}
        if "error" in message:
            raise RuntimeError("Codex RPC failed")
        return message

    def reply(self, request, **payload):
        self.process.stdin.write(json.dumps({"id": request, **payload}) + "\n")
        self.process.stdin.flush()

    def call(self, method, params, on_event=None):
        request = self.send(method, params)
        deadline = time.monotonic() + 15
        while True:
            message = self.next(max(0, deadline - time.monotonic()))
            if message.get("method") == "item/tool/call" and "id" in message:
                self.reply(message["id"], error={"code": -32600, "message": "Inactive turn"})
            if "method" not in message and message.get("id") == request and "result" in message:
                return message["result"]
            if on_event:
                on_event(message)

    def close(self):
        try:
            self.process.stdin.close()
        finally:
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.receiver.join(1)
            if not self.receiver.is_alive():
                self.process.stdout.close()


def start_thread(client, settings):
    session = client.call("thread/start", settings)
    thread = session["thread"]
    if thread.get("ephemeral") is not True:
        raise ValueError("Codex did not confirm an ephemeral thread")
    if settings.get("isolatedDynamicTools"):
        if (session.get("isolatedDynamicTools") is not True or thread.get("environments") != []
                or session.get("instructionSources") != [] or thread.get("path") is not None):
            raise ValueError("Codex did not confirm tool isolation")
    client.isolated = bool(settings.get("isolatedDynamicTools"))
    return session


def read_quota(client, thread, on_event=None):
    response = client.call("account/rateLimits/read", {"threadId": thread}, on_event=on_event)
    if response.get("ordinaryUsageAllowed") is False:
        raise ValueError("Included usage blocked")
    buckets = response.get("rateLimitsByLimitId") or {}
    snapshot = buckets.get("codex") if buckets else response["rateLimits"]
    if not snapshot:
        raise ValueError("Codex quota unavailable")
    if snapshot.get("limitId") != "codex":
        raise ValueError("Codex quota unavailable")
    if snapshot.get("spendControlReached") is True or snapshot.get("rateLimitReachedType"):
        raise ValueError("Account limit reached")
    return snapshot


def run_turn(client, thread, budget, prompt, record=None, guard=None):
    worker = TestWorker(client, record)
    guard = guard or Guard(budget)
    guard.start()
    try:
        return monitor_turn(client, thread, prompt, record, worker, guard)
    finally:
        worker.close()


def observe_quota(data, guard, record):
    snapshot = data["rateLimits"]
    if snapshot.get("limitId") != "codex":
        return False
    if snapshot.get("spendControlReached") is True or snapshot.get("rateLimitReachedType"):
        guard.stop("quota")
    budget = guard.budget
    before = budget.current.copy()
    try:
        budget.update(snapshot, time.time(), sparse=True)
    except (ValueError, KeyError, TypeError):
        guard.stop("telemetry")
        return False
    complete = all(snapshot.get(key) for key in budget.windows)
    guard.quota_read = guard.quota_read or complete
    if record:
        record.event("quota", windows=[key for key in budget.windows if snapshot.get(key)])
    return complete and before != budget.current


def observe_tokens(data, guard, record):
    update = data["tokenUsage"]
    usage = update["total"]
    guard.observe(data["turnId"], usage)
    if record and guard.last_usage is usage:
        context = update.get("modelContextWindow")
        if type(context) is not int or context < 0:
            context = None
        record.event("tokens", tokens=guard.tokens, input=usage["inputTokens"],
                     output=usage["outputTokens"], cached=usage.get("cachedInputTokens"),
                     cache_write=usage.get("cacheWriteInputTokens"),
                     reasoning=usage.get("reasoningOutputTokens"), context_window=context)


def monitor_turn(client, thread, prompt, record, worker, guard):
    request = client.send("turn/start", {
        "threadId": thread, "effort": guard.effort, "input": [{"type": "text", "text": prompt}],
    })
    turn = None
    stop = None
    observed_items = set()
    pending_read = None
    read_deadline = float("inf")
    guard.grew = guard.quota_read = False
    deadline = time.monotonic() + guard.stale_seconds
    while True:
        now = time.monotonic()
        if not stop:
            guard.check()
            if now >= read_deadline:
                guard.stop("telemetry")
            if now >= deadline:
                guard.stop("stale")
            if guard.reason and not turn and now >= min(deadline, guard.deadline()):
                raise RuntimeError("Turn status unconfirmed")
            if guard.reason and turn:
                worker.cancel.set()
                report("\nInterruzione richiesta ·", guard.reason)
                stop = client.send("turn/interrupt", {"threadId": thread, "turnId": turn})
                if record:
                    record.event("interrupt", cause=guard.reason)
                deadline = time.monotonic() + 10
        elif now >= deadline:
            raise RuntimeError("Interruption unconfirmed")
        wait_until = deadline if stop else min(deadline, guard.deadline(), read_deadline)
        try:
            message = client.next(max(0, wait_until - time.monotonic()))
        except queue.Empty:
            continue
        method = message.get("method")
        data = message.get("params", {})
        if not method and message.get("id") == request:
            started = message["result"]["turn"]["id"]
            if turn and turn != started:
                raise RuntimeError("Conflicting turn identifiers")
            turn = started
        if method == "turn/started" and data["threadId"] == thread and turn is None:
            turn = data["turn"]["id"]
        if method == "turn/completed" and data.get("threadId") == thread and turn:
            if data["turn"]["id"] == turn:
                status = data["turn"]["status"]
                if status not in ("completed", "interrupted", "failed"):
                    raise RuntimeError("Unknown terminal status")
                if status == "completed" and stop:
                    status = "completed_after_request"
                guard.completed_turns.add(turn)
                if record:
                    record.event("end", status=status, cause=guard.check())
                return status, guard.last_usage

        if method == "account/rateLimits/updated":
            if guard.progressed(observe_quota(data, guard, record)) and not stop:
                deadline = time.monotonic() + guard.stale_seconds
        active = turn and data.get("threadId") == thread and data.get("turnId") == turn
        # Usage is cumulative for the thread, even when a previous turn reports late.
        prior = data.get("threadId") == thread and data.get("turnId") in guard.completed_turns
        if method == "thread/tokenUsage/updated" and (active or prior):
            known = guard.tokens or 0
            observe_tokens(data, guard, record)
            # Late usage from an earlier turn is not progress of this one.
            guard.grew = guard.grew or bool(active and (guard.tokens or 0) > known)
            if guard.progressed() and not stop:
                deadline = time.monotonic() + guard.stale_seconds
            if active and pending_read and not guard.check() and time.monotonic() < min(deadline, read_deadline):
                if guard.allow_read():
                    worker.dispatch(pending_read)
                pending_read = None
                read_deadline = float("inf")
        if active and method == "item/agentMessage/delta" and not getattr(client, "repair", None):
            print(data["delta"], end="", flush=True)
        if active and method in ("item/started", "item/completed"):
            item = data["item"]
            if (getattr(client, "repair", None) and method == "item/completed"
                    and item["type"] == "agentMessage" and item.get("phase") in (None, "final_answer")):
                client.repair.answers.append(item["text"])
            if method == "item/started" and item["type"] in ("commandExecution", "fileChange",
                    "mcpToolCall", "webSearch", "collabAgentToolCall", "dynamicToolCall"):
                if getattr(client, "isolated", False) is True and item["type"] != "dynamicToolCall":
                    guard.stop("isolation")
                if not client.focused and item["id"] not in observed_items:
                    observed_items.add(item["id"])
                    guard.admit()
                    if record:
                        record.event("tool", tool="workspace")
            if record:
                record.item(item)
        if method == "item/tool/call" and "id" in message:
            if (not active or worker.active or pending_read or data.get("namespace") is not None
                    or guard.check() or time.monotonic() >= deadline or guard.admit()):
                client.reply(message["id"], error={"code": -32600, "message": "Inactive turn"})
            elif guard.read_reserve and data.get("tool") == "read_files":
                if guard.read_reserve > guard.max_tokens:
                    guard.stop("preventive")
                elif guard.tokens is None:
                    pending_read = message
                    read_deadline = time.monotonic() + 1
                elif guard.allow_read():
                    worker.dispatch(message)
            else:
                worker.dispatch(message)
        if "local_result" in message and worker.active and not guard.check() and time.monotonic() < deadline:
            worker.finish(message["local_result"])


class TestWorker:
    """Only the event loop updates state, sends replies or writes the workspace."""
    def __init__(self, client, record):
        self.client = client
        self.record = record
        self.cancel = threading.Event()
        self.active = None
        self.seen = set()

    def dispatch(self, message):
        data = message["params"]
        call = data.get("callId")
        if not self.client.focused or data.get("tool") not in ("read_files", "replace_block", "run_tests"):
            self.client.reply(message["id"], error={"code": -32601, "message": "Unsupported tool"})
            return
        if not isinstance(call, str) or call in self.seen:
            self.client.reply(message["id"], error={"code": -32600, "message": "Unsupported call"})
            return
        self.seen.add(call)
        if self.record:
            self.record.event("tool", tool=data.get("tool") if data.get("tool") in ("read_files", "replace_block", "run_tests") else "unknown")
        if data.get("tool") != "run_tests" or data.get("arguments") != {}:
            handle_tool(self.client, message, self.record)
            return
        try:
            job = self.client.focused.test_job()
        except ValueError:
            reply_tool(self.client, message, False, "Test unavailable or limit reached")
            return

        def execute():
            try:
                result = job(self.cancel)
            except Exception:
                result = None
            self.client.messages.put((result,))

        self.pending = message
        self.active = threading.Thread(target=execute, daemon=True)
        if self.record:
            self.record.event("test_start")
        self.active.start()

    def finish(self, result):
        self.active = None
        if result is None:
            reply_tool(self.client, self.pending, False, "Test failed, cancelled or timed out")
            if self.record:
                self.record.event("test_error")
            return
        code, output = result
        self.client.focused.test_result = code
        self.client.focused.write_proposal()
        report(f"\nTest {self.client.focused.test_file} · uscita {code}")
        if self.record:
            self.record.event("test", exit_code=code)
            self.record.item({"type": "commandExecution", "id": self.pending["params"]["callId"],
                              "status": "completed", "command": str(self.client.focused.test_file),
                              "exitCode": code})
        reply_tool(self.client, self.pending, code == 0, f"Test exit code {code}\n{output}")

    def close(self):
        if self.active:
            self.cancel.set()
            self.active.join(2)
            if self.record:
                self.record.event("test_cancel", worker_stopped=not self.active.is_alive())
            if self.active.is_alive():
                raise RuntimeError("Local test shutdown unconfirmed")


def reply_tool(client, message, success, text):
    client.reply(message["id"], result={"success": success, "contentItems": [{"type": "inputText", "text": text}]})


def handle_tool(client, message, record):
    data = message["params"]
    try:
        if not client.focused:
            raise ValueError("No tools available")
        text = client.focused.run(data["tool"], data["arguments"])
        success = True
    except (ValueError, OSError, TypeError, KeyError):
        text, success = "Invalid or unavailable operation", False
    if record and success and data.get("tool") == "replace_block":
        record.item({"type": "fileChange", "id": data["callId"], "status": "staged" if client.focused.stage else "completed",
                     "changes": [{"path": data["arguments"].get("file", str(client.focused.targets[0]))}]})
    reply_tool(client, message, success, text)


def after_turn(message, thread, guard, record):
    method = message.get("method")
    data = message.get("params", {})
    if method == "account/rateLimits/updated":
        observe_quota(data, guard, record)
    if (method == "thread/tokenUsage/updated" and data.get("threadId") == thread
            and data.get("turnId") in guard.completed_turns):
        observe_tokens(data, guard, record)


def run_session(client, thread, budget, prompts, record=None, guard=None):
    guard = guard or Guard(budget)
    guard.start()
    for index, prompt in enumerate(prompts, 1):
        if len(prompts) > 1:
            report(f"\nTurno {index}/{len(prompts)}")
        if record:
            record.turn = index
            record.event("start")
            record.note("In corso")
        status, usage = run_turn(client, thread, budget, prompt, record, guard)
        try:
            final = read_quota(client, thread, lambda msg: after_turn(msg, thread, guard, record))
            reached = budget.update(final, time.time())
            usage = guard.last_usage
            if guard.max_tokens and not guard.completed_turns <= guard.usage_turns:
                guard.stop("telemetry")
        except (RuntimeError, ValueError, KeyError, queue.Empty, OSError):
            display(budget, status, usage, verified=False)
            raise
        display(budget, status, usage)
        if record:
            record.event("read")
            record.note(status)
        if reached or guard.check() or status != "completed":
            if guard.check():
                report("Limite osservato ·", guard.reason)
            if index < len(prompts):
                remaining = len(prompts) - index
                report("Sessione chiusa ·", "1 messaggio non inviato" if remaining == 1 else f"{remaining} messaggi non inviati")
            return 2, status, usage
    return 0, status, usage


def positive(text):
    value = int(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("Usa un intero positivo")
    return value


def preflight(args):
    """Route by declared scope only. Never infer permissions from prompt text."""
    start = time.perf_counter_ns()
    scope = args.adaptive
    if scope == "text":
        if args.write or args.reference or args.edit_file:
            raise ValueError("Text scope requires only the prompt")
        args.isolated = True
    if scope == "workspace" and (args.isolated or args.reference or args.edit_file):
        raise ValueError("Workspace scope conflicts with restricted inputs")
    if scope == "files" and (args.isolated or args.write or not (args.edit_file or args.reference)):
        raise ValueError("File scope requires explicit targets or references")
    focused = None
    if args.edit_file or args.reference:
        focused = Focused(args.edit_file or [], args.reference, args.test_file, args.stage)
        if args.max_test_runs:
            focused.max_tests = args.max_test_runs
        mode = "focused-test" if args.test_file else "focused" if args.edit_file else "focused-read"
        detail = f"{len(focused.files)} file, {sum(map(len, focused.contents.values()))} caratteri"
        detail += " · dipendenze esterne richiedono un nuovo scope"
    elif args.isolated:
        mode, detail = "isolated", "Solo testo, nessuno strumento"
    else:
        mode = "write" if args.write else "read"
        detail = "Workspace · " + ("scrittura autorizzata" if args.write else "sola lettura")
    elapsed = time.perf_counter_ns() - start
    report("Preflight ·", mode, "·", detail, "·", elapsed, "ns")
    return focused, mode, elapsed


def doctor():
    """Inspect generated bindings without opening a thread or reading an account."""
    exe = shutil.which("codex")
    if not exe:
        raise ValueError("Codex CLI non trovata")
    version = subprocess.check_output([exe, "--version"], stderr=subprocess.DEVNULL, timeout=10)
    report(version.decode().strip())
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run([exe, "app-server", "generate-ts", "--experimental", "--out", folder],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=15)
        root = Path(folder)
        required = {
            "ClientRequest": ("thread/start", "turn/start", "turn/interrupt", "account/rateLimits/read"),
            "ServerNotification": ("thread/tokenUsage/updated", "account/rateLimits/updated"),
            "v2/ThreadStartParams": ("isolatedDynamicTools", "dynamicTools", "environments"),
            "v2/ThreadStartResponse": ("isolatedDynamicTools", "instructionSources"),
            "v2/Thread": ("ephemeral", "environments"),
        }
        missing = []
        for name, fields in required.items():
            source = (root / f"{name}.ts").read_text(encoding="utf-8")
            missing.extend(field for field in fields if field not in source)
        if missing:
            raise ValueError("Schema incompleto · " + ", ".join(missing))
    report("Schema locale verificato · autenticazione e risposta runtime da verificare con --plan")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Controlla la quota Codex durante una sessione.")
    parser.add_argument("--report", type=Path, help="Salva un resoconto HTML locale")
    parser.add_argument("--percent", default="5", help="Percentuale del residuo (predefinita 5)")
    parser.add_argument("--doctor", action="store_true", help="Controlla lo schema CLI senza sessione")
    parser.add_argument("--check", action="store_true", help="Leggi la quota senza avviare un turno")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--isolated", action="store_true", help="Usa solo il testo fornito, senza strumenti")
    modes.add_argument("--write", action="store_true", help="Consenti modifiche nel progetto corrente")
    modes.add_argument("--edit-file", type=Path, action="append", help="Una sostituzione per file, ripetibile")
    modes.add_argument("--repair-file", type=Path, action="append", help="Correzione isolata di funzioni Python")
    parser.add_argument("--function", action="append", help="Nome esplicito, ripetibile")
    parser.add_argument("--apply-tested", action="store_true", help="Applica la proposta solo dopo il test locale")
    parser.add_argument("--adaptive", choices=["text", "files", "workspace"],
                        help="Selezione deterministica in base allo scope dichiarato")
    parser.add_argument("--preflight", action="store_true", help="Controllo locale, senza Codex o quota")
    parser.add_argument("--test-file", type=Path, help="Test Python predefinito in sandbox macOS")
    parser.add_argument("--reference", type=Path, action="append", default=[], help="File di sola lettura per --edit-file")
    parser.add_argument("--plan", action="store_true", help="Mostra il piano senza generare token")
    parser.add_argument("--history", action="append", type=Path, help="Traccia precedente per la stima")
    parser.add_argument("--metrics", type=Path, help="Nuova traccia JSON senza prompt o percorsi")
    parser.add_argument("--checkpoint", type=Path, help="Nuovo promemoria locale con dati privati")
    parser.add_argument("--follow-up", action="append", default=[], help="Messaggio successivo nello stesso thread")
    parser.add_argument("prompt", nargs="?")
    parser.add_argument("--stage", type=Path, help="Proposta privata, senza modifiche al progetto")
    local = parser.add_mutually_exclusive_group()
    local.add_argument("--diff", type=Path)
    local.add_argument("--apply", type=Path)
    local.add_argument("--rollback", type=Path)
    local.add_argument("--resume-check", type=Path)
    parser.add_argument("--resume", type=Path, help="Nuovo thread da checkpoint JSON verificato")
    parser.add_argument("--model")
    parser.add_argument("--effort", choices=["minimal", "low", "medium", "high", "xhigh"], default="low")
    parser.add_argument("--max-tokens", type=positive)
    parser.add_argument("--read-reserve", type=positive, help="Token da riservare prima di inviare i file")
    parser.add_argument("--max-seconds", type=positive)
    parser.add_argument("--max-tool-calls", type=positive)
    parser.add_argument("--max-test-runs", type=positive, choices=range(1, 4))
    parser.add_argument("--stale-seconds", type=positive, default=30)
    parser.add_argument("--reserve-5h")
    parser.add_argument("--reserve-week")
    args = parser.parse_args()
    if args.doctor:
        if len(sys.argv) != 2:
            parser.error("Usa --doctor da solo")
        return doctor()
    if args.resume_check:
        if len(sys.argv) != 3 or args.prompt or args.check:
            parser.error("Usa solo --resume-check e il checkpoint")
        state = recovery.validate(args.resume_check)
        report("Input verificati ·", state["status"], "·", state["verification"])
        return 0
    if args.resume:
        if args.prompt or args.follow_up or args.check or args.write or args.edit_file or args.reference or args.adaptive:
            parser.error("La ripresa richiede solo il checkpoint e nuovi limiti")
        state = recovery.validate(args.resume)
        args.prompt = recovery.resume_prompt(state)
        if state["mode"] == "isolated":
            args.isolated = True
        else:
            args.adaptive = "files"
            args.reference = [Path(name) for name in state["files"]]
    if args.diff or args.apply or args.rollback:
        if len(sys.argv) != 3 or args.prompt or args.check:
            parser.error("Usa solo l'operazione locale e il file della proposta")
        if args.diff:
            staging.diff(staging.load(args.diff))
        else:
            staging.apply(args.apply or args.rollback, rollback=bool(args.rollback))
            report("Rollback completato" if args.rollback else "Proposta applicata")
        return 0
    if args.repair_file:
        if not args.test_file or not args.stage or not args.max_tokens:
            parser.error("--repair-file richiede --test-file, --stage e --max-tokens")
        if args.follow_up or args.adaptive or args.resume or args.max_test_runs or args.read_reserve:
            parser.error("La correzione isolata usa un solo turno e un solo test locale")
        if args.apply_tested and (args.plan or args.preflight):
            parser.error("Applicazione disponibile solo durante la correzione")
    elif args.function or args.apply_tested:
        parser.error("--function e --apply-tested richiedono --repair-file")
    if args.stage and not args.repair_file and (not args.edit_file or args.plan):
        parser.error("--stage richiede un turno con --edit-file")
    if args.read_reserve and (not args.max_tokens or not (args.edit_file or args.reference)):
        parser.error("--read-reserve richiede --max-tokens e file autorizzati")
    if args.max_test_runs and not args.test_file:
        parser.error("--max-test-runs richiede --test-file")
    if args.check == bool(args.prompt):
        parser.error("Scegli --check oppure inserisci un prompt")
    if args.check and args.follow_up:
        parser.error("--follow-up richiede un prompt iniziale")
    if args.check and args.plan:
        parser.error("--plan richiede un prompt")
    if (args.test_file or (args.reference and args.adaptive != "files")) and not (args.edit_file or args.repair_file):
        parser.error("--reference e --test-file richiedono --edit-file")
    if (args.edit_file or args.reference) and args.follow_up:
        parser.error("--edit-file gestisce un solo turno")
    if args.preflight and (args.check or args.plan or args.report or (args.stage and not args.repair_file)):
        parser.error("--preflight è un controllo locale autonomo")
    if (args.check or args.plan or args.preflight) and (args.metrics or args.checkpoint):
        parser.error("Le tracce richiedono una sessione attiva")
    paths = [path.resolve() for path in (args.report, args.metrics, args.checkpoint, args.stage) if path]
    if len(set(paths)) != len(paths) or any(path.exists() or not path.parent.is_dir() for path in paths):
        parser.error("Indica file nuovi e distinti in cartelle esistenti")
    if any(path and path.is_symlink() for path in (args.report, args.metrics, args.checkpoint, args.stage)):
        parser.error("I file di output devono essere nuovi")
    fraction = percent(args.percent)
    if not fraction:
        parser.error("La percentuale deve essere positiva")
    repair = None
    if args.repair_file:
        started = time.perf_counter_ns()
        repair = Repair(args.repair_file, args.reference, args.test_file, args.stage, args.prompt, args.function)
        focused, mode = None, "repair"
        args.isolated = True
        preflight_ns = time.perf_counter_ns() - started
        report("Preflight · repair ·", ", ".join(repair.selected), "·", len(repair.prompt), "caratteri")
    else:
        focused, mode, preflight_ns = preflight(args)
    if args.preflight:
        report("Quota e disponibilità del server da verificare con --plan")
        return 0
    client = Client(focused)
    client.repair = repair
    try:
        client.call("initialize", {
            "clientInfo": {"name": "task_budget", "version": "0.2.0-dev", "title": "Task budget"},
            "capabilities": {"experimentalApi": True, "requestAttestation": False},
        })
        client.send("initialized", {}, notify=True)
        settings = {"ephemeral": True}
        if focused:
            settings.update(focused.settings())
        elif args.isolated:
            settings.update(
                isolatedDynamicTools=True, dynamicTools=[], environments=[],
                baseInstructions="Answer the user's self-contained request accurately and concisely.",
                developerInstructions="Use only the supplied information. State any missing inputs.",
            )
        else:
            settings.update(
                sandbox="workspace-write" if args.write else "read-only", approvalPolicy="never", serviceTier="default",
                config={"web_search": "disabled", "features.multi_agent": False,
                        "features.plugins": False, "features.apps": False},
            )
        if args.model:
            settings["model"] = args.model
            settings["allowProviderModelFallback"] = False
        session = start_thread(client, settings)
        if args.model and session["model"] != args.model:
            raise ValueError("Requested model not confirmed")
        thread = session["thread"]["id"]
        initial = read_quota(client, thread)
        budget = Budget(initial, fraction)
        guard = Guard(budget, max_tokens=args.max_tokens, max_seconds=args.max_seconds,
                      max_tool_calls=args.max_tool_calls, stale_seconds=args.stale_seconds,
                      reserve_5h=args.reserve_5h, reserve_week=args.reserve_week, effort=args.effort,
                      read_reserve=args.read_reserve)
        display(budget, "check" if args.check or args.plan else "start")
        if budget.update(initial, time.time()):
            raise ValueError("No remaining quota")
        if args.check:
            if args.report:
                save_report(args.report, budget, "check", None)
            return 0
        prompts = [args.prompt, *args.follow_up]
        preview(budget, prompts, mode, session["model"], args.history)
        limits = guard.config()
        limits["staged"] = bool(args.stage)
        limits["max_test_runs"] = 1 if repair else focused.max_tests if focused and focused.test_file else None
        if repair:
            limits["apply_tested"] = args.apply_tested
        report("Modalità", mode, "·", session["model"], "·", json.dumps(limits))
        if args.plan:
            if args.report:
                save_report(args.report, budget, "check", None)
            return 0
        if args.resume and recovery.validate(args.resume) != state:
            raise ValueError("Checkpoint changed during startup")
        record = (Record(budget, prompts, args.checkpoint, args.metrics, session["model"], mode)
                  if args.checkpoint or args.metrics else None)
        if record:
            record.focused = focused or repair
            record.data.update(schema=2, limits=limits, adaptive=bool(args.adaptive), preflight_ns=preflight_ns)
        try:
            result, status, usage = run_session(client, thread, budget, [repair.prompt] if repair else prompts, record, guard)
            if repair and result == 0:
                result, output = repair.verify_proposal(args.apply_tested, record, guard)
                if repair.test_result is not None:
                    report("Test locale · uscita", repair.test_result, output)
                if guard.reason:
                    report("Limite osservato ·", guard.reason)
                if result == 0:
                    report("Correzione applicata" if args.apply_tested else "Proposta verificata · usa --diff")
                else:
                    report("Proposta incompleta · solo revisione")
                if record and repair.test_result is not None:
                    record.item({"type": "commandExecution", "id": "local-test", "status": "completed",
                                 "command": str(repair.test_file), "exitCode": repair.test_result})
        except (RuntimeError, ValueError, KeyError, TypeError, queue.Empty, OSError, KeyboardInterrupt):
            if record:
                record.event("unconfirmed", cause=guard.reason)
                record.note("Stato da verificare")
            raise
        if focused and focused.targets and not focused.changed:
            report("Nessuna modifica proposta")
            result = 2
        if focused and args.test_file and focused.test_result != 0:
            report("Test finale non eseguito" if not focused.test_runs else "Test finale mancante o fallito")
            result = 2
        if focused:
            focused.verify_workspace()
            if args.stage and focused.changed:
                focused.write_proposal(ready=result == 0)
                report("Proposta locale · esamina con --diff" if result == 0 else "Proposta incompleta · solo revisione")
        if record:
            record.event("finish", status=status, tokens=guard.tokens, cause=guard.check(), exit_code=result)
            record.exit_code = result
            record.note(status)
        if args.report:
            save_report(args.report, budget, status, usage)
        return result
    finally:
        client.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, TypeError, queue.Empty, UnicodeError, json.JSONDecodeError, subprocess.SubprocessError, SyntaxError):
        sys.exit("Controllo del budget non disponibile · verifica file e protocollo")
    except (ValueError, RuntimeError) as error:
        sys.exit(f"Controllo del budget non disponibile · {error}")
