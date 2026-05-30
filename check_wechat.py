import sqlite3

conn = sqlite3.connect('.work/studio.db')
cursor = conn.execute('SELECT id, title, channel, openclaw_session_key FROM conversations')
row = cursor.fetchone()

print("会话信息:")
print(f"  会话ID: {row[0]}")
print(f"  标题: {row[1]}")
print(f"  渠道: {row[2]}")
print(f"  微信会话Key: {row[3] if row[3] else '未绑定'}")

is_wechat = False
if row[3]:
    if '@im.wechat' in row[3] or 'openclaw-weixin' in row[3]:
        is_wechat = True

print(f"  是否绑定微信: {'是' if is_wechat else '否'}")
print(f"  当前状态: {'网页与微信消息互通' if is_wechat else '仅网页模式'}")

conn.close()
