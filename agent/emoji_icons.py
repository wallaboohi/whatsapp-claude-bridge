"""Owner 18.11: 🔥 on one of the owner's own messages adds fitting emoji to it — after the words they describe, his text and order
untouched. Example: "מחר ב-8 פגישה עם הספק על המשאית" → "מחר ב-8 ⏰ פגישה 🤝 עם הספק 🏭 על המשאית 🚚".

Pure module (no I/O): a large Hebrew keyword → emoji table with prefix (ו ה ב ל מ ש כ) and suffix (plural / construct /
possessive) stemming, a density limit (about one emoji per two words), no emoji used twice in one message, and an optional
AI fallback (a callable the agent passes in) for words the table does not know. The text itself is never rewritten: the
code only inserts " <emoji>" after a word, so whatever the table or the AI returns, the owner's words stay exactly as written."""
import json
import os
import re

# ---------------------------------------------------------------------------------------------------------------------------
# The table. Each line: "<words, singular / base form, separated by spaces> : <emoji alternatives, first = preferred>".
# Alternatives keep a message varied: when the first one is already used in the message, the next one is taken.
# Multi-word phrases are written with "_" ("חדר_אוכל") and are matched before single words.
# Category (section name) = adjacent words of the same category get one emoji (the last one): "מחר ב-8" → only ⏰ after ב-8.
# Priority: higher wins when the message has more matches than its emoji budget.
# ---------------------------------------------------------------------------------------------------------------------------
_TABLE = {
    ("time", 3): """
        שעה שעות שעון בשעה : ⏰ 🕗 ⌚
        דקה דקות רגע שניה שנייה : ⏱️ ⏳
        בוקר בבוקר : 🌅 ☀️
        צהריים צהרים בצהריים : 🌞 🕛
        ערב בערב : 🌆 🌇
        לילה בלילה חצות : 🌙 🌃
        היום : 📆 🗓️
        מחר מחרתיים אתמול שלשום : 📅 🗓️
        תאריך יום ימים שבוע חודש שנה רבעון : 📅 🗓️ 📆
        ראשון שני שלישי רביעי חמישי שישי שבת סופש סוף_שבוע : 📅 🗓️
        דדליין מועד יעד לוח_זמנים לו"ז לוז : ⏳ 📆
        עכשיו מיד דחוף בהקדם : ⚡ 🚨
        איחור מאחר מאחרים איחרתי מאוחר : 🐢 ⌛
        מוקדם מוקדמת : 🐓 🌄
        חג חגים פסח סוכות חנוכה פורים ראש_השנה : 🎉 🕎
        יום_הולדת : 🎂 🥳
        חופש חופשה : 🏖️ 🌴
    """,
    ("meeting", 3): """
        פגישה פגישת ישיבה ישיבת מפגש : 🤝 👥
        כנס הרצאה סדנה הדרכה תדריך : 🎤 🧑‍🏫
        ראיון : 🗣️ 🎙️
        הסכם עסקה חוזה : 🤝 ✍️ 📜
        תיאום : 🔄 🗓️
    """,
    ("people", 2): """
        ספק ספקים ספקית : 🏭 📦
        לקוח לקוחה : 🧑‍💼 🤝
        מנהל מנהלת מנכ"ל מנכל בוס אחראי ממונה : 👔 🧑‍💼
        מנהל_עבודה מנהל_אתר מהנדס מהנדסת : 👷 📐
        עובד עובדת עובדים צוות פועל פועלים : 👷 🧑‍🏭 👥
        קבלן קבלנים קבלן_משנה : 👷‍♂️ 🏗️
        מאבטח מאבטחים שומר שומרים קב"ט קבט סייר : 💂 🛡️
        שוטר שוטרים משטרה : 👮 🚓
        חייל חיילים צבא צה"ל צהל מילואים : 🪖 🎖️
        נהג נהגים נהגת : 🧑‍✈️ 🚘
        טכנאי חשמלאי אינסטלטור מכונאי : 🧑‍🔧 🔧
        רופא רופאה חובש פרמדיק אחות : 🧑‍⚕️ 🩺
        עורך_דין עו"ד עוד עורכת_דין שופט שופטת : ⚖️ 🧑‍⚖️
        מורה גננת : 🧑‍🏫 📚
        ילד ילדה ילדים ילדות תינוק תינוקת : 🧒 👶
        בן בת : 👦 👧
        אבא אמא הורים הורה : 👨‍👩‍👧 👪
        אישה אשה נשים : 👩 💁‍♀️
        איש אנשים גבר גברים : 👨 🧑
        חבר חברה חברים : 🫂 👫
        משפחה : 👨‍👩‍👧‍👦 🏡
        סבא סבתא : 👴 👵
        אורח אורחים : 🛎️ 🧳
        שכן שכנים : 🏘️ 👋
        מתנדב מתנדבים : 🙋 💪
        סגן סגנית : 🎖️ 🧑‍💼
    """,
    ("vehicle", 3): """
        משאית טנדר : 🚚 🛻
        רכב אוטו מכונית רכבים : 🚗 🚙
        ג'יפ גיפ : 🚙 🛻
        אוטובוס הסעה הסעות מיניבוס : 🚌 🚐
        מונית : 🚕 🚖
        אופנוע קטנוע : 🏍️ 🛵
        אופניים : 🚲 🚴
        רכבת : 🚆 🚄
        מטוס טיסה טיסות : ✈️ 🛫
        אונייה ספינה סירה : 🚢 ⛵
        מסוק : 🚁 🛩️
        טרקטור מחפר באגר שופל : 🚜 🏗️
        מנוף עגורן : 🏗️ 🪝
        מלגזה : 🏗️ 📦
        אמבולנס : 🚑 🏥
        כבאית : 🚒 🧯
        גרר גרירה : 🚛 🪝
        דלק סולר בנזין תדלוק תחנת_דלק : ⛽ 🛢️
        צמיג צמיגים פנצ'ר פנצר : 🛞 🔧
        חניה חנייה חניון : 🅿️ 🚗
        כביש כבישים דרך מסלול : 🛣️ 🗺️
        פקק פקקים תנועה : 🚦 🚥
        רמזור : 🚦 🚥
        טסט רישוי רישיון רשיון : 🪪 📄
        ק"מ קילומטר קילומטרים קמ : 📏 🛣️
        נסיעה נסיעות לנסוע נוסע נוסעת נוסעים נסעתי נסענו : 🚗 🛣️
        משלוח הובלה הובלות שילוח : 📦 🚚
    """,
    ("place", 2): """
        בית בבית הביתה דירה : 🏠 🏡
        משרד משרדים : 🏢 🗄️
        מפעל מחסן מחסנים : 🏭 📦
        אתר אתרים שטח : 📍 🗺️
        מחנה בסיס מוצב : 🏕️ ⛺
        עיר : 🏙️ 🌆
        כפר מושב קיבוץ יישוב ישוב : 🏘️ 🌾
        בית_חולים מרפאה קופת_חולים : 🏥 🩺
        בית_ספר גן בית_ספר : 🏫 🎒
        אוניברסיטה מכללה : 🎓 🏛️
        בנק : 🏦 💳
        דואר : 🏤 📮
        חנות קניון סופר סופרמרקט שוק : 🛒 🏬
        מסעדה בית_קפה קפיטריה : 🍽️ ☕
        מלון צימר לינה : 🏨 🛏️
        חדר חדרים : 🚪 🛏️
        חדר_אוכל : 🍽️ 🥄
        מקלט ממ"ד ממד : 🛡️ 🚪
        בית_כנסת : 🕍 ✡️
        ים חוף : 🌊 🏖️
        הר הרים גבעה : ⛰️ 🏔️
        מדבר נגב ערבה : 🏜️ 🐪
        גבול גבולות : 🛂 🚧
        ירושלים : 🕌 🏛️
        תל_אביב : 🏙️ 🌃
        אילת : 🐠 🏝️
        חו"ל חול : 🌍 ✈️
        שדה_תעופה נתב"ג נתבג : 🛫 🛄
        מעבר מחסום : 🚧 🛂
        כניסה יציאה שער שערים : 🚪 ↔️
    """,
    ("work", 3): """
        גדר גדרות גידור : 🚧 🧱
        עבודה עבודות פרויקט מקטע משמרת משמרות : 🛠️ 🏗️
        בנייה בניה בניין בנין יסודות : 🏗️ 🧱
        בטון יציקה : 🧱 🪨
        ברזל פלדה מתכת : ⚙️ 🔩
        ריתוך רתך רתכת : 👨‍🏭 🔥
        חפירה חפירות חופר : ⛏️ 🕳️
        עפר חול אבן אבנים סלע : 🪨 ⛰️
        צינור צנרת : 🔩 🚰
        חשמל חשמלי כבל כבלים : ⚡ 🔌
        גנרטור : 🔋 ⚡
        מצלמה מצלמות : 📷 📹
        חיישן חיישנים מכ"ם מכם : 📡 🛰️
        אנטנה תורן : 📡 🗼
        תאורה פנס פנסים : 💡 🔦
        אבטחה ביטחון בטחון מיגון בטיחות : 🛡️ 🦺
        קסדה קסדות : ⛑️ 🪖
        אפוד אפודים וסט ווסט : 🦺 👷
        חליפה חליפות סרבל סרבלים ביגוד : 🥼 👕
        חולצה חולצות מכנס מכנסיים : 👕 👖
        נעל נעליים מגף מגפיים : 🥾 👞
        כפפה כפפות : 🧤 ✋
        משקפי_מגן משקפיים : 🥽 👓
        ציוד : 🧰 📦
        כלי כלים ארגז_כלים : 🧰 🛠️
        פטיש : 🔨 🛠️
        מברג : 🪛 🔧
        מפתח_ברגים מפתח_שוודי : 🔧 🔩
        מסור : 🪚 🪵
        מקדחה : 🔩 🛠️
        סולם : 🪜 🧗
        חבל חבלים שרשרת : 🪢 ⛓️
        מנעול מנעולים : 🔒 🔐
        מפתח מפתחות : 🔑 🗝️
        תיקון תיקונים לתקן תקלה תקלות : 🔧 🛠️
        בדיקה בדיקות לבדוק ביקורת : 🔍 ✅
        תחזוקה : 🧰 🔧
        מלאי : 📦 📊
        הזמנה הזמנות להזמין : 🧾 🛒
        רכש קנייה קניות לקנות : 🛒 🛍️
        אספקה : 📦 🚚
        חבילה חבילות ארגז ארגזים קרטון : 📦 🎁
        משטח משטחים : 🪵 📦
        נוכחות : 🕘 📋
        דוח דו"ח דוחות דו"חות : 📊 📑
        סיכום סיכומים : 📝 📌
        תוכנית תכנית תכנון : 🗺️ 📐
        שרטוט שרטוטים מפה מפות : 🗺️ 📐
        משימה משימות מטלה מטלות : ✅ 📌
        בעיה בעיות : ⚠️ ❗
        פתרון פתרונות : 💡 ✅
        סכנה מסוכן אזהרה : ⚠️ ☢️
        תאונה פציעה פצוע : 🚑 🩹
        שריפה אש : 🔥 🧯
        מטף מטפים : 🧯 🔥
        אזעקה : 🚨 📢
        חירום : 🚨 🆘
        פיגוע : 🚨 💥
        ירי : 💥 🎯
        נשק רובה אקדח : 🔫 🎯
        מכשיר_קשר קשר : 📻 🎙️
        רחפן רחפנים : 🛸 📡
        מחשב לפטופ מחשבים : 💻 🖥️
        מדפסת הדפסה : 🖨️ 📄
        שרת רשת אינטרנט וויפי ויפי : 🌐 📶
        תוכנה אפליקציה אפליקציות קוד : 💻 📲
        בוט אוטומציה : 🤖 ⚙️
        סוללה סוללות מטען : 🔋 🔌
    """,
    ("document", 2): """
        מסמך מסמכים טופס טפסים קובץ קבצים : 📄 📁
        מכתב מכתבים : ✉️ 📨
        מייל מיילים דוא"ל אימייל : 📧 📨
        חשבונית חשבוניות קבלה קבלות : 🧾 💳
        הצעת_מחיר : 🧾 💲
        אישור אישורים : ✅ 📃
        חתימה חתימות לחתום : ✍️ 🖊️
        רשימה רשימות טבלה טבלאות : 📋 🗒️
        אקסל גיליון גליון : 📊 📈
        תמונה תמונות צילום צילומים : 📸 🖼️
        סרטון סרטונים וידאו : 🎬 📹
        ספר ספרים : 📚 📖
        מחברת פתק פתקים : 📒 🗒️
        תעודה תעודות : 🎓 📜
        תעודת_זהות ת"ז תז : 🪪 🆔
        דרכון : 🛂 📘
        עט עיפרון : 🖊️ ✏️
        מספר מספרים : 🔢 #️⃣
        סיסמה סיסמא : 🔐 🔑
        חוק חוקים נוהל נהלים כלל כללים : 📜 ⚖️
        תיק : 💼 📁
    """,
    ("money", 2): """
        כסף מזומן : 💰 💵
        שקל שקלים ש"ח שח : 💰 🪙
        דולר דולרים : 💵 💲
        יורו : 💶 💰
        משכורת שכר תשלום תשלומים : 💸 💰
        מחיר מחירים עלות עלויות : 🏷️ 💲
        הנחה מבצע : 🏷️ 🎯
        תקציב : 📊 💰
        חוב חובות : 💳 📉
        אשראי כרטיס_אשראי : 💳 🏧
        העברה_בנקאית : 🏦 💸
        קנס קנסות : 🧾 😬
        רווח הכנסה הכנסות : 📈 💹
        הפסד הוצאה הוצאות : 📉 💸
        מתנה מתנות : 🎁 🎀
    """,
    ("food", 2): """
        אוכל ארוחה ארוחות מנה מנות : 🍽️ 🥘
        ארוחת_בוקר : 🍳 🥐
        ארוחת_צהריים : 🍲 🥗
        ארוחת_ערב : 🍝 🌙
        קפה אספרסו : ☕ 🫘
        תה : 🍵 🫖
        מים בקבוק בקבוקים : 💧 🚰
        שתייה משקה משקאות : 🥤 🧃
        בירה : 🍺 🍻
        יין : 🍷 🍇
        לחם פיתה פיתות לחמניה לחמנייה : 🍞 🥖
        פיצה : 🍕 🧀
        המבורגר : 🍔 🍟
        שווארמה שוארמה פלאפל : 🌯 🥙
        סלט ירקות ירק : 🥗 🥬
        פרי פירות : 🍎 🍉
        תפוח : 🍎 🍏
        בננה : 🍌 🍎
        עוף שניצל : 🍗 🐔
        בשר מנגל על_האש סטייק : 🥩 🍖
        דג דגים : 🐟 🍣
        ביצה ביצים : 🥚 🍳
        גבינה : 🧀 🥛
        חלב : 🥛 🍼
        אורז : 🍚 🍙
        פסטה : 🍝 🍜
        מרק : 🍲 🥣
        עוגה עוגות : 🍰 🎂
        עוגיה עוגיות : 🍪 🥠
        שוקולד : 🍫 🍬
        גלידה : 🍦 🍨
        ממתק ממתקים : 🍬 🍭
        קייטרינג קיטרינג מגש מגשים : 🍱 🍽️
        מטבח לבשל בישול : 🍳 👩‍🍳
        קרח : 🧊 ❄️
        רעב רעבים : 😋 🍴
    """,
    ("weather", 2): """
        שמש שמשי : ☀️ 🌞
        גשם גשמים : 🌧️ ☔
        סערה סופה ברק ברקים : ⛈️ 🌩️
        שלג : ❄️ ☃️
        רוח רוחות : 💨 🌬️
        חום שרב חמסין : 🥵 🌡️
        קור : 🥶 ❄️
        ענן עננים ערפל : ☁️ 🌫️
        מזג_אוויר מזג_האוויר : 🌤️ 🌡️
        שקיעה זריחה : 🌅 🌄
        ירח : 🌙 🌕
        כוכב כוכבים : ⭐ ✨
        אבק : 🌪️ 😷
        בוץ : 🟫 🥾
        שיטפון הצפה : 🌊 🚱
    """,
    ("nature", 1): """
        עץ עצים : 🌳 🌲
        פרח פרחים : 🌸 💐
        צמח צמחים עשב דשא : 🌱 🌿
        כלב כלבים : 🐕 🐶
        חתול חתולים : 🐈 🐱
        נחש נחשים : 🐍 ⚠️
        ציפור ציפורים : 🐦 🕊️
        סוס סוסים : 🐎 🐴
        פרה פרות : 🐄 🐮
        כבש כבשים : 🐑 🐏
        חרק חרקים יתוש יתושים : 🦟 🐜
        עקרב : 🦂 ⚠️
        זבוב זבובים : 🪰 🦟
    """,
    ("comm", 2): """
        טלפון פלאפון נייד סלולרי : 📱 ☎️
        שיחה שיחות להתקשר התקשר התקשרתי מתקשר : 📞 ☎️
        הודעה הודעות : 💬 📩
        ווצאפ וואטסאפ וואצאפ : 💬 📲
        קבוצה קבוצות : 👥 💬
        הקלטה הקלטות : 🎙️ 🎧
        שאלה שאלות : ❓ 🤔
        תשובה תשובות : 💬 ✅
        עדכון עדכונים לעדכן : 🔔 📢
        הודעה_לציבור הכרזה פרסום מודעה : 📢 📣
        תזכורת תזכורות : 🔔 ⏰
        סקר סקרים : 📊 🗳️
        הזמנה_לאירוע אירוע אירועים : 🎟️ 🎉
        מסיבה חגיגה : 🥳 🎊
        חתונה : 💍 👰
        לוויה הלוויה ניחום שבעה : 🕯️ 🖤
        ברית : 👶 ✡️
        בר_מצווה בת_מצווה : 🎉 ✡️
    """,
    ("health", 2): """
        חולה מחלה חום_גוף : 🤒 🤧
        תרופה תרופות כדור כדורים : 💊 🩹
        זריקה חיסון : 💉 🩺
        בדיקת_דם : 🩸 🧪
        שיניים רופא_שיניים : 🦷 🪥
        עייף עייפה עייפים : 😴 🥱
        שינה לישון ישן : 😴 🛌
        ספורט אימון כושר : 🏋️ 💪
        ריצה לרוץ : 🏃 👟
        הליכה ללכת : 🚶 👣
        כדורגל : ⚽ 🥅
        כדורסל : 🏀 ⛹️
        שחייה בריכה : 🏊 🩱
        מוזיקה שיר שירים : 🎵 🎶
        סרט סרטים : 🎬 🍿
        משחק משחקים : 🎮 🎲
        טיול טיולים : 🥾 🗺️
        תפילה להתפלל : 🙏 🕍
        שבת_שלום : 🕯️ 🍷
    """,
    ("feeling", 2): """
        תודה תודות מודה : 🙏 💐
        בהצלחה : 🍀 💪
        מזל_טוב : 🎉 🥂
        כל_הכבוד ישר_כוח יפה_מאוד : 👏 🏆
        מצוין מעולה מושלם סבבה אחלה : 👌 💯
        שמח שמחה שמחים : 😊 😄
        עצוב עצובה עצב : 😢 😔
        כועס כועסת כעס עצבני : 😠 😤
        מפחד פחד חושש : 😨 😰
        לחץ לחוץ לחוצה מתח : 😬 😵‍💫
        אהבה אוהב אוהבת : ❤️ 🥰
        הפתעה מופתע : 😲 🎁
        צחוק מצחיק : 😂 🤣
        מתנצל סליחה מצטער : 🙇 😔
        בעייתי : 😕 ⚠️
        שלום היי ביי להתראות : 👋 🙂
        בוקר_טוב : 🌞 ☕
        לילה_טוב : 🌙 😴
        ערב_טוב : 🌆 ✨
        הצלחה ניצחון : 🏆 🎯
        כישלון כשלון : 💔 📉
        רעיון רעיונות : 💡 🧠
        חשוב חשובה : ❗ 📌
        סוד סודי : 🤫 🔒
        מוכן מוכנה מוכנים : ✅ 👍
        בטוח : 👍 💯
        אולי : 🤷 🤔
        כן : 👍 ✔️
        לא_בטוח : 🤔 🤷
        נגמר סיימתי הסתיים בוצע : ✅ 🏁
        התחלה להתחיל מתחילים : 🚀 🏁
        חדש חדשה חדשים : 🆕 ✨
        ישן ישנה : 🗃️ 🕰️
        מהר מהיר : 💨 ⚡
        לאט איטי : 🐢 🐌
        גדול גדולה ענק : 🐘 📏
        קטן קטנה : 🐜 🤏
        חם חמה : 🥵 🌡️
        קר : 🥶 🧊
        יקר יקרה : 💸 💎
        זול זולה : 🏷️ 👛
        נקי ניקיון לנקות : 🧹 ✨
        מלוכלך לכלוך זבל פסולת : 🗑️ 🧹
        שבור שבורה נשבר : 💔 🔨
        אבוד אבד נעלם : 🔎 ❓
        מצאתי נמצא : 🔎 🎯
        סגור סגורה נסגר : 🔒 🚫
        פתוח פתוחה נפתח : 🔓 🟢
        ביטול בוטל לבטל : ❌ 🚫
        אסור : 🚫 ⛔
        מותר : ✅ 🟢
    """,
    ("chat", 2): """
        ברור נכון בטח בדיוק כמובן : ✅ 💯
        הרבה המון מלא : 💯 📈
        אח אחי אחותי אחיי אחים אחשלי : 🤜 🫂
        יפה יופי מהמם מהממת : 😍 ✨
        צוחק צוחקת צוחקים : 😂 🤣
        וואו וואי מרתק מדהים מדהימה : 🤩 😮
        מטורף מטורפת שיגעון משוגע : 🤯 🌀
        כיף בכיף כיפי : 😎 🎈
        חזק חזקה חזקים : 💪 🦾
        מגניב מגניבה : 😎 🆒
        למעלה מעל : ⬆️ 🔝
        למטה מתחת : ⬇️ 🔻
        ריסוס לרסס מרסס מרססים ריסס : 💦 🌫️
        גומרים גמור גמורים הורגים : 😵 🥴
        מה_קרה איך_קרה : 😮 ❓
        שאלה שאלות : ❓ 🤔
        תשובה תשובות : 💬 ✅
        נשיקה נשיקות : 😘 💋
        חיבוק חיבוקים : 🤗 🫂
        טוב טובה מעולה מצוין מצויין סבבה : 👍 👌
        בסדר אוקיי אוקי : 👌 🆗
    """,
    ("action", 1): """
        עזרה לעזור עוזר : 🆘 🤝
        לשלוח שלחתי נשלח שליחה : 📤 📨
        לקבל קיבלתי התקבל : 📥 📬
        להביא הבאתי : 🫴 📦
        לחכות מחכה מחכים המתנה : ⏳ 🪑
        לחשוב חושב : 🤔 💭
        לכתוב כותב כתבתי : ✍️ 📝
        לקרוא קורא קראתי : 📖 👀
        לראות רואה ראיתי : 👀 🔭
        לשמוע שומע שמעתי : 👂 🎧
        לאכול אוכלים : 😋 🍴
        לשתות שותים : 🥤 💧
        לישון : 😴 🛌
        לעבוד עובדים_קשה : 💪 🛠️
        לנוח מנוחה הפסקה : 🧘 ☕
        לחזור חוזר חזרתי : 🔙 🔁
        להגיע מגיע מגיעה מגיעים הגעתי הגיע הגיעו : 📍 🏁
        לצאת יוצא יצאתי : 🚶 🚪
        לבנות בונה בונים : 🏗️ 🧱
        למכור מכירה : 🏷️ 💲
        להעביר העברה העברתי : 🔀 ➡️
        לשמור שמירה : 💾 🛡️
        למחוק מחיקה : 🗑️ ❌
        לנצח ניצחנו : 🏆 🥇
    """,
    ("misc", 1): """
        ראשון_במקום מקום_ראשון : 🥇 🏆
        מקום : 📍 🧭
        מטרה מטרות : 🎯 🏹
        תוצאה תוצאות : 📊 🏁
        גרף גרפים נתונים סטטיסטיקה : 📈 📊
        אחוז אחוזים : 💯 📊
        כמות מספר_עובדים : 🔢 📊
        שאלון : 📝 ❓
        ארון ארונות : 🗄️ 🚪
        שולחן שולחנות : 🪑 🍽️
        כיסא כיסאות כסא : 🪑 💺
        מיטה מיטות : 🛏️ 😴
        מזגן מזגנים : ❄️ 🌬️
        מקרר מקררים : 🧊 🥶
        מים_חמים דוד_שמש : 🚿 ♨️
        מקלחת מקלחות : 🚿 🧼
        שירותים : 🚻 🧻
        כביסה מכונת_כביסה : 🧺 👕
        חלון חלונות : 🪟 🌤️
        דלת דלתות : 🚪 🔑
        קיר קירות חומה : 🧱 🏰
        גג גגות : 🏠 ☂️
        מדרגות : 🪜 ⬆️
        מעלית : 🛗 ⬆️
        שקית שקיות : 🛍️ 🗑️
        שעון_נוכחות : 🕘 💳
        כוכב_צפון : ⭐ 🧭
        דגל דגלים : 🚩 🇮🇱
        ישראל : 🇮🇱 ✡️
        עולם : 🌍 🌐
        ברברי ברברים ברבריות ברבריים פראי פראית : 🧔‍♂️ 🪓
        טרזן ג'ונגל ג'ונגלים יער יערות : 🌴 🦍
    """,
    # owner 25.11 21:47: whole families of icons that were never used: directions, media controls, colours, moon phases (numbers and clocks: _special)
    ("dir", 2): """
        ימינה ימין ימנית ימני : ➡️ ↪️
        שמאלה שמאל שמאלית שמאלי : ⬅️ ↩️
        צפון צפונה צפוני צפונית : ⬆️ 🧭
        דרום דרומה דרומי דרומית : ⬇️ 🧭
        מזרח מזרחה מזרחי מזרחית : ➡️ 🧭
        מערב מערבה מערבי מערבית : ⬅️ 🧭
        צפון-מזרח צפון־מזרח צפון_מזרח : ↗️ 🧭
        צפון-מערב צפון־מערב צפון_מערב : ↖️ 🧭
        דרום-מזרח דרום־מזרח דרום_מזרח : ↘️ 🧭
        דרום-מערב דרום־מערב דרום_מערב : ↙️ 🧭
        אחורה לאחור : ⏪ 🔙
        הלוך_ושוב הלוך-ושוב : ↔️ 🔄
        מעלה_ומטה למעלה_ולמטה : ↕️ 🔃
        סבב סבבים סיבוב סיבובים : 🔄 🔁
        חזרה_אחורה : ↩️ 🔙
    """,
    ("media", 2): """
        נגן לנגן הפעל להפעיל : ▶️ 🎵
        השהה להשהות השהיה : ⏸️ ⏳
        עצור תעצור לעצור עצירה : 🛑 ⏹️
        הקלט הקלטה מקליט להקליט : ⏺️ 🎙️
        הבא הבאה : ⏭️ ➡️
        הקודם הקודמת : ⏮️ ⬅️
    """,
    ("color", 2): """
        אדום אדומה אדומים אדומות : 🔴 🟥
        כתום כתומה כתומים כתומות : 🟠 🟧
        צהוב צהובה צהובים צהובות : 🟡 🟨
        ירוק ירוקה ירוקים ירוקות : 🟢 🟩
        כחול כחולה כחולים כחולות : 🔵 🟦
        סגול סגולה סגולים סגולות : 🟣 🟪
        חום חומה חומים חומות : 🟤 🟫
        שחור שחורה שחורים שחורות : ⚫ ⬛
        לבן לבנה לבנים לבנות : ⚪ ⬜
        ורוד ורודה : 🩷 🌸
        אפור אפורה : 🩶 ⚪
        תכלת : 🩵 🔵
    """,
    ("symbol", 2): """
        פלוס : ➕ ➕
        מינוס : ➖ 🔻
        חילוק : ➗ ➖
        כפל : ✖️ ❌
        אינסוף : ♾️ ♾️
        משולש : 🔺 🔻
        יהלום : 💠 🔷
        עיגול : ⭕ 🔘
        חינם בחינם חופשי : 🆓 🎁
        משתיק השתק להשתיק השתקה : 🔇 🤫
        עוצמת_קול : 🔊 🔉
        סיגריה סיגריות סיגריה_אלקטרונית : 🚬 🚭
        אסור_לעשן : 🚭 🚬
        אנטנה אנטנות : 📡 📶
    """,
    ("heart", 2): """
        לב לבבות לבבי : ❤️ 💖
        לב_שבור שבר_לב : 💔 😢
        לב_כתום : 🧡 🍊
        לב_צהוב : 💛 🌻
        לב_ירוק : 💚 🍀
        לב_כחול : 💙 🌊
        לב_סגול : 💜 🔮
        לב_שחור : 🖤 🏴
        לב_לבן : 🤍 🕊️
        לב_חום : 🤎 🍫
        לב_ורוד : 🩷 🌸
        חיבוק חיבוקים מתחבק : 🤗 🫂
        נשיקה נשיקות מנשק : 😘 💋
        רומנטי רומנטיקה זוג זוגי : 💑 💕
        חתונה כלה חתן נישואין : 💒 👰
        אירוסין טבעת : 💍 💑
        אהוב אהובה יקירי יקירתי חביבי חיים_שלי : 💕 🥰
        געגוע מתגעגע מתגעגעת : 🥺 💭
        אכפת אכפתיות : 💞 🤲
        הערכה מעריך מעריכה : 🙏 💝
    """,
    ("squared", 2): """
        מידע : ℹ️ 📋
        מגניב קול : 🆒 😎
        בגד_ים בגדי_ים : 🩱 🏊
        בד בדים : 🧶 🧵
        סוג_דם : 🩸 🅰️
        שירותים שרותים : 🚻 🚾
        גברים_שירותים : 🚹 🚻
        נשים_שירותים : 🚺 🚻
        נגישות נכים כיסא_גלגלים : ♿ 🧑‍🦽
        אסור_כניסה אין_כניסה : ⛔ 🚫
        סימן_קריאה : ❗ ❕
        סימן_שאלה : ❓ ❔
        שלט שלטים : 🪧 🚏
        אזהרת_קרינה קרינה : ☢️ ⚠️
        חומרים_מסוכנים רעל : ☣️ ☠️
        גרעין גרעיני : ⚛️ ☢️
        מחזור מחזור_חומרים : ♻️ 🔄
    """,
    ("food2", 2): """
        סושי : 🍣 🥢
        אטריות : 🍜 🥢
        דים_סאם כיסונים כיסון : 🥟 🥢
        טורטייה בוריטו טאקו : 🌮 🌯
        צ'יפס תפוחי_אדמה : 🍟 🥔
        נקניק נקניקייה נקניקיות : 🌭 🥓
        בייקון : 🥓 🍳
        כריך סנדוויץ סנדביץ' כריכים : 🥪 🍞
        פנקייק פנקייקים : 🥞 🧇
        וופל ופלים : 🧇 🥞
        קרואסון מאפה מאפים בורקס : 🥐 🥧
        בייגל בייגלה : 🥨 🥯
        חומוס טחינה : 🫓 🥙
        זיתים זית : 🫒 🌿
        מלפפון חמוץ מלפפונים : 🥒 🧂
        עגבנייה עגבניה עגבניות : 🍅 🥗
        גזר : 🥕 🥬
        תירס : 🌽 🍿
        פלפל פלפלים : 🌶️ 🫑
        בצל שום : 🧅 🧄
        תפוח_אדמה בטטה : 🥔 🍠
        אבטיח מלון : 🍉 🍈
        ענבים : 🍇 🍷
        תות תותים : 🍓 🍰
        דובדבן דובדבנים אפרסק : 🍒 🍑
        מנגו אננס : 🥭 🍍
        לימון תפוז תפוזים : 🍋 🍊
        אבוקדו : 🥑 🥗
        קוקוס : 🥥 🌴
        אגוז אגוזים בוטנים בוטן שקדים : 🥜 🌰
        דבש : 🍯 🐝
        חמאה : 🧈 🥞
        מלח : 🧂 🥫
        שימורים קופסת_שימורים : 🥫 🥄
        תבשיל קדרה סיר : 🥘 🍲
        מנת_חמין חמין צ'ולנט : 🍲 🥘
        פופקורן : 🍿 🎬
        דונאט סופגנייה סופגניות : 🍩 🍪
        קפה_קר שייק : 🥤 🧋
        חלב_שוקו שוקו : 🥛 🍫
        אלכוהול וודקה ויסקי קוקטייל : 🥃 🍸
        שמפניה : 🍾 🥂
        כוס כוסות : 🥛 🥂
        סכין מזלג כף כפית : 🍴 🥄
        צלחת צלחות : 🍽️ 🥣
        מקלות_אכילה : 🥢 🍜
        ארוחה_קלה חטיף חטיפים נשנוש : 🥨 🍿
    """,
    ("clothes", 2): """
        שמלה שמלות : 👗 👘
        חצאית : 👗 👚
        עניבה : 👔 🤵
        חולצת_טי טישירט : 👕 🎽
        סווטשירט קפוצון קפוצ'ון : 🧥 👕
        מעיל ג'קט גקט : 🧥 🧣
        צעיף : 🧣 🧥
        כובע כובעים : 🧢 🎩
        כובע_גרב : 🧢 🎓
        גרביים גרב : 🧦 👣
        סנדל סנדלים כפכפים : 👡 🩴
        נעלי_ספורט סניקרס : 👟 🏃
        עקבים נעלי_עקב : 👠 💃
        מגפי_עבודה נעלי_עבודה : 🥾 👷
        תיק תיקים ילקוט : 👜 🎒
        ארנק : 👛 💳
        תכשיט תכשיטים שרשרת_זהב עגיל עגילים : 💍 📿
        שעון_יד : ⌚ 🕰️
        משקפי_שמש : 🕶️ ☀️
        תחתונים גופייה : 🩲 👕
        פיג'מה : 🛌 🩳
        מכנסיים_קצרים שורט : 🩳 👖
        ג'ינס : 👖 🧵
        בגד בגדים לבוש : 👕 👚
        תלבושת מדים מדי : 👔 🪖
        לבישה ללבוש לובש : 👚 🧥
        כביסה כביסות לכבס : 🧺 🫧
        מכונת_כביסה : 🫧 🧼
        גיהוץ מגהץ : 👔 ♨️
        תפירה תופר תפר מחט : 🧵 🪡
        מידה מידות : 📏 👕
    """,
    ("animal", 1): """
        חמור : 🫏 🐴
        גמל גמלים : 🐪 🐫
        עז עזים : 🐐 🐑
        תרנגול תרנגולת עופות : 🐓 🐔
        ברווז אווז : 🦆 🪿
        הודו : 🦃 🍗
        יונה יונים : 🕊️ 🐦
        נשר עיט : 🦅 🦉
        ינשוף : 🦉 🌙
        עטלף : 🦇 🌙
        עורב : 🐦‍⬛ 🪶
        ארנב ארנבת : 🐇 🐰
        עכבר עכברים חולדה : 🐁 🐀
        אריה : 🦁 👑
        נמר פנתר : 🐅 🐆
        דוב : 🐻 🍯
        זאב : 🐺 🌕
        שועל : 🦊 🐺
        פיל : 🐘 🦣
        קוף קופים : 🐒 🙈
        צבי יעל : 🦌 🐐
        ג'ירפה : 🦒 🌿
        זברה : 🦓 🦒
        קנגורו : 🦘 🐨
        דולפין : 🐬 🌊
        לווייתן : 🐋 🌊
        כריש : 🦈 🌊
        תנין : 🐊 🦎
        לטאה : 🦎 🐍
        צפרדע : 🐸 💧
        דבורה דבורים : 🐝 🍯
        פרפר : 🦋 🌸
        נמלה נמלים : 🐜 🪲
        עכביש : 🕷️ 🕸️
        חילזון שבלול : 🐌 🐚
        נוצה : 🪶 🐦
        כלבלב : 🐶 🐕
        חתלתול : 🐱 🐈
        וטרינר : 🩺 🐕
        תמנון : 🐙 🦑
        סרטן : 🦀 🦞
    """,
    ("sport", 2): """
        טניס : 🎾 🏸
        כדורעף : 🏐 🏖️
        כדור_יד : 🤾 ⚽
        רוגבי פוטבול : 🏉 🏈
        בייסבול : ⚾ 🧢
        גולף : ⛳ 🏌️
        אגרוף : 🥊 💪
        ג'ודו קראטה אומנויות_לחימה : 🥋 🥊
        התעמלות יוגה : 🧘 🤸
        משקולות חדר_כושר : 🏋️ 💪
        רכיבה : 🚴 🚵
        גלישה : 🏄 🌊
        סקי : ⛷️ 🎿
        דיג דייג : 🎣 🐟
        שחמט : ♟️ 🧠
        קוביות : 🎲 🎰
        קלפים : 🃏 ♠️
        ביליארד : 🎱 🎯
        באולינג : 🎳 🎯
        קשת_וחץ קליעה : 🏹 🎯
        גביע גביעים : 🏆 🥇
        מדליה מדליות : 🥇 🏅
        אליפות תחרות מירוץ : 🏆 🏁
        זוכה מנצח : 🥇 🏆
        תבוסה : 😞 📉
        אצטדיון : 🏟️ ⚽
        פלייסטיישן קונסולה גיימינג : 🎮 🕹️
        פאזל : 🧩 🧠
        בובה בובות : 🧸 🪆
        בלון בלונים : 🎈 🎉
        קונצרט הופעה פסטיבל : 🎤 🎪
        קרקס : 🎪 🤹
        קסם קוסם : 🪄 🎩
        תיאטרון הצגה : 🎭 🎟️
        כרטיס כרטיסים : 🎟️ 🎫
        לונה_פארק רכבת_הרים : 🎢 🎡
        קמפינג מחנאות אוהל : ⛺ 🏕️
        ציור צייר : 🎨 🖌️
        מצלם : 📷 🎞️
        קריאה : 📖 📚
        כתיבה : ✍️ ✏️
    """,
    ("music", 2): """
        גיטרה : 🎸 🎶
        פסנתר קלידים : 🎹 🎶
        תופים תוף : 🥁 🎶
        כינור : 🎻 🎶
        חצוצרה סקסופון : 🎺 🎷
        אקורדיון : 🪗 🎶
        מיקרופון : 🎤 🎙️
        אוזניות : 🎧 🎵
        רמקול רמקולים : 🔊 🔈
        מקהלה זמר זמרת שירה : 🎤 🎼
        תווים מנגינה לחן : 🎼 🎵
        רדיו : 📻 🎶
        דיסק תקליט : 💿 📀
        פודקאסט : 🎙️ 🎧
        ריקוד רוקד מרקדים : 💃 🕺
        דיסקו : 🪩 🎧
    """,
    ("body", 2): """
        מוח : 🧠 💭
        עין עיניים : 👁️ 👀
        אוזן אוזניים : 👂 🦻
        שפתיים : 👄 🗣️
        שן : 🦷 🪥
        לשון : 👅 👄
        ידיים : ✋ 🤲
        אצבע אצבעות : ☝️ 👆
        אגודל : 👍 👆
        שריר שרירים זרוע : 💪 🦾
        רגל רגליים : 🦵 🦶
        ברך ברכיים : 🦵 🤕
        גב : 🧍 🤕
        כתף כתפיים : 🤷 💪
        דופק : 🫀 💓
        ריאה ריאות נשימה : 🫁 😮‍💨
        שיער תספורת מספרה : 💇 ✂️
        זקן : 🧔 ✂️
        דם דימום : 🩸 🚑
        כאב כואב כואבת : 🤕 😣
        שיעול : 🤧 😷
        נזלת הצטננות שפעת : 🤧 🤒
        נגיף קורונה : 🦠 😷
        חיידק חיידקים וירוס : 🦠 🧫
        תחבושת פלסטר : 🩹 🩺
        גבס : 🩼 🦴
        קביים : 🩼 🦽
        מעבדה : 🧪 🔬
        מיקרוסקופ : 🔬 🧫
        רנטגן אולטרסאונד : 🩻 🏥
        ניתוח מנתח : 🔪 🏥
        מיון : 🚑 🏥
        בית_מרקחת רוקח : 💊 🏪
        טמפרטורה : 🌡️ 🤒
        הריון בהריון : 🤰 👶
        לידה יולדת : 👶 🍼
        דיכאון חרדה פסיכולוג : 🧠 🛋️
        רפואה רפואי : ⚕️ 🩺
    """,
    ("flags", 2): """
        ישראלי ישראלית : 🇮🇱 ✡️
        ארה"ב ארהב אמריקה אמריקאי : 🇺🇸 🗽
        צרפת פריז : 🇫🇷 🥐
        גרמניה ברלין : 🇩🇪 🍺
        איטליה רומא : 🇮🇹 🍕
        ספרד : 🇪🇸 💃
        רוסיה : 🇷🇺 ❄️
        אוקראינה : 🇺🇦 💛
        סין : 🇨🇳 🐼
        יפן : 🇯🇵 🍣
        הודו_מדינה : 🇮🇳 🍛
        טורקיה : 🇹🇷 🕌
        מצרים : 🇪🇬 🐪
        ירדן : 🇯🇴 🏜️
        לבנון : 🇱🇧 🌲
        סוריה : 🇸🇾 ⚠️
        עזה : 🇵🇸 🚨
        איראן : 🇮🇷 ⚠️
        קפריסין : 🇨🇾 🏝️
        תאילנד : 🇹🇭 🐘
        ברזיל : 🇧🇷 ⚽
        קנדה : 🇨🇦 🍁
        אוסטרליה : 🇦🇺 🦘
        אירופה אירופי : 🇪🇺 🌍
        אסיה : 🌏 🗺️
        אפריקה : 🌍 🦁
        עולמי : 🌐 🌍
        מדינה מדינות : 🏳️ 🗺️
        ארץ : 🌍 🏞️
    """,
    ("letters", 2): """
        אותיות : 🔠 🔡
        ספרות ספרה : 🔢 #️⃣
        סולמית : #️⃣ 🔢
        כוכבית : *️⃣ ⭐
        חדשות : 📰 🆕
        מבצעים הנחות : 🏷️ 💥
        מכירות : 🛍️ 💰
        בקרוב : 🔜 ⏳
        קישור קישורים לינק : 🔗 🌐
        דואל : 📧 ✉️
        טלפונים : ☎️ 📞
        זום : 📹 💻
    """,
    ("workaction", 3): """
        פיצוץ מפוצץ חבלה חבלן חבלנים : 💥 🧨
        חומר_נפץ חומרי_נפץ מטענים : 🧨 💣
        פצצה פצצות רימון : 💣 💥
        מוקש מוקשים : 💣 ⚠️
        כיבוי מכבה : 🧑‍🚒 🧯
        חילוץ מחלץ : 🚑 🧗
        סיור סיורים : 🚙 🔦
        תצפית : 🔭 👀
        משקפת משקפות : 🔭 👀
        מצפן ניווט נווט : 🧭 🗺️
        תמרור תמרורים : 🚸 🚧
        ביוב : 🚽 🔧
        אינסטלציה : 🚰 🔧
        ברז : 🚰 💧
        סבון : 🧼 🫧
        מגבת : 🧻 🧺
        מטאטא : 🧹 ✨
        דלי : 🪣 💧
        גפרור מצית : 🔥 🕯️
        נר נרות : 🕯️ 🔥
        טעינה : 🔋 🔌
        שקע תקע : 🔌 ⚡
        נורה : 💡 🔦
        טלוויזיה טלויזיה : 📺 🎬
        מאוורר : 🌀 💨
        תנור : 🔥 🍳
        מזרן מזרנים כרית שמיכה : 🛏️ 😴
        כסאות : 🪑 💺
    """,
    ("moon", 2): """
        ירח_חדש : 🌑 🌙
        חצי_ירח : 🌓 🌗
        ירח_גדל : 🌔 🌒
        ירח_הולך_וקטן ירח_קטן : 🌖 🌘
        סהר : 🌙 🌛
    """,
}

_FINAL = {"כ": "ך", "מ": "ם", "נ": "ן", "פ": "ף", "צ": "ץ"}
_UNFINAL = {v: k for k, v in _FINAL.items()}
PREFIXES = "והבלמשכ"


def _final(s):
    return s[:-1] + _FINAL.get(s[-1], s[-1]) if s else s


def _build():
    words, phrases = {}, {}
    for (cat, prio), block in _TABLE.items():
        for line in block.strip().splitlines():
            if ":" not in line:
                continue
            left, right = line.rsplit(" : ", 1) if " : " in line else line.rsplit(":", 1)
            emojis = right.split()
            for w in left.split():
                entry = (tuple(emojis), cat, prio)
                if "_" in w:
                    phrases.setdefault(tuple(w.split("_")), entry)
                else:
                    words.setdefault(w, entry)
    return words, phrases


WORDS, PHRASES = _build()


def _plain_emoji_ok(e):
    """True for a real emoji (the RGI list of emoji_unicode.json); text-style glyphs (arrows, shapes, music) and hair components are not."""
    try:
        return e.replace("️", "") in _plain_emoji_ok.known
    except AttributeError:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "emoji_unicode.json"), encoding="utf-8") as f:
                _plain_emoji_ok.known = {k.replace("️", "") for k in json.load(f)}
        except (OSError, ValueError):
            _plain_emoji_ok.known = set()
        return e.replace("️", "") in _plain_emoji_ok.known or not _plain_emoji_ok.known


def _load_cldr():
    """Owner 19.11 11:23: a context table for ALL the icons, not only the ~500 of the hand table. emoji_he.json (built by
    tools/build_emoji_he.py from the Unicode CLDR Hebrew keywords) reaches ~1,950 emoji; it is the second layer: it answers
    only words / phrases the hand table does not know, at the lowest priority."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "emoji_he.json"), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}, {}
    try:  # owner 25.11 21:47: the keywords of a CLDR icon are loose ("להוסיף" ← 🤺, "אור" ← 🕯): a word reaches an icon only when it is the icon's own name or a keyword of at most two icons
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "emoji_unicode.json"), encoding="utf-8") as f:
            names = {e: (v.get("he") or [""])[0] for e, v in json.load(f).items()}
    except (OSError, ValueError):
        names = {}
    words = {}
    for w, e in (d.get("words") or {}).items():
        keep = [x for x in e if names.get(x) == w] if names else list(e)
        if not keep and len(e) <= 2:
            keep = list(e)
        keep = [x for x in keep if _plain_emoji_ok(x)]
        if keep:
            words[w] = (tuple(keep), "cldr", 1)
    phrases = {tuple(p.split()): (tuple(e), "cldr", 1) for p, e in (d.get("phrases") or {}).items() if e and '"' not in p}
    return words, phrases


CLDR_WORDS, _CLDR_PHRASES = _load_cldr()
# CLDR keywords that are mostly another word in a message (בקר = "visited / control" far more than "cattle")
CLDR_SKIP = set("בקר מקום רגיל סוף שם ראש גוף צד".split())


def _load_noise():
    """Owner 25.11 21:47: agent/noise_words.txt — words the CLDR / legend layers must not turn into an icon."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "noise_words.txt"), encoding="utf-8") as f:
            return {w for ln in f if not ln.lstrip().startswith("#") for w in ln.split()}
    except OSError:
        return set()


NOISE = _load_noise()
CLDR_SKIP |= NOISE
for _k, _v in _CLDR_PHRASES.items():
    PHRASES.setdefault(_k, _v)
MAX_PHRASE = max((len(p) for p in PHRASES), default=1)

_EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿⌀-⏿←-⇿™ℹ〰〽"
                       "㊗㊙©®‼⁉Ⓜ▪-◾⤴⤵️‍⃣#*0-9"
                       "\U0001F1E6-\U0001F1FF\U0001F3FB-\U0001F3FF]")
_HAS_PICTO = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿⌀-⏿←-⇿‼⁉™ℹ"
                        "▪-◾⤴⤵〰〽㊗㊙©®Ⓜ⃣]")
_LETTERS = re.compile(r"[A-Za-zא-ת]")
_CORE = re.compile(r"^([\"'(\[*_~„“«]*)(.*?)([\"')\].,!?:;*_~…״”»]*)$", re.S)
_TIME = re.compile(r"^(?:ו?[בל]-?|ב?שעה-?)?\d{1,2}(?::\d{2})?$")
_CLOCK = re.compile(r"^(?:[בל]-?)?\d{1,2}:\d{2}$")
_DATE = re.compile(r"^(?:[בלמ]-?)?\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?$")
_MONEY = re.compile(r"^\d[\d,.]*₪$|^₪\d|^\$\d|^\d[\d,.]*\$$")
_PERCENT = re.compile(r"^\d[\d.]*%$")
STOP = set("""את של על עם אל אם כי גם או אבל רק עוד כבר לא כן זה זו זאת הוא היא הם הן אני אתה את אנחנו אתם אתן מה מי איך למה מתי איפה
              יש אין כל כמה הרבה מאוד קצת אז פה שם כאן לי לך לו לה לנו לכם להם שלי שלך שלו שלה שלנו שלהם אותו אותה אותם אצל בין
              לפני אחרי תוך בלי עד מול ליד כמו אחד אחת שתי שני שלוש ארבע חמש
              קרה קרו קורה קורים קרתה האם""".split())  # owner 19.11: "קרה" = happened, not cold (it got a 🧊)


def is_emoji(s):
    """True for a short string made only of emoji code points (with ZWJ / variation selectors / skin tones / keycaps)."""
    s = (s or "").strip()
    return 0 < len(s) <= 12 and bool(_HAS_PICTO.search(s)) and all(_EMOJI_RE.match(c) for c in s)


def candidates(word):
    """Base forms to look up for one Hebrew word, most literal first: the word itself, then without prefix letters
    (ו ה ב ל מ ש כ, up to three: "ובמשאית", "שבבית"), each with suffix variants (plural ים / ות, construct ת / י,
    possessive ו / נו / ך)."""
    w = word.replace("״", '"').replace("׳", "'")
    out = [w]
    stems = [(w, 0)]
    for i in range(1, 4):
        if len(w) - i < 2 or w[i - 1] not in PREFIXES:
            break
        stems.append((w[i:], i))
    for s, np in stems:
        forms = [s]
        if len(s) >= 4 and s.endswith("ים"):
            forms += [_final(s[:-2]), s[:-2] + "ה", s[:-2]]
        if len(s) >= 4 and s.endswith("ות"):
            forms += [s[:-2] + "ת", s[:-2] + "ה", _final(s[:-2]), s[:-1]]
        if len(s) >= 4 and s.endswith("ת"):
            forms += [s[:-1] + "ה"]
        if len(s) >= 4 and s.endswith("י"):
            forms += [_final(s[:-1]), s[:-1] + "ה"]
        if len(s) >= 4 and s.endswith("נו"):
            forms += [_final(s[:-2])]
        if len(s) >= 4 and s[-1] in "וך":
            forms += [_final(s[:-1])]
        for f in forms:
            # a two-letter base form only from the word itself or with a single ה / ב / ל prefix ("הים", not "שקר" → "קר")
            if len(f) < 2 or (len(f) == 2 and np > 1) or (len(f) == 2 and np == 1 and w[0] != "ה") \
                    or (len(f) == 2 and f != s):
                continue
            if f not in out:
                out.append(f)
    return out


def _strict(word):
    """Owner 25.11 21:47: the loose layers (CLDR / legend) take the word itself or with ONE prefix letter, in its plural / singular form: no possessive or construct
    stripping, no stacked prefixes ("שכיוון" ← "כיוון" 🇬🇷, "בסביבות" ← "סביבה" ♻, "הרגלים" ← "רגל" 🦵)."""
    w = word.replace("״", '"').replace("׳", "'")
    stems = [w] + ([w[1:]] if len(w) >= 4 and w[0] in PREFIXES else [])
    out = []
    for st in stems:
        forms = [st]
        if len(st) >= 5 and st.endswith("ים"):
            forms += [st[:-2], _final(st[:-2]), st[:-2] + "ה"]
        if len(st) >= 5 and st.endswith("ות"):
            forms += [st[:-2] + "ה", st[:-2] + "ת"]
        out += [f for f in forms if len(f) >= 3 and f not in out]
    return out


def _noisy(word):
    w = word.replace("״", '"').replace("׳", "'")
    return any(w[i:] in NOISE for i in range(0, 4) if all(ch in PREFIXES for ch in w[:i]))


def lookup(word):
    """(emojis, category, priority) for a word, or None."""
    cands = candidates(word)
    for c in cands:
        if c in STOP and c == word:
            return None
        if c in WORDS:
            return WORDS[c]
    if _noisy(word):  # owner 25.11 21:47: a generic / function word, or a stem of one ("אותי" ← "אות" 🎖️): no icon from the loose layers
        return None
    strict = _strict(word)
    for c in strict:  # second layer: the CLDR keywords of every emoji (only what the hand table does not know)
        if c in CLDR_WORDS and c not in STOP and c not in CLDR_SKIP:
            return CLDR_WORDS[c]
    for c in strict:  # third layer (owner 23.11 15:19): the contexts of ALL the legend icons (LEGEND_WORDS, built below)
        if c in LEGEND_WORDS and c not in STOP and c not in CLDR_SKIP:
            return LEGEND_WORDS[c]
    return None


# owner 21.11 13:39: "עובד" as a verb ("does it work?", "not working") is not a worker 👷. Words that are both a noun and a verb get no
# icon when the sentence reads as a question / complaint about something working (a negation or question word before them,
# or the word ends the message with "?").
VERB_AMBIG = {"עובד", "עובדת", "עובדים", "עובדות", "פועל", "פועלת", "פועלים", "פועלות"}
VERB_CONTEXT = set("לא למה האם איך מדוע עדיין כבר שוב סוף סוף מתי זה הוא היא הכל הכול כרגע".split())


def _is_verb_use(toks, k, text):
    core = toks[k][2]
    if not any(c in VERB_AMBIG for c in candidates(core)):
        return False
    for j in range(max(0, k - 3), k):
        if toks[j][2] in VERB_CONTEXT:
            return True
    return text[toks[k][1] - 1:toks[k][1]] == "?" or text[toks[k][3]:toks[k][1]].strip("*_~").startswith("?")


_CLOCK_FACES = "🕐🕑🕒🕓🕔🕕🕖🕗🕘🕙🕚🕛"
_HALF_FACES = "🕜🕝🕞🕟🕠🕡🕢🕣🕤🕥🕦🕧"
_NUMWORDS = {"אפס": 0, "אחד": 1, "אחת": 1, "שניים": 2, "שתיים": 2, "שלושה": 3, "שלוש": 3, "ארבעה": 4, "ארבע": 4, "חמישה": 5, "חמש": 5,
             "שישה": 6, "שש": 6, "שבע": 7, "שמונה": 8, "תשעה": 9, "תשע": 9, "עשרה": 10, "עשר": 10}
_KEYCAPS = ["0️⃣", "1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
_HOUR_WORDS = {"שעה", "בשעה", "לשעה", "השעה", "משעה", "עד", "ב", "בסביבות"}


def clock_face(hour, minute=0):
    """Owner 25.11 21:47: the clock icon whose hands show the time ("ב-8" → 🕗, 14:30 → 🕝); minutes snap to the nearest half hour.
    None for a time that does not exist."""
    if not (0 <= hour <= 24 and 0 <= minute <= 59) or (hour == 24 and minute):
        return None
    if minute >= 45:
        hour, minute = hour + 1, 0
    half = 15 <= minute < 45
    h = hour % 12 or 12
    return (_HALF_FACES if half else _CLOCK_FACES)[h - 1]


def _special(core, prev=""):
    m = re.match(r"^(?:ו?[בל]-?)?(\d{1,2}):(\d{2})$", core)
    if m:
        face = clock_face(int(m.group(1)), int(m.group(2)))
        return ((face, "⏰", "⌚") if face else ("⏰", "⌚"), "time", 3)
    if _TIME.match(core) and not core[:1].isdigit():
        face = clock_face(int(re.search(r"\d+", core).group(0)))
        if face is None:
            return None
        return ((face, "⏰", "⌚"), "time", 3)
    if core.isdigit() and prev.replace("-", "") in _HOUR_WORDS - {"ב", "עד"} and 1 <= int(core) <= 24:  # "שעה 5", "בשעה 14"
        return ((clock_face(int(core)), "⏰", "⌚"), "time", 3)
    if core in _NUMWORDS:
        return ((_KEYCAPS[_NUMWORDS[core]],), "num", 1)
    if _DATE.match(core):
        return (("📅", "🗓️"), "time", 3)
    if _MONEY.match(core):
        return (("💰", "💵"), "money", 2)
    if _PERCENT.match(core):
        return (("💯", "📊"), "misc", 1) if core.startswith("100%") else (("📊", "💯"), "misc", 1)
    return None


def _tokens(text):
    """[(start, end, core, core_end)] for each whitespace-separated token: core = the word without surrounding quotes /
    formatting marks / punctuation; core_end = where the emoji goes (after closing * _ ~ marks, before . , ! ? :)."""
    out = []
    for m in re.finditer(r"\S+", text):
        tok = m.group(0)
        c = _CORE.match(tok)
        lead, core, trail = c.group(1), c.group(2), c.group(3)
        marks = re.match(r"^[*_~]*", trail).group(0)
        out.append((m.start(), m.end(), core, m.start() + len(lead) + len(core) + len(marks)))
    return out


BOLD_CATS = {"time", "money", "health"}  # besides any priority-3 word (time, meeting, vehicle, work)


def _bold_pick(text, toks, hits, nwords):
    """Owner 19.11 11:23: "the sign should also shape the font, bold the important words". Important = when, how much and
    the main subject: times / dates / money / percent and the priority-3 words (meeting, vehicle, work), at most one word in
    five (1-4 per message). Never inside a quote / code block, never a word that already carries * _ ~ formatting."""
    if "```" in text or nwords < 3:
        return set()
    out = []
    for k, (emojis, cat, prio) in hits.items():
        start, end, core, _ = toks[k]
        tok = text[start:end]
        if any(m in tok for m in "*_~`") or not core or is_emoji(core):
            continue
        line_start = text.rfind("\n", 0, start) + 1
        if text[line_start:start].lstrip().startswith(">"):
            continue
        if prio >= 3 or cat in BOLD_CATS:
            out.append((-prio, k))
    cap = max(1, min(4, nwords // 5))
    picked = set()
    for _, k in sorted(out):
        if len(picked) < cap and k - 1 not in picked and k + 1 not in picked:  # "*שלושה* *ימים*" reads as noise
            picked.add(k)
    return picked


def groups_of(emo):
    """The context groups of one icon: {group: [words]} (empty when the icon has none)."""
    return GROUPS.get(emo, {})


def _ctx_rank(emojis, toks, k):
    """Owner 23.11 16:47: re-order the candidate icons of the word at token k by how many OTHER words of the sentence appear in the
    context groups of each icon (a word of the same sentence in the icon's situation / action / feeling group = a better fit)."""
    if len(emojis) < 2 or not GROUPS:
        return emojis
    ctx = set()
    for j, t in enumerate(toks):
        if j != k and _LETTERS.search(t[2]):
            ctx.update(candidates(t[2]))
    if not ctx:
        return emojis
    def score(e):  # owner 25.11 20:56: a context word shared by many icons ("חתונה", "טיסה") counts less than a specific one
        gs = GROUPS.get(e)
        if not gs:
            return 0
        return sum(1.0 / (1 + _CTX_DF.get(w, 0) / 20.0) for ws in gs.values() for w in ws
                   if w in ctx or (" " in w and any(p in ctx for p in w.split())))
    sc = {e: score(e) for e in emojis}
    return tuple(sorted(emojis, key=lambda e: -sc[e]))  # stable: equal scores keep the original order


def plan(text):
    """The table pass. Returns (tokens, picks, used, budget, bold): bold = token indexes to wrap in *...*; picks = {token index: emoji}; used = emoji already in the text or picked."""
    toks = _tokens(text)
    used = {t[2] for t in toks if is_emoji(t[2])}
    words = [i for i, t in enumerate(toks) if _LETTERS.search(t[2]) or re.search(r"\d", t[2])]
    budget = max(1, (len(words) + 1) // 2)
    hits = {}  # token index -> (emojis, cat, prio)
    i = 0
    while i < len(toks):
        core = toks[i][2]
        if not core or is_emoji(core) or core.startswith(("http", "www.", "@")) or "/" in core:
            i += 1
            continue
        done = False
        for n in range(min(MAX_PHRASE, len(toks) - i), 1, -1):  # phrases first: "ארוחת בוקר", "בית ספר"
            seq = [toks[i + k][2] for k in range(n)]
            for first in candidates(seq[0])[:4]:
                key = tuple([first] + seq[1:])
                if key in PHRASES:
                    hits[i + n - 1] = PHRASES[key]
                    i, done = i + n, True
                    break
            if done:
                break
        if done:
            continue
        hit = _special(core, toks[i - 1][2] if i else "") or (lookup(core) if _LETTERS.search(core) else None)
        if hit:
            hits[i] = hit
        i += 1
    for k in list(hits):  # noun/verb words used as a verb (owner 21.11: "למה זה לא עובד" got 👷)
        if _is_verb_use(toks, k, text):
            del hits[k]
    # adjacent time words: one emoji, after the last of them ("מחר ב-8" → only after ב-8)
    for k in sorted(hits):
        if k + 1 in hits and hits[k][1] == hits[k + 1][1] == "time":
            del hits[k]
    # an emoji already standing right after a word: leave that word alone (🔥 twice adds nothing twice)
    for k in list(hits):
        if k + 1 < len(toks) and is_emoji(toks[k + 1][2]):
            del hits[k]
    bold = _bold_pick(text, toks, hits, len(words))
    if len(hits) > budget:
        keep = sorted(hits, key=lambda k: (-hits[k][2], k))[:budget]
        hits = {k: hits[k] for k in keep}
    picks = {}
    for k in sorted(hits):
        cand = _ctx_rank(hits[k][0], toks, k) if hits[k][1] == "legend" else hits[k][0]
        cand = [c for c in (canon(x) for x in cand) if c]  # real emoji only, fully qualified (owner 25.11 21:47)
        e = next((x for x in cand if x not in used and x.replace("️", "") not in {u.replace("️", "") for u in used}), None)
        if e:
            picks[k] = e
            used.add(e)
    return toks, picks, used, budget, bold


def ai_prompt(text, toks, idxs, used):
    words = "\n".join(f"{k}: {toks[k][2]}" for k in idxs)
    return ("You add emoji icons to a Hebrew WhatsApp message. Message:\n" + text + "\n\nWords (index: word):\n" + words +
            "\n\nFor the words where a clear, fitting emoji exists, choose one — varied and specific (use the whole emoji range, "
            "not generic ones), never one of these already used: " + (" ".join(sorted(used)) or "-") +
            ". Skip words that have no fitting icon (function words, names you do not know). Answer ONLY a JSON object "
            '{"<index>": "<emoji>"} with at most ' + str(max(1, len(idxs) // 2)) + " entries, nothing else.")


def parse_ai(out, allowed, used):
    """{index: emoji} from the model's answer — only indexes we asked about, only real emoji, none repeated."""
    m = re.search(r"\{.*\}", out or "", re.S)
    if not m:
        return {}
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return {}
    res, seen = {}, set(used)
    for k, v in (data.items() if isinstance(data, dict) else []):
        try:
            k = int(k)
        except (TypeError, ValueError):
            continue
        v = str(v).strip()
        if k in allowed and is_emoji(v) and v not in seen:
            res[k] = v
            seen.add(v)
    return res


def render(text, toks, picks, bold=()):
    """Inserts " <emoji>" after each picked word and wraps the bold words' core in *...* (owner 19.11). Nothing else of the
    text changes: same words, same order, same punctuation."""
    ins = []  # (position, order at that position, string)
    for k in picks:
        ins.append((toks[k][3], 1, " " + picks[k]))
    for k in bold:
        start, end, core, _ = toks[k]
        at = start + text[start:end].find(core)
        ins.append((at, 2, "*"))
        ins.append((at + len(core), 0, "*"))  # closes before the emoji that follows the same word
    out, last = [], 0
    for pos, _, s in sorted(ins):
        out.append(text[last:pos] + s)
        last = pos
    out.append(text[last:])
    return "".join(out)


def iconize(text, ai=None, bold=True):
    """The owner's text with emoji inserted after the words they fit. ai(prompt) -> str (optional): a small model for the
    words the table does not know; its answer can only add emoji, never change a word. Returns the text unchanged when
    nothing fits. bold: also wrap the important words in *...* (owner 19.11 11:23)."""
    if not (text or "").strip():
        return text
    toks, picks, used, budget, strong = plan(text)
    if ai and len(picks) < budget:
        near = set(picks) | {k + 1 for k in picks} | {k - 1 for k in picks}
        idxs = [k for k, t in enumerate(toks) if k not in near and len(t[2]) >= 3 and _LETTERS.search(t[2])
                and t[2] not in STOP and not is_emoji(t[2]) and not t[2].startswith(("http", "www.", "@"))
                and not (k + 1 < len(toks) and is_emoji(toks[k + 1][2]))]
        if idxs:
            try:
                extra = parse_ai(ai(ai_prompt(text, toks, idxs, used)), set(idxs), used)
            except Exception:  # noqa: BLE001 — the AI is optional: the table result stands
                extra = {}
            for k in sorted(extra):
                if len(picks) >= budget:
                    break
                picks[k] = extra[k]
    return render(text, toks, picks, strong if bold else ())


# Owner 23.11 13:07: the icon legend is Hebrew only. Latin words are translated (table) or dropped, in every load and build.
_LATIN = re.compile("[A-Za-z]")
HE_TRANSLATE = {
    "pdf": "קובץ פי די אף", "wifi": "רשת אלחוטית", "ai": "בינה מלאכותית", "sms": "הודעת טקסט", "web": "רשת האינטרנט",
    "sos": "קריאת מצוקה", "GPS": "איתור לוויני", "WC": "שירותים", "END": "סוף", "צוות 4m": "צוות פור אם",
    "רכב 4x4": "רכב ארבע על ארבע", "אות M": "אות אם", "אות B": "אות בי", "סוג דם AB": "סוג דם איי בי",
    "סימון AB": "סימון איי בי", "כפתור NG": "כפתור לא טוב", "חץ ON": "חץ דלוק", "סוג דם A": "סוג דם איי",
    "אות A": "אות איי", "כפתור A": "כפתור איי",
}


def _load_translations():
    """Owner 23.11 13:55: English words are translated (agent/emoji_translate_en.json), not dropped; only a word with no
    Hebrew translation at all is left out of the legend."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "emoji_translate_en.json"), encoding="utf-8") as f:
            return {k: v for k, v in json.load(f).items() if isinstance(v, str) and not _LATIN.search(v)}
    except (OSError, ValueError):
        return {}


for _k, _v in _load_translations().items():
    HE_TRANSLATE.setdefault(_k, _v)


def he_only(words):
    out = []
    for w in words:
        w = HE_TRANSLATE.get(w, HE_TRANSLATE.get(str(w).lower(), w))
        if isinstance(w, str) and not _LATIN.search(w) and w not in out:
            out.append(w)
    return out


def _load_legend():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "emoji_legend.json"), encoding="utf-8") as f:
            return {k: he_only(v) if isinstance(v, list) else v for k, v in json.load(f).items()}
    except (OSError, ValueError):
        return {}


def _load_extra_contexts():
    """Owner 22.11: extra situations/contexts per icon (agent/emoji_contexts_extra.json), merged after the legend words."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "emoji_contexts_extra.json"), encoding="utf-8") as f:
            return {k: he_only(v) for k, v in json.load(f).items() if isinstance(v, list)}
    except (OSError, ValueError):
        return {}


def merge_extra(legend, extra):
    for emo, ws in extra.items():
        cur = legend.setdefault(emo, [])
        cur.extend(w for w in he_only(ws) if w not in cur)
    return legend


GROUP_NAMES = ("מילולי", "פעולה", "רגש", "מצב", "ביטוי")


def _load_groups():
    """Owner 23.11 16:47: every icon has several context GROUPS (literal / action / feeling / situation / idiom) in agent/emoji_groups.json,
    so the table pass can choose the icon by the context of the whole sentence. {icon: {group: [Hebrew words]}}"""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "emoji_groups.json"), encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return {}
    return {e: {g: he_only(ws) for g, ws in gs.items() if g in GROUP_NAMES and isinstance(ws, list)}
            for e, gs in raw.items() if isinstance(gs, dict)}


GROUPS = _load_groups()


def merge_groups(legend, groups):
    for emo, gs in groups.items():
        cur = legend.setdefault(emo, [])
        for ws in gs.values():
            cur.extend(w for w in ws if w not in cur)
    return legend


_BASE_LEGEND = merge_extra(_load_legend(), _load_extra_contexts())
LEGEND = merge_groups({k: list(v) for k, v in _BASE_LEGEND.items()}, GROUPS)  # owner 19.11: icon -> Hebrew words that describe it (tools/build_emoji_legend.py)

LEGEND_MAX_ICONS = 40  # a word that "describes" more (base) icons than this is too generic to pick one by

_TONES = set("🏻🏼🏽🏾🏿")
# owner 25.11 20:56: column weights of the legend layer. "literal" (מילולי) and the base legend say what the icon IS;
# "action" is a verb of it; feeling / situation / idiom are only context and enter the index as multi-word phrases,
# never as single words (a single word like "אישור" or "חבילה" inside a situation list stole words from the icon that names them).
_COL_WEIGHT = {"מילולי": 1.0, "פעולה": 0}  # owner 25.11 21:47: an action verb alone ("לתת", "להשתמש", "לבצע") names no icon; only the literal column is a single word
_BASE_WEIGHT = 1.0


def _variant_factor(emo):
    """Skin-tone / gender / family variants should not outrank the base icon for the same word."""
    if any(c in _TONES for c in emo):
        return 0.4
    if "‍" in emo:
        return 0.7
    return 1.0


def _build_legend_index(legend, groups=None, base=None):
    """Owner 23.11 15:19 / 25.11 20:56: every icon and every context of it is available to the table pass (the third layer, lowest priority).
    Single words come only from the base legend, the literal column and the action column, weighed by their place in
    their own list (NOT by the length of the merged list: a rich icon must not lose to a sparse one), variants (skin tone, ZWJ) weigh less.
    Multi-word contexts of every column become phrases. A word shared by more than LEGEND_MAX_ICONS non-variant icons is too generic."""
    groups = GROUPS if groups is None else groups
    base = _BASE_LEGEND if base is None else base
    scores, phrases = {}, {}

    def add(emo, w, i, col_w):
        toks = w.replace("_", " ").split()
        if not toks or len(toks) > 3:
            return
        if any(c in _TONES for c in emo):
            return  # owner 25.11 21:47: a skin-tone icon never stands in for a plain word ("ממתין 🧍🏻"); the plain icon does
        wt = col_w * _variant_factor(emo) / (1 + i * 0.05)
        if len(toks) == 1:
            if col_w:
                d = scores.setdefault(toks[0], {})
                d[emo] = max(wt, d.get(emo, 0))
        else:
            d = phrases.setdefault(tuple(toks), {})
            d[emo] = max(wt or 0.05, d.get(emo, 0))

    for emo, ws in base.items():
        if groups.get(emo) and groups[emo].get("מילולי"):  # owner 25.11 21:47: the merged base list also holds the feeling / situation / idiom words ("רוצה" → 🤤): when the icon has its columns only its literal and action words are single words
            ws = [w for w in ws if " " in w.replace("_", " ")]  # the merged base list and the extras (AI-made, 22.11) give phrases only
        for i, w in enumerate(ws):
            add(emo, w, i, _BASE_WEIGHT)
    for emo, gs in groups.items():
        for g, ws in gs.items():
            for i, w in enumerate(ws):
                add(emo, w, i, _COL_WEIGHT.get(g, 0))
    if not groups:  # no group file: fall back to the merged legend
        for emo, ws in legend.items():
            for i, w in enumerate(ws):
                add(emo, w, i, _BASE_WEIGHT)

    def pack(d):
        ranked = [canon(e) for e in sorted(d, key=lambda e: -d[e])]
        ranked = [e for e in dict.fromkeys(ranked) if e]
        return (tuple(ranked[:12]), "legend", 0)
    words = {}
    for w, d in scores.items():
        if len(w) < 2:
            continue
        if sum(1 for e in d if _variant_factor(e) == 1.0) > LEGEND_MAX_ICONS:
            continue
        v = pack(d)
        if v[0]:
            words[w] = v
    return words, {p: v for p, v in ((p, pack(d)) for p, d in phrases.items()) if v[0]}


def _load_canon():
    """Owner 25.11 21:47: only REAL emoji are picked (the legend also held arrows / geometric shapes / music glyphs that WhatsApp draws as
    plain text: "ימינה ↹", "צפון מזרח ⇗"). {icon without variation selectors and tones: its fully-qualified spelling}."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "emoji_unicode.json"), encoding="utf-8") as f:
            return {e.replace("️", ""): e for e in json.load(f)}
    except (OSError, ValueError):
        return {}


_CANON = _load_canon()


def canon(e):
    """The fully-qualified spelling of an icon (tone kept), or None when it is not a real emoji."""
    if not _CANON:
        return e
    tone = "".join(c for c in e if c in _TONES)
    base = "".join(c for c in e if c not in _TONES).replace("️", "")
    q = _CANON.get(base)
    if not q:
        return None
    if tone:  # the tone goes after the first code point of the qualified base
        return q[0] + tone + q[1:]
    return q


def _fill_missing_icons():
    """Owner 25.11 20:56: every icon of the WhatsApp picker has contexts. An icon of emoji_unicode.json that the legend lacks
    (mostly gender / direction variants and variation-selector spellings) inherits the contexts and groups of its closest known form."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "emoji_unicode.json"), encoding="utf-8") as f:
            known = list(json.load(f))
    except (OSError, ValueError):
        return
    def strip(e):
        return e.replace("️", "")
    by_norm = {strip(e): e for e in LEGEND}
    for e in known:
        if e in LEGEND:
            continue
        parts = strip(e).split("‍")
        src = None
        for n in range(len(parts), 0, -1):  # longest known prefix: drop the trailing direction / gender part first
            src = by_norm.get("‍".join(parts[:n]))
            if src:
                break
        if src:
            LEGEND[e] = list(LEGEND[src])
            if src in GROUPS:
                GROUPS[e] = {g: list(ws) for g, ws in GROUPS[src].items()}


_fill_missing_icons()
_CTX_DF = {}
for _e, _gs in GROUPS.items():
    for _w in {w for ws in _gs.values() for w in ws}:
        _CTX_DF[_w] = _CTX_DF.get(_w, 0) + 1


LEGEND_WORDS, _LEGEND_PHRASES = _build_legend_index(LEGEND)
for _k, _v in _LEGEND_PHRASES.items():
    PHRASES.setdefault(_k, _v)
MAX_PHRASE = max((len(p) for p in PHRASES), default=1)


_EN_GENERIC = {"sign", "symbol", "button", "mark", "face", "with", "of", "the", "and", "in", "on", "a"}  # owner 22.11: generic words of the Unicode layer


def by_description(desc, used=(), n=1):
    """Owner 19.11: pick icon(s) BY DESCRIPTION from the legend: the icon whose description words match most of the words of
    `desc` (a word = exact or a prefix-stripped form), earlier words in the icon's list weigh more. Icons in `used` are skipped."""
    words = {c for w in re.split(r"[\s,/·]+", desc or "") if w for c in candidates(w)}
    scored = []
    for emo, ws in LEGEND.items():
        if emo in used:
            continue
        s = sum(1.0 / (1 + i * 0.05) for i, w in enumerate(ws) if w in words or any(p in words for p in w.split() if p not in _EN_GENERIC))
        if s:
            scored.append((s, emo))
    scored.sort(key=lambda t: -t[0])
    return [e for _, e in scored[:n]]
