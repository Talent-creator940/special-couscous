# TalentC 8_predictive_robot_brain.py v2 FINAL LAUNCH
# Sequence detection + linear regression + Holt smoothing + robotics helper
import re, math, statistics

def health_check():
    return {"predictive": "v2", "methods": ["arithmetic", "geometric",
            "squares", "fibonacci", "linear_regression", "holt"]}

def _numbers(q):
    text = str(q or "")
    # Only take numbers after predict/forecast/sequence, else all numbers
    m = re.search(r"(?:predict|forecast|sequence|next|numbers?)\s*[:\-]?\s*(.+)",
                  text, re.I)
    source = m.group(1) if m else text
    nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", source)]
    return nums[:50]

def _fmt(x):
    return str(int(x)) if float(x).is_integer() else f"{x:.2f}"

def _linear_regression(y):
    n = len(y)
    x = list(range(n))
    mx, my = statistics.mean(x), statistics.mean(y)
    denom = sum((i - mx) ** 2 for i in x)
    slope = sum((x[i] - mx) * (y[i] - my) for i in range(n)) / denom if denom else 0
    intercept = my - slope * mx
    predicted = [intercept + slope * i for i in x]
    ss_res = sum((y[i] - predicted[i]) ** 2 for i in range(n))
    ss_tot = sum((v - my) ** 2 for v in y)
    r2 = 1 - ss_res / ss_tot if ss_tot else 1.0
    mae = statistics.mean(abs(y[i] - predicted[i]) for i in range(n))
    return slope, intercept, r2, mae

def _holt(y, steps=3, alpha=0.6, beta=0.3):
    level, trend = y[0], (y[1] - y[0] if len(y) > 1 else 0)
    for value in y[1:]:
        prev_level = level
        level = alpha * value + (1 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1 - beta) * trend
    return [level + trend * (i + 1) for i in range(steps)]

def predict_brain(q):
    numbers = _numbers(q)
    if len(numbers) < 2:
        return ("Type predict with numbers, e.g. 'predict: 10,12,15,19' "
                "or 'predict: 2,4,8,16'")
    n = numbers

    # Arithmetic sequence
    diffs = [n[i + 1] - n[i] for i in range(len(n) - 1)]
    if len(n) >= 3 and all(abs(d - diffs[0]) < 1e-9 for d in diffs):
        nxt = [n[-1] + diffs[0] * i for i in (1, 2, 3)]
        return (f"Numbers: {[_fmt(x) for x in n]}\n"
                f"Pattern: arithmetic, add {_fmt(diffs[0])} each time\n"
                f"Next: {', '.join(_fmt(x) for x in nxt)}\nConfidence: high")

    # Geometric sequence
    if len(n) >= 3 and all(v != 0 for v in n):
        ratios = [n[i + 1] / n[i] for i in range(len(n) - 1)]
        if all(abs(r - ratios[0]) < 1e-9 for r in ratios):
            nxt = [n[-1] * ratios[0] ** i for i in (1, 2, 3)]
            return (f"Numbers: {[_fmt(x) for x in n]}\n"
                    f"Pattern: geometric, multiply by {_fmt(ratios[0])} each time\n"
                    f"Next: {', '.join(_fmt(x) for x in nxt)}\nConfidence: high")

    # Squares / cubes offset check
    roots = [math.sqrt(v) if v >= 0 else None for v in n]
    if len(n) >= 3 and all(r is not None and abs(r - round(r)) < 1e-9 for r in roots):
        root_diffs = [roots[i + 1] - roots[i] for i in range(len(roots) - 1)]
        if all(abs(d - root_diffs[0]) < 1e-9 for d in root_diffs):
            nxt = [(roots[-1] + root_diffs[0] * i) ** 2 for i in (1, 2, 3)]
            return (f"Numbers: {[_fmt(x) for x in n]}\nPattern: square numbers\n"
                    f"Next: {', '.join(_fmt(x) for x in nxt)}\nConfidence: high")

    # Fibonacci-like
    if len(n) >= 4 and all(abs(n[i] - (n[i - 1] + n[i - 2])) < 1e-9
                           for i in range(2, len(n))):
        a, b, nxt = n[-2], n[-1], []
        for _ in range(3):
            a, b = b, a + b
            nxt.append(b)
        return (f"Numbers: {[_fmt(x) for x in n]}\n"
                f"Pattern: Fibonacci, add previous two\n"
                f"Next: {', '.join(_fmt(x) for x in nxt)}\nConfidence: high")

    # General forecast: regression + Holt + moving average ensemble
    slope, intercept, r2, mae = _linear_regression(n)
    regression_next = [intercept + slope * (len(n) + i) for i in range(3)]
    holt_next = _holt(n, 3)
    moving_avg = statistics.mean(n[-3:])
    ensemble = [(regression_next[i] + holt_next[i]) / 2 for i in range(3)]
    trend_word = "rising" if slope > 0.01 else "falling" if slope < -0.01 else "flat"
    confidence = "high" if r2 >= 0.85 else "medium" if r2 >= 0.5 else "low"
    return (
        f"Numbers: {[_fmt(x) for x in n]}\n"
        f"Trend: {trend_word}, slope {_fmt(slope)} per step, R² {r2:.2f}\n"
        f"Moving average (last 3): {_fmt(moving_avg)}\n"
        f"Forecast next 3: {', '.join(_fmt(x) for x in ensemble)}\n"
        f"Likely range next: {_fmt(ensemble[0] - mae)} to {_fmt(ensemble[0] + mae)}\n"
        f"Confidence: {confidence}. More numbers = better prediction. "
        "This is estimate, not guarantee."
    )

def robot_brain(q, backup=None):
    if backup and hasattr(backup, "gsk_backup"):
        answer = backup.gsk_backup(
            "Robotics project help. Give parts, sensors, motors, power, "
            "simple code idea, safety, cheap materials in Zimbabwe: " + str(q))
        if answer:
            return answer
    return (
        "🤖 Robotics project plan:\n"
        f"Project: {str(q)[:200]}\n"
        "Parts: Arduino Uno/Nano or ESP32, L298N motor driver, 2 DC motors + wheels, "
        "HC-SR04 ultrasonic sensor, battery pack 7.4V-12V, jumper wires, cardboard/wood chassis\n"
        "Power: battery to motor driver, separate 5V to Arduino. Never power motors from Arduino 5V pin.\n"
        "Code idea: read distance sensor, if obstacle < 20cm stop and turn, else move forward.\n"
        "Safety: disconnect battery when wiring, check + and -, no water near electronics.\n"
        "Cheap in Zimbabwe: old toy car motors, phone power bank, cardboard, bottle-cap wheels.\n"
        "Tell me exact robot you want, e.g. line follower, obstacle avoider, solar car."
    )

# Router compatibility
def respond(q, context=""):
    low = str(q or "").lower()
    if any(w in low for w in ["robot", "arduino", "sensor", "motor", "esp32"]):
        return robot_brain(q)
    if _numbers(q):
        return predict_brain(q)
    return ("I can predict number patterns and help robotics. "
            "Try 'predict: 10,12,15,19' or 'robot line follower'")

def answer(q, context=""):
    return respond(q, context)

def predict(q, context=""):
    return predict_brain(q)

def forecast(q, context=""):
    return predict_brain(q)
