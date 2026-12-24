import pytest
import requests
import csv
import os
import time
from conftest import custom_webquiz_server, latest_run_dir


def test_registration_with_no_fields():
    """Test registration works without any additional fields (backward compatibility)"""
    config = {"registration": {"fields": []}}

    with custom_webquiz_server(config=config) as (proc, port):
        base_url = f"http://localhost:{port}"

        # Register user without additional fields
        response = requests.post(f"{base_url}/api/register", json={"username": "testuser"})
        assert response.status_code == 200
        data = response.json()
        assert "user_id" in data
        assert data["username"] == "testuser"


def test_registration_with_single_field():
    """Test registration with one additional field"""
    config = {"registration": {"fields": ["Grade"]}}

    with custom_webquiz_server(config=config) as (proc, port):
        base_url = f"http://localhost:{port}"

        # Register user with grade field
        response = requests.post(f"{base_url}/api/register", json={"username": "student1", "grade": "10"})
        assert response.status_code == 200
        data = response.json()
        assert "user_id" in data
        assert data["username"] == "student1"


def test_registration_with_multiple_fields():
    """Test registration with multiple additional fields"""
    config = {"registration": {"fields": ["Grade", "School"]}}

    with custom_webquiz_server(config=config) as (proc, port):
        base_url = f"http://localhost:{port}"

        # Register user with both fields
        response = requests.post(
            f"{base_url}/api/register", json={"username": "student2", "grade": "11", "school": "Central HS"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "user_id" in data


def test_registration_field_validation():
    """Test missing required registration fields"""
    config = {"registration": {"fields": ["Grade", "School"]}}

    with custom_webquiz_server(config=config) as (proc, port):
        base_url = f"http://localhost:{port}"

        # Missing grade field
        response = requests.post(f"{base_url}/api/register", json={"username": "student3", "school": "Test School"})
        assert response.status_code == 400
        assert "error" in response.json()

        # Missing school field
        response = requests.post(f"{base_url}/api/register", json={"username": "student3", "grade": "9"})
        assert response.status_code == 400
        assert "error" in response.json()


def test_csv_files_share_the_run_folder(temp_dir):
    """The answers and users CSV files of a run are in its archive folder"""
    config = {"registration": {"fields": ["Grade"]}}

    with custom_webquiz_server(config=config) as (proc, port):
        base_url = f"http://localhost:{port}"

        reg_response = requests.post(f"{base_url}/api/register", json={"username": "pairtest", "grade": "10"})
        assert reg_response.status_code == 200
        user_id = reg_response.json()["user_id"]
        requests.post(
            f"{base_url}/api/submit-answer", json={"user_id": user_id, "question_id": 1, "selected_answer": 1}
        )

        # Wait for periodic CSV flush (runs every 5 seconds)
        time.sleep(6)

        run = latest_run_dir(port)
        assert os.path.basename(run).endswith("-test_quiz")
        assert os.path.isfile(os.path.join(run, "users.csv"))
        assert os.path.isfile(os.path.join(run, "answers.csv"))


def test_user_id_format():
    """Test that user_id is a long random hex string (it cannot be guessed)"""
    with custom_webquiz_server() as (proc, port):
        base_url = f"http://localhost:{port}"

        # Register user
        response = requests.post(f"{base_url}/api/register", json={"username": "formattest"})
        assert response.status_code == 200
        user_id = response.json()["user_id"]

        assert len(user_id) == 32
        int(user_id, 16)


def test_user_id_uniqueness():
    """Test that user_ids are unique"""
    with custom_webquiz_server() as (proc, port):
        base_url = f"http://localhost:{port}"

        user_ids = set()

        # Register multiple users
        for i in range(10):
            response = requests.post(f"{base_url}/api/register", json={"username": f"user{i}"})
            assert response.status_code == 200
            user_id = response.json()["user_id"]
            assert user_id not in user_ids, f"Duplicate user_id: {user_id}"
            user_ids.add(user_id)

        assert len(user_ids) == 10


def test_registration_with_cyrillic_field_labels(temp_dir):
    """Test registration with Cyrillic field labels"""
    config = {"registration": {"fields": ["Клас", "Школа"]}}

    with custom_webquiz_server(config=config) as (proc, port):
        base_url = f"http://localhost:{port}"

        # Register user with Cyrillic fields
        response = requests.post(
            f"{base_url}/api/register", json={"username": "ukrainian_student", "клас": "8", "школа": "Гімназія №5"}
        )
        assert response.status_code == 200

        # Wait for periodic CSV flush (runs every 5 seconds)
        time.sleep(6)

        # Read user CSV
        user_csv_files = [os.path.join(latest_run_dir(port), "users.csv")]

        # Users CSV keeps field labels as headers and identifies users by name
        with open(user_csv_files[0], "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames
            assert "Клас" in headers
            assert "Школа" in headers

            rows = list(reader)
            assert len(rows) >= 1
            user_row = [r for r in rows if r["ПІБ"] == "ukrainian_student"][0]
            assert user_row["Клас"] == "8"
            assert user_row["Школа"] == "Гімназія №5"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
