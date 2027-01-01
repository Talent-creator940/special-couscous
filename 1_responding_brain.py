# TalentC 1_responding_brain.py v5 FINAL LAUNCH
# FREE ONLY, no keys: Marginalia + Mojeek + DDG + Wikipedia/Wiktionary
# + OpenLibrary/Gutendex/Archive + OpenAlex/Crossref + Dictionary
import os, json, re, html, ast, operator, hashlib, urllib.request, urllib.parse, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta

CONTACT = os.getenv("TALENTC_CONTACT", "talentc@example.com")
UA = {"User-Agent": f"TalentC/5.0 ({CONTACT})", "Accept": "application/json,text/html"}
CACHE = {}

def health_check():
    return {"responding_brain": "v5", "cache_items": len(CACHE),
            "engines": ["marginalia", "mojeek", "ddg_lite", "wikipedia",
                        "wiktionary", "dictionary", "openlibrary",
                        "gutendex", "archive", "openalex", "crossref"]}

def _get(url, timeout=6):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if r.status == 202:
            raise RuntimeError("blocked 202")
        return r.read().decode(errors="ignore")

def _json(url, timeout=6):
    return json.loads(_get(url, timeout))

def _clean(s):
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s or "", flags=re.S | re.I)
    return html.unescape(re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", s))).strip()

STOP = set("what is a an the of to in on for and or explain define tell me about please recommend give this that with from difference between compare".split())
def _words(q):
    return [w for w in re.findall(r"[a-z0-9]+", str(q).lower()) if w not in STOP and len(w) > 2]
def _relevant(q, text):
    w = _words(q)
    return True if not w else sum(1 for x in w if x in text.lower()) >= max(1, len(w) // 3)
def _score(q, text):
    t = text.lower()
    return sum(min(t.count(x), 5) for x in _words(q))
def _dedupe(items):
    out, seen = [], []
    for x in items:
        x = str(x).strip()
        if len(x) < 30:
            continue
        key = set(re.findall(r"[a-z0-9]+", x.lower()))
        if any(key and len(key & y) / max(len(key), 1) > 0.75 for y in seen):
            continue
        seen.append(key); out.append(x)
    return out
def _parallel(funcs, q=None):
    out = []
    with ThreadPoolExecutor(max_workers=max(1, len(funcs))) as ex:
        futures = [ex.submit(fn, q) if q is not None else ex.submit(fn) for fn in funcs]
        for f in as_completed(futures):
            try:
                out += f.result() or []
            except Exception:
                pass
    return out

# ---------- BUILT-IN: maths, %, conversion, temperature ----------
def _maths(q):
    expr = re.sub(r"^(calculate|solve|what is|find)\s+", "", q.lower()).strip(" ?=")
    expr = expr.replace("^", "**").replace("÷", "/").replace("×", "*")
    expr = re.sub(r"(?<=\d)\s*x\s*(?=\d)", "*", expr)
    if not re.fullmatch(r"[0-9\.\+\-\*\/\(\)\s%]+", expr) or len(expr) > 80:
        return ""
    if not any(c in expr for c in "+-*/%"):
        return ""
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
           ast.USub: operator.neg, ast.UAdd: operator.pos}
    def ev(n):
        if isinstance(n, ast.Constant):
            if not isinstance(n.value, (int, float)) or abs(n.value) > 1e12:
                raise ValueError
            return n.value
        if isinstance(n, ast.BinOp):
            left, right = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and (abs(right) > 12 or abs(left) > 10000):
                raise ValueError
            if isinstance(n.op, (ast.Div, ast.Mod)) and right == 0:
                raise ValueError
            return ops[type(n.op)](left, right)
        if isinstance(n, ast.UnaryOp):
            return ops[type(n.op)](ev(n.operand))
        raise ValueError
    try:
        ans = ev(ast.parse(expr, mode="eval").body)
        if isinstance(ans, float):
            ans = int(ans) if ans.is_integer() else round(ans, 6)
        return f"{expr} = {ans}"
    except Exception:
        return ""

def _percent(q):
    m = re.search(r"([\d\.]+)\s*%\s*of\s*([\d\.]+)", q.lower())
    if m:
        return f"{m.group(1)}% of {m.group(2)} = {float(m.group(1)) * float(m.group(2)) / 100:g}"
    m = re.search(r"([\d\.]+)\s*(?:is\s*)?what\s*(?:percent|%)\s*of\s*([\d\.]+)", q.lower())
    if m and float(m.group(2)) != 0:
        return f"{m.group(1)} is {float(m.group(1)) / float(m.group(2)) * 100:g}% of {m.group(2)}"
    return ""

def _convert(q):
    low = q.lower()
    m = re.search(r"(-?[\d\.]+)\s*(?:degrees?\s*)?(celsius|fahrenheit|kelvin|c|f|k)\s+(?:to|in)\s+(?:degrees?\s*)?(celsius|fahrenheit|kelvin|c|f|k)\b", low)
    if m:
        val, a, b = float(m.group(1)), m.group(2)[0], m.group(3)[0]
        celsius = val if a == "c" else (val - 32) * 5 / 9 if a == "f" else val - 273.15
        out = celsius if b == "c" else celsius * 9 / 5 + 32 if b == "f" else celsius + 273.15
        return f"{val:g}°{a.upper()} = {out:g}°{b.upper()}"
    m = re.search(r"([\d\.]+)\s*(km|cm|mm|m|kg|g|litres?|ml|l)\s+(?:to|in)\s+(km|cm|mm|m|kg|g|litres?|ml|l)\b", low)
    if not m:
        return ""
    val, a, b = float(m.group(1)), m.group(2), m.group(3)
    base = {"km": 1000, "m": 1, "cm": 0.01, "mm": 0.001, "kg": 1000, "g": 1,
            "litre": 1000, "litres": 1000, "l": 1000, "ml": 1}
    groups = [{"km", "m", "cm", "mm"}, {"kg", "g"}, {"litre", "litres", "l", "ml"}]
    if not any(a in g and b in g for g in groups):
        return ""
    return f"{val:g} {a} = {val * base[a] / base[b]:g} {b}"

def _builtin(q):
    low = q.lower().strip(" ?!.")
    if low in ["hi", "hello", "hey", "hie", "mhoro", "makadii", "maswera sei"]:
        return "Mhoro! Hello, I'm TalentC AI. Ask a question, send picture/notes/PDF, or say 'Quiz me on cells'."
    if low in ["thank you", "thanks", "tatenda", "mazvita"]:
        return "You're welcome, tatenda! Ask another question when ready."
    if low in ["who are you", "your name", "what is your name"]:
        return "I'm TalentC AI, your study assistant. I research free sources and answer from your uploads too."
    if any(w in low for w in ["what time", "time now", "date today", "today's date", "what is the date"]):
        return datetime.now(timezone(timedelta(hours=2))).strftime(
            "In Zimbabwe it is %A, %d %B %Y, %I:%M %p CAT.")
    return _percent(q) or _maths(q) or _convert(q)

# ---------- UPLOAD TOPIC ----------
def _extract_topic(q, context):
    text = context or ""
    for pattern in (r"QUESTION:\s*(.+)", r"QUESTION_OR_TOPIC:\s*(.+)"):
        m = re.search(pattern, text)
        if m and len(m.group(1).strip()) > 8:
            return m.group(1).strip()[:220]
    for line in text.splitlines():
        line = line.strip()
        if "?" in line and 10 < len(line) < 240:
            return line
    if q and q.lower() not in ("explain this", "answer this", "help", "solve this", "summarise this", "summarize this"):
        return q
    words = _words(re.sub(r"IMAGE_ANALYSIS:|EXTRACTED_\w+:|DESCRIPTION:|TEXT_IN_IMAGE:|KEY_DETAILS:", " ", text))
    if words:
        freq = {}
        for w in words:
            freq[w] = freq.get(w, 0) + 1
        return " ".join(sorted(freq, key=freq.get, reverse=True)[:4])
    return q

def _context_summary(context, limit=900):
    text = re.sub(r"^(IMAGE_ANALYSIS:|EXTRACTED_\w+:|VOICE_TEXT:|QUESTION:.*)$", "",
                  context or "", flags=re.M)
    text = _clean(text)
    return text[:limit] + ("..." if len(text) > limit else "")

def _summarise_context(context):
    sentences = re.split(r"(?<=[.!?])\s+", _context_summary(context, 4000))
    sentences = [s.strip() for s in sentences if len(s.strip()) > 40]
    if not sentences:
        return _context_summary(context)
    words = _words(" ".join(sentences))
    freq = {}
    for w in words:
        freq[w] = freq.get(w, 0) + 1
    ranked = sorted(sentences, key=lambda s: sum(freq.get(w, 0) for w in _words(s)), reverse=True)
    chosen = [s for s in sentences if s in ranked[:5]]
    return "Summary of your notes:\n" + "\n".join("• " + s[:280] for s in chosen)

# ---------- WEB SEARCH ----------
def _marginalia(q):
    d = _json("https://api.marginalia.nu/public/search/" + urllib.parse.quote(q) + "?count=5")
    return [_clean((r.get("title", "") + ": " + r.get("description", "")))
            for r in d.get("results", []) if len(r.get("description", "")) > 50][:4]

def _mojeek(q):
    page = _get("https://www.mojeek.com/search?q=" + urllib.parse.quote(q))
    if "captcha" in page.lower() or "403" in page[:500]:
        return []
    return [x for x in (_clean(h) for h in re.findall(r'<p class="s">(.*?)</p>', page, re.S))
            if len(x) > 50][:4]

def _ddg_lite(q):
    page = _get("https://lite.duckduckgo.com/lite/?q=" + urllib.parse.quote(q))
    if "anomaly" in page.lower() or "captcha" in page.lower():
        return []
    snippets = re.findall(r"class=['\"]result-snippet['\"][^>]*>(.*?)</td>", page, re.S)
    return [x for x in (_clean(h) for h in snippets) if len(x) > 50][:4]

def _ddg_instant(q):
    d = _json("https://api.duckduckgo.com/?format=json&no_html=1&q=" + urllib.parse.quote(q))
    out = []
    if d.get("AbstractText"):
        out.append(d["AbstractText"] + "\nSource: " + d.get("AbstractURL", "duckduckgo.com"))
    if d.get("Answer"):
        out.append(str(d["Answer"]))
    return out

# ---------- WIKIPEDIA / DICTIONARY ----------
def _topic(q):
    t = re.sub(r"^(what is|who is|define|explain|tell me about|describe|meaning of)\s+(a\s+|an\s+|the\s+)?",
               "", q.lower()).strip(" ?")
    return t if 0 < len(t.split()) <= 6 else " ".join(_words(q)[:4])

def _spelling(topic):
    if not topic:
        return topic
    try:
        d = _json("https://en.wikipedia.org/w/api.php?action=opensearch&limit=1&format=json&search="
                  + urllib.parse.quote(topic))
        return d[1][0] if len(d) > 1 and d[1] else topic
    except Exception:
        return topic

def wikipedia(q):
    out, topic = [], _spelling(_topic(q))
    if not topic:
        return out
    try:
        d = _json("https://en.wikipedia.org/api/rest_v1/page/summary/"
                  + urllib.parse.quote(topic.replace(" ", "_")))
        extract = d.get("extract", "")
        if extract and d.get("type") != "disambiguation" and "may refer to" not in extract:
            url = d.get("content_urls", {}).get("desktop", {}).get("page", "en.wikipedia.org")
            out.append(extract + "\nSource: " + url)
    except Exception:
        pass
    if not out:  # Action API backup, more stable
        try:
            url = ("https://en.wikipedia.org/w/api.php?action=query&prop=extracts&exintro=1"
                   "&explaintext=1&format=json&titles=" + urllib.parse.quote(topic))
            pages = _json(url).get("query", {}).get("pages", {})
            for page in pages.values():
                if page.get("extract"):
                    out.append(page["extract"][:1200] + "\nSource: en.wikipedia.org/wiki/"
                               + topic.replace(" ", "_"))
        except Exception:
            pass
    try:
        d = _json("https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=3&srsearch="
                  + urllib.parse.quote(q))
        out += [x["title"] + ": " + _clean(x.get("snippet", ""))
                for x in d.get("query", {}).get("search", [])]
    except Exception:
        pass
    return out

def dictionary(q):
    word = _topic(q).split()[0].lower() if _topic(q) else ""
    if not word or len(word) < 3:
        return []
    out = []
    try:
        d = _json("https://api.dictionaryapi.dev/api/v2/entries/en/" + urllib.parse.quote(word))
        for entry in d[:1]:
            for meaning in entry.get("meanings", [])[:2]:
                for df in meaning.get("definitions", [])[:2]:
                    out.append(f"{word.capitalize()} ({meaning.get('partOfSpeech','')}): {df.get('definition','')}")
    except Exception:
        pass
    try:
        d = _json("https://en.wiktionary.org/api/rest_v1/page/definition/" + urllib.parse.quote(word))
        for lang in d.values():
            for entry in lang[:1]:
                for df in entry.get("definitions", [])[:2]:
                    t = _clean(df.get("definition", ""))
                    if t:
                        out.append(word.capitalize() + ": " + t)
    except Exception:
        pass
    return out

# ---------- ACADEMIC RESEARCH ----------
def academic(q):
    out = []
    def openalex():
        d = _json("https://api.openalex.org/works?per-page=3&search=" + urllib.parse.quote(q))
        return ["🔬 " + x["title"] + f" ({x.get('publication_year','')})"
                for x in d.get("results", []) if x.get("title")]
    def crossref():
        d = _json("https://api.crossref.org/works?rows=3&query=" + urllib.parse.quote(q)
                  + "&mailto=" + urllib.parse.quote(CONTACT))
        return ["🔬 " + x["title"][0] for x in d.get("message", {}).get("items", []) if x.get("title")]
    return _parallel([openalex, crossref])

# ---------- BOOKS ----------
def books(q):
    def ol():
        d = _json("https://openlibrary.org/search.json?limit=4&fields=title,author_name&q="
                  + urllib.parse.quote(q))
        return ["📚 " + x["title"] + " by " + ", ".join(x.get("author_name", [])[:2]) + " (OpenLibrary, free)"
                for x in d.get("docs", []) if x.get("title")]
    def gutendex():
        d = _json("https://gutendex.com/books/?search=" + urllib.parse.quote(q))
        out = []
        for x in d.get("results", [])[:4]:
            authors = ", ".join(a.get("name", "") for a in x.get("authors", [])[:2])
            if x.get("title"):
                out.append(f"📚 {x['title']} by {authors} (Project Gutenberg, free)")
        return out
    def ia():
        d = _json("https://archive.org/advancedsearch.php?rows=4&output=json&q=" + urllib.parse.quote(q))
        return ["📚 " + x["title"] + " (Internet Archive, free to read)"
                for x in d.get("response", {}).get("docs", []) if x.get("title")]
    return _parallel([ol, gutendex, ia])

# ---------- MAIN ----------
def respond(q, context=""):
    q, context = (q or "").strip(), (context or "").strip()
    if not q and context:
        q = "Explain this"
    if not q:
        return "Ask me a question, or send a picture, notes, PDF or voice note."
    if context and any(w in q.lower() for w in ["summarise", "summarize", "summary"]):
        return _summarise_context(context)

    topic = _extract_topic(q, context) if context else q
    for candidate in (q, topic):
        fast = _percent(candidate) or _maths(candidate) or _convert(candidate)
        if fast:
            return fast
    if not context:
        fast = _builtin(q)
        if fast:
            return fast

    cache_key = hashlib.sha256((q + "\n" + context).encode()).hexdigest()
    if cache_key in CACHE:
        return CACHE[cache_key]

    search_q = topic[:220]
    low_all = (q + " " + topic).lower()
    want_books = any(w in low_all for w in ["book", "read", "recommend", "study", "revision", "learn", "quiz", "flashcard"])
    want_academic = any(w in low_all for w in ["research", "paper", "journal", "study", "university", "thesis", "reference"])
    is_compare = any(w in low_all for w in ["difference between", "compare", " vs ", "versus"])

    # Compare: research both sides separately
    compare_parts = []
    if is_compare:
        m = re.search(r"(?:difference between|compare)\s+(.+?)\s+and\s+(.+)", low_all)
        if not m:
            m = re.search(r"(.+?)\s+(?:vs|versus)\s+(.+)", low_all)
        if m:
            for side in (m.group(1).strip(" ?"), m.group(2).strip(" ?")):
                facts_side = _dedupe(wikipedia(side) + _parallel([_marginalia, _mojeek], side))
                facts_side = [x for x in facts_side if _relevant(side, x)]
                if facts_side:
                    compare_parts.append(f"**{side.capitalize()}**: {facts_side[0][:500]}")

    with ThreadPoolExecutor(max_workers=4) as ex:
        f_web = ex.submit(_parallel, [_marginalia, _mojeek, _ddg_lite, _ddg_instant], search_q)
        f_wiki = ex.submit(wikipedia, search_q)
        f_dict = ex.submit(dictionary, search_q)
        f_books = ex.submit(books, search_q) if want_books else None
        f_acad = ex.submit(academic, search_q) if want_academic else None
        def safe(f):
            try:
                return f.result(timeout=20) if f else []
            except Exception:
                return []
        web, wiki, dicts = safe(f_web), safe(f_wiki), safe(f_dict)
        book_list, acad_list = safe(f_books), safe(f_acad)

    facts = _dedupe([x for x in (wiki + dicts + web) if _relevant(search_q, x)])
    facts = sorted(facts, key=lambda x: _score(search_q, x), reverse=True)[:5]
    book_list = _dedupe([b for b in book_list if _relevant(search_q, b)])[:4]
    acad_list = _dedupe(acad_list)[:3]

    parts, low = [], q.lower()
    if context:
        summary = _context_summary(context)
        if summary:
            parts.append("📄 What I read from your upload:\n" + summary)
    if compare_parts:
        parts.append("⚖️ Comparison:\n" + "\n\n".join(compare_parts))

    if not facts and not book_list and not compare_parts:
        if context:
            parts.append("I researched: " + search_q +
                         "\nNo clear extra research found. Send clearer photo or type exact question.")
        else:
            return ("I searched free engines, Wikipedia and books, but found nothing clear for: " + q +
                    "\nTry simpler words, e.g. 'photosynthesis', or check spelling.")
    elif "essay" in low and facts:
        parts.append("Essay plan:\n1. Introduction: define the topic\n2. Main points:\n"
                     + "\n".join("• " + x[:300] for x in facts[:3])
                     + "\n3. Examples from Zimbabwe\n4. Conclusion: your opinion + summary")
    elif ("quiz" in low or "flashcard" in low) and facts:
        words = _words(search_q)
        lines = []
        for i, x in enumerate(facts[:3], 1):
            text = re.sub(re.escape(words[0]), "_____", x[:220], flags=re.I) if words else x[:220]
            lines.append(f"{i}. Fill the gap: {text}")
        parts.append("Quiz yourself, cover answers:\n" + "\n".join(lines))
    elif facts and not compare_parts:
        parts.append("✅ Answer:\n" + facts[0])
        if len(facts) > 1:
            parts.append("More detail:\n" + "\n".join("• " + x for x in facts[1:4]))

    if acad_list:
        parts.append("Research papers:\n" + "\n".join(acad_list))
    if book_list:
        parts.append("Free books:\n" + "\n".join(book_list))

    result = "\n\n".join(p for p in parts if p.strip())
    if len(CACHE) > 200:
        CACHE.clear()
    CACHE[cache_key] = result
    return result

def research_and_answer(prompt):
    prompt = str(prompt or "")
    m = re.search(r"USER QUESTION:\s*(.+)", prompt)
    user_q = m.group(1).strip() if m else ""
    if user_q.lower().startswith("answer/explain"):
        user_q = "Explain this"
    context = prompt
    m = re.search(r"ANALYSED UPLOAD.*?:\n(.*?)(?:\nInstructions:|$)", prompt, re.S)
    if m:
        context = m.group(1).strip()
    return respond(user_q, context=context)

def answer(q, context=""):
    return respond(q, context)
def reply(q, context=""):
    return respond(q, context)
