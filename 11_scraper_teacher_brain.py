# TalentC Premium Vision
import re, requests
from urllib.parse import urlparse

BLOCKED_HOSTS = ("localhost", "127.0.0.1", "0.0.0.0", "::1")

def scrape(url):
    url = str(url or "").strip()
    if not url.startswith(("http://", "https://")):
        return "Type scrape: https://example.com"
    host = (urlparse(url).hostname or "").lower()
    if host in BLOCKED_HOSTS or host.startswith(("10.", "192.168.", "172.16.", "172.17.", "172.18.", "172.19.", "172.2", "172.3")):
        return "That link is blocked for safety."
    try:
        r = requests.get(url, headers={"User-Agent": "TalentC-AI/Premium"}, timeout=10)
        text = r.text
        try:
            from bs4 import BeautifulSoup
            text = BeautifulSoup(text, "html.parser").get_text(" ")
        except Exception:
            text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", text, flags=re.S | re.I)
            text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:2000] or "No text found on that page."
    except Exception:
        return "Scrape failed. Check the link and try again."

def teach(topic, backup):
    topic = str(topic or "").strip()
    if not topic:
        return "Type teach: fractions"
    return backup.gsk_backup(
        "Teach like a Zimbabwe teacher. Simple explanation, examples, "
        "then exercise with answers: " + topic
    )