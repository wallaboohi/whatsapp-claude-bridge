import sqlite3
conn = sqlite3.connect('C:/Users/walla/ppe-tracker/segment_d_state/segment_d.db')
cur = conn.cursor()
cur.execute("SELECT * FROM people")
for r in cur.fetchall():
    print(repr(r))
