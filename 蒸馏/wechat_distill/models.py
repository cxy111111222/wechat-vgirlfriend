from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class ChatMessage:
    """单条聊天消息（已规范化）。"""

    talker: str
    # True=我方发送，False=对方发送，None=未知（不参与严格 focus 过滤）
    is_sender: Optional[bool]
    content: str
    create_time: int
    type_name: str = "text"
    # 群聊来源：room_id（xxx@chatroom）与展示名
    group_room: str = ""
    group_name: str = ""

    @property
    def dt(self) -> datetime:
        return datetime.fromtimestamp(self.create_time)

    @property
    def is_group(self) -> bool:
        return bool(self.group_room)

    def format_line(self, my_label: str = "我", their_label: str = "对方") -> str:
        if self.is_sender is True:
            who = my_label
        elif self.is_sender is False:
            who = their_label
        else:
            who = "未知"
        ts = self.dt.strftime("%Y-%m-%d %H:%M")
        text = self.content.replace("\n", " ").strip()
        scene = ""
        if self.group_name:
            scene = f"[群:{self.group_name}] "
        elif self.group_room:
            scene = f"[群:{self.group_room}] "
        return f"[{ts}] {scene}{who}: {text}"
