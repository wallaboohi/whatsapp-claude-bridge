import subprocess
cmd = ['uv', 'run', '-q', '--no-project', 'python', '-I', '-X', 'utf8', '<<YB_HOME_FWD>>/whatsapp-mcp/tools/asks.py', 'done', '#485', 'טופלה הערת יקיר על מיקום המפה 4m map - הוגדרה מחדש תחת קבוצה נפרדת עם מפות אחרות']
result = subprocess.run(cmd, capture_output=True, text=True)
print(result.stdout)
print(result.stderr)