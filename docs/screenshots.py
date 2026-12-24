"""Take the screenshots of the documentation (docs/imgs/) from a demo server.

Starts WebQuiz in a temporary folder with demo quizzes, registers users through the
API (one quiz run in the archive, one current run with users in every state) and
takes the pictures with headless Chrome (Selenium).

Run from the project root, with the frontend built:

    python docs/screenshots.py            # all pictures into docs/imgs/
    python docs/screenshots.py --keep     # leave the server running afterwards
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

ROOT = Path(__file__).resolve().parent.parent
IMGS = ROOT / "docs" / "imgs"
PORT = 8099
BASE = f"http://127.0.0.1:{PORT}"
WIDTH, HEIGHT = 1280, 860

CONFIG = """\
language: uk
server:
  url_format: "http://192.168.1.100:8080/"  # an example address instead of this computer's
registration:
  approve: true
  username_label: "Прізвище та ім'я"
  fields:
    - Клас
  field_options:
    Клас: ["5-А", "5-Б", "5-В"]
"""

MATH = """\
title: "Математика, 5 клас: дроби"
time_limit: 900
randomize_questions: true
questions:
  - question: "Скільки буде 1/2 + 1/4?"
    options: ["2/6", "3/4", "1/6", "2/4"]
    correct_answer: 1
  - question: "Який дріб більший?"
    options: ["3/5", "4/7", "5/9", "2/3"]
    correct_answer: 3
  - question: "Скоротіть дріб 12/18"
    options: ["2/3", "3/4", "6/9", "4/6"]
    correct_answer: 0
  - question: "Скільки хвилин у 3/4 години?"
    options: ["30", "40", "45", "50"]
    correct_answer: 2
    points: 2
  - question: "Які з дробів дорівнюють 1/2?"
    options: ["2/4", "3/5", "4/8", "5/12"]
    correct_answer: [0, 2]
  - question: "Обчисліть 2/3 від 27"
    checker: "assert to_int(user_answer) == 18"
    correct_value: "18"
"""

HISTORY = """\
title: "Історія України: Київська Русь"
questions:
  - question: "Хто хрестив Русь?"
    options: ["Ярослав Мудрий", "Володимир Великий", "Ольга", "Святослав"]
    correct_answer: 1
  - question: "У якому році відбулося хрещення Русі?"
    options: ["882", "945", "988", "1037"]
    correct_answer: 2
  - question: "Хто уклав «Руську правду»?"
    options: ["Ярослав Мудрий", "Аскольд", "Ігор", "Олег"]
    correct_answer: 0
"""

LANGUAGE = """\
title: "Українська мова: частини мови"
show_right_answer: false
questions:
  - question: "Яке слово є дієсловом?"
    options: ["біг", "бігти", "біговий", "бігом"]
    correct_answer: 1
  - question: "Яке слово є прикметником?"
    options: ["зелень", "зеленіти", "зелений", "зелено"]
    correct_answer: 2
"""

QUIZZES = {
    "5 клас/математика.yaml": MATH,
    "5 клас/українська.yaml": LANGUAGE,
    "історія/київська русь.yaml": HISTORY,
}
CURRENT = "5 клас/математика.yaml"

# name, class, answers (question index -> answer) for the current run; None = not approved
USERS = [
    ("Коваленко Олена", "5-А", {0: 1, 1: 3, 2: 0, 3: 2, 4: [0, 2], 5: "18"}),
    ("Шевченко Андрій", "5-А", {0: 1, 1: 0, 2: 0, 3: 2, 4: [0], 5: "18"}),
    ("Бондаренко Марія", "5-Б", {0: 1, 1: 3, 2: 2, 3: 2, 4: [0, 2], 5: "9"}),
    ("Мельник Іван", "5-Б", {0: 0, 1: 3, 2: 0, 3: 1, 4: [0, 2], 5: "18"}),
    ("Ткаченко Софія", "5-В", {0: 1, 1: 3, 2: 0}),
    ("Кравчук Максим", "5-В", {0: 2, 1: 3}),
    ("Олійник Дарина", "5-А", None),
]
HISTORY_USERS = [
    ("Коваленко Олена", "5-А", [1, 2, 0]),
    ("Шевченко Андрій", "5-А", [1, 1, 0]),
    ("Бондаренко Марія", "5-Б", [0, 2, 0]),
]


def wait_server():
    for _ in range(100):
        try:
            if requests.get(f"{BASE}/api/quiz-version", timeout=1).ok:
                return
        except requests.RequestException:
            pass
        time.sleep(0.3)
    raise RuntimeError("server did not start")


def api(method, path, **kwargs):
    response = requests.request(method, BASE + path, timeout=10, **kwargs)
    response.raise_for_status()
    return response.json()


def run_users(users, quiz_questions):
    ids = {}
    for name, klass, answers in users:
        user = api("POST", "/api/register", json={"username": name, "клас": klass})
        user_id = user["user_id"]
        ids[name] = user_id
        if answers is None:
            continue
        api("PUT", "/api/admin/approve-user", json={"user_id": user_id})
        items = answers.items() if isinstance(answers, dict) else enumerate(answers)
        for index, answer in items:
            question_id = quiz_questions[index]
            api("POST", "/api/question-start", json={"user_id": user_id, "question_id": question_id})
            time.sleep(1.1)
            api(
                "POST",
                "/api/submit-answer",
                json={"user_id": user_id, "question_id": question_id, "selected_answer": answer},
            )
    return ids


def setup_data():
    api("POST", "/api/admin/switch-quiz", json={"quiz_filename": "історія/київська русь.yaml"})
    run_users(HISTORY_USERS, [1, 2, 3])
    api("POST", "/api/admin/switch-quiz", json={"quiz_filename": CURRENT})
    return run_users(USERS, [1, 2, 3, 4, 5, 6])


def make_driver():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument(f"--window-size={WIDTH},{HEIGHT}")
    options.add_argument("--force-device-scale-factor=1")
    options.add_argument("--hide-scrollbars")
    options.add_argument("--lang=uk")
    return webdriver.Chrome(options=options)


class Shooter:
    def __init__(self, driver):
        self.driver = driver
        self.wait = WebDriverWait(driver, 10)

    def open(self, path, height=HEIGHT):
        self.driver.set_window_size(WIDTH, height)
        self.driver.get(BASE + path)
        time.sleep(1.5)
        # no "signed in from a trusted address" message, one access address
        self.driver.execute_script("""
            const style = document.createElement('style');
            style.textContent = '.ant-message { display: none !important; }';
            document.head.appendChild(style);
            const seen = new Set();
            for (const link of document.querySelectorAll('a[href^="http://192.168.1.100"]')) {
                const row = link.parentElement.querySelectorAll('a').length === 1 ? link.parentElement : link;
                if (seen.has(link.href)) row.remove(); else seen.add(link.href);
            }
        """)

    def text(self, text, tag="*"):
        xpath = f"//{tag}[normalize-space(.)={xpath_literal(text)}]"
        return self.wait.until(EC.element_to_be_clickable((By.XPATH, xpath)))

    def click(self, text, tag="*"):
        self.text(text, tag).click()
        time.sleep(0.8)

    def fit_height(self):
        """Grow the window to the page height, so one screenshot shows the whole page."""
        height = self.driver.execute_script("return document.documentElement.scrollHeight")
        self.driver.set_window_size(WIDTH, max(HEIGHT, height + 140))
        time.sleep(0.5)

    def save(self, name, element=None):
        path = IMGS / name
        if element is not None:
            element.screenshot(str(path))
        else:
            self.driver.save_screenshot(str(path))
        print("saved", path.relative_to(ROOT))


def xpath_literal(text):
    if "'" not in text:
        return f"'{text}'"
    return "concat('" + "', \"'\", '".join(text.split("'")) + "')"


def shoot(driver, ids):
    s = Shooter(driver)

    # Admin overview: users in every state, the first one expanded
    s.open("/admin/")
    s.driver.find_element(By.XPATH, "//td[normalize-space(.)='Коваленко Олена']").click()
    time.sleep(0.8)
    s.fit_height()
    s.save("admin_overview.png")

    # Quizzes section: folder tree
    s.open("/admin/quizzes")
    for folder in s.driver.find_elements(By.CSS_SELECTOR, "tr[data-folder] .ant-table-row-expand-icon-collapsed"):
        folder.click()
        time.sleep(0.3)
    s.driver.find_element(By.XPATH, "//td//*[normalize-space(.)='математика.yaml']").click()
    time.sleep(0.5)
    s.save("admin_quizzes.png")

    # Quiz editor
    s.click("Редагувати", "button")
    s.wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".ant-modal")))
    time.sleep(1)
    s.driver.set_window_size(WIDTH, 1400)
    time.sleep(0.8)
    s.save("edit_quiz.png", s.driver.find_element(By.CSS_SELECTOR, ".ant-modal"))

    # Archive with the history run expanded
    s.open("/admin/archive")
    s.driver.find_element(By.XPATH, "//td//*[contains(., 'Київська Русь')]").click()
    time.sleep(0.8)
    s.fit_height()
    s.save("admin_archive.png")

    # Settings form
    s.open("/admin/settings")
    s.fit_height()
    s.save("admin_settings.png")

    # Access
    s.open("/admin/access", height=480)
    s.save("admin_access.png")

    # Projector page
    s.open("/admin/projector")
    s.save("admin_projector.png")

    # Quiz page: registration form of a new user
    s.driver.delete_all_cookies()
    s.open("/")
    s.save("reg_default_test.png")

    # Quiz page: a question, then the results of a finished user
    in_progress = ids["Ткаченко Софія"]
    s.driver.add_cookie({"name": "user_id", "value": in_progress})
    s.open("/")
    s.save("quiz_question.png")
    s.driver.add_cookie({"name": "user_id", "value": ids["Коваленко Олена"]})
    s.open("/")
    s.fit_height()
    s.save("done_default_test.png")


def main():
    parser = argparse.ArgumentParser(description="Take the screenshots of the documentation")
    parser.add_argument("--keep", action="store_true", help="leave the demo server running")
    args = parser.parse_args()

    work = Path(tempfile.mkdtemp(prefix="webquiz-docs-"))
    (work / "webquiz.yaml").write_text(CONFIG, encoding="utf-8")
    for name, content in QUIZZES.items():
        path = work / "quizzes" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    log = open(work / "server_output.log", "w", encoding="utf-8")
    server = subprocess.Popen(
        [sys.executable, "-m", "webquiz.cli", "--config", "webquiz.yaml", "--port", str(PORT)],
        cwd=work,
        stdout=log,
        stderr=subprocess.STDOUT,
        env={**__import__("os").environ, "PYTHONUTF8": "1"},
    )
    try:
        wait_server()
        ids = setup_data()
        driver = make_driver()
        try:
            shoot(driver, ids)
        finally:
            driver.quit()
        if args.keep:
            print(f"server running at {BASE}/admin/ (folder {work}), Ctrl+C to stop")
            server.wait()
    finally:
        server.terminate()
        server.wait()
        log.close()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
