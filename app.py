# TalentC Premium Vision - app.py
# Chat: 9_router -> 1_responding (free search + Wikipedia + books)
# Upload: 2_analysing (OCR/PDF) -> 9_router -> 1_responding
import importlib.util
import os
from flask import Flask, request, jsonify, render_template, Response

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024  # 20MB upload max

def load(name, filename):
    """Load a brain file safely. Broken/missing optional brain must not crash app."""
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

def user_ip():
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "unknown"

def allowed():
    """Daily limit if cache brain works, otherwise allow. Never block on broken brain."""
    try:
        if B["cache"] and hasattr(B["cache"], "allowed"):
            return bool(B["cache"].allowed(user_ip()))
    except Exception:
        pass
    return True

def route(q, context=""):
    """Router first, direct responding fallback if router file broken."""
    if B["router"] and hasattr(B["router"], "route"):
        answer, brain = B["router"].route(q, B, context=context)
        return answer, ""  # no brain label in UI
    if B["responding"] and hasattr(B["responding"], "respond"):
        return B["responding"].respond(q, context=context), ""
    return "Responding brain failed to load. Check Render Logs.", ""

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/health")
def health():
    return jsonify(
        ok=True,
        version="Premium Vision v5",
        owner="Tinashe Chabwinja",
        brains={name: bool(module) for name, module in B.items()},
    )

@app.route("/chat", methods=["POST"])
def chat():
    try:
        if not allowed():
            return jsonify(answer="Daily limit reached. Try tomorrow.", brain="")
        data = request.get_json(silent=True) or {}
        q = str(data.get("message", "")).strip()
        if not q:
            return jsonify(answer="Type a question.", brain="")
        if len(q) > 3000:
            q = q[:3000]
        answer, brain = route(q)
        return jsonify(answer=answer, brain=brain)
    except Exception as e:
        print("CHAT ERROR:", e)
        return jsonify(answer="Something failed. Try again in 1 minute.", brain="")

@app.route("/upload", methods=["POST"])
def upload():
    try:
        if not allowed():
            return jsonify(answer="Daily limit reached. Try tomorrow.", brain="")
        f = request.files.get("file")
        if not f or not f.filename:
            return jsonify(answer="No file received. Tap ＋ and choose photo/PDF.", brain="")
        if not B["analysing"] or not hasattr(B["analysing"], "analyse_file"):
            return jsonify(answer="Analysing brain failed to load. Check Render Logs.", brain="")

        result = B["analysing"].analyse_file(f.read(), f.filename, f.mimetype or "")

        # voice transcript -> answer it as a normal question
        if result.startswith("VOICE_TEXT:"):
            text = result[11:].strip()
            if not text:
                return jsonify(answer="Voice not heard. Tap 🎤 and speak again.", brain="")
            answer, brain = route(text)
            return jsonify(answer="You said: " + text + "\n\n" + answer, brain=brain)

        # photo/PDF/notes -> extracted text goes to responding brain
        answer, brain = route(
            "Answer/explain this extracted content. "
            "If there is a question, solve it step by step.",
            context=result,
        )
        return jsonify(answer=answer, brain=brain)
    except Exception as e:
        print("UPLOAD ERROR:", e)
        return jsonify(answer="Upload failed. Try a smaller, clearer file.", brain="")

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
            B["brain"].brain_feedback(str(data.get("prompt", "")), bool(data.get("good")))
    except Exception as e:
        print("FEEDBACK ERROR:", e)
    return jsonify(ok=True)

@app.errorhandler(413)
def too_big(e):
    return jsonify(answer="File too big, max 20MB. Send smaller photo/PDF.", brain=""), 413

@app.errorhandler(404)
def not_found(e):
    return jsonify(answer="Page not found.", brain=""), 404

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
