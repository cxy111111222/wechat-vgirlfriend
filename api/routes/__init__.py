from api.routes.assets import router as assets_router
from api.routes.avatar import router as avatar_router
from api.routes.conversations import router as conversations_router
from api.routes.jobs import router as jobs_router
from api.routes.openclaw_hooks import router as openclaw_hooks_router
from api.routes.persona import router as persona_router
from api.routes.sessions import router as sessions_router
from api.routes.studio_messages import router as studio_messages_router
from api.routes.voice_profile import router as voice_profile_router

__all__ = [
    "assets_router",
    "avatar_router",
    "conversations_router",
    "jobs_router",
    "openclaw_hooks_router",
    "persona_router",
    "sessions_router",
    "studio_messages_router",
    "voice_profile_router",
]
