import sqlite3
conn = sqlite3.connect('<<YB_HOME_FWD>>/ppe-tracker/segment_d_state/segment_d.db')
cur = conn.cursor()
cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [r[0] for r in cur.fetchall()]
print(tables)
for t in tables:
    if 'people' in t.lower() or 'person' in t.lower():
        cur.execute(f'SELECT * FROM {t} LIMIT 10')
        print(t, cur.fetchall())
