# TalentC Premium Vision
import os, requests

H = {"User-Agent": "TalentC-AI/Premium"}

def get(url, params):
    try:
        r = requests.get(url, params=params, headers=H, timeout=8)
        if r.ok:
            return r.json()
    except Exception:
        pass
    return {}

def music_brain(name):
    name = str(name or "").strip()
    if not name:
        return "Type music: Holy Ten"
    rows = []

    jamendo_id = os.getenv("JAMENDO_CLIENT_ID", "").strip()
    if jamendo_id:
        d = get("https://api.jamendo.com/v3.0/tracks/", {
            "client_id": jamendo_id, "format": "json", "limit": 5, "namesearch": name
        })
        for x in d.get("results", []):
            rows.append(f"- {x.get('name','')} by {x.get('artist_name','')} [Jamendo] {x.get('audio','')}".strip())

    d = get("https://itunes.apple.com/search", {"term": name, "entity": "song", "limit": 5})
    for x in d.get("results", []):
        rows.append(f"- {x.get('trackName','')} by {x.get('artistName','')} [iTunes]")

    d = get("https://api.deezer.com/search", {"q": name, "limit": 5})
    for x in d.get("data", []):
        artist = (x.get("artist") or {}).get("name", "")
        rows.append(f"- {x.get('title','')} by {artist} [Deezer]")

    d = get("https://musicbrainz.org/ws/2/recording/", {"query": name, "fmt": "json", "limit": 3})
    for x in d.get("recordings", []):
        rows.append(f"- {x.get('title','')} [MusicBrainz]")

    rows = [r for r in dict.fromkeys(rows) if len(r) > 4]
    return "\n".join(rows)[:2000] or ("No music found for " + name)

def africa_ai(q, backup):
    return backup.gsk_backup("Answer with Africa and Zimbabwe focus, clear and factual: " + str(q))