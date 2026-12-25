import logging
import time
from collections import Counter, defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError

from src.config import MonitoringConfig

logger = logging.getLogger("cinema.requests")
logger.setLevel(logging.INFO)
if not logger.hasHandlers():
    logger.addHandler(logging.StreamHandler())

LOGIN_COUNTER = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return count
"""


class RequestMonitor:
    def __init__(self):
        self.stats = Counter()
        self.request_times = defaultdict(deque)
        self.last_cleanup = 0

    def reset(self):
        self.stats.clear()
        self.request_times.clear()

    def get_stats(self):
        return dict(self.stats)

    async def process(self, request: Request, call_next, settings: MonitoringConfig):
        started_at = time.perf_counter()
        ip_address = request.client.host if request.client else "unknown"
        code = 500
        try:
            response = await self.check_request(request, call_next, settings, ip_address)
            code = response.status_code
            return response
        finally:
            duration_ms = (time.perf_counter() - started_at) * 1000
            route = request.scope.get("route")
            path = getattr(route, "path", "<unmatched>")
            self.stats["total"] += 1
            self.stats[f"{request.method} {path}"] += 1
            self.stats[f"status_{code}"] += 1
            logger.log(
                logging.ERROR if code >= 500 else logging.INFO,
                "%s %s status=%s duration_ms=%.2f ip=%s",
                request.method, request.scope["path"].encode("unicode_escape").decode("ascii"),
                code, duration_ms, ip_address,
            )

    async def check_request(self, request, call_next, settings, ip_address):
        if settings.MAINTENANCE_MODE:
            return JSONResponse(
                status_code=503, content={"detail": "Service is under maintenance"}
            )
        if ip_address in settings.BLOCKED_IPS:
            return JSONResponse(
                status_code=403, content={"detail": "IP address is blocked"}
            )
        if self.is_rate_limited(ip_address, settings):
            return JSONResponse(
                status_code=429, content={"detail": "Too many requests"}
            )
        if request.method == "POST" and request.scope["path"] in ("/auth/login", "/users/login"):
            redis = request.app.state.redis
            if redis is not None:
                try:
                    count = await redis.eval(
                        LOGIN_COUNTER, 1, f"cinema:login:{ip_address}", settings.LOGIN_WINDOW_SECONDS
                    )
                except RedisError:
                    return JSONResponse(status_code=503, content={"detail": "Login unavailable"})
                if count > settings.LOGIN_LIMIT:
                    return JSONResponse(status_code=429, content={"detail": "Too many login attempts"})
        return await call_next(request)

    def is_rate_limited(self, ip_address: str, settings: MonitoringConfig):
        if settings.RATE_LIMIT_REQUESTS == 0:
            return False

        now = time.monotonic()
        if now - self.last_cleanup >= settings.RATE_LIMIT_SECONDS:
            for ip, times in list(self.request_times.items()):
                if now - times[-1] >= settings.RATE_LIMIT_SECONDS:
                    del self.request_times[ip]
            self.last_cleanup = now
        request_times = self.request_times[ip_address]
        while request_times and now - request_times[0] >= settings.RATE_LIMIT_SECONDS:
            request_times.popleft()

        if len(request_times) >= settings.RATE_LIMIT_REQUESTS:
            return True

        request_times.append(now)
        return False


request_monitor = RequestMonitor()
