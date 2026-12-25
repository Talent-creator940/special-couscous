# TalentC Premium Vision - app.py
# TalentC AI by Tinashe Chabwinja. Sources private, never shown.
import importlib.util, os, re, io, json, traceback
from collections import Counter
from datetime import datetime
from flask import Flask, request, jsonify, render_template, Response, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
app.secret_key = os.getenv("SECRET_KEY", "talentc-dev-secret-change-me")
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_HTTPONLY"] = True

db_url = os.getenv("DATABASE_URL", "sqlite:///talentc.db")
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)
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
        db.create_all()
        print("Users database ready")
except Exception as e:
    print("DATABASE INIT FAILED:", e); traceback.print_exc()

def current_user():
    try:
        uid = session.get("user_id")
        return db.session.get(User, uid) if uid else None
    except Exception:
        return None

def save_message(kind, question, answer):
    try:
        user = current_user()
        if user:
            db.session.add(Message(user_id=user.id, kind=kind,
                question=str(question)[:3000], answer=str(answer)[:6000]))
            db.session.commit()
    except Exception as e:
        db.session.rollback(); print("SAVE MESSAGE ERROR:", e)

def save_progress(level, subject, topic, mode):
    try:
        user = current_user()
        if user:
            db.session.add(Progress(user_id=user.id, level=level[:30],
                subject=subject[:80], topic=topic[:80], mode=mode[:30]))
            db.session.commit()
    except Exception:
        db.session.rollback()

def load(name, filename):
    try:
        spec = importlib.util.spec_from_file_location(name, filename)
        if spec is None or spec.loader is None:
            print(f"FAILED {filename}: no spec"); return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        print(f"Loaded {filename}"); return module
    except Exception as e:
        print(f"FAILED {filename}: {e}"); return None

B = {
    "responding": load("responding", "1_responding_brain.py"),
    "analysing":  load("analysing",  "2_analysing_brain.py"),
    "brain":      load("brain",      "3_online_brain.py"),
    "verifier":   load("verifier",   "4_verification_bot.py"),
    "backup":     load("backup",     "5_gsk_backup.py"),
    "music":      load("music",      "6_music_africa_brain.py"),
    "dataset":    load("dataset",    "7_dataset_model_brain.py"),
    "predict":    load("predict",    "8_predictive_robot_brain.py"),
    "router":     load("router",     "9_router_brain.py"),
    "cache":      load("cache",      "10_cache_many_users_brain.py"),
    "scraper":    load("scraper",    "11_scraper_teacher_brain.py"),
    "safety":     load("safety",     "12_safety_ministry_brain.py"),
}

def _clean_answer(text):
    t = str(text or "")
    keep = {"talentc-enterprise.netlify.app": "TALENTC_WEBSITE",
            "talentc-enterprise.onrender.com": "TALENTC_WEBSITE2",
            "zimlearnai.onrender.com": "TALENTC_AI_SITE"}
    for k, v in keep.items(): t = t.replace(k, v)
    t = re.sub(r"^(EXTRACTED_\w+|VOICE_TEXT):\s*", "", t.strip(), flags=re.M)
    t = re.split(r"\n\s*(Source|Sources|References|More detail|Read more)\s*:", t, flags=re.I)[0]
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\b(www\.)?[a-z0-9-]+\.(com|org|net|info|app|co\.zw|ac\.zw)(/\S*)?", "", t, flags=re.I)
    bad = ("wikipedia","wiktionary","duckduckgo","bing","google search",
           "search engine","open library","archive.org","merriam-webster")
    lines = [ln.rstrip() for ln in t.splitlines()
             if not any(b in ln.lower() for b in bad)
             and not any(x in ln for x in ("function(", "document.", "sj_log", "]]>"))]
    t = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", "\n".join(lines))).strip(" -•·\n")
    for k, v in keep.items(): t = t.replace(v, k)
    if not t: t = "I could not find a clear answer. Try asking in a different way."
    if "TalentC AI" not in t[-40:]: t += "\n\n— TalentC AI"
    return t

@app.after_request
def _sanitize(response):
    try:
        if response.is_json:
            data = response.get_json(silent=True)
            if isinstance(data, dict) and "answer" in data:
                data["answer"] = _clean_answer(data["answer"])
                data.pop("brain", None)
                response.set_data(json.dumps(data))
                response.content_type = "application/json"
    except Exception:
        pass
    return response

def _is_smalltalk(q):
    t = re.sub(r"[^a-z ]", "", (q or "").lower()).strip()
    t = re.sub(r"(.)\1+", r"\1", t)
    words = t.split()
    greetings = {"hi","heu","hello","hey","mhoro","hie","yo","sup","morning",
                 "afternoon","evening","thanks","thank","ok","okay","sharp",
                 "bye","good","fine","yes","no","lol","ehe","hongu","please"}
    return (not words) or (len(words) <= 3 and all(w in greetings for w in words))

def _smalltalk_reply(q):
    t = (q or "").lower()
    if "thank" in t: return "You're welcome boss. What subject are we studying next?"
    if "bye" in t: return "Sharp, goodbye. Come back when you need help with schoolwork."
    if "morning" in t: return "Morning! Mhoro. What are we learning today?"
    user = current_user()
    name = f" {user.name}" if user else ""
    return (f"Mhoro{name}! I am TalentC AI, created by Tinashe Chabwinja.\n"
            "Choose level, subject and mode, then ask me a school question, "
            "or attach a notebook photo / PDF.")

def user_ip():
    fwd = request.headers.get("X-Forwarded-For", "")
    return fwd.split(",")[0].strip() if fwd else (request.remote_addr or "unknown")

def allowed():
    try:
        if B["cache"] and hasattr(B["cache"], "allowed"):
            return bool(B["cache"].allowed(user_ip()))
    except Exception:
        pass
    return True

def route(q, context=""):
    try:
        if B["router"] and hasattr(B["router"], "route"):
            result = B["router"].route(q, B, context=context)
            answer = result[0] if isinstance(result, (tuple, list)) else result
            if str(answer or "").strip(): return str(answer), ""
    except Exception as e:
        print("ROUTER ERROR:", e)
    try:
        if B["responding"] and hasattr(B["responding"], "respond"):
            answer = B["responding"].respond(q, context=context)
            if str(answer or "").strip(): return str(answer), ""
    except Exception as e:
        print("RESPONDING ERROR:", e)
    return "TalentC AI is waking up. Try again in 1 minute.", ""

def safety_block(text):
    s = B.get("safety")
    try:
        if s and hasattr(s, "safety_check"):
            return s.safety_check(text)
    except Exception as e:
        print("SAFETY ERROR:", e)
    return None

def ministry_prompt(q, level, subject, topic, language, mode, kind="chat"):
    s = B.get("safety")
    try:
        if s and hasattr(s, "build_prompt"):
            return s.build_prompt(q, level, subject, topic, language, mode, kind)
    except Exception as e:
        print("MINISTRY PROMPT ERROR:", e)
    return q

def _clean_extracted(text):
    text = re.sub(r"^(EXTRACTED_\w+|VOICE_TEXT):\s*", "", text or "").strip()
    text = re.sub(r"^(QUESTION|PDF):.*?\n\n", "", text, flags=re.S)
    lines, seen = [], set()
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip(" |•·")
        if len(line) < 2 or re.fullmatch(r"[^A-Za-z0-9@+]+", line): continue
        if sum(c.isalpha() for c in line) < 2 and "@" not in line: continue
        if line.lower() in seen: continue
        seen.add(line.lower()); lines.append(line)
    return lines

def _is_test_paper(lines):
    text = "\n".join(lines).lower()
    questions = [l for l in lines if "?" in l and len(l) > 12]
    numbered = [l for l in lines if re.match(r"^(\d+[\).]|q\d+|question\s*\d+)", l, re.I)]
    keywords = ("answer all","marks","section a","section b","choose the correct",
                "calculate","solve","explain why","state ","define ",
                "multiple choice","test","exam","homework","assignment")
    return len(questions) >= 1 or len(numbered) >= 2 or any(k in text for k in keywords)

def _answer_extracted(extracted):
    lines = _clean_extracted(extracted)
    if not lines:
        return "I could not read clear text. Send a clearer, straight photo.", "show", ""
    paper = "\n".join(lines)
    if "@" in paper and re.search(r"\+\d{3}[\d ]{7,}", paper):
        return "From your picture:\n\n" + paper, "show", paper
    if _is_test_paper(lines):
        return None, "test", paper
    return "From your picture:\n\n" + paper, "show", paper

def _test_answer(paper):
    blocked = safety_block(paper)
    if blocked: return blocked
    prompt = ministry_prompt(
        "TEACHER MODE test help. Answer ONLY questions on this paper. "
        "For each: Q number, hint, step-by-step working, marking points, final answer. "
        "If unclear write: Unclear in picture, send clearer photo.\n\nPAPER:\n" + paper[:3500],
        "Form 1-4", "General", "Test Paper", "english", "teacher", "test")
    answer, _ = route(prompt, context=paper[:3500])
    return "Answers from your paper:\n\n" + answer

def _shrink_image(data, filename):
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.thumbnail((1600, 1600))
        out = io.BytesIO(); img.save(out, format="JPEG", quality=85, optimize=True)
        return out.getvalue(), "upload.jpg", "image/jpeg"
    except Exception as e:
        print("SHRINK FAILED:", e); return data, filename, ""

@app.route("/register", methods=["POST"])
def register():
    try:
        data = request.get_json(silent=True) or {}
        name = str(data.get("name", "")).strip()
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))
        if not name or "@" not in email or len(password) < 6:
            return jsonify(ok=False, answer="Enter name, valid email, password 6+ characters."), 400
        if User.query.filter_by(email=email).first():
            return jsonify(ok=False, answer="Email already registered. Login."), 409
        user = User(name=name, email=email,
            phone=str(data.get("phone", "")).strip(),
            school_name=str(data.get("school_name", "")).strip(),
            school_code=str(data.get("school_code", "")).strip().upper(),
            role="learner", plan="free",
            password_hash=generate_password_hash(password),
            last_login=datetime.utcnow())
        db.session.add(user); db.session.commit()
        session["user_id"] = user.id
        return jsonify(ok=True, user=user.public(), answer=f"Welcome {user.name}, account created.")
    except Exception:
        db.session.rollback(); traceback.print_exc()
        return jsonify(ok=False, answer="Register failed. Try again."), 500

@app.route("/login", methods=["POST"])
def login():
    try:
        data = request.get_json(silent=True) or {}
        user = User.query.filter_by(email=str(data.get("email","")).strip().lower()).first()
        if not user or not check_password_hash(user.password_hash, str(data.get("password",""))):
            return jsonify(ok=False, answer="Wrong email or password."), 401
        user.last_login = datetime.utcnow(); db.session.commit()
        session["user_id"] = user.id
        return jsonify(ok=True, user=user.public(), answer=f"Mhoro {user.name}, welcome back.")
    except Exception:
        db.session.rollback(); traceback.print_exc()
        return jsonify(ok=False, answer="Login failed. Try again."), 500

@app.route("/logout", methods=["POST"])
def logout():
    session.pop("user_id", None); return jsonify(ok=True, answer="Logged out.")

@app.route("/me")
def me():
    user = current_user()
    return jsonify(ok=bool(user), user=user.public() if user else None)

@app.route("/history")
def history():
    user = current_user()
    if not user: return jsonify(ok=False, answer="Login first."), 401
    rows = Message.query.filter_by(user_id=user.id).order_by(Message.created_at.desc()).limit(50).all()
    return jsonify(ok=True, history=[{"kind": r.kind, "question": r.question,
        "answer": r.answer, "time": r.created_at.isoformat() if r.created_at else ""}
        for r in reversed(rows)])

@app.route("/clear-history", methods=["POST"])
def clear_history():
    user = current_user()
    if not user: return jsonify(ok=False, answer="Login first."), 401
    Message.query.filter_by(user_id=user.id).delete(); db.session.commit()
    return jsonify(ok=True, answer="History cleared.")

@app.route("/")
def home(): return render_template("index.html")

@app.route("/health")
def health():
    try: users = User.query.count()
    except Exception: users = None
    return jsonify(ok=True, version="Premium Vision v10 Ministry",
        owner="Tinashe Chabwinja", users=users,
        database="postgres" if "postgresql" in db_url else "sqlite",
        brains={name: bool(module) for name, module in B.items()})

@app.route("/ministry")
def ministry():
    s = B.get("safety")
    info = {}
    try:
        if s and hasattr(s, "ministry_info"): info = s.ministry_info()
    except Exception: traceback.print_exc()
    return jsonify(ok=True, ministry=info,
        creator="Tinashe Chabwinja, Zimbabwe",
        pilot="Free school pilot, teacher supervised")

@app.route("/progress")
def progress():
    user = current_user()
    if not user: return jsonify(ok=False, answer="Login first."), 401
    rows = Progress.query.filter_by(user_id=user.id).order_by(Progress.created_at.desc()).limit(100).all()
    return jsonify(ok=True, total=len(rows),
        subjects=dict(Counter(r.subject for r in rows)),
        modes=dict(Counter(r.mode for r in rows)),
        recent=[{"level": r.level, "subject": r.subject, "topic": r.topic, "mode": r.mode} for r in rows[:20]])

@app.route("/teacher-summary")
def teacher_summary():
    user = current_user()
    if not user or user.role not in ("teacher", "admin"):
        return jsonify(ok=False, answer="Teacher login only."), 403
    if user.school_code:
        rows = (Progress.query.join(User, Progress.user_id == User.id)
                .filter(User.school_code == user.school_code)
                .order_by(Progress.created_at.desc()).limit(500).all())
    else:
        rows = Progress.query.filter_by(user_id=user.id).limit(500).all()
    return jsonify(ok=True, school_code=user.school_code, total=len(rows),
        subjects=dict(Counter(r.subject for r in rows)),
        weak_topics=dict(Counter(r.topic for r in rows).most_common(10)))

@app.route("/chat", methods=["POST"])
def chat():
    try:
        if not allowed(): return jsonify(answer="Daily limit reached. Try tomorrow.")
        data = request.get_json(silent=True) or {}
        q = str(data.get("message", "")).strip()[:3000]
        level = str(data.get("level", "Form 1-4"))[:30]
        subject = str(data.get("subject", "General"))[:80]
        topic = str(data.get("topic", "General"))[:80]
        language = str(data.get("language", "english"))[:20]
        mode = str(data.get("mode", "teacher"))[:30]
        if not q: return jsonify(answer="Type a question.")
        blocked = safety_block(q)
        if blocked: return jsonify(answer=blocked)
        if _is_smalltalk(q): return jsonify(answer=_smalltalk_reply(q))
        prompt = ministry_prompt(q, level, subject, topic, language, mode, "chat")
        answer, _ = route(prompt, context=q)
        save_message("chat", q, answer)
        save_progress(level, subject, topic, mode)
        return jsonify(answer=answer)
    except Exception:
        traceback.print_exc()
        return jsonify(answer="Something failed. Try again in 1 minute.")

@app.route("/upload", methods=["POST"])
def upload():
    try:
        if not allowed(): return jsonify(answer="Daily limit reached. Try tomorrow.")
        f = request.files.get("file")
        if not f or not f.filename:
            return jsonify(answer="No file received. Tap attach and choose photo/PDF.")
        if not B["analysing"] or not hasattr(B["analysing"], "analyse_file"):
            return jsonify(answer="Analysing is waking up. Try again in 1 minute.")
        data, filename, mimetype = f.read(), f.filename, (f.mimetype or "")
        if not data: return jsonify(answer="File is empty. Choose the picture again.")
        is_image = mimetype.startswith("image/") or filename.lower().endswith(
            (".png", ".jpg", ".jpeg", ".webp", ".bmp"))
        if is_image:
            data, filename, mimetype = _shrink_image(data, filename)
            mimetype = mimetype or "image/jpeg"
        try:
            result = B["analysing"].analyse_file(data, filename, mimetype)
        except Exception:
            traceback.print_exc()
            result = B["analysing"].analyse_file(data, "upload.jpg", "image/jpeg")
        result = str(result or "").strip()
        if not result: return jsonify(answer="I could not read that picture. Send a clearer photo.")

        if result.startswith("VOICE_TEXT:"):
            text = result[11:].strip()
            if not text: return jsonify(answer="Voice not heard. Tap mic and speak again.")
            blocked = safety_block(text)
            if blocked: return jsonify(answer=blocked)
            if _is_smalltalk(text): return jsonify(answer=_smalltalk_reply(text))
            answer, _ = route(ministry_prompt(text, "Form 1-4", "General", "Voice", "english", "teacher", "voice"), context=text)
            final = "You said: " + text + "\n\n" + answer
            save_message("voice", text, final)
            return jsonify(answer=final)

        if result.startswith("EXTRACTED_") or is_image:
            raw = result if result.startswith("EXTRACTED_") else "EXTRACTED_IMAGE: " + result
            reply, mode, paper = _answer_extracted(raw)
            final = _test_answer(paper) if mode == "test" else reply
            save_message("upload", paper[:1000], final)
            save_progress("Form 1-4", "General", "Upload", mode)
            return jsonify(answer=final)

        save_message("upload", filename, result)
        return jsonify(answer=result)
    except Exception:
        traceback.print_exc()
        return jsonify(answer="Upload failed. Try a clearer JPG/PNG photo.")

@app.route("/speak", methods=["POST"])
def speak():
    try:
        data = request.get_json(silent=True) or {}
        if B["analysing"] and hasattr(B["analysing"], "speak_text"):
            audio = B["analysing"].speak_text(str(data.get("text", ""))[:2000])
            if audio: return Response(audio, mimetype="audio/mpeg")
    except Exception as e:
        print("SPEAK ERROR:", e)
    return jsonify(ok=False)

@app.route("/feedback", methods=["POST"])
def feedback():
    try:
        data = request.get_json(silent=True) or {}
        if B["brain"] and hasattr(B["brain"], "brain_feedback"):
            B["brain"].brain_feedback(str(data.get("prompt", "")), bool(data.get("good")))
    except Exception as e:
        print("FEEDBACK ERROR:", e)
    return jsonify(ok=True)

@app.errorhandler(413)
def too_big(e): return jsonify(answer="File too big, max 20MB."), 413

@app.errorhandler(404)
def not_found(e): return jsonify(answer="Page not found."), 404

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
