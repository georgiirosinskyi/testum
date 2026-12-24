"""Selenium: what the table on the results page shows (frontend/src/quiz/Results.tsx)."""

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from conftest import custom_webquiz_server
from selenium_helpers import browser, register_user, skip_if_selenium_disabled, wait_for_results


def finish_text_quiz(browser, port, answer):
    register_user(browser, port, "Anna")
    browser.find_element(By.TAG_NAME, "textarea").send_keys(answer)
    browser.find_element(By.ID, "submit-answer-btn").click()


def text_quiz(show_right_answer):
    return {
        "default.yaml": {
            "title": "Text",
            "show_right_answer": show_right_answer,
            "questions": [{"question": "Which <b>tag</b>?", "checker": "", "correct_value": "<i>x</i>", "points": 2}],
        }
    }


@skip_if_selenium_disabled
def test_typed_answer_is_plain_text_and_hidden_correctness_has_no_column(temp_dir, browser):
    with custom_webquiz_server(config={"language": "en"}, quizzes=text_quiz(False)) as (proc, port):
        finish_text_quiz(browser, port, "<b>bold</b> | b")
        wait_for_results(browser)

        table = browser.find_element(By.CLASS_NAME, "results-table")
        assert "<b>bold</b> | b" in table.text
        # The author's HTML in the question still works
        assert [element.text for element in table.find_elements(By.TAG_NAME, "b")] == ["tag"]
        # №, question, answer, points: no correctness, and the points are only what the question is worth
        assert len(table.find_elements(By.CSS_SELECTOR, "thead th")) == 4
        assert table.find_elements(By.CSS_SELECTOR, "tbody td")[-1].text == "2"


@skip_if_selenium_disabled
def test_correct_column_and_correct_value_as_plain_text(temp_dir, browser):
    with custom_webquiz_server(config={"language": "en"}, quizzes=text_quiz(True)) as (proc, port):
        finish_text_quiz(browser, port, "wrong")
        WebDriverWait(browser, 10).until(lambda d: d.find_element(By.ID, "continue-btn").is_displayed())
        browser.find_element(By.ID, "continue-btn").click()
        wait_for_results(browser)

        table = browser.find_element(By.CLASS_NAME, "results-table")
        assert len(table.find_elements(By.CSS_SELECTOR, "thead th")) == 5
        assert table.find_elements(By.CSS_SELECTOR, "tbody td")[-1].text == "0/2"
        assert "<i>x</i>" in table.text
        assert "✗" in table.text
