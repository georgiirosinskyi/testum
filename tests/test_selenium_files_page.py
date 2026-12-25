"""Selenium tests for the Archive and Settings sections of the admin app (frontend/src/files)."""

import requests
import yaml
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from conftest import custom_testum_server, get_admin_session, get_page_data
from selenium_helpers import skip_if_selenium_disabled, browser, click_select_option, wait_for_modal


def login(browser, base_url, path="/files/", ready='[data-testid="archive-table"]'):
    browser.get(f"{base_url}{path}")
    browser.find_element(By.ID, "master-key").send_keys("test123")
    browser.find_element(By.XPATH, "//button[@type='submit']").click()
    WebDriverWait(browser, 10).until(lambda d: d.find_elements(By.CSS_SELECTOR, ready))


@skip_if_selenium_disabled
def test_archive_shows_run_and_its_csv(browser):
    # The English admin pages; the old /files/ address opens the archive
    with custom_testum_server(config={"language": "en"}) as (proc, port):
        base_url = f"http://localhost:{port}"
        user_id = requests.post(f"{base_url}/api/register", json={"username": "Olena"}).json()["user_id"]
        requests.post(
            f"{base_url}/api/submit-answer", json={"user_id": user_id, "question_id": 1, "selected_answer": 1}
        )
        login(browser, base_url)

        row = WebDriverWait(browser, 10).until(
            lambda d: d.find_element(By.XPATH, "//div[@data-testid='archive-table']//tr[.//*[text()='Test Quiz']]")
        )
        assert "100%" in row.text  # one correct answer of one
        row.click()
        files = WebDriverWait(browser, 10).until(
            lambda d: d.find_element(By.CSS_SELECTOR, '[data-testid="archive-files"]')
        )
        users_row = files.find_element(By.CSS_SELECTOR, '[data-testid="archive-file"][data-file="users.csv"]')
        users_row.find_element(By.XPATH, ".//button[contains(., 'View')]").click()

        WebDriverWait(browser, 10).until(
            lambda d: "Olena"
            in d.find_element(By.CSS_SELECTOR, '[data-testid="csv-table"]').get_attribute("textContent")
        )


@skip_if_selenium_disabled
def test_csv_viewer_resizes_by_the_corner(browser):
    """Dragging the bottom right corner makes the table viewer wider and taller"""
    from selenium.webdriver.common.action_chains import ActionChains

    with custom_testum_server(config={"language": "en"}) as (proc, port):
        base_url = f"http://localhost:{port}"
        user_id = requests.post(f"{base_url}/api/register", json={"username": "Olena"}).json()["user_id"]
        requests.post(
            f"{base_url}/api/submit-answer", json={"user_id": user_id, "question_id": 1, "selected_answer": 1}
        )
        login(browser, base_url)
        browser.find_element(By.XPATH, "//div[@data-testid='archive-table']//tr[.//*[text()='Test Quiz']]").click()
        users_card = WebDriverWait(browser, 10).until(
            lambda d: d.find_element(By.CSS_SELECTOR, '[data-testid="archive-file"][data-file="users.csv"]')
        )
        users_card.find_element(By.XPATH, ".//button[contains(., 'View')]").click()
        WebDriverWait(browser, 10).until(lambda d: d.find_elements(By.CSS_SELECTOR, '[data-testid="csv-table"]'))
        wait_for_modal(browser)

        modal = browser.find_element(By.CSS_SELECTOR, ".resizable-modal")
        before = modal.size
        handle = browser.find_element(By.CSS_SELECTOR, ".modal-resize-handle")
        ActionChains(browser).click_and_hold(handle).move_by_offset(60, 50).move_by_offset(60, 50).release().perform()

        def modal_size():
            return browser.find_element(By.CSS_SELECTOR, ".resizable-modal").size

        WebDriverWait(browser, 5).until(
            lambda d: modal_size()["width"] > before["width"] + 80, message=f"{before} -> {modal_size()}"
        )
        assert modal_size()["height"] > before["height"] + 60, f"{before} -> {modal_size()}"


@skip_if_selenium_disabled
def test_config_form_saves_registration_fields(browser):
    with custom_testum_server(config={"registration": {"fields": ["Grade"], "disabled_fields": ["School"]}}) as (
        proc,
        port,
    ):
        base_url = f"http://localhost:{port}"
        login(browser, base_url, "/admin/settings", '[data-testid="cfg-reg-fields-list"]')

        fields = WebDriverWait(browser, 10).until(
            lambda d: d.find_elements(By.CSS_SELECTOR, '[data-testid="cfg-reg-fields-list"] input.cfg-reg-field-name')
        )
        assert [field.get_attribute("value") for field in fields] == ["Grade", "School"]

        # Enable approval and the disabled "School" field
        browser.find_element(By.ID, "cfg-reg-approve").click()
        checkboxes = browser.find_elements(
            By.CSS_SELECTOR, '[data-testid="cfg-reg-fields-list"] input[type="checkbox"]'
        )
        checkboxes[1].click()
        browser.find_element(By.XPATH, "//button[contains(., 'Зберегти налаштування')]").click()
        WebDriverWait(browser, 15).until(lambda d: d.find_elements(By.CSS_SELECTOR, ".ant-alert-success"))

        cookies = get_admin_session(port)
        html = requests.get(f"{base_url}/files/", cookies=cookies).text
        registration = yaml.safe_load(get_page_data(html)["page"]["configContent"])["registration"]
        assert registration["approve"] is True
        assert registration["fields"] == ["Grade", "School"]
        assert registration["disabled_fields"] == []


@skip_if_selenium_disabled
def test_config_form_edits_the_values_of_a_field(browser):
    """The values of a field are a list: add, move, remove and edit; saved as registration.field_options"""
    from selenium_helpers import clear_input

    config = {"registration": {"fields": ["Рівень"], "field_options": {"Рівень": ["перший", "другий"]}}}
    with custom_testum_server(config=config) as (proc, port):
        base_url = f"http://localhost:{port}"
        login(browser, base_url, "/admin/settings", '[data-testid="cfg-reg-fields-list"]')

        def values():
            return [
                el.get_attribute("value") for el in browser.find_elements(By.CSS_SELECTOR, "input.cfg-reg-field-option")
            ]

        # The values are closed until the admin opens them
        assert values() == []
        browser.find_element(By.CSS_SELECTOR, '[data-testid="cfg-reg-options-toggle"]').click()
        WebDriverWait(browser, 10).until(lambda d: values() == ["перший", "другий"])
        browser.find_element(By.CSS_SELECTOR, '[data-testid="cfg-reg-add-option"]').click()
        WebDriverWait(browser, 10).until(lambda d: len(values()) == 3)
        browser.find_elements(By.CSS_SELECTOR, "input.cfg-reg-field-option")[2].send_keys("третій")
        browser.find_elements(By.CSS_SELECTOR, '[data-testid="cfg-reg-option-up"]')[2].click()
        WebDriverWait(browser, 10).until(lambda d: values() == ["перший", "третій", "другий"])
        browser.find_elements(By.CSS_SELECTOR, '[data-testid="cfg-reg-option-remove"]')[0].click()
        WebDriverWait(browser, 10).until(lambda d: values() == ["третій", "другий"])
        second = browser.find_elements(By.CSS_SELECTOR, "input.cfg-reg-field-option")[1]
        clear_input(second)
        second.send_keys("четвертий")

        browser.find_element(By.XPATH, "//button[contains(., 'Зберегти налаштування')]").click()
        WebDriverWait(browser, 15).until(lambda d: d.find_elements(By.CSS_SELECTOR, ".ant-alert-success"))

        html = requests.get(f"{base_url}/files/", cookies=get_admin_session(port)).text
        options = yaml.safe_load(get_page_data(html)["page"]["configContent"])["registration"]["field_options"][
            "Рівень"
        ]
        assert options == ["третій", "четвертий"]
        quiz_page = get_page_data(requests.get(f"{base_url}/").text)["page"]
        assert quiz_page["registrationFields"][0]["options"] == options


@skip_if_selenium_disabled
def test_settings_export_and_import(browser, tmp_path):
    """Export gives the form settings as YAML; import fills the form, saving writes it"""
    config = {"registration": {"fields": ["Відділ"], "field_options": {"Відділ": ["перший", "другий"]}}}
    with custom_testum_server(config=config) as (proc, port):
        base_url = f"http://localhost:{port}"
        login(browser, base_url, "/admin/settings", '[data-testid="cfg-reg-fields-list"]')

        # The exported file is caught where the page hands it to the browser
        browser.execute_script("""
            window.__exported = null;
            const original = URL.createObjectURL;
            URL.createObjectURL = (blob) => { blob.text().then((text) => { window.__exported = text; }); return original(blob); };
            """)
        browser.find_element(By.CSS_SELECTOR, '[data-testid="cfg-export"]').click()
        exported = WebDriverWait(browser, 10).until(lambda d: d.execute_script("return window.__exported"))
        settings = yaml.safe_load(exported)
        assert settings["registration"]["field_options"] == {"Відділ": ["перший", "другий"]}
        assert "admin" not in settings and "server" not in settings

        settings_file = tmp_path / "other.yaml"
        settings_file.write_text(
            yaml.safe_dump(
                {"admin": {"master_key": "ignored"}, "registration": {"approve": True, "fields": ["Посада"]}},
                allow_unicode=True,
            ),
            encoding="utf-8",
        )
        file_input = browser.find_element(By.CSS_SELECTOR, '[data-testid="cfg-import-file"]')
        browser.execute_script("arguments[0].hidden = false;", file_input)
        file_input.send_keys(str(settings_file))

        WebDriverWait(browser, 10).until(
            lambda d: "admin" in d.find_element(By.CSS_SELECTOR, ".ant-alert-success").text
        )
        names = [el.get_attribute("value") for el in browser.find_elements(By.CSS_SELECTOR, "input.cfg-reg-field-name")]
        assert names == ["Посада"]

        browser.find_element(By.XPATH, "//button[contains(., 'Зберегти налаштування')]").click()
        WebDriverWait(browser, 15).until(
            lambda d: "збережено" in d.find_element(By.CSS_SELECTOR, ".ant-alert-success").text.lower()
        )
        html = requests.get(f"{base_url}/files/", cookies=get_admin_session(port)).text
        saved = yaml.safe_load(get_page_data(html)["page"]["configContent"])
        assert saved["registration"]["fields"] == ["Посада"]
        assert saved["registration"]["approve"] is True
        assert saved.get("admin", {}).get("master_key") != "ignored"


@skip_if_selenium_disabled
def test_settings_form_sets_quiz_background(browser):
    with custom_testum_server() as (proc, port):
        base_url = f"http://localhost:{port}"
        login(browser, base_url, "/admin/settings", '[data-testid="cfg-background"]')

        # Image mode shows the image field; the preview follows the form
        browser.find_element(By.XPATH, "//div[@data-testid='cfg-background']//label[contains(., 'Зображення')]").click()
        image = WebDriverWait(browser, 10).until(lambda d: d.find_element(By.ID, "cfg-background-image"))
        image.send_keys("/imgs/bg.jpg")
        preview = browser.find_element(By.CSS_SELECTOR, '[data-testid="cfg-background-preview"]')
        WebDriverWait(browser, 10).until(lambda d: "imgs/bg.jpg" in preview.get_attribute("style"))

        browser.find_element(By.ID, "cfg-logo-left").send_keys("/imgs/logo.png")

        browser.find_element(By.XPATH, "//button[contains(., 'Зберегти налаштування')]").click()
        WebDriverWait(browser, 15).until(lambda d: d.find_elements(By.CSS_SELECTOR, ".ant-alert-success"))

        html = requests.get(f"{base_url}/admin/settings", cookies=get_admin_session(port)).text
        appearance = yaml.safe_load(get_page_data(html)["page"]["configContent"])["appearance"]
        assert appearance == {
            "background_color": "#1f2937",
            "background_image": "/imgs/bg.jpg",
            "logo_left": "/imgs/logo.png",
            "logo_right": "",
        }

        # The quiz page uses it
        browser.get(f"{base_url}/")
        WebDriverWait(browser, 10).until(lambda d: d.find_element(By.ID, "username"))
        body_image = browser.execute_script("return document.body.style.backgroundImage")
        assert "imgs/bg.jpg" in body_image
        logos = browser.find_elements(By.CSS_SELECTOR, ".corner-image")
        assert [logo.get_attribute("src") for logo in logos] == [f"{base_url}/imgs/logo.png"]


@skip_if_selenium_disabled
def test_quiz_page_has_dark_background_by_default(browser):
    with custom_testum_server() as (proc, port):
        browser.get(f"http://localhost:{port}/")
        WebDriverWait(browser, 10).until(lambda d: d.find_element(By.ID, "username"))
        color = browser.execute_script("return getComputedStyle(document.body).backgroundColor")
        assert color == "rgb(31, 41, 55)"
        assert browser.execute_script("return document.body.style.backgroundImage") == ""
        assert "dark-background" in browser.find_element(By.TAG_NAME, "body").get_attribute("class")
        assert browser.find_elements(By.CSS_SELECTOR, ".corner-image") == []


@skip_if_selenium_disabled
def test_csv_table_filters_reload_and_new_window(browser):
    """Filters by question and user, reading the file again, and the table in its own window"""
    quiz = {
        "default.yaml": {
            "title": "Filters",
            "questions": [
                {"question": "First?", "options": ["A", "B"], "correct_answer": 0},
                {"question": "Second?", "options": ["A", "B"], "correct_answer": 0},
            ],
        }
    }

    def pick(test_id, text):
        browser.find_element(By.CSS_SELECTOR, f'[data-testid="{test_id}"]').click()
        click_select_option(browser, text)

    def wait_for_count(text):
        WebDriverWait(browser, 10).until(
            lambda d: d.find_element(By.CSS_SELECTOR, '[data-testid="csv-row-count"]').text == text
        )

    with custom_testum_server(config={"language": "en"}, quizzes=quiz) as (proc, port):
        base_url = f"http://localhost:{port}"

        def answer(user_id, question_id):
            data = {"user_id": user_id, "question_id": question_id, "selected_answer": 0}
            assert requests.post(f"{base_url}/api/submit-answer", json=data).status_code == 200

        ids = {}
        for name in ("Olena", "Petro"):
            ids[name] = requests.post(f"{base_url}/api/register", json={"username": name}).json()["user_id"]
            answer(ids[name], 1)

        login(browser, base_url)
        browser.find_element(By.XPATH, "//div[@data-testid='archive-table']//tr[.//*[text()='Filters']]").click()
        card = WebDriverWait(browser, 10).until(
            lambda d: d.find_element(By.CSS_SELECTOR, '[data-testid="archive-file"][data-file="answers.csv"]')
        )
        card.find_element(By.XPATH, ".//button[contains(., 'View')]").click()
        wait_for_count("Rows shown: 2 of 2")
        wait_for_modal(browser)

        pick("csv-user-filter", "Olena")
        wait_for_count("Rows shown: 1 of 2")
        table = browser.find_element(By.CSS_SELECTOR, '[data-testid="csv-table"]').get_attribute("textContent")
        assert "Olena" in table and "Petro" not in table

        # The filter stays after reading the file again
        answer(ids["Olena"], 2)
        browser.find_element(By.CSS_SELECTOR, '[data-testid="csv-reload"]').click()
        wait_for_count("Rows shown: 2 of 3")
        pick("csv-question-filter", "Second?")
        wait_for_count("Rows shown: 1 of 3")

        # The page of the table starts with the same filters and keeps them after a refresh
        browser.get(browser.find_element(By.CSS_SELECTOR, '[data-testid="csv-new-window"]').get_attribute("href"))
        WebDriverWait(browser, 10).until(lambda d: d.find_elements(By.CSS_SELECTOR, '[data-testid="csv-page"]'))
        wait_for_count("Rows shown: 1 of 3")
        browser.refresh()
        wait_for_count("Rows shown: 1 of 3")
