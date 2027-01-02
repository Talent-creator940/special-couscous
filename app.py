# TalentC app.py FINAL LAUNCH v21
import importlib.util, os, re, json, time, secrets, traceback
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta, timezone
from fractions import Fraction
import requests
from flask import Flask, request, jsonify, render_template, Response, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEVELOPER = {"name": "Tinashe Chabwinja", "phone": "+263777647498",
             "email": "tinashechabwinja@gmail.com"}
CONTACT_TEXT = ("TalentC AI Developer\n"
    f"Name: {DEVELOPER['name']}\nPhone / WhatsApp: {DEVELOPER['phone']}\n"
    f"Email: {DEVELOPER['email']}")
HEADERS = {"User-Agent": "TalentC-AI/1.0 (school app; tinashechabwinja@gmail.com) python-requests"}

def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config["MAX_CONTENT_LENGTH"] = 21 * 1024 * 1024
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SECURE"] = bool(os.getenv("RENDER"))
database_url = os.getenv("DATABASE_URL", "").strip()
if database_url.startswith("postgres://"):
    database_url = "postgresql://" + database_url[len("postgres://"):]
app.config["SQLALCHEMY_DATABASE_URI"] = database_url or "sqlite:///talentc.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = (
    {"pool_pre_ping": True, "pool_recycle": 280} if database_url
    else {"connect_args": {"timeout": 15, "check_same_thread": False}})
db = SQLAlchemy(app)

class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(40), default="")
    password_hash = db.Column(db.String(255), nullable=False)
    school_name = db.Column(db.String(160), default="")
    school_code = db.Column(db.String(40), default="", index=True)
    plan = db.Column(db.String(30), default="free")
    role = db.Column(db.String(30), default="learner")
    created_at = db.Column(db.DateTime, default=utcnow)
    last_login = db.Column(db.DateTime)
    def public(self):
        mem = {}
        try:
            mem = {m.key: m.value for m in Memory.query.filter_by(user_id=self.id).all()}
        except Exception:
            db.session.rollback()
        return {"id": self.id, "name": mem.get("name", self.name), "email": self.email,
                "phone": self.phone, "school_name": mem.get("school", self.school_name),
                "school_code": self.school_code, "plan": self.plan, "role": self.role,
                "friendly": mem.get("friendly", "1") == "1", "memory": mem}

class Memory(db.Model):
    __tablename__ = "memories"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    key = db.Column(db.String(40), index=True)
    value = db.Column(db.String(300), default="")
    __table_args__ = (db.UniqueConstraint("user_id", "key"),)

class Message(db.Model):
    __tablename__ = "messages"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    kind = db.Column(db.String(30), default="chat")
    question = db.Column(db.Text, default="")
    answer = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=utcnow)

class Progress(db.Model):
    __tablename__ = "progress"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    level = db.Column(db.String(30), default="")
    subject = db.Column(db.String(80), default="")
    topic = db.Column(db.String(80), default="")
    mode = db.Column(db.String(30), default="")
    created_at = db.Column(db.DateTime, default=utcnow)

try:
    with app.app_context():
        db.create_all(); print("Database ready")
except Exception:
    traceback.print_exc()

def current_user():
    try:
        uid = session.get("user_id")
        return db.session.get(User, uid) if uid else None
    except Exception:
        db.session.rollback(); return None

def truthy(v, default=True):
    if v is None: return default
    if isinstance(v, bool): return v
    return str(v).strip().lower() in ("1", "true", "yes", "on")

def student_memory():
    u = current_user()
    if u:
        try: return {m.key: m.value for m in Memory.query.filter_by(user_id=u.id).all()}
        except Exception: db.session.rollback(); return {}
    return dict(session.get("memory") or {})

def student_name():
    mem = student_memory(); u = current_user()
    return mem.get("name") or (u.name if u else "")

def friendly_on(value=None):
    if value is not None:
        return truthy(value, True)
    return student_memory().get("friendly", "1") == "1"

def save_memories(values):
    """One commit only. SQLite has one writer."""
    values = {k: str(v).strip()[:300] for k, v in (values or {}).items() if str(v or "").strip()}
    if not values: return
    u = current_user()
    if not u:
        mem = dict(session.get("memory") or {}); mem.update(values); session["memory"] = mem
        return
    try:
        for k, v in values.items():
            m = Memory.query.filter_by(user_id=u.id, key=k).first()
            if m: m.value = v
            else: db.session.add(Memory(user_id=u.id, key=k, value=v))
        if values.get("name"): u.name = values["name"]
        db.session.commit()
    except Exception:
        db.session.rollback()

def learn_from_message(message, phone_profile=None):
    learned = {}
    if isinstance(phone_profile, dict):
        for k in ("name","form","school","school_name","struggles","likes","goal","last_topic","friendly"):
            if phone_profile.get(k) not in (None, ""):
                key = "school" if k == "school_name" else k
                learned[key] = ("1" if truthy(phone_profile[k]) else "0") if k == "friendly" else str(phone_profile[k])[:120]
    patterns = {
        "name": r"(?:my name is|call me|ndinonzi|zita rangu ndi)\s+([A-Za-z]{2,30})",
        "form": r"(?:i am in|i'm in|ndiri mu)\s+(form\s*\d|grade\s*\d)",
        "school": r"(?:my school is|i learn at|ndinodzidza pa)\s+([A-Za-z ]{3,50})",
        "likes": r"(?:i like|i love|ndinofarira)\s+([A-Za-z ]{3,40})",
        "struggles": r"(?:i struggle with|ndinonetseka ne)\s+([A-Za-z ]{3,40})",
        "goal": r"(?:i want to be|my dream is|ndinoda kuva)\s+([A-Za-z ]{3,40})",
    }
    for key, pat in patterns.items():
        hit = re.search(pat, message or "", re.I)
        if hit: learned[key] = hit.group(1).strip(" .!?")
    if message: learned["last_topic"] = str(message)[:100]
    save_memories(learned)
    return learned

def make_friendly(answer, question=""):
    """Friendly Mode API tone: warm, name, encouragement, follow-up."""
    if not friendly_on():
        return answer
    text = str(answer or "").strip()
    if not text or "Developer" in text:
        return text
    name = student_name()
    # Do not double-greet introductions / smalltalk
    if text.lower().startswith(("mhoro", "you're welcome", "sharp", "yes friend", "you said")):
        return text
    intro = f"Good question{', ' + name if name else ' friend'} 😊 Let's learn together.\n\n"
    outro = "\n\nDid that make sense? Tell me the part you want me to explain again."
    if "?" in text[-120:]:
        outro = "\n\nYou are doing well, keep going 💪"
    return intro + text + outro

def save_message(kind, question, answer):
    try:
        u = current_user()
        if u:
            db.session.add(Message(user_id=u.id, kind=kind,
                question=str(question)[:3000], answer=str(answer)[:6000])); db.session.commit()
    except Exception:
        db.session.rollback()

def save_progress(level, subject, topic, mode):
    try:
        u = current_user()
        if u:
            db.session.add(Progress(user_id=u.id, level=str(level)[:30],
                subject=str(subject)[:80], topic=str(topic)[:80], mode=str(mode)[:30])); db.session.commit()
    except Exception:
        db.session.rollback()

def load_module(name, filename):
    try:
        path = os.path.join(BASE_DIR, filename)
        if not os.path.exists(path):
            print("MISSING", path); return None
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None: return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module); print("Loaded", filename); return module
    except Exception as e:
        print("FAILED", filename, e); traceback.print_exc(); return None

B = {"analysing": load_module("analysing", "2_analysing_brain.py"),
     "safety": load_module("safety", "12_safety_ministry_brain.py")}

def split_picture(answer):
    m = re.search(r"🖼️ Picture:\s*(https?://\S+)", answer or "")
    if not m: return answer, ""
    return answer.replace(m.group(0), "").strip(), m.group(1)

def clean_answer(text):
    t = str(text or "")
    t = re.sub(r"🖼️ Picture:\s*https?://\S+", "", t)
    t = re.sub(r"https?://\S+|www\.\S+", "", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = re.sub(r"^(Source|Reference|Website|Link):.*$", "", t, flags=re.I | re.M)
    t = re.sub(r"\b(Wikipedia|Wiktionary|DuckDuckGo|Google Books|Open Library|"
               r"Internet Archive|Archive\.org)\b", "TalentC AI", t, flags=re.I)
    t = re.sub(r"^(EXTRACTED_\w+|VOICE_TEXT|IMAGE_ANALYSIS):\s*", "", t.strip(), flags=re.M)
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    t = re.sub(r"\n*—\s*TalentC (AI|Brain)\s*$", "", t).strip()
    return (t or "I could not find a clear answer. Try again, friend.") + "\n\n— TalentC Brain"

@app.after_request
def sanitize(response):
    try:
        if response.is_json:
            data = response.get_json(silent=True)
            if isinstance(data, dict) and "answer" in data:
                text, pic = split_picture(str(data["answer"]))
                data["answer"] = clean_answer(text)
                if pic and not data.get("image_url"):
                    data["image_url"] = pic
                data.pop("brain", None)
                response.set_data(json.dumps(data)); response.content_type = "application/json"
    except Exception:
        pass
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.is_secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response

def is_smalltalk(q):
    words = re.sub(r"[^a-z ]", "", (q or "").lower()).strip().split()
    greet = {"hi","hello","hey","mhoro","hie","morning","afternoon","evening","thanks",
             "thank","ok","okay","sharp","bye","good","fine","yes","no","lol"}
    return bool(words) and len(words) <= 3 and all(w in greet for w in words)

def smalltalk_reply(q):
    t = (q or "").lower(); name = student_name(); mem = student_memory()
    if "thank" in t: return f"You're welcome{', ' + name if name else ''} 😊 What subject next?"
    if "bye" in t: return f"Sharp, goodbye{' ' + name if name else ''}. Come back, I will remember you."
    extra = ""
    if mem.get("last_topic") and mem["last_topic"].lower() not in t:
        extra = f"\nLast time: {mem['last_topic']}\nShall we continue there?"
    return (f"Mhoro{' ' + name if name else ' friend'} 😊 I am TalentC AI, your study friend.\n"
            "Ask a school question, speak with the mic, or attach a picture, PDF, Word or audio." + extra)

_hits = defaultdict(deque)
def rate_ok(limit=120, window=3600):
    now, ip = time.time(), request.remote_addr or "unknown"
    q = _hits[ip]
    while q and q[0] < now - window: q.popleft()
    if len(q) >= limit: return False
    q.append(now); return True

def safety_block(text):
    s = B.get("safety")
    try:
        if s and hasattr(s, "safety_check"): return s.safety_check(str(text or "")[:4000])
        if s and hasattr(s, "check"): return s.check(str(text or "")[:4000]) or None
    except Exception as e:
        print("SAFETY ERROR:", e)
    return None

def fmt_num(x):
    if isinstance(x, Fraction):
        return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"
    return str(int(x)) if float(x).is_integer() else str(round(float(x), 4))

def solve_math(q):
    text = (q or "").lower().replace("×", "x").replace("−", "-").strip()
    m = re.search(r"(-?\d+(?:\.\d+)?)?\s*x\s*([+-])\s*(\d+(?:\.\d+)?)\s*=\s*(-?\d+(?:\.\d+)?)", text)
    if m:
        a = Fraction(m.group(1)) if m.group(1) not in (None, "", "-") else Fraction(-1 if m.group(1) == "-" else 1)
        b = Fraction(m.group(3)) * (1 if m.group(2) == "+" else -1); c = Fraction(m.group(4))
        if a == 0: return None
        return (f"✅ Answer: x = {fmt_num((c-b)/a)}\n\nWorking:\n"
                f"{fmt_num(a)}x {'+' if b >= 0 else '-'} {fmt_num(abs(b))} = {fmt_num(c)}\n"
                f"{fmt_num(a)}x = {fmt_num(c-b)}\nx = {fmt_num(c-b)} ÷ {fmt_num(a)} = {fmt_num((c-b)/a)}")
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*x\s*=\s*(-?\d+(?:\.\d+)?)", text)
    if m:
        a, c = Fraction(m.group(1)), Fraction(m.group(2))
        if a: return f"✅ Answer: x = {fmt_num(c/a)}\n\nWorking:\nx = {fmt_num(c)} ÷ {fmt_num(a)} = {fmt_num(c/a)}"
    expr = re.sub(r"^(solve|calculate|what is|find)\s+", "", text).strip(" ?=")
    if "**" in expr or len(expr) > 60:
        return None
    if re.fullmatch(r"[0-9+\-*/(). ]+", expr) and re.search(r"[+\-*/]", expr):
        try: return f"✅ Answer: {expr} = {fmt_num(eval(expr, {'__builtins__': {}}, {}))}"
        except Exception: return None
    return None

LOCAL_KNOWLEDGE = {
 "agriculture": "Agriculture is growing crops and rearing animals to produce food and other useful products.\n\nIn Zimbabwe: maize, tobacco, cotton, vegetables, cattle, goats, chickens.\n\nImportance:\n• Food\n• Jobs and income\n• Raw materials for industries\n• Foreign currency from exports",
 "fruit": "A fruit is part of a flowering plant that develops from the flower and usually contains seeds.\n\nExamples: mango, banana, orange, apple, tomato.",
 "photosynthesis": "Photosynthesis is how green plants make food using sunlight, water and carbon dioxide.\n\nCarbon dioxide + Water → Glucose + Oxygen\n\nIt happens in leaves, in chlorophyll.",
 "cell": "A cell is the smallest unit of life.\n\n• Membrane: controls entry/exit\n• Cytoplasm: reactions happen\n• Nucleus: controls cell\n• Mitochondria: releases energy\nPlant cells also have cell wall and chloroplasts.",
 "algebra": "Algebra uses letters like x for unknown numbers.\n\nExample: x + 5 = 12\nx = 12 - 5 = 7",
 "urbanisation": "Urbanisation is the increase in the proportion of people living in towns and cities.\n\nCauses:\n• Rural-urban migration for jobs\n• Better schools, hospitals and services\n• Industrialisation\n\nProblems:\n• Overcrowding, housing shortage\n• Unemployment\n• Pollution, traffic congestion\n• Pressure on water and electricity",
 "urbanization": "Urbanisation is the increase in the proportion of people living in towns and cities.\n\nCauses: jobs, services, industrialisation.\nProblems: overcrowding, unemployment, pollution, housing shortage.",
}

def is_gibberish(text):
    words = re.findall(r"[A-Za-z]{2,}", text or "")
    if len(words) < 8: return True
    vowels = sum(1 for w in words if re.search(r"[aeiouAEIOU]", w))
    short = sum(1 for w in words if len(w) <= 2)
    return vowels / len(words) < 0.55 or short / len(words) > 0.45

def local_answer(q, context=""):
    text = (q or "").lower()
    if any(w in text for w in ["do you remember me","remember me","what is my name","who am i"]):
        mem = student_memory(); name = student_name()
        if name or mem:
            bits = [f"Yes friend 😊 I remember you{', ' + name if name else ''}."]
            if mem.get("form"): bits.append("You are in " + mem["form"] + ".")
            if mem.get("school"): bits.append("School: " + mem["school"] + ".")
            if mem.get("struggles"): bits.append("We are working on " + mem["struggles"] + ".")
            if mem.get("last_topic"): bits.append("Last topic: " + mem["last_topic"])
            bits.append("What shall we learn today?")
            return "\n".join(bits)
        return "Tell me friend 😊 Say: My name is... I am in Form... I will remember on this phone."
    if any(w in text for w in ["developer","who made","who created","contact","your email","your number"]):
        return CONTACT_TEXT
    math = solve_math(q)
    if math: return math
    if context and not context.startswith("VOICE_TEXT:"):
        clean = re.sub(r"^[A-Z_]+:\s*", "", context.strip())
        if is_gibberish(clean):
            return ("📄 I could not read that picture clearly, friend.\n\n"
                    "Send it straight, close, good light, no shadow, or type the question from the picture.")
        return ("📄 What is in your picture/document:\n" + " ".join(clean.split())[:900] +
                "\n\nAsk me: \"Explain this\", \"Summarise this\", or \"Answer question 1\".")
    for key, answer in LOCAL_KNOWLEDGE.items():
        if key in text: return "✅ Answer:\n" + answer
    return None

def clean_topic(q):
    topic = (q or "").lower().strip(" ?.")
    topic = re.sub(r"^(what is|what are|define|explain|meaning of|tell me about)\s+", "", topic)
    return re.sub(r"^(a|an|the)\s+", "", topic).strip()

def wiki_engine(domain, q):
    topic = clean_topic(q)
    if not topic or len(topic.split()) > 8: return None
    r = requests.get(f"https://{domain}/w/api.php", headers=HEADERS, timeout=4,
        params={"action": "query", "generator": "search", "gsrsearch": topic, "gsrlimit": 1,
                "prop": "extracts|pageimages", "exintro": 1, "explaintext": 1,
                "exsentences": 8, "piprop": "original|thumbnail", "pithumbsize": 800,
                "format": "json", "formatversion": 2})
    if not r.ok: return None
    pages = r.json().get("query", {}).get("pages", [])
    if not pages or not (pages[0].get("extract") or "").strip(): return None
    page = pages[0]
    ans = f"✅ {page.get('title') or topic.title()}\n\n{page['extract'].strip()}"
    img = ((page.get("original") or page.get("thumbnail") or {}).get("source") or "")
    if img: ans += f"\n\n🖼️ Picture: {img}"
    return ans

def wikipedia_answer(q): return wiki_engine("en.wikipedia.org", q)
def simple_wiki_answer(q): return wiki_engine("simple.wikipedia.org", q)

def duckduckgo_answer(q):
    topic = clean_topic(q)
    r = requests.get("https://api.duckduckgo.com/", headers=HEADERS, timeout=4,
        params={"q": topic, "format": "json", "no_html": 1, "skip_disambig": 1})
    if not r.ok: return None
    d = r.json()
    text = (d.get("AbstractText") or d.get("Definition") or "").strip()
    if not text:
        for item in d.get("RelatedTopics", []):
            if isinstance(item, dict) and item.get("Text"):
                text = item["Text"]; break
    if not text: return None
    ans = f"✅ {d.get('Heading') or topic.title()}\n\n{text}"
    if d.get("Image"):
        img = d["Image"]
        ans += f"\n\n🖼️ Picture: {'https://duckduckgo.com' + img if img.startswith('/') else img}"
    return ans

def google_books_answer(q):
    topic = clean_topic(q)
    r = requests.get("https://www.googleapis.com/books/v1/volumes", headers=HEADERS, timeout=4,
        params={"q": topic, "maxResults": 1, "printType": "books"})
    if not r.ok: return None
    items = r.json().get("items", [])
    if not items: return None
    info = items[0].get("volumeInfo", {})
    desc = (info.get("description") or "").strip()
    if not desc: return None
    ans = f"✅ {info.get('title') or topic.title()}\n\n{desc[:1200]}"
    img = ((info.get("imageLinks") or {}).get("thumbnail") or "").replace("http://", "https://")
    if img: ans += f"\n\n🖼️ Picture: {img}"
    return ans

def openlibrary_answer(q):
    topic = clean_topic(q)
    r = requests.get("https://openlibrary.org/search.json", headers=HEADERS, timeout=4,
        params={"q": topic, "limit": 1, "fields": "title,first_sentence,cover_i"})
    if not r.ok: return None
    docs = r.json().get("docs", [])
    if not docs: return None
    doc = docs[0]; sentence = doc.get("first_sentence") or []
    text = sentence[0] if isinstance(sentence, list) and sentence else str(sentence or "")
    if not text: return None
    ans = f"✅ {doc.get('title') or topic.title()}\n\n{text}"
    if doc.get("cover_i"):
        ans += f"\n\n🖼️ Picture: https://covers.openlibrary.org/b/id/{doc['cover_i']}-L.jpg"
    return ans

def archive_books_answer(q):
    topic = clean_topic(q)
    r = requests.get("https://archive.org/advancedsearch.php", headers=HEADERS, timeout=4,
        params={"q": f"title:({topic}) AND mediatype:texts",
                "fl[]": ["title", "description", "identifier"], "rows": 1, "output": "json"})
    if not r.ok: return None
    docs = r.json().get("response", {}).get("docs", [])
    if not docs: return None
    doc = docs[0]; desc = doc.get("description") or ""
    if isinstance(desc, list): desc = desc[0] if desc else ""
    desc = re.sub(r"<[^>]+>", "", str(desc)).strip()
    if not desc: return None
    ans = f"✅ {doc.get('title') or topic.title()}\n\n{desc[:1200]}"
    if doc.get("identifier"):
        ans += f"\n\n🖼️ Picture: https://archive.org/services/img/{doc['identifier']}"
    return ans

def wiktionary_answer(q):
    words = clean_topic(q).split()
    if len(words) != 1: return None
    r = requests.get(f"https://en.wiktionary.org/api/rest_v1/page/definition/{words[0]}",
                     headers=HEADERS, timeout=4)
    if not r.ok: return None
    for lang in r.json().get("en", []):
        for definition in lang.get("definitions", []):
            text = re.sub(r"<[^>]+>", "", definition.get("definition", "")).strip()
            if text: return f"✅ {words[0].title()}\n\n{text}"
    return None

def relevant(q, answer):
    topic_words = {w for w in clean_topic(q).split() if len(w) > 2}
    if not topic_words: return False
    return any(w in (answer or "").lower()[:800] for w in topic_words)

_answer_cache = {}
def multi_search(q):
    topic = clean_topic(q)
    if topic in _answer_cache: return _answer_cache[topic]
    result = None
    for engine in (wikipedia_answer, simple_wiki_answer, duckduckgo_answer,
                   google_books_answer, openlibrary_answer, archive_books_answer,
                   wiktionary_answer):
        try:
            ans = engine(q)
            if ans and relevant(q, ans):
                result = ans; break
        except Exception as e:
            print("ENGINE FAIL", engine.__name__, e)
    if len(_answer_cache) > 300: _answer_cache.clear()
    _answer_cache[topic] = result
    return result

def good_picture(url, title=""):
    u = (url or "").lower(); t = (title or "").lower()
    if not u.startswith("https://"): return False
    if u.split("?")[0].endswith((".svg", ".gif", ".tif", ".tiff", ".pdf")): return False
    bad = ("logo", "icon", "flag", "coat_of_arms", "symbol")
    return not any(b in u or b in t for b in bad)

def commons_picture(q):
    topic = clean_topic(q)
    if not topic: return ""
    r = requests.get("https://commons.wikimedia.org/w/api.php", headers=HEADERS, timeout=4,
        params={"action":"query","format":"json","formatversion":2,
                "generator":"search","gsrnamespace":6,"gsrlimit":8,
                "gsrsearch":f"filetype:bitmap {topic}",
                "prop":"imageinfo","iiprop":"url|size","iiurlwidth":800})
    if not r.ok: return ""
    pages = r.json().get("query", {}).get("pages", [])
    pages.sort(key=lambda p: p.get("index", 99))
    for p in pages:
        info = (p.get("imageinfo") or [{}])[0]
        url = info.get("thumburl") or info.get("url") or ""
        if info.get("width", 0) >= 300 and good_picture(url, p.get("title","")):
            return url
    return ""

def nasa_picture(q):
    topic = clean_topic(q)
    if not any(w in topic for w in ("space","planet","moon","sun","earth","star","mars")):
        return ""
    r = requests.get("https://images-api.nasa.gov/search", headers=HEADERS, timeout=4,
        params={"q": topic, "media_type": "image", "page_size": 5})
    if not r.ok: return ""
    for item in r.json().get("collection", {}).get("items", []):
        links = item.get("links") or []
        if links and good_picture(links[0].get("href","")):
            return links[0]["href"]
    return ""

def openverse_picture(q):
    topic = clean_topic(q)
    if not topic: return ""
    r = requests.get("https://api.openverse.org/v1/images/", headers=HEADERS, timeout=4,
        params={"q": topic, "page_size": 8, "filter_dead": "true",
                "fields": "url,thumbnail,title,width"})
    if not r.ok: return ""
    for item in r.json().get("results", []):
        url = item.get("thumbnail") or item.get("url") or ""
        if good_picture(url, item.get("title","")):
            return url
    return ""

_picture_cache = {}
def picture_search(q):
    topic = clean_topic(q)
    if not topic or len(topic.split()) > 8: return ""
    if topic in _picture_cache: return _picture_cache[topic]
    url = ""
    for engine in (commons_picture, nasa_picture, openverse_picture):
        try:
            url = engine(q)
            if url: break
        except Exception as e:
            print("PICTURE FAIL", engine.__name__, e)
    if len(_picture_cache) > 300: _picture_cache.clear()
    _picture_cache[topic] = url
    return url

def talentc_brain(question, context="", level="Form 1-4", subject="General",
                  language="english", mode="teacher"):
    q = str(question or "").strip()
    if context.startswith("VOICE_TEXT:"):
        q = q or context[len("VOICE_TEXT:"):].strip(); context = ""
    local = local_answer(q, context)
    if local:
        if not solve_math(q) and "Developer" not in local and not context:
            pic = picture_search(q)
            if pic: local += "\n\n🖼️ Picture: " + pic
        return local
    found = multi_search(q)
    if found:
        if "🖼️ Picture:" not in found:
            pic = picture_search(q)
            if pic: found += "\n\n🖼️ Picture: " + pic
        return found
    name = student_name()
    return (f"Sorry{' ' + name if name else ' friend'}, I could not find that yet. "
            "Try topic name only, example: human evolution, urbanisation, volcano, river.")

# ---------- Friendly Mode API ----------
@app.route("/api/friendly", methods=["GET", "POST"])
def api_friendly():
    if request.method == "POST":
        d = request.get_json(silent=True) or request.form.to_dict()
        if isinstance(d.get("student"), dict):
            learn_from_message("", d["student"])
        on = truthy(d.get("friendly"), True)
        save_memories({"friendly": "1" if on else "0"})
    u = current_user()
    return jsonify(ok=True, friendly=friendly_on(), memory=student_memory(),
                   user=u.public() if u else None,
                   answer=f"Friendly Mode {'ON 😊' if friendly_on() else 'OFF'}")

@app.route("/api/student", methods=["GET", "POST"])
def api_student():
    if request.method == "POST":
        d = request.get_json(silent=True) or request.form.to_dict()
        profile = d.get("student") if isinstance(d.get("student"), dict) else d
        learn_from_message("", profile)
        if "friendly" in d:
            save_memories({"friendly": "1" if truthy(d["friendly"]) else "0"})
    u = current_user()
    return jsonify(ok=True, friendly=friendly_on(), memory=student_memory(),
                   user=u.public() if u else None)

@app.route("/register", methods=["POST"])
def register():
    try:
        d = request.get_json(silent=True) or request.form.to_dict()
        name, email, pw = str(d.get("name","")).strip(), str(d.get("email","")).strip().lower(), str(d.get("password",""))
        if not name or "@" not in email or "." not in email.split("@")[-1] or len(pw) < 6:
            return jsonify(ok=False, answer="Enter name, valid email, password 6+ characters."), 400
        if User.query.filter_by(email=email).first():
            return jsonify(ok=False, answer="Email already registered. Login."), 409
        u = User(name=name, email=email, phone=str(d.get("phone","")).strip(),
                 school_name=str(d.get("school_name","")).strip(),
                 school_code=str(d.get("school_code","")).strip().upper(),
                 password_hash=generate_password_hash(pw), last_login=utcnow())
        db.session.add(u); db.session.commit()
        session.clear(); session["user_id"] = u.id; session.permanent = True
        learn_from_message("", d.get("student") or d.get("memory"))
        save_memories({"name": name, "school": u.school_name,
                       "friendly": "1" if truthy(d.get("friendly"), True) else "0"})
        return jsonify(ok=True, user=u.public(), memory=student_memory(),
                       friendly=friendly_on(), answer=f"Welcome {u.name} 😊")
    except Exception:
        db.session.rollback(); traceback.print_exc()
        return jsonify(ok=False, answer="Register failed. Try again."), 500

@app.route("/login", methods=["POST"])
def login():
    try:
        d = request.get_json(silent=True) or request.form.to_dict()
        u = User.query.filter_by(email=str(d.get("email","")).strip().lower()).first()
        if not u or not check_password_hash(u.password_hash, str(d.get("password",""))):
            return jsonify(ok=False, answer="Wrong email or password."), 401
        u.last_login = utcnow(); db.session.commit()
        session.clear(); session["user_id"] = u.id; session.permanent = True
        learn_from_message("", d.get("student") or d.get("memory"))
        if "friendly" in d:
            save_memories({"friendly": "1" if truthy(d["friendly"]) else "0"})
        return jsonify(ok=True, user=u.public(), memory=student_memory(),
                       friendly=friendly_on(), answer=f"Mhoro {u.name} 😊 I remember you.")
    except Exception:
        db.session.rollback(); traceback.print_exc()
        return jsonify(ok=False, answer="Login failed. Try again."), 500

@app.route("/logout", methods=["POST"])
def logout():
    session.pop("user_id", None)
    return jsonify(ok=True, answer="Logged out. Your phone still remembers you.")

@app.route("/me")
def me():
    u = current_user()
    return jsonify(ok=bool(u), user=u.public() if u else None,
                   memory=student_memory(), friendly=friendly_on())

@app.route("/about")
def about(): return jsonify(ok=True, developer=DEVELOPER, answer=CONTACT_TEXT)

@app.route("/history")
def history():
    u = current_user()
    if not u: return jsonify(ok=False, answer="Login first."), 401
    rows = Message.query.filter_by(user_id=u.id).order_by(Message.created_at.desc()).limit(50).all()
    return jsonify(ok=True, history=[{"kind": r.kind, "question": r.question,
        "answer": split_picture(r.answer)[0],
        "time": r.created_at.isoformat() if r.created_at else ""} for r in reversed(rows)])

@app.route("/clear-history", methods=["POST"])
def clear_history():
    u = current_user()
    if not u: return jsonify(ok=False, answer="Login first."), 401
    Message.query.filter_by(user_id=u.id).delete(); db.session.commit()
    return jsonify(ok=True, answer="History cleared.")

@app.route("/")
def home(): return render_template("index.html")

@app.route("/healthz")
def healthz(): return jsonify(ok=True)

@app.route("/health")
def health():
    try: users = User.query.count()
    except Exception: users = None
    return jsonify(ok=True, version="FINAL LAUNCH v21", users=users,
        database="postgres" if database_url else "sqlite",
        brains={n: bool(m) for n, m in B.items()})

@app.route("/version")
def version(): return jsonify(ok=True, version="FINAL LAUNCH v21")

@app.route("/progress")
def progress():
    u = current_user()
    if not u: return jsonify(ok=False, answer="Login first."), 401
    rows = Progress.query.filter_by(user_id=u.id).order_by(Progress.created_at.desc()).limit(100).all()
    return jsonify(ok=True, total=len(rows), subjects=dict(Counter(r.subject for r in rows)),
                   modes=dict(Counter(r.mode for r in rows)))

@app.route("/chat", methods=["POST"])
def chat():
    try:
        if not rate_ok(120): return jsonify(answer="Daily limit reached. Try tomorrow.")
        d = request.get_json(silent=True) or request.form.to_dict()
        q = str(d.get("message") or d.get("question") or "").strip()[:3000]
        level, subject = str(d.get("level","Form 1-4"))[:30], str(d.get("subject","General"))[:80]
        topic, language, mode = str(d.get("topic","General"))[:80], str(d.get("language","english"))[:30], str(d.get("mode","teacher"))[:30]
        if not q: return jsonify(answer="Talk to me friend 😊 What shall we learn?")
        learned = learn_from_message(q, d.get("student") or d.get("memory"))
        if "friendly" in d:
            save_memories({"friendly": "1" if truthy(d["friendly"]) else "0"})
        blocked = safety_block(q)
        if blocked: return jsonify(answer=blocked, memory=student_memory(), friendly=friendly_on())
        u = current_user()
        if is_smalltalk(q):
            return jsonify(answer=smalltalk_reply(q), memory=student_memory(),
                           friendly=friendly_on(), user=u.public() if u else None)
        if learned.get("name") and len(q.split()) <= 12 and not any(
                w in q.lower() for w in ["explain","solve","what is","define","quiz"]):
            mem = student_memory()
            ans = f"Mhoro {learned['name']} 😊 Nice to meet you. I will remember you on this phone."
            if mem.get("form"): ans += f"\nYou are in {mem['form']}."
            if mem.get("struggles"): ans += f"\nWe will work on {mem['struggles']} together."
            ans += "\nWhat shall we learn today?"
            save_message("chat", q, ans)
            return jsonify(answer=ans, memory=mem, friendly=friendly_on(),
                           user=u.public() if u else None)
        follow = {"causes","effects","problems","examples","explain","more","why","how"}
        if len(q.split()) <= 3 and session.get("last_topic") and q.lower().strip(" ?") in follow:
            q_full = session["last_topic"]
        else:
            q_full = q; session["last_topic"] = q
        answer = talentc_brain(q_full, level=level, subject=subject, language=language, mode=mode)
        text, pic = split_picture(answer)
        text = make_friendly(text, q)
        save_message("chat", q, text); save_progress(level, subject, topic, mode)
        return jsonify(answer=text, image_url=pic, memory=student_memory(),
                       friendly=friendly_on(), user=u.public() if u else None)
    except Exception:
        traceback.print_exc(); return jsonify(answer="Something failed, friend. Try again in 1 minute.")

ALLOWED_EXT = (".png",".jpg",".jpeg",".webp",".bmp",".pdf",".docx",".xlsx",".xlsm",".pptx",
               ".zip",".txt",".md",".csv",".html",".htm",".mp3",".wav",".m4a",".ogg",".webm",".opus",".flac")

def magic_ok(data, name):
    head = data[:16]
    if name.endswith((".jpg",".jpeg")): return head.startswith(b"\xff\xd8\xff")
    if name.endswith(".png"): return head.startswith(b"\x89PNG\r\n\x1a\n")
    if name.endswith(".webp"): return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if name.endswith(".pdf"): return head.startswith(b"%PDF")
    if name.endswith((".docx",".xlsx",".xlsm",".pptx",".zip")): return head.startswith(b"PK\x03\x04")
    if name.endswith((".ogg",".opus")): return head.startswith(b"OggS")
    if name.endswith(".wav"): return head[:4] == b"RIFF" and head[8:12] == b"WAVE"
    if name.endswith((".mp3",)): return head.startswith(b"ID3") or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")
    if name.endswith((".webm",)): return head.startswith(b"\x1a\x45\xdf\xa3")
    if name.endswith((".m4a",)): return head[4:8] == b"ftyp"
    return True

@app.route("/upload", methods=["POST"])
def upload():
    try:
        if not rate_ok(60): return jsonify(answer="Daily limit reached. Try tomorrow.")
        f = request.files.get("file")
        if not f or not f.filename:
            return jsonify(answer="No file received. Choose photo, PDF, Word or audio.")
        level = request.form.get("level", "Form 1-4"); subject = request.form.get("subject", "General")
        language = request.form.get("language", "english"); mode = request.form.get("mode", "teacher")
        if "friendly" in request.form:
            save_memories({"friendly": "1" if truthy(request.form["friendly"]) else "0"})
        user_question = (request.form.get("message") or request.form.get("question") or
                         request.form.get("caption") or "").strip()[:1000]
        if user_question: learn_from_message(user_question)
        data, filename, mimetype = f.read(), secure_filename(f.filename) or "upload.bin", f.mimetype or ""
        name = filename.lower()
        if not data: return jsonify(answer="File is empty. Choose it again.")
        if len(data) > 20 * 1024 * 1024: return jsonify(answer="File too big, max 20MB.")
        if not (name.endswith(ALLOWED_EXT) or mimetype.startswith(("image/","audio/","text/")) or mimetype == "application/pdf"):
            return jsonify(answer="Send photo, PDF, Word, Excel, PowerPoint, Zip, text or audio.")
        if not magic_ok(data, name):
            return jsonify(answer="File content does not match its type. Send original file.")
        is_image = mimetype.startswith("image/") or name.endswith((".png",".jpg",".jpeg",".webp",".bmp"))
        is_audio = mimetype.startswith("audio/") or name.endswith((".mp3",".wav",".m4a",".ogg",".webm",".opus",".flac"))
        kind = "picture" if is_image else "audio" if is_audio else "document"
        ocr_context = ""
        if B["analysing"] and hasattr(B["analysing"], "analyse_file"):
            try:
                try:
                    ocr_context = str(B["analysing"].analyse_file(data, filename, mimetype, user_question) or "").strip()
                except TypeError:
                    ocr_context = str(B["analysing"].analyse_file(data, filename, mimetype) or "").strip()
            except Exception as e:
                print("ANALYSING ERROR:", e); traceback.print_exc()
        print("EXTRACTED:", ocr_context[:500])
        if ocr_context.startswith("VOICE_TEXT:"):
            spoken = ocr_context[len("VOICE_TEXT:"):].strip()
            if not spoken: return jsonify(answer="I did not hear voice, friend. Speak close to mic and try again.")
            learn_from_message(spoken)
            blocked = safety_block(spoken)
            if blocked: return jsonify(answer=blocked, memory=student_memory(), friendly=friendly_on())
            if is_smalltalk(spoken) and not user_question:
                return jsonify(answer="You said: " + spoken + "\n\n" + smalltalk_reply(spoken),
                               memory=student_memory(), friendly=friendly_on())
            ans = talentc_brain(user_question or spoken, context=ocr_context,
                                level=level, subject=subject, language=language, mode=mode)
            text, pic = split_picture(ans)
            final = "You said: " + spoken + "\n\n" + make_friendly(text, spoken)
            save_message("audio", spoken, final); save_progress(level, subject, "Audio", mode)
            return jsonify(answer=final, image_url=pic, memory=student_memory(), friendly=friendly_on())
        if not ocr_context:
            return jsonify(answer="I could not read that file, friend. Send clearer file, or type the question.")
        if "429" in ocr_context or "Too Many Requests" in ocr_context:
            return jsonify(answer="Reading is busy. Wait 2 minutes and send again.")
        if ocr_context.startswith("OCR_NOT_INSTALLED"):
            return jsonify(answer="OCR not installed on server. Check Dockerfile tesseract-ocr.")
        if ocr_context.startswith("OCR_FAILED"):
            return jsonify(answer="I could not read that file. Send clear, straight file.")
        blocked = safety_block(user_question + "\n" + ocr_context[:2000])
        if blocked: return jsonify(answer=blocked, memory=student_memory(), friendly=friendly_on())
        ans = talentc_brain(user_question or "Explain this", context=ocr_context[:12000],
                            level=level, subject=subject, language=language, mode=mode)
        text, pic = split_picture(ans)
        text = make_friendly(text, user_question)
        save_message(kind, (user_question or ocr_context)[:1000], text)
        save_progress(level, subject, kind.title(), mode)
        return jsonify(answer=text, image_url=pic, memory=student_memory(), friendly=friendly_on())
    except Exception:
        traceback.print_exc(); return jsonify(answer="Upload failed, friend. Try clear photo, PDF, Word or audio.")

@app.route("/speak", methods=["POST"])
def speak():
    try:
        d = request.get_json(silent=True) or request.form.to_dict()
        if B["analysing"] and hasattr(B["analysing"], "speak_text"):
            audio = B["analysing"].speak_text(clean_answer(str(d.get("text","")))[:2000])
            if audio: return Response(audio, mimetype="audio/mpeg")
    except Exception as e:
        print("SPEAK ERROR:", e)
    return jsonify(ok=False)

@app.route("/feedback", methods=["POST"])
def feedback(): return jsonify(ok=True)

@app.errorhandler(413)
def too_big(e): return jsonify(answer="File too big, max 20MB."), 413

@app.errorhandler(404)
def not_found(e): return jsonify(ok=False, answer="Page not found."), 404

@app.errorhandler(500)
def server_error(e):
    db.session.rollback(); return jsonify(answer="Server error. Try again in 1 minute."), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
