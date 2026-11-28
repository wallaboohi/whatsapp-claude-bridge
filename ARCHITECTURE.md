# ארכיטקטורה — YB AI Bridge for WhatsApp

מסמך מפה מלא של הכלי: מה הרכיבים, איך הם מדברים, איפה כל נתון נשמר, ואיך מתחזקים. נועד לכך שכל סשן חדש (או מתחזק חדש)
יבין את המערכת בלי חורי מידע. פרטים אישיים של התקנה מסוימת — לא כאן (ראה "קבצים אישיים" למטה).

```
 📱 הנייד (ווצאפ)                🌐 שרתי ווצאפ                    🖥️ המחשב (Windows)
 ┌─────────────────┐          ┌──────────────┐     ┌─────────────────────────────────────────────────────────┐
 │ קבוצת בקרה פרטית │◀────────▶│  WhatsApp     │◀───▶│ whatsapp-bridge.exe (Go, whatsmeow) — "מכשיר מקושר"       │
 │ (רק הבעלים)      │          │  multi-device │     │   REST + SSE על 127.0.0.1:8765 (טוקן)  ·  store/*.db      │
 └─────────────────┘          └──────────────┘     │        ▲                      ▲                ▲          │
                                                    │        │ /api/*               │ /api/events    │ קריאה    │
                                                    │ agent.py (Python) ── claude -p (Claude Code, headless)    │
                                                    │   תמלול · פקודות · סשן · טיוטות · תזכורות · גיבוי · לוח 8770│
                                                    │ WhatsAppDash.exe (pywebview) — לוח בקרה שולחני           │
                                                    │ whatsapp-mcp-server (MCP) — כלים ל-Claude Code אינטראקטיבי │
                                                    └─────────────────────────────────────────────────────────┘
```

## 1. רכיבים

| רכיב | שפה / קובץ | תפקיד | איך רץ |
|---|---|---|---|
| **הגשר** | Go · `whatsapp-bridge/` (whatsmeow) | חשבון ווצאפ מקושר. שומר כל הודעה ב-SQLite, מוריד מדיה, חושף REST, אוכף מדיניות שליחה (טיוטות) | `run-bridge.cmd` (לולאה: עולה מחדש 10 שנ' אחרי יציאה), משימת Task Scheduler "WhatsApp bridge" בכניסה |
| **הסוכן** | Python · `agent/agent.py` | מאזין לקבוצת הבקרה, מריץ Claude Code על כל הודעה, מתמלל קוליות, תזכורות, גיבוי, מארח את הלוח על 8770 | `run-agent.cmd` (לולאה, 15 שנ'), משימה "WhatsApp agent" |
| **לוח הבקרה** | `dash/` — `server.py` (HTTP) + `static/` (HTML/JS/CSS) | מצב, שיחה, טיוטות, עלות, מודל, תצוגה, עדכונים/שחרור | בתוך הסוכן (http://127.0.0.1:8770) **וגם** כאפליקציה `WhatsAppDash.exe` (pywebview, פורט חופשי, קבצי static ארוזים בתוך ה-exe) |
| **שרת MCP** | Python · `whatsapp-mcp-server/` | כלים ל-Claude Code ולבינות המתארחות: חיפוש, קריאה, שליחה (דרך הגשר), תמלולים, סקרים ופרטי קבוצה. `groups.json` יכול לתחום שיחות WhatsApp לקבוצה אחת (`whatsapp_scope`) | נטען ע"י תוסף Claude Code (`.claude-plugin/`, סקיל `skills/whatsapp`); התחימה נאכפת בכלי MCP לפי `WA_CHAT_SCOPE` |
| **כלים** | `tools/` | `wa_send.py` (שליחה + יומן), `wa_admin.py` (קריאה לכל endpoint מקובץ UTF-8), `wa_remind.py` (תזכורות), `wa_push.py` (התראת פוש לטלפון), `ocr.ps1` (Tesseract עב+אנג / OCR ווינדוס), `selftest.py` (21 בדיקות חיות), `setup.py` (אשף התקנה), `update.py` (עדכון עם חזרה), `release.py` (שחרור), `migrate_lid.py` | ידני / ע"י Claude |

## 2. הגשר (Go)

**קבצים:** `main.go` (רק main), `events.go` (מטפל אירועים, handleMessage), `store.go` (MessageStore), `send.go` (sendCore, מדיה),
`media.go` (הורדה), `history.go` (סנכרון היסטוריה), `http_api.go` (/api/send, /api/download, רישום כל ה-API), `enhanced.go` (סכמה + הגירות, טיוטות, קצב),
`policy.go` (מדיניות שליחה + כרטיס טיוטה, זיהוי חסימה), `approvals.go` (✅/❌ על כרטיס), `api_extra.go` (status, policy, create/leave_group, group_info, set_group, events SSE),
`group_admin.go` (ניהול קבוצות, עריכה/מחיקה, חסימה), `extras2.go` (אודות, סטטוס, הצמדה, כוכב, נקרא, סקר, איש קשר, העברה כולל מדיה),
`sync_extras.go` (react, typing, quoted_id), `gate.go` (owner_token — סיסמה נוספת, אותן הרשאות), `quote_phone.go`.

**Endpoints** (כולם POST JSON, `Authorization: Bearer <store/api_token>`, רק 127.0.0.1):
`send` `download` `react` `typing` `status` `policy` `events`(SSE) `draft_decide` · קבוצות: `create_group` `leave_group` `join_group` `list_groups`
`group_info` `set_group` `group_participants` `group_photo` `group_settings` `group_invite` · הודעות: `edit_message` `delete_message` `forward`
`pin_message` `star` `mark_read` `pin_chat` · שליחה מיוחדת: `send_poll` `send_contact` `post_status` `set_about` · `block`.

קריאות כלי ה-MCP לנתוני WhatsApp עוברות דרך `/api/read` המאומת. הוא מקבל שמות שאילתה קבועים ופרמטרים בלבד, מגביל עד 500 תוצאות, ואינו מקבל SQL מהלקוח. שליחה, שינוי קבוצה ותגובות נשארים ב-endpoints הייעודיים הכפופים למדיניות הגשר.

**מדיניות שליחה** (`store/send_policy.json`, נקרא בכל שליחה):
- `owner` (מספרים/LID של הבעלים) וקבוצת הבקרה → נשלח ישירות.
- כל נמען אחר → **טיוטה**: שורה בטבלת `drafts` + כרטיס בקבוצת הבקרה ("📝 טיוטה #N → שם", "לחיצה ארוכה ← ✅ או 👍", קישור wa.me).
- תגובת ✅/✔️/👍 **של הבעלים** על הכרטיס → `decideDraft` מסמן `sending` אטומית ושולח **הודעה אחת** (`sendCore(..., approved=true)`); ❌ מבטל.
  טיוטת סקר/איש קשר/העברה שומרת `kind`+`payload` ושולחת את הדבר האמיתי.
- `allow` = נמען שיקיר אישר במילים ("מאשר לך שליחה", כלל 4 ב-CLAUDE.md — Claude מוסיף, שולח אחת ומנקה). אין מצב auto (הגשר מתעלם ממנו).
- `paused_until` עתידי גובר על הכול (גם על אישור).
- קצב (`sendPacer`), מגבלה יומית (נספרת מ-`send_log`, לא מתאפסת בהפעלה מחדש; שיחות הבעלים וקבוצות הבקרה פטורות), עצירה אוטומטית בחשד לחסימה (`pauseSends`).
- `LoggedOut` → יציאה (הלולאה עולה ל-QR); `StreamReplaced` → יציאה אחרי 2 דק'.
- הגנת טקסט: `textOK` מסרב ל-"??" / U+FFFD (עברית שנשברה בקונסולה).

**בנייה:** `CGO_ENABLED=1` (sqlite3) עם gcc של msys64/ucrt64; `go build -ldflags "-X main.version=$(cat VERSION)"`.
החלפת exe בזמן ריצה: לבנות ל-`whatsapp-bridge-new.exe` → לעצור את התהליך → `whatsapp-bridge.exe`→`-prev.exe` → new→exe; הלולאה מעלה תוך 10 שנ'.

## 3. הסוכן (agent.py)

**חוטים:** `worker` (תמלול/טיפול בהודעות נכנסות + תוספים), `command_worker` (תור פקודות מהבעלים → Claude), `event_listener` (SSE מהגשר),
`scheduler` (גיבוי, בדיקת עדכון, בדיקת שם קבוצה, דוחות תוספים, תזכורות כל דקה), `watchdog` (ניתוק > 10 דק' → התראת Windows; חזרה → הודעה עם סיבה),
`sweep_loop` (גיבוי מנגנון אם אירוע פוספס), ושרת הלוח על 8770.

**זרימת הודעה מהבעלים:**
1. הודעה בקבוצת הבקרה (`claude_group`) → `enqueue_command` (טבלת `commands`, 👀).
2. `owner_command` — פקודות מקומיות בלי Claude: `/מודל …`, `/סשן`, `/סשן חדש`, `/הפעל מחדש`.
3. תקרה יומית (`daily_budget_usd`): `!` עוקף להודעה, `!!!` לשעה. `!!` = המודל החזק להודעה אחת.
4. `pick_model`: עקיפה (`model_override.json` מ-/מודל או מהלוח) → אחרת אוטו: `light_model`/`claude_model` (Sonnet), `deep_model` (Opus) למילות תכנון.
5. `claude()` → `claude -p --output-format stream-json [--resume <session>] [--model] [--strict-mcp-config]` בתיקייה `agent/home`
   (שם `CLAUDE.md` = ההוראות הקבועות, `handoff.md` = סיכום הסשן הקודם, `outbox/` = קבצים חוזרים).
6. `StatusMsg`: אחרי 8 שנ' הודעת "⏳ שלב · פרט · זמן · מודל" שנערכת כל 10 שנ'; בסוף נשארת "✅ סיימתי · זמן · מודל · N שלבים".
   השלבים נשמרים ב-kv `live_steps` (הלוח מציג אותם בבועה).
7. תשובה → `reply` (🤖 + נטוי + ציטוט), קבצי outbox נשלחים, ✅ על ההודעה, המלצת מודל 💡 אם רלוונטי.
8. `restart.request` קיים / `/הפעל מחדש` → יציאה נקייה אחרי התשובה; הלולאה מעלה; "✅ עליתי מחדש" עם ההגדרות.
   דיווחי תחזוקה והפעלה מחדש של הגשר/הסוכן נשלחים לכל הקבוצות הפעילות שמוגדרות ב-`groups.json`; תשובות רגילות נשארות בשיחה שבה נשאלה השאלה.

**עוד בסוכן (08.11):** עובד לכל שיחה במקביל; פקודה שנקטעה → `interrupted` + הודעה; מכסת שימוש → `waiting_limit` והמשך אוטומטי בזמן האיפוס;
התראת פקיעת התחברות (`signin_check_time`); דוח חזרת חיבור (סיבה, משך, הודעות שלא נקלטו מטופלות); בדיקה עצמית לילית (`selftest_time`, מדווח רק כשל);
שליחה מתוזמנת (תשובה לכרטיס עם שעה → `scheduled_drafts` → draft_decide); סיכום בוקר (`morning_summary_time`); תשובה קולית להקלטה (edge-tts → ogg);
מודל דביק לסשן; תקרה כוללת `total_daily_budget_usd`.
עדכון אוטומטי לילי (`auto_update_time` 23:50): אם יש גרסה חדשה — הודעה, `tools/update.py` מנותק (עוצר, מעדכן, מפעיל מחדש גשר+סוכן, בדיקה, חזרה אחורה בכשל); הסוכן החדש מדווח את התוצאה. במחשב מפתח (ענף) — fast-forward בלבד.
**סשן:** `fresh_sessions:false` = רציף (`kv session_id`), מתחלף בחצות או אחרי `session_max_runs` (60) בעבודה שאינה פיתוח (`is_dev_work`), עם `write_handoff`.
**עלות:** `claude_runs.cost` = עלות הריצה בלבד; `cum` = המצטבר ש-Claude מדווח בסשן רציף (`run_cost`).
**התראות פוש (09.11):** הגשר מדבר בשם הבעלים, ולכן הודעות שלו לא מצלצלות. אירוע ווצאפ כן: הטלפון מתריע בשעת ההתחלה. `push()` → `push_queue` (agent.db) → `push_loop` שולח אירוע שמתחיל 5 שנ' אחר כך, בקבוצה של השיחה, אחרי שהתשובה יצאה; התראות בתוך 20 שנ' מאוחדות; שעות שקט `push_quiet` (23–07, חוץ מ-fault). מקורות: `tools/wa_push.py` (Claude בכל שיחה), סיום משימה מעל `push_long_minutes`, תקלות, אנשים מחכים `push_wait_hours` + שיחה שלא נענתה מ-`push_important` (פעם אחת לכל חשבון ווצאפ; מחשב שותף לוקח כשהמוביל לא זמין, `/brief.account`), תזכורת בזמנה, מגבלת שימוש 80%. לא על טיוטות. כיבוי: `push_alerts:false`.
**תוספים:** `config.plugins` — קבצי Python עם hooks (למשל קליטת טפסים), נטענים ב-`load_plugins` (או בזמן ריצה ב-`start_plugins`).
**תפקידי המחשבים (יקיר 16.11.2026):** הנייח (YB-PC-HW) הוא המארח הקבוע: כל השיחות (`host` ב-groups.json), האוטומציות והתזכורות רצים בו. הלפטופ הוא גיבוי בלבד, עם אותו קוד ואותן יכולות. הוא לא עונה ולא מריץ אוטומציות כל עוד הנייח זמין. כשהנייח לא זמין `after_minutes` (10), הלפטופ מקבל הכל אוטומטית (`auto: true`) ומחזיר כשהנייח חוזר. השחרור הלילי רק מהנייח (`auto_release` כבוי בלפטופ).
- *שיחות:* `serves_here` בגיבוי מחזיר אמת לקבוצות של `failover.host` כל עוד המצב active/releasing (`failover_serves`). בהעברה: סשן חדש לכל שיחה (קובצי handoff מגיעים במראה) ו-`replay_unanswered` עונה להודעות שלך מההפסקה שאף מחשב לא ענה עליהן (אין אחריהן תשובת גשר). הנייח שחוזר ומוצא החזקה (`_conv_held`) לא עונה עד המסירה, ואז עונה למה שנשאר בלי תשובה.
- *שרשרת 4 מחשבים (יקיר 18.11 11:33):* נייח (מארח) ← חדר שינה ← סלון ← לפטופ. כל גיבוי מחכה למי שלפניו (`failover.defer_to`), ולא לוקח כשמחשב אחר כבר מחזיק (`failover_holds` ב-/brief). ההגדרות של כל מחשב: `tools/chain_config.py` (ממזג, לא דורס). מנהרות: מחשב עם כמה שכנים פותח `-L` בלבד לכל שכן ביציאה שלו (נייח 8781, לפטופ 8782, סלון 8783, חדר שינה 8784); `-R` ו-Ollama רק בשכן `reverse`.
- *הזדהות ווצאפ אחת שנודדת (יקיר 18.11, `session_share`):* לא מקשרים מכשיר לכל מחשב. ההזדהות של הנייח (`store/whatsapp.db`) היא היחידה, ורק המחשב שמחזיק אותה מתחבר. שער בגשר (`whatsapp-bridge/lease.go`): `store/lease_mode` = השער פעיל; `store/lease_grant` = המחשב מחזיק (תקף רק אם נכתב אחרי האתחול האחרון, כדי שמחשב שקרס ועלה לא יתחבר עם הזדהות ישנה). הסרת ה-grant מנתקת את הגשר תוך שניות. גיבוי במצב רגיל מעתיק את ההזדהות ממי שמחזיק אותה כל `pull_minutes` (backup API דרך ssh, ל-`store/session_copy/`, ההודעות כל 30 דק'). בהשתלטות: `session_take` מתקין את העותק (הקובץ הקודם נשמר פעם אחת כ-`.own-<זמן>`, WAL ישן נמחק) וכותב grant. במסירה: `session_handback` מבטל את ה-grant, מחכה שהגשר ייעצר, ושולח למארח את ההזדהות (הישנה שם נשמרת כ-`.pre-handback-<זמן>`) ואת ההודעות שהתקבלו בינתיים; המארח כותב grant כשההחזקה משתחררת. גיבוי שקרס בזמן החזקה ועלה כשאחר מחזיק — חוזר להמתנה (`session_resume_ok`).
- *תזכורות:* התזכורות הפעילות של המארח נכנסות לעותק ומופעלות בגיבוי. במסירה הסטטוס שלהן ותזכורות חדשות חוזרים אליו, ובגיבוי הן מסומנות `moved`.
- *קוד וקבצים:* בכל סנכרון (`sync_minutes`, 30) `failover_code_pull` מעדכן את קוד האוטומציות ב-fast-forward בלבד מה-hub של המארח (`git_pull`). שינוי מקומי שאינו קובץ מראה עוצר ומדווח. המראה מעתיקה מסדי SQLite דרך backup API. קובצי מראה שהשתנו בגיבוי חוזרים במסירה, והגרסה הקודמת אצל המארח נשמרת כ-`.pre-failover-<זמן>`.

**גיבוי אוטומציות בין מחשבים (failover, 10.11):** במחשב הגיבוי בלבד: `"failover": {"for": "<שם המחשב ב-peers>", "plugins": [נתיבי התוספים],
"plugin_dbs": [מסדי kv של תוספים, למשל ppe-tracker/plugin.db], "kv_prefixes": ["segd:"], "mirror": [globs של קבצים במחשב השני שיועתקו לאותו נתיב כאן],
"after_minutes": 10, "sync_minutes": 10, "approve_text": "מאשר לנייח", "self_name": "נייח", "group": <ברירת מחדל claude_group>}` (ריק = כבוי).
- כל `sync_minutes` כשהמחשב השני עונה: ssh → פייתון של ה-venv שלו (הסקריפט ב-stdin) מחזיר את ה-kv שלו לפי הקידומות + `day:`/`at:`, את ה-kv של `plugin_dbs`
  ואת קבצי `mirror` → `agent/failover/snap-*.json` (והקבצים לנתיביהם). רק במצב רגיל, לעולם לא בזמן גיבוי.
- `peer_watch` רואה אותו לא זמין `after_minutes` → שאלה *אחת* לכל הפסקה בקבוצה + פוש. המשפט המדויק של הבעלים (`failover_approve`, לפני כל שאר הטיפול
  בהודעה, אף פעם לא ריצת Claude) → ייבוא הדגלים ("בוצע היום") מהעותק, `start_plugins`, קובץ החזקה `agent/failover/hold-*.json`. מצב ב-kv `failover:<שם>`
  (idle → asked → active → releasing); הפעלה מחדש באמצע → `failover_resume` טוען שוב בלי לייבא.
- המחשב חזר → `restart.request` (אי אפשר לעצור חוטי תוסף) → התהליך החדש בלי התוספים כותב את הדגלים שלו ל-agent.db ול-`plugin_dbs` של המחשב השני (ssh),
  מוחק את קובץ ההחזקה ומודיע (כולל קבצים שהשתנו כאן ולא הועתקו חזרה — העתקה ידנית).
- המחשב עם התוספים (`plugin_hold_check`, ברירת מחדל כן כשיש plugins ו-peers עם ssh): בהפעלה בודק ב-ssh אם מחשב אחר מחזיק את התוספים שלו (קובץ החזקה עם ה-host שלו),
  ואם כן — לא טוען אותם עד שהוחזרו (`deferred_plugins`; לא עונה בהפעלה = טוען מיד; מפסיק לענות `hold_check_minutes` בזמן ההמתנה = טוען; החזקה מעל `hold_wait_minutes` = טוען עם אזהרה).
  תוך כדי ריצה (`hold_watch_minutes`) — אם נמצאה החזקה (נותק מהרשת ולא כבה) → הפעלה מחדש, כדי שלא ירוצו פעמיים.
- שליחה לאחרים מהתוספים במחשב הגיבוי עוברת באותה מדיניות שליחה של הגשר שם (הפטורים של התוספים עצמם), ללא שינוי.

## 3ב. הקלטות שיחות וענפי עניינים (יקיר 24.11)
- **שיחות רגילות ושיחות ווצאפ, מהפלאפון למחשב:** `tools/phone_db.py recordings`, קריאה בלבד דרך adb.
  - שיחות ווצאפ מוקלטות רק אם יש בפלאפון אפליקציית הקלטה (Cube ACR). התיקיות שלה כלולות בסריקה.
  - כל הקלטה מסומנת `whatsapp` או `cell`.
  - הקלטת ווצאפ מקושרת לאירועי השיחה של הגשר (`calls` ב-messages.db). הקלטה רגילה מקושרת ליומן השיחות של הפלאפון.
- **תמלול:** faster-whisper מקומי, עם זמן לכל קטע (`agent.transcribe_segments`). 6 הקלטות בכל סבב (`phone_db.transcribe_n`).
- **כלי MCP:**
  - `list_recordings`: לפי אדם, סוג או ימים.
  - `call_transcript`: `#id` או האחרונה של אדם, כולל גרסה דקה-אחר-דקה.
  - `topic_branches`, `topic_branch`, `branch_search`.
- **ענפי עניינים** (`agent/branches.py`, `agent/branches.db`): כל תמלול (שיחה או הקלטה קולית) נכנס לענף של **האדם** (שם איש הקשר קודם) ולענפי ה**נושא** (`history.TOPICS`).
  - מכל תמלול נשלפות **עובדות**: משפטים שנאמרו באמת ויש בהם זמן, תאריך, סכום, סיכום או משימה. הן נשמרות עם המקור והזמן.
  - `branches_loop` רץ כל 15 דק'.
- **הזרקה מדויקת:** `conversation_pack(..., current=prompt)` מוסיף לפני מפת הגשר בלוק "📌 מידע מרוכז עדכני" של עד 900 תווים, מהחדש לישן, עם מקורות.
  - הבלוק נכנס רק לענפים שההודעה עוסקת בהם: אדם שנזכר בשמו, או נושא עם 2 מילות מפתח לפחות.
  - כיבוי: `"branches": {"inject": false}`. הגודל נמדד ב-`pack_parts["ענפי עניינים"]`.
  - **פרטיות:** הבלוק נשלח לבינה שעונה, גם כשהיא בענן.

## 3ג. מייל — כל התיבות (יקיר 28.11)
- **תיבה = קובץ התחברות** `secrets/gmail-<שם>.json` במחשב שמריץ את הסוכן (היום: `work` = yakirb@4-mine.com, `personal` = wallaboohi@gmail.com).
  - תיבה חדשה: `python tools/gmail.py auth <שם>`. אם היא בפרויקט גוגל אחר, צריך גם `gmail-client-<שם>.json`.
  - אין רשימה בקוד, וכל יכולת עובדת על כל התיבות. שמות תצוגה: `"mail_accounts": {"<שם>": "💼 עבודה"}` ב-config (לא חובה). `"mail_watch": [...]` מצמצם.
- **בלי ערבוב:** כל הודעה, כרטיס ותוצאת חיפוש מסומנים בתיבה ובכתובת שלה (`mail_label`). `gmail_search` ו-`gmail_archive` עוברים על כל התיבות. read וטיוטת מחיקה מוצאים לבד באיזו תיבה המייל נמצא.
- **`mail_watch`** רץ כל 5 דק' בתוך `mail_cards_loop`, ובכל תיבה:
  - התראה על מייל חשוב. מבוסס על החשיבות של ג'ימייל, בלי דיוור (List-Unsubscribe / noreply) ובלי פרסומות. כל מייל פעם אחת. בהרצה הראשונה של תיבה נקבע רק השעון, כדי שלא תהיה הצפה.
  - ארכוב יומי אחרי 06:00: פרסומות, רשתות, עדכונים ופורומים מעל 7 ימים יוצאים מתיבת הדואר הנכנס, ולא נמחקים.
- **יומי** (`mail_daily`, אחרי 06:00, לכל תיבה):
  - חשבוניות וקבלות מקבלות את התווית "חשבוניות", והקבצים נשמרים ב-`<mail_invoice_dir>\<תיבה>\YYYY-MM\`. ברירת המחדל: `Documents\חשבוניות`. התווית מסמנת "טופל", ולכן כל מייל מטופל פעם אחת.
  - תוויות מ-`"mail_labels": {"<תווית>": "<חיפוש>"}`.
  - שולחים מושתקים (`mail_muted:<תיבה>`) יוצאים מהתיבה לארכיון.
- **שבועי** (`mail_weekly`, ראשון מ-08:00):
  - כרטיס ביטול מינויים: רשימות תפוצה מ-30 הימים האחרונים שרוב המיילים שלהן לא נפתחו. אף פעם לא מוצגים בו חשבונות, אבטחה, כסף, ממשלה ודואר (`UNSUB_NEVER`).
  - תשובה "בטל מינוי N": ביטול בלחיצה אחת (RFC 8058) או במייל, ובנוסף השתקה. "השתק N": השתקה בלבד.
  - הצעת מחיקה למיילים גדולים וישנים (`MAIL_BIG_QUERY`), עם אותו כרטיס מחיקה.
- **חשבוניות** (יקיר 28.11):
  - תווית "חשבוניות" בכל תיבה. החשבוניות מועברות אליה ויוצאות מהדואר הנכנס.
  - הקבצים נשמרים ב-`Documents\חשבוניות\<תיבה>\<חודש>`. ליד כל קובץ, ב-`_mail_index.jsonl`, נשמר המייל שהקובץ הגיע בו.
  - `tools/invoice_index.py` קורא את הטקסט של ה-PDF, ואם אין טקסט משתמש ב-OCR (Tesseract עברית+אנגלית ב-300dpi). הוא מוציא ספק, תאריך, מספר, סכום, מע"מ ומטבע ל-`agent/invoices.db` עם FTS5.
  - כלים: `invoice_search` / `invoice_summary` / `invoice_show`.
  - גיבוי שבועי ל-NAS: `invoices_nas_backup`, ב-robocopy /E /XO, כך שלא נמחק שם כלום.
- **אנשים חשובים** (יקיר 28.11) — רשימה אחת לכל ההתראות של הגשר:
  - הפונקציות: `identity.important()` / `is_important()` / `who_email()`.
  - מקורות הרשימה: `agent/important_people.json` (מתעדכן במילים: `important_add` / `important_remove`), config `important_people` ו-`push_important` הישן.
  - המיילים והטלפונים נאספים מאנשי הקשר בגוגל של כל התיבה (`sync-google`, פעם ביום, ל-`agent/google_contacts.json`) ומ-`phone.db`.
  - שימושים: שיחה שלא נענתה, הודעת ווצאפ (`push_vip_messages`, פעם בחצי שעה לכל שיחה), SMS (`sms_vip_alerts`), ומייל (⭐, גם כשג'ימייל לא מסמן אותו כחשוב).
- **מקרא זהויות חי** (יקיר 28.11) — כל השמות והכינויים של כל אדם בגשר, חוץ מיקיר:
  - **מקורות:** קובץ החברה, people, phone.db (אנשי קשר וזהויות), ווצאפ (whatsmeow_contacts), שמות של שיחות פרטיות, גוגל (אנשי קשר, "אנשי קשר אחרים" וספריית 4M בשתי התיבות) ואנשים חשובים.
  - **איחוד:** לפי טלפון, LID ומייל. התוצרים: `agent/identity_aliases.json` + `agent/home/IDENTITIES.md`.
  - **רמת אימות:** `confirmations` = מספר המקורות הבלתי תלויים. פחות מ-2 = ⚠️ זיהוי חלקי (`identity_warning`), כדי לוודא לפני פעולה.
  - **למידה בזמן אמת** (`tools/identity_learn.py`, כל 2 דק', `identity_legend_loop`):
    - המקורות: הודעות ווצאפ (שני הצדדים, פרטי וקבוצות), תמלולי שיחות מוקלטות והודעות קוליות.
    - בשיחה פרטית או בשיחת טלפון הצד השני ידוע. לכן פנייה ("היי ריפוש") והצגה עצמית ("מדבר מוטי") הן ראיה לשם של אותו אדם.
    - כינוי נכנס רק אחרי חזרה: מילה אחת 3 פעמים, שתי מילים פעמיים. הוא חייב להיות שם (מופיע כשם במקרא, או צורת חיבה של השם עצמו).
    - כינוי שמופיע אצל שני אנשים נחסם כמילה כללית.
    - מילים מפורשות של יקיר ("ריף בוחבוט \ ריפוש \ בקטוס", "הכינוי של X הוא Y") נלמדות מיד.
    - מה שנלמד נשמר ב-`identity_learned.json` ולא אובד. יקיר מקבל שורת סיכום אחת לשעה לכל היותר.
  - **הסרה:** `identity_alias_remove`. כינוי שהוסר לא חוזר.
  - **כלים:** `identity_who` / `identity_alias_add` / `identity_alias_remove`. `mobile_for` מזהה גם כינויים.
- **משימות, יומן, דרייב והוצאות** (יקיר 28.11, `tools/gworkspace.py`, כל החשבונות, ולכל שורה החשבון שלה):
  - Google Tasks: `tasks_list` / `task_add` / `task_done`.
  - `agenda`: כל היומנים, בלי לוחות חגים. אירוע שמופיע בשני יומנים מוצג פעם אחת.
  - `drive_search`: טקסט מלא של Drive, כולל OCR של גוגל, ותיקיות משותפות של 4M. `drive_send`: הקובץ נשלח לווצאפ, ומסמכי גוגל מיוצאים ל-PDF/XLSX.
  - `expenses_month`: סיכום חשבוניות לחודש, מול החודש הקודם.
  - בסוכן (`workspace_tick`, כל 5 דק'):
    - `morning_brief` ב-07:30 (`morning_brief_time`, לא בשבת): היומן של היום והמשימות שמגיעות היום או באיחור.
    - `meeting_reminders`: כ-30 דק' לפני אירוע (`meeting_reminder_minutes`) — מי משתתף, בשמות מהמקרא, והמיילים האחרונים מהם. לא בשקט ולא בשבת.
    - `monthly_expenses`: ב-1 לחודש, מ-09:00.
- **שקט:** התראות מייל מוחזקות בשעות השקט (`push_quiet`) ובשבת (hebcal, `shabbat_window`). בסוף השקט נשלחת חבילה אחת. ההגדרות: `mail_quiet` / `mail_shabbat`.
- **יומי, בהודעה משותפת אחת לכל התיבות, עם כותרת לכל תיבה:**
  - ארכוב.
  - חשבוניות.
  - תוויות.
  - שולחים מושתקים.
  - סימון כנקרא של מיילים שלא נקראו מעל 30 יום (`mail_markread_days`).
  - חילוץ מהספאם של שולחים מוכרים.
- **שמות:** כל התראת מייל מציגה "(בגשר: X)", כלומר השם שהגשר מכיר לשולח.
- **מחיקה:** רק לפח, ורק דרך כרטיס. `gmail_trash` → `mail_trash` → כרטיס בקבוצה → "מחק" בציטוט = `trash`, עם 30 יום לשחזור.
- **חיבור קבוע:**
  - הטוקן מתחדש לבד. בפרויקט work סוג המשתמש "פנימי", ולכן אין תפוגה של 7 ימים.
  - `mail_health`: אם גוגל דוחה את ההתחברות (יציאה 3 / `DISCONNECTED`) או שקובץ ההתחברות חסר, נשלחת התראה מיד. תקלת רשת מתריעה רק אחרי 3 שעות רצופות.
  - נשלחות התראה אחת והודעת "מחוברת שוב" אחת. תיבה שחוברה פעם נשמרת ב-`mail_known`, ולכן נבדקת גם אחרי שהקובץ שלה נעלם.
  - בלוח הבקרה, במפה, מוצגת שורה לכל תיבה.

## 4. נתונים

| איפה | מה |
|---|---|
| `whatsapp-bridge/store/messages.db` | `messages` (כל ההודעות, edited/deleted), `chats` (שמות), `drafts` (+card_id, quoted_id), `send_log`, `polls`, `poll_votes`, `conn_log` (זמני חיבור לסרגל) |
| `whatsapp-bridge/store/whatsapp.db` | מצב whatsmeow: מכשיר, מפתחות, `whatsmeow_contacts`, `whatsmeow_lid_map` (LID↔טלפון) |
| `whatsapp-bridge/store/<chat>/` | מדיה שהורדה · `send_policy.json` · `api_token` (+`owner_token` ללוח, אותן הרשאות) |
| `agent/phone.db` · `agent/branches.db` | קטלוג הפלאפון (אנשים, שיחות, יומן, `recordings` עם `source`/`segments`) · ענפי עניינים (`branches`, `items`+`facts`, FTS) |
| `agent/agent.db` | `commands`, `claude_runs` (cost, cum, model), `transcripts`, `sent`, `reminders`, `handled`, `kv` (session_id, live_steps, override_until…), טבלאות תוספים |
| `agent/config.json` | תצורה אישית (לא בגיט) — מפתחות ב-`config.example.json` + `deep_model`, `session_max_runs`, `maintainer` |
| `agent/model_override.json` · `agent/models.json` | מודל כפוי (ווצאפ/לוח) · מדריך המודלים (תיאור, עלות, פקודה) |
| `agent/actions.log` · `agent/agent.out` · `whatsapp-bridge/bridge.log` | יומן פעולות של Claude · יומן הסוכן · יומן הגשר |
| `%LOCALAPPDATA%\WhatsAppDash\` | האפליקציה, `settings.json` (נתיב הכלי), webview |
| גיבוי | יומי (`backup_time`) לתיקיית `backup_dir`: db + מדיה, שמירה `backup_keep_days` |

## 5. לוח הבקרה

`server.py`: `GET /data` (כל המצב בבקשה אחת), `POST /action` (`say`, `model`, `draft_decide`, `pause`/`resume`, `restart` bridge|agent|all, `backup`,
`group_info`/`group_rename`/`group_create`, `git_status`/`git_commit`/`release`, `tool_update_*`, `update_*`).
`static/app.js`: כותרת מצב, סרגל חיבור 24ש', שיחה (בועות, בועת מצב עם שלבים, הודעה אופטימית באנטר, תפריט לחצן ימני),
מגירות (טיוטות/נשלחו/התקבלו/תמלולים/עלות), עמודה: קבוצת בקרה · מערכת · מודל · תצוגה (גודל כתב/ממשק, גופן, רקע — localStorage).
"שמור בגיט" = `git add -u` (קבצים חדשים מוצגים עם שאלה מה לעשות). שחרור: קבצי תמונה/אקסל/PDF בגיט → שאלה (`--allow-files` להמשך).
**חשוב:** האפליקציה השולחנית מכילה עותק ארוז של `static/` — שינוי בלוח מגיע אליה רק בשחרור גרסה; בדפדפן (8770) — מיד.

## 6. גרסאות, עדכון ושחרור

- `release.cmd X.Y.Z "הערות"` (או `--notes-file=`): מעדכן גרסה בכל הרכיבים + CHANGELOG, מריץ go vet/test, pytest של הסוכן, ייבוא MCP,
  `claude plugin validate`, **סריקת מידע אישי**, commit + tag + push (ענף `enhanced` → `main`).
- GitHub Actions (`.github/workflows/build.yml`) בונה `whatsapp-bridge.exe`, `WhatsAppDash-X.Y.Z.exe`, `latest.json` ומפרסם Release עם הערות הגרסה בלבד.
- משתמשים: הודעה בבוקר בקבוצה → "בדוק עדכון לכל הכלי" בלוח / `update.cmd` (עוצר, מעדכן, בודק, חוזר אחורה אם נכשל).
- בדיקות: `whatsapp-bridge/*_test.go`, `agent/tests/`, `tools/selftest.py` (חי, 21 שלבים; שלב מקצה-לקצה נכשל אם הסוכן עסוק).

## 7. כללי בטיחות (לא לשבור)

1. אף הודעה לאחרים בלי אישור מפורש של הבעלים — אישור אחד = הודעה אחת לנמען אחד. אין מצב auto, אין אישור לזמן.
2. עברית לכלי הגשר רק מקובץ UTF-8 (`wa_admin.py`), ולאמת בקריאה חוזרת.
3. לא לערוך `run-*.cmd` בזמן שהלולאות רצות. ב-`agent/` תמיד `uv run --no-sync`.
4. כל שינוי תצורה/קוד בסוכן נכנס לתוקף רק אחרי הפעלה מחדש (`restart.request`), ולוודא "agent starting" ביומן.
5. פרסום גרסה (push/release) רק בהוראה מפורשת.

## 8. קבצים אישיים (לא בגיט, קיימים רק בהתקנה)

`agent/config.json`, `agent/home/` (CLAUDE.md אישי, handoff.md, outbox), `TODO.md` (משימות ודרישות הבעלים), `agent/COST-CHANGES.md`,
`whatsapp-bridge/store/`, `agent/agent.db`, `agent/assets/`, `agent/home/SYSTEM-MAP.md` (מפה אישית: מזהי קבוצות, מספרים, נתיבים).
