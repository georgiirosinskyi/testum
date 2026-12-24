import requests
import time
from conftest import custom_testum_server, get_page_data


def username_label(response):
    return get_page_data(response.text)["page"]["usernameLabel"]


def test_default_username_label():
    """Test that default username label is Ukrainian 'Ім'я користувача'."""
    with custom_testum_server() as (proc, port):
        time.sleep(1)  # Wait for static files to be generated
        response = requests.get(f"http://localhost:{port}/")

        assert response.status_code == 200
        assert username_label(response) == "Ім'я користувача"


def test_custom_username_label_english():
    """Test custom username label in English."""
    config = {"registration": {"username_label": "Student Name"}}

    with custom_testum_server(config=config) as (proc, port):
        time.sleep(1)  # Wait for static files to be generated
        response = requests.get(f"http://localhost:{port}/")

        assert response.status_code == 200
        assert username_label(response) == "Student Name"
        assert username_label(response) != "Ім'я користувача"


def test_custom_username_label_ukrainian():
    """Test custom username label with different Ukrainian text."""
    config = {"registration": {"username_label": "Логін учня"}}

    with custom_testum_server(config=config) as (proc, port):
        time.sleep(1)  # Wait for static files to be generated
        response = requests.get(f"http://localhost:{port}/")

        assert response.status_code == 200
        assert username_label(response) == "Логін учня"


def test_default_username_label_follows_language_en():
    """When language=en and username_label is not overridden, label is the English translation."""
    config = {"language": "en"}

    with custom_testum_server(config=config) as (proc, port):
        time.sleep(1)  # Wait for static files to be generated
        response = requests.get(f"http://localhost:{port}/")

        assert response.status_code == 200
        assert username_label(response) == "Username"
        assert username_label(response) != "Ім'я користувача"


def test_custom_username_label_overrides_language():
    """Explicit username_label wins over language-based default."""
    config = {"language": "en", "registration": {"username_label": "Логін учня"}}

    with custom_testum_server(config=config) as (proc, port):
        time.sleep(1)  # Wait for static files to be generated
        response = requests.get(f"http://localhost:{port}/")

        assert response.status_code == 200
        assert username_label(response) == "Логін учня"
        assert username_label(response) != "Username"
