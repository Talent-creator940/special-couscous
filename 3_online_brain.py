# TalentC Premium Vision
import hashlib, json, os, re, threading, time

FILE = os.getenv("BRAIN_FILE", "brain_memory.json")
LOCK = threading.Lock()
MEMORY = {}

def norm(q):
    return " ".join(str(q).lower().split())

def key(q):
    return hashlib.sha256(norm(q).encode()).hexdigest()

def load():
    global MEMORY
    try:
        with open(FILE, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            MEMORY = data
    except Exception:
        pass
    return MEMORY

def save():
    try:
        tmp = FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(MEMORY, f)
        os.replace(tmp, FILE)
    except Exception:
        pass

def brain_get(q):
    load()
    item = MEMORY.get(key(q))
    if item and item.get("score", 0) > -2:
        return item.get("answer", "")
    words = set(re.findall(r"[a-z0-9]+", norm(q)))
    if not words:
        return ""
    best = ""
    best_score = 0
    needed = max(2, len(words) // 2)
    for item in MEMORY.values():
        old_words = set(re.findall(r"[a-z0-9]+", norm(item.get("q", ""))))
        hits = len(words & old_words)
        if hits > best_score and hits >= needed and item.get("score", 0) > -2:
            best = item.get("answer", "")
            best_score = hits
    return best

def brain_learn(q, answer, source="ai"):
    if not q or not answer:
        return
    with LOCK:
        load()
        MEMORY[key(q)] = {
            "q": str(q),
            "answer": str(answer)[:4000],
            "source": source,
            "score": 1,
            "time": time.time(),
        }
        save()

def brain_feedback(q, good):
    with LOCK:
        load()
        item = MEMORY.get(key(q))
        if item:
            item["score"] = item.get("score", 0) + (1 if good else -1)
            save()

def brain_stats():
    load()
    return f"Premium Vision memory: {len(MEMORY)} answers saved."

def all_data():
    load()
    return dict(MEMORY)

load()