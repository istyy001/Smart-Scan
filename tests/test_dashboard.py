import pytest
from fastapi.testclient import TestClient
from main import app
from app.auth import create_session_token, SESSION_COOKIE_NAME

client = TestClient(app)
token = create_session_token(1)
client.cookies.set(SESSION_COOKIE_NAME, token)


def test_dashboard_authenticated_render():
    response = client.get("/")
    assert response.status_code == 200
    assert "Executive Command Center" in response.text or "HAB Auto Bricks" in response.text
    assert "workflow-grid" in response.text
    assert "Recent Dispatches" in response.text


def test_dashboard_unauthenticated_redirect():
    unauthed_client = TestClient(app)
    response = unauthed_client.get("/", follow_redirects=False)
    assert response.status_code in (302, 303, 307)
    assert response.headers["location"].startswith("/login")
