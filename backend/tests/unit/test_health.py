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
