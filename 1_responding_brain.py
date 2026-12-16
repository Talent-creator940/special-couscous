# TalentC Premium Vision
import re, math, html, requests
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError

H = {"User-Agent": "TalentC-AI/Premium"}
OWNER = "Owner: Tinashe Chabwinja"

def clean(t):
    t = html.unescape(str(t or ""))
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S | re.I)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)).strip()

def gj(u, p=None):
    try:
        r = requests.get(u, params=p, headers=H, timeout=7)
        if r.ok:
            return r.json()
    except Exception:
        pass
    return {}

def gt(u, p=None):
    try:
        r = requests.get(u, params=p, headers=H, timeout=7)
        if r.ok:
            return r.text
    except Exception:
        pass
    return ""

def local(q):
    l = q.lower()
    if "owner" in l or "who made" in l or "version" in l:
        return OWNER + " | Premium Vision"
    if "capital" in l and "zimbabwe" in l:
        return "Capital of Zimbabwe is Harare."
    if "population" in l and "zimbabwe" in l:
        return "Zimbabwe population is about 16 million."
    if "provinces" in l and "zimbabwe" in l:
        return "Harare, Bulawayo, Manicaland, Mashonaland Central, Mashonaland East, Mashonaland West, Masvingo, Matabeleland North, Matabeleland South, Midlands"
    if "photosynthesis" in l:
        return "6CO2 + 6H2O + light -> C6H12O6 + 6O2"
    if "speed of light" in l:
        return "299,792 km per second."
    if "gravity" in l:
        return "Earth gravity is 9.8 m/s squared."
    return ""

def maths(q):
    s = q.lower().replace("what is", "").replace("calculate", "").replace("=", "").strip()
    if re.fullmatch(r"[0-9\.\+\-\*\/\(\)\s%]+", s or "") and any(x in s for x in "+-*/"):
        try:
            value = eval(s, {"__builtins__": {}}, {"sqrt": math.sqrt, "pi": math.pi})
            return f"{s} = {value}"
        except Exception:
            return ""
    return ""

def wiki(q):
    title = quote(q.strip().title())
    return clean(gj("https://en.wikipedia.org/api/rest_v1/page/summary/" + title).get("extract", ""))

def wikis(q):
    d = gj("https://en.wikipedia.org/w/api.php", {"action": "query", "list": "search", "srsearch": q, "format": "json", "srlimit": 3})
    return clean(" ".join(x.get("snippet", "") for x in d.get("query", {}).get("search", [])))

def duck(q):
    d = gj("https://api.duckduckgo.com/", {"q": q, "format": "json", "no_html": 1})
    parts = [d.get("AbstractText", ""), d.get("Answer", "")]
    parts += [x.get("Text", "") for x in d.get("RelatedTopics", [])[:3] if isinstance(x, dict)]
    return clean(" ".join(parts))

def duckh(q):
    page = gt("https://html.duckduckgo.com/html/", {"q": q})
    return clean(" ".join(re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', page, flags=re.S)[:4]))

def news(q):
    page = gt("https://news.google.com/rss/search", {"q": q, "hl": "en-ZW"})
    titles = re.findall(r"<title>(.*?)</title>", page)[1:7]
    return "\n".join("- " + clean(x) for x in titles)

def weather(q):
    city = re.sub(r"\b(weather|in|today)\b", "", q.lower()).strip() or "Harare"
    return gt("https://wttr.in/" + quote(city) + "?format=3").strip()

SOURCES = [("wikipedia", wiki), ("duckduckgo", duck), ("wiki-search", wikis), ("duck-html", duckh)]

def search_all(q):
    l = q.lower()
    if "weather" in l:
        text = weather(q)
        return [{"source": "weather", "text": text}] if text else []
    if "news" in l:
        text = news(q)
        return [{"source": "google-news", "text": text}] if text else []
    out = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        jobs = {ex.submit(f, q): n for n, f in SOURCES}
        try:
            for job in as_completed(jobs, timeout=12):
                try:
                    text = clean(job.result())
                    if len(text) > 40:
                        out.append({"source": jobs[job], "text": text[:1500]})
                except Exception:
                    pass
        except TimeoutError:
            pass
    return out

def responding_evidence(q):
    answer = local(q)
    if answer:
        return answer
    answer = maths(q)
    if answer:
        return answer
    rows = search_all(q)
    order = {"weather": 0, "google-news": 0, "wikipedia": 1, "duckduckgo": 2, "wiki-search": 3, "duck-html": 4}
    rows.sort(key=lambda x: order.get(x["source"], 9))
    return "\n\n".join(f"[{r['source']}] {r['text']}" for r in rows[:5])[:4500]