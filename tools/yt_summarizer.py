"""סוכן הורדה, תמלול ותמצות סרטוני יוטיוב ומדיה (YouTube & Media Audio Summarizer)
- מוריד את קובץ השמע מסרטון יוטיוב/טיקטוק באמצעות yt-dlp
- מתמלל מקומית באמצעות faster-whisper בעברית
- מחלץ תמצית מנהלים של 5 נקודות עיקריות בווצאפ
"""
import json
import os
import re
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA_DIR = os.path.join(ROOT, "scratch", "youtube")

def download_audio(url: str) -> Dict[str, Any]:
    """הורדת שמע בלבד מיוטיוב בפורמט mp3 מהיר."""
    os.makedirs(MEDIA_DIR, exist_ok=True)
    out_tmpl = os.path.join(MEDIA_DIR, "%(id)s.%(ext)s")

    cmd = [
        "yt-dlp",
        "-x",
        "--audio-format", "mp3",
        "--audio-quality", "5",
        "--no-playlist",
        "--max-filesize", "50M",
        "-o", out_tmpl,
        url
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=90)
        if r.returncode != 0:
            return {"error": f"הורדת הווידאו נכשלה: {r.stderr[:200]}"}

        # איתור הקובץ שנוצר
        mp3s = [os.path.join(MEDIA_DIR, f) for f in os.listdir(MEDIA_DIR) if f.endswith(".mp3")]
        if not mp3s:
            return {"error": "לא נמצא קובץ mp3 לאחר ההורדה"}
        mp3s.sort(key=os.path.getmtime, reverse=True)
        latest = mp3s[0]

        return {
            "success": True,
            "url": url,
            "audio_path": latest,
            "size_bytes": os.path.getsize(latest)
        }
    except subprocess.TimeoutExpired:
        return {"error": "זמן ההורדה חלף (סרטון ארוך מדי)"}
    except Exception as e:
        return {"error": f"שגיאה בהורדת שמע: {str(e)}"}

def summarize_yt(url: str, max_bullets: int = 5) -> Dict[str, Any]:
    """הורדה, תמלול ותמצות סרטון יוטיוב בעברית."""
    clean_url = url.strip()
    if not clean_url:
        return {"error": "קישור ריק"}

    dl = download_audio(clean_url)
    if "error" in dl:
        return dl

    audio_path = dl["audio_path"]
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return {"error": "faster-whisper אינו מותקן"}

    try:
        model = WhisperModel("base", device="cpu", compute_type="int8")
        segments, info = model.transcribe(audio_path, beam_size=3)
        raw_text = " ".join(s.text.strip() for s in segments)

        # יצירת סיכום מבוסס משפטי מפתח
        sentences = [s.strip() for s in re.split(r"[.!?\n]+", raw_text) if len(s.strip()) > 15]
        bullets = sentences[:max_bullets]

        summary_card = (
            f"🎬 *תקציר מנהלים מהיר לסרטון:* {clean_url}\n"
            f"⏱️ *משך שמע:* {getattr(info, 'duration', 0):.0f} שניות | *שפה:* {getattr(info, 'language', 'he')}\n\n"
            + "\n".join(f"• {b}" for b in bullets)
        )

        return {
            "success": True,
            "url": clean_url,
            "duration_seconds": getattr(info, "duration", 0),
            "total_words": len(raw_text.split()),
            "bullets": bullets,
            "formatted_summary": summary_card,
            "full_transcript_preview": raw_text[:500] + ("..." if len(raw_text) > 500 else "")
        }
    except Exception as e:
        return {"error": f"שגיאה בתמלול הסרטון: {str(e)}"}

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/yt_summarizer.py <url>")
        sys.exit(1)
    print(json.dumps(summarize_yt(sys.argv[1]), ensure_ascii=False, indent=2))
