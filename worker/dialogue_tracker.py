"""对话状态追踪器 - 分析对话并驱动动画"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from worker.facial_expressions import (
    ExpressionManager,
    ExpressionType,
    set_expression,
    clear_expressions,
)
from worker.lip_sync import LipSyncEngine, generate_lipsync


class DialogueState(Enum):
    """对话状态枚举"""
    IDLE = "idle"              # 空闲状态
    LISTENING = "listening"    # 倾听状态
    SPEAKING = "speaking"      # 说话状态
    THINKING = "thinking"      # 思考状态
    EMOTION_CHANGE = "emotion_change"  # 情感变化


@dataclass
class DialogueEvent:
    """对话事件"""
    type: str
    text: str
    timestamp: float
    emotion: Optional[str] = None
    confidence: float = 0.0


@dataclass
class AnimationCommand:
    """动画命令"""
    type: str
    data: Dict
    start_time: float
    duration: float
    priority: int = 0


class EmotionAnalyzer:
    """情感分析器"""
    
    # 情感关键词映射
    EMOTION_KEYWORDS: Dict[str, List[str]] = {
        "happy": ["开心", "高兴", "快乐", "笑", "喜", "乐", "棒", "赞", "美", "爱", "幸福", "满足", "愉快", "兴奋"],
        "sad": ["难过", "伤心", "悲伤", "哭", "愁", "痛", "苦", "惨", "失落", "失望", "沮丧", "绝望", "忧郁"],
        "angry": ["生气", "愤怒", "火", "怒", "讨厌", "恨", "骂", "吼", "凶", "暴", "恼火"],
        "surprised": ["惊讶", "惊奇", "震惊", "哇", "居然", "竟然", "突然"],
        "fear": ["害怕", "恐惧", "怕", "担心", "紧张", "焦虑", "不安", "慌", "惊"],
        "disgust": ["恶心", "厌恶", "嫌弃", "反感", "讨厌"],
    }
    
    # 表情符号映射
    EMOTION_EMOJIS: Dict[str, List[str]] = {
        "happy": ["😊", "😄", "😀", "😁", "😆", "🤗", "🙂"],
        "sad": ["😢", "😭", "😔", "😞", "😓", "😿"],
        "angry": ["😠", "😡", "🤬", "😤"],
        "surprised": ["😮", "😯", "😲", "🤯", "😱"],
        "fear": ["😨", "😰", "😱", "😵"],
        "disgust": ["😒", "😞", "🤢", "🤮"],
    }
    
    @classmethod
    def analyze_text(cls, text: str) -> Tuple[str, float]:
        """分析文本情感"""
        scores: Dict[str, int] = {
            "happy": 0,
            "sad": 0,
            "angry": 0,
            "surprised": 0,
            "fear": 0,
            "disgust": 0,
            "neutral": 0,
        }
        
        text_lower = text.lower()
        
        # 统计关键词
        for emotion, keywords in cls.EMOTION_KEYWORDS.items():
            for keyword in keywords:
                if keyword in text_lower:
                    scores[emotion] += 1
        
        # 统计表情符号
        for emotion, emojis in cls.EMOTION_EMOJIS.items():
            for emoji in emojis:
                if emoji in text:
                    scores[emotion] += 2  # 表情符号权重更高
        
        # 计算总分
        total = sum(scores.values())
        if total == 0:
            return "neutral", 0.0
        
        # 找到最高分数的情感
        max_emotion = max(scores, key=scores.get)
        confidence = scores[max_emotion] / total
        
        return max_emotion, confidence
    
    @classmethod
    def emotion_to_expression(cls, emotion: str) -> ExpressionType:
        """将情感转换为表情类型"""
        mapping = {
            "happy": ExpressionType.HAPPY,
            "sad": ExpressionType.SAD,
            "angry": ExpressionType.ANGRY,
            "surprised": ExpressionType.SURPRISED,
            "fear": ExpressionType.FEAR,
            "disgust": ExpressionType.DISGUST,
        }
        return mapping.get(emotion, ExpressionType.NEUTRAL)


class DialogueTracker:
    """对话状态追踪器"""
    
    def __init__(self):
        self.state = DialogueState.IDLE
        self.history: List[DialogueEvent] = []
        self.emotion_analyzer = EmotionAnalyzer()
        self.lipsync_engine = LipSyncEngine()
        self.expression_manager = ExpressionManager()
        
        self.last_speak_time = 0.0
        self.last_listen_time = 0.0
        self.current_text = ""
        
        # 状态配置
        self.speak_timeout = 2.0  # 说话超时（秒）
        self.listen_timeout = 5.0  # 倾听超时（秒）
        self.idle_timeout = 10.0   # 空闲超时（秒）
    
    def process_message(self, text: str, is_user: bool = False):
        """处理消息"""
        timestamp = time.time()
        
        # 分析情感
        emotion, confidence = self.emotion_analyzer.analyze_text(text)
        
        # 创建事件
        event = DialogueEvent(
            type="user_message" if is_user else "assistant_message",
            text=text,
            timestamp=timestamp,
            emotion=emotion,
            confidence=confidence,
        )
        self.history.append(event)
        
        # 更新状态
        if is_user:
            # 用户消息 - 进入倾听状态
            self.state = DialogueState.LISTENING
            self.last_listen_time = timestamp
            
            # 根据用户情感设置表情
            if confidence > 0.3:
                expression = self.emotion_analyzer.emotion_to_expression(emotion)
                set_expression(expression, min(confidence, 0.8))
            else:
                set_expression(ExpressionType.NEUTRAL)
        else:
            # 助手消息 - 进入说话状态
            self.state = DialogueState.SPEAKING
            self.last_speak_time = timestamp
            self.current_text = text
            
            # 分析助手消息情感
            if confidence > 0.3:
                expression = self.emotion_analyzer.emotion_to_expression(emotion)
                set_expression(expression, min(confidence, 0.8))
            else:
                set_expression(ExpressionType.NEUTRAL)
    
    def update(self) -> List[AnimationCommand]:
        """更新状态并生成动画命令"""
        commands: List[AnimationCommand] = []
        now = time.time()
        
        # 状态超时处理
        if self.state == DialogueState.SPEAKING:
            if now - self.last_speak_time > self.speak_timeout:
                self.state = DialogueState.IDLE
                clear_expressions()
            elif self.current_text:
                # 生成口型同步命令
                lipsync_data = generate_lipsync(self.current_text)
                commands.append(AnimationCommand(
                    type="lipsync",
                    data={
                        "text": self.current_text,
                        "frames": [
                            {"time": f.time, "viseme": f.viseme.name, "weight": f.weight}
                            for f in lipsync_data.frames
                        ],
                        "duration": lipsync_data.duration,
                    },
                    start_time=now,
                    duration=lipsync_data.duration,
                    priority=10,
                ))
                self.current_text = ""
        
        elif self.state == DialogueState.LISTENING:
            if now - self.last_listen_time > self.listen_timeout:
                self.state = DialogueState.IDLE
                clear_expressions()
        
        elif self.state == DialogueState.IDLE:
            if now - self.last_listen_time > self.idle_timeout:
                # 长时间空闲，添加自然眨眼
                commands.append(AnimationCommand(
                    type="blink",
                    data={},
                    start_time=now,
                    duration=0.2,
                    priority=1,
                ))
        
        return commands
    
    def get_state_info(self) -> Dict:
        """获取状态信息"""
        return {
            "state": self.state.value,
            "history_length": len(self.history),
            "last_event_time": self.history[-1].timestamp if self.history else 0,
            "current_emotion": self.history[-1].emotion if self.history else None,
        }
    
    def export_animation(self, output_dir: Path) -> Path:
        """导出动画数据到文件"""
        # 收集所有动画命令
        all_commands = []
        current_time = 0.0
        
        # 处理历史消息
        for event in self.history:
            if event.type == "assistant_message":
                lipsync_data = generate_lipsync(event.text)
                
                # 添加表情变化
                if event.emotion:
                    expression = self.emotion_analyzer.emotion_to_expression(event.emotion)
                    all_commands.append({
                        "type": "expression",
                        "expression": expression.name,
                        "intensity": event.confidence,
                        "start_time": current_time,
                        "duration": 0.3,
                    })
                
                # 添加口型同步
                all_commands.append({
                    "type": "lipsync",
                    "text": event.text,
                    "start_time": current_time,
                    "duration": lipsync_data.duration,
                    "frames": [
                        {"time": f.time + current_time, "viseme": f.viseme.name}
                        for f in lipsync_data.frames
                    ],
                })
                
                current_time += lipsync_data.duration + 0.5  # 添加停顿
        
        # 保存到文件
        output_file = output_dir / "dialogue_animation.json"
        output_file.write_text(
            json.dumps(all_commands, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
        
        return output_file


# 全局实例
_dialogue_tracker = DialogueTracker()


def process_dialogue(text: str, is_user: bool = False):
    """处理对话消息"""
    _dialogue_tracker.process_message(text, is_user)


def update_dialogue() -> List[AnimationCommand]:
    """更新对话状态"""
    return _dialogue_tracker.update()


def get_dialogue_state() -> Dict:
    """获取对话状态"""
    return _dialogue_tracker.get_state_info()


def export_dialogue_animation(output_dir: Union[str, Path]) -> Path:
    """导出对话动画"""
    return _dialogue_tracker.export_animation(Path(output_dir))