import time
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from conftest import custom_webquiz_server, get_admin_session
from selenium_helpers import (
    skip_if_selenium_disabled,
    browser,
    wait_for_element,
    wait_for_clickable,
    find_register_button,
    clear_input,
    wait_for_modal,
)
import requests


@skip_if_selenium_disabled
def test_registration_form_renders_extra_fields(temp_dir, browser):
    """Test that registration form renders additional fields from config"""
    config = {"registration": {"fields": ["Grade", "School"]}}

    quiz_data = {
        "default.yaml": {
            "title": "Registration Fields Test",
            "questions": [{"question": "Test question?", "options": ["A", "B"], "correct_answer": 0}],
        }
    }

    with custom_webquiz_server(config=config, quizzes=quiz_data) as (proc, port):
        browser.get(f"http://localhost:{port}/")

        # Wait for registration form
        username_input = wait_for_element(browser, By.ID, "username")
        assert username_input.is_displayed()

        # Find additional registration fields
        additional_fields = browser.find_elements(By.CLASS_NAME, "registration-field")
        assert len(additional_fields) == 2, "Should have 2 additional fields"

        # Each field has its label above it
        grade_label = browser.find_element(By.XPATH, "//label[normalize-space()='Grade']")
        school_label = browser.find_element(By.XPATH, "//label[normalize-space()='School']")
        assert grade_label.is_displayed()
        assert school_label.is_displayed()


@skip_if_selenium_disabled
def test_registration_with_all_fields_filled(temp_dir, browser):
    """Test successful registration with all fields filled"""
    config = {"registration": {"fields": ["Grade", "School"]}}

    quiz_data = {
        "default.yaml": {
            "title": "Registration Success Test",
            "questions": [{"question": "Test question?", "options": ["A", "B"], "correct_answer": 0}],
        }
    }

    with custom_webquiz_server(config=config, quizzes=quiz_data) as (proc, port):
        browser.get(f"http://localhost:{port}/")

        # Fill registration form
        username_input = wait_for_element(browser, By.ID, "username")
        username_input.send_keys("TestStudent")

        # Fill additional fields
        additional_fields = browser.find_elements(By.CLASS_NAME, "registration-field")
        additional_fields[0].send_keys("10")  # Grade
        additional_fields[1].send_keys("Central High School")  # School

        # Submit registration
        register_button = find_register_button(browser)
        register_button.click()

        # Wait for test section to appear (registration successful)
        test_section = WebDriverWait(browser, 10).until(EC.visibility_of_element_located((By.ID, "test-section")))
        assert test_section.is_displayed()

        # Verify user info is displayed
        user_info = wait_for_element(browser, By.ID, "user-info")
        assert "TestStudent" in user_info.text


@skip_if_selenium_disabled
def test_registration_missing_required_field(temp_dir, browser):
    """Test validation when required field is missing"""
    config = {"registration": {"fields": ["Grade"]}}

    quiz_data = {
        "default.yaml": {
            "title": "Validation Test",
            "questions": [{"question": "Test question?", "options": ["A", "B"], "correct_answer": 0}],
        }
    }

    with custom_webquiz_server(config=config, quizzes=quiz_data) as (proc, port):
        browser.get(f"http://localhost:{port}/")

        # Fill only username, leave grade field empty
        username_input = wait_for_element(browser, By.ID, "username")
        username_input.send_keys("IncompleteStudent")

        # Submit without filling grade
        register_button = find_register_button(browser)
        register_button.click()

        # Wait a moment for error to appear
        time.sleep(0.5)

        # Should still be on registration page
        registration_section = browser.find_element(By.ID, "registration")
        assert "hidden" not in registration_section.get_attribute("class")

        # Error message should be visible
        error_element = browser.find_element(By.ID, "registration-error")
        assert "hidden" not in error_element.get_attribute("class")


@skip_if_selenium_disabled
def test_multiple_users_with_registration_fields(temp_dir, browser):
    """Test multiple users can register with additional fields"""
    config = {"registration": {"fields": ["Grade"]}}

    quiz_data = {
        "default.yaml": {
            "title": "Multiple Users Test",
            "questions": [{"question": "Test question?", "options": ["A", "B"], "correct_answer": 0}],
        }
    }

    with custom_webquiz_server(config=config, quizzes=quiz_data) as (proc, port):
        # Register first user
        browser.get(f"http://localhost:{port}/")

        username_input = wait_for_element(browser, By.ID, "username")
        username_input.send_keys("Student1")

        grade_field = browser.find_element(By.CLASS_NAME, "registration-field")
        grade_field.send_keys("9")

        register_button = find_register_button(browser)
        register_button.click()

        # Wait for test to load
        WebDriverWait(browser, 10).until(EC.visibility_of_element_located((By.ID, "test-section")))

        # Clear cookies to simulate new user
        browser.delete_all_cookies()

        # Register second user
        browser.get(f"http://localhost:{port}/")

        username_input = wait_for_element(browser, By.ID, "username")
        username_input.send_keys("Student2")

        grade_field = browser.find_element(By.CLASS_NAME, "registration-field")
        grade_field.send_keys("10")

        register_button = find_register_button(browser)
        register_button.click()

        # Should succeed
        test_section = WebDriverWait(browser, 10).until(EC.visibility_of_element_located((By.ID, "test-section")))
        assert test_section.is_displayed()


@skip_if_selenium_disabled
def test_quiz_flow_with_registration_fields(temp_dir, browser):
    """Test complete quiz flow with registration fields"""
    config = {"registration": {"fields": ["Grade", "School"]}}

    quiz_data = {
        "default.yaml": {
            "title": "Full Flow Test",
            "questions": [
                {"question": "What is 1+1?", "options": ["1", "2", "3"], "correct_answer": 1},
                {"question": "What is 2+2?", "options": ["3", "4", "5"], "correct_answer": 1},
            ],
        }
    }

    with custom_webquiz_server(config=config, quizzes=quiz_data) as (proc, port):
        browser.get(f"http://localhost:{port}/")

        # Register
        username_input = wait_for_element(browser, By.ID, "username")
        username_input.send_keys("QuizTaker")

        fields = browser.find_elements(By.CLASS_NAME, "registration-field")
        fields[0].send_keys("11")
        fields[1].send_keys("North High")

        register_button = find_register_button(browser)
        register_button.click()

        # Wait for quiz to load
        WebDriverWait(browser, 10).until(EC.visibility_of_element_located((By.ID, "test-section")))

        # Answer first question
        option = wait_for_element(browser, By.ID, "option_1")
        option.click()

        submit_btn = browser.find_element(By.ID, "submit-answer-btn")
        submit_btn.click()

        # Wait for continue button
        continue_btn = WebDriverWait(browser, 10).until(EC.visibility_of_element_located((By.ID, "continue-btn")))
        continue_btn.click()

        # Answer second question
        # Wait for the text to actually change (animation takes ~2 seconds)
        WebDriverWait(browser, 5).until(EC.text_to_be_present_in_element((By.CSS_SELECTOR, ".question-text"), "2+2"))
        option = browser.find_element(By.ID, "option_1")
        option.click()

        submit_btn = browser.find_element(By.ID, "submit-answer-btn")
        submit_btn.click()

        # Wait for continue button
        continue_btn = WebDriverWait(browser, 10).until(EC.visibility_of_element_located((By.ID, "continue-btn")))
        continue_btn.click()

        # Should show results
        results_section = WebDriverWait(browser, 10).until(EC.visibility_of_element_located((By.ID, "results")))
        assert results_section.is_displayed()


@skip_if_selenium_disabled
def test_registration_with_cyrillic_labels_selenium(temp_dir, browser):
    """Test that Cyrillic field labels render correctly in browser"""
    config = {"registration": {"fields": ["Клас", "Школа"]}}

    quiz_data = {
        "default.yaml": {
            "title": "Cyrillic Test",
            "questions": [{"question": "Test?", "options": ["A", "B"], "correct_answer": 0}],
        }
    }

    with custom_webquiz_server(config=config, quizzes=quiz_data) as (proc, port):
        browser.get(f"http://localhost:{port}/")

        # Wait for registration form
        username_input = wait_for_element(browser, By.ID, "username")
        username_input.send_keys("УкраїнськийУчень")

        # Find and fill Cyrillic fields
        additional_fields = browser.find_elements(By.CLASS_NAME, "registration-field")
        assert len(additional_fields) == 2

        # Check labels are in Cyrillic
        klas_label = browser.find_element(By.XPATH, "//label[normalize-space()='Клас']")
        shkola_label = browser.find_element(By.XPATH, "//label[normalize-space()='Школа']")
        assert klas_label.is_displayed()
        assert shkola_label.is_displayed()

        # Fill fields
        additional_fields[0].send_keys("8")
        additional_fields[1].send_keys("Гімназія №7")

        # Submit
        register_button = find_register_button(browser)
        register_button.click()

        # Should succeed
        test_section = WebDriverWait(browser, 10).until(EC.visibility_of_element_located((By.ID, "test-section")))
        assert test_section.is_displayed()


@skip_if_selenium_disabled
def test_edit_registration_while_waiting_for_approval(temp_dir, browser):
    """A user waiting for approval opens the dialog by the name, changes the data; it stays after a reload"""
    config = {"registration": {"approve": True, "fields": ["Grade"]}}
    quiz_data = {
        "default.yaml": {
            "title": "Edit While Waiting",
            "questions": [{"question": "Test question?", "options": ["A", "B"], "correct_answer": 0}],
        }
    }

    with custom_webquiz_server(config=config, quizzes=quiz_data) as (proc, port):
        browser.get(f"http://localhost:{port}/")
        wait_for_element(browser, By.ID, "username").send_keys("OldName")
        browser.find_element(By.CSS_SELECTOR, ".registration-field[data-field-name='grade']").send_keys("9")
        find_register_button(browser).click()

        WebDriverWait(browser, 10).until(EC.visibility_of_element_located((By.ID, "waiting-approval")))
        assert browser.find_element(By.ID, "edit-registration-icon").is_displayed()
        open_registration_editor(browser)
        username_input = wait_for_element(browser, By.ID, "waiting-username")
        grade_input = browser.find_element(By.CSS_SELECTOR, ".waiting-field[data-field-name='grade']")
        assert username_input.get_attribute("value") == "OldName"
        assert grade_input.get_attribute("value") == "9"

        clear_input(username_input)
        username_input.send_keys("NewName")
        clear_input(grade_input)
        grade_input.send_keys("10")
        browser.find_element(By.ID, "save-registration-btn").click()

        WebDriverWait(browser, 10).until(lambda d: d.find_element(By.ID, "username-display").text == "NewName")
        WebDriverWait(browser, 10).until(lambda d: not d.find_elements(By.ID, "waiting-username"))
        user_id = browser.get_cookie("user_id")["value"]
        user_data = requests.get(f"http://localhost:{port}/api/verify-user/{user_id}").json()["user_data"]
        assert user_data["username"] == "NewName"
        assert user_data["grade"] == "10"

        # After a reload the dialog shows the saved data, still waiting
        browser.refresh()
        wait_for_element(browser, By.ID, "edit-registration-icon")
        open_registration_editor(browser)
        username_input = wait_for_element(browser, By.ID, "waiting-username")
        WebDriverWait(browser, 10).until(lambda d: username_input.get_attribute("value") == "NewName")
        grade_input = browser.find_element(By.CSS_SELECTOR, ".waiting-field[data-field-name='grade']")
        assert grade_input.get_attribute("value") == "10"


@skip_if_selenium_disabled
def test_edit_registration_rejects_empty_field(temp_dir, browser):
    """An empty field is not sent: the error shows and the server keeps the old data"""
    config = {"registration": {"approve": True, "fields": ["Grade"]}}

    with custom_webquiz_server(config=config) as (proc, port):
        browser.get(f"http://localhost:{port}/")
        wait_for_element(browser, By.ID, "username").send_keys("Someone")
        browser.find_element(By.CSS_SELECTOR, ".registration-field[data-field-name='grade']").send_keys("9")
        find_register_button(browser).click()

        wait_for_element(browser, By.ID, "edit-registration-icon")
        open_registration_editor(browser)
        grade_input = wait_for_element(browser, By.CSS_SELECTOR, ".waiting-field[data-field-name='grade']")
        clear_input(grade_input)
        browser.find_element(By.ID, "save-registration-btn").click()

        error = wait_for_element(browser, By.ID, "registration-update-error")
        WebDriverWait(browser, 10).until(lambda d: "Grade" in error.text)
        user_id = browser.get_cookie("user_id")["value"]
        user_data = requests.get(f"http://localhost:{port}/api/verify-user/{user_id}").json()["user_data"]
        assert user_data["grade"] == "9"


@skip_if_selenium_disabled
def test_edit_registration_dialog_closes_when_approved(temp_dir, browser):
    """The approval starts the test: the open dialog closes and the name is no longer editable"""
    config = {"registration": {"approve": True, "fields": ["Grade"]}}

    with custom_webquiz_server(config=config) as (proc, port):
        browser.get(f"http://localhost:{port}/")
        wait_for_element(browser, By.ID, "username").send_keys("Waiting")
        browser.find_element(By.CSS_SELECTOR, ".registration-field[data-field-name='grade']").send_keys("9")
        find_register_button(browser).click()

        wait_for_element(browser, By.ID, "edit-registration-icon")
        open_registration_editor(browser)
        wait_for_element(browser, By.ID, "waiting-username")

        user_id = browser.get_cookie("user_id")["value"]
        requests.put(
            f"http://localhost:{port}/api/admin/approve-user",
            cookies=get_admin_session(port),
            json={"user_id": user_id},
        )

        WebDriverWait(browser, 15).until(EC.visibility_of_element_located((By.ID, "test-section")))
        WebDriverWait(browser, 10).until(lambda d: not d.find_elements(By.ID, "waiting-username"))
        assert not browser.find_elements(By.ID, "edit-registration-icon")
        browser.find_element(By.ID, "user-info").click()
        assert not browser.find_elements(By.ID, "waiting-username")


def choose_option(browser, select_css, value):
    """Open an antd Select and click one of its values."""
    browser.find_element(By.CSS_SELECTOR, select_css).click()
    option = WebDriverWait(browser, 10).until(
        lambda d: next(
            (
                el
                for el in d.find_elements(By.CSS_SELECTOR, f".ant-select-item-option[title='{value}']")
                if el.is_displayed()
            ),
            None,
        )
    )
    option.click()


@skip_if_selenium_disabled
def test_field_with_values_is_a_choice(temp_dir, browser):
    """A field with a list of values is chosen, not typed, on the form and in the edit dialog"""
    config = {
        "registration": {
            "approve": True,
            "fields": ["Рівень"],
            "field_options": {"Рівень": ["перший", "другий", "третій"]},
        }
    }

    with custom_webquiz_server(config=config) as (proc, port):
        browser.get(f"http://localhost:{port}/")
        wait_for_element(browser, By.ID, "username").send_keys("Петро")
        assert not browser.find_elements(By.CSS_SELECTOR, "input.registration-field")

        # Nothing chosen: the form asks to fill the field
        find_register_button(browser).click()
        error = wait_for_element(browser, By.ID, "registration-error")
        WebDriverWait(browser, 10).until(lambda d: "Рівень" in error.text)

        choose_option(browser, "#registration .registration-select", "другий")
        find_register_button(browser).click()
        WebDriverWait(browser, 10).until(EC.visibility_of_element_located((By.ID, "waiting-approval")))
        user_id = browser.get_cookie("user_id")["value"]
        user_data = requests.get(f"http://localhost:{port}/api/verify-user/{user_id}").json()["user_data"]
        assert user_data["рівень"] == "другий"

        # The edit dialog offers the same list with the chosen value
        open_registration_editor(browser)
        select = wait_for_element(browser, By.CSS_SELECTOR, ".ant-modal .registration-select")
        assert "другий" in select.text
        choose_option(browser, ".ant-modal .registration-select", "третій")
        browser.find_element(By.ID, "save-registration-btn").click()
        WebDriverWait(browser, 10).until(
            lambda d: requests.get(f"http://localhost:{port}/api/verify-user/{user_id}").json()["user_data"]["рівень"]
            == "третій"
        )


def open_registration_editor(browser):
    wait_for_clickable(browser, By.ID, "user-info").click()
    wait_for_modal(browser)


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])
