# TalentC 11_scraper_teacher_brain.py
# Safe scraper: SSRF validation + manual redirects + main-content extraction
import ipaddress, os, re, socket, urllib.request, urllib.error
from urllib.parse import urlparse, urljoin

CONTACT = os.getenv("TALENTC_CONTACT", "talentc@example.com")
H = {"User-Agent": f"TalentC/2.0 ({CONTACT})",
     "Accept": "text/html,application/xhtml+xml,text/plain"}
MAX_BYTES = 1_000_000

def health_check():
    return {"scraper_teacher": "safe", "max_bytes": MAX_BYTES}

def _validate_url(url):
    p = urlparse(str(url or "").strip())
    if p.scheme not in ("http", "https"):
        return None, "Only http/https links allowed."
    if p.username or p.password:
        return None, "Links with username/password blocked."
    host = (p.hostname or "").lower()
    if not host or host == "localhost" or host.endswith(".local"):
        return None, "That link is blocked for safety."
    try:
        port = p.port or (443 if p.scheme == "https" else 80)
    except ValueError:
        return None, "Bad port in link."
    if port not in (80, 443):
        return None, "Only normal web ports 80/443 allowed."
    # Reject encoded numeric hosts like 2130706433 / 0x7f.1
    if re.fullmatch(r"[0-9a-fx\.]+", host) and not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", host):
        return None, "That link is blocked for safety."
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except Exception:
        return None, "Could not find that website. Check link spelling."
    if not infos:
        return None, "Could not find that website."
    for info in infos:
        ip = str(info[4][0]).split("%")[0]
        try:
            addr = ipaddress.ip_address(ip)
            if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
                addr = addr.ipv4_mapped
        except ValueError:
            return None, "That link is blocked for safety."
        if not addr.is_global or addr.is_multicast:
            return None, "That link is blocked for safety."
    return p.geturl(), ""

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def _fetch(url):
    opener = urllib.request.build_opener(_NoRedirect)
    current = url
    for _ in range(4):
        valid, error = _validate_url(current)
        if error:
            return "", error
        req = urllib.request.Request(valid, headers=H)
        try:
            with opener.open(req, timeout=10) as r:
                status, headers = r.status, r.headers
                if status in (301, 302, 303, 307, 308):
                    location = headers.get("Location")
                    if not location:
                        return "", "Page redirected with no destination."
                    current = urljoin(valid, location)
                    continue
                content_type = (headers.get("Content-Type") or "").lower()
                if content_type and not any(x in content_type for x in
                        ("text/html", "text/plain", "application/xhtml")):
                    return "", f"That link is not a readable web page ({content_type.split(';')[0]})."
                raw = r.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raw = raw[:MAX_BYTES]
                charset = headers.get_content_charset() or "utf-8"
                return raw.decode(charset, errors="ignore"), ""
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308):
                location = e.headers.get("Location")
                if location:
                    current = urljoin(valid, location)
                    continue
            return "", f"Website refused or not found (HTTP {e.code}). Try another link."
        except Exception as e:
            print("SCRAPE ERROR:", str(e)[:150])
            return "", "Scrape failed. Check link and try again."
    return "", "Too many redirects on that link."

def _extract(html):
    title = ""
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        if soup.title:
            title = soup.title.get_text(" ", strip=True)
        for tag in soup(["script", "style", "noscript", "svg", "iframe",
                         "nav", "header", "footer", "aside", "form", "button"]):
            tag.decompose()
        main = (soup.find("article") or soup.find("main")
                or soup.select_one(".post-content, .entry-content, #content, .content")
                or soup.body or soup)
        lines, seen = [], set()
        for el in main.find_all(["h1", "h2", "h3", "p", "li", "td", "th"]):
            text = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
            if len(text) < 3 or text.lower() in seen:
                continue
            seen.add(text.lower())
            lines.append(text)
        text = "\n".join(lines) if lines else main.get_text("\n", strip=True)
    except Exception:
        text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S | re.I)
        text = re.sub(r"<[^>]+>", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return title, text

def scrape(url):
    url = str(url or "").strip()
    url = re.sub(r"^scrape\s*[:\-]?\s*", "", url, flags=re.I)
    if not url.startswith(("http://", "https://")):
        return "Type scrape: https://example.com"
    html, error = _fetch(url)
    if error:
        return error
    title, text = _extract(html)
    if not text:
        return "No readable text found. Page may need JavaScript/login."
    heading = f"📄 {title}\nSource: {url}\n\n" if title else f"Source: {url}\n\n"
    return (heading + text)[:4000]

def teach(topic, backup=None):
    topic = re.sub(r"^teach\s*[:\-]?\s*", "", str(topic or "").strip(), flags=re.I)
    if not topic:
        return "Type teach: fractions"
    if backup and hasattr(backup, "gsk_backup"):
        answer = backup.gsk_backup(
            "Teach like a Zimbabwe teacher for Form 1-4. Simple explanation, "
            "worked example, common mistake, then 3 exercises with answers at end: "
            + topic)
        if answer:
            return answer
    return (f"📚 Teach: {topic}\n"
            "1. Definition: write meaning in your own words.\n"
            "2. Example: do one worked example step by step.\n"
            "3. Practice: try 3 questions, check answers after.\n"
            "Ask me a specific part, e.g. 'teach fractions adding' and I will explain deeper.")

# Router compatibility
def respond(q, context=""):
    text = str(q or "").strip()
    urls = re.findall(r"https?://\S+", text)
    if urls:
        return scrape(urls[0])
    return teach(text)

def answer(q, context=""):
    return respond(q, context)

def teacher_answer(q, context=""):
    return respond(q, context)

def search(q, context=""):
    return respond(q, context)
