import json
import os
import platform
import sys
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[1]
OPENCLAW_CONFIG_PATH = Path.home() / ".openclaw" / "openclaw.json"


def _detect_blender_bin() -> str:
    env = os.environ.get("BLENDER_BIN", "").strip()
    if env:
        return env
    if platform.system() == "Windows":
        base = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Blender Foundation"
        if base.is_dir():
            for sub in sorted(base.iterdir(), reverse=True):
                exe = sub / "blender.exe"
                if exe.is_file():
                    return str(exe)
        return r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"
    return "/usr/bin/blender"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    llm_base_url: str = "https://api.deepseek.com"

    dashscope_api_key: str = ""

    @property
    def effective_llm_api_key(self) -> str:
        return self.llm_api_key or self.dashscope_api_key

    @property
    def effective_openclaw_gateway_token(self) -> str:
        if self.openclaw_gateway_token.strip():
            return self.openclaw_gateway_token.strip()
        if not OPENCLAW_CONFIG_PATH.is_file():
            return ""
        try:
            data = json.loads(OPENCLAW_CONFIG_PATH.read_text(encoding="utf-8"))
            token = data.get("gateway", {}).get("auth", {}).get("token")
            return token.strip() if isinstance(token, str) else ""
        except Exception:
            return ""

    file_service_host: str = ""
    file_server_auth: str = ""

    redis_url: str = "redis://localhost:6379/0"
    blender_bin: str = ""

    @property
    def resolved_blender_bin(self) -> str:
        return (self.blender_bin or "").strip() or _detect_blender_bin()
    assets_root: str = str(ROOT_DIR / "assets")
    work_root: str = str(ROOT_DIR / ".work")
    job_timeout_sec: int = 180

    run_worker_sync: bool = True

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173"

    schema_path: str = str(ROOT_DIR / "schema" / "scene_dsl.v1.json")

    # Avatar Studio
    studio_db_path: str = str(ROOT_DIR / ".work" / "studio.db")
    openclaw_gateway_url: str = "http://127.0.0.1:18789"
    openclaw_gateway_token: str = ""
    openclaw_model: str = "openclaw"
    openclaw_allow_llm_fallback: bool = False
    wechat_distill_root: str = str(ROOT_DIR / "蒸馏")
    wechat_distill_python: str = sys.executable
    default_head_glb_url: str = "/assets/head/sample_head.glb"
    tts_backend: str = "gpt_sovits"
    gpt_sovits_api_url: str = "http://127.0.0.1:9880"
    gpt_sovits_model_dir: str = r"D:\models\GPT-SoVITS"
    gpt_sovits_ffmpeg: str = ""
    gpt_sovits_default_prompt_text: str = "你好，这是一段我的参考录音。"
    gpt_sovits_prompt_lang: str = "zh"
    voice_profile_storage: str = str(ROOT_DIR / ".work" / "voice_profiles")
    voice_play_enabled_default: bool = True
    gpt_sovits_train_timeout_sec: int = 180
    gpt_sovits_train_poll_interval_sec: float = 2.0

    emoca_python: str = ""
    emoca_dir: str = ""
    emoca_assets_dir: str = str(ROOT_DIR / "third_party" / "emoca" / "assets")
    emoca_timeout_sec: int = 600
    emoca_model_stage: str = "auto"
    head_use_emoca_default: bool = True
    head_pipeline_prefer: str = "auto"
    head_rig_template_path: str = str(ROOT_DIR / "assets" / "head" / "rig_templates" / "head_rig_v1.blend")
    head_include_hair: bool = True
    head_use_hair_asset: bool = True  # 设置为 True 使用资产库头发，False 使用程序化头发
    head_hair_asset_id: str = "hair_long_01"  # 要使用的头发资产ID

    # Poly Haven CC0 资产库自动同步
    asset_auto_sync: bool = True
    asset_sync_interval_hours: int = 168
    asset_sync_max_count: int = 35
    asset_max_polycount: int = 120_000
    asset_max_package_mb: int = 12

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def sessions_dir(self) -> Path:
        return Path(self.work_root) / "sessions"

    @property
    def work_root_path(self) -> Path:
        p = Path(self.work_root)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def normalized_head_pipeline_prefer(self) -> str:
        prefer = (self.head_pipeline_prefer or "").strip().lower()
        if prefer in {"auto", "emoca", "bust"}:
            return prefer
        return "auto"

    @property
    def default_head_pipeline(self) -> str:
        if self.normalized_head_pipeline_prefer != "auto":
            return f"photo_head_{self.normalized_head_pipeline_prefer}"
        return "photo_head_emoca" if self.head_use_emoca_default else "photo_head_bust"


settings = Settings()
