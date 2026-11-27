"""סוכן מיטוב הקשר, המלצת כלים פרואקטיבית ודירוג ביצועים (Context Optimizer & Tool Concierge):
- סורק את כוונת המשתמש ומציע פרואקטיבית את הכלים המתאימים ביותר מארגז הכלים (כדי ששום כלי לא יישכח).
- מנטר את בריאות ואיכות ההקשר המוזרק (גודל טוקנים, רלוונטיות, קבצים ישנים).
- מחלק ציון איכות (0-100) למיטוב ההקשר ומציג דוח כלים שטרם נוצלו.
"""
import glob
import json
import os
import re
import sys
import time
from typing import Any, Dict, List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLBOX_JSON = os.path.join(ROOT, "tools", "toolbox.json")
INDEX_DIR = os.path.join(ROOT, "agent", "home", "index")
LOG_PATH = os.path.join(ROOT, "agent", "actions.log")

STOPWORDS = {
    'מה', 'של', 'את', 'זה', 'כל', 'עם', 'על', 'אל', 'לא', 'כן', 'לי', 'לו', 'לה', 'איך', 'מי',
    'יש', 'רק', 'עוד', 'אם', 'גם', 'שלי', 'שלו', 'שלה', 'אותו', 'אותה', 'אותי', 'אבל', 'כדי',
    'רוצה', 'צריך', 'אפשר', 'תעשה', 'תבדוק', 'בבקשה', 'הנה', 'כאן', 'שם', 'טוב', 'מאוד'
}

def _load_tools() -> List[Dict[str, Any]]:
    if not os.path.exists(TOOLBOX_JSON):
        return []
    try:
        data = json.load(open(TOOLBOX_JSON, encoding="utf-8"))
        return data.get("tools", [])
    except Exception:
        return []

def recommend_tools(query: str, top_k: int = 3) -> Dict[str, Any]:
    """מציע את הכלים הרלוונטיים ביותר מתוך ארגז הכלים של הגשר עבור בקשה או משימה נתונה.
    
    Args:
        query: תיאור המשימה או הפעולה שהמשתמש רוצה לבצע
        top_k: מספר הכלים המובילים להמלצה
    """
    tools = _load_tools()
    if not tools:
        return {"recommendations": []}
        
    raw_words = [w.lower() for w in re.findall(r"[\w\u0590-\u05fe]+", query) if len(w) > 1 and w.lower() not in STOPWORDS]
    if not raw_words:
        return {"recommendations": []}
        
    expanded = set(raw_words)
    for w in raw_words:
        if len(w) > 3 and w[0] in ('ה', 'ב', 'ל', 'מ', 'כ', 'ש', 'ו', 'ת'):
            expanded.add(w[1:])
            
    scored = []
    for t in tools:
        score = 0
        kw_list = set(re.findall(r"[\w\u0590-\u05fe]+", str(t.get('kw', '')).lower()))
        he_list = set(re.findall(r"[\w\u0590-\u05fe]+", str(t.get('he', '')).lower()))
        id_str = t.get('id', '').lower()
        blob_words = set(re.findall(r"[\w\u0590-\u05fe]+", f"{t.get('why', '')} {t.get('use', '')}".lower()))
        
        for w in expanded:
            if w in kw_list:
                score += 25
            if w in he_list:
                score += 20
            if w == id_str or w in id_str:
                score += 30
            if w in blob_words:
                score += 5
                
        if score >= 15:
            scored.append({
                "id": t.get("id"),
                "name_he": t.get("he"),
                "why": t.get("why"),
                "use_example": t.get("use"),
                "score": score
            })
            
    scored.sort(key=lambda x: x["score"], reverse=True)
    top_matches = scored[:top_k]
    
    tips = []
    for m in top_matches:
        tips.append(f"💡 כלי ייעודי: [{m['name_he']}] (`{m['id']}`) - {m['why']}\n   הפעלה: `{m['use_example']}`")
        
    return {
        "query": query,
        "count": len(top_matches),
        "recommendations": top_matches,
        "formatted_advice": "\n".join(tips) if tips else ""
    }

def audit_context_health() -> Dict[str, Any]:
    """בדיקת בריאות ואיכות ההקשר המוזרק של הגשר וחלוקת ציון איכות."""
    health_score = 100
    issues = []
    stats = {}
    
    if os.path.exists(INDEX_DIR):
        md_files = glob.glob(os.path.join(INDEX_DIR, "*.md"))
        total_chars = 0
        now = time.time()
        for f in md_files:
            try:
                sz = os.path.getsize(f)
                total_chars += sz
                age_hours = (now - os.path.getmtime(f)) / 3600
                stats[os.path.basename(f)] = {"size_bytes": sz, "age_hours": round(age_hours, 1)}
                if age_hours > 24:
                    issues.append(f"אינדקס {os.path.basename(f)} לא עודכן מעל 24 שעות")
                    health_score -= 5
            except OSError:
                pass
        
        approx_tokens = total_chars // 3
        stats["total_approx_tokens"] = approx_tokens
        if approx_tokens > 150000:
            issues.append(f"גודל ההקשר הכולל באינדקסים גבוה ({approx_tokens} טוקנים משוערים)")
            health_score -= 10
    else:
        issues.append("תיקיית אינדקסי ההקשר agent/home/index/ חסרה")
        health_score -= 30

    health_score = max(0, min(100, health_score))
    return {
        "health_score": health_score,
        "grade": "מעולה (A)" if health_score >= 90 else "טוב (B)" if health_score >= 75 else "דורש רענון (C)",
        "stats": stats,
        "issues": issues,
        "recommendation": "ההקשר בריא ורענן" if not issues else "מומלץ להריץ עדכון אינדקסים או לנקות קבצים ישנים"
    }

def unused_tools_report(limit: int = 8) -> Dict[str, Any]:
    """דוח כלים חזקים בארגז הכלים שטרם נוצלו לאחרונה, כדי להזכיר ליקיר מה קיים."""
    tools = _load_tools()
    recent_actions = ""
    if os.path.exists(LOG_PATH):
        try:
            with open(LOG_PATH, "r", encoding="utf-8", errors="ignore") as f:
                recent_actions = f.read()[-50000:].lower()
        except Exception:
            pass
            
    unused = []
    for t in tools:
        tid = t.get("id", "").lower()
        if tid and tid not in recent_actions:
            unused.append({
                "id": t.get("id"),
                "he": t.get("he"),
                "why": t.get("why"),
                "use": t.get("use")
            })
            
    return {
        "total_registered_tools": len(tools),
        "unused_count": len(unused),
        "sample_unused": unused[:limit]
    }

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/context_optimizer.py recommend <task_description> | health | unused")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd == "recommend" and len(sys.argv) > 2:
        print(json.dumps(recommend_tools(" ".join(sys.argv[2:])), ensure_ascii=False, indent=2))
    elif cmd == "health":
        print(json.dumps(audit_context_health(), ensure_ascii=False, indent=2))
    elif cmd == "unused":
        print(json.dumps(unused_tools_report(), ensure_ascii=False, indent=2))
