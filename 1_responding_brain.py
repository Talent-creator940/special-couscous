# TalentC 1_responding_brain.py v3
# FREE ONLY: search engines + Wikipedia/Wiktionary + online books. No API keys.
import json, re, html, math, ast, operator, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta

UA = {"User-Agent": "Mozilla/5.0 TalentC/3.0"}
CACHE = {}

def _get(url, timeout=5):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode(errors="ignore")
def _json(url, timeout=5):
    return json.loads(_get(url, timeout))
def _clean(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", s or ""))).strip()

STOP = set("what is a an the of to in on for and or explain define tell me about please recommend give".split())
def _words(q):
    return [w for w in re.findall(r"[a-z0-9]+", q.lower()) if w not in STOP and len(w) > 2]
def _relevant(q, text):
    w = _words(q)
    return True if not w else any(x in text.lower() for x in w)
def _score(q, text):
    t = text.lower()
    return sum(t.count(x) for x in _words(q))
def _dedupe(items):
    out = []
    for x in items:
        key = set(re.findall(r"[a-z0-9]+", x.lower()))
        if any(key and len(key & set(re.findall(r"[a-z0-9]+", y.lower()))) / max(len(key),1) > 0.75 for y in out):
            continue
        out.append(x)
    return out

# ---------- built-in fast features, no internet ----------
def _maths(q):
    expr = q.lower().replace("calculate","").replace("what is","").replace("solve","").strip(" ?=")
    expr = expr.replace("^","**").replace("x","*").replace("÷","/").replace("×","*")
    if not re.fullmatch(r"[0-9\.\+\-\*\/\(\)\s%]+", expr) or not any(c in expr for c in "+-*/%"):
        return ""
    ops = {ast.Add:operator.add, ast.Sub:operator.sub, ast.Mult:operator.mul,
           ast.Div:operator.truediv, ast.Pow:operator.pow, ast.Mod:operator.mod,
           ast.USub:operator.neg, ast.UAdd:operator.pos}
    def ev(n):
        if isinstance(n, ast.Constant): return n.value
        if isinstance(n, ast.BinOp): return ops[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp): return ops[type(n.op)](ev(n.operand))
        raise ValueError
    try:
        ans = ev(ast.parse(expr, mode="eval").body)
        if isinstance(ans, float) and ans.is_integer(): ans = int(ans)
        return f"{expr} = {ans}"
    except Exception:
        return ""

def _convert(q):
    m = re.search(r"([\d\.]+)\s*(km|m|cm|mm|kg|g|litres?|l|ml)\s+(?:to|in)\s+(km|m|cm|mm|kg|g|litres?|l|ml)", q.lower())
    if not m: return ""
    val, a, b = float(m.group(1)), m.group(2), m.group(3)
    base = {"km":1000,"m":1,"cm":0.01,"mm":0.001,"kg":1000,"g":1,"litre":1000,"litres":1000,"l":1000,"ml":1}
    groups = [set(["km","m","cm","mm"]), set(["kg","g"]), set(["litre","litres","l","ml"])]
    if not any(a in g and b in g for g in groups): return ""
    return f"{val} {a} = {val * base[a] / base[b]:g} {b}"

def _builtin(q):
    low = q.lower().strip(" ?!.")
    if low in ["hi","hello","hey","hie","mhoro","makadii","maswera sei"]:
        return "Mhoro! Hello, I'm TalentC AI. Ask me a question, e.g. 'What is photosynthesis', 'Recommend a biology book', or 'Quiz me on cells'."
    if low in ["thank you","thanks","tatenda","mazvita"]:
        return "You're welcome, tatenda! Ask another question when ready."
    if any(w in low for w in ["what time","time now","date today","today's date"]):
        now = datetime.now(timezone(timedelta(hours=2)))  # Zimbabwe CAT
        return now.strftime("In Zimbabwe it is %A, %d %B %Y, %I:%M %p CAT.")
    return _maths(q) or _convert(q)

# ---------- 1. FREE SEARCH ENGINES, parallel ----------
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
    t = re.sub(r"^(what is|who is|define|explain|tell me about)\s+(a\s+|an\s+|the\s+)?", "", q.lower()).strip(" ?")
    return t if len(t.split()) <= 6 else " ".join(_words(q)[:4])

def _spelling(topic):
    try:
        d = _json("https://en.wikipedia.org/w/api.php?action=opensearch&limit=1&format=json&search=" + urllib.parse.quote(topic))
        return d[1][0] if d[1] else topic
    except Exception:
        return topic

def wikipedia(q):
    out, topic = [], _spelling(_topic(q))
    try:
        d = _json("https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(topic.replace(" ","_")))
        if d.get("extract") and "may refer to" not in d["extract"]:
            out.append(d["extract"] + "\nSource: " + d.get("content_urls",{}).get("desktop",{}).get("page","en.wikipedia.org"))
    except Exception: pass
    try:
        word = topic.split()[0].lower()
        d = _json("https://en.wiktionary.org/api/rest_v1/page/definition/" + urllib.parse.quote(word))
        for lang in d.values():
            for e in lang[:1]:
                for df in e.get("definitions", [])[:2]:
                    t = _clean(df.get("definition",""))
                    if t: out.append(topic.capitalize() + ": " + t)
    except Exception: pass
    try:
        d = _json("https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=3&srsearch=" + urllib.parse.quote(q))
        out += [x["title"] + ": " + _clean(x["snippet"]) for x in d["query"]["search"]]
    except Exception: pass
    return out

# ---------- 3. FREE ONLINE BOOKS ----------
def books(q):
    out = []
    def ol():
        d = _json("https://openlibrary.org/search.json?limit=4&q=" + urllib.parse.quote(q))
        return ["📚 " + x["title"] + " by " + ",".join(x.get("author_name",[])[:2]) + " (OpenLibrary, free)"
                for x in d.get("docs",[]) if x.get("title")]
    def gb():
        d = _json("https://www.googleapis.com/books/v1/volumes?maxResults=4&q=" + urllib.parse.quote(q))
        r = []
        for x in d.get("items",[]):
            v = x.get("volumeInfo",{})
            if v.get("title"):
                r.append("📚 " + v["title"] + " by " + ",".join(v.get("authors",[])[:2]) +
                         " (Google Books): " + (v.get("description","") or "")[:200])
        return r
    def ia():
        d = _json("https://archive.org/advancedsearch.php?rows=4&output=json&q=" + urllib.parse.quote(q))
        return ["📚 " + x["title"] + " (Internet Archive, free to read)"
                for x in d.get("response",{}).get("docs",[]) if x.get("title")]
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
    if not q and context:
        q = "Explain this"
    fast = _builtin(q)
    if fast and not context:
        return fast
    key = (q.lower(), context[:120])
    if key in CACHE:
        return CACHE[key]

    search_q = (q + " " + context[:140]).strip() if context else q
    want_books = any(w in q.lower() for w in ["book","read","recommend","study","revision","learn","quiz","flashcard"])
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_web = ex.submit(_parallel, [_ddg_lite, _mojeek, _bing_web], search_q)
        f_wiki = ex.submit(wikipedia, q)
        f_books = ex.submit(books, q) if want_books else None
        web, wiki = f_web.result(), f_wiki.result()
        book_list = f_books.result() if f_books else []

    facts = _dedupe([x for x in (wiki + web) if _relevant(q, x)])
    facts = sorted(facts, key=lambda x: _score(q, x), reverse=True)
    book_list = _dedupe([b for b in book_list if _relevant(q, b)])[:4]

    if not facts and not book_list and not context:
        return ("I searched free search engines, Wikipedia and online books, but found nothing clear for: "
                + q + "\nTry simpler words, e.g. 'photosynthesis', or check spelling.")

    parts, low = [], q.lower()
    if context:
        parts.append("I read this from your file:\n" + context[:700])
    if "essay" in low and facts:
        parts.append("Essay plan:\n1. Introduction: define the topic\n2. Main points:\n" +
                     "\n".join("• " + x[:300] for x in facts[:3]) +
                     "\n3. Examples from Zimbabwe\n4. Conclusion: your opinion + summary")
    elif ("quiz" in low or "flashcard" in low) and facts:
        parts.append("Quiz yourself, cover answers:\n" + "\n".join(
            f"{i+1}. Fill the gap: " + re.sub(re.escape(_words(q)[0]), "_____", x[:220], flags=re.I)
            if _words(q) else f"{i+1}. " + x[:220] for i, x in enumerate(facts[:3])))
    elif facts:
        parts.append(facts[0])
        extra = facts[1:4]
        if extra:
            parts.append("More detail:\n" + "\n".join("• " + x for x in extra))
    if book_list:
        parts.append("Free books:\n" + "\n".join(book_list))

    result = "\n\n".join(parts)
    if len(CACHE) > 200: CACHE.clear()
    CACHE[key] = result
    return result

def answer(q, context=""): return respond(q, context)
def reply(q, context=""): return respond(q, context)
