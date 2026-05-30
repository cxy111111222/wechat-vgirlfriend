import sqlite3

conn = sqlite3.connect('.work/studio.db')

print("会话列表:")
cursor = conn.execute('SELECT id, title FROM conversations')
for row in cursor.fetchall():
    print(f"  {row[0]} - {row[1]}")

cursor2 = conn.execute('SELECT value FROM studio_meta WHERE key = "primary_conversation_id"')
row = cursor2.fetchone()
print(f"主会话ID: {row[0] if row else '未设置'}")

conn.close()
