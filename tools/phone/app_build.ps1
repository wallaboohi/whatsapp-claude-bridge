# בניית אפליקציית "בוח בוט" והתקנתה בטלפון (יקיר 30.11.2026).
# שימוש:  powershell -File tools\phone\app_build.ps1 [-NoInstall]
# מה עושה: מייצר את Config.java מקבצי הסוד המקומיים (נושא ntfy וכתובת הנגן), בונה עם Gradle מתוך Y:\android-dev,
# מתקין דרך ADB (בניסיון ראשון HyperOS עלול לחסום: INSTALL_FAILED_USER_RESTRICTED; מנסים שוב ומאשרים במסך), ונותן הרשאות.
param([switch]$NoInstall)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$d = 'Y:\android-dev'; $p = "$d\booh-bot-app"
$t = (Get-Content "$root\secrets\phone_ntfy.topic" -Raw).Trim()
$u = (& python "$root\tools\pyenv.py" run "$root\tools\walkman_server.py" url | Out-String).Trim()
if (-not $t -or $u -notlike 'http*') { throw 'חסר נושא ntfy או כתובת נגן' }
# 30.11: הנגן מוגש לטלפון דרך מנהרת SSH (tools/phone_tunnel.py) ככתובת localhost, בלי תלות ב-Tailscale
$u = $u -replace 'http://[^:/]+:8806', 'http://localhost:8806'
$at = (Get-Content (Join-Path $root 'secrets/app_server.token') -Raw).Trim()
if (-not $at) { throw 'חסר טוקן שרת האפליקציה' }
# 1.12: כתובות השרת לפי סדר עדיפות (שתי מנהרות Portwarp מגבות ואז המנהרה ההפוכה המקומית), מ-secrets/app_urls.txt (שורה לכתובת)
$urlsFile = Join-Path $root 'secrets/app_urls.txt'
$urls = @(); if (Test-Path $urlsFile) { $urls = @(Get-Content $urlsFile | ForEach-Object { $_.Trim() } | Where-Object { $_ -like 'http*' }) }
if (-not $urls) { $urls = @('http://localhost:8807') }
$urlsJava = ($urls | ForEach-Object { '"' + $_ + '"' }) -join ', '
$c = "package il.booh.bot;`n/** נוצר מקבצי הסוד המקומיים; לא לשתף. */`nfinal class Config { static final String TOPIC = `"$t`"; static final String PLAYER = `"$u`"; static final String[] APP_URLS = {$urlsJava}; static final String APP_URL = `"http://localhost:8807`"; static final String APP_TOKEN = `"$at`"; }`n"
[IO.File]::WriteAllText("$p\app\src\main\java\il\booh\bot\Config.java", $c, (New-Object Text.UTF8Encoding($false)))
$env:JAVA_HOME = (Get-ChildItem "$d\jdk" -Directory)[0].FullName; $env:ANDROID_HOME = "$d\sdk"; $env:GRADLE_USER_HOME = "$d\gradle-home"
Push-Location $p; & "$d\gradle-8.7\bin\gradle.bat" assembleDebug --no-daemon -q; Pop-Location
$apk = "$p\app\build\outputs\apk\debug\app-debug.apk"; "נבנה: $apk"
if ($NoInstall) { return }
$dev = (adb devices | Select-String 'device$' | Select-Object -First 1) -replace '\s+device$', ''
if (-not $dev) { throw 'אין מכשיר ב-ADB' }
adb -s $dev install -r $apk
adb -s $dev shell pm grant il.booh.bot android.permission.POST_NOTIFICATIONS
adb -s $dev shell pm grant il.booh.bot com.termux.permission.RUN_COMMAND
adb -s $dev shell pm grant il.booh.bot android.permission.RECORD_AUDIO
adb -s $dev shell cmd deviceidle whitelist +il.booh.bot
# אחרי החלפת גרסה שירות שמירת החיבור לא תמיד עולה לבד: הפעלה דרך ה-Receiver המיוצא (נבדק 1.12 ועובד גם כשהמסך כבוי)
adb -s $dev shell am broadcast -n il.booh.bot/.HealReceiver | Out-Null
if ($env:APP_NO_LAUNCH -ne '1') { adb -s $dev shell am start -n il.booh.bot/.Main }
