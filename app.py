# TalentC Premium Vision - FINAL LAUNCH app.py v12
# Python reads photo/PDF/audio -> responding brain answers.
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
app.config["SESSION_COOKIE_SECURE"] = os.getenv("RENDER") == "true"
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
        return {"id":self.id,"name":self.name,"email":self.email,"phone":self.phone,
                "school_name":self.school_name,"school_code":self.school_code,
                "plan":self.plan,"role":self.role}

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
        print("Database ready")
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
        print("FAILED", filename, e); return None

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
    keep = {"talentc-enterprise.netlify.app":"TALENTC_WEBSITE",
            "talentc-enterprise.onrender.com":"TALENTC_WEBSITE2",
            "zimlearnai.onrender.com":"TALENTC_AI_SITE"}
    for k, v in keep.items(): t = t.replace(k, v)
    t = re.sub(r"^(EXTRACTED_\w+|VOICE_TEXT):\s*", "", t.strip(), flags=re.M)
    t = re.split(r"\n\s*(Source|Sources|References|More detail|Read more)\s*:", t, flags=re.I)[0]
    t = re.sub(r"https?://\S+", "", t)
    bad = ("wikipedia","duckduckgo","bing","google search","search engine","archive.org")
    t = "\n".join(x.rstrip() for x in t.splitlines() if not any(b in x.lower() for b in bad))
    t = re.sub(r"\n{3,}", "\n\n", t).strip(" -•·\n")
    for k, v in keep.items(): t = t.replace(v, k)
    if not t: t = "I could not find a clear answer. Try again."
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
    t = re.sub(r"(.)\1+", r"\1", re.sub(r"[^a-z ]", "", (q or "").lower()).strip())
    words = t.split()
    greet = {"hi","hello","hey","mhoro","hie","morning","afternoon","evening",
             "thanks","thank","ok","okay","sharp","bye","good","fine","yes","no","lol"}
    return (not words) or (len(words) <= 3 and all(w in greet for w in words))

def _smalltalk_reply(q):
    t = (q or "").lower()
    if "thank" in t: return "You're welcome boss. What subject next?"
    if "bye" in t: return "Sharp, goodbye. Come back for schoolwork help."
    u = current_user()
    return (f"Mhoro{' ' + u.name if u else ''}! I am TalentC AI.\n"
            "Ask a school question, or attach photo / PDF / audio. "
            "Python will read it and I will answer.")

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
            r = B["router"].route(q, B, context=context)
            a = r[0] if isinstance(r, (tuple, list)) else r
            if str(a or "").strip(): return str(a)
    except Exception as e:
        print("ROUTER ERROR:", e)
    try:
        if B["responding"] and hasattr(B["responding"], "respond"):
            a = B["responding"].respond(q, context=context)
            if str(a or "").strip(): return str(a)
    except Exception as e:
        print("RESPONDING ERROR:", e)
    return "TalentC AI is waking up. Try again in 1 minute."

def safety_block(text):
    s = B.get("safety")
    try:
        raw = str(text or "")
        if "Learner text starts:" in raw:
            raw = raw.split("Learner text starts:", 1)[1].split("Learner text ends.")[0]
        if s and hasattr(s, "safety_check"): return s.safety_check(raw)
        if s and hasattr(s, "check"): return s.check(raw) or None
    except Exception as e:
        print("SAFETY ERROR:", e)
    return None

def ministry_prompt(q, level="Form 1-4", subject="General", topic="General",
                    language="english", mode="teacher", kind="chat"):
    s = B.get("safety")
    try:
        if s and hasattr(s, "build_prompt"):
            return s.build_prompt(q, level, subject, topic, language, mode, kind)
    except Exception as e:
        print("MINISTRY ERROR:", e)
    return str(q)

def ask_brain(instruction, extracted, kind="upload", level="Form 1-4",
              subject="General", language="english", mode="teacher"):
    blocked = safety_block(extracted)
    if blocked: return blocked
    prompt = ministry_prompt(
        instruction + "\n\nEXTRACTED INFORMATION:\n" + str(extracted)[:3500],
        level, subject, kind, language, mode, kind)
    return route(prompt, context=str(extracted)[:3500])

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
    q = [x for x in lines if "?" in x and len(x) > 12]
    n = [x for x in lines if re.match(r"^(\d+[\).]|q\d+|question\s*\d+)", x, re.I)]
    keys = ("answer all","marks","section a","section b","calculate","solve",
            "explain why","define ","multiple choice","test","exam","homework")
    return len(q) >= 1 or len(n) >= 2 or any(k in text for k in keys)

def _shrink_image(data, filename):
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.thumbnail((1200, 1200))
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=75, optimize=True)
        return out.getvalue(), "upload.jpg", "image/jpeg"
    except Exception as e:
        print("SHRINK FAILED:", e); return data, filename, ""

@app.route("/register", methods=["POST"])
def register():
    try:
        d = request.get_json(silent=True) or {}
        name = str(d.get("name", "")).strip()
        email = str(d.get("email", "")).strip().lower()
        pw = str(d.get("password", ""))
        if not name or "@" not in email or len(pw) < 6:
            return jsonify(ok=False, answer="Enter name, valid email, password 6+ characters."), 400
        if User.query.filter_by(email=email).first():
            return jsonify(ok=False, answer="Email already registered. Login."), 409
        u = User(name=name, email=email, phone=str(d.get("phone", "")).strip(),
                 school_name=str(d.get("school_name", "")).strip(),
                 school_code=str(d.get("school_code", "")).strip().upper(),
                 role="learner", plan="free",
                 password_hash=generate_password_hash(pw),
                 last_login=datetime.utcnow())
        db.session.add(u); db.session.commit(); session["user_id"] = u.id
        return jsonify(ok=True, user=u.public(), answer=f"Welcome {u.name}")
    except Exception:
        db.session.rollback(); traceback.print_exc()
        return jsonify(ok=False, answer="Register failed. Try again."), 500

@app.route("/login", methods=["POST"])
def login():
    try:
        d = request.get_json(silent=True) or {}
        u = User.query.filter_by(email=str(d.get("email", "")).strip().lower()).first()
        if not u or not check_password_hash(u.password_hash, str(d.get("password", ""))):
            return jsonify(ok=False, answer="Wrong email or password."), 401
        u.last_login = datetime.utcnow(); db.session.commit(); session["user_id"] = u.id
        return jsonify(ok=True, user=u.public(), answer=f"Mhoro {u.name}")
    except Exception:
        db.session.rollback(); traceback.print_exc()
        return jsonify(ok=False, answer="Login failed. Try again."), 500

@app.route("/logout", methods=["POST"])
def logout():
    session.pop("user_id", None)
    return jsonify(ok=True, answer="Logged out.")

@app.route("/me")
def me():
    u = current_user()
    return jsonify(ok=bool(u), user=u.public() if u else None)

@app.route("/history")
def history():
    u = current_user()
    if not u: return jsonify(ok=False, answer="Login first."), 401
    rows = Message.query.filter_by(user_id=u.id).order_by(Message.created_at.desc()).limit(50).all()
    return jsonify(ok=True, history=[
        {"kind":r.kind,"question":r.question,"answer":r.answer,
         "time":r.created_at.isoformat() if r.created_at else ""} for r in reversed(rows)])

@app.route("/clear-history", methods=["POST"])
def clear_history():
    u = current_user()
    if not u: return jsonify(ok=False, answer="Login first."), 401
    Message.query.filter_by(user_id=u.id).delete(); db.session.commit()
    return jsonify(ok=True, answer="History cleared.")

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/health")
def health():
    try: users = User.query.count()
    except Exception: users = None
    return jsonify(ok=True, version="Premium Vision v12 FINAL LAUNCH",
                   owner="Tinashe Chabwinja", users=users,
                   database="postgres" if "postgresql" in db_url else "sqlite",
                   brains={n: bool(m) for n, m in B.items()})

@app.route("/ministry")
def ministry():
    s, info = B.get("safety"), {}
    try:
        if s and hasattr(s, "ministry_info"): info = s.ministry_info()
    except Exception:
        traceback.print_exc()
    return jsonify(ok=True, ministry=info, creator="Tinashe Chabwinja, Zimbabwe")

@app.route("/progress")
def progress():
    u = current_user()
    if not u: return jsonify(ok=False, answer="Login first."), 401
    rows = Progress.query.filter_by(user_id=u.id).order_by(Progress.created_at.desc()).limit(100).all()
    return jsonify(ok=True, total=len(rows),
                   subjects=dict(Counter(r.subject for r in rows)),
                   modes=dict(Counter(r.mode for r in rows)),
                   recent=[{"level":r.level,"subject":r.subject,"topic":r.topic,"mode":r.mode}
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
        if not allowed(): return jsonify(answer="Daily limit reached. Try tomorrow.")
        d = request.get_json(silent=True) or {}
        q = str(d.get("message", "")).strip()[:3000]
        level = str(d.get("level", "Form 1-4"))[:30]
        subject = str(d.get("subject", "General"))[:80]
        topic = str(d.get("topic", "General"))[:80]
        language = str(d.get("language", "english"))[:20]
        mode = str(d.get("mode", "teacher"))[:30]
        if not q: return jsonify(answer="Type a question.")
        blocked = safety_block(q)
        if blocked: return jsonify(answer=blocked)
        if _is_smalltalk(q): return jsonify(answer=_smalltalk_reply(q))
        answer = route(ministry_prompt(q, level, subject, topic, language, mode, "chat"), context=q)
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
            return jsonify(answer="No file received. Choose photo, PDF or audio.")
        if not B["analysing"] or not hasattr(B["analysing"], "analyse_file"):
            return jsonify(answer="Python reader is waking up. Try again in 1 minute.")

        level = request.form.get("level", "Form 1-4")
        subject = request.form.get("subject", "General")
        language = request.form.get("language", "english")
        mode = request.form.get("mode", "teacher")

        data, filename, mimetype = f.read(), f.filename, (f.mimetype or "")
        if not data: return jsonify(answer="File is empty. Choose it again.")
        name = filename.lower()
        is_image = mimetype.startswith("image/") or name.endswith((".png",".jpg",".jpeg",".webp",".bmp"))
        is_pdf = mimetype == "application/pdf" or name.endswith(".pdf")
        is_audio = mimetype.startswith("audio/") or name.endswith((".mp3",".wav",".m4a",".ogg",".webm"))
        if not (is_image or is_pdf or is_audio):
            return jsonify(answer="Send photo, PDF or audio only.")

        if is_image:
            data, filename, mimetype = _shrink_image(data, filename)
            mimetype = mimetype or "image/jpeg"

        try:
            result = B["analysing"].analyse_file(data, filename, mimetype)
        except Exception:
            traceback.print_exc()
            if not is_image: raise
            result = B["analysing"].analyse_file(data, "upload.jpg", "image/jpeg")

        result = str(result or "").strip()
        print("EXTRACTED:", result[:300])
        if "429" in result or "Too Many Requests" in result:
            return jsonify(answer="Reading is busy. Wait 2 minutes and send again.")
        if any(x in result for x in ("OCR_NOT_INSTALLED","OCR_FAILED","PDF_FAILED","AUDIO_FAILED")):
            return jsonify(answer="Python could not read that file. Send clear, straight photo/PDF/audio.")
        if not result:
            return jsonify(answer="Python could not read that file. Send clearer file.")

        if result.startswith("VOICE_TEXT:"):
            text = result[11:].strip()
            if not text:
                return jsonify(answer="Python did not hear voice. Speak close to mic and try again.")
            blocked = safety_block(text)
            if blocked: return jsonify(answer=blocked)
            if _is_smalltalk(text): return jsonify(answer=_smalltalk_reply(text))
            ans = ask_brain("Answer learner voice question simply.", text,
                            "audio", level, subject, language, mode)
            final = "You said: " + text + "\n\n" + ans
            save_message("audio", text, final)
            save_progress(level, subject, "Audio", mode)
            return jsonify(answer=final)

        raw = result if result.startswith("EXTRACTED_") else "EXTRACTED_FILE: " + result
        lines = _clean_extracted(raw)
        paper = "\n".join(lines)
        if not paper:
            return jsonify(answer="Python found no clear text. Send clear, straight photo/PDF.")

        if _is_test_paper(lines):
            ans = ask_brain(
                "TEACHER MODE. Answer ONLY questions in extracted paper. "
                "For each: Q number, hint, step-by-step working, marking points, final answer. "
                "If unclear, say unclear in picture.",
                paper, "test", level, subject, language, "teacher")
            final, kind = "Python read your paper. Answers:\n\n" + ans, "test"
        else:
            kind = "picture" if is_image else "pdf"
            ans = ask_brain(
                "Explain extracted information simply. Summarize important points, "
                "answer any question inside it, do not invent missing text.",
                paper, kind, level, subject, language, mode)
            final = "Python read your file:\n\n" + paper + "\n\nExplanation:\n" + ans

        save_message(kind, paper[:1000], final)
        save_progress(level, subject, kind.title(), mode)
        return jsonify(answer=final)
    except Exception:
        traceback.print_exc()
        return jsonify(answer="Upload failed. Try clear JPG/PNG photo, PDF or audio.")

@app.route("/speak", methods=["POST"])
def speak():
    try:
        d = request.get_json(silent=True) or {}
        if B["analysing"] and hasattr(B["analysing"], "speak_text"):
            audio = B["analysing"].speak_text(str(d.get("text", ""))[:2000])
            if audio: return Response(audio, mimetype="audio/mpeg")
    except Exception as e:
        print("SPEAK ERROR:", e)
    return jsonify(ok=False)

@app.route("/feedback", methods=["POST"])
def feedback():
    try:
        d = request.get_json(silent=True) or {}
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
    return jsonify(answer="Page not found."), 404

@app.errorhandler(500)
def server_error(e):
    db.session.rollback()
    return jsonify(answer="Server error. Try again in 1 minute."), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
