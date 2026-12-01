"""סוכן משנה וכלי עריכת מדיה ווידאו ברמה גבוהה עבור הגשר:
- יצירת מדבקות לווצאפ (WebP 512x512 עם שקיפות והסרת רקע ב-rembg)
- חיתוך ופיצול וידאו ללא איבוד איכות (ffmpeg stream copy)
- חילוץ שמע מסרטון לקובץ MP3 או OGG מוכן לווצאפ
- הטבעת כתוביות בעברית על וידאו מבוססת תמלול Whisper מקומי
- הוספת כיתובים וסימני מים לתמונות בעברית
"""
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

def make_whatsapp_sticker(image_path: str, remove_bg: bool = False, caption: str = "", out_path: Optional[str] = None) -> Dict[str, Any]:
    """המרת כל תמונה למדבקת WhatsApp (קובץ WebP בגודל 512x512 עם רקע שקוף).
    
    Args:
        image_path: נתיב התמונה המקורית
        remove_bg: האם להסיר את הרקע אוטומטית עם rembg
        caption: כיתוב להוספה למדבקה (אופציונלי)
        out_path: נתיב קובץ הפלט המבוקש (אם ריק ייווצר בתיקיית הזמניים)
    """
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return {"error": "נדרשת ספריית Pillow (PIL)"}

    if not os.path.exists(image_path):
        return {"error": f"תמונה לא נמצאה: {image_path}"}

    try:
        img = Image.open(image_path).convert("RGBA")
        
        # הסרת רקע אם התבקש
        if remove_bg:
            try:
                from rembg import remove
                img = remove(img)
            except Exception as e:
                pass  # אם נכשל ממשיכים עם התמונה המקורית
        
        # יצירת קנבס שקוף 512x512
        sticker = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
        
        # שינוי גודל תוך שמירה על יחס גובה-רוחב
        img.thumbnail((512, 512), Image.Resampling.LANCZOS)
        
        # מירכוז התמונה על הקנבס
        offset_x = (512 - img.width) // 2
        offset_y = (512 - img.height) // 2
        sticker.paste(img, (offset_x, offset_y), img)
        
        # הוספת כיתוב אם סופק
        if caption:
            draw = ImageDraw.Draw(sticker)
            font_path = r"<<YB_HOME_BS1>>\tools\fonts\NotoSansHebrew.ttf"
            font = None
            if os.path.exists(font_path):
                try:
                    font = ImageFont.truetype(font_path, 36)
                except Exception:
                    pass
            if not font:
                font = ImageFont.load_default()
            
            # כיתוב בתחתית המדבקה עם קווי מתאר שחורים
            cx = 256
            cy = 460
            for dx, dy in [(-2, -2), (2, -2), (-2, 2), (2, 2), (-2, 0), (2, 0), (0, -2), (0, 2)]:
                draw.text((cx + dx, cy + dy), caption, font=font, fill="black", anchor="ms")
            draw.text((cx, cy), caption, font=font, fill="white", anchor="ms")

        if not out_path:
            base = os.path.splitext(os.path.basename(image_path))[0]
            out_dir = os.path.join(tempfile.gettempdir(), "stickers")
            os.makedirs(out_dir, exist_ok=True)
            out_path = os.path.join(out_dir, f"{base}_sticker.webp")

        sticker.save(out_path, format="WEBP", quality=90)
        return {
            "success": True,
            "sticker_path": out_path,
            "size": os.path.getsize(out_path),
            "format": "WEBP 512x512"
        }
    except Exception as e:
        return {"error": f"שגיאה ביצירת מדבקה: {str(e)}"}

def cut_video(video_path: str, start_sec: float, duration_sec: float, out_path: Optional[str] = None) -> Dict[str, Any]:
    """חיתוך מקטע מסרטון וידאו במהירות וללא קידוד מחדש (Stream Copy)."""
    if not os.path.exists(video_path):
        return {"error": f"קובץ וידאו לא נמצא: {video_path}"}
    
    if not out_path:
        base, ext = os.path.splitext(video_path)
        out_path = f"{base}_cut_{int(start_sec)}_{int(duration_sec)}{ext}"
        
    cmd = [
        FFMPEG, "-y",
        "-ss", str(start_sec),
        "-i", video_path,
        "-t", str(duration_sec),
        "-c", "copy",
        out_path
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        return {"error": f"חיתוך וידאו נכשל: {r.stderr[-300:]}"}
    return {
        "success": True,
        "out_path": out_path,
        "start": start_sec,
        "duration": duration_sec,
        "size": os.path.getsize(out_path)
    }

def extract_audio(video_path: str, out_format: str = "mp3", out_path: Optional[str] = None) -> Dict[str, Any]:
    """חילוץ פס הקול מתוך סרטון וידאו לקובץ אודיו עצמאי (mp3 / ogg)."""
    if not os.path.exists(video_path):
        return {"error": f"סרטון לא נמצא: {video_path}"}
    
    base = os.path.splitext(video_path)[0]
    if not out_path:
        out_path = f"{base}.{out_format}"
        
    cmd = [FFMPEG, "-y", "-i", video_path, "-vn"]
    if out_format.lower() == "ogg":
        cmd += ["-c:a", "libopus", "-b:a", "64k", out_path]
    else:
        cmd += ["-c:a", "libmp3lame", "-q:a", "2", out_path]
        
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        return {"error": f"חילוץ שמע נכשל: {r.stderr[-300:]}"}
    return {
        "success": True,
        "audio_path": out_path,
        "format": out_format,
        "size": os.path.getsize(out_path)
    }

def auto_subtitle_video(video_path: str, out_path: Optional[str] = None) -> Dict[str, Any]:
    """תמלול וידאו בעברית עם Whisper והטבעת כתוביות (Hardcoded Subtitles) על הסרטון."""
    if not os.path.exists(video_path):
        return {"error": f"קובץ וידאו לא נמצא: {video_path}"}
    
    # 1. חילוץ שמע זמני
    fd, tmp_audio = tempfile.mkstemp(suffix=".mp3")
    os.close(fd)
    ext_res = extract_audio(video_path, "mp3", tmp_audio)
    if "error" in ext_res:
        return ext_res
        
    # 2. תמלול עם faster-whisper בעברית
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel("ivrit-ai/whisper-large-v3-turbo-ct2", device="cpu", compute_type="int8")
        segments, info = model.transcribe(tmp_audio, language="he")
        
        # יצירת קובץ SRT
        fd, srt_path = tempfile.mkstemp(suffix=".srt")
        os.close(fd)
        
        def fmt_time(t):
            h = int(t // 3600)
            m = int((t % 3600) // 60)
            s = int(t % 60)
            ms = int((t - int(t)) * 1000)
            return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
            
        with open(srt_path, "w", encoding="utf-8") as sf:
            for idx, seg in enumerate(segments, 1):
                sf.write(f"{idx}\n")
                sf.write(f"{fmt_time(seg.start)} --> {fmt_time(seg.end)}\n")
                sf.write(f"{seg.text.strip()}\n\n")
                
    except Exception as e:
        if os.path.exists(tmp_audio):
            os.remove(tmp_audio)
        return {"error": f"שגיאה בתמלול כתוביות: {str(e)}"}
        
    if os.path.exists(tmp_audio):
        os.remove(tmp_audio)

    # 3. הטבעת כתוביות בסרטון עם ffmpeg
    if not out_path:
        base, ext = os.path.splitext(video_path)
        out_path = f"{base}_subtitled{ext}"

    # נרמול נתיב SRT עבור פילטר ffmpeg
    escaped_srt = srt_path.replace("\\", "/").replace(":", "\\:")
    cmd = [
        FFMPEG, "-y",
        "-i", video_path,
        "-vf", f"subtitles='{escaped_srt}':force_style='FontSize=22,FontName=Noto Sans Hebrew,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=3'",
        "-c:a", "copy",
        out_path
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if os.path.exists(srt_path):
        os.remove(srt_path)
        
    if r.returncode != 0:
        return {"error": f"הטבעת כתוביות נכשלה: {r.stderr[-300:]}"}
        
    return {
        "success": True,
        "subtitled_video": out_path,
        "size": os.path.getsize(out_path)
    }

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("שימוש: python tools/media_editor.py sticker <img_path> [--nobg] [--caption <txt>] | cut <vid> <start> <dur> | audio <vid> [format]")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    if cmd == "sticker" and len(sys.argv) > 2:
        img = sys.argv[2]
        nobg = "--nobg" in sys.argv
        cap = ""
        if "--caption" in sys.argv:
            idx = sys.argv.index("--caption")
            if idx + 1 < len(sys.argv):
                cap = sys.argv[idx + 1]
        print(json.dumps(make_whatsapp_sticker(img, remove_bg=not nobg, caption=cap), ensure_ascii=False, indent=2))
    elif cmd == "cut" and len(sys.argv) >= 5:
        print(json.dumps(cut_video(sys.argv[2], float(sys.argv[3]), float(sys.argv[4])), ensure_ascii=False, indent=2))
    elif cmd == "audio" and len(sys.argv) >= 3:
        fmt = sys.argv[3] if len(sys.argv) > 3 else "mp3"
        print(json.dumps(extract_audio(sys.argv[2], fmt), ensure_ascii=False, indent=2))
