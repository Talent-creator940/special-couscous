# TalentC Premium Vision
import importlib.util, os
from flask import Flask, request, jsonify, render_template, Response

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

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

def user_ip():
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "unknown"

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/health")
def health():
    return jsonify(ok=True, version="Premium Vision", owner="Tinashe Chabwinja")

@app.route("/chat", methods=["POST"])
def chat():
    try:
        if not B["cache"].allowed(user_ip()):
            return jsonify(answer="Daily limit reached. Try tomorrow.", brain="10-cache")
        data = request.get_json(silent=True) or {}
        q = str(data.get("message", "")).strip()
        if not q:
            return jsonify(answer="Type a question.", brain="9-router")
        answer, brain = B["router"].route(q, B)
        return jsonify(answer=answer, brain=brain)
    except Exception:
        return jsonify(answer="Something failed. Try again in 1 minute.", brain="error")

@app.route("/upload", methods=["POST"])
def upload():
    try:
        if not B["cache"].allowed(user_ip()):
            return jsonify(answer="Daily limit reached. Try tomorrow.", brain="10-cache")
        f = request.files.get("file")
        if not f or not f.filename:
            return jsonify(answer="No file received.", brain="2-vision")
        result = B["analysing"].analyse_file(f.read(), f.filename, f.mimetype or "")
        if result.startswith("VOICE_TEXT:"):
            text = result[11:].strip()
            if not text:
                return jsonify(answer="Voice not heard. Try again.", brain="2-voice")
            answer, brain = B["router"].route(text, B)
            return jsonify(answer="You said: " + text + "\n\n" + answer, brain=brain)
        return jsonify(answer=result, brain="2-vision")
    except Exception:
        return jsonify(answer="Upload failed. Try a smaller file.", brain="error")

@app.route("/speak", methods=["POST"])
def speak():
    data = request.get_json(silent=True) or {}
    audio = B["analysing"].speak_text(str(data.get("text", "")))
    if audio:
        return Response(audio, mimetype="audio/mpeg")
    return jsonify(ok=False)

@app.route("/feedback", methods=["POST"])
def feedback():
    data = request.get_json(silent=True) or {}
    B["brain"].brain_feedback(str(data.get("prompt", "")), bool(data.get("good")))
    return jsonify(ok=True)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))