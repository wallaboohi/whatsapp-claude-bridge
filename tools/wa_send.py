import json, os, sys, urllib.error, urllib.request
# send a WhatsApp message through the local bridge:
#   wa_send.py <recipient> <utf8 text file> [media path] [--quote=<message id>]
# In draft mode the bridge does not send to other people; it prepares a draft for the owner instead.
args = [a for a in sys.argv[1:] if not a.startswith("--quote=")]
quote = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--quote=")), "")
to, text_file = args[0], args[1]
if "@" not in to and not to.isdigit():
    # owner 27.11: a person given by name goes to the WhatsApp mobile number from the identity system (not a LID / other number)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
    import identity
    to = identity.mobile_for(to) or to
body = {"recipient": to, "message": open(text_file, encoding="utf-8").read().strip()}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if len(args) > 2:
    # owner 16.11 + 11.11 (in code 23.11): the file path is always absolute, and a report goes as one file of its real type
    sys.path.insert(0, os.path.join(ROOT, "agent"))
    import attach
    body["media_path"] = attach.resolve(args[2])
    why = attach.problem(body["media_path"], body["message"])
    if why:
        print(json.dumps({"success": False, "message": why}, ensure_ascii=False))
        sys.exit(1)
if quote:
    body["quoted_id"] = quote  # reply quoting that message (same chat)
card_chat = os.environ.get("WA_CARD_CHAT", "")
if card_chat:
    body["card_chat"] = card_chat  # the group that owns the automation: its draft card is posted there
# Owner 25.11: a draft to a non-owner target must say which control group posts the approval card. Without it the bridge falls back
# to the main control group and the card lands in the wrong place (happened 25.11). Refuse instead of guessing.
if not card_chat and not _is_owner_side(to):
    print(json.dumps({"success": False, "message": "REFUSED: missing WA_CARD_CHAT for a non-owner draft. Set WA_CARD_CHAT=<control group JID> so the approval card is posted in the group where the draft was created."}, ensure_ascii=False))
    sys.exit(2)


def _is_owner_side(rcpt):
    """The owner's own numbers and control groups (send_policy.json) — everyone else gets the 🤖 mark."""
    try:
        pol = json.load(open(os.path.join(ROOT, "whatsapp-bridge", "store", "send_policy.json"), encoding="utf-8"))
    except Exception:
        return False
    user = rcpt.split("@")[0]
    mine = [pol.get("control_group") or ""] + (pol.get("control_groups") or []) + (pol.get("owner") or [])
    return any(user == m.split("@")[0] for m in mine if m)


# owner rule (09-10.11): everything that goes out to other people carries 🤖 — also drafts he approves with ✅,
# so the mark is added here, before the draft is created
if body["message"] and not body["message"].startswith("🤖") and not _is_owner_side(to):
    body["message"] = "🤖 " + body["message"]
# owner 28.11: every draft and message to another person gets niqqud automatically (exempt or not); never for the owner's side
if body["message"]:  # בלי החרגות (יקיר 28.11): גם שיחת הבקרה
    try:
        import importlib.util as _iu
        _sp = _iu.spec_from_file_location("nikud_client", os.path.join(ROOT, "tools", "nikud_client.py"))
        _m = _iu.module_from_spec(_sp)
        _sp.loader.exec_module(_m)
        body["message"] = _m.outgoing(body["message"])
    except Exception:
        pass
token = open(os.path.join(ROOT, "whatsapp-bridge", "store", "api_token")).read().strip()  # bridge API password
req = urllib.request.Request("http://127.0.0.1:8765/api/send", data=json.dumps(body).encode(),
                             headers={"Content-Type": "application/json", "Authorization": "Bearer " + token})
def _log(result):
    # יומן פעולות: מי (Claude), מתי, למי, מה נשלח (תחילת הטקסט), והתוצאה — נכתב גם אם השליחה נכשלה
    import datetime
    try:
        line = "%s | Claude | to=%s | media=%s | text=%r | result=%s\n" % (
            datetime.datetime.now().isoformat(timespec="seconds"), to, body.get("media_path", "-"),
            body["message"][:80], str(result)[:200].replace("\n", " "))
        with open(os.path.join(ROOT, "agent", "actions.log"), "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass

try:
    out = urllib.request.urlopen(req, timeout=180).read().decode()
    print(out)
    _log(out)
except urllib.error.HTTPError as e:
    out = e.read().decode()
    print(out)
    _log("HTTP %s %s" % (e.code, out))
