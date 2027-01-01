# TalentC 4_verification_bot.py v2 FINAL LAUNCH
# Relevance + dedupe + cross-source agreement + confidence
import re, math
from urllib.parse import urlparse

BAD_PHRASES = ["disambiguation", "may refer to", "i don't know",
               "no results found", "page not found", "access denied",
               "captcha", "are you a robot"]
STOP = set("what is a an the of to in on for and or explain define tell me about please".split())
TRUSTED = {"wikipedia.org": 3, "wiktionary.org": 2, "gov": 3, "edu": 3,
           "ac.zw": 3, "zimsec.co.zw": 4, "openlibrary.org": 2,
           "archive.org": 2, "gutenberg.org": 2, "openalex.org": 3}

def health_check():
    return {"verification": "v2", "trusted_domains": len(TRUSTED)}

def words(text):
    return {w for w in re.findall(r"[a-z0-9]{3,}", str(text).lower())
            if w not in STOP}

def _numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?", str(text or "")))

def _similarity(a, b):
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / math.sqrt(len(wa) * len(wb))

def _relevance(q, text):
    qw = words(q)
    if not qw:
        return 0.5
    return len(qw & words(text)) / len(qw)

def _source_of(part):
    m = re.match(r"^\[([^\]]+)\]\s*", part)
    if m:
        return m.group(1).lower().strip()
    urls = re.findall(r"https?://[^\s)]+", part)
    if urls:
        return urlparse(urls[0]).netloc.lower().replace("www.", "")
    m = re.search(r"Source:\s*(\S+)", part, re.I)
    if m:
        return m.group(1).lower()
    return "unknown"

def _trust(source):
    for domain, score in TRUSTED.items():
        if source == domain or source.endswith("." + domain) or source.endswith(domain):
            return score
    return 1

def _split_evidence(evidence):
    if isinstance(evidence, (list, tuple)):
        raw_parts = [str(x) for x in evidence]
    else:
        raw_parts = re.split(r"\n\s*\n|(?=\[[a-z0-9\-]+\]\s)", str(evidence or ""))
    parts = []
    for raw in raw_parts:
        part = raw.strip()
        if len(part) < 25:
            continue
        clean = re.sub(r"^\[[^\]]+\]\s*", "", part).strip()
        if any(bad in clean.lower() for bad in BAD_PHRASES):
            continue
        # Dedupe near-identical copies: copies are not independent sources
        if any(_similarity(clean, existing["text"]) > 0.85 for existing in parts):
            continue
        parts.append({"text": clean, "source": _source_of(part),
                      "trust": _trust(_source_of(part))})
    return parts

def verification_bot(q, evidence):
    q = str(q or "").strip()
    text = evidence if isinstance(evidence, str) else "\n\n".join(map(str, evidence or []))
    if len(str(text).strip()) < 25:
        return {"ok": False, "answer": "", "score": 0, "sources": 0,
                "confidence": "none", "reason": "evidence too short"}

    direct = str(text).strip().lower().startswith(("[weather]", "[google-news]"))
    parts = _split_evidence(evidence)
    if not parts:
        return {"ok": False, "answer": "", "score": 0, "sources": 0,
                "confidence": "none", "reason": "no clean evidence"}

    for part in parts:
        part["relevance"] = _relevance(q, part["text"]) if q else 0.5
        part["rank"] = part["relevance"] * 3 + part["trust"] + min(len(part["text"]) / 500, 1)

    parts.sort(key=lambda x: x["rank"], reverse=True)
    best = parts[0]

    if not direct and q and best["relevance"] < 0.15:
        return {"ok": False, "answer": "", "score": 0, "sources": len(parts),
                "confidence": "none", "reason": "evidence not relevant to question"}

    # Cross-source agreement with best, independent sources only
    agreeing_sources = {best["source"]}
    conflicts = []
    best_numbers = _numbers(best["text"])
    for part in parts[1:]:
        if _similarity(best["text"], part["text"]) >= 0.25:
            agreeing_sources.add(part["source"])
        # Number conflict flag, only when both talk about same topic
        part_numbers = _numbers(part["text"])
        if (best_numbers and part_numbers and best_numbers != part_numbers
                and _similarity(best["text"], part["text"]) >= 0.35):
            conflicts.append(part["source"])

    score = len(agreeing_sources)
    if score >= 3 and not conflicts:
        confidence = "high"
    elif score == 2:
        confidence = "medium"
    else:
        confidence = "low"

    answer = best["text"][:1800].strip()
    return {
        "ok": True,
        "answer": answer,
        "score": score,
        "sources": len(parts),
        "independent_sources": len({p["source"] for p in parts}),
        "agreeing_sources": sorted(agreeing_sources),
        "conflicts": sorted(set(conflicts)),
        "confidence": confidence,
        "relevance": round(best["relevance"], 2),
        "source": best["source"],
        "reason": "verified" if score >= 2 else "single source, use with care",
    }

def verify(q, evidence):
    return verification_bot(q, evidence)

def is_trusted(q, evidence, min_score=2):
    result = verification_bot(q, evidence)
    return bool(result["ok"] and result["score"] >= min_score and not result["conflicts"])
