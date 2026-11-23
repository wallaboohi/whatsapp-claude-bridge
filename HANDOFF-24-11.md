# המשך עבודה — הסשן הארוך 23–24.11.2026 (בינות קוד חינמיות, מפתחות, שרת הסלון, עריכת הודעות הגשר)

נכתב 24.11 בסוף הסשן. כל נושא: מה המצב, ומה נשאר. **מקור** = נבדק חי בסשן; **הסקה** = לא נבדק עד הסוף.

## ✅ מה בוצע ונשמר (Git: hub, NAS — `f227ad0`; ppe-tracker — `b373555`)
- **7 ספקים חדשים בגשר**: `aider`, `cline`, `crush`, `goose`, `kilo_cli` (סוכני קוד כ-CLI, OpenRouter/Kilo חינמי), `mistral` (Codestral), `zai` (GLM Flash). כולם ענו חי. **מקור**
- **שרת API בסלון** — LiteLLM, ספק `salon_gateway`, שם אחד `free-code` ל-7 ספקים עם מעבר אוטומטי. 14 מתוך 18 מודלים ענו. פרטים: [tools/salon_gateway/README.md](tools/salon_gateway/README.md). **מקור**
- **עריכת כל הודעות הגשר** — 954 טקסטים מהקוד (agent/owner_texts.py) ב-5 לשוניות "🤖 הגשר" בעורך האוטומציות (http://127.0.0.1:8796). השינויים נשמרים ב-`agent/owner_texts.json` וחלים לפני כל שליחה. **מקור** (בדיקות: tests/test_owner_texts.py)
- **Cerebras** הוסר מהמועמדים סופית (בתשלום); Z.ai במקומו באשף `/הוספת ספק חדש`.
- **כונן C**: מודלי LM Studio (10.3GB) וגיבוי הווצאפ ותיקיית הייבוא של הסוויצ'ר הועברו ל-`Y:\moved-from-C\`, עם קישור (junction) במקום המקורי — הכל ממשיך לעבוד.
- **מיזוג חכם עם ה-NAS**: קומיט Daily sync מ-19.11 (4 קבצי גיבוי שה-gitignore מחריג) מוזג להיסטוריה בלי להכניס את הקבצים; לא נדרס כלום.

## 🔴 לטיפול — לפי סדר
1. **הפעלה מחדש של הגשר** (`/הפעל מחדש`). הגשר הרץ בנייח הוא `c73d316` — יותר מ-50 קומיטים אחורה. **שכבת הנוסח של העורך חלה רק אחרי ההפעלה מחדש** (אחריה כל שמירה בעורך חלה מיד). גם 7 הספקים החדשים ו-`salon_gateway`.
2. **שחרור ל-GitHub** — origin מפגר ביותר מ-125 קומיטים. רק דרך `release.py` ובאישור יקיר למספר (הבא: **1.2.5**). בפעם הקודמת נחסם בבדיקת מידע אישי — לבדוק שוב.
3. **יקיר עובר על קובץ התיקונים** בעורך (הוא אמר שעוד לא עבר על הכל) — ובלשוניות החדשות של הגשר.
4. **מפתחות שלא בשימוש / לא עובדים:**
   - `openrouter.key3`..`key7` — הקוד משתמש רק ב-key ו-key2. החלטה: סבב מפתחות בשרת התרגום? (שינוי קוד)
   - SambaNova (5 מפתחות כולל key3) — 402, דורש אמצעי תשלום. להשאיר באשף או להסיר?
   - Chutes / nScale / DeepSeek — יתרה 0. `cloudflare.key4` — 401.
   - **Gonka** — המפתח מושהה (401 "API key is paused") — חדש מ-24.11. **OVHcloud** — 403.
   - Mistral: `mistral-small/medium/magistral` החזירו 429 (מגבלת קצב של התוכנית החינמית) — לא אומת שהם זמינים. **הסקה**
   - Z.ai: רק מודלי Flash חינמיים; glm-5.x בתשלום (1113).
   - **המפתחות של Z.ai ו-Mistral נשלחו בצ'אט** — אם רוצים זהירות, להחליף ולעדכן ב-secrets ובסלון.
5. **שרת הסלון:**
   - המפתחות שם הם עותק (`C:\Users\yb-wh\litellm\keys.env`) — מפתח שמתחלף בנייח לא מתעדכן שם לבד. לבנות סנכרון או לזכור.
   - Ollama בסלון לא עולה (מ-SSH: "Unable to init instance"); המעבד (i5-3570K) איטי למודלים מקומיים בכל מקרה.
   - אפשרות: לחבר את Ollama בלפטופ (GTX 1650) לנתב — דורש ש-Ollama יאזין לרשת.
   - אפשרות: להעביר את Aider/Crush/Cline/Goose ל-`free-code` של הסלון (היום הם ישירות על OpenRouter).
   - Cloudflare qwen2.5-coder מחזיר תשובה לא תקינה דרך LiteLLM — הוסר.
6. **עורך ההודעות — הרחבות:** הקטלוג כולל רק את `agent.py`. חסרים: `bridge_direct.py`, `tools/*.py` (מזג אוויר, תזכורות, wa_*), הטקסטים באנגלית, והנחיות לבינה (הוחרגו בכוונה — לא יוצאות לווצאפ). 7 טקסטים נעולים (הגשר מזהה לפיהם).
7. **כונן C — מועמדים נוספים** (19GB פנויים לפני ההעברה): סל המיחזור 10.1GB (ריקון = מחיקה סופית, רק באישור יקיר), Downloads 10.1GB, Desktop 12.7GB (כולל `AA285_non_installer.zip` 3GB), `.cache\huggingface` 7.4GB (בשימוש שרת הדחיסה — להעביר רק עם קישור), מטמון uv 4.5GB (`uv cache prune`), npm-cache 2GB, Jan 3.2GB (ספק `jan_app_ybhw` — לא להזיז בלי בדיקה).
8. **`agent/providers/shared/tools/ask_done_485/`** — כלי חד-פעמי שספק NVIDIA שמר לבד (מסמן את נושא #485 כבוצע). לא נשמר ב-Git. להשאיר / להעביר לסל?
9. **inkling-2-mini** (thinkingmachines) — בתשלום ($0.075/$0.30 למיליון). לא נוסף; החלטה של יקיר.
10. **בדיקה לא יציבה**: `test_context.py::test_a_fresh_session_gets_the_conversation_and_the_way_to_read_more` נכשלה פעם אחת בריצה משותפת עם קבצים אחרים, ולא שוחזרה (15/15 בשלוש ריצות). לחקור סדר בדיקות.
11. **זהות Git**: במאגר הגשר הכותב הוא "Your Name <you@example.com>" (בהגדרות המאגר, כנראה בכוונה לפרטיות). ב-ppe-tracker אין זהות מוגדרת — הקומיטים נעשו בשם WallaBoohi כמו בהיסטוריה.

## איפה מה
- ספקים: `agent/providers.json` · מפתחות: `secrets/` (לא בקוד) · שרת הסלון: `tools/salon_gateway/` + בסלון `C:\Users\yb-wh\litellm\`, משימה `YB-LiteLLM`
- עורך: `C:\Users\walla\ppe-tracker\automation_editor.py` (8796) · הנוסח: `agent/owner_texts.json` · היסטוריית שמירות: `ppe-tracker/segment_d_state/editor_history/`
- Aider: `~/.aider.conf.yml` (ASCII בלבד) · Crush: `%LOCALAPPDATA%\crush\crush.json` · Cline: `~/.cline` · Goose: `~/.local/bin/goose.exe`
