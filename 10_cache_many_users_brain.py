# TalentC 10_cache_many_users_brain.py
# Bounded LRU+TTL cache + sliding-window rate limit, thread-safe
import os, re, threading, time
from collections import OrderedDict, deque

MAX_CACHE = int(os.getenv("CACHE_MAX_ITEMS", "500"))
CACHE_TTL = int(os.getenv("CACHE_TTL_SECONDS", "21600"))  # 6 hours
MAX_USERS = int(os.getenv("CACHE_MAX_USERS", "5000"))
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "120"))
BURST_LIMIT = int(os.getenv("BURST_LIMIT", "20"))       # per minute

CACHE = OrderedDict()
USERS = OrderedDict()
LOCK = threading.RLock()
STATS = {"hits": 0, "misses": 0, "blocked": 0}

TIME_SENSITIVE = ["today", "latest", "news", "current", "now",
                  "weather", "price", "exchange rate", "score"]
BAD_ANSWERS = ["found nothing clear", "something failed", "waking up",
               "could not read", "daily limit", "try again"]

def health_check():
    with LOCK:
        return {"cache": "lru-ttl", "items": len(CACHE), "max_items": MAX_CACHE,
                "users_tracked": len(USERS), **STATS}

def _key(q):
    q = re.sub(r"[^a-z0-9 ]+", " ", str(q or "").lower())
    return " ".join(q.split())[:300]

def _is_time_sensitive(q):
    low = str(q or "").lower()
    return any(w in low for w in TIME_SENSITIVE)

def cache_get(q):
    key = _key(q)
    if not key or _is_time_sensitive(q):
        return ""
    with LOCK:
        item = CACHE.get(key)
        if not item:
            STATS["misses"] += 1
            return ""
        answer, saved_at = item
        if time.time() - saved_at >= CACHE_TTL:
            CACHE.pop(key, None)
            STATS["misses"] += 1
            return ""
        CACHE.move_to_end(key)
        STATS["hits"] += 1
        return answer

def cache_put(q, answer):
    key = _key(q)
    answer = str(answer or "").strip()
    if not key or len(answer) < 20 or _is_time_sensitive(q):
        return False
    if any(b in answer.lower() for b in BAD_ANSWERS):
        return False
    with LOCK:
        CACHE[key] = (answer[:6000], time.time())
        CACHE.move_to_end(key)
        while len(CACHE) > MAX_CACHE:
            CACHE.popitem(last=False)
        return True

def cache_delete(q):
    with LOCK:
        return CACHE.pop(_key(q), None) is not None

def cache_clear():
    with LOCK:
        CACHE.clear()

def allowed(ip, limit=None):
    limit = int(limit or DAILY_LIMIT)
    now = time.time()
    ip = str(ip or "unknown")[:100]
    with LOCK:
        hits = USERS.get(ip)
        if hits is None:
            hits = deque()
            USERS[ip] = hits
        USERS.move_to_end(ip)

        while hits and now - hits[0] >= 86400:
            hits.popleft()

        # Burst protection: max per minute
        recent = sum(1 for t in hits if now - t < 60)
        if recent >= BURST_LIMIT or len(hits) >= limit:
            STATS["blocked"] += 1
            return False

        hits.append(now)

        # Bound memory: evict oldest idle users
        while len(USERS) > MAX_USERS:
            old_ip, old_hits = next(iter(USERS.items()))
            if old_ip == ip:
                break
            USERS.popitem(last=False)
        return True

def remaining(ip, limit=None):
    limit = int(limit or DAILY_LIMIT)
    now = time.time()
    with LOCK:
        hits = USERS.get(str(ip or "unknown"), deque())
        used = sum(1 for t in hits if now - t < 86400)
        return max(0, limit - used)

def cleanup():
    now = time.time()
    with LOCK:
        expired = [k for k, (_, t) in CACHE.items() if now - t >= CACHE_TTL]
        for k in expired:
            CACHE.pop(k, None)
        idle = [ip for ip, hits in USERS.items()
                if not hits or now - hits[-1] >= 86400]
        for ip in idle:
            USERS.pop(ip, None)
        return {"expired_cache": len(expired), "idle_users": len(idle)}

def cache_stats():
    with LOCK:
        total = STATS["hits"] + STATS["misses"]
        hit_rate = round(STATS["hits"] / total * 100) if total else 0
        return (f"Cache: {len(CACHE)}/{MAX_CACHE} answers, hit rate {hit_rate}%, "
                f"users tracked: {len(USERS)}, blocked: {STATS['blocked']}")
