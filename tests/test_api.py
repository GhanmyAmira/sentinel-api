import httpx
import pytest

from app.main import probe


def set_status(monkeypatch, up):
    monkeypatch.setattr("app.main.probe", lambda url: (up, 12.5))


def test_health_and_ready(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json() == {"status": "ready"}


def test_add_and_list_service(client, service):
    assert service["name"] == "demo"
    assert client.get("/services").json() == [service]


def test_duplicate_name_is_rejected(client, service):
    response = client.post("/services", json={"name": "demo", "url": "http://other.test"})
    assert response.status_code == 409


@pytest.mark.parametrize("body", [{"name": "", "url": "http://a.test"}, {"name": "a", "url": "nope"}, {"name": "a"}])
def test_invalid_service_is_rejected(client, body):
    assert client.post("/services", json=body).status_code == 422


@pytest.mark.parametrize("method,path", [("POST", "/services"), ("DELETE", "/services/1"), ("POST", "/checks")])
@pytest.mark.parametrize("key", ["", "wrong"])
def test_writes_need_a_valid_key(client, method, path, key):
    response = client.request(method, path, headers={"X-API-Key": key}, json={"name": "a", "url": "http://a.test"})
    assert response.status_code == 401


def test_unknown_service_returns_404(client):
    assert client.get("/services/999/checks").status_code == 404
    assert client.delete("/services/999").status_code == 404


def test_incident_opens_once_then_resolves(client, service, monkeypatch):
    set_status(monkeypatch, up=False)
    client.post("/checks")
    client.post("/checks")
    incidents = client.get("/incidents").json()
    assert len(incidents) == 1
    assert incidents[0]["resolved_at"] is None

    set_status(monkeypatch, up=True)
    client.post("/checks")
    incidents = client.get("/incidents").json()
    assert len(incidents) == 1
    assert incidents[0]["resolved_at"] is not None


def test_history_is_newest_first(client, service, monkeypatch):
    for up in (True, False):
        set_status(monkeypatch, up)
        client.post("/checks")
    history = client.get(f"/services/{service['id']}/checks").json()
    assert [check["up"] for check in history] == [False, True]


def test_delete_removes_history_and_incidents(client, service, monkeypatch):
    set_status(monkeypatch, up=False)
    client.post("/checks")
    assert client.delete(f"/services/{service['id']}").status_code == 204
    assert client.get("/services").json() == []
    assert client.get("/incidents").json() == []


@pytest.mark.parametrize("status,expected", [(200, True), (404, False), (500, False)])
def test_probe_reads_the_status_code(monkeypatch, status, expected):
    monkeypatch.setattr("app.main.httpx.get", lambda url, timeout: httpx.Response(status))
    assert probe("http://demo.test")[0] is expected


def test_probe_reports_a_network_error_as_down(monkeypatch):
    def fail(url, timeout):
        raise httpx.ConnectTimeout("too slow")

    monkeypatch.setattr("app.main.httpx.get", fail)
    assert probe("http://demo.test")[0] is False