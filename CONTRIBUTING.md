# Contributing to Testum

This page is for developers. How to use Testum is described in the [user documentation](docs/en/010_index.md).

- [Setup](#setup)
- [Project structure](#project-structure)
- [Frontend](#frontend)
- [Tests](#tests)
- [Documentation](#documentation)
- [Binary](#binary)
- [Repeated requests of the quiz page](#repeated-requests-of-the-quiz-page)
- [Pull requests](#pull-requests)
- [Release](#release)

## Setup

You need Git, Python 3.11–3.14 and Node.js 22.12+.

```bash
git clone https://github.com/georgiirosinskyi/testum.git
cd testum

python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install poetry==2.5.3
poetry install

cd frontend && npm ci && npm run build && cd ..   # web pages, into testum/ui/

testum --master-key secret123
```

The quiz page is at `http://localhost:8080`, the admin panel at `http://localhost:8080/admin/`. The server creates `testum.yaml`, `quizzes/`, `archive/` and `static/` in the current folder on the first start.

## Project structure

| Path | What is there |
|---|---|
| `testum/` | Python package: aiohttp server |
| `testum/handlers/` | HTTP and WebSocket handlers, one module per area |
| `testum/ui/` | Built web pages (git-ignored) |
| `frontend/` | Web pages: React, TypeScript, Ant Design, Vite |
| `assets/` | App icon: SVG sources, `icon.ico` and `icon.png` made from them |
| `tests/` | Python and Selenium tests |
| `docs/uk/`, `docs/en/` | User documentation |
| `gh-pages/` | Download page and online documentation |
| `installer/` | Windows installer (Inno Setup) |
| `.github/` | CI, release workflow and its scripts |

The state of a quiz run is kept in memory and written to CSV files every 5 seconds. The modules, API endpoints and technical decisions are described in [CLAUDE.md](CLAUDE.md).

## Frontend

```bash
cd frontend
npm run dev       # http://localhost:5173, proxies /api and /ws to TESTUM_URL (default http://localhost:8080)
npm test          # Vitest unit tests
npm run build     # type check and build into ../testum/ui/
```

Open `http://localhost:5173/admin.html` or `quiz.html` while the Python server runs. The theme of all pages is in `frontend/src/shared/AppProvider.tsx`, the answer options of the quiz page are styled in `frontend/src/quiz/quiz.css`.

## Tests

The Python tests use the built pages, so build the frontend first. The Selenium tests need Chrome.

```bash
pytest tests/ -v -n 4                 # everything, 4 workers
pytest tests/test_admin_api.py        # one file
pytest tests/ -m "not selenium"       # without a browser
pytest tests/ --cov=testum --cov-report=term-missing
```

In Git Bash on Windows, set `PYTHONUTF8=1`.

`test_snapshots.py` compares whole quiz runs with the files in `tests/snapshots/`. After an intended change run it with `UPDATE_SNAPSHOTS=1` and review the diff.

GitHub Actions runs the tests on every push and pull request to `master`: Python 3.11–3.13 without a browser, and the Selenium tests in a separate job.

For load tests there is a separate project, [webquiz-stress-test](https://github.com/oduvan/webquiz-stress-test).

## Documentation

- `README.md` (English) and `README.uk.md` (Ukrainian) are a short introduction. Keep them short and in sync. `README.md` is also the PyPI page, so its links and pictures need full addresses.
- Details for users go to `docs/uk/` and `docs/en/`, always to both.
- Details for developers go here.
- `python docs/screenshots.py` retakes the pictures in `docs/imgs/` (Ukrainian) and `docs/imgs/en/` (English); `--language en` takes one language (needs the built frontend and Chrome).

## Binary

```bash
poetry run build_binary     # dist/testum, for the current system only
```

Build the frontend first: the command stops if `testum/ui/` is missing.

## Repeated requests of the quiz page

When the connection drops, the quiz page repeats a request after 1, 2 and 4 seconds, then every 5 seconds. This happens on a network error, after 15 seconds without a response, and on `502`/`503`/`504`. The server makes repeats safe:

- **`POST /api/submit-answer`**: the same answer to an answered question returns the stored result, a different one gets `409`.
- **`POST /api/register`**: a repeat with the same `registration_token` returns the user created by the first attempt.
- **`POST /api/question-start`**: ignored for an answered question, so it cannot restart the timing.

A malformed request (not a JSON object, a missing field, a wrong type) gets `400` and records nothing. Whoever knows a `user_id` acts as that user, so it must not reach other users.

## Pull requests

1. Fork the repository and create a branch.
2. Add tests for the change and make sure all tests pass.
3. Update the documentation in both languages when the change is visible to users.
4. Open a pull request to `master`.

## Release

A release is prepared locally and built by GitHub Actions, started with a button. The workflow commits nothing to the repository.

1. **Prepare the version.** Run `/release-notes` in Claude Code. It writes the section of the new version in `CHANGELOG.md` (English) and `CHANGELOG.uk.md` (Ukrainian), sets the version in `pyproject.toml` and `testum/__init__.py`, commits the four files as `Version X.Y.Z` and puts the tag `vX.Y.Z` on the commit. All of this can be done by hand too; the section starts with `## X.Y.Z — YYYY-MM-DD`.
2. **Read both sections**: they become the text of the GitHub release, with the Ukrainian one in a block that opens with a click.
3. **Push the commit to `master` and the tag**: `git push origin vX.Y.Z`. The tag alone does not start anything.
4. **Start the build**: GitHub → Actions → "Release and Deploy to PyPI" → "Run workflow", choose the tag `vX.Y.Z`.

The workflow then:

- checks that the tag matches the version in both files, both changelogs have its section, the commit is in `master`, and neither GitHub nor PyPI has this version yet;
- runs the tests and, at the same time, builds the binaries, checks that each one starts, and builds the Windows installer;
- builds the Python package and the PDF documentation;
- creates a draft of the GitHub release with all the files, publishes the package to PyPI, then publishes the release.

A run that was cancelled or failed before the PyPI upload leaves at most a draft: start it again on the same tag. If the code needs a fix, commit it and move the tag (`git tag -f`, `git push -f origin vX.Y.Z`). If it failed after the upload, use "Re-run failed jobs" in the same run, because PyPI does not accept a version twice.

PyPI needs a trusted publisher for the `testum` project that points to this repository and `release.yml`; there is no API token.
