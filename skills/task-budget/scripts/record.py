"""Local recovery notes and an opt-in, content-free measurement trace."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from policy import margin


def save(path, text, mode=0o600, before_replace=None):
    file = tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", newline="", delete=False)
    try:
        with file:
            file.write(text)
        os.chmod(file.name, mode)
        if before_replace:
            before_replace()
        os.replace(file.name, path)
    finally:
        Path(file.name).unlink(missing_ok=True)


class PrivateFile:
    """Track a controller-owned artifact across atomic replacements."""
    def __init__(self, path, *, existing=False):
        self.path = path
        if not existing:
            path.touch(mode=0o600, exist_ok=False)
        self.identity = self.stat()

    def stat(self):
        info = self.path.lstat()
        if self.path.is_symlink() or not self.path.is_file() or info.st_nlink != 1:
            raise ValueError("Invalid private artifact")
        return (info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size)

    def verify(self):
        if self.stat() != self.identity:
            raise ValueError("Private artifact changed externally")

    def write(self, text):
        save(self.path, text, before_replace=self.verify)
        self.identity = self.stat()


class Record:
    def __init__(self, budget, prompts, checkpoint, metrics, model, mode):
        self.budget = budget
        self.prompts = prompts
        self.checkpoint = PrivateFile(checkpoint) if checkpoint else None
        self.metrics = PrivateFile(metrics) if metrics else None
        self.start = time.monotonic()
        self.turn = 0
        self.actions = {}
        self.focused = None
        self.exit_code = None
        self.last = ""
        self.data = {
            "schema": 1, "model": model, "mode": mode, "budget": str(budget.fraction),
            "planned": len(prompts), "events": [],
        }
        self.event("baseline")

    def event(self, kind, **details):
        event = {"ms": round((time.monotonic() - self.start) * 1000),
                 "turn": self.turn, "kind": kind, **details}
        if kind in ("baseline", "quota", "read"):
            event["used"] = {key: str(value) for key, value in self.budget.current.items()}
        self.data["events"].append(event)
        if self.metrics:
            self.metrics.write(json.dumps(self.data, indent=2) + "\n")

    def item(self, item):
        if not self.checkpoint:
            return
        kind = item["type"]
        if kind == "fileChange":
            paths = ", ".join(change["path"] for change in item["changes"])
            self.actions[item["id"]] = f"Modifica ({item['status']}) · {paths}"
        elif kind == "commandExecution":
            self.actions[item["id"]] = (
                f"Comando ({item['status']}, uscita {item.get('exitCode')}) · {item['command']}"
            )
        elif kind == "agentMessage":
            self.last = item["text"]
        else:
            return
        self.note("In corso")

    def note(self, status):
        if not self.checkpoint:
            return
        actions = "\n".join(self.actions.values()) or "Nessuna modifica o comando segnalato."
        pending = self.prompts[self.turn:] if status in ("completed", "completed_after_request") else self.prompts[self.turn - 1:]
        next_step = pending[0] if pending else "Verifica il risultato e i test prima di proseguire."
        if self.data["mode"] == "repair" and self.exit_code is not None:
            proposal = next((e for e in reversed(self.data["events"]) if e["kind"] == "proposal"), None)
            if self.exit_code:
                next_step = "Verifica il limite e il test locale. Controlla la proposta, se presente, prima di riprovare."
            elif proposal and proposal["applied"]:
                next_step = "Correzione applicata. Controlla il diff e le eventuali verifiche di progetto mancanti."
            else:
                next_step = "Controlla la proposta con --diff. Applica con --apply solo dopo la revisione."
        quota = "\n".join(f"{label} · {current}% usato, soglia {target}%"
                          for label, _, current, target in self.budget.readings())
        if self.checkpoint.path.suffix == ".json":
            from recovery import digest
            tools = self.focused
            files = {name: digest(value) for name, value in tools.originals.items()} if tools else {}
            verification = ("Test non richiesto" if not tools or not tools.test_file else
                            "Test finale mancante" if tools.test_result is None else
                            f"Test finale · uscita {tools.test_result}")
            state = {
                "version": 1, "workspace": str(Path.cwd()), "mode": self.data["mode"],
                "status": status, "exit_code": self.exit_code, "goal": self.prompts[0],
                "actions": list(self.actions.values()), "last_message": self.last,
                "verification": verification, "next_step": next_step, "files": files,
                "staged": bool(tools and tools.stage), "limits": self.data.get("limits"),
                "events": self.data["events"],
            }
            self.checkpoint.write(json.dumps(state, indent=2, ensure_ascii=False) + "\n")
            return
        text = f"""# Task Budget · Punto di ripresa

Stato · {status} | Turno {self.turn}/{len(self.prompts)}
{quota}

## Obiettivo
{self.prompts[0]}

## Operazioni segnalate da Codex
{actions}

## Ultimo messaggio completato
{self.last or "Nessun messaggio completato."}

## Ripresa manuale
Controlla le modifiche locali e l'esito dei comandi. Usa questo promemoria in una nuova sessione.
{next_step}
"""
        self.checkpoint.write(text)


def preview(budget, prompts, mode, model, history=None):
    """Conservative scope guidance. Never convert tokens into plan percentages."""
    margins = [margin(target, initial) for _, initial, _, target in budget.readings()]
    tight = min(margins) <= 1
    print(f"Priorità · {prompts[0]}", file=sys.stderr)
    if mode == "repair":
        scope = "Funzioni selezionate, un turno isolato e un test locale su copia."
    elif mode == "isolated":
        scope = "Analisi del testo fornito. Per verificare sul progetto servono file e strumenti."
    elif mode == "focused-read":
        scope = "Analisi dei soli file autorizzati, senza modifiche."
    elif mode == "focused-test":
        scope = "Una modifica per file autorizzato, con test Python in sandbox."
    elif mode == "focused":
        scope = "Una modifica mirata ai file autorizzati. Verifica e test dopo la revisione."
    elif mode == "write":
        scope = "Diagnosi e test mirato. Correzione e verifica estesa dipendono dal margine."
    else:
        scope = "Diagnosi e verifica in sola lettura. Le modifiche richiedono una sessione con scrittura."
    print(scope, file=sys.stderr)
    if tight:
        print("Margine di un punto o meno. Una singola variazione può esaurirlo.", file=sys.stderr)
    if len(prompts) > 1:
        print(f"Altri {len(prompts)-1} messaggi subordinati alle letture intermedie.", file=sys.stderr)
    samples = []
    for path in history or []:
        data = json.loads(path.read_text())
        events = data["events"]
        if data["model"] != model or data["mode"] != mode or data["planned"] != len(prompts):
            continue
        if events[-1]["kind"] == "finish":
            if events[-1]["status"] == "completed" and events[-1]["turn"] == len(prompts) and events[-1].get("tokens") is not None:
                samples.append(events[-1]["tokens"])
    if len(samples) == 1:
        print(f"Storico · Una sessione comparabile ha usato {samples[0]} token. "
              "Dati insufficienti per una previsione.", file=sys.stderr)
    elif samples:
        print(f"Storico · {len(samples)} sessioni con stesso modello, modalità e numero di turni, "
              f"{min(samples)}–{max(samples)} token. Consumo della quota incerto.", file=sys.stderr)
    else:
        print("Stima del consumo indisponibile · Nessuno storico comparabile.", file=sys.stderr)
