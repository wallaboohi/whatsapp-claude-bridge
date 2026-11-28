"""חיפוש ואיתור אנשי קשר מהנייד (Android Contacts Reverse Lookup via ADB)
סורק ומאתר אנשי קשר מתוך ספר הטלפונים של המכשיר המחובר:
- חיפוש שם לפי מספר טלפון (זיהוי שיחות / הודעות לא מוכרות)
- חיפוש מספר טלפון לפי שם (כולל התאמה מטושטשת Fuzzy Match)
- מטמון מקומי מהיר ב-agent/contacts_cache.json לביצועים מיידיים (0.01 שנ')
"""
import json
import os
import re
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional

try:
    from rapidfuzz import fuzz, process
    HAS_RAPIDFUZZ = True
except ImportError:
    HAS_RAPIDFUZZ = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_FILE = os.path.join(ROOT, "agent", "contacts_cache.json")
CACHE_TTL_HOURS = 24

def _clean_phone(phone: str) -> str:
    """ניקוי מספר טלפון לספרות בלבד, טיפול בקידומת בינלאומית."""
    digits = re.sub(r"\D", "", str(phone))
    if digits.startswith("972"):
        digits = "0" + digits[3:]
    return digits

def sync_contacts(force: bool = False) -> List[Dict[str, str]]:
    """שאיבת כל אנשי הקשר מהטלפון דרך ADB ושמירה במטמון מקומי."""
    now = time.time()
    if not force and os.path.exists(CACHE_FILE):
        try:
            mtime = os.path.getmtime(CACHE_FILE)
            if (now - mtime) / 3600 < CACHE_TTL_HOURS:
                with open(CACHE_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass

    cmd = ["adb", "shell", "content", "query", "--uri", "content://contacts/phones", "--projection", "display_name:number"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=20)
        if r.returncode != 0:
            # אם נכשל, ננסה להחזיר מטמון ישן אם קיים
            if os.path.exists(CACHE_FILE):
                with open(CACHE_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            return []

        contacts = []
        seen = set()
        for line in r.stdout.splitlines():
            line = line.strip()
            # פורמט ADB: Row: X display_name=..., number=...
            m = re.search(r"display_name=(.+?),\s*number=(.+)$", line)
            if m:
                name = m.group(1).strip()
                raw_number = m.group(2).strip()
                clean_num = _clean_phone(raw_number)
                key = (name, clean_num)
                if key not in seen:
                    seen.add(key)
                    contacts.append({
                        "name": name,
                        "raw_number": raw_number,
                        "phone": clean_num
                    })

        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(contacts, f, ensure_ascii=False, indent=2)

        return contacts
    except Exception as e:
        if os.path.exists(CACHE_FILE):
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        return []

def search_contacts(query: str, limit: int = 5) -> Dict[str, Any]:
    """חיפוש איש קשר לפי שם או מספר טלפון."""
    clean_q = query.strip()
    if not clean_q:
        return {"error": "שאילתה ריקה"}

    contacts = sync_contacts(force=False)
    if not contacts:
        return {"error": "לא ניתן לשאוב אנשי קשר מהטלפון (ודא ש-ADB מחובר)", "results": []}

    digits_q = _clean_phone(clean_q)
    matches = []

    # 1. חיפוש לפי מספר טלפון (אם השאילתה מכילה ספרות רבות)
    if len(digits_q) >= 4:
        for c in contacts:
            c_phone = c.get("phone", "")
            if digits_q in c_phone or c_phone.endswith(digits_q):
                matches.append({"name": c["name"], "phone": c["raw_number"], "clean_phone": c_phone, "match_type": "phone"})
        if matches:
            return {"query": clean_q, "total_contacts": len(contacts), "count": len(matches[:limit]), "results": matches[:limit]}

    # 2. חיפוש טקסטואלי רגיל
    q_lower = clean_q.lower()
    for c in contacts:
        name_lower = c["name"].lower()
        if q_lower in name_lower:
            matches.append({"name": c["name"], "phone": c["raw_number"], "clean_phone": c["phone"], "match_type": "exact_name"})

    # 3. חיפוש מטושטש (Fuzzy) אם אין התאמות מדויקות
    if not matches and HAS_RAPIDFUZZ and len(clean_q) >= 2:
        names = [c["name"] for c in contacts]
        best = process.extract(clean_q, names, scorer=fuzz.token_set_ratio, limit=limit)
        for name_match, score, _ in best:
            if score >= 55:
                for c in contacts:
                    if c["name"] == name_match:
                        matches.append({"name": c["name"], "phone": c["raw_number"], "clean_phone": c["phone"], "match_type": f"fuzzy_{score}%"})
                        break

    return {
        "query": clean_q,
        "total_contacts": len(contacts),
        "count": len(matches[:limit]),
        "results": matches[:limit]
    }

def reverse_lookup(phone: str) -> Dict[str, Any]:
    """זיהוי שם מתוך מספר טלפון."""
    return search_contacts(phone, limit=3)

def _google_phone_lookup(phone: str) -> Dict[str, Any]:
    """חיפוש מספר טלפון לא מזוהה ב-Google דרך Playwright (ללא חיבור לממשק חיצוני)."""
    try:
        import asyncio
        from playwright.async_api import async_playwright
        import urllib.parse
        import re as _re

        clean = re.sub(r"[\s\-\(\)]", "", phone)
        intl_fmt = f"0{clean[3:]}" if clean.startswith("972") else clean

        query = urllib.parse.quote(f"{intl_fmt} מי מתקשר")
        search_url = f"https://www.google.com/search?q={query}&hl=he"

        async def _search():
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--ignore-certificate-errors"])
                ctx = await browser.new_context(
                    locale="he-IL",
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
                    ignore_https_errors=True
                )
                await ctx.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                pg = await ctx.new_page()
                await pg.goto(search_url, timeout=20000)
                await pg.wait_for_load_state("domcontentloaded", timeout=10000)
                await pg.wait_for_timeout(1500)
                text = await pg.inner_text("body")
                await browser.close()
                return text

        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as pool:
                    result_text = pool.submit(asyncio.run, _search()).result(timeout=30)
            else:
                result_text = loop.run_until_complete(_search())
        except Exception:
            result_text = asyncio.run(_search())

        # חילוץ תוצאות רלוונטיות - סינון שורות ניווט ומטא
        SKIP_PATTERNS = [
            "כניסה", "דילוג לתוכן", "נגישות", "שופינג", "תמונות", "חדשות",
            "כלים", "AI", "מצב", "Rewards", "Web Mode", "הכול",
            "https://www.google.com/search", "https://www.bing.com",
            "פרסומת", "ממומן", "דלג", "משוב"
        ]
        lines = []
        for l in result_text.splitlines():
            l = l.strip()
            if len(l) < 8:
                continue
            if any(sk in l for sk in SKIP_PATTERNS):
                continue
            lines.append(l)
        
        # נעדיף שורות שמכילות את המספר או מילים רלוונטיות
        relevant = []
        for ln in lines:
            lnl = ln.lower()
            if any(w in ln for w in [intl_fmt, clean, "מתקשר", "חברה", "שם", "עסק", "שירות", "ספאם", "שיווק", "פרטי", "מוסד"]):
                relevant.append(ln)
        
        summary = "\n".join(relevant[:8]) if relevant else "\n".join(lines[:10])
        
        return {
            "source": "google_search",
            "phone": intl_fmt,
            "summary": summary[:600],
            "note": "חיפוש Google – אין ודאות מלאה. זהו המידע הגלוי ברשת."
        }
    except Exception as e:
        return {"source": "google_search", "error": str(e)}


def reverse_lookup_extended(phone: str) -> Dict[str, Any]:
    """זיהוי שם ופרטים מתוך מספר טלפון:
    שכבה 1 – אנשי קשר של הנייד (מיידי, מהמטמון).
    שכבה 2 – חיפוש Google (Playwright) אם לא נמצא באנשי הקשר.
    """
    # שכבה 1: מהנייד
    local = search_contacts(phone, limit=3)
    if local.get("count", 0) > 0:
        return {
            "found": True,
            "source": "local_contacts",
            "phone": phone,
            "results": local["results"],
            "total_contacts": local.get("total_contacts", 0)
        }
    
    # שכבה 2: Google
    google_result = _google_phone_lookup(phone)
    return {
        "found": False,
        "source": "google_fallback",
        "phone": phone,
        "local_contacts_checked": local.get("total_contacts", 0),
        "google_summary": google_result.get("summary", ""),
        "note": google_result.get("note", ""),
        "error": google_result.get("error")
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/phone_contacts.py search <query> | reverse <phone> | lookup <phone> | sync")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd == "sync":
        c = sync_contacts(force=True)
        print(f"סונכרנו {len(c)} אנשי קשר למטמון המקומי.")
    elif cmd in ("search", "find") and len(sys.argv) > 2:
        print(json.dumps(search_contacts(" ".join(sys.argv[2:])), ensure_ascii=False, indent=2))
    elif cmd in ("reverse",) and len(sys.argv) > 2:
        print(json.dumps(reverse_lookup(sys.argv[2]), ensure_ascii=False, indent=2))
    elif cmd in ("lookup", "extended") and len(sys.argv) > 2:
        print(json.dumps(reverse_lookup_extended(sys.argv[2]), ensure_ascii=False, indent=2))
