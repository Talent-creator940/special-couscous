# TalentC 7_dataset_model_brain.py v2 FINAL LAUNCH
# Clean dataset export: dedupe + PII scrub + quality filter + JSONL messages
import json, re, hashlib

SYSTEM = "You are TalentC AI, Zimbabwe study assistant. Answer clear and step by step."
BAD = ["found nothing clear", "something failed", "waking up",
       "could not read", "daily limit", "try again in 1 minute"]

def health_check():
    return {"dataset": "v2", "format": "jsonl-messages"}

def _scrub(text):
    t = str(text or "")
    t = re.sub(r"gsk_[A-Za-z0-9_\-]+", "[API_KEY]", t)
    t = re.sub(r"sk-[A-Za-z0-9_\-]{10,}", "[API_KEY]", t)
    t = re.sub(r"[\w\.\-]+@[\w\.\-]+\.\w+", "[EMAIL]", t)
    t = re.sub(r"(\+263|0)(7[0-9])\s?\d{3}\s?\d{4}\b", "[PHONE]", t)
    t = re.sub(r"\b\d{2}-\d{6,7}-[A-Z]-\d{2}\b", "[ID]", t)  # Zim ID style
    return re.sub(r"\s+", " ", t).strip()

def _quality(question, answer):
    if len(question) < 5 or len(answer) < 30 or len(answer) > 4000:
        return 0.0
    if any(b in answer.lower() for b in BAD):
        return 0.0
    words = re.findall(r"[a-z]+", answer.lower())
    if not words:
        return 0.0
    diversity = len(set(words)) / len(words)
    alpha = sum(c.isalpha() or c.isspace() for c in answer) / max(len(answer), 1)
    length_score = min(len(answer) / 300, 1.0)
    return round(diversity * 0.4 + alpha * 0.3 + length_score * 0.3, 3)

def model_answer(q, a):
    a = _scrub(a)
    return a if _quality(_scrub(q), a) > 0 else ""

def rows(brain, min_score=1, min_quality=0.35):
    out, seen = [], set()
    try:
        data = brain.all_data() if brain and hasattr(brain, "all_data") else {}
    except Exception as e:
        print("DATASET ERROR:", str(e)[:120])
        return out
    if not isinstance(data, dict):
        return out
    for value in data.values():
        if not isinstance(value, dict):
            continue
        if value.get("score", 0) < min_score:
            continue
        question = _scrub(value.get("q", ""))
        answer = _scrub(value.get("answer", ""))
        quality = _quality(question, answer)
        if quality < min_quality:
            continue
        dedupe_key = hashlib.sha256(
            re.sub(r"[^a-z0-9 ]", "", question.lower()).encode()).hexdigest()
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        out.append({
            "prompt": question,
            "answer": answer,
            "source": str(value.get("source", "talentc"))[:50],
            "quality": quality,
            "score": value.get("score", 0),
        })
    return sorted(out, key=lambda x: x["quality"], reverse=True)

def to_messages(row):
    return {"messages": [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": row["prompt"]},
        {"role": "assistant", "content": row["answer"]},
    ]}

def export_jsonl(brain):
    return "\n".join(json.dumps(to_messages(r), ensure_ascii=False)
                     for r in rows(brain))

def train_val_split(brain, val_ratio=0.1):
    train, val = [], []
    for row in rows(brain):
        # Deterministic split by hash, same row always same side, no leakage
        h = int(hashlib.sha256(row["prompt"].lower().encode()).hexdigest()[:8], 16)
        (val if h % 100 < val_ratio * 100 else train).append(row)
    return train, val

def dataset_stats(brain):
    data = rows(brain)
    sources = {}
    for r in data:
        sources[r["source"]] = sources.get(r["source"], 0) + 1
    avg_q = round(sum(r["quality"] for r in data) / len(data), 3) if data else 0
    return {"rows": len(data), "avg_quality": avg_q, "sources": sources,
            "ready_for_training": len(data) >= 100}

def export_dataset(brain):
    data = rows(brain)
    stats = dataset_stats(brain)
    preview = "\n".join(
        json.dumps(to_messages(r), ensure_ascii=False)[:300] for r in data[:3])
    return (f"TalentC dataset: {stats['rows']} clean rows, "
            f"avg quality {stats['avg_quality']}, sources {stats['sources']}\n"
            f"Ready for training: {stats['ready_for_training']} (need 100+ good rows)\n"
            f"Preview JSONL:\n{preview or 'No clean rows yet. Users must ask questions and give good feedback.'}")
