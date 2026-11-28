"""Real-time learning of names and nicknames (owner 28.11: "חשוב מאד שמערכת הזהויות תתעדכן בזמן אמת מהודעות מאנשי קשר, מהכל, משיחות
מוקלטות ושיחות חולין ... ההקשר תמיד ישלף של כינוי וזהויות וימצא את מקומו להרחבת הכינויים לכל אחד").

Every few minutes (the agent's identity_legend_loop) the new material of the bridge is read once:
  - WhatsApp messages (messages.db): in a private chat the other side is known, so how the owner addresses them ("היי ריפוש",
    "ריפוש, מה קורה") and how they introduce themselves ("זה רפי", "מדבר מוטי") are evidence of a name for THAT person;
  - call recordings with a transcript (phone.db recordings: the phone number is known) and voice notes (agent.db transcripts: the
    sender is known): the greeting at the start ("הלו מוטי", "היי ריפוש") and the self introduction;
  - the owner's own words that name one person several ways (identity.learn_text: "a \\ b \\ c", "הכינוי של X הוא Y") — learned at once.
Evidence is counted per (person, name). A name joins the person only when it repeats (one word: 3 times, two+ words: twice) and was never
seen for another person (then it is a generic word like "מאמי" / "אחי" and is blocked for good). What is learned goes to
identity_learned.json (kept forever) and straight into the legend (identity_aliases.json), so lookups see it at once.

    python tools/identity_learn.py run        process everything new since the last run -> JSON summary (learned, candidates, blocked)
    python tools/identity_learn.py status     the candidates waiting for more evidence
"""
import datetime as dt
import json
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import identity as I  # noqa: E402

ROOT = I.ROOT
STATE = os.path.join(ROOT, "agent", "identity_learn_state.json")
MSG_DB = os.path.join(I.WA_STORE, "messages.db")

HEB = r"[א-ת][א-ת'\"׳״]{1,14}"
NAME = rf"({HEB}(?:\s{HEB})?)"
GREET = r"(?:היי|הי|אהלן|אהלן אהלן|הלו|שלום|בוקר טוב|צהריים טובים|ערב טוב|לילה טוב|מה נשמע|מה קורה|מה המצב|מה שלומך|מה העניינים|מזל טוב|אוהב אותך|אוהבת אותך|יאללה|נו)"
RE_GREET = re.compile(rf"^\s*{GREET}\s*,?\s+{NAME}\s*(?:[,!?.:]|$)")
RE_LEAD = re.compile(rf"^\s*{NAME}\s*[,!]\s+\S")
# "זה X" is any sentence ("זה אומרת שיש..." taught "אומרת שיש" live 28.11): only "מדבר / מדברת / כאן" + ONE word
RE_SELF = re.compile(rf"^\s*(?:(?:היי|הי|שלום|הלו)\s*,?\s*)?(?:מדבר|מדברת|כאן)\s+({HEB})\s*(?:[,.!]|$|\s)")
# words that address anyone (or are not names at all): never learned as a person's name
GENERIC = set("""
מאמי מותק נשמה חיים אחי אחותי אח אחות גבר אלוף מלך מלכה בוס חבר חברה חברים יקירי יקירה יקר יקרה מתוקה מתוק חמודה חמוד ילדה ילד
ילדים אבא אמא אבאל'ה אמאל'ה סבא סבתא דוד דודה בייבי בובה כפרה כפרה עליך לב יפה יפה שלי נסיך נסיכה גבר גבר שלי אהובה אהוב אהובי
טוב בסדר כן לא אוקי תודה רגע מה איפה מתי למה איך עכשיו מחר היום אתמול אני אתה את הוא היא אנחנו אתם הם זה זאת יש אין הכל הכול
שבת שלום ערב בוקר לילה צהריים מזל סבבה יופי מעולה אחלה וואלה בדיוק נכון ממש רק גם עוד שוב פה שם כאן הנה בבקשה סליחה בהצלחה
אדוני גברתי מר גברת עו"ד דוקטור ד"ר רב הרב מנהל מנהלת צוות כולם חבר'ה חברים יאללה נו אוקיי הלו היי שלום
""".split())


def _state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(st):
    json.dump(st, open(STATE, "w", encoding="utf-8"), ensure_ascii=False)


def _people_index(people):
    by = {}
    for i, p in enumerate(people):
        for ph in p.get("phones") or []:
            by[I._tail(ph)] = i
        for lid in p.get("lids") or []:
            by["lid:" + lid] = i
    return by


def _person_of(by, key):
    key = str(key or "")
    d = I._digits(key)
    if not d:
        return None
    if key.endswith("@lid"):
        return by.get("lid:" + d)
    return by.get(I._tail(d)) if len(d) >= 9 else by.get("lid:" + d)


def candidates_of(text, outgoing):
    """Names in one text: outgoing (the owner speaking to the person) -> how he addresses them; incoming -> how they introduce themselves."""
    t = (text or "").strip().splitlines()[0] if (text or "").strip() else ""
    found = []
    pats = (RE_GREET, RE_LEAD) if outgoing else (RE_SELF,)
    for rx in pats:
        m = rx.search(t)
        if m:
            found.append(m.group(1))
    out = []
    for n in found:
        n = I._norm_alias(n)
        words = n.split()
        if not n or n in GENERIC or any(w in GENERIC for w in words[:1]):
            continue
        if len(words) == 2 and (words[1] in GENERIC or words[1].startswith("ה")):  # "מאיר היקר", "סילבי החמודה" -> the name only
            n = words[0]
            if n in GENERIC:
                continue
        out.append(n)
    return out


def name_like(alias, person, lexicon):
    """Live 28.11: "תודה על ההסבר" gave "על ההסבר", "מגניב", "עם" — a word is a name only when it is a name somewhere in the legend
    (any person's name holds it as a word) or a pet form of THIS person's name (shares the first 2-3 letters: ריף -> ריפוש, דוד -> דודו)."""
    words = alias.split()
    if not all(w in lexicon or any(_pet(w, x) for a in person.get("aliases") or [] for x in a.split()) for w in words[:1]):
        return False
    return len(words) == 1 or all(w in lexicon for w in words)


def _pet(w, base):
    w, base = w.strip("'\"׳״"), base.strip("'\"׳״")
    if len(base) < 2 or len(w) < 2 or not re.fullmatch(r"[א-ת]+", w + base):
        return False
    k = 3 if len(base) >= 4 else 2
    base_root = base[:k].replace("ף", "פ").replace("ך", "כ").replace("ם", "מ").replace("ן", "נ").replace("ץ", "צ")
    return w.replace("ף", "פ").replace("ך", "כ").replace("ם", "מ").replace("ן", "נ").replace("ץ", "צ").startswith(base_root) and w != base


def _evidence(st, person, alias, src, ref):
    ev = st.setdefault("ev", {})
    seen_for = st.setdefault("seen_for", {})
    owners = set(seen_for.get(alias, []))
    owners.add(person["name"])
    seen_for[alias] = sorted(owners)[:5]
    e = ev.setdefault(alias + "|" + person["name"], {"alias": alias, "person": person["name"], "phones": person.get("phones") or [],
                                                     "lids": person.get("lids") or [], "n": 0, "refs": [], "src": []})
    if ref in e["refs"]:
        return
    e["n"] += 1
    e["refs"] = (e["refs"] + [ref])[-5:]
    if src not in e["src"]:
        e["src"].append(src)


def _promote(st, people):
    """Repeated, unambiguous evidence -> learned. Returns [(alias, person)]."""
    done = []
    blocked = set(st.get("blocked", []))
    for k, e in list(st.get("ev", {}).items()):
        alias = e["alias"]
        if alias in blocked:
            st["ev"].pop(k, None)
            continue
        if len(st.get("seen_for", {}).get(alias, [])) > 1:  # used for two different people: a generic word
            blocked.add(alias)
            st["ev"].pop(k, None)
            continue
        need = 2 if len(alias.split()) > 1 else 3
        if e["n"] < need:
            continue
        person = next((p for p in people if p["name"] == e["person"]), None)
        if not person or alias in person.get("aliases", []):
            st["ev"].pop(k, None)
            continue
        target = person["phones"][0] if person.get("phones") else person["name"]
        I.alias_add(target, alias, source="context:" + ",".join(e["src"]))
        person.setdefault("aliases", []).append(alias)  # live: lookups see it before the next full rebuild
        done.append((alias, person["name"]))
        st["ev"].pop(k, None)
    st["blocked"] = sorted(blocked)[-2000:]
    return done


def _write_live(people):
    try:
        data = json.load(open(I.ALIASES, encoding="utf-8"))
    except (OSError, ValueError):
        return
    data["people"] = people
    json.dump(data, open(I.ALIASES, "w", encoding="utf-8"), ensure_ascii=False)


def run():
    st = _state()
    people = I.legend_people()
    if not people:
        return {"note": "no legend yet: run identity.py rebuild first"}
    by = _people_index(people)
    lexicon = {w for p in people for a in p.get("aliases") or [] for w in a.split() if len(w) > 1 and w not in GENERIC}
    owner = I._owner_tails()
    explicit = []
    counts = {"messages": 0, "calls": 0, "voice": 0}
    # 1. WhatsApp messages
    try:
        with I._ro(MSG_DB) as m:
            last = st.get("msg") or 0  # first run: the whole history (owner 28.11: every name ready now)
            if True:
                for rowid, chat, sender, mine, content in m.execute(
                        "SELECT rowid, chat_jid, sender, is_from_me, content FROM messages WHERE rowid > ? ORDER BY rowid LIMIT 5000", (int(last),)):
                    st["msg"] = rowid
                    counts["messages"] += 1
                    text = content or ""
                    if not text or text.startswith(("🤖", "📬", "🪪")):
                        continue
                    private = chat.endswith(("@s.whatsapp.net", "@lid"))
                    if private:
                        pi = _person_of(by, chat)
                        if pi is not None and not (owner & {I._tail(x) for x in people[pi].get("phones") or []}):
                            for n in candidates_of(text, bool(mine)):
                                if name_like(n, people[pi], lexicon):
                                    _evidence(st, people[pi], n, "ווצאפ", f"m{rowid}")
                    elif not mine and sender:  # a group: how a member introduces themselves
                        pi = _person_of(by, sender)
                        if pi is not None:
                            for n in candidates_of(text, False):
                                if name_like(n, people[pi], lexicon):
                                    _evidence(st, people[pi], n, "קבוצה", f"m{rowid}")
                    if mine and re.search(r"[\\/|=]|כינוי|מכונה|נקרא|קוראים ל", text):
                        explicit += [r for r in I.learn_text(text, source="owner") if r.get("added")]
    except sqlite3.Error as e:
        st["error_msg"] = str(e)[:100]
    # 2. call recordings with a transcript (the phone number is known)
    if os.path.exists(I.PHONE_DB):
        try:
            with I._ro(I.PHONE_DB) as c:
                last = st.get("rec") or 0
                if True:
                    for rid, phone, text in c.execute("SELECT id, phone, transcript FROM recordings WHERE id > ? AND status='done' "
                                                      "AND transcript IS NOT NULL ORDER BY id", (int(last),)):
                        st["rec"] = rid
                        counts["calls"] += 1
                        pi = _person_of(by, phone)
                        if pi is None:
                            continue
                        head = " ".join((text or "").split()[:12])
                        for n in candidates_of(head, True) + candidates_of(head, False):
                            if name_like(n, people[pi], lexicon):
                                _evidence(st, people[pi], n, "שיחה מוקלטת", f"r{rid}")
        except sqlite3.Error as e:
            st["error_rec"] = str(e)[:100]
    # 3. voice notes (agent.db transcripts: the sender is known)
    try:
        with I._ro(I.AGENT_DB) as a:
            last = st.get("voice") or 0
            if True:
                for rowid, chat, sender, text in a.execute("SELECT rowid, chat_jid, sender, text FROM transcripts WHERE rowid > ? ORDER BY rowid",
                                                           (int(last),)):
                    st["voice"] = rowid
                    counts["voice"] += 1
                    pi = _person_of(by, sender) if sender else _person_of(by, chat)
                    if pi is None:
                        continue
                    for n in candidates_of(" ".join((text or "").split()[:12]), False):
                        if name_like(n, people[pi], lexicon):
                            _evidence(st, people[pi], n, "הודעה קולית", f"v{rowid}")
    except sqlite3.Error as e:
        st["error_voice"] = str(e)[:100]
    learned = _promote(st, people)
    if learned:
        _write_live(people)
    st["at"] = dt.datetime.now().isoformat(timespec="seconds")
    _save(st)
    return {"read": counts, "learned": [{"alias": a, "person": p} for a, p in learned],
            "explicit": explicit, "waiting": len(st.get("ev", {})), "blocked": len(st.get("blocked", []))}


def status():
    st = _state()
    return sorted(st.get("ev", {}).values(), key=lambda e: -e["n"])[:50]


if __name__ == "__main__":
    cmd = (sys.argv[1:] or ["run"])[0]
    if cmd == "run" and "--all" in sys.argv:  # catch up with the whole history in one go
        total = {"learned": [], "explicit": [], "read": 0}
        while True:
            r = run()
            total["learned"] += r.get("learned", [])
            total["explicit"] += r.get("explicit", [])
            n = sum((r.get("read") or {}).values())
            total["read"] += n
            if n < 100:
                break
        total.update(waiting=r.get("waiting"), blocked=r.get("blocked"))
        print(json.dumps(total, ensure_ascii=False))
    else:
        print(json.dumps(run() if cmd == "run" else status(), ensure_ascii=False, indent=None if cmd == "run" else 1))
