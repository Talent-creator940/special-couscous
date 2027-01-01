# TalentC app.py v14 FINAL LAUNCH
import importlib.util, os, re, json, time, secrets, traceback
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, render_template, Response, session, g
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config["MAX_CONTENT_LENGTH"] = 21 * 1024 * 1024
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
if not os.getenv("SECRET_KEY"):
    print("WARNING: Set SECRET_KEY in Render, else logins reset on restart")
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
        return {"id": self.id, "name": self.name, "email": self.email, "phone": self.phone,
                "school_name": self.school_name, "school_code": self.school_code,
                "plan": self.plan, "role": self.role}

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
                question=str(question)[:3000], answer=str(answer)[:6000]))
            db.session.commit()
    except Exception:
        db.session.rollback()

def save_progress(level, subject, topic, mode):
    try:
        u = current_user()
        if u:
            db.session.add(Progress(user_id=u.id, level=str(level)[:30],
                subject=str(subject)[:80], topic=str(topic)[:80], mode=str(mode)[:30]))
            db.session.commit()
    except Exception:
        db.session.rollback()

def load(name, filename):
    try:
        if not os.path.exists(filename):
            print("MISSING", filename); return None
        spec = importlib.util.spec_from_file_location(name, filename)
        if spec is None or spec.loader is None:
            print("FAILED", filename); return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        print("Loaded", filename); return module
    except Exception as e:
        print("FAILED", filename, e); traceback.print_exc(); return None

B = {
    "responding": load("responding", "1_responding_brain.py"),
    "analysing": load("analysing", "2_analysing_brain.py"),
    "brain": load("brain", "3_online_brain.py"),
    "verifier": load("verifier", "4_verification_bot.py"),
    "backup": load("backup", "5_gsk_backup.py"),
    "music": load("music", "6_music_africa_brain.py"),
    "dataset": load("dataset", "7_dataset_model_brain.py"),
    "predict": load("predict", "8_predictive_robot_brain.py"),
    "router": load("router", "9_router_brain.py"),
    "cache": load("cache", "10_cache_many_users_brain.py"),
    "scraper": load("scraper", "11_scraper_teacher_brain.py"),
    "safety": load("safety", "12_safety_ministry_brain.py"),
}

def _clean_answer(text):
    t = str(text or "").strip()
    t = re.sub(r"^(EXTRACTED_\w+|VOICE_TEXT|IMAGE_ANALYSIS):\s*", "", t, flags=re.M)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    if not t:
        t = "I could not find a clear answer. Try again."
    if "TalentC AI" not in t[-40:]:
        t += "\n\n— TalentC AI"
    return t

@app.before_request
def _before():
    g.start = time.time()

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
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if request.is_secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    origin = request.headers.get("Origin", "")
    allowed_origins = {x.strip() for x in os.getenv(
        "ALLOWED_ORIGINS", "https://talentc-enterprise.netlify.app").split(",") if x.strip()}
    if origin in allowed_origins:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "GET,POST,OPTIONS"
        response.headers["Vary"] = "Origin"
    return response

@app.route("/chat", methods=["OPTIONS"])
@app.route("/upload", methods=["OPTIONS"])
@app.route("/login", methods=["OPTIONS"])
@app.route("/register", methods=["OPTIONS"])
def options_ok():
    return ("", 204)

def _is_smalltalk(q):
    t = re.sub(r"(.)\1+", r"\1", re.sub(r"[^a-z ]", "", (q or "").lower()).strip())
    words = t.split()
    greet = {"hi", "hello", "hey", "mhoro", "hie", "morning", "afternoon", "evening",
             "thanks", "thank", "ok", "okay", "sharp", "bye", "good", "fine", "yes", "no", "lol"}
    return bool(words) and len(words) <= 3 and all(w in greet for w in words)

def _smalltalk_reply(q):
    t = (q or "").lower()
    if "thank" in t:
        return "You're welcome boss. What subject next?"
    if "bye" in t:
        return "Sharp, goodbye. Come back for schoolwork help."
    u = current_user()
    return (f"Mhoro{' ' + u.name if u else ''}! I am TalentC AI.\n"
            "Ask a school question, or attach photo / notes / PDF / Word / audio. "
            "Python will read it, research it, and answer.")

def user_ip():
    return request.remote_addr or "unknown"

def allowed():
    try:
        if B["cache"] and hasattr(B["cache"], "allowed"):
            return bool(B["cache"].allowed(user_ip()))
    except Exception:
        pass
    return True

_hits = defaultdict(deque)
def rate_ok(limit=60, window=3600):
    now, ip = time.time(), user_ip()
    q = _hits[ip]
    while q and q[0] < now - window:
        q.popleft()
    if len(q) >= limit:
        return False
    q.append(now)
    return True

def route(q, context=""):
    if context:
        try:
            if B["responding"] and hasattr(B["responding"], "respond"):
                a = B["responding"].respond(q, context=context)
                if str(a or "").strip():
                    return str(a)
        except Exception as e:
            print("RESPONDING UPLOAD ERROR:", e); traceback.print_exc()
    try:
        if B["router"] and hasattr(B["router"], "route"):
            r = B["router"].route(q, B, context=context)
            a = r[0] if isinstance(r, (tuple, list)) else r
            if str(a or "").strip():
                return str(a)
    except Exception as e:
        print("ROUTER ERROR:", e)
    try:
        if B["responding"] and hasattr(B["responding"], "respond"):
            a = B["responding"].respond(q, context=context)
            if str(a or "").strip():
                return str(a)
    except Exception as e:
        print("RESPONDING ERROR:", e)
    return "TalentC AI is waking up. Try again in 1 minute."

def safety_block(text):
    s = B.get("safety")
    try:
        raw = str(text or "")
        if "Learner text starts:" in raw:
            raw = raw.split("Learner text starts:", 1)[1].split("Learner text ends.")[0]
        if s and hasattr(s, "safety_check"):
            return s.safety_check(raw)
        if s and hasattr(s, "check"):
            return s.check(raw) or None
    except Exception as e:
        print("SAFETY ERROR:", e)
    return None

@app.route("/register", methods=["POST"])
def register():
    try:
        d = request.get_json(silent=True) or request.form.to_dict()
        name = str(d.get("name", "")).strip()
        email = str(d.get("email", "")).strip().lower()
        pw = str(d.get("password", ""))
        if not name or "@" not in email or "." not in email.split("@")[-1] or len(pw) < 6:
            return jsonify(ok=False, answer="Enter name, valid email, password 6+ characters."), 400
        if User.query.filter_by(email=email).first():
            return jsonify(ok=False, answer="Email already registered. Login."), 409
        u = User(name=name, email=email, phone=str(d.get("phone", "")).strip(),
                 school_name=str(d.get("school_name", "")).strip(),
                 school_code=str(d.get("school_code", "")).strip().upper(),
                 role="learner", plan="free",
                 password_hash=generate_password_hash(pw), last_login=datetime.utcnow())
        db.session.add(u); db.session.commit()
        session["user_id"] = u.id; session.permanent = True
        return jsonify(ok=True, user=u.public(), answer=f"Welcome {u.name}")
    except Exception:
        db.session.rollback(); traceback.print_exc()
        return jsonify(ok=False, answer="Register failed. Try again."), 500

@app.route("/login", methods=["POST"])
def login():
    try:
        d = request.get_json(silent=True) or request.form.to_dict()
        u = User.query.filter_by(email=str(d.get("email", "")).strip().lower()).first()
        if not u or not check_password_hash(u.password_hash, str(d.get("password", ""))):
            return jsonify(ok=False, answer="Wrong email or password."), 401
        u.last_login = datetime.utcnow(); db.session.commit()
        session["user_id"] = u.id; session.permanent = True
        return jsonify(ok=True, user=u.public(), answer=f"Mhoro {u.name}")
    except Exception:
        db.session.rollback(); traceback.print_exc()
        return jsonify(ok=False, answer="Login failed. Try again."), 500

@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify(ok=True, answer="Logged out.")

@app.route("/me")
def me():
    u = current_user()
    return jsonify(ok=bool(u), user=u.public() if u else None)

@app.route("/history")
def history():
    u = current_user()
    if not u:
        return jsonify(ok=False, answer="Login first."), 401
    rows = Message.query.filter_by(user_id=u.id).order_by(Message.created_at.desc()).limit(50).all()
    return jsonify(ok=True, history=[
        {"kind": r.kind, "question": r.question, "answer": r.answer,
         "time": r.created_at.isoformat() if r.created_at else ""} for r in reversed(rows)])

@app.route("/clear-history", methods=["POST"])
def clear_history():
    u = current_user()
    if not u:
        return jsonify(ok=False, answer="Login first."), 401
    Message.query.filter_by(user_id=u.id).delete(); db.session.commit()
    return jsonify(ok=True, answer="History cleared.")

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/healthz")
def healthz():
    return jsonify(ok=True)

@app.route("/version")
def version():
    return jsonify(ok=True, version="app v14 FINAL LAUNCH",
                   brains={n: bool(m) for n, m in B.items()})

@app.route("/brains")
def brains():
    info = {}
    for name, module in B.items():
        info[name] = {"loaded": bool(module)}
        try:
            if module and hasattr(module, "health_check"):
                info[name]["health"] = module.health_check()
        except Exception as e:
            info[name]["health_error"] = str(e)[:120]
    return jsonify(ok=True, brains=info)

@app.route("/health")
def health():
    try:
        users = User.query.count()
    except Exception:
        users = None
    analysing_health = {}
    try:
        if B["analysing"] and hasattr(B["analysing"], "health_check"):
            analysing_health = B["analysing"].health_check()
    except Exception as e:
        analysing_health = {"error": str(e)[:150]}
    return jsonify(ok=True, version="app v14 FINAL LAUNCH",
                   owner="Tinashe Chabwinja", users=users,
                   database="postgres" if "postgresql" in db_url else "sqlite",
                   brains={n: bool(m) for n, m in B.items()},
                   analysing=analysing_health)

@app.route("/ministry")
def ministry():
    s, info = B.get("safety"), {}
    try:
        if s and hasattr(s, "ministry_info"):
            info = s.ministry_info()
    except Exception:
        traceback.print_exc()
    return jsonify(ok=True, ministry=info, creator="Tinashe Chabwinja, Zimbabwe")

@app.route("/progress")
def progress():
    u = current_user()
    if not u:
        return jsonify(ok=False, answer="Login first."), 401
    rows = Progress.query.filter_by(user_id=u.id).order_by(Progress.created_at.desc()).limit(100).all()
    return jsonify(ok=True, total=len(rows),
                   subjects=dict(Counter(r.subject for r in rows)),
                   modes=dict(Counter(r.mode for r in rows)),
                   recent=[{"level": r.level, "subject": r.subject, "topic": r.topic, "mode": r.mode}
                           for r in rows[:20]])

@app.route("/teacher-summary")
def teacher_summary():
    u = current_user()
    if not u or u.role not in ("teacher", "admin"):
        return jsonify(ok=False, answer="Teacher login only."), 403
    if u.school_code:
        rows = (Progress.query.join(User, Progress.user_id == User.id)
                .filter(User.school_code == u.school_code)
                .order_by(Progress.created_at.desc()).limit(500).all())
    else:
        rows = Progress.query.filter_by(user_id=u.id).limit(500).all()
    return jsonify(ok=True, school_code=u.school_code, total=len(rows),
                   subjects=dict(Counter(r.subject for r in rows)),
                   weak_topics=dict(Counter(r.topic for r in rows).most_common(10)))

@app.route("/chat", methods=["POST"])
def chat():
    try:
        if not allowed() or not rate_ok(60):
            return jsonify(answer="Daily limit reached. Try tomorrow.")
        d = request.get_json(silent=True) or request.form.to_dict()
        q = str(d.get("message") or d.get("question") or "").strip()[:3000]
        level = str(d.get("level", "Form 1-4"))[:30]
        subject = str(d.get("subject", "General"))[:80]
        topic = str(d.get("topic", "General"))[:80]
        mode = str(d.get("mode", "teacher"))[:30]
        if not q:
            return jsonify(answer="Type a question.")
        blocked = safety_block(q)
        if blocked:
            return jsonify(answer=blocked)
        if _is_smalltalk(q):
            return jsonify(answer=_smalltalk_reply(q))
        answer = route(q, context="")
        save_message("chat", q, answer)
        save_progress(level, subject, topic, mode)
        return jsonify(answer=answer)
    except Exception:
        traceback.print_exc()
        return jsonify(answer="Something failed. Try again in 1 minute.")

ALLOWED_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".pdf", ".docx", ".xlsx",
               ".xlsm", ".pptx", ".zip", ".txt", ".md", ".csv", ".html", ".htm",
               ".mp3", ".wav", ".m4a", ".ogg", ".webm", ".opus", ".flac")

def _magic_ok(data, name):
    head = data[:16]
    if name.endswith((".jpg", ".jpeg")):
        return head.startswith(b"\xff\xd8\xff")
    if name.endswith(".png"):
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if name.endswith(".webp"):
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if name.endswith(".pdf"):
        return head.startswith(b"%PDF")
    if name.endswith((".docx", ".xlsx", ".xlsm", ".pptx", ".zip")):
        return head.startswith(b"PK\x03\x04")
    if name.endswith((".ogg", ".opus")):
        return head.startswith(b"OggS")
    if name.endswith(".wav"):
        return head[:4] == b"RIFF" and head[8:12] == b"WAVE"
    if name.endswith(".mp3"):
        return head.startswith(b"ID3") or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")
    return True

@app.route("/upload", methods=["POST"])
def upload():
    try:
        if not allowed() or not rate_ok(30):
            return jsonify(answer="Daily limit reached. Try tomorrow.")
        f = request.files.get("file")
        if not f or not f.filename:
            return jsonify(answer="No file received. Choose photo, PDF, Word or audio.")
        if not B["analysing"] or not hasattr(B["analysing"], "analyse_file"):
            return jsonify(answer="Python reader is waking up. Try again in 1 minute.")

        level = request.form.get("level", "Form 1-4")
        subject = request.form.get("subject", "General")
        mode = request.form.get("mode", "teacher")
        user_question = (request.form.get("message") or request.form.get("question")
                         or request.form.get("caption") or "").strip()[:1000]

        data = f.read()
        filename = secure_filename(f.filename) or "upload.bin"
        mimetype = f.mimetype or ""
        if not data:
            return jsonify(answer="File is empty. Choose it again.")
        if len(data) > 20 * 1024 * 1024:
            return jsonify(answer="File too big, max 20MB.")
        name = filename.lower()
        if not (name.endswith(ALLOWED_EXT) or mimetype.startswith(("image/", "audio/", "text/"))
                or mimetype == "application/pdf"):
            return jsonify(answer="Send photo, PDF, Word, Excel, PowerPoint, Zip, text or audio.")
        if not _magic_ok(data, name):
            return jsonify(answer="File content does not match its type. Send original file, not renamed file.")

        is_image = mimetype.startswith("image/") or name.endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp"))
        is_audio = mimetype.startswith("audio/") or name.endswith((".mp3", ".wav", ".m4a", ".ogg", ".webm", ".opus", ".flac"))
        kind = "picture" if is_image else "audio" if is_audio else "document"

        try:
            result = B["analysing"].analyse_file(data, filename, mimetype, user_question)
        except TypeError:
            result = B["analysing"].analyse_file(data, filename, mimetype)

        result = str(result or "").strip()
        print("EXTRACTED:", result[:500])
        if "429" in result or "Too Many Requests" in result:
            return jsonify(answer="Reading is busy. Wait 2 minutes and send again.")
        if result.startswith("OCR_NOT_INSTALLED"):
            return jsonify(answer="OCR not installed on server. Check /health and Dockerfile tesseract-ocr.")
        if result.startswith("OCR_FAILED"):
            return jsonify(answer="Python could not read that file. Send clear, straight photo/file.")
        if not result or result.strip().endswith(":"):
            return jsonify(answer="Python could not read that file. Send clearer file, or type the question.")

        blocked = safety_block(user_question + "\n" + result[:2000])
        if blocked:
            return jsonify(answer=blocked)

        if result.startswith("VOICE_TEXT:"):
            text = result[len("VOICE_TEXT:"):].strip()
            if not text:
                return jsonify(answer="Python did not hear voice. Speak close to mic and try again.")
            if _is_smalltalk(text) and not user_question:
                return jsonify(answer=_smalltalk_reply(text))
            ans = route(user_question or text, context=result)
            final = "You said: " + text + "\n\n" + ans
            save_message("audio", text, final)
            save_progress(level, subject, "Audio", mode)
            return jsonify(answer=final)

        ans = route(user_question or "Explain this", context=result[:12000])
        save_message(kind, (user_question or result)[:1000], ans)
        save_progress(level, subject, kind.title(), mode)
        return jsonify(answer=ans)
    except Exception:
        traceback.print_exc()
        return jsonify(answer="Upload failed. Try clear photo, PDF, Word or audio.")

@app.route("/speak", methods=["POST"])
def speak():
    try:
        d = request.get_json(silent=True) or request.form.to_dict()
        if B["analysing"] and hasattr(B["analysing"], "speak_text"):
            audio = B["analysing"].speak_text(str(d.get("text", ""))[:2000])
            if audio:
                return Response(audio, mimetype="audio/mpeg")
    except Exception as e:
        print("SPEAK ERROR:", e)
    return jsonify(ok=False)

@app.route("/feedback", methods=["POST"])
def feedback():
    try:
        d = request.get_json(silent=True) or request.form.to_dict()
        if B["brain"] and hasattr(B["brain"], "brain_feedback"):
            B["brain"].brain_feedback(str(d.get("prompt", "")), bool(d.get("good")))
    except Exception as e:
        print("FEEDBACK ERROR:", e)
    return jsonify(ok=True)

@app.errorhandler(413)
def too_big(e):
    return jsonify(answer="File too big, max 20MB."), 413

@app.errorhandler(404)
def not_found(e):
    return jsonify(ok=False, answer="Page not found."), 404

@app.errorhandler(405)
def method_not_allowed(e):
    return jsonify(ok=False, answer="Method not allowed."), 405

@app.errorhandler(500)
def server_error(e):
    db.session.rollback()
    return jsonify(answer="Server error. Try again in 1 minute."), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
