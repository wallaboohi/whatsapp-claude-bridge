# -*- coding: utf-8 -*-
"""בונה את 'מחקר עבור פיני דגן' כמצגת PDF (HTML -> Chrome headless; עברית RTL תקינה).
הרצה: python -X utf8 tools/build_pini_research.py   (פלט: outbox/מחקר עבור פיני דגן.pdf)"""
import html, os, subprocess

ROOT = "C:/Users/walla/whatsapp-mcp"
OUT_HTML = ROOT + "/research/pini/pini_research.html"
OUT_PDF = ROOT + "/outbox/מחקר עבור פיני דגן.pdf"
CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe"
COPY = "© 2026 יקיר בוחבוט · נערך עבור פיני דגן · אין להעתיק, לצלם או להפיץ ללא אישור בכתב"
e = html.escape

CSS = """
@page{size:297mm 167mm;margin:0}
*{box-sizing:border-box}
body{margin:0;font-family:'Noto Sans Hebrew','Segoe UI',Arial,sans-serif;direction:rtl;color:#14213d}
.s{width:297mm;height:167mm;position:relative;overflow:hidden;page-break-after:always;background:#f6f8fc;padding:15mm 18mm 16mm}
.s:last-child{page-break-after:auto}
.bar{position:absolute;top:0;right:0;left:0;height:6mm;background:linear-gradient(90deg,#c79e2e,#1f3a5f)}
.tag{display:inline-block;background:#1f3a5f;color:#fff;font-size:15pt;padding:1mm 5mm;border-radius:3mm;margin-bottom:4mm}
h1{font-size:34pt;margin:0 0 5mm;color:#1f3a5f;line-height:1.15}
h2{font-size:25pt;margin:0 0 5mm;color:#1f3a5f;line-height:1.2}
p,li{font-size:17pt;line-height:1.45;margin:0 0 3mm}
ul{margin:0;padding:0 7mm 0 0}
li{margin-bottom:3mm}
.box{border-right:2.2mm solid #c79e2e;background:#fff;padding:4mm 6mm;margin:3mm 0;border-radius:2mm;box-shadow:0 .5mm 2mm rgba(0,0,0,.08);font-size:16pt;line-height:1.45}
.box b.l{display:block;color:#c79e2e;font-size:13pt;margin-bottom:1mm}
.bot{border-right-color:#268a47}.bot b.l{color:#268a47}
.op{border-right-color:#1f3a5f}.op b.l{color:#1f3a5f}
.gap{border-right-color:#b83232}.gap b.l{color:#b83232}
table{width:100%;border-collapse:collapse;font-size:13.5pt}
th{background:#1f3a5f;color:#fff;padding:2.2mm 3mm;text-align:right}
td{padding:1.4mm 3mm;border-bottom:.3mm solid #cfd8e6;background:#fff;vertical-align:top;line-height:1.35}
.foot{position:absolute;bottom:0;right:0;left:0;height:9mm;background:#1f3a5f;color:#d8e0ee;font-size:10pt;display:flex;justify-content:space-between;align-items:center;padding:0 18mm}
.cover{background:linear-gradient(135deg,#1f3a5f 0%,#13243d 100%);color:#fff;padding-top:30mm}
.cover h1{color:#fff;font-size:46pt}
.cover p{color:#d8e0ee;font-size:21pt}
.cover .gold{color:#e3c25a}
.src li{font-size:10.5pt;margin-bottom:1.2mm;line-height:1.3}
.src a{color:#1f3a5f}
.q{font-size:13.5pt;line-height:1.5;background:#fff;border-right:2mm solid #c79e2e;padding:2mm 5mm;margin:2mm 0;border-radius:2mm}
.small{font-size:12pt;color:#44546a}
.wm{position:absolute;top:55mm;left:0;right:0;text-align:center;font-size:60pt;color:rgba(31,58,95,.045);transform:rotate(-18deg);font-weight:700;pointer-events:none}
"""

SLIDES = []


def slide(title, body, tag=""):
    SLIDES.append(("n", tag, title, body))


def raw(h):
    SLIDES.append(("raw", "", "", h))


def ul(items):
    return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


def box(label, text, cls=""):
    return f'<div class="box {cls}"><b class="l">{label}</b>{text}</div>'


def table(head, rows):
    return "<table><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>" + "".join(
        "<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


# ---------------- שער ----------------
raw(f"""<section class="s cover"><div class="bar"></div>
<p class="gold">מסמך מסקנות מחקר</p>
<h1>מחקר עבור פיני דגן</h1>
<p>מערכת / פס פירוק מכני של פגזי טנק בכל קליבר, כולל קליברים חדשים</p>
<p style="margin-top:14mm;font-size:16pt">גרסה 2.0 · 26.11.2026 · נערך ע"י יקיר בוחבוט, בסיוע מחקר בינה מלאכותית ובדיקת מקורות</p>
<div class="foot"><span>{COPY}</span><span>@@N@@</span></div></section>""")

slide("השאלה שנחקרה ואיך קוראים את המסמך",
      box("המשפט שסביבו נערך המחקר (פיני דגן)", "„מערכת / פס פירוק מכני של פגזי טנקים בכל קליבר, כולל קליברים חדשים“") +
      "<p>לכל נושא שלושה רכיבים:</p>" + ul([
          "<b>הנתונים</b> – מה שכתוב במקורות, עם קישור.",
          "<b>שורה תחתונה</b> – המסקנה הקצרה.",
          "<b>דעת החוקר</b> – מה אני חושב על הנושא, כולל אי־ודאות."]) +
      box("מוסכמת סימון", "<b>כתוב במקור</b> – מופיע במפורש · <b>הסקתי</b> – מסקנה שלי · <b>לא נמצא</b> – פער שלא נסגר, ולא הושלם בדמיון"), "פתיחה")

slide("גבול בטיחות מחייב",
      box("מה המסמך הזה כן ולא",
          "המסמך עוסק במידע ציבורי על ציוד, חברות, פטנטים, תקנים ומסגרות מוסדיות בלבד. הוא <b>אינו</b> כולל נהלי פירוק מעשיים של תחמושת חיה, טיפול במרעומים, לחצים, טמפרטורות, זמני מחזור, יחסי מטען, מפרטי ג'יגים או רצפי פעולה – גם כשהופיעו במקורות.",
          "gap") + "<p>כל פעולה מעשית מחייבת רשות מוסמכת, רישוי מתקן וצוות מוסמך. המסמך אינו תחליף לכך.</p>", "פתיחה")

slide("תקציר מנהלים – התשובה הקצרה", ul([
    "אין בשוק הציבורי קו מכני אחד, מוכח וזמין כ„מוצר מדף“, שמכסה פגזי טנק בכל הקליברים.",
    "הקליבר אינו המכשול הראשי. המכשול הוא <b>הרכב המטען</b> (למשל מטעני IM שאינם ניתנים להיתוך), <b>מבנה שאינו מתפרק</b> והיעדר <b>תשתית ורישוי מאושרים</b>.",
    "ספקים (Dynasafe, Meissner, ANT, Gradient, Nammo, DeLAB, Rheinmetall) מציעים מכונות וקווים מודולריים שמותאמים לפריט, „מקרה לפי מקרה“.",
    "ההחלטה הנכונה מתחילה בשאלת המטען ובשאלת הרשות המאשרת, ורק אחר כך בציוד."]) +
      box("דעת החוקר", "העלות האמיתית של מעבר לקליבר או לחומר חדש אינה בציוד החיתוך אלא באישור ובתשתית. שם צוואר הבקבוק, ושם פטנט לא עוזר.", "op"), "תקציר")

slide("שמונה נושאים – שורה תחתונה לכל אחד", table(["#", "נושא", "שורה תחתונה"], [
    ["1", "מבנה השוק", "אין מוצר מדף; קו = יצרן ציוד + מהנדס מערכת + רשות מאשרת"],
    ["2", "משפחות טכנולוגיות", "אין שיטה אחת לכול; המטען קובע, לא הקליבר"],
    ["3", "פטנטים", "מעבר מכימיה לרובוטיקה ובקרה; אין פטנט מסחרי מוכח למכלול"],
    ["4", "קליברים ו־IM", "„קליבר חדש“ = כימיה, מבנה, תשתית"],
    ["5", "רגולציה", "בלי מעטפת רישוי אין קו; הסמכה אינה תחליף לפיקוח"],
    ["6", "חיפוש מידע", "delaboration הוא מונח מפתח; ערוצי ממשל קודמים לספקים"],
    ["7", "מילון רב־לשוני", "גרסת המקור חזקה מהתרגום"],
    ["8", "פערים", "מה שמסוכן או רגיש מסחרית לא מתפרסם – זה גבול, לא כשל"]]), "תקציר")

# ---------------- 1 ----------------
slide("1. מבנה השוק – שלושה תפקידים, לא מוצר אחד",
      box("הנתונים", "גופים בארה\"ב ובאירופה: <b>יצרני מכונות</b>, <b>מתכנני מתקנים</b> ו<b>מפעילי קווים</b>; חברה אחת ממלאת לעיתים כמה תפקידים.") +
      table(["גוף", "אזור", "מה פורסם"], [
          ["Dynasafe", "שוודיה / בינ\"ל", "מתקנים נייחים וניידים; פירוק מכני, תאי פיצוץ, טיפול בגזים"],
          ["Josef Meissner", "גרמניה", "מכונות ומפעלים שלמים; waterjet עד קליבר 203 מ\"מ, בקרה מרחוק"],
          ["Gradient Technology", "ארה\"ב", "רובוטיקה וזרם מים שוחק; מתקן NSA‑Crane מאז 2001"],
          ["ANT AG", "גרמניה", "MACE – חיתוך מים־שוחק נייד"],
          ["Nammo Vingåker", "שוודיה", "מתקן demil מאז 1970, תא בטיחות מבטון 600 מ\"מ"],
          ["El Dorado · DeLAB", "ארה\"ב / אוסטריה", "ציוד ותהליכים מותאמים, כולל שחזור חומרים"]]), "נושא 1")

slide("1. מבנה השוק – מסקנות",
      box("כתוב במקור", "הדגש החוזר בדפי הספקים הוא <b>הוצאת האדם מאזור הסכנה</b>: בקרה מרחוק, אוטומציה, מחיצות ו־CCTV. קיימת חפיפה בין פירוק מכני למיחזור (R3): ההפרדה נועדה גם לשימוש חוזר בחומר.") +
      box("שורה תחתונה", "החלוקה לשלושה תפקידים חשובה יותר מרשימת השמות: היא מסבירה למה „קו“ אינו מוצר אחיד.", "bot") +
      box("דעת החוקר", "משקל הכסף בשחזור ולא בחיתוך. ספק שמציע הפרדה לשימוש חוזר מציע הצעת ערך אחרת, וזה קריטי במטעני IM שאינם ניתנים להיתוך.", "op"), "נושא 1")

# ---------------- 2 ----------------
slide("2. חמש משפחות טכנולוגיות", ul([
    "<b>מסור והפרדה מכנית</b> – מסורים הידראוליים, מכונות defuse/extract, pull‑apart, חותכי טבעות.",
    "<b>חיתוך בזרם מים שוחק (AWJ)</b> – ללא חום וניצוצות; הותאם גם לעבודה תת־ימית.",
    "<b>שטיפה והוצאת מטען</b> – מערכות שטיפה, melt‑out ואוטוקלב; מייצרות שפכי „pink water“.",
    "<b>קריו־פרקצ'ר</b> – שלב הכנה בלבד; חומרים שאינם ברזל אינם נשברים.",
    "<b>לייזר</b> – בעיקר כלי חיתוך מקדים בתוך קו, לא שיטת השמדה עצמאית."]) +
      "<p class='small'>מקורות: Dynasafe, Meissner, Gradient, ANT AG, National Academies 2019 (פרק 6).</p>", "נושא 2")

slide("2. משפחות טכנולוגיות – מסקנות",
      box("כתוב במקור", "תחמיש גדול ומורכב אינו נפתר בטכנולוגיה אחת אלא בצירוף שיטות, ברמת ארכיטקטורת המערכת.") +
      box("שורה תחתונה", "אין „שיטה אחת טובה לכול“. הבחירה בין מסור לזרם מים היא פשרה בין עלות ומהירות לבין היעדר אזור מושפע חום – והיא נקבעת לפי המטען, לא הקליבר.", "bot") +
      box("דעת החוקר", "אלה תתי־מערכות בתוך מכונה ייעודית ולא תחנות קטלוג. המגמה: מודולריות וניידות, אך כל מעבר אתר מחייב מחדש רישוי, בידוד והערכת סיכון.", "op"), "נושא 2")

# ---------------- 3 ----------------
slide("3. פטנטים – שלוש משפחות", ul([
    "<b>הפרדה מכנית/בורגית</b> של ראש קרבי, מרעום וגוף: ES2645940T3, EP2989415B1 (Maxamcorp), CZ2006316A3 ופטנטים סיניים.",
    "<b>חיתוך/שטיפה בזרם מים</b>: US8371903B2 (G.D.O.), US11274900B2 ו־US12460913B2 (Gradient).",
    "<b>שחרור אנרגטיקה מבוקר וקירור</b>: CN117685833A, RU2062441C1, US9366517B2, WO2009120252A2.",
    "<b>פטנט איטלקי</b> IT202100031394A1: מערכת אוטומטית לפירוק פגזים בקליברים שונים תחת בקרת רנטגן."]) +
      "<p class='small'>אומתו דרך USPTO: 8,178,744 · 9,366,517 · 12,704,363 · 5,737,709. Espacenet לא נגיש – לכן אף מספר אינו מיוחס לו.</p>", "נושא 3")

slide("3. פטנטים – מסקנות",
      box("שורה תחתונה", "1995–2005: דור „כימי/תרמי“. 2013–2025: דור „רובוטיקה ובקרה“. מתכנסים סביב תחנת עבודה מבודדת + מניפולציה + חיתוך/הפרדה.", "bot") +
      box("דעת החוקר", "הפטנט האיטלקי קרוב ביותר לשאלת „כל הקליברים“, אך הוא פתרון מבוסס־חיישן ולא הוכחה לקו מסחרי רוחבי. שני מסלולים מתחרים: הפרדה שלמה לשימוש חוזר (תלויה בידע מבני על התחמיש) מול חיתוך/השמדה מבוקרת (יוצרת פסולת נוזלית).", "op") +
      box("לא נמצא", "בעלים מאומת למספרים רוסיים וסיניים מסוימים; קשר משפחתי בין WO2009120252A3 ל־US 8,178,744.", "gap"), "נושא 3")

# ---------------- 4 ----------------
slide("4. קליבר חדש אינו המכשול – המטען הוא המכשול",
      box("שלושה אתגרים מאחורי „קליבר חדש“", ul([
          "<b>כימיה:</b> מטעני IM מסוג cast‑cured <b>אינם ניתנים להיתוך מחדש</b>, ולכן תשתית האוטוקלב אינה ישימה; אובדן ערך השחזור.",
          "<b>מבנה:</b> מטענים חלולים ומערכות פנימיות מחייבים שינוי ברמת התכנון.",
          "<b>תשתית:</b> מגבלת התא היא גודל פיזי ותכולה אנרגטית (NEW) באישורי בטיחות ורישיונות, לא קליבר בלבד."])) +
      "<p>דוגמאות שפורסמו: ל־XM1112 – שכבת זפת שהזהמה והסתמה קווים; ל־BLU‑109 עם AFX‑757 – אין מתקן סגור. אמוניום פרכלורט עובר למי השטיפה; DNAN מעלה חשש רעילות. (NDIA/DTIC 2018)</p>", "נושא 4")

slide("4. קליבר חדש – מסקנות",
      box("שורה תחתונה", "„קליבר חדש“ הוא שם קצר לשלוש בעיות: מטען בכימיה חדשה, מבנה שאינו מתפרק, והיעדר תשתית מאושרת.", "bot") +
      box("דעת החוקר", "פער כפול: אובדן הכנסה משחזור לצד השקעת הון בתשתית חדשה, ולכן IM הוא „אתגר מספר 1“ במלאי. שיטות מבוססות־מים פגיעות יותר להרכבי IM; שיטות מכניות־קריוגניות פחות תלויות בכימיה אך מוגבלות בחומרים שאינם ברזל.", "op") +
      box("כתוב במקור (חלקי)", "פיקוד התחמיש המשותף ציין ש־IM נכנסו למלאי הפירוק וצפויים להיות אתגר – גוף המאמר נחסם, ולכן זו רמיזה ולא עובדה מאומתת.", "gap"), "נושא 4")

# ---------------- 5 ----------------
slide("5. המסגרת המוסמכת – תקנים ורישוי", table(["גוף / מסמך", "מה הוא נותן"], [
    ["UN SaferGuard · IATG 10.10 (V3, 2021)", "המסמך הציבורי היחיד שזמין במלואו; פירוק והשמדה. לצידו 01.90, 02.30, 02.40, 06.70, 11.10 ועוד"],
    ["NATO AOP‑4518 / STANAG 4518", "מתודולוגיה לבטיחות וקבילות סביבתית; הקרוב ל„דרישה צבאית מחייבת“"],
    ["NSPA תוכנית D3 · MSIAC L‑118", "רכש ממשלתי; סקירת טכניקות פירוק (הפצה מוגבלת)"],
    ["OSCE – SCA + Handbook", "מסדיר מלאי בבעלות מדינה; ב־6 שפות"],
    ["ארה\"ב: EPA · DDESB · ATF", "איסור OB/OD בכפוף לחריג; בטיחות חומרי נפץ; רישוי אזרחי"]]), "נושא 5")

slide("5. מסגרת מוסמכת – מסקנות",
      box("שורה תחתונה", "בלי מעטפת רישוי אין קו. אף אחד מהמסמכים אינו מפרט קו לפי קליבר.", "bot") +
      box("דעת החוקר", "תיעוד, לוגיסטיקה ופיקוח הם חלק מהגדרת „קו פירוק“. הסמכה אינה תחליף לפיקוח: נדרשים במקביל כשירות צוות, רישוי מתקן, תוכנית אתר, ביקורות ותיאום בטיחות/סביבה/אזרחי.", "op") +
      box("שימו לב", "חלק ניכר מהמסמכים מוגבל: IATG בזכויות יוצרים של האו\"ם; AOP‑4518 ו־AASTP‑5 רכוש נאט\"ו; L‑118 בהפצה מוגבלת. עותק „מודלף“ ברשת אינו מעניק הרשאה.", "gap"), "נושא 5")

# ---------------- 6-7 ----------------
slide("6–7. איך מחפשים מידע – מילון רב־לשוני", ul([
    "<b>אנגלית:</b> demilitarization, delaboration, depriming, meltout, washout, cryofracture, render safe, design for demilitarization.",
    "<b>גרמנית:</b> Delaborierung · <b>רוסית:</b> утилизация боеприпасов · <b>סינית:</b> 销毁 / 安全拆除.",
    "ב־Google Patents חיפוש „shell disassembly“ מציף רעש; עדיף demilitarization + ammunition/projectile, והסיווגים F42B ו־F41A.",
    "ערוצי מפתח: UN SaferGuard, UNODA, DTIC, DENIX, ארכיון NDIA, DSIAC, MSIAC, NSPA."]) +
      box("שורה תחתונה", "מי שמחפש רק „disassembly“ מפספס את עיקר השדה האירופי. אין מילון מקצועי רשמי רב־לשוני.", "bot"), "נושאים 6–7")

slide("8. מה לא נמצא – וזה חלק מהתמונה", ul([
    "מספר הקווים המותקנים בעולם, כושר ייצור של קו לפגזי טנק, רשימות לקוחות.",
    "אתר ציבורי שמתעד קווים ייעודיים לפגזי 105/120 מ\"מ.",
    "שיעור תאונות בפירוק מכני של פגזי טנק; השוואת קריוגניקה/לייזר מול waterjet בהקשר פגזים.",
    "מילון מונחים רשמי רב־לשוני; Espacenet (403)."]) +
      box("דעת החוקר", "מסמך שמתיימר לכסות את כל התחום חייב לומר היכן המידע נעצר, אחרת הוא יוצר אשליה של שלמות. מה שמסוכן לשעתוק או רגיש מסחרית לא מתפרסם – זה גבול, לא כשל חיפוש.", "op"), "נושא 8")

# ---------------- חקר משלים ----------------
slide("חקר משלים 2026 (1): הטקסטים המלאים – נגישות היא לא הרשאה",
      box("כתוב במקור", "MSIAC L‑118 (ינואר 2006, 110 עמ') נמצא כמראה, אך סומן „RELEASABLE TO NATO AC/326“. AOP‑4518 (44 עמ', מאי 2018) ו־STANAG 4518 (Active) אומתו. IATG 10.10 – מהדורה שלישית, מרץ 2021, 48 עמ'. גרסה חדשה יותר של L‑118 לא נמצאה.") +
      box("שורה תחתונה", "התמונה אינה „חוסר מידע“ אלא <b>פיזור והיררכיית גישה</b>: רק IATG 10.10 פתוח לציבור; השאר דרך כניסה מוסדית.", "bot") +
      box("דעת החוקר", "הטקסט שנחשב „לא נמצא“ אכן קיים ברשת, אך היותו נגיש אינו היותו מורשה. מכאן זוהו רק גרסה, מחברים וסימון הפצה – לא הועתק תוכן מקצועי.", "op"), "חקר משלים")

slide("חקר משלים (2): תיעוד תאונות",
      box("כתוב במקור", "<b>Gërdec, אלבניה (2008):</b> מתקן פירוק תחמושת; 26 הרוגים ומעל 300 פצועים לפי משרד החוץ האמריקאי (21 הרוגים בדוח OCHA המוקדם – הפער נובע ממועד הדיווח). ב־2023 קבע בית הדין האירופי לזכויות אדם (Durdaj v. Albania) הפרת הזכות לחיים בהיבט הפרוצדורלי. מסד UEMS: 700 אירועים בין 1979 ל־2026, כ־32,000 נפגעים. MSIAC מפרסמת דוחות תאונות חודשיים.") +
      box("שורה תחתונה", "הפער נסגר חלקית: יש תיעוד משפטי וסטטיסטי של אירועי תחמושת – אך לא שיעור תאונות בפירוק מכני.", "bot") +
      box("דעת החוקר", "UEMS מודד בעיקר אתרי אחסון. מי שישתמש בו כדי להסיק על בטיחות קו פירוק מכני – יטעה.", "op"), "חקר משלים")

slide("חקר משלים (3): IM משנה את שאלת הפירוק",
      box("כתוב במקור", "מילויי IM שפורסמו: IMX‑101/104 (מבוססי DNAN) בפגזי 155/105 ובמרגמות; AFX‑757 ו־PBX מסוג cast‑cured בפצצות ובפגזי 120 מ\"מ. אוטוקלב משמש בעיקר ל‑TNT ו־Comp B; לא נמצא אישור ייצור ל־IMX או PBX. DSIAC: שיטות מסורתיות נכשלות לעיתים ב־IM, ולעיתים הפיצוץ חלקי.") +
      box("שורה תחתונה", "הבעיה עברה מ„איך ממיסים או מפוצצים“ ל„איך מזהים, פותחים, מטפלים סגור ומנקים את המים“ – ולכן אין קו אוניברסלי אלא ערכת שיטות לפי פריט.", "bot") +
      box("דעת החוקר", "שישה טעמים לכך שקו אוניברסלי לא קיים: קשת גיאומטרית, כימיית מילוי, מגבלות NEW, מערכות פנימיות, רישוי, והצורך ב־OB/OD לפריטים לא יציבים. מי שטוען אחרת יתבקש להציג הדגמה פומבית על IM.", "op"), "חקר משלים")

slide("חקר משלים (4): מדיניות לאומית וגלובלית",
      box("כתוב במקור", "JMC האמריקאי: תוכנית קמפיין (2021) להורדת מלאי הפירוק מתחת ל־100,000 טון, ומחקר חלופות (2025) עם New Mexico Tech. המסגרת הגלובלית GFA אומצה בדצמבר 2023 (15 יעדים, 85 צעדים); ב־2026 היא בשלב יישום עם דיווח וולונטרי, וסקירה ב־2027.") +
      box("שורה תחתונה", "המדיניות עברה מתוכנית קמפיין לאומית למסגרת גלובלית עם דיווח – מה שנעשה כבר דורש גם שקיפות.", "bot") +
      box("דעת החוקר", "השאלה „האם קו כזה מותר ואיפה“ נענית היום במסגרת בינ\"ל ולא רק ברישוי לאומי.", "op"), "חקר משלים")

slide("חקר משלים (5): מפעילים בעולם ובישראל",
      box("כתוב במקור", "<b>IEOD Engineering (קיסריה)</b> מפרסמת פירוק תחמושת קלה ונ\"מ ו<b>פירוק פגזי ארטילריה 155 מ\"מ במתקן אוטומטי</b>. בהודו, פירוק במפעל ממשלתי בסיוע קבלן מורשה. ברוסיה, סין ויפן – תוכניות נשק כימי בפיקוח OPCW.") +
      box("הסקתי", "IEOD אינה מפרסמת פירוק פגזי טנק 105/120, והנתונים הם פרסום עצמי. תוכניות OPCW אינן קווי פירוק לפגזי טנק.", "op") +
      box("שורה תחתונה", "<b>לא נמצא</b> מפעיל או יצרן ייעודי לפגזי טנק במדינות אלה. מי שמחפש שותף – יבדוק לפי סוג פריט וקליבר, לא לפי מדינה.", "bot"), "חקר משלים")

slide("חקר משלים (6): ממצאים חדשים מהסבב האחרון (26.11)",
      box("נמצא בתוצאות חיפוש – טרם נבדק לעומק", ul([
          "<b>Rheinmetall</b> רכשה אתר של כ־41 הקטר בזוזמלטהיים (בוואריה) ומתקן סילוק תחמושת אמור לפעול מתחילת 2026, כולל מלאי ישן של הבונדסוור ושל נאט\"ו.",
          "<b>American Rheinmetall Munitions</b> (כולל Expal USA) מציעה מארג מלא של פעילות demil.",
          "<b>US 12,502,786</b> – „Robotic system for demilitarizing munitions“ (נמצא ב־USPTO; לא נקרא במלואו).",
          "<b>MSIAC O‑196</b> – אתגרי EOD מול IM: מילויים פחות רגישים מקשים על Render Safe.",
          "ארכיטקטורת פגזי טנק: APFSDS עם חדף טונגסטן מונוליתי ותרמיל חצי־בעיר (120×570) – מרכיבים שמחייבים טיפול נפרד בהפרדה ובשחזור."])) +
      "<p class='small'>כל פריט כאן הוא נקודת מוצא לחקר המשך, לא מסקנה.</p>", "חקר משלים")

# ---------------- סיכום ----------------
slide("מסקנה כללית – איך משתמשים במסמך",
      box("הסקתי", "השאלה על „פס פירוק לכל קליבר“ מנוסחת ברמת המאפיין הלא נכון. המכריע אינו קוטר הפגז אלא שילוב של כימיית המטען, מבנה שניתן או אינו ניתן להפרדה, מגבלת NEW של התא ומעטפת רישוי שאינה ניתנת לניוד.") +
      box("המלצה למקבל החלטות", "בדיקת כל קו כזה מתחילה בשאלת המטען ובשאלת הרשות המאשרת – ורק אחר כך הציוד. „מערכת אוניברסלית“ היא בעיה של ארכיטקטורה מודולרית ותכנון מוקדם לפירוק (Design for Disassembly), לא של ג'יג אחיד.", "bot") +
      box("גבול", "היכרות עם השוק מועילה לניסוח דרישות ולפנייה לגורם המקצועי; אינה מועילה לניסוח נוהל עבודה.", "gap"), "סיכום")

slide("מה נשאר פתוח וכיוון להמשך המחקר", ul([
    "גרסה עדכנית של L‑118; מדדים כמותיים של תאונות בפירוק מכני.",
    "מפעיל או יצרן ייעודי לפגזי טנק ברוסיה, סין, ישראל (מעבר ל־IEOD) ובהודו.",
    "מיפוי בעלי פטנטים לפי מדינה (Espacenet לא נגיש).",
    "<b>המשך מוצע:</b> קריאה מלאה של US 12,502,786; בדיקת הצעות Rheinmetall/Expal מול מטעני IM; פנייה ממוסדת ל־MSIAC/NSPA לגישה לטקסטים המוגבלים; מיפוי אישורי DDESB/EPA/רשות מקומית לפי סוג פריט."]), "המשך")

# ---------------- מקורות ----------------
SRC1 = [("MSIAC L‑118", "https://www.msiac.nato.int/publication/l-118-review-of-demilitarisation-and-disposal-techniques-for-munitions-and-related-materials/"),
        ("IATG 10.10 V3", "https://data.unsaferguard.org/iatg/en/V3_IATG-10.10_en.pdf"),
        ("UN SaferGuard", "https://www.unsaferguard.org/"),
        ("OSCE SCA", "https://www.osce.org/fsc/15792"), ("OSCE Handbook", "https://www.osce.org/fsc/33371"),
        ("AOP‑4518", "https://www.jedi-sec.us/downloads/MISC_PDF/AOP-4518%20EDA%20V1%20E.pdf"),
        ("NASEM 2019 – Alternatives for Demilitarization (פרק 6)", "https://www.nationalacademies.org/read/25140/chapter/6"),
        ("NDIA/DTIC 2018 – IM Life Cycle Demil", "https://ndia.dtic.mil/wp-content/uploads/2018/imem/20114_Mescavage_Paper.pdf"),
        ("DSIAC – Disposal of Insensitive Munitions", "https://dsiac.dtic.mil/articles/disposal-of-insensitive-munitions/"),
        ("MSIAC O‑196 – IM EOD challenges", "https://www.msiac.nato.int/publication/o-196-insensitive-munitions-explosive-ordnance-disposal-challenges/"),
        ("DDESB TP‑26", "https://www.denix.osd.mil/ddes/denix-files/sites/32/2026/05/TP-26_Revision-1.pdf"),
        ("EPA – Explosive Hazardous Wastes", "https://www.epa.gov/hwpermitting/explosive-hazardous-wastes"),
        ("EPA OB/OD policy memo 2022", "https://www.epa.gov/system/files/documents/2022-06/OBOD_Policy_Memo_signed_6.7.22_508.pdf"),
        ("ATF – Explosives licenses", "https://www.atf.gov/explosives/federal-explosives-licenses-and-permits"),
        ("JMC – Demil campaign plan", "https://www.army.mil/article/250100/joint_munitions_command_develops_demilitarization_campaign_plan"),
        ("JMC – alternative approaches 2025", "https://www.army.mil/article/284448/jmc_tests_alternative_approaches_to_conducting_demilitarization_operations"),
        ("UNODA – Global Framework (GFA)", "https://publications.unoda.org/publications/global-framework-through-life-conventional-ammunition-management"),
        ("Gërdec – US State Dept", "https://2009-2017.state.gov/r/pa/prs/ps/2012/12/202271.htm"),
        ("Gërdec – OCHA", "https://www.unocha.org/publications/report/albania/albania-ammunition-depot-explosion-ocha-situation-report-no2"),
        ("ECHR – Durdaj v. Albania", "https://hudoc.echr.coe.int/eng?i=001-228670"),
        ("Small Arms Survey – UEMS", "https://www.smallarmssurvey.org/database/unplanned-explosions-munitions-sites-uems")]
SRC2 = [("Dynasafe – Mechanical Disassembly", "https://dynasafe.com/demilitarization/mechanical-disassembly/"),
        ("El Dorado Engineering", "https://www.eldoradoengineering.com/demilitarization/"),
        ("Gradient Technology", "https://gradtech.com/demilitarization/"),
        ("ANT AG", "https://ant-ag.com/en/demil"),
        ("Josef Meissner", "https://www.josefmeissner.com/en/processes-products/explosives-disposal"),
        ("Nammo – Disassembly & recycling", "https://www.nammo.com/demil/disassembly-recycling/"),
        ("DeLAB", "https://www.delab.at"), ("PIKA International", "https://www.pikainc.com/services/demilitarization/"),
        ("IEOD Engineering", "https://www.ieod.co.il/demilitarization/"),
        ("Rheinmetall – ammunition disposal facility (2025)", "https://www.rheinmetall.com/en/media/news-watch/news/2025/09/2025-09-03-rheinmetall-builds-ammunition-disposal-facility"),
        ("American Rheinmetall Munitions", "https://www.rheinmetall.com/en/company/subsidiaries/american-rheinmetall-munitions"),
        ("US 12,502,786 – Robotic system for demilitarizing munitions", "https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12502786"),
        ("US 8,178,744", "https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8178744"),
        ("US 9,366,517", "https://patents.google.com/patent/US9366517B2/en"),
        ("US 11,274,900", "https://patents.google.com/patent/US11274900B2/en"),
        ("EP 2989415 B1", "https://patents.google.com/patent/EP2989415B1/en"),
        ("IT 202100031394 A1", "https://patents.google.com/patent/IT202100031394A1/en"),
        ("CN 117709047 A", "https://patents.google.com/patent/CN117709047A/en"),
        ("KNDS – 105 tank APFSDS", "https://knds.com/en/products/ammunition/105-tank-apfsds"),
        ("120×570mm NATO (רקע בלבד)", "https://en.wikipedia.org/wiki/120%C3%97570mm_NATO")]


def srcs(title, items):
    return f"<h2>{title}</h2><ul class='src'>" + "".join(
        f'<li>{e(t)} – <a href="{u}">{e(u)}</a></li>' for t, u in items) + "</ul>"


for _t, _l in (("מקורות – תקנים, מדיניות ותיעוד", SRC1), ("מקורות – ספקים, פטנטים וסביבת השוק", SRC2)):
    for _k in range(0, len(_l), 14):
        slide("", srcs(_t + f" ({_k // 14 + 1})", _l[_k:_k + 14]), "מקורות")

# ---------------- נספח דרישות ----------------
REQ = [
    ("הנושא (פיני דגן)", "מערכת / פס פרוק לפרוק מכני של פגזי טנקים בכל קליבר כולל קליברים חדשים. זה נושא בו המחקר מתמקד והחקר מתמקד בו."),
    ("רמת המחקר", "אני רוצה מחקר קפדני עקבי ברמה הגבוהה ביותר שאפשר, שימוש בכל הכלים בגשר, לגייס עוד סוכנים שמתמחים בפירוק. המשפט של פיני דגן הוא המשפט העיקרי שמסביבו אנחנו חוקרים."),
    ("סוג המסמך", "אני לא צריך שאלונים ולא מבחן. אני רוצה מסמך מסקנות מחקר רשמי ורציני שמכסה את כל התחום ונותן את כל הנתונים בצורה מונגשת. שורה תחתונה לכל נושא ומסקנה, והבנה של הספק, הבינה שבונה את זה, מה הוא חושב, מה דעתו; שורת סיכום קצרה על תחומים שהם רציניים."),
    ("עומק המידע", "אני רוצה להבין שיש לך יותר מידע ממה שאתה צריך בתחום, מהמון שפות ומדינות שונות. אני אמור לקרוא את המחקר, להבין את החומר ובעתיד להעביר אותו הלאה לאנשים אחרים. תחפש את הטקסט המלא שאתה לא מוצא; לא מצאת – תחפש שוב ושוב עד שתמצא."),
    ("מראה הקובץ", "אינטראקטיבי, יפה, סטייל מצגות, דפים מונפשים מדף לדף עם כל המידע על גביו, ובסוף, בקטן, בקיצור, היוצר – השם שלי והחתימה. ממשק בכתב גדול, בסגנון קורס מעוצב; מותר צבעים וגופנים שונים. עדיף PDF מ‑HTML."),
    ("הפצה", "הקובץ מועלה לרשת כמו שאר המסמכים שלי, עם שם פיני על גבי הקובץ, זכויות יוצרים ואיסור העתקה; קישור מקוצר שאפשר לבטל בכל רגע. נוסח טיוטה לפיני – לאישורי."),
]


def reqs(items):
    return "".join(f'<div class="q"><b>{e(a)}:</b> {e(b)}</div>' for a, b in items)


slide("נספח: הדרישות להזמנת המחקר – מצוטטות מדברי יקיר (בעריכת קיצור)", reqs(REQ[:3]), "נספח")
slide("נספח: הדרישות (המשך) – ואיך נענו", reqs(REQ[3:]) + box(
    "איך נענו", "מסמך מסקנות (לא שאלון) · שלושה רכיבים לכל נושא · חקר רב־שפות ומקורות מוסמכים · מצגת PDF בכתב גדול · שם היוצר, זכויות יוצרים ואיסור העתקה בכל עמוד · גבול בטיחות מוצהר.", "bot"), "נספח")

raw(f"""<section class="s cover"><div class="bar"></div>
<p class="gold">סוף המסמך</p><h1>תודה</h1>
<p>נערך על ידי <b>יקיר בוחבוט</b> עבור <b>פיני דגן</b></p>
<p style="font-size:14pt">מסמך זה מבוסס על מקורות ציבוריים בלבד ועל סיוע מחקר בינה מלאכותית. אין בו תחליף לייעוץ מקצועי, לרישוי או לרשות מוסמכת. כל הזכויות שמורות; אין להעתיק, לצלם, לשכפל או להפיץ ללא אישור בכתב מהיוצר.</p>
<div class="foot"><span>{COPY}</span><span>@@N@@</span></div></section>""")


def build():
    n = len(SLIDES)
    parts = []
    for i, (kind, tag, title, body) in enumerate(SLIDES, 1):
        if kind == "raw":
            parts.append(body.replace("@@N@@", f"{i} / {n}"))
        else:
            t = f"<h2>{e(title)}</h2>" if title else ""
            tg = f"<span class='tag'>{e(tag)}</span><br>" if tag else ""
            parts.append(f'<section class="s"><div class="bar"></div><div class="wm">פיני דגן</div>{tg}{t}{body}'
                         f'<div class="foot"><span>{COPY}</span><span>{i} / {n}</span></div></section>')
    os.makedirs(os.path.dirname(OUT_HTML), exist_ok=True)
    open(OUT_HTML, "w", encoding="utf-8").write(
        f'<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8"><title>מחקר עבור פיני דגן</title><style>{CSS}</style></head><body>'
        + "".join(parts) + "</body></html>")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={OUT_PDF}",
                    "file:///" + OUT_HTML], check=True, timeout=180)
    print("OK", n, "slides ->", OUT_PDF)


if __name__ == "__main__":
    build()
