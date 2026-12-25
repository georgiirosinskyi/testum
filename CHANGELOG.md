# Testum changelog

**English** | [Українська](CHANGELOG.uk.md)

One section per release, newest first. Before an update, read "Compatibility and updating" of every version after the one you have.

The `/release-notes` command in Claude Code writes the section of a new version here and in `CHANGELOG.uk.md`; both become the text of the GitHub release. How to make a release: `CONTRIBUTING.md`, "Release". Releases up to and including 2.0.0 are not described here, see the [releases page](https://github.com/georgiirosinskyi/testum/releases).

## 2.1.0 — 2026-12-25

### New

- **The project is now called Testum.** It used to be WebQuiz. What to change when you update is described below.
- **Filters in CSV tables.** In the Archive, rows can be filtered by question and by user, with the number of shown rows next to the filters.
- **A CSV table in its own window.** The "New window" button opens it with the same filters. "Refresh" reads the file again while the quiz is running.
- **Testum has an icon.** You see it in the browser tab, and on Windows also on `testum.exe`, the installer and the shortcuts.
- **The default language is now that of the system.** Without `language` in `testum.yaml`, the interface is Ukrainian on a Ukrainian or Russian system and English on any other. The `TESTUM_LANGUAGE` variable (`uk` or `en`) replaces the system language.

### Improved

- **A stuck checker does not stop the server.** The code from `checker` runs in a separate process for up to 5 seconds, then the answer counts as wrong.
- **Protection against guessing the master key.** After 10 wrong keys within a minute, login from that IP address is refused until the minute passes.
- **Better protection of users' answers.** User IDs are now long and random, and the server does not accept answers before the administrator's approval.
- **CSV files in the language of the interface.** The headers and results in `answers.csv` and `users.csv` are now in Ukrainian or English; they used to be always in Ukrainian.
- **Clear messages when an answer has the wrong format.** The functions `to_int`, `distance` and `direction_angle` in checker code explain the mistake in the language of the interface and give an example.
- **The example quiz and the quiz selection page in the language of the interface.** The example is created on the first start; users see the selection page until the administrator selects a quiz.
- **A refreshed admin menu.** It has a new Testum logo and icons, and the Quizzes and Access sections no longer repeat their title.
- **Logos on the quiz page are now optional.** There are none by default, and the "LOGO" placeholders are gone. Choose your own pictures in Settings, in the "Logos on the quiz page" block.
- **A more convenient Windows installer.** It works in English and Ukrainian, asks you to close a running Testum, and can create a desktop shortcut and start the program right away. After removal it shows where your quizzes, archive and settings are.

### Fixed

- **Answers are not lost when the CSV file cannot be written.** They stay in memory until a write succeeds. Answers sent while the quiz is being switched are kept too.
- **Results do not give away hidden answers.** While the correct answers are hidden, there is no correctness column, and a question shows only what it is worth in points.
- **Users' answers are shown as plain text.** HTML typed into an answer no longer works on the results page.
- **A united quiz keeps all settings of the first quiz.** `time_limit`, `allow_skip_questions`, `marks` and `default_mark` used to be lost.
- **A registration field cannot change a user's internal data.** For example, a field named `Approved` let users in without approval.
- **A broken quiz file does not interrupt the current quiz.** If the new quiz cannot be read, the current one goes on.
- **The first question no longer appears after the last answer.**
- **The update check and the documentation link lead to this project.** The admin panel used to check the versions of the original WebQuiz.
- **`--version` shows the real version.** It was always `1.0.0`.

### Compatibility and updating

- **The command is now `testum`, not `webquiz`.** Change it in your scripts and shortcuts. The binaries are renamed too.
- **Environment variables start with `TESTUM_`.** Set `TESTUM_MASTER_KEY` instead of `WEBQUIZ_MASTER_KEY`; the old names do not work.
- **The settings file is now `testum.yaml`.** An existing `webquiz.yaml` is still read when there is no `testum.yaml`.
- **Installation with pip: the package is `testum` instead of `webquizplus`.** First run `pip uninstall webquizplus`, then `pip install testum`.
- **The Windows installer updates an installed WebQuiz in its folder.** It removes the old `webquiz.exe` and the Start menu shortcuts.
- **The installer needs 64-bit Windows 10 or newer.**
- **Set `language` if you need a particular one.** Without this line, the interface becomes English on a system that is neither Ukrainian nor Russian. To keep Ukrainian, add the line `language: uk` to `testum.yaml`.
- **If you replaced the logos, turn them on.** The files `static/img/top-left.png` and `top-right.png` are no longer shown by themselves: in the `appearance` section of `testum.yaml`, set `logo_left: "/img/top-left.png"` and `logo_right: "/img/top-right.png"`.
- **Check scripts that read the CSV files.** When the interface is in English, the column headers and results are now in English too.
- **Python 3.11 or newer is required.** Python 3.9 and 3.10 are no longer supported. This does not affect the installer and the binaries.
- **There is no ready file for Macs with an Intel processor anymore.** The macOS file works only on Apple Silicon (M1 and newer).
- **Check quizzes with your own code in `checker`.** Code with `format`, attributes starting with `_` (like `x._name`) or names starting with `__` is now rejected: the editor does not save it, and in an existing quiz the answer counts as wrong.
- **Write `show_answers_on_completion` without quotes.** The admin panel does not save a quiz with `"false"` or `"true"` in quotes.
