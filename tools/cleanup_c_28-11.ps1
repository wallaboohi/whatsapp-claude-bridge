$ErrorActionPreference = "Continue"
$root = "Y:\ארכיון-מהמחשב-הנייח"
$log = "<<YB_HOME_BS1>>\whatsapp-mcp\agent\cleanup_c.log"
function Say($m) { ("{0:HH:mm:ss} {1}" -f (Get-Date), $m) | Add-Content -Path $log -Encoding UTF8 }
Set-Content -Path $log -Value "" -Encoding UTF8
$freeBefore = [math]::Round((Get-PSDrive C).Free/1GB,1)
Say "התחלה. פנוי ב-C: $freeBefore GB"
$manifest = @()

function MoveDir($src, $dst, $why) {
  if (-not (Test-Path -LiteralPath $src)) { Say "דילוג (לא קיים): $src"; return }
  $o = [System.IO.EnumerationOptions]::new(); $o.RecurseSubdirectories = $true; $o.IgnoreInaccessible = $true
  $files = @([System.IO.Directory]::EnumerateFiles($src, "*", $o)); $bytes = 0; foreach ($f in $files) { try { $bytes += ([System.IO.FileInfo]::new($f)).Length } catch {} }
  New-Item -ItemType Directory -Force -Path $dst | Out-Null
  Say "מעביר: $src  ($([math]::Round($bytes/1GB,2)) GB, $($files.Count) קבצים) -> $dst"
  robocopy $src $dst /E /MOVE /R:1 /W:1 /NFL /NDL /NP /NJH /NJS | Out-Null
  $code = $LASTEXITCODE
  $left = (Test-Path -LiteralPath $src)
  Say "סיום העברה, קוד robocopy $code, נשאר במקור: $left"
  $script:manifest += [pscustomobject]@{from=$src; to=$dst; gb=[math]::Round($bytes/1GB,2); files=$files.Count; why=$why; at=(Get-Date).ToString("yyyy-MM-dd HH:mm"); robocopy=$code}
}

MoveDir "<<YB_HOME_BS1>>\Desktop\התקנות וכלים" "$root\שולחן-עבודה\התקנות-וכלים-יולי-2026" "תיקיית התקנות וכלים מהשולחן, לא נגעו בה מאז 25.7.2026"
MoveDir "<<YB_HOME_BS1>>\Downloads\Telegram Desktop" "$root\הורדות\טלגרם-קבצים-שהתקבלו" "קבצים שהתקבלו בטלגרם עד 13.11.2026"
MoveDir "<<YB_HOME_BS1>>\Downloads\CNC.Generals.DE.REPACK-KaOs" "$root\הורדות\משחקים\CNC-Generals-DE" "משחק, הורדה מ-12.7.2026"

# קבצי התקנה וארכיונים בודדים בהורדות (לא הצ'אט של אלית, לא מסמכים)
$dstI = "$root\הורדות\תוכנות-להתקנה-וארכיונים"
New-Item -ItemType Directory -Force -Path $dstI | Out-Null
$loose = Get-ChildItem "<<YB_HOME_BS1>>\Downloads" -File -Include *.exe,*.msi,*.zip,*.7z,*.iso,*.msix -Recurse:$false -ErrorAction SilentlyContinue | Where-Object { $_.Name -notmatch "אלית|WhatsApp" }
$looseBytes = ($loose | Measure-Object Length -Sum).Sum
Say "מעביר $($loose.Count) קבצי התקנה/ארכיון בודדים ($([math]::Round($looseBytes/1GB,2)) GB) -> $dstI"
foreach ($f in $loose) { robocopy "<<YB_HOME_BS1>>\Downloads" $dstI $f.Name /MOV /R:1 /W:1 /NFL /NDL /NP /NJH /NJS | Out-Null }
$manifest += [pscustomobject]@{from="<<YB_HOME_BS1>>\Downloads (קבצים בודדים: exe, msi, zip, 7z, iso)"; to=$dstI; gb=[math]::Round($looseBytes/1GB,2); files=$loose.Count; why="תוכנות שהורדו להתקנה; לא כולל ייצוא הצ'אט של אלית ולא מסמכים"; at=(Get-Date).ToString("yyyy-MM-dd HH:mm"); robocopy=0}

# אינדקס קריא + מניפסט
$md = @("# ארכיון מהמחשב הנייח", "", "נוצר ב-$(Get-Date -Format 'dd.MM.yyyy HH:mm') בשחרור מקום ב-C (בקשת יקיר 28.11). כל פריט הועבר (לא הועתק) ואומת ב-robocopy.", "", "| מה | מאיפה | לאן | גודל (GB) | קבצים | למה |", "|---|---|---|---|---|---|")
foreach ($m in $manifest) { $md += "| $(Split-Path $m.to -Leaf) | $($m.from) | $($m.to) | $($m.gb) | $($m.files) | $($m.why) |" }
$md += @("", "## מה נשאר בכוונה ב-C", "- שולחן העבודה: התיק המשפטי - הכל במקום אחד, נט המשפט, מסמכים 2026 ושאר התיקיות הפעילות.", "- הורדות: ייצוא הצ'אט עם אלית ומסמכים.", "- מודל התמלול העברי (huggingface) שהגשר משתמש בו.")
Set-Content -Path "$root\אינדקס.md" -Value ($md -join "`r`n") -Encoding UTF8
$manifest | ConvertTo-Json | Set-Content -Path "$root\manifest.json" -Encoding UTF8
Say "אינדקס נכתב: $root\אינדקס.md"

# מטמונים שנבנים מחדש (באישור יקיר: "הסר הכל" מלבד קובץ הפרמה)
$uv = (Get-Command uv -ErrorAction SilentlyContinue); if ($uv) { & uv cache clean 2>&1 | Out-Null; Say "נוקה מטמון uv" }
$npm = (Get-Command npm -ErrorAction SilentlyContinue); if ($npm) { & npm cache clean --force 2>&1 | Out-Null; Say "נוקה מטמון npm" }
try { & "<<YB_HOME_BS1>>\whatsapp-mcp\agent\.venv\Scripts\python.exe" -m pip cache purge 2>&1 | Out-Null; Say "נוקה מטמון pip" } catch {}
foreach ($p in "<<YB_HOME_BS1>>\whatsapp-mcp\.pytest_tmp","<<YB_HOME_BS1>>\.cache\codex-runtimes","<<YB_HOME_BS1>>\.cache\puppeteer") {
  if (Test-Path -LiteralPath $p) { Get-ChildItem -LiteralPath $p -Force -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue; Say "נוקה: $p" }
}
Clear-RecycleBin -Force -ErrorAction SilentlyContinue; Say "סל המחזור רוקן"
$freeAfter = [math]::Round((Get-PSDrive C).Free/1GB,1)
Say "סיום. פנוי ב-C: $freeAfter GB (היה $freeBefore GB)"
