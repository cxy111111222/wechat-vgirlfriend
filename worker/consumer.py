"""Run RQ worker: rq worker blender --url $REDIS_URL"""

from __future__ import annotations

from redis import Redis
from rq import Worker

from api.config import settings

if __name__ == "__main__":
    conn = Redis.from_url(settings.redis_url)
    worker = Worker(["blender"], connection=conn)
    worker.work(with_scheduler=False)
