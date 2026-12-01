"""הקראה חיה עבור הגשר ומהדורת שמע יומית (Voice Digest & Audio Briefing):
- קריינות עברית טבעית ואיכותית מבוססת edge-tts (קול he-IL-AvriNeural / he-IL-HilaNeural)
- שילוב ניקוד והטעמה אוטומטיים באמצעות phonikud-onnx
- המרה לקובץ שמע מותאם ל-WhatsApp (Opus .ogg או .mp3)
- יצירת תמצית קולית של חדשות היום, פגישות ומזג אוויר
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Dict, Optional

FFMPEG = r"<<YB_HOME_BS1>>\tools\bin\ffmpeg.exe"
if not os.path.exists(FFMPEG):
    FFMPEG = shutil.which("ffmpeg") or "ffmpeg"

def _nikud_text(text: str) -> str:
    """ניקוד אוטומטי של טקסט עברי לשיפור ההגייה וההטעמה."""
    try:
        from phonikud_onnx import Phonikud
        from huggingface_hub import hf_hub_download
        model_path = hf_hub_download("thewh1teagle/phonikud-onnx", "phonikud-1.0.int8.onnx")
        pk = Phonikud(model_path)
        return pk.add_diacritics(text)
    except Exception:
        return text

async def _edge_tts_async(text: str, voice: str, out_mp3: str):
    import edge_tts
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(out_mp3)

def text_to_speech(text: str, voice: str = "he-IL-AvriNeural", out_path: Optional[str] = None, use_nikud: bool = False) -> Dict[str, Any]:
    """המרת טקסט לדיבור (TTS) בעברית ושמירה כקובץ שמע מותאם לווצאפ.
    
    Args:
        text: הטקסט להקראה
        voice: שם הקול (he-IL-AvriNeural לגבר, he-IL-HilaNeural לאישה)
        out_path: נתיב קובץ הפלט המבוקש (.ogg או .mp3)
        use_nikud: האם לנקד תחילה עם phonikud
    """
    clean_text = text.strip()
    if not clean_text:
        return {"error": "טקסט ריק"}
        
    if use_nikud:
        clean_text = _nikud_text(clean_text)

    # יצירת MP3 זמני
    fd, tmp_mp3 = tempfile.mkstemp(suffix=".mp3")
    os.close(fd)
    
    try:
        asyncio.run(_edge_tts_async(clean_text, voice, tmp_mp3))
    except Exception as e:
        if os.path.exists(tmp_mp3):
            os.remove(tmp_mp3)
        return {"error": f"שגיאה בהקראה עם edge-tts: {str(e)}"}

    if not out_path:
        fd, out_path = tempfile.mkstemp(suffix=".ogg")
        os.close(fd)

    # המרה ל-Opus OGG (תואם נגן הודעות קוליות בווצאפ) אם נדרש
    if out_path.endswith(".ogg") and os.path.exists(FFMPEG):
        cmd = [FFMPEG, "-y", "-i", tmp_mp3, "-c:a", "libopus", "-b:a", "48k", out_path]
        subprocess.run(cmd, capture_output=True, errors="ignore")
        if os.path.exists(tmp_mp3):
            os.remove(tmp_mp3)
    else:
        shutil.move(tmp_mp3, out_path)

    return {
        "success": True,
        "audio_path": out_path,
        "voice": voice,
        "size": os.path.getsize(out_path),
        "text_sample": clean_text[:60]
    }

def create_voice_briefing(headline: str, items: list, out_path: Optional[str] = None) -> Dict[str, Any]:
    """יצירת הודעה קולית אחת המרכזת את תמצית הבוקר/היום."""
    full_text = f"שלום יקיר, הנה עדכון הגשר להיום: {headline}. "
    for idx, it in enumerate(items, 1):
        full_text += f"נקודה {idx}: {it}. "
    full_text += "יום מוצלח ומלא עשייה!"
    return text_to_speech(full_text, voice="he-IL-AvriNeural", out_path=out_path)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/audio_digest.py speak <text> [voice] [out_path] | briefing")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd == "speak" and len(sys.argv) > 2:
        t = sys.argv[2]
        v = sys.argv[3] if len(sys.argv) > 3 else "he-IL-AvriNeural"
        print(json.dumps(text_to_speech(t, voice=v), ensure_ascii=False, indent=2))
    elif cmd == "briefing":
        items = ["תחזית מזג האוויר נעימה", "בנט המשפט נבדקו שני התיקים הפעילים ללא דחיות חדשות", "הטלפון מחובר ומסונכרן"]
        print(json.dumps(create_voice_briefing("תקציר מצב כללי", items), ensure_ascii=False, indent=2))
