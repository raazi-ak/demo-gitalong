import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_root():
    response = client.get("/")
    assert response.status_code == 200
    assert "GitAlong backend running" in response.json()["message"]

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

def test_recommend_repos_no_user():
    """Test recommendation endpoint with non-existent user."""
    response = client.get("/api/recommend/repos?user_id=999")
    assert response.status_code == 404

def test_recommend_collaborators_no_user():
    """Test collaborator recommendation endpoint with non-existent user."""
    response = client.get("/api/recommend/collaborators?user_id=999")
    assert response.status_code == 404
