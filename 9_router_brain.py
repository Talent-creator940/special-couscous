# TalentC 9_router_brain.py v2 FINAL LAUNCH
# Intent routing + timeout + circuit breaker + fallback chain
import re, time, threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout

PASSTHROUGH = (
    "voice note received", "pdf received but", "could not read",
    "unsupported file", "file too big", "no file received",
    "extraction failed", "i could not read text clearly",
    "ocr_not_installed", "ocr_failed",
)

FOOTER_PATTERNS = [
    r"\n\s*🧠[^\n]*$",
    r"\n\s*✅?\s*\d+\s*\+\s*\d+\s*verified[^\n]*$",
    r"\n\s*verified by[^\n]*$",
    r"\n\s*brain\s*:\s*\S+[^\n]*$",
]

# Circuit breaker per brain: 3 failures -> skip 60s
_breaker = {}
_lock = threading.Lock()

def health_check():
    now = time.time()
    return {"router": "v2",
            "circuit_open": {k: round(v["open_until"] - now)
                             for k, v in _breaker.items() if v["open_until"] > now}}

def _breaker_ok(name):
    with _lock:
        state = _breaker.get(name)
        return not state or time.time() >= state["open_until"]

def _breaker_result(name, success):
    with _lock:
        state = _breaker.setdefault(name, {"failures": 0, "open_until": 0})
        if success:
            state["failures"] = 0; state["open_until"] = 0
        else:
            state["failures"] += 1
            if state["failures"] >= 3:
                state["open_until"] = time.time() + 60
                state["failures"] = 0
                print(f"ROUTER: circuit open for {name}, skip 60s")

def _clean_answer(text):
    t = str(text or "").strip()
    for pat in FOOTER_PATTERNS:
        t = re.sub(pat, "", t, flags=re.I).strip()
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t

def _is_bad_answer(t):
    low = (t or "").lower()
    return (not t or len(t) < 3 or
            "something failed" in low or
            "waking up" in low or
            "found nothing clear" in low)

def classify(q, context=""):
    low = (q or "").lower()
    if context:
        return "upload"
    if any(w in low for w in ["song", "music", "lyrics", "album", "artist",
                              "singer", "amapiano", "zimdancehall", "gospel song"]):
        return "music"
    if any(w in low for w in ["predict", "prediction", "forecast", "will win",
                              "exam tips", "likely questions", "pass rate"]):
        return "predict"
    if any(w in low for w in ["syllabus", "past paper", "zimsec", "cambridge",
                              "marking scheme", "examiner report"]):
        return "teacher"
    if any(w in low for w in ["latest", "today", "news", "current", "2026", "2027",
                              "price of", "exchange rate"]):
        return "online"
    return "general"

def _call_with_timeout(fn, timeout=45):
    with ThreadPoolExecutor(max_workers=1) as ex:
        future = ex.submit(fn)
        return future.result(timeout=timeout)

def _try_brain(name, module, q, context, methods):
    if not module or not _breaker_ok(name):
        return ""
    for method_name in methods:
        fn = getattr(module, method_name, None)
        if not callable(fn):
            continue
        try:
            def call():
                try:
                    return fn(q, context=context)
                except TypeError:
                    try:
                        return fn(q, context)
                    except TypeError:
                        return fn(q)
            result = _call_with_timeout(call, timeout=50)
            if isinstance(result, (tuple, list)):
                result = result[0] if result else ""
            text = _clean_answer(result)
            if not _is_bad_answer(text):
                _breaker_result(name, True)
                return text
            # Bad/empty answer: try next method, not failure yet
        except FutureTimeout:
            print(f"ROUTER: {name}.{method_name} timeout")
            _breaker_result(name, False)
            return ""
        except Exception as e:
            print(f"ROUTER: {name}.{method_name} error:", str(e)[:150])
            _breaker_result(name, False)
            return ""
    return ""

def _safety_block(B, q, context):
    safety = (B or {}).get("safety")
    if not safety:
        return ""
    text = (q + "\n" + context[:2000]).strip()
    for method_name in ("safety_check", "check"):
        fn = getattr(safety, method_name, None)
        if not callable(fn):
            continue
        try:
            verdict = fn(text)
            if isinstance(verdict, str) and verdict.strip():
                return _clean_answer(verdict)
            return ""
        except Exception as e:
            print("ROUTER SAFETY ERROR:", str(e)[:120])
            return ""
    return ""

def route(q, B, context=""):
    q = str(q or "").strip()
    context = str(context or "").strip()
    B = B or {}

    if context and context.lower().startswith(PASSTHROUGH):
        return _clean_answer(context), ""
    if q.lower().startswith(PASSTHROUGH):
        return _clean_answer(q), ""
    if not q and not context:
        return "Type a question, or upload a photo/PDF of your notes.", ""
    if not q:
        q = "Explain this"

    blocked = _safety_block(B, q, context)
    if blocked:
        return blocked, ""

    intent = classify(q, context)
    print("ROUTER intent:", intent, "| q:", q[:80])

    # Ordered fallback chain per intent
    chains = {
        "upload":  [("responding", ["respond", "answer", "reply"]),
                    ("brain", ["respond", "answer", "search", "online_answer"]),
                    ("backup", ["respond", "answer", "backup_answer"])],
        "music":   [("music", ["respond", "answer", "music_answer", "search_music"]),
                    ("responding", ["respond", "answer"]),
                    ("brain", ["respond", "answer", "search"])],
        "predict": [("predict", ["respond", "answer", "predict", "forecast"]),
                    ("responding", ["respond", "answer"])],
        "teacher": [("scraper", ["respond", "answer", "teacher_answer", "search"]),
                    ("responding", ["respond", "answer"]),
                    ("brain", ["respond", "answer", "search"])],
        "online":  [("brain", ["respond", "answer", "search", "online_answer"]),
                    ("responding", ["respond", "answer"]),
                    ("backup", ["respond", "answer", "backup_answer"])],
        "general": [("responding", ["respond", "answer", "reply"]),
                    ("brain", ["respond", "answer", "search", "online_answer"]),
                    ("backup", ["respond", "answer", "backup_answer"])],
    }

    for brain_name, methods in chains.get(intent, chains["general"]):
        answer = _try_brain(brain_name, B.get(brain_name), q, context, methods)
        if answer:
            return answer, ""

    return ("I searched, but found nothing clear. Try simpler words, "
            "e.g. 'photosynthesis', or send a clearer photo."), ""

def answer(q, B, context=""):
    return route(q, B, context)[0]
