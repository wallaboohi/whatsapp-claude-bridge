import sqlite3
conn = sqlite3.connect('<<YB_HOME_FWD>>/ppe-tracker/segment_d_state/segment_d.db')
cur = conn.cursor()
cur.execute("SELECT * FROM people")
for r in cur.fetchall():
    print(repr(r))
