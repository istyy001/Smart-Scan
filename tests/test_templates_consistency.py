import pytest
from fastapi.testclient import TestClient
from main import app
from app.auth import create_session_token, SESSION_COOKIE_NAME

client = TestClient(app)
token = create_session_token(1)
client.cookies.set(SESSION_COOKIE_NAME, token)


@pytest.mark.parametrize(
    "path,expected_title_snippet",
    [
        ("/", "Executive Command Center"),
        ("/entries", "All Sales Data Explorer"),
        ("/upload", "Upload Memo"),
        ("/reports/daily", "Daily Sales Report"),
        ("/reports/monthly", "Monthly Summary"),
        ("/reports/ledger", "Party Ledger"),
        ("/settings", "Settings"),
    ],
)
def test_all_authenticated_pages_render_consistently(path, expected_title_snippet):
    response = client.get(path)
    assert response.status_code == 200
    assert expected_title_snippet in response.text
    # Verify global design tokens and fonts are referenced
    assert "style.css" in response.text
    assert "Outfit" in response.text
    assert "Inter" in response.text


def test_login_page_renders_with_design_tokens():
    unauthed_client = TestClient(app)
    response = unauthed_client.get("/login")
    assert response.status_code == 200
    assert "Sign In" in response.text
    assert "style.css" in response.text
    assert "Outfit" in response.text
    assert "Inter" in response.text
