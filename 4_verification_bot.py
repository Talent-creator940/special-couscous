# TalentC Premium Vision
import re

BAD = ["disambiguation", "may refer to", "i don't know", "404", "not found"]

def words(text):
    return set(re.findall(r"[a-z0-9]{3,}", str(text).lower()))

def verification_bot(q, evidence):
    text = str(evidence or "").strip()
    if len(text) < 25:
        return {"ok": False, "answer": "", "score": 0, "sources": 0}
    if any(bad in text.lower() for bad in BAD):
        return {"ok": False, "answer": "", "score": 0, "sources": 0}

    parts = []
    for part in text.split("\n\n"):
        clean_part = re.sub(r"^\[[^\]]+\]\s*", "", part.strip())
        if len(clean_part) > 25:
            parts.append(clean_part)
    if not parts:
        parts = [text]

    # Weather and news are already direct answers, accept them
    if text.startswith("[weather]") or text.startswith("[google-news]"):
        return {"ok": True, "answer": parts[0][:1800], "score": 2, "sources": 1}

    base = words(parts[0])
    score = 1
    for part in parts[1:]:
        if len(base & words(part)) >= 3:
            score += 1

    return {
        "ok": True,
        "answer": parts[0][:1800],
        "score": score,
        "sources": len(parts),
    }