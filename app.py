# TalentC Premium Vision - app.py
# TalentC AI by Tinashe Chabwinja. Sources private, never shown.
# Picture: only extracted info. Test paper: answers from paper only.
import importlib.util
import os
import re
import io
import json
import traceback
from flask import Flask, request, jsonify, render_template, Response

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

def load(name, filename):
    try:
        spec = importlib.util.spec_from_file_location(name, filename)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        print(f"Loaded {filename}")
        return module
    except Exception as e:
        print(f"FAILED {filename}: {e}")
        return None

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

# ---------- private-source filter ----------
def _clean_answer(text):
    t = str(text or "")
    t = t.replace("talentc-enterprise.netlify.app", "TALENTC_WEBSITE")
    t = t.replace("talentc-enterprise.onrender.com", "TALENTC_WEBSITE2")
    t = t.replace("zimlearnai.onrender.com", "TALENTC_AI_SITE")
    t = re.sub(r"^(EXTRACTED_\w+|VOICE_TEXT):\s*", "", t.strip(), flags=re.M)
    t = re.split(r"\n\s*(Source|Sources|References|More detail|Read more)\s*:",
                 t, flags=re.I)[0]
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\b(www\.)?[a-z0-9-]+\.(com|org|net|info|app|co\.zw|ac\.zw)(/\S*)?",
               "", t, flags=re.I)
    bad = ("wikipedia", "wiktionary", "duckduckgo", "bing", "google search",
           "search engine", "open library", "archive.org", "merriam-webster",
           "final answer . this additional step", "large language model:")
    lines = []
    for line in t.splitlines():
        low = line.lower()
        if any(b in low for b in bad):
            continue
        if any(x in line for x in ("function(", "document.", "sj_log", "]]>")):
            continue
        lines.append(line.rstrip())
    t = "\n".join(lines)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip(" -•·\n")
    t = t.replace("TALENTC_WEBSITE", "talentc-enterprise.netlify.app")
    t = t.replace("TALENTC_WEBSITE2", "talentc-enterprise.onrender.com")
    t = t.replace("TALENTC_AI_SITE", "zimlearnai.onrender.com")
    if not t:
        t = "I could not find a clear answer. Try asking in a different way."
    if "TalentC AI" not in t[-40:]:
        t += "\n\n— TalentC AI"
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

# ---------- greeting guard ----------
def _is_smalltalk(q):
    t = re.sub(r"[^a-z ]", "", (q or "").lower()).strip()
    t = re.sub(r"(.)\1+", r"\1", t)
    words = t.split()
    greetings = {"hi", "heu", "hello", "hey", "mhoro", "hie", "yo", "sup",
                 "morning", "afternoon", "evening", "thanks", "thank", "ok",
                 "okay", "sharp", "bye", "good", "fine", "yes", "no", "lol",
                 "ehe", "hongu", "please"}
    return (not words) or (len(words) <= 3 and all(w in greetings for w in words))

def _smalltalk_reply(q):
    t = (q or "").lower()
    if "thank" in t:
        return "You're welcome boss. What subject are we studying next?"
    if "bye" in t:
        return "Sharp, goodbye. Come back when you need help with schoolwork."
    if "morning" in t:
        return "Morning! Mhoro. What are we learning today?"
    return ("Mhoro! I am TalentC AI, created by Tinashe Chabwinja.\n"
            "Ask me a school question, or attach a notebook photo / PDF "
            "and I will read and answer it.")

def user_ip():
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "unknown"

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
            return str(answer or ""), ""
    except Exception as e:
        print("ROUTER ERROR:", e)
    try:
        if B["responding"] and hasattr(B["responding"], "respond"):
            return str(B["responding"].respond(q, context=context) or ""), ""
    except Exception as e:
        print("RESPONDING ERROR:", e)
    return "TalentC AI is waking up. Try again in 1 minute.", ""

# ---------- picture: only extracted info / test answers ----------
def _clean_extracted(text):
    text = re.sub(r"^(EXTRACTED_\w+|VOICE_TEXT):\s*", "", text or "").strip()
    text = re.sub(r"^QUESTION:.*?\n\n", "", text, flags=re.S)
    text = re.sub(r"^PDF:.*?\n\n", "", text, flags=re.S)
    lines, seen = [], set()
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip(" |•·")
        if len(line) < 2:
            continue
        if re.fullmatch(r"[^A-Za-z0-9@+]+", line):
            continue
        if sum(c.isalpha() for c in line) < 2 and "@" not in line:
            continue
        key = line.lower()
        if key in seen:
            continue
        seen.add(key)
        lines.append(line)
    return lines

def _is_test_paper(lines):
    text = "\n".join(lines).lower()
    questions = [l for l in lines if "?" in l and len(l) > 12]
    numbered = [l for l in lines
                if re.match(r"^(\d+[\).]|q\d+|question\s*\d+)", l, re.I)]
    keywords = ("answer all", "marks", "section a", "section b",
                "choose the correct", "calculate", "solve", "explain why",
                "state ", "define ", "multiple choice", "test", "exam",
                "homework", "assignment")
    return len(questions) >= 1 or len(numbered) >= 2 or any(k in text for k in keywords)

def _answer_extracted(extracted):
    lines = _clean_extracted(extracted)
    if not lines:
        return ("I could not read clear text from that picture. "
                "Send a clearer, straight photo with good light."), "show", ""
    paper = "\n".join(lines)
    if "@" in paper and re.search(r"\+\d{3}[\d ]{7,}", paper):
        return "From your picture:\n\n" + paper, "show", paper
    if _is_test_paper(lines):
        return None, "test", paper
    return "From your picture:\n\n" + paper, "show", paper

def _test_answer(paper):
    prompt = (
        "This is a test paper / homework extracted from a picture. "
        "Answer ONLY the questions written on this paper. "
        "Do not add other topics. Do not mention sources or links. "
        "Format:\n"
        "Q1. [short question]\nAnswer: ...\n"
        "Explanation: simple step-by-step\n\n"
        "If a question is unclear, write: "
        "Unclear in picture, send clearer photo.\n\n"
        "PAPER:\n" + paper[:3500]
    )
    answer, _ = route(prompt, context=paper[:3500])
    return "Answers from your paper:\n\n" + answer

def _shrink_image(data, filename):
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(data))
        img = img.convert("RGB")
        img.thumbnail((1600, 1600))
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=85, optimize=True)
        print(f"Image shrunk: {len(data)//1024}KB -> {out.tell()//1024}KB")
        return out.getvalue(), "upload.jpg", "image/jpeg"
    except Exception as e:
        print("SHRINK FAILED, using original:", e)
        return data, filename, ""

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/health")
def health():
    return jsonify(ok=True, version="Premium Vision v8",
                   owner="Tinashe Chabwinja",
                   brains={name: bool(module) for name, module in B.items()})

@app.route("/chat", methods=["POST"])
def chat():
    try:
        if not allowed():
            return jsonify(answer="Daily limit reached. Try tomorrow.")
        data = request.get_json(silent=True) or {}
        q = str(data.get("message", "")).strip()[:3000]
        if not q:
            return jsonify(answer="Type a question.")
        if _is_smalltalk(q):
            return jsonify(answer=_smalltalk_reply(q))
        answer, _ = route(q)
        return jsonify(answer=answer)
    except Exception as e:
        traceback.print_exc()
        print("CHAT ERROR:", e)
        return jsonify(answer="Something failed. Try again in 1 minute.")

@app.route("/upload", methods=["POST"])
def upload():
    try:
        if not allowed():
            return jsonify(answer="Daily limit reached. Try tomorrow.")
        f = request.files.get("file")
        if not f or not f.filename:
            return jsonify(answer="No file received. Tap attach and choose photo/PDF.")
        if not B["analysing"] or not hasattr(B["analysing"], "analyse_file"):
            return jsonify(answer="Analysing is waking up. Try again in 1 minute.")

        data = f.read()
        filename = f.filename
        mimetype = f.mimetype or ""
        print(f"UPLOAD: {filename} {mimetype} {len(data)//1024}KB")
        if not data:
            return jsonify(answer="File is empty. Choose the picture again.")

        is_image = (
            mimetype.startswith("image/")
            or filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp"))
        )
        if is_image:
            data, filename, mimetype = _shrink_image(data, filename)
            if not mimetype:
                mimetype = "image/jpeg"

        try:
            result = B["analysing"].analyse_file(data, filename, mimetype)
        except Exception:
            traceback.print_exc()
            result = B["analysing"].analyse_file(data, "upload.jpg", "image/jpeg")

        result = str(result or "").strip()
        print("ANALYSE RESULT:", result[:300])
        if not result:
            return jsonify(answer="I could not read that picture. Send a clearer photo.")

        if result.startswith("VOICE_TEXT:"):
            text = result[11:].strip()
            if not text:
                return jsonify(answer="Voice not heard. Tap mic and speak again.")
            if _is_smalltalk(text):
                return jsonify(answer=_smalltalk_reply(text))
            answer, _ = route(text)
            return jsonify(answer="You said: " + text + "\n\n" + answer)

        if result.startswith("EXTRACTED_"):
            reply, mode, paper = _answer_extracted(result)
            if mode == "test":
                return jsonify(answer=_test_answer(paper))
            return jsonify(answer=reply)

        if is_image:
            reply, mode, paper = _answer_extracted("EXTRACTED_IMAGE: " + result)
            if mode == "test":
                return jsonify(answer=_test_answer(paper))
            return jsonify(answer=reply)

        return jsonify(answer=result)
    except Exception as e:
        traceback.print_exc()
        print("UPLOAD ERROR:", e)
        return jsonify(answer="Upload failed. Try a clearer JPG/PNG photo.")

@app.route("/speak", methods=["POST"])
def speak():
    try:
        data = request.get_json(silent=True) or {}
        if B["analysing"] and hasattr(B["analysing"], "speak_text"):
            audio = B["analysing"].speak_text(str(data.get("text", "")))
            if audio:
                return Response(audio, mimetype="audio/mpeg")
    except Exception as e:
        print("SPEAK ERROR:", e)
    return jsonify(ok=False)

@app.route("/feedback", methods=["POST"])
def feedback():
    try:
        data = request.get_json(silent=True) or {}
        if B["brain"] and hasattr(B["brain"], "brain_feedback"):
            B["brain"].brain_feedback(str(data.get("prompt", "")),
                                       bool(data.get("good")))
    except Exception as e:
        print("FEEDBACK ERROR:", e)
    return jsonify(ok=True)

@app.errorhandler(413)
def too_big(e):
    return jsonify(answer="File too big, max 20MB. Send smaller photo/PDF."), 413

@app.errorhandler(404)
def not_found(e):
    return jsonify(answer="Page not found."), 404

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
