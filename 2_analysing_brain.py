# TalentC 2_analysing_brain.py v10 FINAL LAUNCH
import io, os, re, json, time, base64, hashlib, zipfile, subprocess
import tempfile, shutil, threading, inspect
import urllib.request, urllib.parse
from xml.etree import ElementTree as ET

_cache, _lock = {}, threading.Lock()
MAX_TEXT, MAX_PIXELS, DEADLINE = 15000, 25_000_000, 85

def health_check():
    out = {"tesseract_binary": bool(shutil.which("tesseract")),
           "ffmpeg_binary": bool(shutil.which("ffmpeg")),
           "ocr_space_key_set": bool(os.getenv("OCR_SPACE_KEY", "").strip()),
           "groq_vision_key_set": bool(os.getenv("GROQ_API_KEY", "").strip())}
    for mod in ("PIL", "pytesseract", "fitz", "docx", "openpyxl",
                "pptx", "speech_recognition", "gtts", "PyPDF2"):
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

def _left(deadline):
    return max(0, deadline - time.time())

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

def _safe_zip(raw):
    """Reject zip bombs before decompressing. Returns ZipFile or raises."""
    z = zipfile.ZipFile(io.BytesIO(raw))
    infos = [i for i in z.infolist() if not i.is_dir()]
    if len(infos) > 200:
        raise ValueError("Too many files inside archive")
    total = sum(i.file_size for i in infos)
    if total > 50 * 1024 * 1024:
        raise ValueError("Archive too large when unpacked")
    for i in infos:
        if i.file_size > 20 * 1024 * 1024:
            raise ValueError("File inside archive too large")
        if i.compress_size and i.file_size / i.compress_size > 100:
            raise ValueError("Suspicious compression ratio")
    return z

# ---------- IMAGE ----------
def _open_image(raw):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    with Image.open(io.BytesIO(raw)) as probe:
        if probe.format not in ("JPEG", "PNG", "WEBP", "BMP", "GIF"):
            raise ValueError("Unsupported image type: " + str(probe.format))
        if probe.width * probe.height > MAX_PIXELS:
            raise ValueError("Image too large")
        probe.verify()
    im = Image.open(io.BytesIO(raw))
    im.load()
    return im

def _prepare(raw, colour=False):
    from PIL import Image, ImageOps, ImageEnhance, ImageFilter
    im = ImageOps.exif_transpose(_open_image(raw))
    if im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, "white")
        rgba = im.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[-1]); im = bg
    im = im.convert("RGB" if colour else "L")
    im.thumbnail((2200, 2200))
    if colour:
        return im
    if im.width < 1200 and im.width * im.height < 4_000_000:
        im = im.resize((im.width * 2, im.height * 2), Image.LANCZOS)
    im = ImageOps.autocontrast(im)
    im = ImageEnhance.Contrast(im).enhance(1.4)
    im = ImageEnhance.Sharpness(im).enhance(2)
    return im.filter(ImageFilter.SHARPEN)

def _jpeg_bytes(img, max_bytes, max_side):
    img = img.copy()
    img.thumbnail((max_side, max_side))
    for quality in (82, 70, 55, 40):
        buf = io.BytesIO(); img.save(buf, format="JPEG", quality=quality)
        if buf.tell() <= max_bytes:
            return buf.getvalue()
        img.thumbnail((max(320, img.width * 3 // 4), max(320, img.height * 3 // 4)))
    return buf.getvalue()

# ---------- OCR ----------
def _ocr_tesseract(raw, deadline):
    if not shutil.which("tesseract"):
        return "", "OCR_NOT_INSTALLED: tesseract binary missing in Docker"
    try:
        import pytesseract
        img = _prepare(raw)
    except Exception as e:
        return "", "OCR_NOT_INSTALLED: " + str(e)[:120]
    best = ""
    for config in ("--oem 3 --psm 6", "--oem 3 --psm 3"):
        if _left(deadline) < 5:
            break
        try:
            text = _clean(pytesseract.image_to_string(
                img, lang="eng", config=config,
                timeout=max(5, min(20, int(_left(deadline))))))
            if len(text) > len(best):
                best = text
            if len(best) > 150:
                break
        except Exception as e:
            return best, "OCR_FAILED: " + str(e)[:120]
    return best, ""

def _ocr_space(raw, engine, deadline):
    key = os.getenv("OCR_SPACE_KEY", "").strip()
    if not key or key == "helloworld" or _left(deadline) < 8:
        return ""
    try:
        jpg = _jpeg_bytes(_prepare(raw, colour=True), 900_000, 2000)
        if len(jpg) > 950_000:
            return ""
        data = urllib.parse.urlencode({
            "apikey": key, "filetype": "JPG",
            "base64Image": "data:image/jpeg;base64," + base64.b64encode(jpg).decode(),
            "OCREngine": engine, "scale": "true", "isTable": "true",
            "detectOrientation": "true",
        }).encode()
        req = urllib.request.Request("https://api.ocr.space/parse/image", data=data,
                                     headers={"User-Agent": "TalentC/10.0"})
        with urllib.request.urlopen(req, timeout=min(35, _left(deadline))) as r:
            d = json.loads(r.read().decode())
        if d.get("IsErroredOnProcessing"):
            print("OCR.SPACE ERROR:", str(d.get("ErrorMessage"))[:150]); return ""
        return _clean("\n".join(p.get("ParsedText", "") for p in d.get("ParsedResults") or []))
    except Exception as e:
        print("OCR.SPACE FAILED:", str(e)[:150]); return ""

def _ocr(raw, deadline):
    text, err = _ocr_tesseract(raw, deadline)
    if len(text) >= 40:
        return text
    backup = _ocr_space(raw, "2", deadline)
    if len(backup) < 40 and _left(deadline) > 20:
        backup3 = _ocr_space(raw, "3", deadline)
        if len(backup3) > len(backup):
            backup = backup3
    if len(backup) > len(text):
        return backup
    if text:
        return text
    if err.startswith("OCR_NOT_INSTALLED") and not os.getenv("OCR_SPACE_KEY"):
        raise RuntimeError(err)
    return ""

# ---------- VISION ----------
def _vision_describe(raw, user_question, deadline):
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key or _left(deadline) < 10:
        return ""
    model = os.getenv("VISION_MODEL", "qwen/qwen3.8-27b").strip()
    try:
        jpg = _jpeg_bytes(_prepare(raw, colour=True), 3_000_000, 1400)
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
                {"type": "image_url", "image_url": {
                    "url": "data:image/jpeg;base64," + base64.b64encode(jpg).decode()}},
            ]}],
            "max_completion_tokens": 1200, "temperature": 0.2,
            "reasoning_effort": "none", "reasoning_format": "hidden",
        }).encode()
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions", data=payload,
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
        with urllib.request.urlopen(req, timeout=min(45, _left(deadline))) as r:
            d = json.loads(r.read().decode())
        content = d["choices"][0]["message"]["content"] or ""
        content = re.sub(r"", "", content, flags=re.S)
        return _clean(content)
    except Exception as e:
        print("VISION FAILED:", str(e)[:200]); return ""

def analyse_image_full(raw, user_question="", deadline=None):
    deadline = deadline or time.time() + DEADLINE
    ocr_text = ""
    try:
        ocr_text = _ocr(raw, deadline)
    except Exception as e:
        print("OCR:", str(e)[:120])
    vision = _vision_describe(raw, user_question, deadline)
    parts = []
    if vision:
        parts.append("IMAGE_ANALYSIS:\n" + vision)
    if ocr_text:
        parts.append("EXTRACTED_IMAGE_TEXT:\n" + _mark(ocr_text[:MAX_TEXT]))
    return "\n\n".join(parts) if parts else "EXTRACTED_IMAGE: "

# ---------- PDF / DOCS ----------
def _pdf(raw, deadline):
    try:
        import fitz
        with fitz.open(stream=raw, filetype="pdf") as doc:
            if doc.needs_pass:
                return "PDF is password protected. Send unlocked PDF."
            title = (doc.metadata or {}).get("title", "") or ""
            total_pages, pages = len(doc), []
            for i in range(min(total_pages, 10)):
                page = doc[i]
                t = _clean(page.get_text("text"))
                if len(t) < 30 and _left(deadline) > 15:
                    try:
                        pix = page.get_pixmap(dpi=200)
                        t = _ocr(pix.tobytes("png"), deadline); pix = None
                    except Exception:
                        t = ""
                if t:
                    pages.append(f"--- Page {i + 1} ---\n{t}")
            text = _clean("\n\n".join(pages))
            note = f" (first 10 of {total_pages} pages)" if total_pages > 10 else ""
            return (f"PDF: {title or 'document'}, {total_pages} pages{note}\n\n" + text)[:MAX_TEXT] if text else ""
    except Exception as e:
        print("PDF fitz failed:", str(e)[:120])
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted:
            return "PDF is password protected. Send unlocked PDF."
        pages = [_clean(p.extract_text() or "") for p in reader.pages[:10]]
        return _clean("\n\n".join(p for p in pages if p))[:MAX_TEXT]
    except Exception:
        return ""

def _docx(raw):
    _safe_zip(raw).close()
    import docx
    d = docx.Document(io.BytesIO(raw))
    lines = [p.text for p in d.paragraphs if p.text.strip()]
    for table in d.tables:
        for row in table.rows:
            lines.append(" | ".join(c.text for c in row.cells))
    return _clean("\n".join(lines))[:MAX_TEXT]

def _xlsx(raw):
    _safe_zip(raw).close()
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
    out = []
    try:
        for ws in wb.worksheets:
            out.append("Sheet: " + ws.title)
            for row in ws.iter_rows(values_only=True):
                cells = [str(c) for c in row if c is not None]
                if cells:
                    out.append(" | ".join(cells))
                if len(out) > 300:
                    break
            if len(out) > 300:
                break
    finally:
        wb.close()
    return _clean("\n".join(out))[:MAX_TEXT]

def _pptx(raw):
    out = []
    with _safe_zip(raw) as z:
        names = [n for n in z.namelist()
                 if re.match(r"ppt/(slides/slide|notesSlides/notesSlide)\d+\.xml$", n)]
        names.sort(key=lambda n: (("notes" in n), int(re.search(r"\d+", n).group())))
        for name in names[:60]:
            root = ET.fromstring(z.read(name))
            texts = [e.text for e in root.iter() if e.tag.endswith("}t") and e.text]
            if texts:
                label = "Notes" if "notes" in name else "Slide"
                out.append(label + ": " + " ".join(texts))
    return _clean("\n\n".join(out))[:MAX_TEXT]

def _zip(raw, deadline):
    out, used = [], 0
    with _safe_zip(raw) as z:
        for info in z.infolist()[:20]:
            name, low = info.filename, info.filename.lower()
            if info.is_dir():
                continue
            if used + info.file_size > 30 * 1024 * 1024:
                out.append("Skipped, archive budget reached: " + name); continue
            used += info.file_size
            data = z.read(info)
            if low.endswith((".txt", ".md", ".csv")):
                out.append(f"File: {name}\n" + data.decode(errors="ignore")[:3000])
            elif low.endswith(".pdf"):
                out.append(f"File: {name}\n" + _pdf(data, deadline)[:4000])
            elif low.endswith(".docx"):
                out.append(f"File: {name}\n" + _docx(data)[:4000])
            elif low.endswith((".jpg", ".jpeg", ".png", ".webp")):
                out.append(f"File: {name}\n" + analyse_image_full(data, "", deadline)[:4000])
            else:
                out.append("File inside zip: " + name)
    return _clean("\n\n".join(out))[:MAX_TEXT]

# ---------- AUDIO ----------
def _voice(raw, filename, deadline):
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
        run = subprocess.run(
            ["ffmpeg", "-y", "-i", in_path, "-vn", "-ac", "1",
             "-ar", "16000", "-sample_fmt", "s16", "-t", "300", out_path],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=max(10, min(60, _left(deadline))))
        if run.returncode != 0 or not os.path.exists(out_path):
            print("FFMPEG FAILED:", run.stderr.decode(errors="ignore")[-200:]); return ""
        rec, parts, done = sr.Recognizer(), [], 0
        with sr.AudioFile(out_path) as src:
            duration = src.DURATION or 0
            while done < max(duration, 1) and _left(deadline) > 8:
                audio = rec.record(src, duration=40)
                try:
                    parts.append(rec.recognize_google(audio, language="en-US"))
                except sr.UnknownValueError:
                    pass
                except sr.RequestError as e:
                    print("VOICE API ERROR:", e); break
                done += 40
                if duration <= 40:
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

# ---------- MAIN ----------
def analyse_file(raw, filename="", mime="", user_question=""):
    name, mime = (filename or "").lower(), (mime or "").lower()
    if not raw:
        return ""
    if len(raw) > 20 * 1024 * 1024:
        return "EXTRACTED_TEXT: File too big, max 20MB."
    deadline = time.time() + DEADLINE
    key = hashlib.sha256(
        raw + b"|" + name.encode() + b"|" + mime.encode()
        + b"|" + user_question.encode()).hexdigest()
    with _lock:
        if key in _cache:
            return _cache[key]
    try:
        if mime.startswith("audio") or name.endswith(
                (".ogg", ".mp3", ".wav", ".m4a", ".webm", ".opus", ".flac")):
            result = "VOICE_TEXT: " + _voice(raw, name, deadline)
        elif mime == "application/pdf" or name.endswith(".pdf") or raw[:4] == b"%PDF":
            t = _pdf(raw, deadline)
            result = "EXTRACTED_PDF:\n" + _mark(t) if len(t) > 20 else "EXTRACTED_PDF: "
        elif name.endswith(".docx"):
            t = _docx(raw); result = "EXTRACTED_DOC:\n" + _mark(t) if t else "EXTRACTED_DOC: "
        elif name.endswith((".xlsx", ".xlsm")):
            t = _xlsx(raw); result = "EXTRACTED_DOC:\n" + t if t else "EXTRACTED_DOC: "
        elif name.endswith(".pptx"):
            t = _pptx(raw); result = "EXTRACTED_DOC:\n" + _mark(t) if t else "EXTRACTED_DOC: "
        elif name.endswith(".zip"):
            t = _zip(raw, deadline); result = "EXTRACTED_DOC:\n" + t if t else "EXTRACTED_DOC: "
        elif mime.startswith("text") or name.endswith(
                (".txt", ".md", ".csv", ".html", ".htm", ".json")):
            t = raw.decode(errors="ignore")
            if name.endswith((".html", ".htm")):
                t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S | re.I)
                t = re.sub(r"<[^>]+>", " ", t)
            result = "EXTRACTED_TEXT:\n" + _mark(_clean(t)[:MAX_TEXT])
        elif mime.startswith("image") or name.endswith(
                (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif")):
            result = analyse_image_full(raw, user_question, deadline)
        else:
            result = "EXTRACTED_TEXT: Unsupported file type. Send photo, PDF, Word, Excel, PowerPoint, zip or voice."
    except Exception as e:
        msg = str(e)
        result = msg if msg.startswith("OCR_NOT_INSTALLED") else "OCR_FAILED: " + msg[:160]
    if result.strip() not in ("VOICE_TEXT:", "EXTRACTED_IMAGE:",
                               "EXTRACTED_PDF:", "EXTRACTED_DOC:"):
        with _lock:
            if len(_cache) > 100:
                _cache.clear()
            _cache[key] = result
    return result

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
        params = [p for p in inspect.signature(responder).parameters.values()
                  if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
        answer = responder(prompt) if len(params) <= 1 else responder(extracted, user_question)
    except (TypeError, ValueError):
        answer = responder(prompt)
    return str(answer or "").strip() or "Responding brain returned no answer. Please try again."

def speak_text(text):
    try:
        from gtts import gTTS
        clean = re.sub(r"[*#`>_]", "", str(text or ""))
        clean = re.sub(r"\s+", " ", clean).strip()
        if len(clean) > 800:
            clean = clean[:800].rsplit(".", 1)[0] + "."
        if not clean:
            return None
        out = io.BytesIO()
        gTTS(clean, lang="en").write_to_fp(out)
        return out.getvalue()
    except Exception as e:
        print("SPEAK FAILED:", e); return None
