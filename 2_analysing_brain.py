# TalentC 2_analysing_brain.py v9 FINAL LAUNCH
# Picture + Notes + PDF + Word + Excel + PowerPoint + Zip + Voice
# -> analysed -> responding brain / research -> answer to user
import io, os, re, json, base64, hashlib, zipfile, subprocess, tempfile, shutil
import urllib.request, urllib.parse
from xml.etree import ElementTree as ET

_cache = {}
MAX_TEXT = 15000

def health_check():
    out = {"tesseract_binary": bool(shutil.which("tesseract")),
           "ffmpeg_binary": bool(shutil.which("ffmpeg")),
           "ocr_space_key_set": bool(os.getenv("OCR_SPACE_KEY", "").strip()),
           "groq_vision_key_set": bool(os.getenv("GROQ_API_KEY", "").strip())}
    for mod in ("PIL", "pytesseract", "fitz", "docx", "openpyxl",
                "speech_recognition", "gtts", "PyPDF2"):
        try:
            __import__(mod); out[mod] = True
        except Exception:
            out[mod] = False
    try:
        import pytesseract
        out["tesseract_version"] = str(pytesseract.get_tesseract_version())
    except Exception as e:
        out["tesseract_version"] = "ERROR: " + str(e)[:100]
    return out

def _clean(t):
    t = re.sub(r"[ \t]+", " ", str(t or ""))
    t = re.sub(r"\n{3,}", "\n\n", t)
    lines, seen = [], set()
    for line in t.splitlines():
        k = line.strip().lower()
        if k and k in seen and len(k) > 25:
            continue
        seen.add(k); lines.append(line.rstrip())
    return "\n".join(lines).strip()

def _mark(text):
    qs = [l.strip() for l in text.splitlines()
          if "?" in l or re.match(
              r"^(q(uestion)?\s*\d*[\).:]|define|explain|calculate|solve|state|list|describe|compare|discuss)",
              l.strip(), re.I)]
    return ("QUESTION: " + qs[0][:220] + "\n\n" + text) if qs else text

# ---------- IMAGE PREPARE ----------
def _prepare(raw, colour=False):
    from PIL import Image, ImageOps, ImageEnhance, ImageFilter
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
    if im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, "white")
        im = im.convert("RGBA"); bg.paste(im, mask=im.split()[-1]); im = bg
    im = im.convert("RGB" if colour else "L")
    if max(im.size) > 2200:
        im.thumbnail((2200, 2200))
    if im.width < 1200:
        im = im.resize((im.width * 2, im.height * 2), Image.LANCZOS)
    im = ImageOps.autocontrast(im)
    im = ImageEnhance.Contrast(im).enhance(1.4)
    im = ImageEnhance.Sharpness(im).enhance(2)
    return im.filter(ImageFilter.SHARPEN)

# ---------- OCR: Tesseract -> OCR.space own key ----------
def _ocr_tesseract(raw):
    if not shutil.which("tesseract"):
        return "", "OCR_NOT_INSTALLED: tesseract binary missing in Docker"
    try:
        import pytesseract
        img = _prepare(raw)
    except Exception as e:
        return "", "OCR_NOT_INSTALLED: " + str(e)[:120]
    best = ""
    for config in ("--oem 3 --psm 6", "--oem 3 --psm 3", "--oem 3 --psm 4"):
        try:
            text = _clean(pytesseract.image_to_string(img, lang="eng", config=config, timeout=30))
            if len(text) > len(best):
                best = text
            if len(best) > 150:
                break
        except Exception as e:
            return best, "OCR_FAILED: " + str(e)[:120]
    return best, ""

def _ocr_space(raw, engine="2"):
    key = os.getenv("OCR_SPACE_KEY", "").strip()
    if not key or key == "helloworld":
        return ""
    try:
        img = _prepare(raw, colour=True)
        buf = io.BytesIO()
        for quality in (80, 65, 50):
            buf = io.BytesIO(); img.save(buf, format="JPEG", quality=quality)
            if buf.tell() < 950_000:
                break
            img.thumbnail((img.width * 3 // 4, img.height * 3 // 4))
        data = urllib.parse.urlencode({
            "apikey": key,
            "base64Image": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(),
            "OCREngine": engine, "scale": "true", "isTable": "true",
            "detectOrientation": "true", "language": "eng",
        }).encode()
        req = urllib.request.Request("https://api.ocr.space/parse/image", data=data,
                                     headers={"User-Agent": "TalentC/9.0"})
        with urllib.request.urlopen(req, timeout=50) as r:
            d = json.loads(r.read().decode())
        if d.get("IsErroredOnProcessing"):
            print("OCR.SPACE ERROR:", str(d.get("ErrorMessage"))[:150]); return ""
        return _clean("\n".join(p.get("ParsedText", "") for p in d.get("ParsedResults") or []))
    except Exception as e:
        print("OCR.SPACE FAILED:", str(e)[:150]); return ""

def _ocr(raw):
    text, err = _ocr_tesseract(raw)
    if len(text) >= 40:
        return text
    backup = _ocr_space(raw, "2")
    if len(backup) < 40:
        backup3 = _ocr_space(raw, "3")  # handwriting, last resort
        if len(backup3) > len(backup):
            backup = backup3
    if len(backup) > len(text):
        return backup
    if text:
        return text
    if err.startswith("OCR_NOT_INSTALLED") and not os.getenv("OCR_SPACE_KEY"):
        raise RuntimeError(err)
    return ""

# ---------- PICTURE VISION: Groq ----------
def _vision_describe(raw, user_question=""):
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        return ""
    model = os.getenv("VISION_MODEL", "qwen/qwen3.8-27b").strip()
    try:
        img = _prepare(raw, colour=True)
        img.thumbnail((1400, 1400))
        buf = io.BytesIO(); img.save(buf, format="JPEG", quality=82)
        if buf.tell() > 3_500_000:
            img.thumbnail((1000, 1000)); buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=70)
        b64 = base64.b64encode(buf.getvalue()).decode()
        prompt = (
            "Analyse this image for a student assistant. Reply with:\n"
            "1. DESCRIPTION: objects, people, diagram/chart details\n"
            "2. TEXT_IN_IMAGE: every word/number you can read, exactly\n"
            "3. QUESTION_OR_TOPIC: question/topic user likely wants answered\n"
            "4. KEY_DETAILS: values, labels, measurements, errors visible\n"
            "Do not solve yet. Do not invent text you cannot see.\n"
            f"User question if any: {user_question or 'none'}"
        )
        payload = json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}},
            ]}],
            "max_completion_tokens": 1200, "temperature": 0.2,
        }).encode()
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions", data=payload,
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read().decode())
        return _clean(d["choices"][0]["message"]["content"])
    except Exception as e:
        print("VISION FAILED:", str(e)[:200]); return ""

def analyse_image_full(raw, user_question=""):
    ocr_text = ""
    try:
        ocr_text = _ocr(raw)
    except Exception as e:
        print("OCR:", str(e)[:120])
    vision = _vision_describe(raw, user_question)
    parts = []
    if vision:
        parts.append("IMAGE_ANALYSIS:\n" + vision)
    if ocr_text:
        parts.append("EXTRACTED_IMAGE_TEXT:\n" + _mark(ocr_text[:MAX_TEXT]))
    return "\n\n".join(parts) if parts else "EXTRACTED_IMAGE: "

# ---------- PDF ----------
def _pdf(raw):
    try:
        import fitz
        with fitz.open(stream=raw, filetype="pdf") as doc:
            if doc.needs_pass:
                return ""
            title = (doc.metadata or {}).get("title", "") or ""
            pages = []
            for i in range(min(len(doc), 10)):
                page = doc[i]
                t = _clean(page.get_text("text"))
                if len(t) < 30:
                    try:
                        pix = page.get_pixmap(dpi=250)
                        t = _ocr(pix.tobytes("png")); pix = None
                    except Exception:
                        t = ""
                if t:
                    pages.append(f"--- Page {i + 1} ---\n{t}")
            text = _clean("\n\n".join(pages))
            return (f"PDF: {title or 'document'}, {len(doc)} pages\n\n" + text)[:MAX_TEXT] if text else ""
    except Exception as e:
        print("PDF fitz failed:", str(e)[:120])
    try:
        from PyPDF2 import PdfReader
        pages = [_clean(p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages[:10]]
        return _clean("\n\n".join(p for p in pages if p))[:MAX_TEXT]
    except Exception:
        return ""

# ---------- DOCS ----------
def _docx(raw):
    import docx
    d = docx.Document(io.BytesIO(raw))
    lines = [p.text for p in d.paragraphs if p.text.strip()]
    for table in d.tables:
        for row in table.rows:
            lines.append(" | ".join(c.text for c in row.cells))
    return _clean("\n".join(lines))[:MAX_TEXT]

def _xlsx(raw):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
    out = []
    for ws in wb.worksheets:
        out.append("Sheet: " + ws.title)
        for row in ws.iter_rows(values_only=True):
            cells = [str(c) for c in row if c is not None]
            if cells:
                out.append(" | ".join(cells))
            if len(out) > 300:
                break
    wb.close()
    return _clean("\n".join(out))[:MAX_TEXT]

def _pptx(raw):
    out = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        slides = sorted([n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)],
                        key=lambda n: int(re.search(r"\d+", n).group()))
        for name in slides:
            root = ET.fromstring(z.read(name))
            texts = [e.text for e in root.iter() if e.tag.endswith("}t") and e.text]
            if texts:
                out.append("Slide: " + " ".join(texts))
    return _clean("\n\n".join(out))[:MAX_TEXT]

def _zip(raw):
    out = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for info in z.infolist()[:20]:
            name, low = info.filename, info.filename.lower()
            if info.file_size > 10 * 1024 * 1024:
                out.append("Skipped big file: " + name); continue
            if low.endswith((".txt", ".md", ".csv")):
                out.append(f"File: {name}\n" + z.read(name).decode(errors="ignore")[:3000])
            elif low.endswith(".pdf"):
                out.append(f"File: {name}\n" + _pdf(z.read(name))[:4000])
            elif low.endswith(".docx"):
                out.append(f"File: {name}\n" + _docx(z.read(name))[:4000])
            elif low.endswith((".jpg", ".jpeg", ".png", ".webp")):
                out.append(f"File: {name}\n" + analyse_image_full(z.read(name))[:4000])
            else:
                out.append("File inside zip: " + name)
    return _clean("\n\n".join(out))[:MAX_TEXT]

# ---------- AUDIO ----------
def _voice(raw, filename="audio.webm"):
    if not shutil.which("ffmpeg"):
        print("VOICE: ffmpeg missing"); return ""
    try:
        import speech_recognition as sr
    except Exception:
        return ""
    suffix = os.path.splitext(filename or "")[1].lower()
    if suffix not in (".mp3", ".wav", ".m4a", ".ogg", ".webm", ".opus", ".mp4", ".flac"):
        suffix = ".webm"
    in_path = out_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as f:
            f.write(raw); in_path = f.name
        out_path = in_path + ".wav"
        run = subprocess.run(["ffmpeg", "-y", "-i", in_path, "-vn", "-ac", "1",
                              "-ar", "16000", "-sample_fmt", "s16", out_path],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
        if run.returncode != 0 or not os.path.exists(out_path):
            print("FFMPEG FAILED:", run.stderr.decode(errors="ignore")[-200:]); return ""
        rec, parts = sr.Recognizer(), []
        with sr.AudioFile(out_path) as src:
            duration = src.DURATION or 0
            offset = 0
            while offset < max(duration, 1):
                audio = rec.record(src, offset=offset, duration=45)
                try:
                    parts.append(rec.recognize_google(audio, language="en-US"))
                except sr.UnknownValueError:
                    pass
                except sr.RequestError as e:
                    print("VOICE API ERROR:", e); break
                offset += 45
                if duration <= 45:
                    break
        return _clean(" ".join(parts))
    except Exception as e:
        print("VOICE FAILED:", str(e)[:150]); return ""
    finally:
        for p in (in_path, out_path):
            try:
                if p and os.path.exists(p):
                    os.remove(p)
            except Exception:
                pass

# ---------- MAIN ANALYSE ----------
def analyse_file(raw, filename="", mime="", user_question=""):
    name, mime = (filename or "").lower(), (mime or "").lower()
    if not raw:
        return ""
    if len(raw) > 20 * 1024 * 1024:
        return "EXTRACTED_TEXT: File too big, max 20MB."
    key = hashlib.sha256(raw + user_question.encode()).hexdigest()
    if key in _cache:
        return _cache[key]
    try:
        if mime.startswith("audio") or name.endswith((".ogg",".mp3",".wav",".m4a",".webm",".opus",".flac")):
            result = "VOICE_TEXT: " + _voice(raw, name)
        elif mime == "application/pdf" or name.endswith(".pdf") or raw[:4] == b"%PDF":
            t = _pdf(raw); result = "EXTRACTED_PDF:\n" + _mark(t) if len(t) > 20 else "EXTRACTED_PDF: "
        elif name.endswith(".docx"):
            t = _docx(raw); result = "EXTRACTED_DOC:\n" + _mark(t) if t else "EXTRACTED_DOC: "
        elif name.endswith((".xlsx", ".xlsm")):
            t = _xlsx(raw); result = "EXTRACTED_DOC:\n" + t if t else "EXTRACTED_DOC: "
        elif name.endswith(".pptx"):
            t = _pptx(raw); result = "EXTRACTED_DOC:\n" + _mark(t) if t else "EXTRACTED_DOC: "
        elif name.endswith(".zip"):
            t = _zip(raw); result = "EXTRACTED_DOC:\n" + t if t else "EXTRACTED_DOC: "
        elif mime.startswith("text") or name.endswith((".txt",".md",".csv",".html",".htm",".json")):
            t = raw.decode(errors="ignore")
            if name.endswith((".html", ".htm")):
                t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S | re.I)
                t = re.sub(r"<[^>]+>", " ", t)
            result = "EXTRACTED_TEXT:\n" + _mark(_clean(t)[:MAX_TEXT])
        else:
            result = analyse_image_full(raw, user_question)
    except Exception as e:
        msg = str(e)
        result = msg if msg.startswith("OCR_NOT_INSTALLED") else "OCR_FAILED: " + msg[:160]
    if result.strip() not in ("VOICE_TEXT:", "EXTRACTED_IMAGE:", "EXTRACTED_PDF:", "EXTRACTED_DOC:"):
        if len(_cache) > 200:
            _cache.clear()
        _cache[key] = result
    return result

# ---------- ANALYSING -> RESPONDING BRAIN / RESEARCH ----------
def build_research_prompt(extracted, user_question=""):
    return (
        "You are the responding brain. Research this topic using your "
        "research engines, then answer the user clearly.\n\n"
        f"USER QUESTION: {user_question or 'Answer/explain what was uploaded.'}\n\n"
        f"ANALYSED UPLOAD (from analysing brain):\n{extracted}\n\n"
        "Instructions:\n"
        "- If there is a QUESTION, solve it step by step.\n"
        "- If it is notes, summarise key points, then explain difficult parts.\n"
        "- If it is a picture/diagram, use IMAGE_ANALYSIS details.\n"
        "- If extracted text is empty/unclear, say so, ask clearer photo. Do not invent.\n"
        "- Give final answer first, then explanation."
    )

def analyse_and_respond(raw, filename="", mime="", user_question="", responder=None):
    extracted = analyse_file(raw, filename, mime, user_question)
    if not extracted or extracted.strip().endswith(":"):
        return "I could not read that file clearly. Please send a clearer photo/file, or type the question."
    prompt = build_research_prompt(extracted, user_question)
    if responder is None:
        return prompt
    try:
        answer = responder(prompt)
    except TypeError:
        answer = responder(extracted, user_question)
    return str(answer or "").strip() or "Responding brain returned no answer. Please try again."

def speak_text(text):
    try:
        from gtts import gTTS
        clean = re.sub(r"[*#`>_]", "", str(text or ""))
        clean = re.sub(r"\s+", " ", clean).strip()[:800]
        if not clean:
            return None
        out = io.BytesIO()
        gTTS(clean, lang="en").write_to_fp(out)
        return out.getvalue()
    except Exception as e:
        print("SPEAK FAILED:", e); return None
