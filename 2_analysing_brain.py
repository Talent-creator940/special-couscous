# TalentC Premium Vision
import base64, io, os, re, requests

VERSION = "Premium Vision"
MODELS = [
    "meta-llama/llama-4-scout-17b-16e-instruct",
    "meta-llama/llama-4-maverick-17b-128e-instruct",
]

def keys():
    out = []
    for name in ["GROQ_API_KEY", "GROQ_API_KEY_1", "GROQ_API_KEY_2", "GROQ_API_KEY_3", "GROQ_API_KEY_4", "GROQ_API_KEY_5"]:
        value = os.getenv(name, "").strip()
        if value and value not in out:
            out.append(value)
    return out

def clean(t):
    return re.sub(r"\s+", " ", str(t or "")).strip()

def prepare(data):
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data)).convert("RGB")
        im.thumbnail((1600, 1600))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        return buf.getvalue(), f"Picture {im.width}x{im.height}"
    except Exception:
        return data, "Picture received"

def analyse_image(data, prompt="Explain this picture/homework step by step."):
    data, head = prepare(data)
    header = VERSION + "\n" + head
    if not keys():
        return header + "\nSet GROQ_API_KEY_1 on Render."
    full = prompt + "\nRead every word and number, say what you see, solve step by step, give final answer. Do not guess a person name."
    image_url = "data:image/jpeg;base64," + base64.b64encode(data).decode()
    base = {
        "max_tokens": 1000,
        "temperature": 0.2,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": full},
            {"type": "image_url", "image_url": {"url": image_url}},
        ]}],
    }
    for key in keys():
        for model in MODELS:
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": "Bearer " + key},
                    json=dict(base, model=model),
                    timeout=60,
                )
                if r.ok:
                    return header + "\n\n" + r.json()["choices"][0]["message"]["content"]
                if r.status_code in (401, 403):
                    break
            except Exception:
                continue
    return header + "\nVision busy, try a smaller picture."

def analyse_voice(data, filename="voice.webm"):
    for key in keys():
        try:
            r = requests.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": "Bearer " + key},
                files={"file": (filename, data)},
                data={"model": "whisper-large-v3-turbo"},
                timeout=60,
            )
            if r.ok:
                return clean(r.json().get("text", ""))
            if r.status_code in (401, 403):
                continue
        except Exception:
            continue
    return ""

def speak_text(text):
    try:
        from gtts import gTTS
        buf = io.BytesIO()
        gTTS(clean(text)[:600], lang="en").write_to_fp(buf)
        return buf.getvalue()
    except Exception:
        return b""

def read_pdf(data):
    try:
        import fitz
        doc = fitz.open(stream=data, filetype="pdf")
        return clean(" ".join(page.get_text() for page in doc[:25]))
    except Exception:
        pass
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(io.BytesIO(data))
        return clean(" ".join(page.extract_text() or "" for page in reader.pages[:25]))
    except Exception:
        return ""

def analyse_notes(text):
    lines = [x.strip() for x in str(text).splitlines() if x.strip()]
    if not lines:
        lines = [clean(text)]
    return "Notes summary:\n" + "\n".join("- " + x[:180] for x in lines[:15])

def analyse_document(data, filename="file.pdf"):
    name = filename.lower()
    if name.endswith(".pdf"):
        text = read_pdf(data)
    elif name.endswith(".docx"):
        try:
            import docx
            text = clean(" ".join(p.text for p in docx.Document(io.BytesIO(data)).paragraphs))
        except Exception:
            text = ""
    else:
        text = clean(data.decode("utf-8", errors="ignore"))
    if not text:
        return "Could not read document."
    return analyse_notes(text) + "\n\n" + text[:2800]

def analyse_file(data, filename="file", mimetype=""):
    name = (filename or "").lower()
    mime = (mimetype or "").lower()
    if mime.startswith("audio") or name.endswith((".ogg", ".mp3", ".wav", ".m4a", ".webm")):
        text = analyse_voice(data, filename or "voice.webm")
        return "VOICE_TEXT:" + text if text else "Voice not heard. Speak closer and try again."
    if mime.startswith("video") or name.endswith((".mp4", ".mov")):
        return "Video received. Send a screenshot from the video for picture analysis."
    if name.endswith((".pdf", ".docx", ".txt")):
        return analyse_document(data, filename)
    return analyse_image(data)