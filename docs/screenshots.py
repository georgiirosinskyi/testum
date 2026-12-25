"""Take the screenshots of the documentation from a demo server: Ukrainian (docs/imgs/) and English (docs/imgs/en/).

Starts Testum in a temporary folder with demo quizzes, registers users through the
API (one quiz run in the archive, one current run with users in every state) and
takes the pictures with headless Chrome (Selenium).

Run from the project root, with the frontend built:

    python docs/screenshots.py                  # all pictures in both languages
    python docs/screenshots.py --language en    # only one language
    python docs/screenshots.py --keep           # leave the (last) server running afterwards
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import requests
import yaml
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

CONFIG_EN = """\
language: en
server:
  url_format: "http://192.168.1.100:8080/"
registration:
  approve: true
  username_label: "Full name"
  fields:
    - Class
  field_options:
    Class: ["5-A", "5-B", "5-C"]
"""

MATH_EN = """\
title: "Math, grade 5: fractions"
time_limit: 900
randomize_questions: true
questions:
  - question: "What is 1/2 + 1/4?"
    options: ["2/6", "3/4", "1/6", "2/4"]
    correct_answer: 1
  - question: "Which fraction is the largest?"
    options: ["3/5", "4/7", "5/9", "2/3"]
    correct_answer: 3
  - question: "Simplify the fraction 12/18"
    options: ["2/3", "3/4", "6/9", "4/6"]
    correct_answer: 0
  - question: "How many minutes are in 3/4 of an hour?"
    options: ["30", "40", "45", "50"]
    correct_answer: 2
    points: 2
  - question: "Which fractions equal 1/2?"
    options: ["2/4", "3/5", "4/8", "5/12"]
    correct_answer: [0, 2]
  - question: "Calculate 2/3 of 27"
    checker: "assert to_int(user_answer) == 18"
    correct_value: "18"
"""

HISTORY_EN = """\
title: "World history: Ancient Rome"
questions:
  - question: "Who was the first Roman emperor?"
    options: ["Julius Caesar", "Augustus", "Nero", "Trajan"]
    correct_answer: 1
  - question: "In which year did the Western Roman Empire fall?"
    options: ["395", "410", "476", "1453"]
    correct_answer: 2
  - question: "Which language did the Romans speak?"
    options: ["Latin", "Greek", "Etruscan", "Gothic"]
    correct_answer: 0
"""

LANGUAGE_EN = """\
title: "English: parts of speech"
show_right_answer: false
questions:
  - question: "Which word is a verb?"
    options: ["speech", "speak", "spoken", "speaker"]
    correct_answer: 1
  - question: "Which word is an adjective?"
    options: ["beauty", "beautify", "beautiful", "beautifully"]
    correct_answer: 2
"""


@dataclass
class Demo:
    """Demo data of one language. The answers of the users are the same in every language."""

    imgs: Path
    config: str
    quizzes: dict  # File name -> content: the current quiz, the archived one, others
    names: list  # Users in the order of ANSWERS
    classes: list  # Three values of the registration field
    class_field: str  # Name of the registration field in the API
    edit_button: str

    @property
    def current(self):
        return list(self.quizzes)[0]

    @property
    def archived(self):
        return list(self.quizzes)[1]


DEMOS = {
    "uk": Demo(
        imgs=IMGS,
        config=CONFIG,
        quizzes={
            "5 клас/математика.yaml": MATH,
            "історія/київська русь.yaml": HISTORY,
            "5 клас/українська.yaml": LANGUAGE,
        },
        names=[
            "Коваленко Олена",
            "Шевченко Андрій",
            "Бондаренко Марія",
            "Мельник Іван",
            "Ткаченко Софія",
            "Кравчук Максим",
            "Олійник Дарина",
        ],
        classes=["5-А", "5-Б", "5-В"],
        class_field="клас",
        edit_button="Редагувати",
    ),
    "en": Demo(
        imgs=IMGS / "en",
        config=CONFIG_EN,
        quizzes={
            "grade 5/math.yaml": MATH_EN,
            "history/ancient rome.yaml": HISTORY_EN,
            "grade 5/english.yaml": LANGUAGE_EN,
        },
        names=[
            "Emma Johnson",
            "Liam Smith",
            "Olivia Brown",
            "Noah Wilson",
            "Sophia Taylor",
            "James Miller",
            "Grace Davis",
        ],
        classes=["5-A", "5-B", "5-C"],
        class_field="class",
        edit_button="Edit",
    ),
}

# Index of the class and answers (question index -> answer) of each user in the current run; None = not approved
ANSWERS = [
    (0, {0: 1, 1: 3, 2: 0, 3: 2, 4: [0, 2], 5: "18"}),
    (0, {0: 1, 1: 0, 2: 0, 3: 2, 4: [0], 5: "18"}),
    (1, {0: 1, 1: 3, 2: 2, 3: 2, 4: [0, 2], 5: "9"}),
    (1, {0: 0, 1: 3, 2: 0, 3: 1, 4: [0, 2], 5: "18"}),
    (2, {0: 1, 1: 3, 2: 0}),
    (2, {0: 2, 1: 3}),
    (0, None),
]
# The same for the run in the archive (the first users)
ARCHIVED_ANSWERS = [(0, {0: 1, 1: 2, 2: 0}), (0, {0: 1, 1: 1, 2: 0}), (1, {0: 0, 1: 2, 2: 0})]
IN_PROGRESS = 4  # The user whose question page is taken


def wait_server():
    for _ in range(100):
        try:
            if requests.get(f"{BASE}/api/quiz-version", timeout=1).ok:
                return
        except requests.RequestException:
            pass
        time.sleep(0.3)
    raise RuntimeError("server did not start")


def wait_port_closed():
    """The venv python.exe is a launcher on Windows: the server, its child, ends a little later."""
    for _ in range(50):
        try:
            requests.get(f"{BASE}/api/quiz-version", timeout=1)
        except requests.RequestException:
            return
        time.sleep(0.2)


def api(method, path, **kwargs):
    response = requests.request(method, BASE + path, timeout=10, **kwargs)
    response.raise_for_status()
    return response.json()


def run_users(demo, all_answers):
    """Register the users and send their answers; returns the user IDs in the same order."""
    ids = []
    for name, (class_index, answers) in zip(demo.names, all_answers):
        user = api("POST", "/api/register", json={"username": name, demo.class_field: demo.classes[class_index]})
        user_id = user["user_id"]
        ids.append(user_id)
        if answers is None:
            continue
        api("PUT", "/api/admin/approve-user", json={"user_id": user_id})
        for index, answer in answers.items():
            question = {"user_id": user_id, "question_id": index + 1}
            api("POST", "/api/question-start", json=question)
            time.sleep(1.1)
            api("POST", "/api/submit-answer", json={**question, "selected_answer": answer})
    return ids


def setup_data(demo):
    api("POST", "/api/admin/switch-quiz", json={"quiz_filename": demo.archived})
    run_users(demo, ARCHIVED_ANSWERS)
    api("POST", "/api/admin/switch-quiz", json={"quiz_filename": demo.current})
    return run_users(demo, ANSWERS)


def make_driver(language):
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument(f"--window-size={WIDTH},{HEIGHT}")
    options.add_argument("--force-device-scale-factor=1")
    options.add_argument("--hide-scrollbars")
    options.add_argument(f"--lang={language}")
    return webdriver.Chrome(options=options)


class Shooter:
    def __init__(self, driver, imgs):
        self.imgs = imgs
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
        path = self.imgs / name
        if element is not None:
            element.screenshot(str(path))
        else:
            self.driver.save_screenshot(str(path))
        print("saved", path.relative_to(ROOT))


def xpath_literal(text):
    if "'" not in text:
        return f"'{text}'"
    return "concat('" + "', \"'\", '".join(text.split("'")) + "')"


def shoot(driver, demo, ids):
    demo.imgs.mkdir(parents=True, exist_ok=True)
    s = Shooter(driver, demo.imgs)

    # Admin overview: users in every state, the first one expanded
    s.open("/admin/")
    s.driver.find_element(By.XPATH, f"//td[normalize-space(.)={xpath_literal(demo.names[0])}]").click()
    time.sleep(0.8)
    s.fit_height()
    s.save("admin_overview.png")

    # Quizzes section: folder tree
    s.open("/admin/quizzes")
    for folder in s.driver.find_elements(By.CSS_SELECTOR, "tr[data-folder] .ant-table-row-expand-icon-collapsed"):
        folder.click()
        time.sleep(0.3)
    s.driver.find_element(By.XPATH, f"//td//*[normalize-space(.)={xpath_literal(Path(demo.current).name)}]").click()
    time.sleep(0.5)
    s.save("admin_quizzes.png")

    # Quiz editor
    s.click(demo.edit_button, "button")
    s.wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, ".ant-modal")))
    time.sleep(1)
    s.driver.set_window_size(WIDTH, 1400)
    time.sleep(0.8)
    s.save("edit_quiz.png", s.driver.find_element(By.CSS_SELECTOR, ".ant-modal"))

    # Archive with the history run expanded
    archived_title = yaml.safe_load(demo.quizzes[demo.archived])["title"]
    s.open("/admin/archive")
    s.driver.find_element(By.XPATH, f"//td//*[contains(., {xpath_literal(archived_title)})]").click()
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
    s.driver.add_cookie({"name": "user_id", "value": ids[IN_PROGRESS]})
    s.open("/")
    s.save("quiz_question.png")
    s.driver.add_cookie({"name": "user_id", "value": ids[0]})
    s.open("/")
    s.fit_height()
    s.save("done_default_test.png")


def take(language, keep):
    demo = DEMOS[language]
    work = Path(tempfile.mkdtemp(prefix="testum-docs-"))
    (work / "testum.yaml").write_text(demo.config, encoding="utf-8")
    for name, content in demo.quizzes.items():
        path = work / "quizzes" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    log = open(work / "server_output.log", "w", encoding="utf-8")
    server = subprocess.Popen(
        [sys.executable, "-m", "testum.cli", "--config", "testum.yaml", "--port", str(PORT)],
        cwd=work,
        stdout=log,
        stderr=subprocess.STDOUT,
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    try:
        wait_server()
        ids = setup_data(demo)
        driver = make_driver(language)
        try:
            shoot(driver, demo, ids)
        finally:
            driver.quit()
        if keep:
            print(f"server running at {BASE}/admin/ (folder {work}), Ctrl+C to stop")
            server.wait()
    finally:
        server.terminate()
        server.wait()
        log.close()
        wait_port_closed()
        shutil.rmtree(work, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description="Take the screenshots of the documentation")
    parser.add_argument("--language", choices=list(DEMOS), help="only the pictures of this language")
    parser.add_argument("--keep", action="store_true", help="leave the demo server running")
    args = parser.parse_args()

    languages = [args.language] if args.language else list(DEMOS)
    for language in languages:
        take(language, args.keep and language == languages[-1])


if __name__ == "__main__":
    main()
