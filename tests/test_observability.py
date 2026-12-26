import json


def test_metrics_use_the_route_template(client):
    client.get("/services/12345/checks")
    body = client.get("/metrics").text
    assert 'http_requests_total{method="GET",path="/services/{service_id}/checks",status="404"}' in body
    assert "http_request_duration_seconds_bucket" in body
    assert "12345" not in body


def test_log_is_json_and_matches_the_trace(client, caplog):
    response = client.get("/services")
    entry = json.loads(caplog.messages[-1])
    assert (entry["method"], entry["path"], entry["status"]) == ("GET", "/services", 200)
    assert entry["trace_id"] == response.headers["X-Trace-Id"]
    assert int(entry["trace_id"], 16) != 0


def test_unexpected_error_is_logged_and_hidden(client, service, caplog, monkeypatch):
    def crash(url):
        raise RuntimeError("secret detail")

    monkeypatch.setattr("app.main.probe", crash)
    response = client.post("/checks")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    entry = json.loads(caplog.messages[-1])
    assert entry["level"] == "ERROR"
    assert "secret detail" in entry["error"]


def test_security_headers_are_set(client):
    headers = client.get("/health").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Cross-Origin-Resource-Policy"] == "same-origin"
