# TalentC Premium Vision
import threading, time
from collections import defaultdict

CACHE = {}
USERS = defaultdict(list)
LOCK = threading.Lock()

def cache_get(q):
    item = CACHE.get(str(q).lower().strip())
    if item and time.time() - item[1] < 86400:
        return item[0]
    return ""

def cache_put(q, answer):
    if not answer:
        return
    with LOCK:
        CACHE[str(q).lower().strip()] = (str(answer), time.time())

def allowed(ip, limit=120):
    now = time.time()
    ip = str(ip or "unknown")
    with LOCK:
        USERS[ip] = [t for t in USERS[ip] if now - t < 86400]
        if len(USERS[ip]) >= limit:
            return False
        USERS[ip].append(now)
        return True

def cache_stats():
    return f"Cache: {len(CACHE)} answers, users today: {len(USERS)}"