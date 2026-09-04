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
    # Verify lucide icon script is loaded
    assert "/static/js/lucide.min.js" in response.text


def test_login_page_renders_with_design_tokens():
    unauthed_client = TestClient(app)
    response = unauthed_client.get("/login")
    assert response.status_code == 200
    assert "Sign In" in response.text
    assert "style.css" in response.text
    assert "Outfit" in response.text
    assert "Inter" in response.text
    assert "/static/js/lucide.min.js" in response.text


def test_no_em_dashes_in_codebase():
    """Ensure no em-dash (\u2014) or &mdash; exists in templates, static, app, extension."""
    import os
    em_dash = "\u2014"
    mdash = "&mdash;"
    violations = []

    target_dirs = ["templates", "static", "app", "extension"]
    for d in target_dirs:
        for root, _, files in os.walk(d):
            for file in files:
                if file.endswith((".py", ".html", ".js", ".css", ".json")):
                    filepath = os.path.join(root, file)
                    with open(filepath, "r", encoding="utf-8") as f:
                        for line_no, line in enumerate(f, 1):
                            if em_dash in line or mdash in line:
                                violations.append(f"{filepath}:{line_no}: {line.strip()[:60]}")

    assert not violations, f"Em-dash or mdash found in codebase:\n" + "\n".join(violations)


def test_all_lucide_icons_valid():
    """Ensure all data-lucide icons in templates exist in static/js/lucide.min.js."""
    import re, os
    with open("static/js/lucide.min.js", "r", encoding="utf-8") as f:
        lucide_text = f.read()

    icon_names = set(re.findall(r'([A-Z][a-zA-Z0-9]+):[a-zA-Z0-9_$]+', lucide_text))
    icon_names.add("X")

    kebab_names = set()
    for name in icon_names:
        s1 = re.sub(r'(.)([A-Z][a-z]+)', r'\1-\2', name)
        kebab = re.sub(r'([a-z0-9])([A-Z])', r'\1-\2', s1).lower()
        kebab_names.add(kebab)
        num_kebab = re.sub(r'([a-zA-Z])([0-9])', r'\1-\2', kebab)
        kebab_names.add(num_kebab)

    icon_pattern = re.compile(r'data-lucide=[\'"]([^\'"]+)[\'"]')
    invalid_icons = []

    for root, _, files in os.walk("templates"):
        for file in files:
            if file.endswith(".html"):
                path = os.path.join(root, file)
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                    matches = icon_pattern.findall(content)
                    for icon in matches:
                        pascal = "".join(word.capitalize() for word in icon.split("-"))
                        if pascal not in icon_names and icon not in kebab_names and icon != "x":
                            invalid_icons.append((icon, path))

    assert not invalid_icons, f"Invalid Lucide icons found:\n{invalid_icons}"

