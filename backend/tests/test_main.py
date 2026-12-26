
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_root_endpoint():
    response = client.get("/")

    assert response.status_code == 200

    data = response.json()

    assert data["message"] == "Welcome to EduScholar AI API"
    assert data["status"] == "running"
    assert data["version"] == "1.0.0"
    assert data["environment"] == "development"


def test_health_endpoint():
    response = client.get("/api/v1/health")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "healthy"
    assert data["application"] == "EduScholar AI"
    assert data["database"] == "connected"


def test_invalid_endpoint():
    response = client.get("/invalid-endpoint")

    assert response.status_code == 404
