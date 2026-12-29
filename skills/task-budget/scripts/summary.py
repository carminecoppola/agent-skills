from datetime import datetime
from html import escape
from pathlib import Path

from policy import margin, threshold


STATUS = {
    "check": "Quota verificata · Nessun turno avviato",
    "start": "Turno in avvio",
    "completed": "Turno completato",
    "completed_after_request": "Turno completato durante la richiesta di arresto",
    "interrupted": "Interruzione confermata",
    "failed": "Turno fallito",
}


def number(value):
    if value == 0:
        return "0"
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", ",")


def remaining(current, target):
    difference = margin(target, current)
    unit = "punto" if difference.copy_abs() == 1 else "punti"
    if difference < 0:
        return f"Superata di {number(difference.copy_abs())} {unit}"
    if difference == 0:
        return "Soglia raggiunta"
    return "Resta 1 punto" if difference == 1 else f"Restano {number(difference)} punti"


def token_line(usage):
    if not usage:
        return "Token della sessione non disponibili"
    return (f"{usage['totalTokens']} token · {usage['inputTokens']} in input"
            f" · {usage['outputTokens']} in output")


def display(budget, status, usage=None, *, verified=True):
    import sys
    print(f"\nTask Budget  /  {STATUS[status]}  /  {number(budget.fraction)}% del residuo",
          file=sys.stderr)
    if status not in ("start", "check"):
        print(token_line(usage), file=sys.stderr)
    if not verified:
        print("Ultima lettura disponibile · Quota finale non verificata", file=sys.stderr)
    print("Quota condivisa    Inizio → Ora     Soglia    Margine", file=sys.stderr)
    for label, initial, current, target in budget.readings():
        change = f"{number(initial)}% → {number(current)}%"
        print(f"{label:<18} {change:<16} {number(target) + '%':<9} {remaining(current, target)}",
              file=sys.stderr)
    print(file=sys.stderr, flush=True)


def save_report(path, budget, status, usage):
    rows = []
    comparisons = []
    for label, initial, current, target in budget.readings():
        rows.append(f"""<section>
          <h2>{label}<span>{number(current)}% usato</span></h2>
          <div class="track" role="img" aria-label="Quota usata {number(current)}%, soglia {number(target)}%">
            <div class="used" style="width:{current}%"></div>
            <div class="limit" style="left:{target}%"></div>
          </div>
          <p>Inizio {number(initial)}% · Soglia {number(target)}%</p>
          <strong>{remaining(current, target)}</strong>
        </section>""")
        cells = []
        for fraction in (5, 10):
            limit = threshold(initial, fraction)
            cells.append(f"<td>{number(limit)}%<small>{remaining(current, limit)}</small></td>")
        comparisons.append(f"<tr><th scope='row'>{label}</th>{''.join(cells)}</tr>")
    stamp = datetime.now().astimezone().strftime("%d/%m/%Y · %H:%M:%S %Z")
    tokens = token_line(usage) if status != "check" else "Lettura della quota senza generazione"
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    output = template.format(stamp=escape(stamp), title=STATUS[status], tokens=tokens,
                             fraction=number(budget.fraction), rows="".join(rows),
                             comparisons="".join(comparisons))
    with path.open("x", encoding="utf-8") as file:
        file.write(output)
