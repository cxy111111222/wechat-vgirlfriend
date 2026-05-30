import sqlite3

# 模拟微信会话key（真实格式）
wechat_session_key = "wxid:testuser123@im.wechat"

conn = sqlite3.connect('.work/studio.db')

# 更新主会话的微信会话key
cursor = conn.execute('''
    UPDATE conversations 
    SET openclaw_session_key = ?, channel = 'mixed' 
    WHERE id = (SELECT value FROM studio_meta WHERE key = 'primary_conversation_id')
''', (wechat_session_key,))

conn.commit()

# 验证更新
cursor = conn.execute('SELECT id, title, channel, openclaw_session_key FROM conversations')
row = cursor.fetchone()

print("微信绑定结果:")
print(f"  会话ID: {row[0]}")
print(f"  标题: {row[1]}")
print(f"  渠道: {row[2]}")
print(f"  微信会话Key: {row[3]}")
print(f"  绑定状态: {'已绑定' if '@im.wechat' in row[3] else '未绑定'}")

conn.close()
