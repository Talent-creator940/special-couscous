# TalentC Premium Vision

def route(q, B):
    q = str(q or "").strip()
    l = q.lower()

    blocked = B["safety"].check(q)
    if blocked:
        return blocked, "12-safety"

    if l in ("hi", "hello", "mhoro"):
        return "Mhoro! TalentC Premium Vision. Type menu", "9-router"
    if l == "menu":
        return (
            "music: Holy Ten\npredict: 10,12,15,19\nrobot: pick maize\n"
            "teach: fractions\nafrica: Great Zimbabwe\nweather Harare\n"
            "news Zimbabwe\nstats\ndataset\nreport\nowner\nversion\n"
            "Tap + for picture/PDF, tap mic for voice"
        ), "9-router"
    if l in ("owner", "version"):
        return "TalentC Premium Vision\nOwner: Tinashe Chabwinja", "9-router"
    if l.startswith("music:"):
        return B["music"].music_brain(q[6:].strip()), "6-music"
    if l.startswith("africa:"):
        return B["music"].africa_ai(q[7:].strip(), B["backup"]), "6-africa"
    if l.startswith("predict"):
        return B["predict"].predict_brain(q), "8-predictive"
    if l.startswith("robot:"):
        return B["predict"].robot_brain(q[6:].strip(), B["backup"]), "8-robotics"
    if l.startswith("teach:"):
        return B["scraper"].teach(q[6:].strip(), B["backup"]), "11-teacher"
    if l.startswith("scrape:"):
        return B["scraper"].scrape(q[7:].strip()), "11-scraper"
    if l.startswith("notes:"):
        return B["analysing"].analyse_notes(q[6:]), "2-vision"
    if l == "stats":
        return B["brain"].brain_stats(), "3-online"
    if l == "dataset":
        return B["dataset"].export_dataset(B["brain"]), "7-dataset"
    if l == "report":
        return B["safety"].report(B["brain"], B["cache"]), "12-safety"

    fresh = ("weather" in l) or ("news" in l)
    if not fresh:
        fast = B["cache"].cache_get(q)
        if fast:
            return fast, "10-cache"
        cached = B["brain"].brain_get(q)
        if cached:
            B["cache"].cache_put(q, cached)
            return cached, "3-memory"

    evidence = B["responding"].responding_evidence(q)
    checked = B["verifier"].verification_bot(q, evidence)
    if checked.get("ok"):
        if not fresh:
            B["brain"].brain_learn(q, checked["answer"], "verified")
            B["cache"].cache_put(q, checked["answer"])
        return checked["answer"], "1+4-verified"

    answer = B["backup"].gsk_backup(q, evidence)
    if answer and "busy" not in answer and "Set GROQ" not in answer and not fresh:
        B["brain"].brain_learn(q, answer, "gsk")
        B["cache"].cache_put(q, answer)
    return answer, "5-gsk-backup"