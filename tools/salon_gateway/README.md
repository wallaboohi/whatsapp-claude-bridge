# שרת ה-API בסלון (LiteLLM) — נוסף 24.11.2026

**מה זה:** כתובת אחת ומפתח אחד לכל הבינות החינמיות של הגשר, במחשב הסלון. כל תוכנת קוד שמדברת OpenAI (Aider, Cline, Crush, Continue, Roo, Kilo, Goose, OpenCode) או Anthropic מתחברת אליו פעם אחת, והנתב עובר לבד לספק הבא כשאחד נגמר או נופל.

- **כתובת (ברשת Tailscale בלבד):** `http://100.98.150.79:4000/v1` (או `salon-pc.tailb76767.ts.net:4000`)
- **מפתח:** `secrets/salon_gateway.key` בנייח (לא בקוד). בסלון: `C:\Users\yb-wh\litellm\keys.env` (הרשאה רק למשתמש).
- **שם מודל לקוד:** `free-code` — Codestral, Nemotron (OpenRouter), GLM-4.7-Flash, gpt-oss-120b (Groq), Gemini Flash, gpt-oss-120b (Cloudflare), Kilo auto. כל מודל גם בשמו (`mistral/codestral`, `zai/glm-4.7-flash`...): `GET /v1/models`.
- **הפעלה:** משימה מתוזמנת `YB-LiteLLM` בכניסה למשתמש בסלון ← `start.ps1`. מאזין רק ל-`127.0.0.1:4000`; `tailscale serve --bg --tcp 4000 tcp://127.0.0.1:4000` פותח אותו רק לרשת הפרטית (בלי כלל בחומת האש). כיבוי החשיפה: `tailscale serve --tcp=4000 off`.
- **יומן:** `C:\Users\yb-wh\litellm\litellm.log`.
- **בגשר:** ספק `salon_gateway` (דרך שרת התרגום 8799).
- **לא נכלל:** LM Studio (יקיר: גומר את הזיכרון). מודלים מקומיים בסלון — המעבד (i5-3570K, 4 ליבות, בלי כרטיס גרפי) איטי מדי; Ollama שם גם לא עולה מ-SSH.
- **נבדק חי 24.11:** 14 מתוך 18 ענו; הוסרו Gonka (המפתח מושהה), OVHcloud (403), Cloudflare qwen2.5-coder (תשובה לא תקינה). gemma-4-31b ב-OpenRouter החזיר 429 (עומס) ונשאר.

**חיבור תוכנה:** כתובת בסיס `http://100.98.150.79:4000/v1`, מפתח מ-`salon_gateway.key`, מודל `free-code`. למשל Aider: `aider --openai-api-base http://100.98.150.79:4000/v1 --openai-api-key <המפתח> --model openai/free-code`.

`config.example.yaml` כאן = ההגדרות בלי מפתחות ובלי מזהה החשבון של Cloudflare.
