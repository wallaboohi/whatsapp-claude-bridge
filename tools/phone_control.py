"""שליטה מלאה במכשיר הטלפון הנייד (Android Full Control via ADB) ללא מגבלות:
- לחיצות, גלילה ומחוות (tap, swipe, scroll)
- הקלדה והזנת טקסט (כולל עברית דרך קליפבורד / broadcast)
- מקשי מערכת וניווט (HOME, BACK, RECENT, POWER, VOL_UP, VOL_DOWN, ENTER)
- שאיבת אלמנטים מהמסך ולחיצה לפי טקסט (ui_dump, click_text)
- פתיחת וסגירת אפליקציות לפי שם / Package
- קריאה וכתיבה ללוח הגזירים (Clipboard)
- חיוג, מענה וניתוק שיחות
- שליטה בווליום ופנס
- העברת קבצים דו-כיוונית (push/pull)
"""
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import phone_sync
    DEVICE = phone_sync.DEVICE
    ADB_EXE = phone_sync.adb_exe()
    NO_WINDOW = phone_sync.NO_WINDOW
except Exception:
    DEVICE = "100.115.100.33:5555"
    ADB_EXE = "adb"
    NO_WINDOW = 0x08000000 if os.name == "nt" else 0

KEY_MAP = {
    "home": "3",
    "back": "4",
    "call": "5",
    "endcall": "6",
    "power": "26",
    "camera": "27",
    "volume_up": "24",
    "volume_down": "25",
    "mute": "164",
    "enter": "66",
    "del": "67",
    "delete": "67",
    "backspace": "67",
    "tab": "61",
    "space": "62",
    "recent": "187",
    "app_switch": "187",
    "menu": "82",
    "search": "84",
    "play_pause": "85",
    "wake": "224",
    "sleep": "223"
}

def _needs_screen(args) -> bool:
    s = " ".join(str(x) for x in args[:3])
    return bool(args) and args[0] == "shell" and bool(re.match(r"\s*(input|am start|uiautomator|screencap|monkey|cmd statusbar)", " ".join(str(x) for x in args[1:3])))


def adb_cmd(*args, timeout: int = 40) -> Tuple[int, str]:
    # owner 28.11: every action on the screen first makes sure the screen is on and unlocked (tools/phone_access.py)
    if _needs_screen(args) and os.environ.get("PHONE_NO_READY") != "1":
        try:
            import phone_access
            phone_access.ready()
        except Exception:
            pass
    cmd = [ADB_EXE]
    if DEVICE:
        cmd += ["-s", DEVICE]
    cmd += list(args)
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
        out = (r.stdout + r.stderr).decode("utf-8", "replace").strip()
        return r.returncode, out
    except Exception as e:
        return 1, f"ADB execution failed: {str(e)}"

def phone_tap(x: int, y: int) -> Dict[str, Any]:
    """לחיצה על נקודה ספציפית במסך הטלפון (X, Y)."""
    rc, out = adb_cmd("shell", "input", "tap", str(int(x)), str(int(y)))
    return {"success": rc == 0, "x": x, "y": y, "output": out}

def phone_swipe(x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300) -> Dict[str, Any]:
    """גלילה או משיכה בין שתי נקודות במסך."""
    rc, out = adb_cmd("shell", "input", "swipe", str(int(x1)), str(int(y1)), str(int(x2)), str(int(y2)), str(int(duration_ms)))
    return {"success": rc == 0, "from": [x1, y1], "to": [x2, y2], "duration_ms": duration_ms, "output": out}

def phone_key(key_name: str) -> Dict[str, Any]:
    """לחיצה על מקש מערכת או חומרה (home, back, recent, power, enter, volume_up/down)."""
    key_code = KEY_MAP.get(str(key_name).lower(), str(key_name))
    rc, out = adb_cmd("shell", "input", "keyevent", key_code)
    return {"success": rc == 0, "key": key_name, "key_code": key_code, "output": out}

def phone_clipboard_set(text: str) -> Dict[str, Any]:
    """העתקת טקסט ללוח הגזירים של הטלפון."""
    # ננסה שידור או שירות קליפבורד
    b64 = base64.b64encode(text.encode("utf-8")).decode("ascii")
    # ניסיון ראשון: דרך service call או cmd clipboard
    escaped = text.replace("'", "''")
    rc, out = adb_cmd("shell", f"cmd clipboard set-text '{escaped}'")
    if rc != 0:
        # ניסיון שידור ADBKeyBoard אם מותקנת
        rc, out = adb_cmd("shell", "am", "broadcast", "-a", "ADB_INPUT_B64", "--es", "msg", b64)
    return {"success": rc == 0, "length": len(text), "output": out}

def phone_type(text: str) -> Dict[str, Any]:
    """הקלדת טקסט בטלפון (תומך בעברית, רווחים ותווים מיוחדים)."""
    # אם זה ASCII נקי ללא רווחים ותווים מיוחדים
    if re.match(r"^[A-Za-z0-9_.\-]+$", text):
        rc, out = adb_cmd("shell", "input", "text", text)
        return {"success": rc == 0, "text": text, "method": "input_text"}
    
    # לעברית, רווחים ותווים מורכבים:
    # 1. ניסיון קליפבורד והדבקה (הכי אמין ומהיר)
    phone_clipboard_set(text)
    # מקש הדבקה KEYCODE_PASTE = 279
    rc, out = adb_cmd("shell", "input", "keyevent", "279")
    if rc != 0 or "error" in out.lower():
        # גיבוי: שליחת שידור למקלדת ADB
        b64 = base64.b64encode(text.encode("utf-8")).decode("ascii")
        rc, out = adb_cmd("shell", "am", "broadcast", "-a", "ADB_INPUT_B64", "--es", "msg", b64)
    return {"success": rc == 0, "text": text, "method": "clipboard_paste"}

def phone_ui_dump() -> Dict[str, Any]:
    """שאיבת עץ הרכיבים של המסך הנוכחי (UI Hierarchy) כולל כל הכפתורים והטקסטים ומיקומם."""
    tmp_on_phone = "/sdcard/window_dump.xml"
    rc, out = adb_cmd("shell", "uiautomator", "dump", tmp_on_phone, timeout=25)
    if rc != 0:
        return {"error": f"נכשל חילוץ ממשק: {out}"}
    
    # קריאת הקובץ
    rc, xml_data = adb_cmd("shell", "cat", tmp_on_phone, timeout=20)
    elements = []
    try:
        root = ET.fromstring(xml_data)
        for node in root.iter("node"):
            text = node.attrib.get("text", "")
            desc = node.attrib.get("content-desc", "")
            resource_id = node.attrib.get("resource-id", "")
            bounds = node.attrib.get("bounds", "")
            clickable = node.attrib.get("clickable", "false") == "true"
            
            label = text or desc
            if label or clickable:
                # חישוב נקודת מרכז מתוך bounds: [x1,y1][x2,y2]
                m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", bounds)
                cx, cy = None, None
                if m:
                    x1, y1, x2, y2 = map(int, m.groups())
                    cx = (x1 + x2) // 2
                    cy = (y1 + y2) // 2
                
                elements.append({
                    "text": text,
                    "desc": desc,
                    "id": resource_id,
                    "clickable": clickable,
                    "center": [cx, cy] if cx is not None else None,
                    "bounds": bounds
                })
    except Exception as e:
        return {"error": f"שגיאה בפענוח XML של המסך: {str(e)}"}
    
    return {"count": len(elements), "elements": elements}

def phone_click_text(label: str) -> Dict[str, Any]:
    """איתור אלמנט במסך המכיל את הטקסט המבוקש ולחיצה עליו בדיוק של 100%."""
    dump = phone_ui_dump()
    if "error" in dump:
        return dump
    
    label_lower = label.lower().strip()
    candidates = []
    for el in dump.get("elements", []):
        t = (el.get("text") or "").lower()
        d = (el.get("desc") or "").lower()
        if label_lower in t or label_lower in d:
            if el.get("center"):
                candidates.append(el)
    
    if not candidates:
        return {"success": False, "message": f"הטקסט '{label}' לא נמצא במסך הנוכחי"}
    
    # לחיצה על המועמד הראשון
    best = candidates[0]
    cx, cy = best["center"]
    res = phone_tap(cx, cy)
    res["clicked_element"] = best
    return res

def phone_open_app(query: str) -> Dict[str, Any]:
    """פתיחת אפליקציה בטלפון לפי שם או Package Name."""
    pkg = query.strip()
    # מיפוי שמות נפוצים
    common = {
        "whatsapp": "com.whatsapp",
        "waze": "com.waze",
        "chrome": "com.android.chrome",
        "settings": "com.android.settings",
        "camera": "com.google.android.GoogleCamera",
        "gallery": "com.google.android.apps.photos",
        "maps": "com.google.android.apps.maps",
        "dialer": "com.google.android.dialer",
        "messages": "com.google.android.apps.messaging",
        "calendar": "com.google.android.calendar"
    }
    if pkg.lower() in common:
        pkg = common[pkg.lower()]
    
    rc, out = adb_cmd("shell", "monkey", "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1")
    return {"success": rc == 0, "package": pkg, "output": out}

def phone_kill_app(package_name: str) -> Dict[str, Any]:
    """סגירה מאולצת של אפליקציה (force-stop)."""
    rc, out = adb_cmd("shell", "am", "force-stop", package_name.strip())
    return {"success": rc == 0, "package": package_name, "output": out}

def phone_call(number: str) -> Dict[str, Any]:
    """חיוג ישיר למספר טלפון."""
    clean_num = re.sub(r"[^\d+]", "", number)
    rc, out = adb_cmd("shell", "am", "start", "-a", "android.intent.action.CALL", "-d", f"tel:{clean_num}")
    return {"success": rc == 0, "number": clean_num, "output": out}

def phone_end_call() -> Dict[str, Any]:
    """ניתוק שיחה נוכחית."""
    rc, out = adb_cmd("shell", "cmd", "telecom", "end-call")
    if rc != 0:
        rc, out = adb_cmd("shell", "input", "keyevent", "KEYCODE_ENDCALL")
    return {"success": rc == 0, "output": out}

def phone_answer_call() -> Dict[str, Any]:
    """מענה לשיחה נכנסת."""
    rc, out = adb_cmd("shell", "input", "keyevent", "KEYCODE_HEADSETHOOK")
    return {"success": rc == 0, "output": out}

def phone_set_torch(enable: bool = True) -> Dict[str, Any]:
    """הדלקה או כיבוי של פנס הטלפון."""
    state = "1" if enable else "0"
    rc, out = adb_cmd("shell", "cmd", "camera", "set-torch-mode", state)
    return {"success": rc == 0, "torch": enable, "output": out}

def phone_push(local_path: str, remote_path: str = "/sdcard/Download/") -> Dict[str, Any]:
    """העלאת קובץ מהמחשב ישירות לטלפון."""
    if not os.path.exists(local_path):
        return {"error": f"קובץ מקומי לא נמצא: {local_path}"}
    rc, out = adb_cmd("push", local_path, remote_path)
    return {"success": rc == 0, "local": local_path, "remote": remote_path, "output": out}

def phone_pull(remote_path: str, local_path: str) -> Dict[str, Any]:
    """הורדת קובץ מהטלפון ישירות למחשב."""
    rc, out = adb_cmd("pull", remote_path, local_path)
    return {"success": rc == 0, "remote": remote_path, "local": local_path, "output": out}

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/phone_control.py tap|swipe|key|type|click_text|open|call|endcall|torch|push|pull")
        sys.exit(1)
    action = sys.argv[1].lower()
    if action == "tap" and len(sys.argv) >= 4:
        print(json.dumps(phone_tap(int(sys.argv[2]), int(sys.argv[3])), indent=2))
    elif action == "key" and len(sys.argv) >= 3:
        print(json.dumps(phone_key(sys.argv[2]), indent=2))
    elif action == "type" and len(sys.argv) >= 3:
        print(json.dumps(phone_type(sys.argv[2]), ensure_ascii=False, indent=2))
    elif action == "click_text" and len(sys.argv) >= 3:
        print(json.dumps(phone_click_text(sys.argv[2]), ensure_ascii=False, indent=2))
    elif action == "open" and len(sys.argv) >= 3:
        print(json.dumps(phone_open_app(sys.argv[2]), indent=2))
    elif action == "torch" and len(sys.argv) >= 3:
        print(json.dumps(phone_set_torch(sys.argv[2].lower() in ("1", "true", "on")), indent=2))
    elif action == "call" and len(sys.argv) >= 3:
        print(json.dumps(phone_call(sys.argv[2]), indent=2))
    elif action == "endcall":
        print(json.dumps(phone_end_call(), indent=2))
