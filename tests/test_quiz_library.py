"""quiz_library.py works without a server: no name leads out of the quizzes folder."""

import os

import pytest

from webquiz.quiz_library import QuizLibrary, unite_quizzes, write_quiz_file


@pytest.fixture
def library(tmp_path):
    for name in (
        "quizzes/a.yaml",
        "quizzes/g/b.yml",
        "quizzes/imgs/cats/1.PNG",
        "quizzes/attach/d.txt",
        "outside.yaml",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("title: T\nquestions: [{points: 0.1}, {points: 0.2}]\n", encoding="utf-8")
    (tmp_path / "quizzes" / "empty").mkdir()
    return QuizLibrary(str(tmp_path / "quizzes"))


@pytest.mark.parametrize(
    "name",
    [None, "", 5, "../outside.yaml", "g/../../outside.yaml", "..\\outside.yaml", "/a.yaml", "\\a.yaml", "a.txt", "g"],
)
def test_quiz_names_outside_the_folder_are_refused(library, name):
    assert library.resolve(name) is None


@pytest.mark.skipif(os.name != "nt", reason="Drive letters exist on Windows only")
def test_a_name_on_another_drive_is_refused(library):
    own_drive = os.path.splitdrive(os.path.realpath(library.directory))[0].upper()
    other_drive = "Z:" if own_drive != "Z:" else "Y:"
    assert library.resolve(f"{other_drive}a.yaml") is None
    assert library.resolve(f"g/{other_drive}a.yaml") is None


def test_quiz_names_inside_the_folder(library):
    for name in ("a.yaml", "g/b.yml", "g\\b.yml", "new/folder/c.yaml"):
        path = library.resolve(name)
        assert library.relative_name(path) == name.replace("\\", "/")


@pytest.mark.parametrize("name", [None, "", "..", "a/../..", "/a", "a:b", "a.", "imgs", "attach/x", "a//b"])
def test_folder_names_that_are_refused(library, name):
    assert library.resolve_folder(name) is None


def test_folder_name_is_normalized(library):
    path, name = library.resolve_folder("g\\new")
    assert name == "g/new/"
    assert path == os.path.join(os.path.realpath(library.directory), "g", "new")


def test_lists(library):
    assert [(quiz["filename"], quiz["title"], quiz["total_points"]) for quiz in library.list_quizzes()] == [
        ("a.yaml", "T", 0.3),
        ("g/b.yml", "T", 0.3),
    ]
    assert library.list_folders() == ["empty/", "g/"]
    assert library.list_images() == [{"filename": "1.PNG", "path": "/imgs/cats/1.PNG", "folder": "cats"}]
    assert [file["path"] for file in library.list_attachments()] == ["/attach/d.txt"]


def test_lists_of_a_missing_folder(tmp_path):
    library = QuizLibrary(str(tmp_path / "missing"))
    assert library.list_quizzes() == library.list_folders() == library.list_images() == library.list_attachments() == []


def test_unite_takes_settings_of_the_first_and_counts_repeats():
    settings = {
        "title": "First",
        "randomize_questions": True,
        "time_limit": 600,
        "allow_skip_questions": True,
        "marks": [{"grade": 12, "min_score": 90}],
        "default_mark": 1,
    }
    first = {**settings, "questions": [{"question": "1"}, {"question": "2"}]}
    second = {
        "title": "Second",
        "show_final_list": False,
        "questions": [{"question": "2"}, {"question": "2", "file": "f"}],
    }
    quiz, repeats = unite_quizzes([first, second])
    assert quiz == {**settings, "questions": first["questions"] + second["questions"]}
    assert repeats == 1
    assert len(first["questions"]) == 2  # The source is not changed
    assert unite_quizzes([{"questions": []}, second])[0]["title"] == "United Quiz"


async def test_write_creates_the_folder(library):
    path = library.resolve("x/y/new.yaml")
    await write_quiz_file(path, "title: Тест\n")
    with open(path, encoding="utf-8") as f:
        assert f.read() == "title: Тест\n"
