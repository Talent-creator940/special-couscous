# TalentC 2_analysing_brain.py v6 - fully powered, load-safe, free
import io, re, json, base64, zipfile, urllib.request, urllib.parse
from xml.etree import ElementTree as ET

def _clean(t):
    t = re.sub(r"[ \t]+", " ", t or "")
    t = re.sub(r"\n{3,}", "\n\n", t)
    lines, seen = [], set()
    for l in t.splitlines():
        k = l.strip().lower()
        if k and k in seen and len(k) > 25:
            continue
        seen.add(k)
        lines.append(l.rstrip())
    return "\n".join(lines).strip()

def _mark_questions(text):
    qs = [l.strip() for l in text.splitlines()
          if "?" in l or re.match(r"^(q(uestion)?\s*\d*[\).:]|define|explain|calculate|solve|state|list|describe|compare|discuss)", l.strip(), re.I)]
    if qs:
        return "QUESTION: " + qs[0][:220] + "\n\n" + text
    return text

# ---------- image preparation ----------
def _prepare_image(raw):
    try:
        from PIL import Image, ImageOps, ImageEnhance, ImageFilter
        im = Image.open(io.BytesIO(raw))
        im = ImageOps.exif_transpose(im).convert("RGB")   # fix sideways photos
        im.thumbnail((1800, 1800))
        im = ImageOps.autocontrast(im)                    # dark notebook fix
        im = ImageEnhance.Sharpness(im).enhance(1.6)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=85)
        return buf.getvalue()
    except Exception:
        return raw

def _ocr_once(raw, engine):
    data = urllib.parse.urlencode({
        "apikey": "helloworld",
        "base64Image": "data:image/jpeg;base64," + base64.b64encode(raw).decode(),
        "OCREngine": str(engine), "scale": "true", "isTable": "true",
        "detectOrientation": "true",
    }).encode()
    req = urllib.request.Request("https://api.ocr.space/parse/image", data=data,
                                 headers={"User-Agent": "TalentC/6.0"})
    with urllib.request.urlopen(req, timeout=50) as r:
        d = json.loads(r.read().decode())
    if d.get("IsErroredOnProcessing"):
        raise RuntimeError(str(d.get("ErrorMessage"))[:120])
    return _clean("\n".join(p.get("ParsedText", "") for p in d.get("ParsedResults") or []))

def _ocr(raw):
    prepared = _prepare_image(raw)
    results, errors = [], []
    for engine in (2, 1):            # 2=handwriting, 1=printed, pick best
        try:
            t = _ocr_once(prepared, engine)
            if t:
                results.append(t)
            if len(t) > 250:         # good enough, save time/data
                break
        except Exception as e:
            errors.append(str(e))
    if results:
        return max(results, key=len)
    # one retry, original image
    try:
        return _ocr_once(raw, 2)
    except Exception:
        raise RuntimeError(errors[0] if errors else "OCR failed")

# ---------- PDF ----------
def _pdf(raw):
    try:
        import fitz
        doc = fitz.open(stream=raw, filetype="pdf")
        title = (doc.metadata or {}).get("title", "")
        pages = []
        for i, page in enumerate(doc):
            t = _clean(page.get_text())
            if t:
                pages.append("--- Page " + str(i + 1) + " ---\n" + t)
        text = _clean("\n\n".join(pages))
        header = "PDF: " + (title or "document") + ", " + str(len(doc)) + " pages\n\n"
        if len(text) > 60:
            return (header + text)[:15000]
        ocr_pages = []
        for i in range(min(5, len(doc))):     # scanned PDF
            try:
                t = _ocr(doc[i].get_pixmap(dpi=150).tobytes("png"))
            except Exception:
                t = ""
            if t:
                ocr_pages.append("--- Page " + str(i + 1) + " ---\n" + t)
        return (header + _clean("\n\n".join(ocr_pages)))[:15000] if ocr_pages else ""
    except Exception:
        pass
    try:
        from PyPDF2 import PdfReader
        pages = [_clean(p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages]
        return _clean("\n\n".join(p for p in pages if p))[:15000]
    except Exception:
        return ""

# ---------- documents ----------
def _docx(raw):
    try:
        import docx
        d = docx.Document(io.BytesIO(raw))
        lines = [p.text for p in d.paragraphs if p.text.strip()]
        for table in d.tables:
            for row in table.rows:
                lines.append(" | ".join(c.text for c in row.cells))
        return _clean("\n".join(lines))[:15000]
    except Exception:
        return ""

def _xlsx(raw):
    try:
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
        return _clean("\n".join(out))[:15000]
    except Exception:
        return ""

def _pptx(raw):
    try:
        out = []
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for name in sorted(z.namelist()):
                if name.startswith("ppt/slides/slide") and name.endswith(".xml"):
                    root = ET.fromstring(z.read(name))
                    texts = [e.text for e in root.iter() if e.tag.endswith("}t") and e.text]
                    if texts:
                        out.append("Slide: " + " ".join(texts))
        return _clean("\n\n".join(out))[:15000]
    except Exception:
        return ""

def _zip(raw):
    try:
        out = []
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for name in z.namelist()[:20]:
                if name.lower().endswith((".txt", ".md", ".csv")):
                    out.append("File: " + name + "\n" + z.read(name).decode(errors="ignore")[:3000])
                else:
                    out.append("File inside zip: " + name)
        return _clean("\n\n".join(out))[:15000]
    except Exception:
        return ""

def _voice(raw, name):
    if not name.endswith(".wav"):
        return ""
    try:
        import speech_recognition as sr
        rec = sr.Recognizer()
        with sr.AudioFile(io.BytesIO(raw)) as src:
            audio = rec.record(src)
        return rec.recognize_google(audio).strip()
    except Exception:
        return ""

def analyse_file(raw, filename, mime=""):
    name = (filename or "").lower()
    mime = mime or ""
    if not raw:
        return "No file received. Try again."
    if len(raw) > 20 * 1024 * 1024:
        return "File too big, max 20MB. Send smaller photo/PDF."
    try:
        if mime.startswith("audio") or name.endswith((".ogg",".mp3",".wav",".m4a",".webm",".opus")):
            t = _voice(raw, name)
            if t:
                return "VOICE_TEXT: " + t
            return ("Voice note received. Tap the mic button in TalentC and speak live, "
                    "I will listen, answer, and speak back if voice assistant is on.")
        if mime == "application/pdf" or name.endswith(".pdf"):
            t = _pdf(raw)
            if len(t) > 40:
                return "EXTRACTED_PDF:\n" + _mark_questions(t)
            return "PDF received but I could not read it. Send clearer PDF, or screenshot pages as photos."
        if name.endswith(".docx"):
            t = _docx(raw)
            return "EXTRACTED_DOC:\n" + _mark_questions(t) if t else "Could not read this Word file. Send PDF or photo."
        if name.endswith((".xlsx", ".xlsm")):
            t = _xlsx(raw)
            return "EXTRACTED_DOC:\n" + t if t else "Could not read this Excel file."
        if name.endswith(".pptx"):
            t = _pptx(raw)
            return "EXTRACTED_DOC:\n" + _mark_questions(t) if t else "Could not read this PowerPoint file."
        if name.endswith(".zip"):
            t = _zip(raw)
            return "EXTRACTED_DOC:\n" + t if t else "Zip is empty or unreadable."
        if mime.startswith("text") or name.endswith((".txt",".md",".csv",".html",".htm")):
            t = raw.decode(errors="ignore")
            if name.endswith((".html", ".htm")):
                t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S | re.I)
                t = re.sub(r"<[^>]+>", " ", t)
            return "EXTRACTED_TEXT:\n" + _mark_questions(_clean(t)[:15000])
        if mime.startswith("image") or name.endswith((".jpg",".jpeg",".png",".webp",".bmp",".heic")):
            try:
                t = _ocr(raw)
            except Exception as e:
                return "Image received but reading failed: " + str(e)[:120] + ". Try again, clear straight photo."
            if len(t) >= 12:
                return "EXTRACTED_IMAGE:\n" + _mark_questions(t[:15000])
            return ("Image received. I could not read text clearly. "
                    "Retake straight, close, good light, dark pen, fill the screen, no shadow.")
        return "Unsupported file. Send photo, PDF, Word, Excel, PowerPoint, text, zip, or voice."
    except Exception as e:
        return "Extraction failed: " + str(e)[:160]

def speak_text(text):
    return None
