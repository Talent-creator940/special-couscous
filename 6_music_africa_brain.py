# TalentC 6_music_africa_brain.py v2 FINAL LAUNCH
# iTunes + Deezer + MusicBrainz + Jamendo, parallel + cache + dedupe
import os, re, time, threading, urllib.request, urllib.parse, json
from concurrent.futures import ThreadPoolExecutor, as_completed

CONTACT = os.getenv("TALENTC_CONTACT", "talentc@example.com")
H = {"User-Agent": f"TalentC/2.0 ({CONTACT})", "Accept": "application/json"}
CACHE = {}
CACHE_TTL = 3600
_mb_lock = threading.Lock()
_mb_last = [0.0]

def health_check():
    return {"music": "v2", "jamendo_key_set": bool(os.getenv("JAMENDO_CLIENT_ID")),
            "cache_items": len(CACHE)}

def _get(url, params):
    try:
        full = url + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(full, headers=H)
        with urllib.request.urlopen(req, timeout=8) as r:
            if r.status != 200:
                return {}
            return json.loads(r.read().decode(errors="ignore"))
    except Exception as e:
        print("MUSIC API ERROR:", url, str(e)[:120])
        return {}

def _clean_query(q):
    q = str(q or "").strip()
    q = re.sub(r"^(music|song|songs|play|search|find|lyrics of|lyrics)\s*[:\-]?\s*",
               "", q, flags=re.I)
    q = re.sub(r"\b(song|music|lyrics|album)\b\s*$", "", q, flags=re.I)
    return q.strip(" ?")[:120]

def _row(title, artist, source, extra=""):
    title, artist = str(title or "").strip(), str(artist or "").strip()
    if not title:
        return None
    return {"title": title, "artist": artist, "source": source,
            "extra": str(extra or "").strip(),
            "key": re.sub(r"[^a-z0-9]+", "", (title + artist).lower())}

def _jamendo(name):
    client_id = os.getenv("JAMENDO_CLIENT_ID", "").strip()
    if not client_id:
        return []
    d = _get("https://api.jamendo.com/v3.0/tracks/", {
        "client_id": client_id, "format": "json", "limit": 5, "namesearch": name})
    return [r for r in (_row(x.get("name"), x.get("artist_name"), "Jamendo",
                             x.get("audio", "")) for x in d.get("results", [])) if r]

def _itunes(name):
    d = _get("https://itunes.apple.com/search",
             {"term": name, "entity": "song", "limit": 5, "country": "ZW"})
    if not d.get("results"):
        d = _get("https://itunes.apple.com/search",
                 {"term": name, "entity": "song", "limit": 5})
    rows = []
    for x in d.get("results", []):
        extra = " | ".join(y for y in [
            x.get("collectionName", ""), (x.get("releaseDate", "") or "")[:4],
            x.get("primaryGenreName", ""),
            ("Preview: " + x["previewUrl"]) if x.get("previewUrl") else ""] if y)
        r = _row(x.get("trackName"), x.get("artistName"), "iTunes", extra)
        if r:
            rows.append(r)
    return rows

def _deezer(name):
    d = _get("https://api.deezer.com/search", {"q": name, "limit": 5})
    rows = []
    for x in d.get("data", []):
        artist = (x.get("artist") or {}).get("name", "")
        album = (x.get("album") or {}).get("title", "")
        extra = " | ".join(y for y in [
            album, ("Preview: " + x["preview"]) if x.get("preview") else ""] if y)
        r = _row(x.get("title"), artist, "Deezer", extra)
        if r:
            rows.append(r)
    return rows

def _musicbrainz(name):
    # Strict 1 request/second per IP
    with _mb_lock:
        wait = 1.1 - (time.time() - _mb_last[0])
        if wait > 0:
            time.sleep(wait)
        _mb_last[0] = time.time()
    d = _get("https://musicbrainz.org/ws/2/recording/",
             {"query": name, "fmt": "json", "limit": 3})
    rows = []
    for x in d.get("recordings", []):
        credits = x.get("artist-credit") or []
        artist = ", ".join(c.get("name", "") for c in credits if isinstance(c, dict))
        r = _row(x.get("title"), artist, "MusicBrainz",
                 (x.get("first-release-date", "") or "")[:4])
        if r:
            rows.append(r)
    return rows

def music_brain(name):
    name = _clean_query(name)
    if not name:
        return "Type music name, e.g. 'music Holy Ten' or 'song Jerusalema'"
    cache_key = name.lower()
    cached = CACHE.get(cache_key)
    if cached and time.time() - cached[0] < CACHE_TTL:
        return cached[1]

    rows = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futures = [ex.submit(fn, name) for fn in (_itunes, _deezer, _jamendo, _musicbrainz)]
        for f in as_completed(futures):
            try:
                rows += f.result(timeout=12) or []
            except Exception:
                pass

    # Dedupe same title+artist, keep row with most info
    best = {}
    for r in rows:
        old = best.get(r["key"])
        if not old or len(r["extra"]) > len(old["extra"]):
            best[r["key"]] = r
    rows = list(best.values())[:8]

    if not rows:
        result = f"No music found for {name}. Check spelling, or try artist name only."
    else:
        lines = [f"🎵 Music results for {name}:"]
        for i, r in enumerate(rows, 1):
            line = f"{i}. {r['title']}"
            if r["artist"]:
                line += f" by {r['artist']}"
            line += f" [{r['source']}]"
            if r["extra"]:
                line += f"\n   {r['extra']}"
            lines.append(line)
        lines.append("Note: previews are 30 seconds. Full lyrics are copyrighted, I can summarise a song instead.")
        result = "\n".join(lines)[:2500]

    if len(CACHE) > 200:
        CACHE.clear()
    CACHE[cache_key] = (time.time(), result)
    return result

def africa_ai(q, backup=None):
    if backup and hasattr(backup, "gsk_backup"):
        return backup.gsk_backup(
            "Answer with Africa and Zimbabwe focus, clear and factual: " + str(q))
    return music_brain(q)

# Router compatibility
def respond(q, context=""):
    return music_brain(q)

def answer(q, context=""):
    return music_brain(q)

def music_answer(q, context=""):
    return music_brain(q)

def search_music(q, context=""):
    return music_brain(q)
