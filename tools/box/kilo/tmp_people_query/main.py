import sqlite3
conn = sqlite3.connect('<<YB_HOME_FWD>>/ppe-tracker/segment_d_state/segment_d.db')
cur = conn.cursor()
cur.execute("PRAGMA table_info(people)")
print("SCHEMA:", cur.fetchall())
cur.execute("SELECT * FROM people")
rows = cur.fetchall()
for r in rows:
    s = str(r)
    if '506808581' in s or 'ריט' in s or 'ריח' in s or 'רית' in s:
        print(r)
print("TOTAL ROWS:", len(rows))
