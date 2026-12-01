# Changelog

## 1.2.5 — 2026-12-01
- Phone access: the bridge never touches the screen, unlocks or narrates during a call; the relock watcher skips calls and the owner's own use (owner 1.12)
- Portwarp tunnel to the phone (SSH, ADB, player) with auto-start after a power cut; Tailscale stays a backup (owner 30.11)
- Bosh Bot app server: chat, voice turns and a daily timeline over the tunnel, without WhatsApp (owner 1.12)
- Telegram bot channel, stability monitor and one-command status check (owner 1.12)
- Narration over WhatsApp voice note + ntfy, speed and stop controls (owner 30.11)

## 1.2.4 — 2026-11-22
- Daily sync YB-PC-HW 2026-11-22: 4 new files
- A provider that answers a check counts as answered; the phone helper plan (owner 22.11)
- A provider can be switched off and keep its number; LM Studio switched off (owner 22.11)
- The translator placeholder 'local-proxy' is never a key (owner 22.11)
- OpenRouter through the bridge's own path: all 6 account keys in turn (owner 22.11)
- AionLabs as a provider (owner 22.11)
- Kilo Gateway as a free provider (owner 22.11)
- Gonka Broker as a free provider (owner 22.11)
- OWNER-SPEC: what was done 22.11 00:00-01:35
- Providers not really connected moved out of the bridge (owner 22.11)
- OVHcloud AI Endpoints as a free provider, keyless for now (owner 22.11)
- Auto picks only models that answer (owner 22.11)
- Cloudflare: a daily allocation used up moves to the next account; each key its own account number (owner 22.11)
- Test: the provider check once a day (owner 22.11)
- The daily provider check once a day, 06:00 (owner 22.11: the 18:00 run removed)
- A silent usage meter never blocks entering a provider; the meter is read only on entering; the 80% push is cancelled (owner 22.11)
- GitHub release once a week, Sunday 04:00 (owner 22.11); INDEX.md out of git (the agent rewrites it at every start)
- Auto-update: a failure is never undone by itself and is told in the bridge-log group (owner 22.11)
- TrueNAS: clean code every 12 hours kept 30 days, ONE full image updated in place every 7 days (owner 22.11)
- release.py: one test run, and the tag only after GitHub's build of the code passed (owner 21.11 23:50)

## 1.2.3 — 2026-11-21
- תיקון לבנייה של 1.2.2 ב-GitHub: שתי בדיקות משכו בטעות את תיקיית הקוד האמיתית מה-hub
- כלי השחרור בודק לפני התג: מפתחות בקומיטים שעוד לא עלו, והרצת בדיקות בלי hub ו-NAS כמו בשרת של GitHub
- בדיקות סדר הספקים לא תלויות יותר בשרת התרגום החי
- כל מה שב-1.2.2: הגשר מדבר עם הספקים בעצמו, חיפוש ודפדפן לכל הבינות, שומר קוד, גיבוי מלא ל-TrueNAS, קבוצת לוג גשר

## 1.2.2 — 2026-11-21
- הגשר מדבר בעצמו עם הספקים (Gemini, Groq, Cloudflare, NVIDIA) — בלי Claude Code ובלי שרת התרגום; כל ספק מקבל הודעת התחברות, כללים כתוכן עניינים, 15 הודעות הקשר וכלים לפי דרישה
- כלי הגשר לכל הבינות: חיפוש באינטרנט (LangSearch, Tavily, Jina ברצף), דפדפן (פתיחה, קריאה, לחיצה, הקלדה, צילום מסך), קבצים ופקודות, ארגז כלים לכל ספק
- כל החשבונות של כל ספק בשימוש לפי הסדר; מודל שנכשל עובר פעם אחת למודל האחרון שענה; מכסה יומית מדולגת עד האיפוס
- תקציר שיחה כל 14 תשובות לכל הספקים, גם ל-CLI; זיכרון נקי בלי הודעות מערכת ואייקונים
- קבוצת "לוג גשר" לכל הודעות המערכת; הודעות תקועות משתחררות או נשאלות; הפעלה מחדש רק בפקודת הבעלים
- שומר קוד: בדיקת טעינה לפני הפעלה מחדש, הרמה מחדש של סוכן או גשר שנפלו, עותק של עבודה שלא נשמרה, תג לגרסה טובה
- גיבוי מלא יומי ל-TrueNAS: קוד, מסדי נתונים, קבצים והגדרות
- המקרא מציג רק ספקים שענו בפועל; /ספק מהיר

## 1.2.1 — 2026-11-20
סוויצ'ר: חלון יציבות של דקה לפני החזרת הגשר, ביטול לולאת fence/unfence, תוקף להעברה מתוכננת שלא נלקחה, סבב לילי עם מגבה אחד וסבב חי מלא בהפעלה יזומה (עם בדיקת חיבור יחיד אחרי כל קפיצה).

## 1.2.0 — 2026-11-17
- Tests follow the shorter location wording and the four-section provider list (fixes the failed nightly release 1.2.0) (owner 17.11 04:23)
- Provider list as four host sections with numbered Hebrew models, /N M, model words, commands index completed, shorter restart/ID notices (owner 16.11 21:58)
- Answer journal of every AI (agent.db ai_journal: answers, failures, seconds), auto pick ranks by the record of the days, switch check also refuses an AI whose r
- Daily sync YB-PC-HW 2026-11-16: 8 files
- Switch check sends a real-sized message to cloud AIs; short model names accepted; /sonnet /opus /haiku (and Hebrew) as direct commands (owner 16.11 21:38)
- Switching AI checks for a real answer first (refused with the reason when it does not answer); one slow peer check no longer starts a failover (retried before t
- AI lists split into titled remote / local sections (/ספק, switch list, /בדוק מענה), each line marked ☁️ or 🏠 (owner 16.11)
- New free local models on the desktop Y: drive with /aliases (owner 16.11)
- restart.request that is not UTF-8 no longer raises in restart_wanted (owner 16.11)
- Backup laptop takes over the desktop at once: peer check interval configurable (peer_watch_seconds), laptop set to 15s and after_minutes 0 (owner 16.11)
- A group name the other computer wrote over is put back by the computer that answers the group (owner 16.11)
- Only the computer that answers a group renames it: the backup laptop kept renaming the desktop's groups (owner 16.11)
- peer_sync never copies one computer's role settings (failover, plugins, peers, names) to the other (owner 16.11)
- Desktop hosts, laptop is its automatic backup: conversations, automations and reminders move together, unanswered messages are replayed, code and changed files 
- Dead models dropped (inkling-2-small, gemini-pro-latest, CLI flash-latest) and a daily per-model answer check that reports only changes (owner 16.11)
- home_sync once an hour, and at once when the dictionary changed (owner 16.11)
- Provider numbers and spelling table, grouped switch message with reason/code/return time, OpenCode switch fix, no Claude tips on other AIs
- OpenRouter aliases merged into the existing list (owner 16.11)
- OpenRouter switch words /openrouter and /openrauter (owner 16.11)
- Group names: prefix (HW desktop / LAP laptop), then the provider, then the whole group name (owner 16.11)

## 1.1.10 — 2026-11-16
בדיקת זמינות וסטטוס מנועים פעם בשעה ובפקודה /בדוק זמינות; בדיקת תגובה יומית לספקים תומכים; בדיקת לחיצת יד לשרתי MCP והעברת קריאות WhatsApp דרך API מבוקר.

## 1.1.9 — 2026-11-16
- peer_sync: derive paths from the home directory (release scan flagged hardcoded paths); owner 16.11
- Chrome keepalive opens a minimized window (no-startup-window made Chrome exit); owner 16.11
- peer_sync: groups.json lives in agent/, not the bridge store (owner 15.11)
- Rebuild saves unsaved changes, merges with hub, pulls, then builds; results go to the daily summary (owner 15.11)
- Keep lunch_check.py; ignore local backups, old builds, service-account key and stray files (owner 15.11)
- Rebuild stops on unsaved bridge edits or when hub is ahead; peer_sync merges JSON settings key-by-key without overwriting (owner 15.11)
- Automation messages (Dolev/Zion, att-*) may fail over to any free AI; the no-switch rule stays for the owner's own messages (owner 15.11)
- Guest groups: permission mode auto + --allowedTools; bypassPermissions is refused with --restricted so Claude gave no answer in Rita's group (owner 15.11)
- Add tools/peer_sync.py: status / merge local rule files without overwriting / update the peer's code and bridge (owner 15.11)
- Tests: keep pytest temp root inside the project so a broken profile temp folder cannot fail releases (owner 15.11)

## 1.1.8 — 2026-11-15
- Re-post a pending draft's approval card without a duplicate draft (tools/wa_draft_card.py, /api/draft_repost)
- Pending draft cards not approved within 30 minutes are cancelled automatically
- A contact's ✅/👍 on our private message counts as a reply
- After a long stop, skip old owner messages the other computer already answered

## 1.1.7 — 2026-11-14
- כל בינה מתארחת שווה ל-Claude: שרת ה-MCP של הגשר (כלי הווצאפ) נרשם אוטומטית בהגדרות של Codex, Gemini CLI, Copilot ו-OpenCode בכל הפעלת סוכן. נבדק בהרצה: Codex ו-Copilot הפעילו get_status.
- זיהוי שגיאת 400 מדויק (בהקשר HTTP בלבד); הכותרת של כלי שורת פקודה מציגה את המודל שלו.
- Every hosted AI now has the bridge's WhatsApp MCP tools (Codex, Gemini CLI, Copilot, OpenCode); precise 400 detection; CLI tag shows its own model.

## 1.1.6 — 2026-11-14
- תיקון Cloudflare Workers AI: תור שבו הבינה קראה לכלי נדחה (400) כי שרת התרגום שלח content ריק (null); עכשיו נשלחת מחרוזת ריקה (upstream.string_content).
- הסבר שגיאות בעברית: מה קרה, איפה, למה, מה הגשר עושה ומה אפשר לעשות, עם שורה טכנית קצרה; שגיאת 400 מוכרת כתקלה בספק והגשר עובר לבינה הבאה.
- Fixes Cloudflare tool-call turns (400 oneOf), adds a Hebrew error explainer and classifies 400 as a provider problem.

## 1.1.5 — 2026-11-14
- שינויי יקיר שהיו ממתינים בעץ: מודל ברירת המחדל של Gemini הוא gemini-flash-lite-latest, ותיקונים בלוח (מפה, מקרא, app.js).
- כולל Cloudflare Workers AI וסולם /אוטו מהמהיר לאיטי (מ-1.1.3 ו-1.1.4).
- Owner's pending changes (Gemini default model flash-lite, dashboard map/legend) on top of Cloudflare and the fast-to-slow /auto ladder.

## 1.1.4 — 2026-11-14
- תיקון הבנייה של 1.1.3 (תג 1.1.3 נשאר בלי שחרור): בדיקות הסוכן לא תלויות עוד בשרת Ollama או בשרת התרגום שמאזינים במחשב; ב-CI אין אותם ולכן 4 בדיקות נכשלו.
- כולל את כל מה שב-1.1.3: Cloudflare Workers AI מחובר (user/tokens/verify), וסולם /אוטו מהמהיר לאיטי: Claude, Cloudflare, Groq, Gemini, Codex, Copilot, OpenCode, Gemini CLI, OpenRouter חינמי, NVIDIA.
- Fixes the 1.1.3 CI build (tag 1.1.3 stays unreleased): agent tests no longer need a local Ollama or translation server; includes Cloudflare Workers AI and the fast-to-slow /auto ladder.

## 1.1.3 — 2026-11-14
- Cloudflare Workers AI מחובר: טוקן ב-secrets/cloudflare.key ומזהה חשבון ב-secrets/cloudflare.account; בדיקת חיבור דרך user/tokens/verify (בלי צריכת מכסה).
- סולם /אוטו מהמהיר לאיטי: Claude, Cloudflare, Groq, Gemini, Codex, Copilot, OpenCode, Gemini CLI, OpenRouter חינמי, NVIDIA. בעיה שתוקנה: בלפטופ, כשמכסת Claude נגמרה, שאלה פשוטה חיכתה מעל 20 דקות בגלל מעבר איטי בין ספקים.
- Cloudflare Workers AI connected (token verify endpoint); /auto ladder now runs fast to slow so a capped Claude no longer stalls on slow providers first.

## 1.1.2 — 2026-11-14
- Agent-engine layer (agent/engine.json, /מנוע): Claude Code or Qwen Code (free, works against any OpenAI-protocol provider, local Ollama included, no Claude account). Failover when Claude's usage quota is used up (agent/failover.json, /גיבוי): the run moves to the first ready free provider of the cost ladder on the chosen engine instead of stopping the bridge; the answer's tag says engine, provider, where it runs and the failover.
- Hosted AIs get the conversation and the WhatsApp tools just by connecting: the hand-off note and the last messages go in front of the prompt of every session-less run, the WhatsApp MCP server (read-only tools) is wired into Qwen Code's settings, and Claude is told what it missed after a failover.
- System map: a card per layer (channels, bridge, engine, model and provider, Claude account); a click opens a window to replace it per computer (engine + failover, provider + model, restart agent / bridge, Claude account sign-in); every computer shows its Claude account (/חשבונות). Local builds of the app show the commit next to the version.
- Providers: free only plus Claude (Gemini, Groq, NVIDIA NIM, OpenRouter free models read live, a Cloudflare Workers AI preset); tools/oai_proxy.py translates Anthropic to OpenAI (tools, images, streaming, learns max_tokens limits); /מודל חינמי lists them numbered, local vs remote and how fast; /אוטו picks the cheapest ready one.
- Owner rules built in: Hebrew-only answers (translated when a model answers in English), an approval before a run expected to cross 5 minutes, /תוך כדי side questions on a forked context, tools/versioning.py + /גרסה (one patch per release, no skips, no reuse of a tagged number).
- CI builds the agent tests and the dashboard app on Python 3.14; the desktop and laptop agents run on 3.14.10.
- Fixes: a model id never goes into a group name; NVIDIA default model; a unit test no longer writes a sample rule into the real agent/home; Qwen Code errors (413 / 410) move the failover on.

## 1.1.1 — 2026-11-13
- Fix the release build: test_bridge_rules_in_every_conversation wrote into agent/home, which does not exist in a clean checkout (v1.1.0's GitHub build failed on it); the test now creates the folder. Same code as 1.1.0 otherwise: dashboard provider add / quick switch / DeepSeek preset, provider fallback for the nightly merge, Claude sign-out link, Ollama on both PCs

## 1.1.0 — 2026-11-13
- Bridge AI providers (owner 13.11): add a provider from the dashboard legend (name, URL, model(s), API key kept in secrets/ only), one-click quick switch between providers, DeepSeek preset with a real key check; a provider added from the dashboard works without restarting the agent
- Ollama on both PCs: hosts in order (laptop default, desktop fallback) through the existing ssh tunnel; the check shows which host serves
- Nightly sync no longer waits for the Claude subscription quota: merge conflicts are resolved by another provider when the limit is on (config fallback_order)
- Claude sign-out ("OAuth session expired") is recognised; the Hebrew message carries a sign-in link and the "קוד <code>" reply completes the login
- AI_HOSTING.md: roadmap for hosted providers to reach every file type (plan, not built)
- Version 1.1.0: above the dashboard build 1.0.15 so installed dashboards update, never step back

## 1.0.12 — 2026-11-10
- Fix flaky agent tests (no such table): adb() read AGENT_DB twice, so a module reload mid-call marked a new empty db as schema-done
- release.py: fix newline literal
- Release can't break on the clock again: release.py runs the agent tests at 8 fake clock times (tests/conftest.py FAKE_NOW: night, quiet hours, 23:30, weekend, y
- Fix nightly release failure: push test no longer depends on the clock (failed in quiet hours 23:00-07:00, release runs 23:30); release.py shows the real error i
- Daily sync lap-yakir 2026-11-09: 1 files
- gsheet.py: info command (newest edit + editor)
- Optional Claude in Chrome for owner runs (config chrome: true; needs the extension signed in with the PC's Claude account)
- No usage cap anywhere (config unlimited_all), amounts in shekels (config usd_ils, default 3.1) in chat, /תקרה, restart line and dashboard; tools/gsheet.py r
- Slash commands accept a space after the slash for every command (/ תקרה, / 🛞, / מודל ...); /מודלים no longer parsed as /מודל + 'ים'
- Fix /model command: accept a space after the slash and Hebrew model names (אופוס, סונט, הייקו, פייבל)
- No 80% usage warning / push in a conversation without a usage cap (unlimited)
- 🛞 on someone else's voice note = its transcript as a text message in that chat (not a voice); automatic transcription turned off on the owner's instruction (
- 🛞 on someone else's message in any chat: a voice note in the bot's voice reads it (text as written, a voice note from its transcript; images etc. unchanged) 
- Group names (owner 09.11): every group a PC answers in = its two-letter computer prefix (config name_prefix, else from host_label/host name) + the owner's first
- Fix: /brief carried the WhatsApp number under "account", which the Claude account key overwrote; now wa_account, so PCs sharing one WhatsApp number really pick 
- A reaction is an answer: the owner's reactions (from the phone too) are recorded from the bridge's events; /מחכים, the morning summary and the "waiting for
- Auto transcript (owner rule 09.11, config auto_transcript): a voice message someone else sends, in any chat or group, is transcribed and posted right after it i
- ARCHITECTURE: push alerts
- Push quiet hours 23:00-07:00 (config push_quiet): pushes wait for the morning and go out merged; only urgent faults ring at night
- Push alerts per the owner's choices: no push for drafts; a reminder pushes once (on time); usage limits push at 80% (bridge cap of the conversation, Claude 5-ho

## 1.0.11 — 2026-11-08
- Dashboard: one ⚙️ Settings window with 9 topic tabs (general, voice, models, cost, groups, sending, schedules, computers, plugins/git), a help line for every se
- Voices: Thalita default (multilingual voices speak Hebrew), 8 voices in the dashboard + voice style normal/soft
- Nightly auto-release (auto_release_time 23:30, maintainer machine only): everything new in the shared repo becomes the next patch version; daytime changes go on
- 😎 = voice note reading the bot's last answer (message) or the reacted message (reaction); bridge publishes the owner's reactions
- Group names follow the model in every connected group (גשר אופוס ווצאפ): on model change in WhatsApp/dashboard and per run in auto; toggle group_name_model
- agent: daily sync before the midnight session change (day_sync_time 23:40): save the day's tracked changes if tests pass, pull/push hub, rebuild the bridge and 
- Voices: Hila (female) is the default; dashboard voice selector with names + ▶ preview; agent.py tts CLI
- Status icons: ⬛ command (cmd), 🌐 network git vs 🗂️ local git, robot flips 🤖/🦾 with the hourglass; cost cap message: 🔒 + how to bypass (!, !!!, dashboard)
- agent: bridge health alerts (Windows notification here, reason in the other machine's alert), stage reactions on the owner's message (✅/❌ at the end), /מחכים + 
- Per-conversation time limit (groups.json timeout_minutes / claude_timeout_minutes, editable) with a clear 'stopped after N minutes' reply; dashboard accepts htt
- bridge: connection health (keep-alive timeout -> forced reconnect, outdated client, connect failures, stream errors) in /api/status + conn_log; delivery/read re
- Status message: hourglass flips ⏳/⌛ on every edit, edited every 5 s (status_edit_seconds)
- Peer watch alerts, mutual nightly backup, start agent on the other machine, transcription backfill after off-time, cost per machine/account, on-demand history s

## 1.0.10 — 2026-11-08
- עדכון אוטומטי כל לילה ב-23:50: הודעה, עדכון, הפעלה מחדש של הגשר והסוכן, ובדיקה — חוזר לגרסה הקודמת אם משהו נכשל
- לוח בקרה לכמה מחשבים: שיחות המחשב השני כלשוניות, כרטיס "מחשבים" עם עצירה/הפעלה לכל מחשב (חיבור SSH שהסוכן שומר)
- שליטה מלאה מהלוח: השהיית האזנה, תור פקודות (ביטול/ניסיון חוזר), טיוטות מתוזמנות ותזכורות, עצירה והפעלה אמיתית של גשר וסוכן, כל ההגדרות והתזמונים, תוספים
- סוגי הודעות נוספים בגשר: אירוע, מיקום, תיוג — וקליטה של כל סוגי ההודעות הנכנסות
- מצב הרשאות של Claude ניתן להגדרה (permission_mode)
- edge-tts נכלל בהתקנה (תשובה קולית לא תיעלם בעדכון)
- (1.0.9 לא נבנתה — בדיקה לא יציבה ב-GitHub; תוקנה)

## 1.0.9 — 2026-11-08
- עדכון אוטומטי כל לילה ב-23:50: הודעה, עדכון, הפעלה מחדש של הגשר והסוכן, ובדיקה — חוזר לגרסה הקודמת אם משהו נכשל
- לוח בקרה לכמה מחשבים: שיחות המחשב השני כלשוניות, כרטיס "מחשבים" עם עצירה/הפעלה לכל מחשב (חיבור SSH שהסוכן שומר)
- שליטה מלאה מהלוח: השהיית האזנה, תור פקודות (ביטול/ניסיון חוזר), טיוטות מתוזמנות ותזכורות, עצירה והפעלה אמיתית של גשר וסוכן, כל ההגדרות והתזמונים, תוספים
- סוגי הודעות נוספים בגשר: אירוע, מיקום, תיוג — וקליטה של כל סוגי ההודעות הנכנסות
- מצב הרשאות של Claude ניתן להגדרה (permission_mode)
- edge-tts נכלל בהתקנה (תשובה קולית לא תיעלם בעדכון)

## 1.0.8 — 2026-11-08
- מכסת שימוש של Claude: הודעה "⏳ אמשיך לבד ב-HH:MM" והמשך אוטומטי של הפקודה כשהמכסה מתאפסת
- התראה כמה ימים לפני שההתחברות של Claude במחשב פגה
- חזרת חיבור: למה נותק, כמה זמן, והודעות שלא נקלטו בזמן הניתוק מטופלות
- בדיקה עצמית כל לילה — הודעה רק אם משהו נכשל
- שליחה מתוזמנת: תשובה לכרטיס טיוטה עם שעה (08:00) שולחת אותה בזמן
- סיכום בוקר: מה קרה בשיחות בלילה ומי מחכה לתשובה
- תשובה קולית כשמקליטים לסוכן
- כל קבוצה עובדת במקביל; פקודה שנקטעה לא רצה שוב לבד; התראה כשהודעה לא נקלטה; המודל קבוע לאורך סשן; תקרה כוללת לכל הקבוצות
- הגשר: עולה מחדש אחרי ניתוק, מגבלה יומית שלא מתאפסת, סקר ואיש קשר אמיתיים בטיוטה, עריכות ומחיקות נשמרות, השהיה רק על חסימה אמיתית
- תחזוקה: הגשר פוצל לקבצים קטנים + בדיקות לכל ה-API

## 1.0.7 — 2026-11-08
- כמה קבוצות בקרה: לכל קבוצה סשן, הוראות, מודל ותקרת עלות משלה; "➕ חבר קבוצה" מהלוח
- כרטיסיות שיחה בבר בולט מתחת לכותרת: קבוצה לכל כרטיסייה + "שיחה מקומית" בלי ווצאפ
- "שלח גם לווצאפ" לכל קבוצה, חיווי במחשב/בנייד, והמשך השיחה מהנייד מאותה נקודה
- חיפוש בכל ההיסטוריה (🔍 / Ctrl+K), סובל שגיאות כתיב, פותח את ההודעה בהקשר
- צירוף והדבקת קבצים בשיחה, כפתור ⛔ עצור, "הצג עוד" להודעות ארוכות

## 1.0.6 — 2026-11-07
- לחצן ימני בשיחה: העתק, גזור, הדבק, בחר הכול, העתק הודעה, העבר לשורת הכתיבה
- הודעת המצב של Claude מוצגת כבועה אחת בתוך השיחה, עם רשימת השלבים
- השיחה ממלאת את כל החלון ותיבת הכתיבה לא נחתכת; בחירת המודל בעמודה הצדדית

## 1.0.5 — 2026-11-07
- לוח בקרה: כתב השיחה ותיבת ההקלדה גדולים יותר
- כרטיס "תצוגה": גודל כתב השיחה, גודל הממשק, גופן ורקע שיחה (נשמר במחשב)
- כפתור "הפעל הכול מחדש" (גשר + סוכן)
- אנטר מעביר את ההודעה מיד לחלון השיחה, בלי שליחה כפולה; המתנה עד 60 שניות לגשר
- בחירת המודל עברה לתוך חלון השיחה, עם מסגרת שפועמת בזמן עבודה
- חלונות שלבים: 8 הפעולות האחרונות של Claude (קורא / עורך / מריץ / גיט…)
- בווצאפ: הודעת המצב לא נמחקת — נערכת לפי הפעולה ונשארת בסוף כ"✅ סיימתי"

## 1.0.4 — 2026-11-07
- תיקון חישוב העלות בסשן רציף: נשמרת עלות כל ריצה בלבד (קודם נספרה עלות מצטברת והתקרה היומית חסמה מוקדם מדי)
- כרטיס טיוטה ברור: מספר טיוטה, ושורה ראשונה "לחיצה ארוכה ← ✅ או 👍"
- /הפעל מחדש בקבוצה: הפעלה מחדש מסודרת של הסוכן ודיווח "עליתי מחדש" עם ההגדרות
- הסוכן מחכה לגשר בעלייה ושולח שוב הודעה שנכשלה כי הגשר לא עלה
- הודעת "החיבור חזר" כוללת סיבה משוערת
- העברת הודעות גם לתמונות, וידאו, הקלטות וקבצים
- בדיקות חדשות (אישור חד-פעמי, השהיה, כרטיס, עלות) · הערות גרסה ב-GitHub רק לגרסה הנוכחית

## 1.0.3 — 2026-11-07
- לוח בקרה: מגירת "נשלחו" עם טקסט ההודעה וסינון "לאנשים אחרים"
- מגירת "עלות": ניצול התקרה היומית ופילוח לפי מודל (נרשם מודל לכל ריצה)
- מגירת "התקבלו": קיבוץ לפי שיחה, חיפוש וסינון לפי שיחה, שמות אנשי קשר

## 1.0.2 — 2026-11-07
- אישור טיוטה בתגובת ✅ / ביטול ב-❌ על כרטיס הטיוטה
- יכולות גשר חדשות: שם/תיאור/תמונה/הגדרות קבוצה, משתתפים, קישור הזמנה, עריכה ומחיקת הודעות, חסימה, אודות, סטטוס, הצמדה, כוכב, סימון כנקרא, סקרים, איש קשר, העברה
- הגנה מעברית פגומה ("????") בשמות/תיאורים + tools/wa_admin.py שקורא מקובץ UTF-8
- תזכורות (tools/wa_remind.py), OCR אופליין (Tesseract עברית+אנגלית, או OCR של ווינדוס)
- בחירת מודל: /מודל בווצאפ + רשימה נפתחת בלוח עם הסברים; המלצה מתי להחליף; !! = המודל החזק להודעה אחת
- הודעת סטטוס אחת שנערכת בזמן שהסוכן עובד; סשן רציף עם סיכום בהחלפה
- לוח בקרה מעוצב מחדש: כותרת עם מצב וגרסה, סרגל חיבור לרוחב, שיחה עם תיבת המשך, פעילות היום, מגירת טיוטות עם אישור/מחיקה, כרטיס קבוצת הבקרה (שינוי שם / יצירת קבוצה ייעודית), שמירה בגיט ושחרור (מתחזק)
- הוסר: מצב שליחה עצמאית לזמן מוקצב, קוד טיוטה בטלפון (ADB)

## 1.0.1 — 2026-11-06
תשובות בכתב נטוי עם ציטוט ההודעה שלך · !!! מבטל את תקרת העלות לשעה · Claude זול יותר (Haiku לשאלות קצרות, בלי טעינת כלים מיותרים) · תקרה יומית ברירת מחדל 20$ / Italic replies quoting your message · !!! lifts the cost cap for an hour · cheaper Claude runs · 20 USD default cap

## 1.0.0 — 2026-11-06
First release of the enhanced fork.

**Bridge**
- REST API protected by a bearer token; push events `/api/events`; `/api/status`, `/api/policy`, `/api/react`, `/api/typing`, `/api/create_group`, `/api/leave_group`.
- Setup creates the private "Claude" control group automatically (no manual group creation).
- Outgoing messages stored (`send_log`); media downloaded on arrival with unique file names; fixed upstream 403 on media download (URL tokens kept).
- Polls and decrypted votes; edits and deletions; LID-addressed chats stored under the phone number; WAL databases; connection log.
- Send policy: drafts-only by default, time-limited auto mode, health guard (pause on throttling / temporary ban), human-like pacing, quoted replies.

**Agent**
- Chat with Claude from a WhatsApp control group: 👀/✅ reactions, progress note, files in and out, durable command queue, daily session rotation with hand-off, daily budget cap, light model for short questions.
- Local voice transcription (optional extra), Windows notifications on disconnect, nightly backup with retention, log rotation, plugins, Hebrew/English.

**Dashboard** — `WhatsAppDash.exe` (offline, tray icon, light/dark, Hebrew/English, self-update).

**MCP server** — `get_status`, `search_all`, `list_transcripts`, `list_polls`, `list_drafts`, `react_to_message`, quoted replies in `send_message`.

**Tooling** — `setup.cmd` wizard, `tools/selftest.py` (21 checks), Go and Python unit tests, GitHub Actions build and release.
