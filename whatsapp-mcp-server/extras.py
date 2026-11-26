"""Extra read/act functions for the MCP server, backed by the enhanced bridge and the agent's database."""
import json
import os
import sqlite3
from typing import Any, Dict, List, Optional

import requests

from whatsapp import TOOL_ROOT, WHATSAPP_API_BASE_URL, _auth, _bridge_read, _on_laptop, _remote_call

ROOT = TOOL_ROOT
AGENT_DB = os.path.join(ROOT, "agent", "agent.db")
CHAT_SCOPE = os.environ.get("WA_CHAT_SCOPE", "").strip()


def _agent_rows(sql: str, args=()) -> List[Dict[str, Any]]:
    """Read only agent-owned transcripts; WhatsApp account data must go through the bridge API."""
    if not os.path.exists(AGENT_DB):
        return []
    con = sqlite3.connect(f"file:{AGENT_DB}?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, args)]
    except sqlite3.OperationalError:
        return []
    finally:
        con.close()


def status() -> Dict[str, Any]:
    try:
        if _on_laptop():
            return _remote_call("status", {})
        data = requests.get(f"{WHATSAPP_API_BASE_URL}/status", headers=_auth(), timeout=10).json()
        if CHAT_SCOPE:
            # Connection health is global; owner activity, counters, and pending drafts are not.
            return {key: data[key] for key in ("connected", "connected_since") if key in data}
        return data
    except Exception as e:
        return {"error": str(e)}


def group_info(chat_jid: str) -> Dict[str, Any]:
    if CHAT_SCOPE and chat_jid != CHAT_SCOPE:
        return {"error": "הקבוצה מחוץ להרשאת הקריאה של השיחה הזו"}
    return _group_request("group_info", {"jid": chat_jid})


def set_group_name(chat_jid: str, name: str) -> Dict[str, Any]:
    chat_jid = chat_jid.strip()
    name = name.strip()
    if CHAT_SCOPE and chat_jid != CHAT_SCOPE:
        return {"success": False, "error": "הקבוצה מחוץ להרשאת השינוי של השיחה הזו"}
    if not chat_jid.endswith("@g.us") or not chat_jid[:-5]:
        return {"success": False, "error": "נדרש מזהה של קבוצת WhatsApp"}
    if not name or len(name) > 100:
        return {"success": False, "error": "שם הקבוצה חייב להכיל 1–100 תווים"}
    return _group_request("set_group", {"jid": chat_jid, "name": name})


def _group_request(endpoint: str, payload: Dict[str, str]) -> Dict[str, Any]:
    try:
        response = requests.post(f"{WHATSAPP_API_BASE_URL}/{endpoint}", json=payload, headers=_auth(), timeout=40)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as e:
        return {"success": False, "error": str(e)}


def _visible_ids() -> set:
    """Scoped conversation: ids of messages from others (the owner's own messages stay hidden)."""
    return {r["id"] for r in _bridge_read("messages", chat_jid=CHAT_SCOPE, limit=500, page=0,
                                          after="", before="", sender="", query="") if not r.get("is_from_me")}


def transcripts(query: Optional[str], chat_jid: Optional[str], limit: int) -> List[Dict[str, Any]]:
    if CHAT_SCOPE and chat_jid and chat_jid != CHAT_SCOPE:
        return []
    chat_jid = CHAT_SCOPE or chat_jid
    sql, args = "SELECT id, chat_jid, sender, ts, text FROM transcripts WHERE 1=1", []
    if query:
        sql += " AND text LIKE ?"
        args.append(f"%{query}%")
    if chat_jid:
        sql += " AND chat_jid = ?"
        args.append(chat_jid)
    rows = _agent_rows(sql + " ORDER BY ts DESC LIMIT ?", args + [limit])
    if CHAT_SCOPE:
        # The transcript and message stores are separate; join their ids here.
        visible = _visible_ids()
        return [r for r in rows if r.get("id") in visible]
    return rows


def polls(chat_jid: Optional[str], limit: int) -> List[Dict[str, Any]]:
    if CHAT_SCOPE and chat_jid and chat_jid != CHAT_SCOPE:
        return []
    chat_jid = CHAT_SCOPE or chat_jid
    out = _bridge_read("polls", chat_jid=chat_jid or "", limit=limit)
    owner_senders = set()
    if CHAT_SCOPE:
        msgs = _bridge_read("messages", chat_jid=CHAT_SCOPE, limit=500, page=0, after="", before="", sender="", query="")
        visible_ids = {m["id"] for m in msgs if not m.get("is_from_me")}
        owner_senders = {m["sender"] for m in msgs if m.get("is_from_me")}
        out = [p for p in out if p.get("poll_id") in visible_ids]
    for p in out:
        p["options"] = json.loads(p["options"] or "[]")
        votes = _bridge_read("poll_votes", message_id=p["poll_id"], chat_jid=p["chat_jid"])
        if CHAT_SCOPE:
            votes = [v for v in votes if v.get("voter") not in owner_senders and v.get("chat_jid", CHAT_SCOPE) == CHAT_SCOPE]
        p["votes"] = [{"voter": v["voter"], "chose": json.loads(v["options"] or "[]"), "at": v["timestamp"]} for v in votes]
        p["tally"] = {o: sum(o in v["chose"] for v in p["votes"]) for o in p["options"]}
    return out


def drafts(status_: str, limit: int) -> List[Dict[str, Any]]:
    if CHAT_SCOPE:
        return []
    return _bridge_read("drafts", status=status_, limit=limit)


def react(chat_jid: str, message_id: str, emoji: str, sender: str = "") -> Dict[str, Any]:
    if CHAT_SCOPE and chat_jid != CHAT_SCOPE:
        return {"success": False, "error": "הקבוצה מחוץ להרשאת הפעולה של השיחה הזו"}
    try:
        return requests.post(f"{WHATSAPP_API_BASE_URL}/react", json={"chat_jid": chat_jid, "message_id": message_id,
                             "sender": sender, "emoji": emoji}, headers=_auth(), timeout=30).json()
    except Exception as e:
        return {"success": False, "error": str(e)}


def search(query: str, limit: int) -> List[Dict[str, Any]]:
    """Text search over messages and voice transcripts together."""
    if CHAT_SCOPE:
        msgs = [m for m in _bridge_read("messages", chat_jid=CHAT_SCOPE, query=query, limit=500, page=0, after="", before="", sender="")
                if not m.get("is_from_me")][:limit]
    else:
        msgs = _bridge_read("search", query=query, limit=limit)
    for m in msgs:
        m["kind"] = "message"
    tr = transcripts(query, CHAT_SCOPE or None, limit)
    for t in tr:
        t["kind"] = "voice transcript"
        t["timestamp"], t["content"] = t.pop("ts"), t.pop("text")
    return sorted(msgs + tr, key=lambda r: str(r.get("timestamp")), reverse=True)[:limit]
