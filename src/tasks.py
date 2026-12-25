import asyncio

from celery import Celery
from sqlalchemy import delete, func
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from src.config import config
from src.models.sessions import UserSession

celery_app = Celery("cinema", broker=config.monitoring_config.REDIS_URL)
celery_app.conf.beat_schedule = {
    "cleanup-expired-sessions": {
        "task": "cinema.cleanup_sessions",
        "schedule": 3600,
    }
}


async def delete_expired_sessions(engine):
    statement = delete(UserSession).where(UserSession.expires_at <= func.now())
    async with engine.begin() as connection:
        result = await connection.execute(statement)
        return result.rowcount


@celery_app.task(name="cinema.cleanup_sessions")
def cleanup_sessions():
    engine = create_async_engine(config.db_config.DATABASE_URL, poolclass=NullPool)
    return asyncio.run(delete_expired_sessions(engine))
