from typing import List, Dict, Any, Optional
from fastmcp import FastMCP
from whatsapp import (
    search_contacts as whatsapp_search_contacts,
    list_messages as whatsapp_list_messages,
    list_chats as whatsapp_list_chats,
    get_chat as whatsapp_get_chat,
    get_direct_chat_by_contact as whatsapp_get_direct_chat_by_contact,
    get_contact_chats as whatsapp_get_contact_chats,
    get_last_interaction as whatsapp_get_last_interaction,
    get_message_context as whatsapp_get_message_context,
    send_message as whatsapp_send_message,
    send_file as whatsapp_send_file,
    send_audio_message as whatsapp_audio_voice_message,
    download_media as whatsapp_download_media
)

# Initialize FastMCP server
from fastmcp.server.middleware.rate_limiting import RateLimitingMiddleware

# Allow bursts of 30 requests and 20 per second (owner 20.11). Owner 21.11: this was `middleware=[TokenBucketRateLimiter(...)]`,
# but TokenBucketRateLimiter is the internal bucket, not a middleware, so the server failed on its first request with
# "'TokenBucketRateLimiter' object is not callable" (the WhatsApp MCP could not connect). RateLimitingMiddleware is the middleware.
mcp = FastMCP(
    "whatsapp",
    middleware=[RateLimitingMiddleware(max_requests_per_second=20, burst_capacity=30)],
)

@mcp.tool()
def search_contacts(query: str) -> List[Dict[str, Any]]:
    """Search WhatsApp contacts by name or phone number.
    
    Args:
        query: Search term to match against contact names or phone numbers
    """
    contacts = whatsapp_search_contacts(query)
    return contacts

@mcp.tool()
def list_messages(
    after: Optional[str] = None,
    before: Optional[str] = None,
    sender_phone_number: Optional[str] = None,
    chat_jid: Optional[str] = None,
    query: Optional[str] = None,
    limit: int = 20,
    page: int = 0,
    include_context: bool = True,
    context_before: int = 1,
    context_after: int = 1
) -> List[Dict[str, Any]]:
    """Get WhatsApp messages matching specified criteria with optional context.
    
    Args:
        after: Optional ISO-8601 formatted string to only return messages after this date
        before: Optional ISO-8601 formatted string to only return messages before this date
        sender_phone_number: Optional phone number to filter messages by sender
        chat_jid: Optional chat JID to filter messages by chat
        query: Optional search term to filter messages by content
        limit: Maximum number of messages to return (default 20)
        page: Page number for pagination (default 0)
        include_context: Whether to include messages before and after matches (default True)
        context_before: Number of messages to include before each match (default 1)
        context_after: Number of messages to include after each match (default 1)
    """
    messages = whatsapp_list_messages(
        after=after,
        before=before,
        sender_phone_number=sender_phone_number,
        chat_jid=chat_jid,
        query=query,
        limit=limit,
        page=page,
        include_context=include_context,
        context_before=context_before,
        context_after=context_after
    )
    return messages

@mcp.tool()
def list_chats(
    query: Optional[str] = None,
    limit: int = 20,
    page: int = 0,
    include_last_message: bool = True,
    sort_by: str = "last_active"
) -> List[Dict[str, Any]]:
    """Get WhatsApp chats matching specified criteria.
    
    Args:
        query: Optional search term to filter chats by name or JID
        limit: Maximum number of chats to return (default 20)
        page: Page number for pagination (default 0)
        include_last_message: Whether to include the last message in each chat (default True)
        sort_by: Field to sort results by, either "last_active" or "name" (default "last_active")
    """
    chats = whatsapp_list_chats(
        query=query,
        limit=limit,
        page=page,
        include_last_message=include_last_message,
        sort_by=sort_by
    )
    return chats

@mcp.tool()
def get_chat(chat_jid: str, include_last_message: bool = True) -> Dict[str, Any]:
    """Get WhatsApp chat metadata by JID.
    
    Args:
        chat_jid: The JID of the chat to retrieve
        include_last_message: Whether to include the last message (default True)
    """
    chat = whatsapp_get_chat(chat_jid, include_last_message)
    return chat

@mcp.tool()
def get_direct_chat_by_contact(sender_phone_number: str) -> Dict[str, Any]:
    """Get WhatsApp chat metadata by sender phone number.
    
    Args:
        sender_phone_number: The phone number to search for
    """
    chat = whatsapp_get_direct_chat_by_contact(sender_phone_number)
    return chat

@mcp.tool()
def get_contact_chats(jid: str, limit: int = 20, page: int = 0) -> List[Dict[str, Any]]:
    """Get all WhatsApp chats involving the contact.
    
    Args:
        jid: The contact's JID to search for
        limit: Maximum number of chats to return (default 20)
        page: Page number for pagination (default 0)
    """
    chats = whatsapp_get_contact_chats(jid, limit, page)
    return chats

@mcp.tool()
def get_last_interaction(jid: str) -> str:
    """Get most recent WhatsApp message involving the contact.
    
    Args:
        jid: The JID of the contact to search for
    """
    message = whatsapp_get_last_interaction(jid)
    return message

@mcp.tool()
def get_message_context(
    message_id: str,
    before: int = 5,
    after: int = 5
) -> Dict[str, Any]:
    """Get context around a specific WhatsApp message.
    
    Args:
        message_id: The ID of the message to get context for
        before: Number of messages to include before the target message (default 5)
        after: Number of messages to include after the target message (default 5)
    """
    context = whatsapp_get_message_context(message_id, before, after)
    return context

def _nikud_for_others(recipient, message):
    """ניקוד אוטומטי להודעה לאדם אחר (tools/nikud_client.py); לא לשיחת הבקרה של יקיר. כשל מחזיר את הטקסט המקורי."""
    try:
        import json as _j, os as _o, importlib.util as _iu
        root = _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))
        cfg = _j.load(open(_o.path.join(root, "agent", "config.json"), encoding="utf-8"))
        if not message:
            return message
        spec = _iu.spec_from_file_location("nikud_client", _o.path.join(root, "tools", "nikud_client.py"))
        m = _iu.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m.outgoing(message)
    except Exception:  # noqa: BLE001
        return message


@mcp.tool()
def send_message(
    recipient: str,
    message: str,
    quoted_message_id: str = ""
) -> Dict[str, Any]:
    """Send a WhatsApp message to a person or group. For group chats use the JID.

    Sending to anyone except the owner normally produces a *draft* for the owner to review (bridge
    draft mode), not a sent message — tell the user the draft is waiting.

    Args:
        recipient: The recipient - either a phone number with country code but no + or other symbols,
                 or a JID (e.g., "123456789@s.whatsapp.net" or a group JID like "123456789@g.us")
        message: The message text to send
        quoted_message_id: optional ID of a message in the same chat to reply to (shown quoted above the reply)
    
    Returns:
        A dictionary containing success status and a status message
    """
    # Validate input
    if not recipient:
        return {
            "success": False,
            "message": "Recipient must be provided"
        }
    
    message = _nikud_for_others(recipient, message)  # יקיר 28.11: כל טיוטה והודעה לאדם אחר מנוקדת אוטומטית
    # Call the whatsapp_send_message function with the unified recipient parameter
    success, status_message = whatsapp_send_message(recipient, message, quoted_message_id)
    return {
        "success": success,
        "message": status_message
    }

@mcp.tool()
def send_file(recipient: str, media_path: str) -> Dict[str, Any]:
    """Send a file such as a picture, raw audio, video or document via WhatsApp to the specified recipient. For group messages use the JID.
    
    Args:
        recipient: The recipient - either a phone number with country code but no + or other symbols,
                 or a JID (e.g., "123456789@s.whatsapp.net" or a group JID like "123456789@g.us")
        media_path: The absolute path to the media file to send (image, video, document)
    
    Returns:
        A dictionary containing success status and a status message
    """
    
    # Call the whatsapp_send_file function
    success, status_message = whatsapp_send_file(recipient, media_path)
    return {
        "success": success,
        "message": status_message
    }

@mcp.tool()
def send_audio_message(recipient: str, media_path: str) -> Dict[str, Any]:
    """Send any audio file as a WhatsApp audio message to the specified recipient. For group messages use the JID. If it errors due to ffmpeg not being installed, use send_file instead.
    
    Args:
        recipient: The recipient - either a phone number with country code but no + or other symbols,
                 or a JID (e.g., "123456789@s.whatsapp.net" or a group JID like "123456789@g.us")
        media_path: The absolute path to the audio file to send (will be converted to Opus .ogg if it's not a .ogg file)
    
    Returns:
        A dictionary containing success status and a status message
    """
    success, status_message = whatsapp_audio_voice_message(recipient, media_path)
    return {
        "success": success,
        "message": status_message
    }

@mcp.tool()
def download_media(message_id: str, chat_jid: str) -> Dict[str, Any]:
    """Download media from a WhatsApp message and get the local file path.
    
    Args:
        message_id: The ID of the message containing the media
        chat_jid: The JID of the chat containing the message
    
    Returns:
        A dictionary containing success status, a status message, and the file path if successful
    """
    file_path = whatsapp_download_media(message_id, chat_jid)
    
    if file_path:
        return {
            "success": True,
            "message": "Media downloaded successfully",
            "file_path": file_path
        }
    else:
        return {
            "success": False,
            "message": "Failed to download media"
        }

# ---------- enhanced bridge tools ----------
import extras  # noqa: E402


@mcp.tool()
def get_status() -> Dict[str, Any]:
    """WhatsApp connection status: connected, connected_since, disconnects, sent_today, send policy (always draft for others, paused), pending drafts."""
    return extras.status()


@mcp.tool()
def get_group_info(chat_jid: str) -> Dict[str, Any]:
    """קרא מ-WhatsApp את שם הקבוצה, התיאור ומספר החברים. בשיחה הנוכחית השתמש במזהה הקבוצה שמופיע בהקשר."""
    return extras.group_info(chat_jid)


@mcp.tool()
def set_group_name(chat_jid: str, name: str) -> Dict[str, Any]:
    """שנה את שם קבוצת WhatsApp. יש להשתמש רק בעקבות בקשה מפורשת של הבעלים; נדרשת הרשאת מנהל בקבוצה."""
    return extras.set_group_name(chat_jid, name)


@mcp.tool()
def search_all(query: str, limit: int = 30) -> List[Dict[str, Any]]:
    """Search text in all messages AND in transcripts of voice notes, newest first."""
    return extras.search(query, limit)


def _gmail(*args: str, timeout: int = 120) -> Any:
    """Owner 28.11: the owner's mail and Google Calendar (tools/gmail.py, mailbox "personal" = wallaboohi@gmail.com). Sending is never
    done from here: a draft is created and the owner sends it."""
    import json, os, subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    venv = os.path.join(root, "agent", ".venv", "Scripts", "python.exe")  # owner 28.11: one interpreter for every tool (tools/pyenv.py)
    cmd = ([venv, "-I", "-X", "utf8"] if os.path.exists(venv) else ["uv", "run", "-q", "--no-project", "--with", "google-auth-oauthlib", "--with",
                                                                      "google-api-python-client", "python", "-I", "-X", "utf8"])
    r = subprocess.run(cmd + [os.path.join(root, "tools", "gmail.py"), *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, cwd=root, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        return {"error": (r.stderr or r.stdout)[-400:]}
    out = []
    for line in (r.stdout or "").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            if line.strip():
                out.append(line)
    return out


def _sms(*args: str) -> Any:
    """Owner 17.11: SMS (local copy, agent/sms.db) through tools/sms_sync.py - read-only commands only."""
    import json, os, subprocess, sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(root, "tools", "sms_sync.py"), *args],
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    if r.returncode != 0:
        return {"error": (r.stderr or r.stdout)[-300:]}
    return json.loads(r.stdout)


@mcp.tool()
def sms_index(limit: int = 40) -> Dict[str, Any]:
    """SMS table of contents: one row per sender (count, unread, last time, important/spam/personal counts)."""
    return _sms("index", str(limit))


@mcp.tool()
def sms_search(query: str, limit: int = 20) -> Dict[str, Any]:
    """Full-text search in the owner's local SMS copy (fast). Returns metadata and a short snippet per SMS."""
    return _sms("search", query, "--limit", str(limit))


@mcp.tool()
def sms_show(sms_id: int) -> Dict[str, Any]:
    """Full text of one SMS from the local copy (id from sms_search / sms_index). For the owner's reading only."""
    return _sms("show", str(int(sms_id)))


def _phone(*args: str) -> Any:
    """Owner 19.11: phone-data catalog (local copy, agent/phone.db) through tools/phone_db.py - read-only commands only."""
    import json, os, subprocess, sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(root, "tools", "phone_db.py"), *args],
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    if r.returncode != 0:
        return {"error": (r.stderr or r.stdout)[-300:]}
    return json.loads(r.stdout)


@mcp.tool()
def phone_who(query: str) -> Dict[str, Any]:
    """Everything known about a person: phone-contact name, WhatsApp name/push name, owner's nickname, last calls,
    WhatsApp chat activity. query = name, phone, LID or '#id' (from phone_index). Tell the owner names, not numbers."""
    return _phone("who", query)


@mcp.tool()
def phone_calls(limit: int = 30, who: Optional[str] = None) -> Dict[str, Any]:
    """The phone's call log (newest first): time, in/out/missed, duration, caller name. Optional who = name/phone/'#id'."""
    return _phone("calls", str(limit), *(["--who", who] if who else []))


@mcp.tool()
def phone_events(date_from: Optional[str] = None, date_to: Optional[str] = None) -> Dict[str, Any]:
    """Calendar events from the phone (YYYY-MM-DD; default: today to +30 days), recurring events expanded."""
    return _phone("events", *(["--from", date_from] if date_from else []), *(["--to", date_to] if date_to else []))


@mcp.tool()
def phone_search(query: str, limit: int = 20) -> Dict[str, Any]:
    """Full-text search in the phone catalog: people (all their names), contacts' emails/company, calendar events,
    call-recording transcripts."""
    return _phone("search", query, "--limit", str(limit))


@mcp.tool()
def list_recordings(who: Optional[str] = None, kind: Optional[str] = None, days: int = 30, limit: int = 20) -> Dict[str, Any]:
    """Recorded calls (regular and WhatsApp), newest first: when, who, kind, direction, duration, transcript status.
    Optional who = name/phone/'#id'; kind = 'whatsapp' | 'cell'; days back (0 = all)."""
    return _phone("recs", *(["--who", who] if who else []), *(["--source", kind] if kind else []), "--days", str(days), "--limit", str(limit))


def _branches(*args):
    import json, os, subprocess, sys
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "agent", "branches.py")
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", path, *args], capture_output=True, text=True, encoding="utf-8", timeout=60)
    if r.returncode != 0:
        return {"error": (r.stderr or r.stdout)[-300:]}
    return json.loads(r.stdout)


@mcp.tool()
def topic_branches(kind: Optional[str] = None, limit: int = 50) -> Dict[str, Any]:
    """Topic branches (ענפי עניינים): one per person and per subject, filled from call recordings and voice notes,
    newest first. kind = 'person' | 'topic'."""
    return _branches("list", *([kind] if kind else []))


@mcp.tool()
def topic_branch(key: str) -> Dict[str, Any]:
    """One branch (a person's name, a topic, or its key): the latest items with the facts that were actually said
    (times, dates, amounts, agreements, tasks) and their source (#id for call_transcript)."""
    return _branches("get", key)


@mcp.tool()
def branch_search(query: str) -> Dict[str, Any]:
    """Search all branches (what was said in calls and voice notes, by whom, when)."""
    return _branches("search", query)


@mcp.tool()
def call_transcript(ref: str) -> Dict[str, Any]:
    """The transcript of one recorded call: ref = '#id' (from list_recordings) or a person (their latest recorded call).
    Includes a minute-by-minute version (by_time) when available. Quote it; never invent what was said."""
    return _phone("transcript", ref)


@mcp.tool()
def phone_index(limit: int = 50) -> Dict[str, Any]:
    """Table of contents of people: one row per person (calls, WhatsApp messages, last contact), newest contact first."""
    return _phone("index", str(limit))


@mcp.tool()
def list_transcripts(query: Optional[str] = None, chat_jid: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
    """Transcripts of voice notes (made locally by the agent). Optional text filter and chat filter."""
    return extras.transcripts(query, chat_jid, limit)


@mcp.tool()
def list_polls(chat_jid: Optional[str] = None, limit: int = 10) -> List[Dict[str, Any]]:
    """Polls with their options, each voter's choice and a tally per option."""
    return extras.polls(chat_jid, limit)


@mcp.tool()
def list_drafts(status: str = "pending", limit: int = 20) -> List[Dict[str, Any]]:
    """Drafts waiting for the owner (sends to other people become drafts in draft mode). status: pending | sent | discarded."""
    return extras.drafts(status, limit)


@mcp.tool()
def react_to_message(chat_jid: str, message_id: str, emoji: str, sender: str = "") -> Dict[str, Any]:
    """React to a message with an emoji (empty emoji removes the reaction). sender: author of that message (empty = me)."""
    return extras.react(chat_jid, message_id, emoji, sender)


# ---- Phone tools over adb (read-only; owner 17.11.2026). No input injection, no sending. ----
import subprocess as _sp  # noqa: E402
import json as _json  # noqa: E402
import os as _os  # noqa: E402


def _adb(*args: str, timeout: int = 40) -> str:
    cfg = {}
    try:
        p = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "agent", "config.json")
        cfg = _json.load(open(p, encoding="utf-8")).get("phone", {})
    except Exception:
        pass
    cmd = ["adb"] + (["-s", cfg["adb"]] if cfg.get("adb") else []) + list(args)
    r = _sp.run(cmd, capture_output=True, timeout=timeout)
    if r.returncode and not r.stdout:  # owner 25.11: an unreachable phone is said once, plainly — not a row of empty fields
        raise RuntimeError("הטלפון לא מחובר כרגע ב-ADB: " + r.stderr.decode("utf-8", "replace").strip()[:120]
                           + " · הודעות ווצאפ, אנשי קשר ויומן זמינים בלעדיו (list_messages, phone_who, phone_events)")
    return r.stdout.decode("utf-8", "replace")


@mcp.tool()
def phone_status() -> Dict[str, Any]:
    """Phone state: battery, charging, foreground app, screen awake, network, model/Android."""
    g = lambda c: _adb("shell", c).strip()  # noqa: E731
    bat = g("dumpsys battery")
    pick = lambda k: next((l.split(":", 1)[1].strip() for l in bat.splitlines() if l.strip().startswith(k + ":")), "")  # noqa: E731
    return {"model": g("getprop ro.product.model"), "android": g("getprop ro.build.version.release"),
            "battery": pick("level"), "ac": pick("AC powered"), "usb": pick("USB powered"),
            "foreground": g("dumpsys window | grep -m1 mCurrentFocus"),
            "awake": g("dumpsys power | grep -m1 mWakefulness")}


@mcp.tool()
def phone_screenshot() -> Dict[str, Any]:
    """Screenshot of the phone to a PNG file; returns the path (read it as an image)."""
    import time
    d = _os.path.expanduser("~/phone-data/screens"); _os.makedirs(d, exist_ok=True)
    path = _os.path.join(d, time.strftime("%Y%m%d-%H%M%S") + ".png")
    r = _sp.run(["adb", "exec-out", "screencap", "-p"], capture_output=True, timeout=40)
    open(path, "wb").write(r.stdout)
    return {"path": path, "bytes": len(r.stdout)}


@mcp.tool()
def phone_notifications(limit: int = 30) -> List[Dict[str, str]]:
    """Current notification-shade items (app, title, text). Read-only."""
    import re
    out, cur, res = _adb("shell", "dumpsys notification --noredact", timeout=60), None, []
    for l in out.splitlines():
        m = re.search(r"NotificationRecord\(\w+: pkg=(\S+)", l)
        if m:
            cur = {"app": m.group(1), "title": "", "text": ""}; res.append(cur)
        elif cur:
            s = l.strip()
            if s.startswith("android.title=") and not cur["title"]:
                cur["title"] = s.split("(", 1)[-1].rstrip(")")
            elif s.startswith("android.text=") and not cur["text"]:
                cur["text"] = s.split("(", 1)[-1].rstrip(")")
    return [x for x in res if x["title"] or x["text"]][:limit]


@mcp.tool()
def phone_call_log(limit: int = 20) -> List[Dict[str, Any]]:
    """Recent calls (number, type 1=in 2=out 3=missed, time, duration sec). Numbers only; resolve names via search_contacts."""
    import re, datetime
    out = _adb("shell", f"content query --uri content://call_log/calls --projection number:type:date:duration --sort 'date DESC' | head -{int(limit)}")
    rows = []
    for m in re.finditer(r"number=(\S*?), type=(\d+), date=(\d+), duration=(\d+)", out):
        rows.append({"number": m.group(1), "type": int(m.group(2)),
                     "time": datetime.datetime.fromtimestamp(int(m.group(3)) / 1000).strftime("%Y-%m-%d %H:%M"),
                     "duration": int(m.group(4))})
    return rows


@mcp.tool()
def phone_apps() -> List[str]:
    """Third-party apps installed on the phone (package names)."""
    return [l[8:] for l in _adb("shell", "pm list packages -3").splitlines() if l.startswith("package:")]


PHONE_MEMORY_DIR = _os.environ.get("WA_PHONE_MEMORY") or "Y:/YB-bridge-memory/phone-memory"


@mcp.tool()
def phone_memory(topic: str = "") -> Dict[str, Any]:
    """Notes learned from using the phone (delivery, connectivity, notifications, volume, privacy). No topic: the index and file names; with a name (for example "connectivity"): that note."""
    d = PHONE_MEMORY_DIR
    if not _os.path.isdir(d):
        return {"error": "folder not found", "path": d}
    if not topic:
        return {"files": sorted(f for f in _os.listdir(d) if f.endswith(".md")), "index": open(_os.path.join(d, "INDEX.md"), encoding="utf-8").read()}
    name = _os.path.basename(topic).removesuffix(".md") + ".md"
    path = _os.path.join(d, name)
    if not _os.path.isfile(path):
        return {"error": "no such note", "files": sorted(f for f in _os.listdir(d) if f.endswith(".md"))}
    return {"note": name, "text": open(path, encoding="utf-8").read()}


@mcp.tool()
def phone_tools_index() -> Dict[str, List[str]]:
    """Table of contents of all bridge tools by area (WhatsApp, SMS, phone, data)."""
    return {
        "whatsapp": ["list_chats", "list_messages", "search_all", "get_message_context", "send_message (draft)", "send_file", "get_group_info", "react_to_message", "download_media"],
        "sms": ["sms_index", "sms_search", "sms_show", "sms_send.py (draft+approval)"],
        "phone": ["phone_status", "phone_screenshot", "phone_notifications", "phone_call_log", "phone_apps", "tools/phone_sync.py (files)",
                  "phone_who", "phone_calls (names)", "phone_events", "phone_search", "phone_index", "tools/phone_db.py (catalog)",
                  "phone_memory (notes learned from using the phone)", "phone_tap", "phone_swipe", "phone_key", "phone_type", "phone_click_text", "phone_open_app", "phone_kill_app", "phone_call", "phone_end_call", "phone_set_torch"],
        "data": ["list_transcripts", "list_polls", "list_drafts"],
        "gov_israel": ["gov_vehicle", "gov_company", "gov_disabled_badge", "gov_shabbat"],
        "legal": ["legal_cases", "legal_court_mail", "legal_prefile_check", "legal_search"],
        "media": ["media_sticker", "media_cut_video", "media_extract_audio", "media_auto_subtitle"],
        "documents": ["doc_render_typst", "doc_render_card"],
        "audio": ["audio_speak", "audio_briefing"],
        "calendar": ["calendar_create_ics", "calendar_add_reminder", "calendar_list_reminders"],
        "desktop": ["desktop_search_files"],
        "concierge": ["context_recommend_tools", "context_health_audit"]
    }

# owner 21.11 20:00: the bridge's browser and web search serve every AI the bridge hosts (the CLIs reach them through this server,
# the bridge's own providers through bridge_call). browser.py: Playwright + the installed Chrome, a profile of the bridge's own.
import browser as _browser  # noqa: E402


@mcp.tool()
def web_search(query: str, max_results: int = 8) -> Dict[str, Any]:
    """Search the web. Three tools in a row so it never gets stuck: LangSearch, then Tavily, then Jina."""
    return _browser.web_search(query, max_results)


@mcp.tool()
def browser_open(url: str) -> Dict[str, Any]:
    """Open a web page in the bridge's browser (a real Chrome, JavaScript runs) and return its title and text."""
    return _browser.browser_open(url)


@mcp.tool()
def browser_read() -> Dict[str, Any]:
    """The text of the page now open in the bridge's browser."""
    return _browser.browser_read()


@mcp.tool()
def browser_click(target: str) -> Dict[str, Any]:
    """Click in the bridge's browser: visible text of a link / button, or a CSS selector."""
    return _browser.browser_click(target)


@mcp.tool()
def browser_type(selector: str, text: str, submit: bool = False) -> Dict[str, Any]:
    """Type into a field of the page (CSS selector); submit=true presses Enter."""
    return _browser.browser_type(selector, text, submit)


@mcp.tool()
def browser_screenshot() -> str:
    """A screenshot of the page in the bridge's browser; returns the image path (send it with send_file)."""
    return _browser.browser_screenshot()


@mcp.tool()
def fetch_url(url: str, max_chars: int = 20000) -> str:
    """Read a web page as plain text, quickly and without a browser (static pages; for JavaScript pages use browser_open)."""
    import importlib.util as _ilu, os as _o
    spec = _ilu.spec_from_file_location("bridge_direct", _o.path.join(_o.path.dirname(_o.path.dirname(_o.path.abspath(__file__))), "agent", "bridge_direct.py"))
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.tool_fetch_url(url, max_chars)


# ---------- New bridge power tools (Yakir 25.11) ----------
import sys as _sys
_tools_dir = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "tools")
if _tools_dir not in _sys.path:
    _sys.path.insert(0, _tools_dir)

import gov_israel as _gov
import phone_control as _phone_ctl
import legal_net_mishpat as _legal
import media_editor as _media
import doc_twins as _doc_twins
import audio_digest as _audio
import calendar_reminders as _cal
import desktop_search as _dsearch
import context_optimizer as _copt


@mcp.tool()
def gmail_search(query: str, limit: int = 15, account: str = "") -> Any:
    """חיפוש בכל תיבות המייל של יקיר שמחוברות לגשר (ברירת מחדל account="all"; כל תוצאה מסומנת ב-"account" = מאיזו תיבה, למשל work = yakirb@4-mine.com, personal = wallaboohi@gmail.com). אפשר לצמצם לתיבה אחת. תחביר ג'ימייל: from:, subject:, newer_than:7d, has:attachment. מחזיר מזהה, תאריך, שולח ונושא. בתשובה ליקיר תמיד ציין מאיזו תיבה כל מייל."""
    return _gmail("search", account or "all", query, str(max(1, min(int(limit or 15), 500))))  # owner 28.11: no tight cap on taking messages out of the mail


@mcp.tool()
def gmail_read(message_id: str, account: str = "") -> Any:
    """קריאת מייל אחד מלא (כותרות וגוף הטקסט) לפי המזהה מ-gmail_search. account ריק = הגשר מוצא לבד באיזו תיבה המייל נמצא."""
    return _gmail("read", account or "", message_id)


@mcp.tool()
def gmail_attachments(message_id: str, account: str = "") -> Any:
    """הורדת הקבצים המצורפים של מייל לתיקייה מקומית (agent/inbox/mail/<id>); מחזיר את הנתיבים."""
    import os
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "agent", "inbox", "mail", message_id)
    return _gmail("attachments", account or "", message_id, out)


@mcp.tool()
def gmail_draft(to: str, subject: str, body: str, account: str = "") -> Any:
    """טיוטת מייל בתיבה של יקיר — לא נשלחת. הגשר מפרסם עליה כרטיס אישור בווצאפ, והיא נשלחת רק כשיקיר עונה לכרטיס 'שלח'. אף פעם אל תכתוב שהמייל נשלח. account = מאיזו תיבה לשלוח (work / personal / ...; ריק = work). כשעונים למייל, שלח מאותה תיבה שבה הוא התקבל (ה-account מהחיפוש)."""
    import os, tempfile
    f = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
    f.write(body or "")
    f.close()
    try:
        return _gmail("draft", account or "", to, subject, f.name)
    finally:
        os.unlink(f.name)


def _mail_boxes(account: str) -> List[str]:
    if account and account != "all":
        return [account]
    r = _gmail("accounts")
    return (r[0].get("accounts") if r and isinstance(r[0], dict) else []) or []


@mcp.tool()
def gmail_newsletters(days: int = 30, account: str = "all") -> Any:
    """דיוור שמגיע לתיבות של יקיר: לכל שולח רשימת תפוצה - כמה מיילים ב-N הימים האחרונים, כמה לא נפתחו, ואיך מבטלים (one_click/mailto/link).
    מסומן לפי תיבה. לקריאה בלבד; ביטול מינוי נעשה רק דרך כרטיס בווצאפ (יקיר עונה 'בטל מינוי N')."""
    out = []
    for acc in _mail_boxes(account):
        for g in _gmail("newsletters", acc, str(max(1, min(int(days or 30), 180))), "2", timeout=600) or []:
            if isinstance(g, dict):
                g["account"] = acc
            out.append(g)
    return out


@mcp.tool()
def gmail_label(label: str, query: str, limit: int = 300, account: str = "all") -> Any:
    """מוסיף תווית ג'ימייל (נוצרת אם חסרה) לכל המיילים שתואמים לחיפוש, בכל התיבות או באחת. לא מוחק ולא מזיז. רק כשיקיר ביקש סידור בתוויות.
    לכלל קבוע (כל יום אוטומטית) - config "mail_labels": {"<תווית>": "<חיפוש>"}."""
    return [x for acc in _mail_boxes(account) for x in (_gmail("label", acc, label, query, str(max(1, min(int(limit or 300), 2000))), timeout=600) or [])]


@mcp.tool()
def gmail_send_attachments(message_id: str, name_contains: str = "", account: str = "") -> Any:
    """שולח ליקיר לווצאפ (לקבוצת Claude שלו) את הקבצים המצורפים של מייל, לפי המזהה מ-gmail_search. name_contains מסנן לפי חלק משם הקובץ.
    account ריק = הגשר מוצא באיזו תיבה המייל. דוגמה: "שלח לי את החשבונית מהמייל של X" -> gmail_search ואז הכלי הזה."""
    import json, os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(root, "agent", "inbox", "mail", str(message_id))
    files = [f for f in (_gmail("attachments", account or "", str(message_id), out) or []) if isinstance(f, str) and os.path.isfile(f)]
    if name_contains:
        files = [f for f in files if name_contains.lower() in os.path.basename(f).lower()]
    if not files:
        return {"sent": 0, "note": "no attachments matched"}
    try:
        owner = json.load(open(os.path.join(root, "agent", "config.json"), encoding="utf-8"))["claude_group"]
    except (OSError, ValueError, KeyError):
        return {"error": "the owner's group (config claude_group) is not set"}
    sent = []
    for f in files[:10]:
        ok, msg = whatsapp_send_file(owner, f)
        sent.append({"file": os.path.basename(f), "ok": ok, "status": msg})
    return {"sent": sum(1 for x in sent if x["ok"]), "files": sent}


def _identity(*args: str) -> Any:
    import json, os, subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([_sys.executable, "-I", "-X", "utf8", os.path.join(root, "tools", "identity.py"), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120, cwd=root, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        return json.loads(r.stdout)
    except ValueError:
        return (r.stdout or "").strip() or {"error": (r.stderr or "")[-300:]}


@mcp.tool()
def identity_who(name_or_nickname: str) -> Any:
    """מי זה: כל הזהויות שהשם/הכינוי/הטלפון/המייל מצביע עליהן, עם כל השמות והכינויים, וכמה מקורות מאשרים כל זהות (confirmations). אם יש warning (זיהוי חלקי, או כמה אנשים באותו שם) — אמור אותו ליקיר ובקש אישור לפני פעולה. (מקרא הזהויות של הגשר, מכל המקורות:
    קובץ החברה, אנשי קשר בטלפון ובגוגל, ווצאפ, שמות שיחות, ומה שיקיר לימד). דוגמה: "בקטוס" -> ריף."""
    return _identity("who", name_or_nickname)


@mcp.tool()
def identity_alias_add(person: str, aliases: List[str]) -> Any:
    """לימוד כינוי: person = שם/טלפון/מייל שהגשר כבר מכיר, aliases = שמות נוספים של אותו אדם. קרא לזה בכל פעם שיקיר מתאר אדם בשם או
    כינוי חדש ("X זה בעצם Y", "ריפוש = ריף"). נשמר לתמיד ונכנס למקרא הזהויות בבנייה הבאה (עד 30 דק')."""
    return _identity("alias-add", person, *[a for a in (aliases or []) if a])


@mcp.tool()
def identity_alias_remove(alias: str, person: str = "") -> Any:
    """הסרת כינוי שנלמד בטעות (רק כשיקיר ביקש: "הסר את הכינוי X", "X זה לא Y"). person ריק = מכולם. לא יילמד שוב."""
    return _identity("alias-remove", alias, *([person] if person else []))


@mcp.tool()
def important_people() -> Any:
    """האנשים החשובים של יקיר - רשימה אחת לכל ההתראות של הגשר (שיחה שלא נענתה, הודעת ווצאפ, SMS, מייל), עם הטלפונים והמיילים שלהם
    (המיילים נאספים מאנשי הקשר בגוגל ובטלפון)."""
    return _identity("important")


@mcp.tool()
def important_add(name: str = "", phones: List[str] = None, emails: List[str] = None, why: str = "") -> Any:
    """הוספה/עדכון של אדם חשוב (רק כשיקיר ביקש: "הוסף את X לחשובים"). שם, טלפונים (972...), מיילים, ולמה. נכנס לתוקף תוך 10 דקות בכל ההתראות."""
    import json
    return _identity("important-add", json.dumps({"name": name, "phones": phones or [], "emails": emails or [], "why": why}, ensure_ascii=False))


@mcp.tool()
def important_remove(name_or_phone_or_email: str) -> Any:
    """הסרת אדם מרשימת החשובים (רק כשיקיר ביקש)."""
    return _identity("important-remove", name_or_phone_or_email)


@mcp.tool()
def who_is_email(address: str) -> Any:
    """מי זה לפי כתובת מייל: השם שהגשר מכיר (אנשים חשובים, אנשי קשר בגוגל ובטלפון)."""
    return _identity("email", address)


def _gw(*args: str, timeout: int = 180) -> Any:
    import json, os, subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    py = os.path.join(root, "agent", ".venv", "Scripts", "python.exe")
    r = subprocess.run([py if os.path.exists(py) else _sys.executable, "-X", "utf8", os.path.join(root, "tools", "gworkspace.py"), *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, cwd=root,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = []
    for line in (r.stdout or "").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out if out or r.returncode == 0 else {"error": (r.stderr or "")[-300:]}


@mcp.tool()
def tasks_list(account: str = "all") -> Any:
    """המשימות הפתוחות של יקיר ב-Google Tasks בכל החשבונות (באיחור ראשונות), כל אחת עם החשבון והרשימה שלה."""
    return _gw("tasks", account or "all")


@mcp.tool()
def task_add(title: str, due: str = "", notes: str = "", account: str = "") -> Any:
    """משימה חדשה ב-Google Tasks ("תזכיר לי לעשות X", "תוסיף משימה"). due = YYYY-MM-DD. account ריק = work; משימה פרטית -> "personal".
    מסונכרן לטלפון של יקיר (אפליקציית Tasks / היומן)."""
    return _gw("task-add", account or "", title, due or "", notes or "")


@mcp.tool()
def task_done(task_id: str, account: str = "", list_id: str = "") -> Any:
    """סימון משימה כבוצעה (task_id ו-list_id מ-tasks_list)."""
    return _gw("task-done", account or "", task_id, *([list_id] if list_id else []))


@mcp.tool()
def agenda(days: float = 1, account: str = "all") -> Any:
    """מה ביומן: האירועים בכל היומנים של כל החשבונות מעכשיו ל-N ימים (ברירת מחדל 1), עם שעה, מקום, קישור ומשתתפים. "מה יש לי היום/השבוע"."""
    return _gw("agenda", str(max(0.01, min(float(days or 1), 60))), account or "all")


@mcp.tool()
def drive_search(query: str, limit: int = 15, account: str = "all") -> Any:
    """חיפוש בגוגל דרייב של כל החשבונות לפי תוכן (טקסט מלא, כולל PDF סרוקים) ושם. מחזיר שם, סוג, תאריך שינוי, בעלים, קישור ו-id."""
    return _gw("drive-search", query, str(max(1, min(int(limit or 15), 50))), account or "all")


@mcp.tool()
def drive_send(file_id: str, account: str = "") -> Any:
    """מוריד קובץ מהדרייב (מסמך/גיליון גוגל מיוצא ל-PDF/XLSX) ושולח אותו ליקיר לווצאפ, לקבוצת Claude שלו. file_id מ-drive_search."""
    import json, os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    got = _gw("drive-get", account or "", file_id, os.path.join(root, "agent", "inbox", "drive"), timeout=300)
    path = (got[0] or {}).get("file") if isinstance(got, list) and got else None
    if not path or not os.path.isfile(path):
        return {"error": "download failed", "detail": got}
    owner = json.load(open(os.path.join(root, "agent", "config.json"), encoding="utf-8"))["claude_group"]
    ok, msg = whatsapp_send_file(owner, path)
    return {"sent": ok, "file": os.path.basename(path), "status": msg}


@mcp.tool()
def expenses_month(month: str = "") -> Any:
    """הוצאות חודש (YYYY-MM, ברירת מחדל החודש הקודם) מתוך החשבוניות במייל, לפי ספק, מול החודש שלפניו.
    חובה (יקיר 28.11): כשמוסרים סכום — תמיד עם התשלומים שמאחוריו (payments: תאריך, מספר חשבונית, קבצים) ועם כל warnings. אף פעם לא סכום בלי מקור."""
    return _gw("expenses", *([month] if month else []))


@mcp.tool()
def calendar_events(days: int = 7, query: str = "", account: str = "") -> Any:
    """האירועים ביומני גוגל של יקיר מעכשיו ל-N ימים (ברירת מחדל 7), אפשר לסנן במילה."""
    return _gmail("events", account or "", str(max(1, min(int(days or 7), 120))), *([query] if query else []))


@mcp.tool()
def calendar_add(title: str, start: str, end: str, description: str = "", account: str = "") -> Any:
    """הוספת אירוע ליומן גוגל הראשי של יקיר. start/end: YYYY-MM-DDTHH:MM (שעון ישראל) או YYYY-MM-DD ליום שלם. רק כשיקיר ביקש."""
    return _gmail("add_event", account or "", title, start, end, description or "")


@mcp.tool()
def phone_access(action: str = "status", text: str = "") -> Any:
    """הדלת היחידה של הגשר לטלפון של יקיר (הרשאה קבועה מיקיר 28.11: הגשר וכל ספק מדליקים מסך ופותחים נעילה בהוראתו, בלי לשאול שוב).
    action: status = כל ערוצי הגישה ומצב המסך; ensure = להרים את כל הערוצים, להדליק מסך ולפתוח נעילה (להריץ לפני כל עבודה בטלפון);
    wake / unlock = הדלקה / פתיחה; shizuku = להפעיל את שירות Shizuku אם לא רץ; termux = להרים sshd ומאזין ntfy; calibrate = כיול מחדש; tap = לחיצה על כפתור לפי הטקסט שלו (text); nav = home|back|recents|drawer|notifications|quicksettings|volume [up|down|N]|screenshot (ב-text); map = מפת הטלפון המלאה; monitor = קריאת מצב (סוללה, חום, אחסון, זיכרון, אפליקציות) עם התראות; report = סיכום היום; optimize = הצעות שיפור (בלי לשנות); notifications = ההתראות הנוכחיות בטלפון; extra = vibrate [ms] | speak <טקסט> | photo [front|back] | battery | location | install <נתיב apk> (ב-text: "vibrate 300").
    קוד הפתיחה סודי ונשאר בקובץ הסודות; לא לכתוב אותו בהודעות."""
    import json, os, subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    a = (action or "status").strip().lower()
    if a not in ("status", "ensure", "wake", "unlock", "shizuku", "calibrate", "tap", "channels", "termux", "nav", "map", "monitor", "report", "optimize", "notifications", "extra"):
        return {"error": "action must be status|ensure|wake|unlock|shizuku|termux|calibrate|tap|channels|nav|map|monitor|report|optimize|notifications|extra"}
    script = "phone_map.py" if a in ("map", "monitor", "report", "optimize") else "phone_access.py"
    cmd = [_sys.executable, "-I", "-X", "utf8", os.path.join(root, "tools", script), a] + (text.split(" ", 1) if a in ("extra", "nav") and text else ([text] if a == "tap" and text else []))
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=420, cwd=root,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = (r.stdout or "").strip().splitlines()
    try:
        return json.loads(out[-1]) if out else {"error": (r.stderr or "no output")[-300:]}
    except ValueError:
        return {"raw": " ".join(out)[-400:]}


@mcp.tool()
def phone_audio(action: str = "status", arg: str = "") -> Any:
    """אוזני הגשר בטלפון: הקלטת שיחות (סלולר, ווצאפ ושאר VoIP) ורשמקול דרך scrcpy מהמחשב, בלי אפליקציה בטלפון; ניקוי רעש ותמלול עברי; תקציר יומי.
    action: start = להתחיל הקלטת רשמקול (arg = שם; ממשיכה עד stop); stop = לעצור (וקובץ תקין); status = מה מקליט ומה ממתין לתמלול; transcribe = לתמלל מה שהוקלט;
    search = חיפוש טקסט מלא בכל התמלולים של כל ההקלטות (arg = הטקסט), summary = סיכום רזה של היום (שיחות ווצאפ, רגילות, קטעי רקע ענייניים, דורשים התייחסות), build = בניית אריזות הקשר עם סיכום ושורה תחתונה, reindex = בניית האינדקס מחדש.
    digest = קובץ היום (arg = תאריך YYYY-MM-DD, ריק = היום): כל ההקלטות עם התמלול המלא ומשימות/תזכורות שהקוד זיהה. מאזין השיחות האוטומטי (watch) מופעל רק באישור יקיר."""
    import json, os, subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    a = (action or "status").strip().lower()
    venv = os.path.join(root, "agent", ".venv", "Scripts", "python.exe")
    if a in ("search", "summary", "build", "reindex", "facts", "contradictions"):  # אינדקס ואריזות הקשר מהקלטות (tools/phone_packs.py), יקיר 28.11
        cmd = [venv if os.path.exists(venv) else _sys.executable, "-I", "-X", "utf8", os.path.join(root, "tools", "phone_packs.py"), a] + ([arg] if arg else [])
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, cwd=root, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return {"output": (r.stdout or "").strip()[-5000:], "error": (r.stderr or "")[-300:] if r.returncode else ""}
    if a not in ("start", "stop", "status", "transcribe", "digest"):
        return {"error": "action must be start|stop|status|transcribe|digest|search|summary|build|reindex"}
    cmd = [venv if os.path.exists(venv) else _sys.executable, "-I", "-X", "utf8", os.path.join(root, "tools", "phone_audio.py"), a] + ([arg] if arg else [])
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1500, cwd=root, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = (r.stdout or "").strip().splitlines()
    try:
        return json.loads(out[-1]) if out else {"error": (r.stderr or "no output")[-300:]}
    except ValueError:
        return {"raw": " ".join(out)[-400:]}


@mcp.tool()
def bridge_run(id: str = "list", args: str = "", approved: bool = False) -> Any:
    """ארגז הסקריפטים של הגשר: פעולות קבועות שרצות בקוד, בלי בינה, בקריאה אחת (חיבור לטלפון ולמחשבים, בדיקות מצב, קטלוג, בדיקת חוקים ועוד).
    id = "list" מציג את כל הפעולות (▶ read = קריאה בלבד, ▶ act = משנה מצב ודורשת approved=true אחרי שיקיר אישר בשיחה, תיעוד = בלי הרצה); id = מזהה פעולה מריץ אותה.
    args = ארגומנטים נוספים מופרדים ברווח (לפעולות שמקבלות). הוספה ועריכה של פעולות: עורף הכלים (מפת ההקשרים, חדר הכלים), agent/home/context/runbooks.json.
    פעולה חדשה שמוסיפים שם זמינה כאן מיד, בלי לשנות קוד."""
    import json, os, subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    venv = os.path.join(root, "agent", ".venv", "Scripts", "python.exe")
    a = (id or "list").strip()
    cmd = [venv if os.path.exists(venv) else _sys.executable, "-I", "-X", "utf8", os.path.join(root, "tools", "runbook.py")]
    if a == "list":
        cmd += ["list"]
    else:
        cmd += ["run", a] + (["--approved"] if approved else []) + (["--"] + args.split() if args.strip() else [])
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, cwd=root, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return {"ok": r.returncode == 0, "output": (r.stdout or "").strip()[-6000:], "error": (r.stderr or "")[-300:] if r.returncode else ""}


@mcp.tool()
def google_api(service: str, version: str, method: str, params: str = "{}", account: str = "personal") -> Any:
    """שליטה מלאה בגוגל של יקיר דרך הטוקן של התיבה: Drive (drive v3), Docs (docs v1), Sheets (sheets v4), Slides (slides v1), Tasks (tasks v1), Contacts (people v1),
    Calendar (calendar v3), Gmail (gmail v1). method = נתיב המשאבים והשיטה, למשל files.list או spreadsheets.values.get או people.connections.list; params = JSON של הפרמטרים.
    קריאה, יצירה ועדכון פתוחים. מחיקה ושליחה חסומות כאן: מייל נשלח רק דרך gmail_draft וכרטיס האישור בווצאפ, ולא מוחקים (מעבירים לסל)."""
    import json, os, subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    venv = os.path.join(root, "agent", ".venv", "Scripts", "python.exe")
    try:
        json.loads(params or "{}")
    except ValueError:
        return {"error": "params must be a JSON object"}
    r = subprocess.run([venv if os.path.exists(venv) else _sys.executable, "-I", "-X", "utf8", os.path.join(root, "tools", "google_api.py"), "call", account, service, version, method, params or "{}"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, cwd=root, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        return {"error": (r.stderr or r.stdout)[-500:]}
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"raw": r.stdout[-3000:]}


@mcp.tool()
def mail_export(query: str, account: str = "", limit: int = 0, outdir: str = "") -> Any:
    """הוצאת הודעות מהמייל בלי תקרה: כל דפי החיפוש של ג'ימייל, כל הודעה במלואה (json) ועותק טקסט, ל-Y:/YB-bridge-memory/mail-export/<תיבה>/<תאריך> (או outdir).
    limit=0 = הכל. account ריק = תיבת העבודה אם מחוברת, אחרת האישית. מחזיר כמה יוצאו והתיקייה."""
    import json, os, subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    venv = os.path.join(root, "agent", ".venv", "Scripts", "python.exe")
    acc = account or ("work" if os.path.exists(os.path.join(root, "secrets", "gmail-work.json")) else "personal")
    r = subprocess.run([venv if os.path.exists(venv) else _sys.executable, "-I", "-X", "utf8", os.path.join(root, "tools", "google_api.py"), "export", acc, query, outdir, str(int(limit or 0))],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600, cwd=root, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        return json.loads((r.stdout or "").strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": (r.stderr or r.stdout)[-400:]}


def _invoice(*args: str) -> Any:
    import json, os, subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([_sys.executable, "-I", "-X", "utf8", os.path.join(root, "tools", "invoice_index.py"), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120, cwd=root, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = []
    for line in (r.stdout or "").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out or {"error": (r.stderr or r.stdout or "no results")[-300:]}


@mcp.tool()
def invoice_search(query: str, limit: int = 10) -> Any:
    """חיפוש בחשבוניות ובקבלות של יקיר מכל תיבות המייל, לפי משמעות: שם ספק, נושא, מילים מתוך החשבונית עצמה (טקסט ה-PDF או OCR עברית+אנגלית).
    מחזיר ספק, תאריך, סכום, מטבע, מספר, תיבה, נתיב הקובץ וקטע רלוונטי. לשאלות כמו "החשבונית של X", "כמה עלה Y". מקור: agent/invoices.db."""
    return _invoice("search", str(query or ""), str(max(1, min(int(limit or 10), 50))))


@mcp.tool()
def invoice_summary(vendor: str = "", month: str = "", account: str = "") -> Any:
    """סיכום חשבוניות: סכום וכמות לפי ספק, חודש (YYYY-MM) ותיבה. לשאלות כמו "כמה שילמתי לאנתרופיק השנה", "מה ההוצאות בנובמבר".
    הסכומים נקראו מהמסמך בקוד (לא תמיד מדויק: ציין שזה מה שנקרא מהחשבונית, ובספק פתח עם invoice_show)."""
    args = ["summary"] + (["--vendor", vendor] if vendor else []) + (["--month", month] if month else []) + (["--account", account] if account else [])
    return _invoice(*args)


@mcp.tool()
def invoice_show(file: str) -> Any:
    """כל מה שידוע על חשבונית אחת (לפי נתיב או חלק ממנו): השדות שנקראו, המייל שבו הגיעה והטקסט המלא שלה."""
    return _invoice("show", str(file or ""))


@mcp.tool()
def nas_search(query: str, limit: int = 15) -> Any:
    """חיפוש בקבצים של יקיר על ה-NAS (השרת 10.0.0.154, שיתוף YAKIR) לפי מילים בשם, בנתיב ובתוכן של קבצי טקסט קטנים. קריאה בלבד; מחזיר נתיב, גודל ותאריך.
    האינדקס נבנה ב-tools/nas_index.py (build) ושמור ב-Y:. אם האינדקס ריק או ישן, אמור זאת במקום להמציא."""
    import json, os, subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([_sys.executable, "-I", "-X", "utf8", os.path.join(root, "tools", "nas_index.py"), "search", str(query or ""), str(max(1, min(int(limit or 15), 50)))],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, cwd=root,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = (r.stdout or "").strip()
    return out or {"error": (r.stderr or "no results")[-300:]}


@mcp.tool()
def gmail_trash(message_ids: List[str], account: str = "") -> Any:
    """הצעה להעביר מיילים לפח (לפי מזהים מ-gmail_search, עד 100). שום דבר לא נמחק כאן: הגשר מפרסם כרטיס בווצאפ עם הרשימה, והמיילים עוברים לפח
    של ג'ימייל (30 יום לשחזור) רק כשיקיר עונה לכרטיס 'מחק'. אף פעם אל תכתוב שהמיילים נמחקו."""
    ids = [str(i).strip() for i in (message_ids or []) if str(i).strip()][:100]
    if not ids:
        return {"error": "no message ids"}
    return _gmail("trash_propose", account or "", *ids, timeout=300)


@mcp.tool()
def gmail_archive(query: str, limit: int = 200, account: str = "") -> Any:
    """סדר בתיבה: מוציא מתיבת הדואר הנכנס (ארכיון, לא מחיקה) את כל המיילים שתואמים לחיפוש ג'ימייל, עד limit (ברירת מחדל 200, עד 1000).
    ברירת מחדל: כל התיבות (account="all"), התוצאה לפי תיבה. רק כשיקיר ביקש סדר/ארכוב. דוגמה: "in:inbox category:promotions older_than:30d"."""
    return _gmail("archive", account or "all", query, str(max(1, min(int(limit or 200), 1000))), timeout=600)


@mcp.tool()
def gov_vehicle(plate: str) -> Dict[str, Any]:
    """פרטי רכב מלאים ממאגר כלי רכב פעילים ברישוי (יצרן, דגם, שנתון, תוקף טסט, בעלות, תו נכה)."""
    return _gov.vehicle_info(plate)


@mcp.tool()
def gov_company(query: str) -> Dict[str, Any]:
    """פרטי חברה מרשם החברות של רשות התאגידים לפי שם או ח.פ (סטטוס פעילה/בפירוק, כתובת, תאריך התאגדות)."""
    return _gov.company_info(query)


@mcp.tool()
def gov_disabled_badge(plate: str) -> Dict[str, Any]:
    """בדיקה האם קיים תו נכה לרכב במאגר הרשמי של משרד התחבורה."""
    return _gov.disabled_badge(plate)


@mcp.tool()
def gov_shabbat(city: str = "IL-Jerusalem") -> Dict[str, Any]:
    """זמני כניסת ויציאת שבת, פרשת שבוע ותאריך עברי (IL-Jerusalem, IL-Tel_Aviv, IL-Haifa, IL-Beer_Sheva)."""
    return _gov.jewish_calendar(city)


@mcp.tool()
def phone_tap(x: int, y: int) -> Dict[str, Any]:
    """לחיצה על נקודה ספציפית במסך הטלפון (X, Y) דרך ADB."""
    return _phone_ctl.phone_tap(x, y)


@mcp.tool()
def phone_swipe(x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300) -> Dict[str, Any]:
    """גלילה או משיכה בין שתי נקודות במסך הטלפון."""
    return _phone_ctl.phone_swipe(x1, y1, x2, y2, duration_ms)


@mcp.tool()
def phone_key(key_name: str) -> Dict[str, Any]:
    """לחיצה על מקש מערכת או חומרה בטלפון (home, back, recent, power, enter, volume_up, volume_down)."""
    return _phone_ctl.phone_key(key_name)


@mcp.tool()
def phone_type(text: str) -> Dict[str, Any]:
    """הקלדת טקסט בטלפון (תומך באופן מלא בעברית, רווחים ותווים מיוחדים)."""
    return _phone_ctl.phone_type(text)


@mcp.tool()
def phone_click_text(label: str) -> Dict[str, Any]:
    """איתור אלמנט במסך המכיל את הטקסט המבוקש ולחיצה עליו בדיוק (UI Dump & Click)."""
    return _phone_ctl.phone_click_text(label)


@mcp.tool()
def phone_open_app(query: str) -> Dict[str, Any]:
    """פתיחת אפליקציה בטלפון לפי שם (whatsapp, waze, chrome, settings, camera...) או Package Name."""
    return _phone_ctl.phone_open_app(query)


@mcp.tool()
def phone_kill_app(package_name: str) -> Dict[str, Any]:
    """סגירה מאולצת של אפליקציה בטלפון (force-stop)."""
    return _phone_ctl.phone_kill_app(package_name)


@mcp.tool()
def phone_call(number: str) -> Dict[str, Any]:
    """חיוג ישיר למספר טלפון מהמכשיר."""
    return _phone_ctl.phone_call(number)


@mcp.tool()
def phone_end_call() -> Dict[str, Any]:
    """ניתוק שיחה נוכחית בטלפון."""
    return _phone_ctl.phone_end_call()


@mcp.tool()
def phone_set_torch(enable: bool = True) -> Dict[str, Any]:
    """הדלקה או כיבוי של פנס הטלפון (Torch)."""
    return _phone_ctl.phone_set_torch(enable)


@mcp.tool()
def legal_cases() -> Dict[str, Any]:
    """סטטוס תיקים פעילים בנט המשפט (תלה"מ 69904-08-26, תלה"מ 23735-10-26) ואזהרת תיקים סגורים."""
    return _legal.list_active_cases()


@mcp.tool()
def legal_court_mail(limit: int = 15) -> List[Dict[str, Any]]:
    """הודעות דואר ועדכונים אחרונים מבית המשפט ומנט המשפט."""
    return _legal.court_mail_recent(limit)


@mcp.tool()
def legal_prefile_check(case_number: str, doc_name: str, doc_path: Optional[str] = None) -> Dict[str, Any]:
    """בדיקת פקיד הגשות לפני הגשה לנט המשפט (מונע הגשות שגויות לתיקים סגורים, מאמת נספחים ואגרה)."""
    return _legal.prefile_check(case_number, doc_name, doc_path)


@mcp.tool()
def legal_search(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    """חיפוש טקסט חופשי במסמכי התיק המשפטי, סיכומים, פרוטוקולים והחלטות."""
    return _legal.legal_search(query, limit)


@mcp.tool()
def media_sticker(image_path: str, remove_bg: bool = True, caption: str = "") -> Dict[str, Any]:
    """המרת כל תמונה למדבקת WhatsApp (קובץ WebP 512x512 עם שקיפות והסרת רקע)."""
    return _media.make_whatsapp_sticker(image_path, remove_bg=remove_bg, caption=caption)


@mcp.tool()
def media_cut_video(video_path: str, start_sec: float, duration_sec: float) -> Dict[str, Any]:
    """חיתוך מקטע מסרטון וידאו במהירות וללא קידוד מחדש (Stream Copy)."""
    return _media.cut_video(video_path, start_sec, duration_sec)


@mcp.tool()
def media_extract_audio(video_path: str, out_format: str = "mp3") -> Dict[str, Any]:
    """חילוץ פס קול מתוך סרטון וידאו לקובץ אודיו עצמאי (mp3 / ogg)."""
    return _media.extract_audio(video_path, out_format)


@mcp.tool()
def media_auto_subtitle(video_path: str) -> Dict[str, Any]:
    """תמלול וידאו בעברית עם Whisper והטבעת כתוביות צרובות ויפהפיות על גבי הסרטון."""
    return _media.auto_subtitle_video(video_path)


@mcp.tool()
def doc_render_typst(content_or_file: str, title: str = "") -> Dict[str, Any]:
    """הפקת מסמך או דוח PDF מעוצב ברמה טיפוגרפית גבוהה באמצעות מנוע Typst עם תמיכה מלאה בעברית."""
    return _doc_twins.typst_render(content_or_file, title=title)


@mcp.tool()
def doc_render_card(html_body: str, width: int = 800) -> Dict[str, Any]:
    """הפקת כרטיס מידע ויזואלי (Infographic Card) כתמונת PNG חדה לשיתוף בווצאפ באמצעות Playwright."""
    return _doc_twins.render_html_card(html_body, width=width)


@mcp.tool()
def audio_speak(text: str, voice: str = "he-IL-AvriNeural", use_nikud: bool = False) -> Dict[str, Any]:
    """המרת טקסט לקריינות עברית טבעית (TTS) ושמירה כקובץ שמע לווצאפ (Opus .ogg)."""
    return _audio.text_to_speech(text, voice=voice, use_nikud=use_nikud)


@mcp.tool()
def audio_briefing(headline: str, items: List[str]) -> Dict[str, Any]:
    """יצירת מהדורת שמע יומית אחת המרכזת את תמצית הבוקר/היום כהודעה קולית לווצאפ."""
    return _audio.create_voice_briefing(headline, items)


@mcp.tool()
def calendar_create_ics(title: str, start_iso: str, end_iso: Optional[str] = None, location: str = "", description: str = "") -> Dict[str, Any]:
    """יצירת קובץ זימון פגישה (.ics) לשיתוף בווצאפ (נפתח בלחיצה אחת ביומן המקבל)."""
    return _cal.create_ics_invite(title, start_iso, end_iso, location, description)


@mcp.tool()
def calendar_add_reminder(title: str, due_time_iso: str, context: str = "") -> Dict[str, Any]:
    """הוספת תזכורת מתוזמנת למערכת ה-SQLite של הגשר."""
    return _cal.add_reminder(title, due_time_iso, context)


@mcp.tool()
def calendar_list_reminders() -> List[Dict[str, Any]]:
    """הצגת רשימת התזכורות הממתינות במערכת."""
    return _cal.list_reminders()


@mcp.tool()
def desktop_search_files(query: str, limit: int = 15) -> Dict[str, Any]:
    """חיפוש קבצים מיידי בכל המחשב לפי שם או סיומת (Everything CLI + חיפוש מקומי)."""
    return _dsearch.search_files(query, limit)


@mcp.tool()
def context_recommend_tools(query: str, top_k: int = 5) -> Dict[str, Any]:
    """המלצה פרואקטיבית על כלים רלוונטיים בארגז הכלים של הגשר עבור משימה או בקשה נתונה."""
    return _copt.recommend_tools(query, top_k)


@mcp.tool()
def context_health_audit() -> Dict[str, Any]:
    """בדיקת בריאות ואיכות ההקשר המוזרק של הגשר וחלוקת ציון איכות."""
    return _copt.audit_context_health()


# Expose ASGI app for uvicorn
app = mcp.http_app()


# owner 25.11: the run stays the LAST line of the file. It stood in the middle (line 387), so over stdio the 13 tools written
# after it (web_search, browser_*, phone_screenshot, phone_notifications...) were never registered — no AI of the bridge had them.
if __name__ == "__main__":
    # Initialize and run the server
    mcp.run(transport='stdio')
