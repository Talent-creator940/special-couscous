# TalentC Premium Vision
import json

def model_answer(q, a):
    return a

def rows(brain):
    out = []
    for value in brain.all_data().values():
        if not isinstance(value, dict):
            continue
        question = value.get("q", "")
        answer = value.get("answer", "")
        if value.get("score", 0) >= 0 and len(answer) > 20 and question:
            out.append({
                "prompt": question,
                "answer": answer,
                "source": value.get("source", "talentc"),
            })
    return out

def export_dataset(brain):
    data = rows(brain)
    preview = json.dumps(data[:5], indent=1)[:1500]
    return f"TalentC Premium Vision dataset: {len(data)} rows\n{preview}"