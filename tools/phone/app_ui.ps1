# עזר לבדיקת מסכי אפליקציית בוח בוט בטלפון (יקיר 1.12.2026).
# פותח את הטלפון (phone_access unlock), מפעיל את האפליקציה שלנו, ומצלם רק כשהאפליקציה שלנו בפוקוס (לעולם לא אפליקציה אחרת).
#   powershell -File tools\phone\app_ui.ps1 -Screen chat|timeline|main -Out C:\path\shot.png [-Tap "x y"]
param([ValidateSet('main', 'chat', 'timeline')][string]$Screen = 'main', [string]$Out = '', [string]$Tap = '')
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$s = (adb devices | Select-String 'device$' | Select-Object -First 1) -replace '\s+device$', ''
python "$root\tools\pyenv.py" run -X utf8 "$root\tools\phone_access.py" unlock 2>&1 | Out-Null
adb -s $s shell "am start -n il.booh.bot/.Main" | Out-Null
Start-Sleep -Seconds 3
function Focus { (adb -s $s shell "dumpsys window | grep -m1 mCurrentFocus" 2>&1 | Select-Object -First 1) }
function ClickText($pattern) {
    adb -s $s shell "uiautomator dump /sdcard/u.xml" | Out-Null; adb -s $s pull /sdcard/u.xml "$env:TEMP\u_ui.xml" | Out-Null
    $x = [xml](Get-Content "$env:TEMP\u_ui.xml" -Raw -Encoding UTF8)
    $n = $x.SelectNodes("//node[@package='il.booh.bot' and @clickable='true']") | Where-Object { $_.text -like $pattern } | Select-Object -First 1
    if (-not $n) { return $false }
    $b = [regex]::Matches($n.bounds, '\d+') | ForEach-Object { [int]$_.Value }
    adb -s $s shell "input tap $([int](($b[0]+$b[2])/2)) $([int](($b[1]+$b[3])/2))"
    return $true
}
if ($Screen -eq 'chat') { [void](ClickText '*שיחה עם הגשר*'); Start-Sleep -Seconds 4 }
if ($Screen -eq 'timeline') { [void](ClickText '*ציר זמן*'); Start-Sleep -Seconds 4 }
if ($Tap) { adb -s $s shell "input tap $Tap"; Start-Sleep -Seconds 2 }
$f = Focus
if ($f -match 'il\.booh\.bot') {
    if ($Out) { cmd /c "adb -s $s exec-out screencap -p > `"$Out`""; "צולם: $Out | $f" } else { "בפוקוס: $f" }
} else { "לא מצלם, האפליקציה שלנו לא בפוקוס: $f" }
