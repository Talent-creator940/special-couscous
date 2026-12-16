# TalentC 1_responding_brain.py v4 - FREE ONLY, no API keys
import json, re, html, ast, operator, urllib.request, urllib.parse, difflib
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta

UA = {"User-Agent": "Mozilla/5.0 TalentC/4.0"}
CACHE = {}
STOP = set("what is a an the of to in on for and or explain define tell me about please recommend give answer extracted image pdf doc text question solve step by".split())

def _get(url, timeout=5):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode(errors="ignore")
def _json(url, timeout=5):
    return json.loads(_get(url, timeout))
def _clean(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", s or ""))).strip()
def _words(q):
    return [w for w in re.findall(r"[a-z0-9]+", (q or "").lower()) if w not in STOP and len(w) > 2]
def _relevant(words, text):
    return True if not words else any(w in text.lower() for w in words)
def _score(words, text):
    t = text.lower()
    return sum(t.count(w) for w in words)
def _dedupe(items):
    out = []
    for x in items:
        kx = set(re.findall(r"[a-z0-9]+", x.lower()))
        if any(kx and len(kx & set(re.findall(r"[a-z0-9]+", y.lower()))) / max(len(kx),1) > 0.75 for y in out):
            continue
        out.append(x)
    return out

# ---------- context: photo/PDF text from analysing brain ----------
def _context_clean(context):
    c = re.sub(r"^EXTRACTED_(IMAGE|PDF|DOC|TEXT):\s*", "", context or "", flags=re.I)
    return c.strip()

def _context_question(context):
    lines = [l.strip() for l in context.splitlines() if len(l.strip()) > 8]
    for l in lines:
        if "?" in l or re.match(r"^(q(uestion)?\s*\d*[\).:]|define|explain|calculate|solve|state|list|describe|compare|discuss)", l, re.I):
            return l[:220]
    return ""

def _keywords(text, n=6):
    freq = {}
    for w in _words(text):
        freq[w] = freq.get(w, 0) + 1
    return [w for w, _ in sorted(freq.items(), key=lambda x: -x[1])[:n]]

def _summarise(text, words):
    sents = re.split(r"(?<=[.!?])\s+|\n+", text)
    sents = [s.strip() for s in sents if len(s.strip()) > 35]
    ranked = sorted(sents, key=lambda s: _score(words, s), reverse=True)
    picked = [s for s in sents if s in ranked[:4]]  # keep original order
    return " ".join(picked)[:900]

# ---------- built-in, instant ----------
def _maths(q):
    expr = q.lower()
    expr = re.sub(r"^(calculate|solve|what is|find)\s+", "", expr).strip(" ?=")
    expr = expr.replace("^", "**").replace("÷", "/").replace("×", "*")
    expr = re.sub(r"(?<=\d)\s*x\s*(?=\d)", "*", expr)  # 25 x 4 only, not words
    if not re.fullmatch(r"[0-9\.\+\-\*\/\(\)\s%]+", expr or ""):
        return ""
    if not any(c in expr for c in "+-*/%"):
        return ""
    ops = {ast.Add:operator.add, ast.Sub:operator.sub, ast.Mult:operator.mul,
           ast.Div:operator.truediv, ast.Pow:operator.pow, ast.Mod:operator.mod,
           ast.USub:operator.neg, ast.UAdd:operator.pos}
    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)): return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in ops: return ops[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in ops: return ops[type(n.op)](ev(n.operand))
        raise ValueError
    try:
        ans = ev(ast.parse(expr, mode="eval").body)
        if isinstance(ans, float) and ans.is_integer(): ans = int(ans)
        return f"Working: {expr}\nAnswer: {ans}"
    except Exception:
        return ""

def _convert(q):
    m = re.search(r"([\d\.]+)\s*(km|cm|mm|m|kg|g|litres?|ml|l)\s+(?:to|in)\s+(km|cm|mm|m|kg|g|litres?|ml|l)\b", q.lower())
    if not m: return ""
    val, a, b = float(m.group(1)), m.group(2), m.group(3)
    base = {"km":1000,"m":1,"cm":0.01,"mm":0.001,"kg":1000,"g":1,"litre":1000,"litres":1000,"l":1000,"ml":1}
    groups = [{"km","m","cm","mm"}, {"kg","g"}, {"litre","litres","l","ml"}]
    if not any(a in g and b in g for g in groups): return ""
    return f"{val:g} {a} = {val * base[a] / base[b]:g} {b}"

def _builtin(q):
    low = q.lower().strip(" ?!.")
    if low in ["hi","hello","hey","hie","mhoro","makadii","maswera sei","good morning","good afternoon"]:
        return "Mhoro! I'm TalentC AI. Ask e.g. 'What is photosynthesis', 'Quiz me on cells', 'Recommend a biology book', or upload a notebook photo."
    if low in ["thank you","thanks","tatenda","mazvita","ok","okay","sharp"]:
        return "Sharp, you're welcome! Ask another question or upload notes."
    if any(w in low for w in ["what time","time now","date today","today's date","what day"]):
        return datetime.now(timezone(timedelta(hours=2))).strftime("Zimbabwe: %A, %d %B %Y, %I:%M %p CAT.")
    if low in ["who made you","who created you","developer","who is your developer"]:
        return "TalentC AI was created by Tinashe Chabwinja to help Zimbabwean learners."
    return _maths(q) or _convert(q)

# ---------- 1. FREE SEARCH ENGINES ----------
def _ddg_lite(q):
    page = _get("https://lite.duckduckgo.com/lite/?q=" + urllib.parse.quote(q))
    return [_clean(h) for h in re.findall(r"class='result-snippet'>(.*?)</td>", page, re.S) if len(_clean(h)) > 50][:4]
def _mojeek(q):
    page = _get("https://www.mojeek.com/search?q=" + urllib.parse.quote(q))
    return [_clean(h) for h in re.findall(r'<p class="s">(.*?)</p>', page, re.S) if len(_clean(h)) > 50][:4]
def _bing_web(q):
    page = _get("https://www.bing.com/search?q=" + urllib.parse.quote(q))
    return [_clean(h) for h in re.findall(r"<p[^>]*>(.*?)</p>", page, re.S) if len(_clean(h)) > 70][:4]

# ---------- 2. WIKIPEDIA / WIKTIONARY ----------
def _topic(q):
    t = re.sub(r"^(what is|who is|define|explain|tell me about|describe)\s+(a\s+|an\s+|the\s+)?", "", q.lower()).strip(" ?")
    t = re.sub(r"\b(in zimbabwe|for zimsec|quiz me on|essay plan on|recommend a|book on)\b", "", t).strip()
    return t if 0 < len(t.split()) <= 6 else " ".join(_words(q)[:4])

def _spelling(topic):
    try:
        d = _json("https://en.wikipedia.org/w/api.php?action=opensearch&limit=1&format=json&search=" + urllib.parse.quote(topic))
        if d[1] and difflib.SequenceMatcher(None, topic.lower(), d[1][0].lower()).ratio() > 0.72:
            return d[1][0]
    except Exception:
        pass
    return topic

def wikipedia(q):
    out, topic = [], _spelling(_topic(q))
    if topic:
        try:
            d = _json("https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(topic.replace(" ", "_")))
            if d.get("extract") and "may refer to" not in d["extract"]:
                url = d.get("content_urls", {}).get("desktop", {}).get("page", "")
                out.append(d["extract"] + ("\nSource: " + url if url else ""))
        except Exception: pass
        try:
            d = _json("https://en.wiktionary.org/api/rest_v1/page/definition/" + urllib.parse.quote(topic.split()[0].lower()))
            for lang in d.values():
                for e in lang[:1]:
                    for df in e.get("definitions", [])[:2]:
                        t = _clean(df.get("definition", ""))
                        if t: out.append(topic.capitalize() + ": " + t)
        except Exception: pass
    try:
        d = _json("https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=3&srsearch=" + urllib.parse.quote(q))
        out += [x["title"] + ": " + _clean(x["snippet"]) for x in d["query"]["search"]]
    except Exception: pass
    return out

# ---------- 3. FREE ONLINE BOOKS ----------
def books(q):
    def ol():
        d = _json("https://openlibrary.org/search.json?limit=4&q=" + urllib.parse.quote(q))
        return ["📚 " + x["title"] + " by " + ",".join(x.get("author_name",[])[:2]) + " (OpenLibrary, free)"
                for x in d.get("docs",[]) if x.get("title")]
    def gb():
        d = _json("https://www.googleapis.com/books/v1/volumes?maxResults=4&q=" + urllib.parse.quote(q))
        return ["📚 " + v["title"] + " by " + ",".join(v.get("authors",[])[:2]) + " (Google Books): " + (v.get("description","") or "")[:200]
                for x in d.get("items",[]) for v in [x.get("volumeInfo",{})] if v.get("title")]
    def ia():
        d = _json("https://archive.org/advancedsearch.php?rows=4&output=json&q=" + urllib.parse.quote(q))
        return ["📚 " + x["title"] + " (Internet Archive, free to read)"
                for x in d.get("response",{}).get("docs",[]) if x.get("title")]
    out = []
    with ThreadPoolExecutor(max_workers=3) as ex:
        for f in as_completed([ex.submit(ol), ex.submit(gb), ex.submit(ia)]):
            try: out += f.result()
            except Exception: pass
    return out

def _parallel(funcs, q):
    out = []
    with ThreadPoolExecutor(max_workers=len(funcs)) as ex:
        for f in as_completed([ex.submit(fn, q) for fn in funcs]):
            try: out += f.result()
            except Exception: pass
    return out

def respond(q, context=""):
    q = (q or "").strip()
    context = _context_clean(context)
    # upload flow: real question lives inside extracted text
    ctx_q = _context_question(context) if context else ""
    effective_q = ctx_q or q
    if context and q.lower().startswith("answer/explain"):
        effective_q = ctx_q or ("Explain " + " ".join(_keywords(context, 4)))
    if not effective_q:
        effective_q = "Explain this"

    fast = _builtin(effective_q)
    if fast and not context:
        return fast
    if ctx_q:
        fast = _maths(ctx_q)
        if fast:
            return "I read: " + ctx_q + "\n\n" + fast

    key = (effective_q.lower(), context[:160])
    if key in CACHE:
        return CACHE[key]

    words = _words(effective_q) or _keywords(context)
    search_q = effective_q if not context else effective_q + " " + " ".join(_keywords(context, 4))
    want_books = any(w in q.lower() + effective_q.lower() for w in ["book","read","recommend","study","revision","learn"])
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_web = ex.submit(_parallel, [_ddg_lite, _mojeek, _bing_web], search_q)
        f_wiki = ex.submit(wikipedia, effective_q)
        f_books = ex.submit(books, effective_q) if want_books else None
        web, wiki = f_web.result(), f_wiki.result()
        book_list = f_books.result() if f_books else []

    facts = sorted(_dedupe([x for x in (wiki + web) if _relevant(words, x)]),
                   key=lambda x: _score(words, x), reverse=True)
    book_list = _dedupe([b for b in book_list if _relevant(words, b)])[:4]
    summary = _summarise(context, words) if context else ""

    if not facts and not book_list and not summary:
        return ("I searched free search engines, Wikipedia and online books, but found nothing clear for: "
                + effective_q + "\nTry simpler words or check spelling.")

    parts, low = [], (q + " " + effective_q).lower()
    if context:
        parts.append("📄 I read from your file:\n" + (summary or context[:600]))
        if ctx_q:
            parts.append("Question found: " + ctx_q)
    if "essay" in low and facts:
        parts.append("Essay plan (ZIMSEC structure):\n1. Introduction: define topic + your position\n"
                     "2. Main points, one paragraph each:\n" + "\n".join("• " + x[:300] for x in facts[:3]) +
                     "\n3. Zimbabwe examples\n4. Conclusion: summary + opinion")
    elif ("quiz" in low or "flashcard" in low) and facts:
        topic_word = words[0] if words else ""
        lines = []
        for i, x in enumerate(facts[:3]):
            gap = re.sub(re.escape(topic_word), "_____", x[:230], flags=re.I) if topic_word else x[:230]
            lines.append(f"{i+1}. Fill the gap: {gap}")
        parts.append("Quiz, cover the topic word:\n" + "\n".join(lines))
    elif any(w in low for w in ["difference","compare","versus"," vs "]) and facts:
        parts.append("Comparison:\n" + "\n".join("• " + x[:350] for x in facts[:3]) +
                     "\nExam tip: state point for A, then matching point for B, same order.")
    elif any(w in low for w in ["causes","effects","advantages","disadvantages"]) and facts:
        parts.append("Key points:\n" + "\n".join("• " + x[:350] for x in facts[:4]) +
                     "\nExam tip: one point + explanation + example = full marks.")
    elif facts:
        parts.append(facts[0])
        if facts[1:4]:
            parts.append("More detail:\n" + "\n".join("• " + x for x in facts[1:4]))
    if book_list:
        parts.append("Free books:\n" + "\n".join(book_list))

    result = "\n\n".join(parts)
    if len(CACHE) > 200: CACHE.clear()
    CACHE[key] = result
    return result

def answer(q, context=""): return respond(q, context)
def reply(q, context=""): return respond(q, context)
