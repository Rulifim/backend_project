import logging

import pytest

from src.config import config
from src.monitoring import request_monitor


@pytest.fixture(autouse=True)
def reset_monitoring():
    settings = config.monitoring_config
    original_values = (
        settings.MAINTENANCE_MODE,
        settings.BLOCKED_IPS,
        settings.RATE_LIMIT_REQUESTS,
        settings.RATE_LIMIT_SECONDS,
    )
    request_monitor.reset()
    yield
    (
        settings.MAINTENANCE_MODE,
        settings.BLOCKED_IPS,
        settings.RATE_LIMIT_REQUESTS,
        settings.RATE_LIMIT_SECONDS,
    ) = original_values
    request_monitor.reset()


def test_request_is_logged_and_counted(client, caplog):
    caplog.set_level(logging.INFO, logger="cinema.requests")

    response = client.get("/echo")

    assert response.status_code == 200
    assert "GET /echo status=200" in caplog.text
    assert request_monitor.get_stats()["GET /echo"] == 1


def test_maintenance_mode_blocks_requests(client):
    config.monitoring_config.MAINTENANCE_MODE = True

    response = client.get("/echo")

    assert response.status_code == 503
    assert response.json()["detail"] == "Service is under maintenance"


def test_blocked_ip_and_rate_limit(client):
    config.monitoring_config.BLOCKED_IPS = ["testclient"]
    assert client.get("/echo").status_code == 403

    config.monitoring_config.BLOCKED_IPS = []
    config.monitoring_config.RATE_LIMIT_REQUESTS = 1
    assert client.get("/echo").status_code == 200
    assert client.get("/echo").status_code == 429


def test_stats_require_admin_and_group_movie_ids(client, monkeypatch):
    from test_auth import register

    token = register(client).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/request-stats", headers=headers).status_code == 403
    for movie_id in (101, 102):
        assert client.get(f"/movies/{movie_id}").status_code == 404
    monkeypatch.setattr(config.auth_config, "ADMIN_USER_IDS", [1])
    stats = client.get("/request-stats", headers=headers).json()
    assert stats["GET /movies/{movie_id}"] == 2
    assert stats["status_404"] == 2
