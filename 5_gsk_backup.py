# TalentC 5_gsk_backup.py v2 FINAL LAUNCH
# Groq backup brain. Keys ONLY from Render Environment, never in code/GitHub.
import os, json, time, urllib.request, urllib.error

MODELS = [
    m.strip() for m in os.getenv(
        "GROQ_MODELS", "openai/gpt-oss-120b,openai/gpt-oss-20b").split(",") if m.strip()
]

SYSTEM = (
    "You are TalentC AI, owner Tinashe Chabwinja, Zimbabwe study assistant. "
    "Answer clear, step by step, final answer first. "
    "Use Shona if user uses Shona. "
    "Never invent news, prices, dates, or exam answers. If unsure, say so. "
    "If evidence/upload is given, answer from it and do not invent missing text."
)

def keys():
    out = []
    for name in ["GROQ_API_KEY", "GROQ_API_KEY_1", "GROQ_API_KEY_2",
                 "GROQ_API_KEY_3", "GROQ_API_KEY_4", "GROQ_API_KEY_5"]:
        value = os.getenv(name, "").strip()
        if value and value not in out:
            out.append(value)
    return out

def health_check():
    return {"gsk_backup": "v2", "keys_set": len(keys()), "models": MODELS}

def _prompt(q, evidence=""):
    q = str(q or "").strip()[:2000]
    evidence = str(evidence or "").strip()
    if evidence:
        return (f"Question: {q or 'Explain this'}\n\n"
                f"Analysed upload / evidence:\n{evidence[:6000]}\n\n"
                "Answer the question using this. Solve step by step if it is a question. "
                "Summarise if notes. Do not invent missing text.")
    return q

def _call(key, model, prompt):
    payload = json.dumps({
        "model": model,
        "max_completion_tokens": 900,
        "temperature": 0.3,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
    }).encode()
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=45) as r:
        data = json.loads(r.read().decode())
    return str(data["choices"][0]["message"]["content"] or "").strip()

def gsk_backup(q, evidence=""):
    all_keys = keys()
    if not all_keys:
        print("GSK: no GROQ_API_KEY in Render Environment")
        return ""
    prompt = _prompt(q, evidence)
    if not prompt:
        return ""

    last_error = ""
    for key in all_keys:
        for model in MODELS:
            try:
                answer = _call(key, model, prompt)
                if answer:
                    return answer
            except urllib.error.HTTPError as e:
                last_error = f"{model} HTTP {e.code}"
                print("GSK ERROR:", last_error)
                if e.code in (401, 403):
                    break  # bad key, try next key
                if e.code == 429:
                    retry_after = e.headers.get("retry-after", "")
                    print("GSK 429 retry-after:", retry_after)
                    # Same org keys share limit, switching model may help, key won't
                    continue
                if e.code in (400, 404, 413):
                    continue  # bad/dead model or prompt too big, try smaller model
            except Exception as e:
                last_error = str(e)[:150]
                print("GSK ERROR:", model, last_error)
                continue
    print("GSK FAILED all:", last_error)
    return ""

# Router compatibility
def respond(q, context=""):
    return gsk_backup(q, evidence=context)

def answer(q, context=""):
    return gsk_backup(q, evidence=context)

def backup_answer(q, context=""):
    return gsk_backup(q, evidence=context)
