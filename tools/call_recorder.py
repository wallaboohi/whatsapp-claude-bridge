"""סוכן הקלטות שיחה מהנייד ותמלול משפטי (Call Recorder & Legal Audio Transcriber)
- סריקה ושאיבה של הקלטות שיחה והקלטות קוליות מהטלפון המחובר ב-ADB
- תמלול מקומי ומאובטח בעברית באמצעות מנוע faster-whisper (ללא יציאה לענן!)
- שמירת תמלול וסיכום ראייתי מסודר ישירות לתיק המשפטי של יקיר
"""
import glob
import json
import os
import re
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRATCH_REC = os.path.join(ROOT, "scratch", "recordings")
LEGAL_EVIDENCE_DIR = r"<<YB_HOME_BS1>>\Desktop\התיק המשפטי - הכל במקום אחד\04_סיכומי_מידע\הקלטות_ותמלולים"

SEARCH_DIRS = [
    "/sdcard/MIUI/sound_recorder/call_rec",
    "/sdcard/MIUI/sound_recorder/app_rec",
    "/sdcard/Recordings",
    "/sdcard/CallRecordings",
    "/sdcard/VoiceRecorder"
]

def list_recordings(limit: int = 10) -> List[Dict[str, Any]]:
    """סריקת הקלטות שיחה והקלטות קול מהנייד ב-ADB."""
    results = []
    for d in SEARCH_DIRS:
        cmd = ["adb", "shell", f"ls -t {d} 2>/dev/null"]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=8)
            if r.returncode == 0 and r.stdout.strip():
                for f in r.stdout.splitlines():
                    f = f.strip()
                    if f and any(f.lower().endswith(ext) for ext in (".mp3", ".m4a", ".amr", ".aac", ".wav", ".opus", ".ogg")):
                        results.append({
                            "remote_path": f"{d}/{f}",
                            "filename": f,
                            "folder": d
                        })
        except Exception:
            pass

    return results[:limit]

def pull_recording(remote_path: str) -> Dict[str, Any]:
    """משיכת קובץ הקלטה מהנייד למחשב המקומי ב-ADB."""
    os.makedirs(SCRATCH_REC, exist_ok=True)
    fname = os.path.basename(remote_path)
    local_path = os.path.join(SCRATCH_REC, fname)

    cmd = ["adb", "pull", remote_path, local_path]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=60)
        if r.returncode == 0 and os.path.exists(local_path):
            return {
                "success": True,
                "remote_path": remote_path,
                "local_path": local_path,
                "size_bytes": os.path.getsize(local_path)
            }
        return {"error": f"משיכת הקובץ נכשלה: {r.stderr}"}
    except Exception as e:
        return {"error": f"שגיאה בהפעלת ADB: {str(e)}"}

def transcribe_audio(audio_path: str, save_to_legal: bool = True) -> Dict[str, Any]:
    """תמלול קובץ שמע בעברית עם faster-whisper ויצירת מסמך סיכום."""
    if not os.path.exists(audio_path):
        return {"error": f"קובץ השמע לא נמצא: {audio_path}"}

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return {"error": "faster-whisper אינו מותקן בסביבת פייתון"}

    # שימוש במודל מקומי קל / טורבו
    model_name = "turbo" if os.path.exists(os.path.expanduser("~/.cache/huggingface/hub/models--ivrit-ai--whisper-large-v3-turbo-ct2")) else "base"
    try:
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        segments, info = model.transcribe(audio_path, language="he", beam_size=3)

        transcript_lines = []
        for s in segments:
            start_m = int(s.start // 60)
            start_s = int(s.start % 60)
            transcript_lines.append(f"[{start_m:02d}:{start_s:02d}] {s.text.strip()}")

        full_text = "\n".join(transcript_lines)
        word_count = len(full_text.split())

        saved_doc = None
        if save_to_legal:
            try:
                os.makedirs(LEGAL_EVIDENCE_DIR, exist_ok=True)
                base_name = os.path.splitext(os.path.basename(audio_path))[0]
                doc_path = os.path.join(LEGAL_EVIDENCE_DIR, f"תמלול_{base_name}.md")
                now_str = time.strftime("%Y-%m-%d %H:%M:%S")

                header = f"""# תמלול וסיכום ראייתי של שיחה מוקלטת
* **תאריך תמלול:** {now_str}
* **קובץ מקור:** `{audio_path}`
* **שפה מזוהה:** עברית (דיוק: {getattr(info, 'language_probability', 1.0):.2f})
* **משך שמע:** {getattr(info, 'duration', 0):.1f} שניות
* **מספר מילים:** {word_count}

---

## תמלול מלא לפי מקטעי זמן:
{full_text}
"""
                with open(doc_path, "w", encoding="utf-8") as f:
                    f.write(header)
                saved_doc = doc_path
            except Exception:
                pass

        return {
            "success": True,
            "audio_path": audio_path,
            "duration_seconds": getattr(info, "duration", 0),
            "word_count": word_count,
            "transcript": full_text,
            "saved_evidence_doc": saved_doc
        }
    except Exception as e:
        return {"error": f"שגיאה בתמלול השמע: {str(e)}"}

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/call_recorder.py list | pull <remote_path> | transcribe <audio_path>")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd == "list":
        print(json.dumps(list_recordings(), ensure_ascii=False, indent=2))
    elif cmd == "pull" and len(sys.argv) > 2:
        print(json.dumps(pull_recording(sys.argv[2]), ensure_ascii=False, indent=2))
    elif cmd in ("transcribe", "stt") and len(sys.argv) > 2:
        print(json.dumps(transcribe_audio(sys.argv[2]), ensure_ascii=False, indent=2))
