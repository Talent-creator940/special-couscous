# TalentC app.py FINAL LAUNCH v16
import base64, importlib.util, os, re, json, time, secrets, traceback
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta
from fractions import Fraction
import requests
from flask import Flask, request, jsonify, render_template, Response, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix

DEVELOPER = {"name": "Tinashe Chabwinja", "phone": "+263777647498",
             "email": "tinashechabwinja@gmail.com",
             "website": "https://talentc-enteprise.onrender.com"}
CONTACT_TEXT = ("TalentC AI Developer\n"
    f"Name: {DEVELOPER['name']}\nPhone / WhatsApp: {DEVELOPER['phone']}\n"
    f"Email: {DEVELOPER['email']}\nWebsite: {DEVELOPER['website']}")

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config["MAX_CONTENT_LENGTH"] = 21 * 1024 * 1024
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SECURE"] = bool(os.getenv("RENDER"))
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True, "pool_recycle": 280}
db_url = os.getenv("DATABASE_URL", "sqlite:///talentc.db")
if db_url.startswith("postgres://"):
    db_url = "postgresql://" + db_url[len("postgres://"):]
app.config["SQLALCHEMY_DATABASE_URI"] = db_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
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
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    def public(self):
        return {"id": self.id, "name": self.name, "email": self.email,
                "phone": self.phone, "school_name": self.school_name,
                "school_code": self.school_code, "plan": self.plan, "role": self.role}

class Message(db.Model):
    __tablename__ = "messages"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    kind = db.Column(db.String(30), default="chat")
    question = db.Column(db.Text, default="")
    answer = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Progress(db.Model):
    __tablename__ = "progress"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    level = db.Column(db.String(30), default="")
    subject = db.Column(db.String(80), default="")
    topic = db.Column(db.String(80), default="")
    mode = db.Column(db.String(30), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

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
        if not os.path.exists(filename):
            print("MISSING", filename); return None
        spec = importlib.util.spec_from_file_location(name, filename)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module); print("Loaded", filename); return module
    except Exception as e:
        print("FAILED", filename, e); traceback.print_exc(); return None

B = {"analysing": load_module("analysing", "2_analysing_brain.py"),
     "safety": load_module("safety", "12_safety_ministry_brain.py")}

def clean_answer(text):
    t = str(text or "").strip()
    t = re.sub(r"(?im)^\s*(source|sources|reference|references)\s*:.*$", "", t)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"(?i)\b(wikipedia|duckduckgo|wiktionary)\b", "TalentC Brain", t)
    t = re.sub(r"^(EXTRACTED_\w+|VOICE_TEXT|IMAGE_ANALYSIS):\s*", "", t, flags=re.M)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    t = re.sub(r"\n*—\s*TalentC (AI|Brain)\s*$", "", t).strip()
    if not t:
        t = "I could not find a clear answer. Try again with more detail."
    return t + "\n\n— TalentC Brain"

@app.after_request
def sanitize(response):
    try:
        if response.is_json:
            data = response.get_json(silent=True)
            if isinstance(data, dict) and "answer" in data:
                if DEVELOPER["email"] not in str(data["answer"]):
                    data["answer"] = clean_answer(data["answer"])
                elif "TalentC Brain" not in str(data["answer"]):
                    data["answer"] = str(data["answer"]).strip() + "\n\n— TalentC Brain"
                data.pop("brain", None)
                response.set_data(json.dumps(data)); response.content_type = "application/json"
    except Exception:
        pass
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if request.is_secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response

@app.route("/chat", methods=["OPTIONS"])
@app.route("/upload", methods=["OPTIONS"])
@app.route("/login", methods=["OPTIONS"])
@app.route("/register", methods=["OPTIONS"])
def options_ok():
    return ("", 204)

def is_smalltalk(q):
    words = re.sub(r"[^a-z ]", "", (q or "").lower()).strip().split()
    greet = {"hi","hello","hey","mhoro","hie","morning","afternoon","evening",
             "thanks","thank","ok","okay","sharp","bye","good","fine","yes","no","lol"}
    return bool(words) and len(words) <= 3 and all(w in greet for w in words)

def smalltalk_reply(q):
    t = (q or "").lower()
    if "thank" in t: return "You're welcome. What subject next?"
    if "bye" in t: return "Sharp, goodbye. Come back for schoolwork help."
    u = current_user()
    return (f"Mhoro{' ' + u.name if u else ''}! I am TalentC AI.\n"
            "Ask a school question, speak with the mic, or attach a picture, PDF, Word or audio.")

_hits = defaultdict(deque)
def rate_ok(limit=60, window=3600):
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

SYSTEM_PROMPT = """You are TalentC Brain, a Zimbabwean school teacher AI created by Tinashe Chabwinja.
Answer the learner's exact question directly. Never give dictionary definitions of words in the question.
Never mention Wikipedia, search engines, sources, links, Gemini, Groq or any other AI.
Simple clear language. Maths show steps. ZIMSEC style give marking points.
Picture: say what is in picture, read text, answer question about it.
Voice: answer spoken question. Shona if requested, Ndebele if requested.
No exam leaks. Age-appropriate."""

def fmt_num(x):
    if isinstance(x, Fraction):
        return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"
    return str(int(x)) if float(x).is_integer() else str(round(float(x), 4))

def solve_math(q):
    text = (q or "").lower().replace("×", "x").replace("−", "-").strip()
    m = re.search(r"(-?\d+(?:\.\d+)?)?\s*x\s*([+-])\s*(\d+(?:\.\d+)?)\s*=\s*(-?\d+(?:\.\d+)?)", text)
    if m:
        a = Fraction(m.group(1)) if m.group(1) not in (None, "", "-") else Fraction(-1 if m.group(1) == "-" else 1)
        b = Fraction(m.group(3)) * (1 if m.group(2) == "+" else -1)
        c = Fraction(m.group(4))
        if a == 0: return None
        x = (c - b) / a
        return (f"✅ Answer: x = {fmt_num(x)}\n\nWorking:\n"
                f"{fmt_num(a)}x {'+' if b >= 0 else '-'} {fmt_num(abs(b))} = {fmt_num(c)}\n"
                f"{fmt_num(a)}x = {fmt_num(c-b)}\nx = {fmt_num(c-b)} ÷ {fmt_num(a)} = {fmt_num(x)}")
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*x\s*=\s*(-?\d+(?:\.\d+)?)", text)
    if m:
        a, c = Fraction(m.group(1)), Fraction(m.group(2))
        if a: return f"✅ Answer: x = {fmt_num(c/a)}\n\nWorking:\nx = {fmt_num(c)} ÷ {fmt_num(a)} = {fmt_num(c/a)}"
    expr = re.sub(r"^(solve|calculate|what is|find)\s+", "", text).strip(" ?=")
    if re.fullmatch(r"[0-9+\-*/(). ]+", expr) and re.search(r"[+\-*/]", expr):
        try:
            return f"✅ Answer: {expr} = {fmt_num(eval(expr, {'__builtins__': {}}, {}))}"
        except Exception:
            return None
    return None

LOCAL_KNOWLEDGE = {
 "agriculture": "Agriculture is growing crops and rearing animals to produce food and other useful products.\n\nIn Zimbabwe: maize, tobacco, cotton, vegetables, cattle, goats, chickens.\n\nImportance:\n• Food\n• Jobs and income\n• Raw materials for industries\n• Foreign currency from exports",
 "fruit": "A fruit is part of a flowering plant that develops from the flower and usually contains seeds.\n\nExamples: mango, banana, orange, apple, tomato.",
 "photosynthesis": "Photosynthesis is how green plants make food using sunlight, water and carbon dioxide.\n\nCarbon dioxide + Water → Glucose + Oxygen\n\nIt happens in leaves, in chlorophyll.",
 "cell": "A cell is the smallest unit of life.\n\n• Membrane: controls entry/exit\n• Cytoplasm: reactions happen\n• Nucleus: controls cell\n• Mitochondria: releases energy\nPlant cells also have cell wall and chloroplasts.",
 "algebra": "Algebra uses letters like x for unknown numbers.\n\nExample: x + 5 = 12\nx = 12 - 5 = 7",
}

def local_answer(q, context=""):
    text = (q or "").lower()
    if any(w in text for w in ["developer","who made","who created","contact","your email","your number","website"]):
        return CONTACT_TEXT
    math = solve_math(q)
    if math: return math
    if context and not context.startswith("VOICE_TEXT:"):
        clean = re.sub(r"^[A-Z_]+:\s*", "", context.strip())
        if len(re.findall(r"[A-Za-z]{3,}", clean)) >= 8:
            return ("📄 What is in your picture/document:\n" + " ".join(clean.split())[:900] +
                    "\n\nAsk me: \"Explain this\", \"Summarise this\", or \"Answer question 1\".")
    for key, answer in LOCAL_KNOWLEDGE.items():
        if key in text: return "✅ Answer:\n" + answer
    return None

def gemini_answer(prompt, image_data=None, image_mime=None, model=None):
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not key: return None
    model = model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    parts = [{"text": SYSTEM_PROMPT + "\n\n" + prompt}]
    if image_data:
        parts.append({"inline_data": {"mime_type": image_mime or "image/jpeg",
                      "data": base64.b64encode(image_data).decode()}})
    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"Content-Type": "application/json", "x-goog-api-key": key},
            json={"contents": [{"parts": parts}],
                  "generationConfig": {"temperature": 0.4, "maxOutputTokens": 1200}}, timeout=60)
        print("GEMINI", model, r.status_code)
        if not r.ok:
            print(r.text[:500])
            if model != "gemini-3.8-flash":
                return gemini_answer(prompt, image_data, image_mime, "gemini-3.8-flash")
            return None
        out = []
        for cand in r.json().get("candidates", []):
            for part in cand.get("content", {}).get("parts", []):
                if part.get("text"): out.append(part["text"])
        return "\n".join(out).strip() or None
    except Exception as e:
        print("GEMINI ERROR:", e); return None

def groq_answer(prompt):
    key = os.getenv("GROQ_API_KEY")
    if not key: return None
    try:
        r = requests.post("https://api.groq.com/openai/v1/chat/completions",
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
            json={"model": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
                  "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                               {"role": "user", "content": prompt}],
                  "temperature": 0.4, "max_tokens": 1200}, timeout=60)
        if not r.ok:
            print("GROQ", r.status_code, r.text[:300]); return None
        return r.json()["choices"][0]["message"]["content"].strip() or None
    except Exception as e:
        print("GROQ ERROR:", e); return None

def talentc_brain(question, context="", level="Form 1-4", subject="General",
                  language="english", mode="teacher", image_data=None, image_mime=None):
    q = str(question or "").strip()
    local = local_answer(q, context if not image_data else "")
    if local and (solve_math(q) or "Developer" in local): return local
    if image_data:
        prompt = (f"Level: {level}. Subject: {subject}. Language: {language}. Mode: {mode}.\n"
                  "Look at picture. 1. Say what is in it. 2. Read important text/numbers. "
                  f"3. Answer: {q or 'Explain this picture.'}")
        ans = gemini_answer(prompt, image_data, image_mime)
        if ans: return ans
        if context:
            local = local_answer(q, context)
            if local: return local
        return ("I received your picture, but vision is not switched on yet. "
                "Add GEMINI_API_KEY in Render Environment. Type question from picture meanwhile.")
    if context.startswith("VOICE_TEXT:"):
        spoken = context[len("VOICE_TEXT:"):].strip()
        prompt = (f"Level: {level}. Subject: {subject}. Language: {language}. Mode: {mode}.\n"
                  f"Learner spoke: {spoken}\nAnswer that exact question.")
    elif context:
        prompt = (f"Level: {level}. Subject: {subject}. Language: {language}. Mode: {mode}.\n"
                  f"Upload text:\n{context[:10000]}\n\nQuestion: {q or 'Explain this'}\n"
                  "Say what upload is about, then answer using upload.")
    else:
        prompt = (f"Level: {level}. Subject: {subject}. Language: {language}. Mode: {mode}.\n"
                  f"Learner question: {q}")
    ans = gemini_answer(prompt) or groq_answer(prompt)
    if ans: return ans
    if local: return local
    return ("TalentC Brain needs AI key switched on. Add GEMINI_API_KEY in Render Environment, "
            "then redeploy. Meanwhile ask maths, agriculture, fruit, photosynthesis, cells or algebra.")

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
                 password_hash=generate_password_hash(pw), last_login=datetime.utcnow())
        db.session.add(u); db.session.commit(); session["user_id"] = u.id; session.permanent = True
        return jsonify(ok=True, user=u.public(), answer=f"Welcome {u.name}")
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
        u.last_login = datetime.utcnow(); db.session.commit()
        session["user_id"] = u.id; session.permanent = True
        return jsonify(ok=True, user=u.public(), answer=f"Mhoro {u.name}")
    except Exception:
        db.session.rollback(); traceback.print_exc()
        return jsonify(ok=False, answer="Login failed. Try again."), 500

@app.route("/logout", methods=["POST"])
def logout():
    session.clear(); return jsonify(ok=True, answer="Logged out.")

@app.route("/me")
def me():
    u = current_user(); return jsonify(ok=bool(u), user=u.public() if u else None)

@app.route("/about")
def about():
    return jsonify(ok=True, developer=DEVELOPER, answer=CONTACT_TEXT)

@app.route("/history")
def history():
    u = current_user()
    if not u: return jsonify(ok=False, answer="Login first."), 401
    rows = Message.query.filter_by(user_id=u.id).order_by(Message.created_at.desc()).limit(50).all()
    return jsonify(ok=True, history=[{"kind": r.kind, "question": r.question, "answer": r.answer,
        "time": r.created_at.isoformat() if r.created_at else ""} for r in reversed(rows)])

@app.route("/clear-history", methods=["POST"])
def clear_history():
    u = current_user()
    if not u: return jsonify(ok=False, answer="Login first."), 401
    Message.query.filter_by(user_id=u.id).delete(); db.session.commit()
    return jsonify(ok=True, answer="History cleared.")

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/healthz")
def healthz():
    return jsonify(ok=True)

@app.route("/health")
def health():
    try: users = User.query.count()
    except Exception: users = None
    return jsonify(ok=True, version="FINAL LAUNCH v16", developer=DEVELOPER, users=users,
        database="postgres" if "postgresql" in db_url else "sqlite",
        brains={n: bool(m) for n, m in B.items()},
        ai_key=bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or os.getenv("GROQ_API_KEY")),
        vision=bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")))

@app.route("/version")
def version():
    return jsonify(ok=True, version="FINAL LAUNCH v16")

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
        if not rate_ok(60): return jsonify(answer="Daily limit reached. Try tomorrow.")
        d = request.get_json(silent=True) or request.form.to_dict()
        q = str(d.get("message") or d.get("question") or "").strip()[:3000]
        level, subject = str(d.get("level","Form 1-4"))[:30], str(d.get("subject","General"))[:80]
        topic, language, mode = str(d.get("topic","General"))[:80], str(d.get("language","english"))[:30], str(d.get("mode","teacher"))[:30]
        if not q: return jsonify(answer="Type a question.")
        blocked = safety_block(q)
        if blocked: return jsonify(answer=blocked)
        if is_smalltalk(q): return jsonify(answer=smalltalk_reply(q))
        answer = talentc_brain(q, level=level, subject=subject, language=language, mode=mode)
        save_message("chat", q, answer); save_progress(level, subject, topic, mode)
        return jsonify(answer=answer)
    except Exception:
        traceback.print_exc(); return jsonify(answer="Something failed. Try again in 1 minute.")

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
    return True

@app.route("/upload", methods=["POST"])
def upload():
    try:
        if not rate_ok(30): return jsonify(answer="Daily limit reached. Try tomorrow.")
        f = request.files.get("file")
        if not f or not f.filename:
            return jsonify(answer="No file received. Choose photo, PDF, Word or audio.")
        level = request.form.get("level", "Form 1-4"); subject = request.form.get("subject", "General")
        language = request.form.get("language", "english"); mode = request.form.get("mode", "teacher")
        user_question = (request.form.get("message") or request.form.get("question") or
                         request.form.get("caption") or "").strip()[:1000]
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
        if is_image:
            blocked = safety_block(user_question)
            if blocked: return jsonify(answer=blocked)
            mime = mimetype if mimetype.startswith("image/") else (
                "image/png" if name.endswith(".png") else "image/webp" if name.endswith(".webp") else "image/jpeg")
            ans = talentc_brain(user_question or "Explain this picture", context=ocr_context,
                level=level, subject=subject, language=language, mode=mode, image_data=data, image_mime=mime)
            save_message(kind, user_question or filename, ans); save_progress(level, subject, "Picture", mode)
            return jsonify(answer=ans)
        if not ocr_context:
            return jsonify(answer="Python could not read that file. Send clearer file, or type the question.")
        if "429" in ocr_context or "Too Many Requests" in ocr_context:
            return jsonify(answer="Reading is busy. Wait 2 minutes and send again.")
        if ocr_context.startswith("OCR_NOT_INSTALLED"):
            return jsonify(answer="OCR not installed on server. Check Dockerfile tesseract-ocr.")
        if ocr_context.startswith("OCR_FAILED"):
            return jsonify(answer="Python could not read that file. Send clear, straight file.")
        if ocr_context.startswith("VOICE_TEXT:"):
            spoken = ocr_context[len("VOICE_TEXT:"):].strip()
            if not spoken: return jsonify(answer="Python did not hear voice. Speak close to mic and try again.")
            blocked = safety_block(spoken)
            if blocked: return jsonify(answer=blocked)
            if is_smalltalk(spoken) and not user_question:
                return jsonify(answer="You said: " + spoken + "\n\n" + smalltalk_reply(spoken))
            ans = talentc_brain(user_question or spoken, context=ocr_context,
                                level=level, subject=subject, language=language, mode=mode)
            final = "You said: " + spoken + "\n\n" + ans
            save_message("audio", spoken, final); save_progress(level, subject, "Audio", mode)
            return jsonify(answer=final)
        blocked = safety_block(user_question + "\n" + ocr_context[:2000])
        if blocked: return jsonify(answer=blocked)
        ans = talentc_brain(user_question or "Explain this", context=ocr_context[:12000],
                            level=level, subject=subject, language=language, mode=mode)
        save_message(kind, (user_question or ocr_context)[:1000], ans)
        save_progress(level, subject, kind.title(), mode)
        return jsonify(answer=ans)
    except Exception:
        traceback.print_exc(); return jsonify(answer="Upload failed. Try clear photo, PDF, Word or audio.")

@app.route("/speak", methods=["POST"])
def speak():
    try:
        d = request.get_json(silent=True) or request.form.to_dict()
        if B["analysing"] and hasattr(B["analysing"], "speak_text"):
            audio = B["analysing"].speak_text(str(d.get("text",""))[:2000])
            if audio: return Response(audio, mimetype="audio/mpeg")
    except Exception as e:
        print("SPEAK ERROR:", e)
    return jsonify(ok=False)

@app.route("/feedback", methods=["POST"])
def feedback():
    return jsonify(ok=True)

@app.errorhandler(413)
def too_big(e):
    return jsonify(answer="File too big, max 20MB."), 413

@app.errorhandler(404)
def not_found(e):
    return jsonify(ok=False, answer="Page not found."), 404

@app.errorhandler(500)
def server_error(e):
    db.session.rollback(); return jsonify(answer="Server error. Try again in 1 minute."), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
