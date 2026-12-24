"""Quiz files on disk: names and paths inside the quizzes folder, lists of quizzes, folders and media.

Every name that comes from a request goes through ``QuizLibrary.resolve`` or ``resolve_folder``,
which keep the path inside the folder.
"""

import os
import re
from pathlib import Path

import aiofiles
import yaml

from .utils import sum_points

# Folders of quizzes/ that hold images and attachments, not quizzes
MEDIA_FOLDERS = ("imgs", "attach")


def with_quiz_extension(filename):
    """Append .yaml unless the name already ends with .yaml or .yml."""
    return filename if filename.endswith((".yaml", ".yml")) else filename + ".yaml"


def is_valid_folder_part(part):
    """Names Windows accepts too: no reserved characters, no trailing dot or space, not "." or ".."."""
    return (
        bool(part.strip())
        and part not in (".", "..")
        and not part.endswith((".", " "))
        and not re.search(r'[<>:"/\\|?*\x00-\x1f]', part)
    )


def is_safe_filename(filename):
    """Check if filename is safe (no path traversal attempts).

    Validates against path traversal, null bytes, special names, and length.

    Args:
        filename: Filename to validate

    Returns:
        True if safe, False otherwise
    """
    if not filename:
        return False

    # Check for path traversal attempts
    if ".." in filename or "/" in filename or "\\" in filename:
        return False

    # Check for null bytes
    if "\0" in filename:
        return False

    # Check for special filenames
    if filename in [".", ".."]:
        return False

    # Check for overly long filenames
    if len(filename) > 255:
        return False

    return True


def quiz_list_entry(quizzes_path: Path, quiz_path: Path) -> dict:
    """One quiz of the admin list: name, title and the settings shown next to it (None when unreadable)."""
    info = {"filename": quiz_path.relative_to(quizzes_path).as_posix(), "title": None}
    try:
        with open(quiz_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except Exception:
        return info
    if not isinstance(data, dict):
        return info
    questions = data.get("questions")
    questions = [q for q in questions if isinstance(q, dict)] if isinstance(questions, list) else []
    try:
        total_points = sum_points(q.get("points", 1) for q in questions)
    except (TypeError, ValueError):
        total_points = None
    time_limit = data.get("time_limit", 0)
    info.update(
        {
            "title": data.get("title"),
            "total_questions": len(questions),
            "total_points": total_points,
            "time_limit": (
                time_limit if isinstance(time_limit, (int, float)) and not isinstance(time_limit, bool) else 0
            ),
            "randomize_questions": bool(data.get("randomize_questions", False)),
            "allow_skip_questions": bool(data.get("allow_skip_questions", False)),
            "show_right_answer": bool(data.get("show_right_answer", True)),
            "show_answers_on_completion": bool(data.get("show_answers_on_completion", False)),
            "show_final_list": bool(data.get("show_final_list", True)),
        }
    )
    return info


def unite_quizzes(quizzes_data):
    """One quiz out of several: the settings of the first one and the questions of all, in order.

    Returns:
        (quiz, number of questions that repeat an earlier one by text and file)
    """
    # Every setting of the first quiz, also ones added to the format later
    united_quiz = {"title": "United Quiz", **quizzes_data[0], "questions": []}
    # Not a setting of a quiz: it belongs to a question and stays there
    united_quiz.pop("min_correct", None)

    # Combine questions from all quizzes
    seen_questions = set()  # Track duplicate questions by text+file
    duplicate_count = 0

    for quiz_data in quizzes_data:
        for question in quiz_data.get("questions", []):
            # Check for duplicate by question text and file
            question_text = question.get("question", "") or question.get("image", "")
            question_file = question.get("file", "")
            question_key = (question_text, question_file)
            if question_key in seen_questions:
                duplicate_count += 1
            else:
                seen_questions.add(question_key)

            united_quiz["questions"].append(question)

    return united_quiz, duplicate_count


async def write_quiz_file(path, content):
    """Write a quiz file, creating its folder, with fsync for SD card/slow storage reliability."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    async with aiofiles.open(path, "w", encoding="utf-8") as f:
        await f.write(content)
        await f.flush()
        os.fsync(f.fileno())


class QuizLibrary:
    """The quizzes folder: resolves names of quizzes and folders and lists what is there."""

    def __init__(self, directory: str):
        self.directory = directory

    def resolve(self, filename):
        """Return the absolute path of a quiz file, or None when the name is not a quiz inside the folder.

        Quizzes may live in subfolders, so the name is a relative path ("grade5/math.yaml");
        backslashes are accepted as separators.
        """
        if not filename or not isinstance(filename, str):
            return None
        name = filename.replace("\\", "/")
        if not name.endswith((".yaml", ".yml")) or name.startswith("/") or os.path.isabs(name):
            return None
        return self._path_inside(name.split("/"))

    def _path_inside(self, parts):
        """Absolute path of a name inside the folder, or None when it leads out of it (or is the folder itself)."""
        base = os.path.realpath(self.directory)
        try:
            path = os.path.realpath(os.path.join(base, *parts))
            inside = os.path.commonpath([base, path]) == base and path != base
        except ValueError:  # Another drive on Windows ("Z:quiz.yaml")
            return None
        return path if inside else None

    def relative_name(self, path):
        """Return the quiz name relative to the folder with forward slashes."""
        return Path(os.path.relpath(path, self.directory)).as_posix()

    def list_quizzes(self):
        """List all available quiz files in quizzes directory (subfolders included) with titles and settings.

        Returns:
            List of dicts (see quiz_list_entry) sorted by filename
        """
        quiz_files = {}
        quizzes_path = Path(self.directory)
        if quizzes_path.exists():
            for pattern in ("*.yaml", "*.yml"):
                for quiz_path in quizzes_path.rglob(pattern):
                    if "imgs" in quiz_path.parts or "attach" in quiz_path.parts:
                        continue
                    filename = quiz_path.relative_to(quizzes_path).as_posix()
                    if filename not in quiz_files:
                        quiz_files[filename] = quiz_list_entry(quizzes_path, quiz_path)
        return sorted(quiz_files.values(), key=lambda x: x["filename"])

    def list_folders(self):
        """All folders under quizzes/ ("grade5/", "grade5/algebra/"), empty ones included, without imgs/ and attach/."""
        folders = []
        for root, dirs, _files in os.walk(self.directory):
            relative = Path(os.path.relpath(root, self.directory))
            if relative == Path("."):
                dirs[:] = [name for name in dirs if name not in MEDIA_FOLDERS]
                continue
            folders.append(relative.as_posix() + "/")
        return sorted(folders)

    def resolve_folder(self, folder):
        """Absolute path and "a/b/" name of a quiz folder (existing or not), or None when the name is not allowed."""
        if not isinstance(folder, str):
            return None
        name = folder.replace("\\", "/").strip()
        if name.startswith("/"):
            return None
        parts = name.rstrip("/").split("/")
        if any(not is_valid_folder_part(part) for part in parts) or parts[0] in MEDIA_FOLDERS:
            return None
        path = self._path_inside(parts)
        return (path, "/".join(parts) + "/") if path else None

    def list_images(self) -> list:
        """Images in imgs/ and its subfolders: file name, path for a quiz ("/imgs/cats/1.png") and folder."""
        imgs_dir = os.path.join(self.directory, "imgs")
        image_files = []
        for root, dirs, files in os.walk(imgs_dir):
            dirs.sort()  # Folders in alphabetical order
            for filename in files:
                if filename.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg")):
                    # Relative to imgs_dir, for example "cats/cat1.png"
                    rel_path = os.path.relpath(os.path.join(root, filename), imgs_dir)
                    rel_path = rel_path.replace("\\", "/")
                    image_files.append(
                        {
                            "filename": filename,
                            "path": f"/imgs/{rel_path}",
                            "folder": os.path.dirname(rel_path) or "imgs",
                        }
                    )

        image_files.sort(key=lambda x: (x["folder"], x["filename"].lower()))

        return image_files

    def list_attachments(self) -> list:
        """Files in attach/: file name, path for a quiz ("/attach/data.txt") and size."""
        files_dir = os.path.join(self.directory, "attach")
        if not os.path.exists(files_dir):
            return []

        file_list = []
        for filename in os.listdir(files_dir):
            file_path = os.path.join(files_dir, filename)
            if os.path.isfile(file_path):
                file_size = os.path.getsize(file_path)
                file_list.append(
                    {
                        "filename": filename,
                        "path": f"/attach/{filename}",
                        "size": file_size,
                    }
                )

        # Sort alphabetically by filename (case-insensitive)
        file_list.sort(key=lambda x: x["filename"].lower())

        return file_list
