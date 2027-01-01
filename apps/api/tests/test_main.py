from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_runtime_is_sandbox_only():
    body = client.get("/v1/system/status").json()
    assert body["trading_mode"] == "simulation"
    assert body["live_trading_available"] is False
    assert body["customer_deposits_available"] is False
    assert body["custody_operations_available"] is False


def test_jurisdiction_defaults_to_disabled():
    body = client.get("/v1/compliance/jurisdictions/GB").json()
    assert body["sandbox_feature_testing_enabled"] is False
    assert body["production_services_enabled"] is False


def test_jurisdiction_code_validation():
    assert client.get("/v1/compliance/jurisdictions/england").status_code == 422
