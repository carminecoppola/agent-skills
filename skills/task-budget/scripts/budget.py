#!/usr/bin/env python3
"""Run a budgeted Codex session. Quota readings are account-wide."""
import argparse
import json
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

from policy import Budget, percent
from focused import Focused
from record import Record, preview
from summary import display, save_report


def report(*args):
    print(*args, file=sys.stderr, flush=True)


class Client:
    def __init__(self, focused=None):
        self.focused = focused
        self.process = subprocess.Popen(
            ["codex", "app-server", "--listen", "stdio://"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8",
        )
        self.messages = queue.Queue()
        self.sequence = 0
        threading.Thread(target=self.read_diagnostics, daemon=True).start()
        threading.Thread(target=self.receive, daemon=True).start()

    def read_diagnostics(self):
        for line in self.process.stderr:
            pass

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

    def call(self, method, params):
        request = self.send(method, params)
        deadline = time.monotonic() + 15
        while True:
            message = self.next(max(0, deadline - time.monotonic()))
            if message.get("method") == "item/tool/call" and "id" in message:
                self.reply(message["id"], error={"code": -32600, "message": "Inactive turn"})
            if "method" not in message and message.get("id") == request and "result" in message:
                return message["result"]

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()


def start_thread(client, settings):
    session = client.call("thread/start", settings)
    thread = session["thread"]
    if thread.get("ephemeral") is not True:
        raise ValueError("Codex did not confirm an ephemeral thread")
    if settings.get("isolatedDynamicTools"):
        if (session.get("isolatedDynamicTools") is not True or thread.get("environments") != []
                or session.get("instructionSources") != [] or thread.get("path") is not None):
            raise ValueError("Codex did not confirm tool isolation")
    return session


def read_quota(client, thread):
    response = client.call("account/rateLimits/read", {"threadId": thread})
    if response.get("ordinaryUsageAllowed") is False:
        raise ValueError("Included usage blocked")
    snapshot = (response.get("rateLimitsByLimitId") or {}).get("codex", response["rateLimits"])
    if snapshot.get("limitId") != "codex":
        raise ValueError("Codex quota unavailable")
    return snapshot


def run_turn(client, thread, budget, prompt, record=None):
    worker = TestWorker(client, record)
    try:
        return monitor_turn(client, thread, budget, prompt, record, worker)
    finally:
        worker.close()


def monitor_turn(client, thread, budget, prompt, record, worker):
    started = time.monotonic()
    request = client.send("turn/start", {
        "threadId": thread, "effort": "low", "input": [{"type": "text", "text": prompt}],
    })
    turn = None
    usage = None
    stop = None
    deadline = started + 30
    while True:
        try:
            message = client.next(max(0, deadline - time.monotonic()))
        except queue.Empty:
            if stop or not turn:
                raise RuntimeError("Turn status unconfirmed")
            reason = "Nessun aggiornamento completo della quota per 30 secondi"
        else:
            method = message.get("method")
            data = message.get("params", {})
            if "method" not in message and message.get("id") == request:
                turn = message["result"]["turn"]["id"]
            if method == "turn/started" and data["threadId"] == thread and turn is None:
                turn = data["turn"]["id"]
            if method == "turn/completed" and data["threadId"] == thread:
                if data["turn"]["id"] == turn:
                    status = data["turn"]["status"]
                    if status == "completed" and stop:
                        status = "completed_after_request"
                    if record:
                        record.event("end", status=status)
                    return status, usage
            if data.get("threadId") == thread and data.get("turnId") == turn:
                if method == "item/agentMessage/delta":
                    print(data["delta"], end="", flush=True)
                if method == "thread/tokenUsage/updated":
                    usage = data["tokenUsage"]["total"]
                    if record:
                        record.event("tokens", tokens=usage["totalTokens"],
                                     input=usage["inputTokens"], output=usage["outputTokens"])
                if record and method in ("item/started", "item/completed"):
                    record.item(data["item"])
            reason = None
            if method == "account/rateLimits/updated":
                snapshot = data["rateLimits"]
                if snapshot.get("limitId") == "codex":
                    try:
                        if budget.update(snapshot, time.time(), sparse=True):
                            reason = "Soglia di quota raggiunta"
                        if record:
                            record.event("quota", windows=[key for key in budget.windows if snapshot.get(key)])
                        if not stop and all(snapshot.get(key) for key in budget.windows):
                            deadline = time.monotonic() + 30
                    except (ValueError, KeyError) as error:
                        reason = str(error)
            if not stop and not reason and time.monotonic() >= deadline:
                reason = "Nessun aggiornamento completo della quota per 30 secondi"
            if method == "item/tool/call" and "id" in message:
                if (stop or reason or not turn or data.get("threadId") != thread
                        or data.get("turnId") != turn or worker.active or data.get("namespace") is not None):
                    client.reply(message["id"], error={"code": -32600, "message": "Inactive turn"})
                else:
                    worker.dispatch(message)
            if "local_result" in message and worker.active and not stop and not reason:
                worker.finish(message["local_result"])
        if reason and not stop:
            if not turn:
                raise RuntimeError("Cannot confirm active turn")
            report("\n", reason, "· Interruzione richiesta")
            worker.cancel.set()
            stop = client.send("turn/interrupt", {"threadId": thread, "turnId": turn})
            if record:
                record.event("interrupt", cause="quota" if reason == "Soglia di quota raggiunta" else "monitor")
            deadline = time.monotonic() + 10
        if stop and time.monotonic() >= deadline:
            raise RuntimeError("Interruption unconfirmed")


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
        if not isinstance(call, str) or call in self.seen or not self.client.focused:
            self.client.reply(message["id"], error={"code": -32600, "message": "Unsupported call"})
            return
        self.seen.add(call)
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
    except (ValueError, OSError, TypeError, KeyError) as error:
        text, success = "Invalid or unavailable operation", False
    if record and success and data.get("tool") == "replace_block":
        record.item({"type": "fileChange", "id": data["callId"], "status": "completed",
                     "changes": [{"path": data["arguments"].get("file", str(client.focused.targets[0]))}]})
    reply_tool(client, message, success, text)


def run_session(client, thread, budget, prompts, record=None):
    for index, prompt in enumerate(prompts, 1):
        if len(prompts) > 1:
            report(f"\nTurno {index}/{len(prompts)}")
        if record:
            record.turn = index
            record.event("start")
            record.note("In corso")
        status, usage = run_turn(client, thread, budget, prompt, record)
        try:
            reached = budget.update(read_quota(client, thread), time.time())
        except (RuntimeError, ValueError, KeyError, queue.Empty, OSError):
            display(budget, status, usage, verified=False)
            raise
        display(budget, status, usage)
        if record:
            record.event("read")
            record.note(status)
        if reached or status != "completed":
            if index < len(prompts):
                remaining = len(prompts) - index
                report("Sessione chiusa ·", "1 messaggio non inviato" if remaining == 1 else f"{remaining} messaggi non inviati")
            return 2, status, usage
    return 0, status, usage


def main():
    parser = argparse.ArgumentParser(description="Controlla la quota Codex durante una sessione.")
    parser.add_argument("--report", type=Path, help="Salva un resoconto HTML locale")
    parser.add_argument("--percent", default="5", help="Percentuale del residuo (predefinita 5)")
    parser.add_argument("--check", action="store_true", help="Leggi la quota senza avviare un turno")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--isolated", action="store_true", help="Usa solo il testo fornito, senza strumenti")
    modes.add_argument("--write", action="store_true", help="Consenti modifiche nel progetto corrente")
    modes.add_argument("--edit-file", type=Path, action="append", help="Una sostituzione per file, ripetibile")
    parser.add_argument("--test-file", type=Path, help="Test Python predefinito in sandbox macOS")
    parser.add_argument("--reference", type=Path, action="append", default=[], help="File di sola lettura per --edit-file")
    parser.add_argument("--plan", action="store_true", help="Mostra il piano senza generare token")
    parser.add_argument("--history", action="append", type=Path, help="Traccia precedente per la stima")
    parser.add_argument("--metrics", type=Path, help="Nuova traccia JSON senza prompt o percorsi")
    parser.add_argument("--checkpoint", type=Path, help="Nuovo promemoria locale con dati privati")
    parser.add_argument("--follow-up", action="append", default=[], help="Messaggio successivo nello stesso thread")
    parser.add_argument("prompt", nargs="?")
    args = parser.parse_args()
    if args.check == bool(args.prompt):
        parser.error("Scegli --check oppure inserisci un prompt")
    if args.check and args.follow_up:
        parser.error("--follow-up richiede un prompt iniziale")
    if args.check and args.plan:
        parser.error("--plan richiede un prompt")
    if (args.reference or args.test_file) and not args.edit_file:
        parser.error("--reference e --test-file richiedono --edit-file")
    if args.edit_file and args.follow_up:
        parser.error("--edit-file gestisce un solo turno")
    if (args.check or args.plan) and (args.metrics or args.checkpoint):
        parser.error("Le tracce richiedono una sessione attiva")
    paths = [path.resolve() for path in (args.report, args.metrics, args.checkpoint) if path]
    if len(set(paths)) != len(paths) or any(path.exists() or not path.parent.is_dir() for path in paths):
        parser.error("Indica file nuovi e distinti in cartelle esistenti")
    if any(path and path.is_symlink() for path in (args.report, args.metrics, args.checkpoint)):
        parser.error("I file di output devono essere nuovi")
    fraction = percent(args.percent)
    if not fraction:
        parser.error("La percentuale deve essere positiva")
    focused = Focused(args.edit_file, args.reference, args.test_file) if args.edit_file else None
    client = Client(focused)
    try:
        client.call("initialize", {
            "clientInfo": {"name": "task_budget", "version": "0.1.0", "title": "Task budget"},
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
        session = start_thread(client, settings)
        thread = session["thread"]["id"]
        initial = read_quota(client, thread)
        budget = Budget(initial, fraction)
        display(budget, "check" if args.check or args.plan else "start")
        if budget.update(initial, time.time()):
            raise ValueError("No remaining quota")
        if args.check:
            if args.report:
                save_report(args.report, budget, "check", None)
            return 0
        prompts = [args.prompt, *args.follow_up]
        mode = "focused-test" if args.test_file else "focused" if focused else "isolated" if args.isolated else "write" if args.write else "read"
        preview(budget, prompts, mode, session["model"], args.history)
        if args.plan:
            if args.report:
                save_report(args.report, budget, "check", None)
            return 0
        record = (Record(budget, prompts, args.checkpoint, args.metrics, session["model"], mode)
                  if args.checkpoint or args.metrics else None)
        try:
            result, status, usage = run_session(client, thread, budget, prompts, record)
        except (RuntimeError, ValueError, KeyError, queue.Empty, OSError, KeyboardInterrupt):
            if record:
                record.note("Stato da verificare")
                record.event("unconfirmed")
            raise
        if record:
            record.event("finish", status=status, tokens=usage["totalTokens"] if usage else None)
        if focused and not focused.changed:
            report("Nessuna modifica applicata")
            result = 2
        if args.test_file and focused.test_result != 0:
            report("Test finale mancante o fallito")
            result = 2
        if args.report:
            save_report(args.report, budget, status, usage)
        return result
    finally:
        client.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, TypeError, queue.Empty):
        sys.exit("Controllo del budget non disponibile · verifica file e protocollo")
    except (ValueError, RuntimeError) as error:
        sys.exit(f"Controllo del budget non disponibile · {error}")
