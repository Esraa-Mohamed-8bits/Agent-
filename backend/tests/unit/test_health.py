def test_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok" and body["app"] == "Neurova AI"


def test_readiness_degraded_without_credentials(client):
    body = client.get("/health/ready").json()
    assert body["status"] == "degraded"
    assert body["services"]["llm"] is False
    # Readiness must never leak secret values, only booleans.
    assert all(isinstance(v, bool) for v in body["services"].values())


def test_metrics_empty_initially(client):
    assert client.get("/metrics").json() == {"stages": {}}


def test_openapi_docs_available(client):
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/docs").status_code == 200


def test_serves_built_frontend_without_shadowing_api(make_client, tmp_path):
    from tests.fakes import ScriptedLLM

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>Neurova AI</title>")
    client = make_client(ScriptedLLM(), frontend_dist=str(dist))
    assert "Neurova AI" in client.get("/").text
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/api/v1/voices").status_code == 200
    # Regression: the catch-all UI mount must not swallow WebSocket connections.
    conv = client.post("/api/v1/conversations").json()
    with client.websocket_connect(f"/ws/conversations/{conv['id']}") as ws:
        assert ws.receive_json()["type"] == "ready"
