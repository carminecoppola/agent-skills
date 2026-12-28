from decimal import Decimal, InvalidOperation


WINDOWS = ("primary", "secondary")


def percent(value):
    text = str(value).strip().removesuffix("%").replace(",", ".")
    try:
        number = Decimal(text)
    except InvalidOperation as error:
        raise ValueError("Percentuale non valida") from error
    if not number.is_finite() or not 0 <= number <= 100:
        raise ValueError("Invalid percentage")
    return number


def threshold(initial, fraction):
    initial = percent(initial)
    return initial + (100 - initial) * percent(fraction) / 100


class Budget:
    def __init__(self, snapshot, fraction):
        self.fraction = percent(fraction)
        self.windows = {}
        self.initial = {}
        self.current = {}
        self.targets = {}
        for key in WINDOWS:
            window = snapshot.get(key)
            if not window:
                continue
            self.windows[key] = (window["windowDurationMins"], window["resetsAt"])
            self.initial[key] = percent(window["usedPercent"])
            self.targets[key] = threshold(self.initial[key], self.fraction)
        if not self.windows:
            raise ValueError("No quota windows available")
        self.current = self.initial.copy()

    def readings(self):
        for key, (duration, _) in self.windows.items():
            label = {300: "5 ore", 10080: "7 giorni"}.get(duration, f"{duration} min")
            yield label, self.initial[key], self.current[key], self.targets[key]

    def update(self, snapshot, now, *, sparse=False):
        if any(reset is None or now >= reset for _, reset in self.windows.values()):
            raise ValueError("Quota reset or unknown reset time")
        updates = {}
        for key in WINDOWS:
            window = snapshot.get(key)
            if not window and sparse:
                continue
            if bool(window) != (key in self.windows):
                raise ValueError("Quota windows changed")
            if not window:
                continue
            duration, reset = self.windows[key]
            if (window["windowDurationMins"], window["resetsAt"]) != (duration, reset):
                raise ValueError("Quota window changed")
            used = percent(window["usedPercent"])
            if used < self.current[key]:
                raise ValueError("Quota decreased during the task")
            updates[key] = used
        self.current.update(updates)
        return any(self.current[key] >= limit for key, limit in self.targets.items())
