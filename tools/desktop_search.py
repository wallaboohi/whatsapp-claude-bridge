"""חיפוש מהיר בכל קבצי המחשב (Desktop Search Engine):
- מנסה תחילה חיפוש מיידי (0.01 שנ') דרך Everything CLI (es.exe)
- במקרה ש-Everything לא פעיל, מפעיל מנוע חיפוש מקומי מהיר על תיקיות שולחן העבודה, הורדות, מסמכים והגשר
"""
import json
import os
import shutil
import subprocess
import sys
from typing import Any, Dict, List

ES_EXE = r"<<YB_HOME_BS1>>\tools\bin\es.exe"

def search_files(query: str, limit: int = 15) -> Dict[str, Any]:
    """חיפוש קבצים במחשב לפי שם או סיומת."""
    clean_query = query.strip()
    if not clean_query:
        return {"error": "שאילתה ריקה"}
        
    # 1. ניסיון הרצה דרך es.exe
    if os.path.exists(ES_EXE):
        cmd = [ES_EXE, "-n", str(int(limit)), clean_query]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=5)
            if r.returncode == 0 and r.stdout.strip():
                lines = [l.strip() for l in r.stdout.splitlines() if l.strip()]
                results = []
                for p in lines[:limit]:
                    try:
                        sz = os.path.getsize(p) if os.path.exists(p) else 0
                    except OSError:
                        sz = 0
                    results.append({"path": p, "name": os.path.basename(p), "size_bytes": sz})
                return {"engine": "Everything_IPC", "count": len(results), "results": results}
        except Exception:
            pass
            
    # 2. גיבוי: חיפוש מקומי בתיקיות המרכזיות של המשתמש
    search_dirs = [
        os.path.expanduser("~/Desktop"),
        os.path.expanduser("~/Documents"),
        os.path.expanduser("~/Downloads"),
        r"<<YB_HOME_BS1>>\whatsapp-mcp"
    ]
    words = clean_query.lower().split()
    matched = []
    
    for base in search_dirs:
        if not os.path.exists(base):
            continue
        for root, _, files in os.walk(base):
            if "node_modules" in root or ".git" in root or ".pytest_tmp" in root:
                continue
            for f in files:
                fl = f.lower()
                if all(w in fl for w in words):
                    fp = os.path.join(root, f)
                    try:
                        sz = os.path.getsize(fp)
                    except OSError:
                        sz = 0
                    matched.append({"path": fp, "name": f, "size_bytes": sz})
                    if len(matched) >= limit:
                        break
            if len(matched) >= limit:
                break
        if len(matched) >= limit:
            break
            
    return {"engine": "Fast_Local_Walk", "count": len(matched), "results": matched}

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/desktop_search.py <query> [limit]")
        sys.exit(1)
    lim = int(sys.argv[2]) if len(sys.argv) > 2 else 15
    print(json.dumps(search_files(sys.argv[1], lim), ensure_ascii=False, indent=2))
