# TalentC 9_router_brain.py - clean routing, free brains only
import re

# messages from analysing brain that must be shown as-is, never searched
PASSTHROUGH = (
    "voice note received", "pdf received but", "could not read",
    "unsupported file", "file too big", "no file received",
    "extraction failed", "i could not read text clearly",
    "image received:",
)

FOOTER_PATTERNS = [
    r"\n*\s*🧠.*$",                       # brain label
    r"\n*\s*✅?\s*\d+\s*\+\s*\d+\s*verified.*$",  # 1+4 verified
    r"\n*\s*verified by.*$",
    r"\n*\s*brain\s*:\s*\S+.*$",
]

def _clean_answer(text):
    t = (text or "").strip()
    for pat in FOOTER_PATTERNS:
        t = re.sub(pat, "", t, flags=re.I | re.S).strip()
    return t or "I found nothing clear. Try simpler words."

def route(q, B, context=""):
    q = (q or "").strip()
    context = (context or "").strip()

    # analysing brain error / instruction: pass through, don't web-search it
    if context and context.lower().startswith(PASSTHROUGH):
        return _clean_answer(context), ""
    if q.lower().startswith(PASSTHROUGH):
        return _clean_answer(q), ""

    if not q and not context:
        return "Type a question, or upload a photo/PDF of your notes.", ""

    # safety brain if present, only blocks, never answers
    try:
        safety = B.get("safety")
        if safety and hasattr(safety, "check"):
            verdict = safety.check(q)
            if isinstance(verdict, str) and verdict.strip():
                return _clean_answer(verdict), ""
    except Exception:
        pass

    # ONE path only: responding brain (free search + Wikipedia + books)
    # memory / dataset / verifier deliberately NOT used: they caused wrong-topic answers
    try:
        answer = B["responding"].respond(q, context=context)
    except TypeError:
        # old responding signature without context
        answer = B["responding"].respond((q + "\n\n" + context).strip())
    except Exception:
        return "Something failed. Wait 1 minute and try again.", ""

    return _clean_answer(answer), ""   # empty brain = no 🧠 label in UI
