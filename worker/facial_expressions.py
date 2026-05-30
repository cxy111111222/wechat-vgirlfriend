"""面部表情模块 - 管理表情动画和形变键"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, List, Optional, Tuple


class ExpressionType(Enum):
    """表情类型枚举"""
    NEUTRAL = "neutral"      # 中性/平静
    HAPPY = "happy"          # 开心
    SAD = "sad"              # 悲伤
    ANGRY = "angry"          # 愤怒
    SURPRISED = "surprised"  # 惊讶
    FEAR = "fear"            # 恐惧
    DISGUST = "disgust"      # 厌恶
    CONTEMPT = "contempt"    # 轻蔑
    SMILE = "smile"          # 微笑
    FROWN = "frown"          # 皱眉
    BLINK = "blink"          # 眨眼


@dataclass
class ExpressionShape:
    """表情形状配置"""
    name: str
    type: ExpressionType
    # 形状键权重映射
    shape_keys: Dict[str, float]
    duration: float = 0.3  # 过渡时间（秒）
    hold_duration: float = 0.5  # 保持时间（秒）


# 预设表情配置
EXPRESSION_PRESETS: Dict[ExpressionType, ExpressionShape] = {
    ExpressionType.NEUTRAL: ExpressionShape(
        name="Neutral",
        type=ExpressionType.NEUTRAL,
        shape_keys={
            "jaw_open": 0.0,
            "blink": 0.0,
            "mouth_smile": 0.0,
            "mouth_frown": 0.0,
            "brow_up": 0.0,
            "brow_down": 0.0,
            "eye_squint": 0.0,
            "cheek_puff": 0.0,
        },
        duration=0.5,
    ),
    ExpressionType.HAPPY: ExpressionShape(
        name="Happy",
        type=ExpressionType.HAPPY,
        shape_keys={
            "jaw_open": 0.2,
            "mouth_smile": 0.8,
            "brow_up": 0.3,
            "eye_squint": 0.4,
        },
        duration=0.3,
        hold_duration=1.0,
    ),
    ExpressionType.SAD: ExpressionShape(
        name="Sad",
        type=ExpressionType.SAD,
        shape_keys={
            "jaw_open": 0.1,
            "mouth_frown": 0.7,
            "brow_down": 0.5,
            "cheek_puff": 0.3,
        },
        duration=0.4,
        hold_duration=1.5,
    ),
    ExpressionType.ANGRY: ExpressionShape(
        name="Angry",
        type=ExpressionType.ANGRY,
        shape_keys={
            "jaw_open": 0.3,
            "mouth_frown": 0.8,
            "brow_down": 0.8,
            "eye_squint": 0.6,
        },
        duration=0.3,
        hold_duration=0.8,
    ),
    ExpressionType.SURPRISED: ExpressionShape(
        name="Surprised",
        type=ExpressionType.SURPRISED,
        shape_keys={
            "jaw_open": 0.9,
            "brow_up": 0.9,
            "eye_squint": -0.3,  # 眼睛睁大
        },
        duration=0.2,
        hold_duration=0.6,
    ),
    ExpressionType.FEAR: ExpressionShape(
        name="Fear",
        type=ExpressionType.FEAR,
        shape_keys={
            "jaw_open": 0.7,
            "brow_up": 0.7,
            "eye_squint": -0.2,
            "cheek_puff": 0.5,
        },
        duration=0.3,
        hold_duration=0.8,
    ),
    ExpressionType.DISGUST: ExpressionShape(
        name="Disgust",
        type=ExpressionType.DISGUST,
        shape_keys={
            "jaw_open": 0.1,
            "mouth_frown": 0.4,
            "brow_down": 0.3,
            "cheek_puff": 0.6,
        },
        duration=0.3,
        hold_duration=0.7,
    ),
    ExpressionType.SMILE: ExpressionShape(
        name="Smile",
        type=ExpressionType.SMILE,
        shape_keys={
            "mouth_smile": 0.6,
            "eye_squint": 0.3,
        },
        duration=0.25,
        hold_duration=0.8,
    ),
    ExpressionType.FROWN: ExpressionShape(
        name="Frown",
        type=ExpressionType.FROWN,
        shape_keys={
            "mouth_frown": 0.5,
            "brow_down": 0.4,
        },
        duration=0.3,
        hold_duration=0.6,
    ),
    ExpressionType.BLINK: ExpressionShape(
        name="Blink",
        type=ExpressionType.BLINK,
        shape_keys={
            "blink": 1.0,
        },
        duration=0.08,
        hold_duration=0.05,
    ),
}


@dataclass
class ExpressionFrame:
    """表情帧"""
    time: float
    expression: ExpressionType
    intensity: float = 1.0
    blend_mode: str = "normal"  # normal, additive, multiply


class ExpressionManager:
    """表情管理器"""
    
    def __init__(self):
        self.current_expression = ExpressionType.NEUTRAL
        self.expression_stack: List[Tuple[ExpressionType, float]] = []
        self.blink_interval = 4.0  # 平均眨眼间隔（秒）
        self.last_blink_time = 0.0
    
    def set_expression(self, expression: ExpressionType, intensity: float = 1.0):
        """设置当前表情"""
        self.current_expression = expression
        self.expression_stack = [(expression, intensity)]
    
    def add_expression(self, expression: ExpressionType, intensity: float = 0.5):
        """叠加表情"""
        self.expression_stack.append((expression, intensity))
    
    def clear_expressions(self):
        """清除所有表情，返回中性状态"""
        self.expression_stack = []
        self.current_expression = ExpressionType.NEUTRAL
    
    def get_current_shape_keys(self) -> Dict[str, float]:
        """获取当前合成的形状键权重"""
        result: Dict[str, float] = {}
        
        # 基础中性表情
        neutral = EXPRESSION_PRESETS[ExpressionType.NEUTRAL]
        for key, value in neutral.shape_keys.items():
            result[key] = value
        
        # 叠加其他表情
        for expr_type, intensity in self.expression_stack:
            preset = EXPRESSION_PRESETS.get(expr_type)
            if preset:
                for key, value in preset.shape_keys.items():
                    if key in result:
                        result[key] += value * intensity
                    else:
                        result[key] = value * intensity
        
        # 限制权重范围
        for key in result:
            result[key] = max(-1.0, min(1.0, result[key]))
        
        return result
    
    def generate_expression_sequence(self, duration: float, fps: int = 30) -> List[ExpressionFrame]:
        """生成表情动画序列"""
        frames: List[ExpressionFrame] = []
        num_frames = int(duration * fps)
        
        for i in range(num_frames):
            time = i / fps
            
            # 自动眨眼
            if time - self.last_blink_time > self.blink_interval:
                # 随机决定是否眨眼
                import random
                if random.random() < 0.3:
                    # 添加眨眼帧
                    blink_duration = 0.15
                    for j in range(int(blink_duration * fps)):
                        blink_time = time + j / fps
                        t = j / (blink_duration * fps)
                        if t < 0.33:
                            intensity = t / 0.33
                        elif t < 0.66:
                            intensity = 1.0
                        else:
                            intensity = 1.0 - (t - 0.66) / 0.34
                        frames.append(ExpressionFrame(
                            time=blink_time,
                            expression=ExpressionType.BLINK,
                            intensity=intensity
                        ))
                    self.last_blink_time = time + blink_duration
            
            # 添加当前表情
            frames.append(ExpressionFrame(
                time=time,
                expression=self.current_expression,
                intensity=1.0
            ))
        
        return frames
    
    def export_to_blender_script(self, duration: float, fps: int = 30) -> str:
        """导出为 Blender 形状键动画脚本"""
        frames = self.generate_expression_sequence(duration, fps)
        
        script_lines = [
            "import bpy",
            "",
            "# Facial expression animation",
            "scene = bpy.context.scene",
            "scene.frame_start = 1",
            f"scene.frame_end = {int(duration * fps) + 1}",
            "scene.render.fps = 30",
            "",
            "head = bpy.data.objects.get('AvatarHead')",
            "if not head or head.type != 'MESH':",
            "    raise Exception('AvatarHead not found')",
            "",
            "# Ensure shape keys exist",
            "if not head.data.shape_keys:",
            "    head.shape_key_add(name='Basis')",
            "",
            "shape_keys = head.data.shape_keys",
            "",
            "# Define expression shape keys",
            "required_keys = ['jaw_open', 'blink', 'mouth_smile', 'mouth_frown', 'brow_up', 'brow_down', 'eye_squint', 'cheek_puff']",
            "for key_name in required_keys:",
            "    if key_name not in shape_keys.key_blocks:",
            "        head.shape_key_add(name=key_name)",
            "",
        ]
        
        # 添加关键帧
        for frame in frames:
            frame_num = int(frame.time * fps) + 1
            shape_keys = EXPRESSION_PRESETS.get(frame.expression)
            
            if shape_keys:
                for key_name, weight in shape_keys.shape_keys.items():
                    weight *= frame.intensity
                    script_lines.extend([
                        f"# Frame {frame_num}: {frame.expression.name}",
                        f"shape_keys.key_blocks['{key_name}'].value = {weight}",
                        f"shape_keys.key_blocks['{key_name}'].keyframe_insert('value', frame={frame_num})",
                    ])
        
        script_lines.append("\nprint('Expression animation applied successfully')")
        
        return '\n'.join(script_lines)


# 全局实例
_expression_manager = ExpressionManager()


def set_expression(expression: ExpressionType, intensity: float = 1.0):
    """设置表情"""
    _expression_manager.set_expression(expression, intensity)


def add_expression(expression: ExpressionType, intensity: float = 0.5):
    """叠加表情"""
    _expression_manager.add_expression(expression, intensity)


def clear_expressions():
    """清除表情"""
    _expression_manager.clear_expressions()


def generate_expression_animation(duration: float, fps: int = 30) -> str:
    """生成表情动画脚本"""
    return _expression_manager.export_to_blender_script(duration, fps)