# TalentC 3_online_brain.py v2 FINAL LAUNCH
# Memory cache brain: exact + strict similar question reuse
# NOTE: Render filesystem is temporary. Memory resets on redeploy/restart.
# Permanent memory needs DATABASE_URL table later.
import hashlib, json, os, re, math, threading, time, shutil
from collections import OrderedDict

FILE = os.getenv("BRAIN_FILE", "/tmp/brain_memory.json")
MAX_ITEMS = int(os.getenv("BRAIN_MAX_ITEMS", "1000"))
TTL_SECONDS = int(os.getenv("BRAIN_TTL_DAYS", "30")) * 86400
LOCK = threading.RLock()
MEMORY = OrderedDict()
_LOADED = False
STATS = {"hits": 0, "misses": 0, "learned": 0}

STOP = set("what is a an the of to in on for and or explain define tell me about please".split())

def norm(q):
    q = str(q or "").lower()
    q = re.sub(r"[^a-z0-9 ]+", " ", q)
    return " ".join(q.split())

def key(q):
    return hashlib.sha256(norm(q).encode()).hexdigest()

def _words(q):
    return {w for w in re.findall(r"[a-z0-9]+", norm(q)) if w not in STOP and len(w) > 2}

def _numbers(q):
    return set(re.findall(r"\d+(?:\.\d+)?", str(q or "")))

def _similarity(a, b):
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / math.sqrt(len(wa) * len(wb))

def _expired(item):
    return time.time() - float(item.get("time", 0)) > TTL_SECONDS

def _prune_locked():
    expired = [k for k, v in MEMORY.items()
               if not isinstance(v, dict) or _expired(v) or v.get("score", 0) <= -2]
    for k in expired:
        MEMORY.pop(k, None)
    while len(MEMORY) > MAX_ITEMS:
        MEMORY.popitem(last=False)  # LRU evict oldest

def load(force=False):
    global MEMORY, _LOADED
    with LOCK:
        if _LOADED and not force:
            return MEMORY
        for path in (FILE, FILE + ".bak"):
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    MEMORY = OrderedDict(
                        (k, v) for k, v in sorted(
                            data.items(),
                            key=lambda x: x[1].get("last_used", x[1].get("time", 0))
                            if isinstance(x[1], dict) else 0))
                    break
            except Exception:
                continue
        _prune_locked()
        _LOADED = True
        return MEMORY

def save():
    with LOCK:
        try:
            folder = os.path.dirname(FILE)
            if folder:
                os.makedirs(folder, exist_ok=True)
            if os.path.exists(FILE):
                shutil.copy2(FILE, FILE + ".bak")
            tmp = f"{FILE}.{os.getpid()}.{threading.get_ident()}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(dict(MEMORY), f, ensure_ascii=False)
                f.flush(); os.fsync(f.fileno())
            os.replace(tmp, FILE)
            return True
        except Exception as e:
            print("BRAIN SAVE FAILED:", str(e)[:150])
            return False

def brain_get(q):
    if not norm(q):
        return ""
    with LOCK:
        load()
        item = MEMORY.get(key(q))
        if item and not _expired(item) and item.get("score", 0) > -2:
            item["hits"] = item.get("hits", 0) + 1
            item["last_used"] = time.time()
            MEMORY.move_to_end(key(q))
            STATS["hits"] += 1
            return item.get("answer", "")

        # Strict similar match only. Numbers must match exactly.
        q_numbers = _numbers(q)
        best, best_score = "", 0.0
        for item_key, item in list(MEMORY.items()):
            if not isinstance(item, dict) or _expired(item) or item.get("score", 0) <= -2:
                continue
            if _numbers(item.get("q", "")) != q_numbers:
                continue
            score = _similarity(q, item.get("q", ""))
            if score > best_score:
                best, best_score = item.get("answer", ""), score
                best_key = item_key
        if best and best_score >= 0.85:
            MEMORY.move_to_end(best_key)
            STATS["hits"] += 1
            return best
        STATS["misses"] += 1
        return ""

def brain_learn(q, answer, source="ai"):
    q, answer = str(q or "").strip(), str(answer or "").strip()
    if len(q) < 3 or len(answer) < 10:
        return False
    low = answer.lower()
    if any(x in low for x in ["found nothing clear", "something failed",
                              "waking up", "could not read"]):
        return False
    with LOCK:
        load()
        k = key(q)
        old = MEMORY.get(k, {})
        MEMORY[k] = {
            "q": q[:500],
            "answer": answer[:4000],
            "source": str(source)[:50],
            "score": old.get("score", 1),
            "hits": old.get("hits", 0),
            "time": time.time(),
            "last_used": time.time(),
        }
        MEMORY.move_to_end(k)
        _prune_locked()
        STATS["learned"] += 1
        return save()

def brain_feedback(q, good):
    with LOCK:
        load()
        item = MEMORY.get(key(q))
        if not item:
            return False
        item["score"] = item.get("score", 0) + (1 if good else -1)
        if item["score"] <= -2:
            MEMORY.pop(key(q), None)
        return save()

def brain_forget(q):
    with LOCK:
        load()
        removed = MEMORY.pop(key(q), None) is not None
        if removed:
            save()
        return removed

def brain_clear():
    with LOCK:
        MEMORY.clear()
        return save()

def brain_stats():
    with LOCK:
        load()
        return (f"Memory brain: {len(MEMORY)} answers saved, "
                f"{STATS['hits']} hits, {STATS['misses']} misses.")

def health_check():
    with LOCK:
        load()
        return {"online_brain": "memory v2", "items": len(MEMORY),
                "max_items": MAX_ITEMS, "ttl_days": TTL_SECONDS // 86400,
                "file": FILE, **STATS}

def all_data():
    with LOCK:
        load()
        return {k: dict(v) for k, v in MEMORY.items() if isinstance(v, dict)}

# Router compatibility: return memory hit only, empty = router falls back
def respond(q, context=""):
    if context:
        return ""
    return brain_get(q)

def answer(q, context=""):
    return respond(q, context)

def search(q, context=""):
    return respond(q, context)

def online_answer(q, context=""):
    return respond(q, context)

load()
