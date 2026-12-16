# TalentC Premium Vision
import os, requests

MODELS = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "openai/gpt-oss-20b",
]

SYSTEM = (
    "You are TalentC AI Premium Vision, owner Tinashe Chabwinja. "
    "Answer clear and step by step. Use Shona if user uses Shona. "
    "Never invent news, prices, or dates. If unsure, say so."
)

def keys():
    out = []
    for name in ["GROQ_API_KEY", "GROQ_API_KEY_1", "GROQ_API_KEY_2", "GROQ_API_KEY_3", "GROQ_API_KEY_4", "GROQ_API_KEY_5"]:
        value = os.getenv(name, "").strip()
        if value and value not in out:
            out.append(value)
    return out

def gsk_backup(q, evidence=""):
    if not keys():
        return "Set GROQ_API_KEY_1 on Render Environment."
    if evidence:
        prompt = f"Question: {q}\n\nEvidence:\n{evidence[:3000]}\n\nAnswer using the evidence. Do not add invented facts."
    else:
        prompt = str(q)[:2000]

    for key in keys():
        for model in MODELS:
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": "Bearer " + key},
                    timeout=45,
                    json={
                        "model": model,
                        "max_tokens": 700,
                        "temperature": 0.4,
                        "messages": [
                            {"role": "system", "content": SYSTEM},
                            {"role": "user", "content": prompt},
                        ],
                    },
                )
                if r.ok:
                    answer = r.json()["choices"][0]["message"]["content"].strip()
                    if answer:
                        return answer
                if r.status_code in (401, 403):
                    break
            except Exception:
                continue
    return "AI backup busy. Try again in 1 minute. Cached answers still work."