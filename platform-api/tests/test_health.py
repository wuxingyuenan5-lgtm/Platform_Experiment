from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["service"] == "platform-api"


def test_monitor_inventory_is_used_by_the_running_route(monkeypatch):
    from app import monitor_health

    monkeypatch.setattr(monitor_health, "_states", {})
    monkeypatch.setitem(monitor_health.MONITORS, "testMonitor", ("test_monitor", 30))
    monitor_health.begin("test_monitor")
    monitor_health.finish("test_monitor", "fixture_failure")
    status = client.get("/health/monitors").json()
    assert set(monitor_health.MONITORS) <= status.keys()
    assert status["testMonitor"]["status"] == "degraded"
    assert status["testMonitor"]["deadlineSeconds"] == 30
    monitor_health.finish("test_monitor")
    assert client.get("/health/monitors").json()["testMonitor"]["status"] == "healthy"
