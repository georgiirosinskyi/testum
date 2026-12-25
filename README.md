# Testum

**English** | [Українська](https://github.com/georgiirosinskyi/testum/blob/master/README.uk.md)

[![PyPI](https://img.shields.io/pypi/v/testum)](https://pypi.org/project/testum/)
[![Tests](https://github.com/georgiirosinskyi/testum/actions/workflows/test.yml/badge.svg)](https://github.com/georgiirosinskyi/testum/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/georgiirosinskyi/testum/blob/master/LICENSE)

Testum runs quizzes on a local network. You start the program on your computer, and users open the quiz in a browser on a phone or a computer. No internet is needed, and the results stay with you.

![A quiz question](https://raw.githubusercontent.com/georgiirosinskyi/testum/master/docs/imgs/en/quiz_question.png)

The interface is in English and Ukrainian. It follows the language of your system; you can change it in **Settings**.

## Features

- **Different questions**: one or several correct answers, text answers, images and files.
- **Live progress**: who is on which question, points, grade, time and the answers of every user.
- **Flexible rules**: time limit, random question order, skipping questions, your own grading scale.
- **Access control**: your own registration fields and approval of users by the administrator.
- **Quiz editor in the browser**: visual or YAML, with quizzes sorted into folders.
- **Archive of results**: every run is stored separately, with export to CSV and XLSX.
- **Survives connection drops**: the page repeats requests by itself, answers are neither lost nor counted twice.
- **Access over the internet** when you need it: through an SSH tunnel and your own server.

## Screenshots

The administrator follows the quiz live:

![Admin panel: overview of the current quiz](https://raw.githubusercontent.com/georgiirosinskyi/testum/master/docs/imgs/en/admin_overview.png)

| Results of a user | Address and QR code for a projector |
|---|---|
| ![Results of a user](https://raw.githubusercontent.com/georgiirosinskyi/testum/master/docs/imgs/en/done_default_test.png) | ![Address and QR code for a projector](https://raw.githubusercontent.com/georgiirosinskyi/testum/master/docs/imgs/en/admin_projector.png) |
| **Quiz editor** | **Quizzes in folders** |
| ![Quiz editor](https://raw.githubusercontent.com/georgiirosinskyi/testum/master/docs/imgs/en/edit_quiz.png) | ![Quizzes in folders](https://raw.githubusercontent.com/georgiirosinskyi/testum/master/docs/imgs/en/admin_quizzes.png) |
| **Archive of results** | **Settings** |
| ![Archive of results](https://raw.githubusercontent.com/georgiirosinskyi/testum/master/docs/imgs/en/admin_archive.png) | ![Settings](https://raw.githubusercontent.com/georgiirosinskyi/testum/master/docs/imgs/en/admin_settings.png) |

## Installation

Download a file from the [releases page](https://github.com/georgiirosinskyi/testum/releases/latest). It does not need Python.

| System | File |
|---|---|
| Windows 10 or newer, installer (recommended) | `testum-windows-setup.exe` |
| Windows 10 or newer, portable | `testum-windows.exe.zip` |
| macOS (Apple Silicon) | `testum-macos-apple-silicon.zip` |
| Linux (x86_64) | `testum-linux.zip` |

Or install it with pip (Python 3.11–3.14):

```bash
pip install testum
testum
```

The system may warn about an unknown program. What to do on Windows and macOS is described in [First Run](https://github.com/georgiirosinskyi/testum/blob/master/docs/en/020_first.md).

## The first quiz

1. Start Testum and open the admin panel on the same computer: <http://localhost:8080/admin/>. It needs no key there.
2. In **Quizzes**, choose the example `default.yaml` or create your own quiz.
3. In **Access**, take the address for the users. You can show it on a projector together with a QR code.
4. Approve users and follow the quiz in **Overview**.
5. Download the results in **Archive**.

A quiz is a plain YAML file in the `quizzes` folder, so you can also write it in a text editor:

```yaml
title: "Geography"
questions:
  - question: "What is the capital of France?"
    options: ["London", "Paris", "Rome"]
    correct_answer: 1   # counted from 0
```

## Documentation

| Section | What it covers |
|---|---|
| [First Run](https://github.com/georgiirosinskyi/testum/blob/master/docs/en/020_first.md) | Installation, launch options, moving from WebQuiz, troubleshooting |
| [Admin Panel](https://github.com/georgiirosinskyi/testum/blob/master/docs/en/030_admin.md) | Overview, quizzes, archive, access, sending files between servers |
| [Configuration](https://github.com/georgiirosinskyi/testum/blob/master/docs/en/040_config.md) | The `testum.yaml` file: registration, language, port, tunnel |
| [Quiz Format](https://github.com/georgiirosinskyi/testum/blob/master/docs/en/050_quiz_format.md) | All question types and quiz settings |
| [AI Usage](https://github.com/georgiirosinskyi/testum/blob/master/docs/en/060_ai_usage.md) | Creating quizzes and analyzing results |
| [Raspberry Pi](https://github.com/georgiirosinskyi/testum/blob/master/docs/en/090_raspberry.md) | A separate device for quizzes |

Every [release](https://github.com/georgiirosinskyi/testum/releases/latest) has the documentation as PDF. Changes between versions are in the [CHANGELOG](https://github.com/georgiirosinskyi/testum/blob/master/CHANGELOG.md).

## Contributing

Building from source, tests and releases are described in [CONTRIBUTING.md](https://github.com/georgiirosinskyi/testum/blob/master/CONTRIBUTING.md). Report bugs and ideas in [Issues](https://github.com/georgiirosinskyi/testum/issues).

## License

[MIT](https://github.com/georgiirosinskyi/testum/blob/master/LICENSE). Testum started as a fork of [WebQuiz](https://github.com/oduvan/webquiz) by Oleksandr Liabakh.
