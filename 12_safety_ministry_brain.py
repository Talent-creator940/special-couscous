# TalentC Premium Vision

BLOCK = [
    "make bomb",
    "make poison",
    "hack password",
    "steal exam",
    "exam leak",
    "make gun",
]

def check(q):
    text = str(q or "").lower()
    if any(word in text for word in BLOCK):
        return "I cannot help with that. Ask safe school, farming, business, or tech questions."
    return ""

def report(brain, cache):
    return (
        brain.brain_stats() + "\n"
        + cache.cache_stats() + "\n"
        + "Safety: ON\n"
        + "TalentC Premium Vision\n"
        + "Owner: Tinashe Chabwinja"
    )