import requests
import yaml
import json
import time
import websocket

from conftest import custom_webquiz_server, get_admin_session

# Test POST /api/register modifications (4 tests)


def test_register_with_approve_disabled():
    """Test registration with approve disabled - should auto-approve and start timing"""
    config = {"registration": {"approve": False}}  # Approval disabled

    with custom_webquiz_server(config=config) as (proc, port):
        response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})

        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "TestUser"
        assert "user_id" in data
        assert data.get("requires_approval") is False
        assert data.get("approved") is True


def test_register_with_approve_enabled():
    """Test registration with approve enabled - should NOT auto-approve"""
    config = {"registration": {"approve": True}}  # Approval required

    with custom_webquiz_server(config=config) as (proc, port):
        response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})

        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "TestUser"
        assert "user_id" in data
        assert data["requires_approval"] is True
        assert data["approved"] is False


def test_register_with_approve_enabled_and_custom_fields():
    """Test registration with approval and custom registration fields"""
    config = {"registration": {"approve": True, "fields": ["Grade", "School"]}}

    with custom_webquiz_server(config=config) as (proc, port):
        response = requests.post(
            f"http://localhost:{port}/api/register",
            json={"username": "TestUser", "grade": "10", "school": "Central HS"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "TestUser"
        assert data["requires_approval"] is True
        assert data["approved"] is False


def test_register_broadcasts_to_admin_websocket():
    """Test that registration broadcasts to admin WebSocket when approval required"""
    # This test is simplified - full WebSocket testing would require more setup
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        # Register user
        response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})

        assert response.status_code == 200
        # WebSocket broadcast verification would require connecting to ws://localhost:{port}/ws/admin
        # For now, just verify registration succeeded
        assert response.json()["approved"] is False


# Test GET /api/verify-user/{user_id} modifications (3 tests)


def test_verify_user_not_approved():
    """Test verify_user returns waiting status for unapproved user"""
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        # Register user
        reg_response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})
        user_id = reg_response.json()["user_id"]

        # Verify user status
        response = requests.get(f"http://localhost:{port}/api/verify-user/{user_id}")

        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert data["approved"] is False
        assert data["requires_approval"] is True
        assert "user_data" in data


def test_verify_user_approved():
    """Test verify_user returns approved status after approval"""
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        cookies = get_admin_session(port)

        # Register user
        reg_response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})
        user_id = reg_response.json()["user_id"]

        # Approve user
        approve_response = requests.put(
            f"http://localhost:{port}/api/admin/approve-user", cookies=cookies, json={"user_id": user_id}
        )
        assert approve_response.status_code == 200

        # Verify user status
        response = requests.get(f"http://localhost:{port}/api/verify-user/{user_id}")

        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert data["approved"] is True


def test_verify_user_approved_after_approval():
    """Test state changes correctly after approval"""
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        cookies = get_admin_session(port)

        # Register user
        reg_response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})
        user_id = reg_response.json()["user_id"]

        # Check unapproved state
        verify1 = requests.get(f"http://localhost:{port}/api/verify-user/{user_id}")
        assert verify1.json()["approved"] is False

        # Approve user
        requests.put(f"http://localhost:{port}/api/admin/approve-user", cookies=cookies, json={"user_id": user_id})

        # Check approved state
        verify2 = requests.get(f"http://localhost:{port}/api/verify-user/{user_id}")
        assert verify2.json()["approved"] is True


# Test PUT /api/update-registration (6 tests)


def test_update_registration_while_waiting():
    """Test updating registration data before approval"""
    config = {"registration": {"approve": True, "fields": ["Grade"]}}

    with custom_webquiz_server(config=config) as (proc, port):
        # Register user
        reg_response = requests.post(
            f"http://localhost:{port}/api/register", json={"username": "OldName", "grade": "9"}
        )
        user_id = reg_response.json()["user_id"]

        # Update registration
        response = requests.put(
            f"http://localhost:{port}/api/update-registration",
            json={"user_id": user_id, "username": "NewName", "grade": "10"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["user_data"]["username"] == "NewName"
        assert data["user_data"]["grade"] == "10"


def test_update_registration_rejects_empty_values():
    """An empty name or field is an error and keeps the old data; a missing key keeps its value"""
    config = {"registration": {"approve": True, "fields": ["Grade"]}}

    with custom_webquiz_server(config=config) as (proc, port):
        user_id = requests.post(f"http://localhost:{port}/api/register", json={"username": "Ann", "grade": "9"}).json()[
            "user_id"
        ]
        url = f"http://localhost:{port}/api/update-registration"

        response = requests.put(url, json={"user_id": user_id, "username": "Ann", "grade": " "})
        assert response.status_code == 400
        assert "Grade" in response.json()["error"]

        response = requests.put(url, json={"user_id": user_id, "username": "  ", "grade": "10"})
        assert response.status_code == 400

        user_data = requests.get(f"http://localhost:{port}/api/verify-user/{user_id}").json()["user_data"]
        assert user_data["username"] == "Ann"
        assert user_data["grade"] == "9"

        response = requests.put(url, json={"user_id": user_id, "grade": "10"})
        assert response.status_code == 200
        assert response.json()["user_data"]["username"] == "Ann"
        assert response.json()["user_data"]["grade"] == "10"


def test_update_registration_after_approval():
    """Test that update is rejected after user is approved"""
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        cookies = get_admin_session(port)

        # Register user
        reg_response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})
        user_id = reg_response.json()["user_id"]

        # Approve user
        requests.put(f"http://localhost:{port}/api/admin/approve-user", cookies=cookies, json={"user_id": user_id})

        # Try to update registration after approval
        response = requests.put(
            f"http://localhost:{port}/api/update-registration", json={"user_id": user_id, "username": "NewName"}
        )

        assert response.status_code == 400
        data = response.json()
        assert "Після підтвердження дані реєстрації змінити не можна" in data["error"]


def test_update_registration_invalid_user():
    """Test update registration with non-existent user"""
    with custom_webquiz_server() as (proc, port):
        response = requests.put(
            f"http://localhost:{port}/api/update-registration", json={"user_id": "999999", "username": "TestUser"}
        )

        assert response.status_code == 404
        assert "Користувача не знайдено" in response.json()["error"]


def test_update_registration_validates_required_fields():
    """Test that update validates required fields (username uniqueness)"""
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        # Register two users
        reg1 = requests.post(f"http://localhost:{port}/api/register", json={"username": "User1"})
        user1_id = reg1.json()["user_id"]

        reg2 = requests.post(f"http://localhost:{port}/api/register", json={"username": "User2"})
        user2_id = reg2.json()["user_id"]

        # Try to update user2 to use user1's username
        response = requests.put(
            f"http://localhost:{port}/api/update-registration", json={"user_id": user2_id, "username": "User1"}
        )

        assert response.status_code == 400  # ValueError caught by middleware
        assert "error" in response.json()


def test_update_registration_broadcasts_websocket():
    """Test that update broadcasts to admin WebSocket"""
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        # Register user
        reg_response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})
        user_id = reg_response.json()["user_id"]

        # Update registration
        response = requests.put(
            f"http://localhost:{port}/api/update-registration", json={"user_id": user_id, "username": "UpdatedUser"}
        )

        assert response.status_code == 200
        # WebSocket broadcast would be verified by connecting to ws://localhost:{port}/ws/admin


# Test PUT /api/admin/approve-user (6 tests)


def test_approve_user_requires_auth():
    """Test that approve endpoint requires authentication"""
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        # Register user
        reg_response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})
        user_id = reg_response.json()["user_id"]

        # Try to approve without authentication
        response = requests.put(f"http://localhost:{port}/api/admin/approve-user", json={"user_id": user_id})

        assert response.status_code == 401


def test_approve_user_successfully():
    """Test successful user approval"""
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        cookies = get_admin_session(port)

        # Register user
        reg_response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})
        user_id = reg_response.json()["user_id"]

        # Approve user
        response = requests.put(
            f"http://localhost:{port}/api/admin/approve-user", cookies=cookies, json={"user_id": user_id}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "Користувача підтверджено" in data["message"]


def test_approve_user_starts_timing():
    """Test that approving user starts timing"""
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        cookies = get_admin_session(port)

        # Register user
        reg_response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})
        user_id = reg_response.json()["user_id"]

        # Approve user
        time.sleep(0.1)  # Small delay to ensure timing difference
        approve_response = requests.put(
            f"http://localhost:{port}/api/admin/approve-user", cookies=cookies, json={"user_id": user_id}
        )

        assert approve_response.status_code == 200

        # Submit an answer to check timing works
        response = requests.post(
            f"http://localhost:{port}/api/submit-answer",
            json={"user_id": user_id, "question_id": 1, "selected_answer": 1},
        )

        assert response.status_code == 200
        data = response.json()
        assert "time_taken" in data
        assert data["time_taken"] >= 0  # Timing started


def test_approve_user_initializes_live_stats():
    """Test that approval initializes live stats"""
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        cookies = get_admin_session(port)

        # Register user
        reg_response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})
        user_id = reg_response.json()["user_id"]

        # Approve user
        response = requests.put(
            f"http://localhost:{port}/api/admin/approve-user", cookies=cookies, json={"user_id": user_id}
        )

        assert response.status_code == 200
        # Live stats would be visible in WebSocket or could be verified
        # by checking that the user can start answering questions


def test_approve_user_invalid_user_id():
    """Test approval with non-existent user ID"""
    with custom_webquiz_server() as (proc, port):
        cookies = get_admin_session(port)

        response = requests.put(
            f"http://localhost:{port}/api/admin/approve-user", cookies=cookies, json={"user_id": "999999"}
        )

        assert response.status_code == 404
        assert "Користувача не знайдено" in response.json()["error"]


def test_approve_user_broadcasts_websocket():
    """Test that approval broadcasts to admin WebSocket"""
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        cookies = get_admin_session(port)

        # Register user
        reg_response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})
        user_id = reg_response.json()["user_id"]

        # Approve user
        response = requests.put(
            f"http://localhost:{port}/api/admin/approve-user", cookies=cookies, json={"user_id": user_id}
        )

        assert response.status_code == 200
        # WebSocket broadcast would be verified by connecting to ws://localhost:{port}/ws/admin


# Test timing behavior (2 tests)


def test_timing_starts_on_registration_when_approve_false():
    """Test that timing starts immediately when approval disabled"""
    config = {"registration": {"approve": False}}

    with custom_webquiz_server(config=config) as (proc, port):
        # Register user
        reg_response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})
        user_id = reg_response.json()["user_id"]

        # Wait a bit
        time.sleep(0.2)

        # Submit answer
        response = requests.post(
            f"http://localhost:{port}/api/submit-answer",
            json={"user_id": user_id, "question_id": 1, "selected_answer": 1},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["time_taken"] >= 0.2  # At least 0.2 seconds passed


def test_timing_starts_on_approval_when_approve_true():
    """Test that timing starts only after approval when approval required"""
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        cookies = get_admin_session(port)

        # Register user
        reg_response = requests.post(f"http://localhost:{port}/api/register", json={"username": "TestUser"})
        user_id = reg_response.json()["user_id"]

        # Wait before approving
        time.sleep(0.5)

        # Approve user
        approve_response = requests.put(
            f"http://localhost:{port}/api/admin/approve-user", cookies=cookies, json={"user_id": user_id}
        )
        assert approve_response.status_code == 200

        # Immediately submit answer (timing should be near 0)
        time.sleep(0.1)
        response = requests.post(
            f"http://localhost:{port}/api/submit-answer",
            json={"user_id": user_id, "question_id": 1, "selected_answer": 1},
        )

        assert response.status_code == 200
        data = response.json()
        # Time should be around 0.1 seconds (from approval), NOT 0.6 seconds (from registration)
        assert data["time_taken"] < 0.3  # Should be much less than 0.5+0.1=0.6 seconds


def test_quiz_switch_clears_pending_users_on_admin_websocket():
    """Switching (or restarting) the quiz tells the admin page to drop users waiting for approval"""
    config = {"registration": {"approve": True}}

    with custom_webquiz_server(config=config) as (proc, port):
        ws = websocket.create_connection(f"ws://localhost:{port}/ws/admin", timeout=5)
        try:
            assert json.loads(ws.recv())["type"] == "initial_state"

            requests.post(f"http://localhost:{port}/api/register", json={"username": "Waiting"})
            assert json.loads(ws.recv())["type"] == "new_registration"

            response = requests.post(
                f"http://localhost:{port}/api/admin/switch-quiz",
                json={"quiz_filename": "test_quiz.yaml"},
                cookies=get_admin_session(port),
            )
            assert response.status_code == 200

            message = json.loads(ws.recv())
            # The registration is followed by the user's record for the overview page
            while message["type"] == "user_updated":
                message = json.loads(ws.recv())
            assert message["type"] == "quiz_switched"
            assert message["pending_users"] == {}
            assert message["requires_approval"] is True

            # The same student registers again in the new quiz: one pending user, not two
            response = requests.post(f"http://localhost:{port}/api/register", json={"username": "Waiting"})
            assert response.status_code == 200
            message = json.loads(ws.recv())
            assert message["type"] == "new_registration"
            assert message["username"] == "Waiting"
        finally:
            ws.close()


def test_answers_and_skips_wait_for_approval():
    """A user waiting for approval cannot answer or skip: the test starts with the approval"""
    config = {"registration": {"approve": True}}
    quiz = {
        "title": "Approval",
        "allow_skip_questions": True,
        "questions": [
            {"question": "Q1", "options": ["A", "B"], "correct_answer": 0},
            {"question": "Q2", "options": ["A", "B"], "correct_answer": 1},
        ],
    }

    with custom_webquiz_server(config=config, quizzes={"default.yaml": quiz}) as (proc, port):
        base_url = f"http://localhost:{port}"
        user_id = requests.post(f"{base_url}/api/register", json={"username": "Waiting"}).json()["user_id"]

        answer = requests.post(
            f"{base_url}/api/submit-answer", json={"user_id": user_id, "question_id": 1, "selected_answer": 0}
        )
        assert answer.status_code == 403
        skip = requests.post(f"{base_url}/api/skip-question", json={"user_id": user_id, "question_id": 2})
        assert skip.status_code == 403

        cookies = get_admin_session(port)
        requests.put(f"{base_url}/api/admin/approve-user", cookies=cookies, json={"user_id": user_id})

        answer = requests.post(
            f"{base_url}/api/submit-answer", json={"user_id": user_id, "question_id": 1, "selected_answer": 0}
        )
        assert answer.status_code == 200
        assert (
            requests.post(f"{base_url}/api/skip-question", json={"user_id": user_id, "question_id": 2}).status_code
            == 200
        )
