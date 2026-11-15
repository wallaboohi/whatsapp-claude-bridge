"""Extra read/act functions for the MCP server, backed by the enhanced bridge and the agent's database."""
import json
import os
import sqlite3
from typing import Any, Dict, List, Optional

import requests

from whatsapp import MESSAGES_DB_PATH, TOOL_ROOT, WHATSAPP_API_BASE_URL, _auth

ROOT = TOOL_ROOT
AGENT_DB = os.path.join(ROOT, "agent", "agent.db")
CHAT_SCOPE = os.environ.get("WA_CHAT_SCOPE", "").strip()


def _rows(db: str, sql: str, args=()) -> List[Dict[str, Any]]:
    if not os.path.exists(db):
        return []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, args)]
    except sqlite3.OperationalError:
        return []
    finally:
        con.close()


def status() -> Dict[str, Any]:
    try:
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
    if CHAT_SCOPE and chat_jid != CHAT_SCOPE:
        return {"success": False, "error": "הקבוצה מחוץ להרשאת השינוי של השיחה הזו"}
    chat_jid = chat_jid.strip()
    name = name.strip()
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
    rows = _rows(AGENT_DB, sql + " ORDER BY ts DESC LIMIT ?", args + [limit])
    if CHAT_SCOPE:
        # The transcript and message stores are separate databases; join their IDs in Python.
        visible = {r["id"] for r in _rows(MESSAGES_DB_PATH,
                                          "SELECT id FROM messages WHERE chat_jid = ? AND is_from_me = 0", (CHAT_SCOPE,))}
        return [r for r in rows if r.get("id") in visible]
    return rows


def polls(chat_jid: Optional[str], limit: int) -> List[Dict[str, Any]]:
    if CHAT_SCOPE and chat_jid and chat_jid != CHAT_SCOPE:
        return []
    chat_jid = CHAT_SCOPE or chat_jid
    sql, args = "SELECT poll_id, chat_jid, creator, question, options, timestamp FROM polls", []
    if chat_jid:
        sql += " WHERE chat_jid = ?"
        args.append(chat_jid)
    out = _rows(MESSAGES_DB_PATH, sql + " ORDER BY timestamp DESC LIMIT ?", args + [limit])
    owner_senders = set()
    if CHAT_SCOPE:
        visible_ids = {r["id"] for r in _rows(MESSAGES_DB_PATH,
                                              "SELECT id FROM messages WHERE chat_jid = ? AND is_from_me = 0", (CHAT_SCOPE,))}
        owner_senders = {r["sender"] for r in _rows(MESSAGES_DB_PATH,
                                                    "SELECT DISTINCT sender FROM messages WHERE chat_jid = ? AND is_from_me = 1", (CHAT_SCOPE,))}
        out = [p for p in out if p.get("poll_id") in visible_ids]
    for p in out:
        p["options"] = json.loads(p["options"] or "[]")
        vote_sql = "SELECT voter, options, timestamp FROM poll_votes WHERE poll_id = ?"
        vote_args = [p["poll_id"]]
        if CHAT_SCOPE:
            vote_sql += " AND chat_jid = ?"
            vote_args.append(CHAT_SCOPE)
        votes = _rows(MESSAGES_DB_PATH, vote_sql, vote_args)
        if CHAT_SCOPE:
            votes = [v for v in votes if v.get("voter") not in owner_senders]
        p["votes"] = [{"voter": v["voter"], "chose": json.loads(v["options"] or "[]"), "at": v["timestamp"]} for v in votes]
        p["tally"] = {o: sum(o in v["chose"] for v in p["votes"]) for o in p["options"]}
    return out


def drafts(status_: str, limit: int) -> List[Dict[str, Any]]:
    if CHAT_SCOPE:
        return []
    return _rows(MESSAGES_DB_PATH, "SELECT id, recipient, name, message, created, status FROM drafts WHERE status = ? "
                                   "ORDER BY id DESC LIMIT ?", (status_, limit))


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
    scope_sql = " AND m.chat_jid = ? AND m.is_from_me = 0" if CHAT_SCOPE else ""
    params = (f"%{query}%", CHAT_SCOPE, limit) if CHAT_SCOPE else (f"%{query}%", limit)
    msgs = _rows(MESSAGES_DB_PATH, "SELECT m.id, m.chat_jid, c.name AS chat_name, m.sender, m.timestamp, m.content FROM messages m "
                                   "LEFT JOIN chats c ON c.jid = m.chat_jid WHERE m.content LIKE ?" + scope_sql + " ORDER BY m.timestamp DESC LIMIT ?",
                 params)
    for m in msgs:
        m["kind"] = "message"
    tr = transcripts(query, CHAT_SCOPE or None, limit)
    for t in tr:
        t["kind"] = "voice transcript"
        t["timestamp"], t["content"] = t.pop("ts"), t.pop("text")
    return sorted(msgs + tr, key=lambda r: str(r.get("timestamp")), reverse=True)[:limit]
