from contextlib import asynccontextmanager

import fastapi
from fastapi import Request
from redis.asyncio import Redis

from src.config import config
from src.db import create_db
from src.models.favorites.router import router as favorites_router
from src.models.history.router import router as history_router
from src.models.movies.router import app as movie_app
from src.models.users.get_user import get_admin
from src.models.users.router import app as user_app
from src.models.users.router import auth_router
from src.monitoring import request_monitor


@asynccontextmanager
async def lifespan(app):
    url = config.monitoring_config.REDIS_URL
    app.state.redis = Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2) if url else None
    try:
        yield
    finally:
        if app.state.redis is not None:
            await app.state.redis.aclose()


app = fastapi.FastAPI(title="Cinema API", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(user_app)
app.include_router(movie_app)
app.include_router(favorites_router)
app.include_router(history_router)


@app.middleware("http")
async def monitor_requests(request: Request, call_next):
    return await request_monitor.process(
        request, call_next, config.monitoring_config
    )


@app.get("/echo")
async def echo():
    return True


@app.post("/create/db", dependencies=[fastapi.Depends(get_admin)])
async def create_db_action():
    await create_db()
    return True


@app.get("/request-stats", dependencies=[fastapi.Depends(get_admin)])
async def get_request_stats():
    return request_monitor.get_stats()

