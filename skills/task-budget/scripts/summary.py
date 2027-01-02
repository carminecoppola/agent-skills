from datetime import datetime
from decimal import ROUND_CEILING, ROUND_HALF_UP
from html import escape
from pathlib import Path

from policy import margin, threshold


STATUS = {
    "check": "Quota read · No turn started",
    "start": "Starting turn",
    "completed": "Turn completed",
    "completed_after_request": "Turn completed while a stop was requested",
    "interrupted": "Interruption confirmed",
    "failed": "Turn failed",
}


def number(value):
    """Keep the decimal comma: the frozen decimal benchmark checks this round trip."""
    if value == 0:
        return "0"
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", ",")


def shown(value):
    return number(value).replace(",", ".")


def remaining(current, target):
    difference = margin(target, current)
    unit = "point" if difference.copy_abs() == 1 else "points"
    if difference < 0:
        return f"Exceeded by {shown(difference.copy_abs())} {unit}"
    if difference == 0:
        return "Threshold reached"
    return f"{shown(difference)} {unit} left"


def token_line(usage):
    if not usage:
        return "Session tokens unavailable"
    return (f"{usage['totalTokens']} tokens · {usage['inputTokens']} input"
            f" · {usage['outputTokens']} output")


def coarse(budget):
    """Warn when whole-number readings can only stop the session well after the chosen share."""
    for label, initial, _, target in budget.readings():
        stop = target.to_integral_value(rounding=ROUND_CEILING)
        left = margin(100, initial)
        if initial != initial.to_integral_value() or stop == target or not left:
            continue
        share = (margin(stop, initial) * 100 / left).to_integral_value(rounding=ROUND_HALF_UP)
        if share >= 2 * budget.fraction:
            yield (f"{label} · With whole-number readings this budget stops at {shown(stop)}% used, "
                   f"{share}% of what is left instead of {shown(budget.fraction)}%. "
                   "Add --max-tokens for a finer limit.")


def display(budget, status, usage=None, *, verified=True):
    import sys
    print(f"\nTask Budget  /  {STATUS[status]}  /  {shown(budget.fraction)}% of remaining quota",
          file=sys.stderr)
    if status not in ("start", "check"):
        print(token_line(usage), file=sys.stderr)
    if not verified:
        print("Last available reading · Final quota not verified", file=sys.stderr)
    print("Shared quota       Start → Now      Limit     Margin", file=sys.stderr)
    for label, initial, current, target in budget.readings():
        change = f"{shown(initial)}% → {shown(current)}%"
        print(f"{label:<18} {change:<16} {shown(target) + '%':<9} {remaining(current, target)}",
              file=sys.stderr)
    if status in ("start", "check"):
        for warning in coarse(budget):
            print(warning, file=sys.stderr)
    print(file=sys.stderr, flush=True)


def save_report(path, budget, status, usage):
    rows = []
    comparisons = []
    for label, initial, current, target in budget.readings():
        rows.append(f"""<section>
          <h2>{label}<span>{shown(current)}% used</span></h2>
          <div class="track" role="img" aria-label="Quota used {shown(current)}%, threshold {shown(target)}%">
            <div class="used" style="width:{current}%"></div>
            <div class="limit" style="left:{target}%"></div>
          </div>
          <p>Start {shown(initial)}% · Threshold {shown(target)}%</p>
          <strong>{remaining(current, target)}</strong>
        </section>""")
        cells = []
        for fraction in (5, 10):
            limit = threshold(initial, fraction)
            cells.append(f"<td>{shown(limit)}%<small>{remaining(current, limit)}</small></td>")
        comparisons.append(f"<tr><th scope='row'>{label}</th>{''.join(cells)}</tr>")
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d · %H:%M:%S %Z")
    tokens = token_line(usage) if status != "check" else "Quota reading without generation"
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    output = template.format(stamp=escape(stamp), title=STATUS[status], tokens=tokens,
                             fraction=shown(budget.fraction), rows="".join(rows),
                             comparisons="".join(comparisons))
    with path.open("x", encoding="utf-8") as file:
        file.write(output)
