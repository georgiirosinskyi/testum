# Testum

A modern web-based quiz and testing system built with Python and aiohttp that allows users to take multiple-choice and text input tests with real-time answer validation and performance tracking.

## ✨ Features

- **Multi-Quiz System**: Questions loaded from `quizzes/` directory with multiple YAML files
- **Multiple Question Types**: Single choice, multiple choice, and text input questions with Python-based validation
- **Admin Interface**: Web-based admin app with master key authentication: a live overview of the current quiz and all participants (status, progress, points, grade, time, approval), quiz management, the archive of quiz runs, settings and access in one menu
- **Registration Approval**: Optional admin approval workflow for new registrations with real-time notifications; while waiting, users can correct their name and registration fields in a dialog opened by a click on their name
- **Question Randomization**: Configurable per-student question order randomization for fair testing
- **Question Grouping**: Keep related questions together during randomization with `stick_to_the_previous` attribute
- **Dynamic Answer Visibility**: Optional delayed answer reveal - show correct answers only after all students complete
- **Manual Answer Control**: Admin button to reveal answers immediately without waiting for all students
- **Dynamic Quiz Switching**: Real-time quiz switching with automatic server state reset
- **Config File Editor**: Web-based configuration editor with Form and YAML views, real-time validation
- **Real-time Validation**: Server-side answer checking with immediate feedback
- **Session Persistence**: Cookie-based user sessions for seamless experience
- **Connection Retry**: The quiz page repeats requests when the connection drops; answers and registrations are never counted twice
- **Performance Tracking**: Server-side timing for accurate response measurement
- **Data Export**: Automatic CSV export into a separate archive folder for every quiz run
- **AI Integration**: Use ChatGPT/Claude for analyzing quiz results and generating questions from existing materials
- **Responsive UI**: Clean light web interface for desktop and mobile
- **SSH Tunnel Support**: Optional public access via SSH reverse tunnel with auto-reconnect
- **Binary Distribution**: Standalone PyInstaller executable with auto-configuration
- **Comprehensive Testing**: 900+ Python tests (Selenium included) and frontend unit tests, run by a CI/CD pipeline
- **Flexible File Paths**: Configurable paths for quizzes, the archive (CSV files and logs of every quiz run) and static files

## 🚀 Quick Start

### Prerequisites

- Python 3.11-3.14
- Poetry (recommended) or pip
- Git
- Node.js 22.12+ (only to build the web pages from a git checkout; the PyPI package and the binaries ship them built)

### Installation with Poetry (Recommended)

1. **Clone the repository**
   ```bash
   git clone https://github.com/georgiirosinskyi/testum.git
   cd testum
   ```

2. **Install with Poetry**
   ```bash
   poetry install
   ```

3. **Build the web pages** (React + Ant Design, into `testum/ui/`)
   ```bash
   cd frontend && npm ci && npm run build && cd ..
   ```

4. **Run the server**
   ```bash
   testum           # Foreground mode
   testum -d        # Daemon mode
   ```

5. **Open your browser**
   ```
   http://localhost:8080
   ```

The server will automatically create necessary directories and files on first run.

### Alternative Installation with pip

1. **Clone and set up virtual environment**
   ```bash
   git clone https://github.com/georgiirosinskyi/testum.git
   cd testum
   python3 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

2. **Build the web pages** (React + Ant Design, into `testum/ui/`)
   ```bash
   cd frontend && npm ci && npm run build && cd ..
   ```

3. **Install the package with its dependencies**
   ```bash
   pip install -e .
   ```

4. **Run the server**
   ```bash
   testum
   ```

To only use Testum, without the source code, install it from PyPI (the web pages are already built there):

```bash
pip install testum
testum
```

Testum used to be called WebQuiz (the package `webquizplus`). To update, uninstall the old package first (`pip uninstall webquizplus`). The command is now `testum`, the environment variables start with `TESTUM_` instead of `WEBQUIZ_`, and an existing `webquiz.yaml` is still read when there is no `testum.yaml`.

The server will automatically create necessary directories and files on first run.

## 📁 Project Structure

```
testum/
├── pyproject.toml           # Poetry configuration and dependencies
├── .gitignore              # Git ignore rules
├── CLAUDE.md               # Project documentation
├── README.md               # This file
├── testum/                # Main package
│   ├── __init__.py        # Package initialization
│   ├── cli.py             # CLI entry point (testum command)
│   ├── server.py          # Server object and application setup
│   ├── handlers/          # HTTP and WebSocket handlers, one module per area
│   ├── session.py         # State of a quiz run and its users
│   ├── grading.py         # Answer checking, grades, final results
│   ├── validation.py      # Quiz and config validation
│   ├── run_writer.py      # CSV files and summary of the current run
│   ├── archive.py         # Archive of quiz runs
│   ├── quiz_library.py    # Quiz files and folders
│   ├── config.py, config_service.py    # Configuration: loading, saving, settings form
│   ├── checker.py, checker_runner.py   # Checkers of text questions
│   ├── tunnel.py, transfer.py          # SSH tunnel, file transfer between servers
│   ├── translations.py    # Interface texts and messages (uk/en)
│   ├── utils.py           # Shared helpers
│   ├── build.py           # PyInstaller binary build script
│   ├── binary_entry.py    # Binary executable entry point
│   ├── server_config.yaml.example  # Configuration example
│   ├── ui/                # Built web pages (npm run build, git-ignored)
│   └── templates/         # Small server-rendered pages
│       ├── quiz_selection_required.html   # Quiz selection prompt
│       └── template_error.html            # Error page template
├── frontend/               # Web pages: React + TypeScript + Ant Design 6, built with Vite
│   ├── quiz.html, admin.html   # Page entries
│   └── src/
│       ├── quiz/          # User quiz page (antd, same theme as the admin pages)
│       ├── admin/         # Admin app: menu, overview, quizzes, quiz editor
│       ├── files/         # Archive and settings sections of the admin app
│       └── shared/        # Login, API helpers, theme
├── tests/                  # Python and Selenium tests (test_*.py)
│   ├── conftest.py        # Test fixtures and configuration
│   └── snapshots/         # Recorded quiz runs for test_snapshots.py
├── docs/                   # User documentation (uk/, en/)
├── gh-pages/               # Download page and online documentation
├── installer/              # Windows installer (Inno Setup)
└── .github/
    ├── scripts/
    │   └── check_binary.py    # Starts a built binary and checks its pages
    └── workflows/
        ├── test.yml           # Tests
        ├── release.yml        # Release: binaries, PyPI, GitHub Release
        └── deploy-pages.yml   # GitHub Pages (started manually)

# Generated at runtime (excluded from git):
├── testum.yaml           # Configuration (auto-created)
├── quizzes/               # Quiz files directory
│   ├── default.yaml      # Default quiz (auto-created)
│   └── *.yaml            # Additional quiz files
├── archive/               # One folder per quiz run: CSV files, server.log, summary.json
└── static/                # Generated quiz page
```

## 🖥️ CLI Commands

The `testum` command provides several options:

```bash
# Start server in foreground (default)
testum

# Start server with admin interface (requires master key)
testum --master-key secret123

# Start server on a custom port
testum --port 9090

# Start server with custom directories
testum --quizzes-dir my_quizzes
testum --archive-dir /data
testum --static /var/www/quiz

# Combine multiple options
testum --master-key secret123 --quizzes-dir quizzes --archive-dir archive

# Set master key via environment variable
export TESTUM_MASTER_KEY=secret123
testum

# Start server as daemon (background)
testum -d
testum --daemon

# Stop daemon server
testum --stop

# Check daemon status
testum --status

# Show help
testum --help

# Show version
testum --version
```

### Key Options

- `--config`: Path to the YAML configuration file (default: `testum.yaml`, created on the first start; a `webquiz.yaml` from the time of the old name is used when there is no `testum.yaml`)
- `--master-key`: Enable admin interface with authentication
- `--port`: Port to listen on (default: `8080`)
- `--quizzes-dir`: Directory containing quiz YAML files (default: `./quizzes`)
- `--archive-dir`: Directory for the archive of quiz runs: one folder per run with its CSV files and log (default: `./archive`)
- `--static`: Directory for static files (default: `./static`)
- `--url-format`: Format of the access URLs in the admin panel (default: `http://{IP}:{PORT}/`)
- `-d, --daemon`: Run server in background (Linux and macOS only)
- `--stop`: Stop daemon server
- `--status`: Check daemon status

### Daemon Mode Features

Daemon mode works on Linux and macOS only.

- **Background execution**: Server runs independently in background
- **PID file management**: Automatic process tracking via `testum.pid`
- **Graceful shutdown**: Proper cleanup on stop
- **Status monitoring**: Check if daemon is running
- **Log preservation**: The log of every quiz run is in its archive folder (`archive/<run>/server.log`)

## 🚀 Release Management

A release is prepared locally and built by GitHub Actions, started with a button. The workflow commits nothing to the repository.

### Creating a New Release

1. **Prepare the version.** Run `/release-notes` in Claude Code. It writes the section of the new version in `CHANGELOG.md` from the changes since the last release, sets the version in `pyproject.toml` and `testum/__init__.py`, commits the three files as `Version X.Y.Z` and puts the tag `vX.Y.Z` on the commit. All of this can be done by hand too; the section starts with `## X.Y.Z — YYYY-MM-DD`
2. **Read the section**: it becomes the text of the GitHub release
3. **Push the commit to `master` and the tag**: `git push origin vX.Y.Z`. The tag alone does not start anything
4. **Start the build**: GitHub → Actions → "Release and Deploy to PyPI" → "Run workflow", choose the tag `vX.Y.Z`. The version comes from the tag

The workflow then:
- Checks that the version of the tag is the version in both files, `CHANGELOG.md` has its section, the commit is in `master`, and neither GitHub nor PyPI has this version yet
- Runs the tests (the same jobs as the **Tests** workflow) and, at the same time, builds the binaries and checks that each one starts, and builds the Windows installer
- Builds the Python package and the PDF documentation
- Creates a draft of the GitHub release with all the files, publishes the package to PyPI, then publishes the release

A run that was cancelled or failed before the PyPI upload leaves at most a draft of the release: start it again on the same tag. If the code needs a fix, commit it and move the tag (`git tag -f`, `git push -f origin vX.Y.Z`). If it failed after the upload, use "Re-run failed jobs" in the same run, because PyPI does not accept a version twice.

### What's included in GitHub Releases

Each release automatically includes:
- 📦 **Python wheel package** (`.whl` file)
- 📋 **Source distribution** (`.tar.gz` file)
- 🖥️ **Zipped binaries** for Linux, macOS Intel, macOS Apple Silicon and Windows
- 💿 **Windows installer** (`testum-windows-setup.exe`)
- 📖 **PDF documentation** in Ukrainian and English
- 📝 **Release notes**: the section from `CHANGELOG.md` and the installation instructions from `.github/release_install.md`

### Prerequisites for Release Deployment

Repository maintainers need to set up:
- A trusted publisher for the `testum` project on PyPI that points to this repository and `release.yml` (no API token is needed)
- `GITHUB_TOKEN` is automatically provided by GitHub Actions

## 🧪 Testing

Run the comprehensive test suite:

```bash
# With Poetry
poetry run pytest

# Or directly
pytest tests/

# Run with verbose output
pytest tests/ -v

# Run in parallel with 4 workers
pytest tests/ -v -n 4

# Run specific test file
pytest tests/test_admin_api.py
pytest tests/test_registration_approval.py

# Frontend unit tests (Vitest)
cd frontend && npm test
```

The Python tests use the built pages, so run `npm run build` in `frontend/` first.

### Test Coverage

The project has **900+ Python tests** in more than 70 files, covering among other things:

- **CLI and Directory Creation**: Directory and file creation
- **Admin API**: Admin interface and authentication
- **Admin Quiz Management**: Quiz switching and management
- **Admin Quiz Editor**: Wizard mode quiz creation with randomize_questions and show_answers_on_completion
- **Quiz Folders**: Creating, renaming and deleting folders and subfolders, the folder list, quizzes in the selected folder, name-only file names (`test_quiz_folders.py`, `test_selenium_quiz_editor.py`)
- **Config Management**: Config editor, validation, and form-based JSON updates
- **Registration Approval**: Approval workflow, timing and editing the data while waiting; answers and skips are refused until the approval
- **Checker Safety**: Forbidden names in checkers, an endless checker does not stop the server (`test_checker_safety.py`)
- **CSV Safety**: Answers stay in memory until written, one writer at a time, answers arriving during a quiz switch (`test_csv_flush_safety.py`)
- **Archive** (`test_archive.py`, `test_selenium_files_page.py`): Run folders, summary, per-run log, archive API, quiz file download, resizing the CSV viewer
- **Admin Overview**: Live participant records on the admin WebSocket and the overview page (`test_admin_overview_websocket.py`, `test_selenium_admin_overview.py`)
- **SSH Tunnel**: Key generation, config fetch, connect/disconnect (`test_tunnel.py`)
- **File Transfer**: Sending files between servers through the tunnel (`test_transfer.py`, `test_transfer_api.py`)
- **Network Access**: Local network restriction and proxy header handling
- **Index Generation**: Template generation tests
- **Registration Fields**: Custom registration fields
- **Registration Field Values**: Fields with a list of values (`test_registration_field_options.py`)
- **Settings Export/Import**: The settings form as a YAML file and back (`test_config_export_import.py`)
- **Projector Page**: The access addresses for a projector or a TV (`test_ui_pages.py`, `test_selenium_admin_overview.py`)
- **Show Right Answer**: Answer display functionality
- **Show Answers on Completion**: Dynamic answer visibility after all students complete
- **Integration Tests**: Multiple choice, multiple answers
- **Selenium Tests**: End-to-end browser testing
- **Auto-Advance**: Automatic progression behavior

GitHub Actions runs the tests on every push and pull request to `master`: Python 3.11, 3.12 and 3.13 without a browser (coverage on 3.11), and the Selenium tests in a separate `selenium` job.

## 🔥 Stress Testing

Stress testing has been moved to a separate project for better maintainability and independent versioning.

### Installation

```bash
# Install from PyPI
pip install webquiz-stress-test

# Or download pre-built binaries from releases
# https://github.com/oduvan/webquiz-stress-test/releases
```

### Quick Start

```bash
# Basic test with 10 concurrent users
webquiz-stress-test

# Heavy load test with 100 users
webquiz-stress-test -c 100

# Test custom server
webquiz-stress-test -u http://localhost:9000 -c 50
```

### Features

- Concurrent client simulation with configurable users
- Realistic user behavior (random delays, page reloads)
- Randomized quiz support
- Approval workflow testing
- Detailed performance statistics
- Multi-platform binaries (Linux, macOS, Windows)

### Documentation

For complete documentation, see the [webquiz-stress-test repository](https://github.com/oduvan/webquiz-stress-test).

## 📋 Configuration Format

### Quiz Files

Questions are stored in YAML files in the `quizzes/` directory. The server automatically creates a `default.yaml` file if the directory is empty.

**Example quiz file** (`quizzes/math_quiz.yaml`):

```yaml
title: "Mathematics Quiz"
randomize_questions: true  # Set to true to randomize question order for each student (default: false)
questions:
  - question: "What is 2 + 2?"
    options:
      - "3"
      - "4"
      - "5"
      - "6"
    correct_answer: 1  # 0-indexed (option "4")

  - question: "What is 5 × 3?"
    options:
      - "10"
      - "15"
      - "20"
      - "25"
    correct_answer: 1  # 0-indexed (option "15")
```

**Question Randomization:**
- Set `randomize_questions: true` in your quiz YAML to give each student a unique question order
- Each student receives a randomized order that persists across sessions
- Helps prevent cheating and ensures fair testing
- Default is `false` (questions appear in YAML order)

**Time Limit, Skipping and Grades:**
- `time_limit: 300` - countdown for the whole test in seconds; when time is up, the test finishes and unanswered questions count as wrong (default: `0`, no limit). The server enforces it as well (10 s grace), and a page reload keeps the timer
- `allow_skip_questions: true` - users can skip questions and return to them via the numbered navigation bar (default: `false`); an answered question cannot be answered again
- `marks` - list of `{grade, min_score}` rules converting the percentage of earned points into a grade shown on the results screen and in the users CSV (default: 5 from 95%, 4 from 80%, 3 from 60%); `default_mark` is the grade below every rule (default: 2)

**Quiz Switching:**
- Switching or restarting the quiz reloads the quiz pages students still have open within a few seconds
- Every request from the quiz page carries the quiz version; answers from a page of another quiz are refused, so they are never stored for the new quiz's questions

**Copy Protection:**
- Question text and answer options cannot be selected or copied by students
- Prevents sharing quiz content via copy-paste

**Question Grouping (stick_to_the_previous):**
- Use `stick_to_the_previous: true` on questions that should stay adjacent to their predecessor during randomization
- Useful for reading passages followed by related questions
- Groups are shuffled as units while preserving internal order
- Example: Q1→Q2(sticky)→Q3(sticky) always appear together as [Q1,Q2,Q3]
- First question cannot have this flag (no previous question)
- Admin panel shows 🔗 indicator on grouped questions

**Question Points:**
- Each question can have a custom point value using the `points` field (default: 1)
- Points may be whole or decimal numbers with **at most two decimal places** (e.g. `0.5`, `1.25`, `2.75`)
- Points must be greater than 0. A value with more than two decimals (e.g. `1.234`) is rejected when the quiz is saved
- The admin quiz editor refuses such a value with a message naming the question, so nothing is rounded silently
- Points are tracked and displayed in:
  - Admin overview: shows earned points / total points for each user
  - Final results: displays points earned along with correct/incorrect count (while correct answers are hidden, the question list shows only what each question is worth)
  - Users CSV: only as the grade, which is calculated from the percentage of points
- Questions worth something other than 1 point show a trophy indicator (🏆) during the quiz

Example:
```yaml
questions:
  - question: "Easy question"
    options:
      - "A"
      - "B"
      - "C"
      - "D"
    correct_answer: 0
    # points: 1  (default, can be omitted)

  - question: "Hard question worth 3 points"
    options:
      - "X"
      - "Y"
      - "Z"
    correct_answer: 2
    points: 3  # This question is worth 3 points

  - question: "Easy question worth half a point"
    options:
      - "Yes"
      - "No"
    correct_answer: 0
    points: 0.5  # Decimal points are allowed (up to 2 decimals)
```

**Text Input Questions:**

In addition to multiple choice questions, you can create text input questions where students type their answer. Questions with `checker` field are automatically detected as text input questions:

```yaml
questions:
  - question: "What is 2+2?"
    default_value: ""           # Initial value shown in textarea
    correct_value: "4"          # Shown when answer is wrong (if show_right_answer is true)
    checker: |                  # Python code to validate the answer
      assert user_answer.strip() == '4', 'Expected 4'
    points: 1

  - question: "Calculate sqrt(16)"
    correct_value: "4.0"
    checker: |
      result = float(user_answer)
      assert abs(result - math.sqrt(16)) < 0.01, f'Expected 4, got {result}'
    points: 2
```

**Text Question Fields:**
- `question` - Question text (required)
- `checker` - Required to identify as text question (can be empty for exact match)
- `default_value` - Initial value shown in textarea (optional)
- `correct_value` - Correct answer shown when student is wrong (optional)
- `points` - Points for correct answer, a number > 0 with at most 2 decimals (default: 1)

**Checker Code:**
- Uses variable `user_answer` (the student's text input)
- Available: `math` module (use `math.sqrt`, `math.sin`, etc.)
- Available helper functions:
  - `to_int(str)` - Convert string to integer (strips whitespace)
  - `distance(str)` - Parse distance with units: "2000", "2000m", "2км", "2km" all return 2000
  - `direction_angle(str)` - Parse direction angle: "20" returns 2000, "20-30" returns 2030
- If checker raises any exception, the answer is marked incorrect
- If no checker is provided, exact match with `correct_value` is used (with whitespace stripped)
- The checker runs in a separate process with a 5 second limit: an endless loop marks the answer incorrect instead of stopping the server
- A checker cannot use `import`, attributes starting with `_` (like `x.__class__`), names starting with `__`, `format`/`format_map`/`mro` or frame/code attributes (`gi_*`, `f_*`, `co_*`, `tb_*`); the quiz editor rejects such code

**Checker Templates:**

You can configure reusable checker templates in your `testum.yaml`:

```yaml
checker_templates:
  - name: "Exact Match"
    code: "assert user_answer.strip() == 'expected', 'Wrong answer'"
  - name: "Numeric Check"
    code: "assert float(user_answer) == 42, 'Expected 42'"
  - name: "Contains Check"
    code: "assert 'keyword' in user_answer.lower(), 'Must contain keyword'"
```

Templates appear in the admin quiz editor for easy insertion.

### Server Configuration

Optional server configuration file (`testum.yaml`):

```yaml
language: en  # Interface language (quiz page and admin panel): "uk" (Ukrainian, default) or "en" (English)
question_navigation: false  # Question buttons on the quiz page when the quiz does not allow skipping

server:
  host: "0.0.0.0"
  port: 8080
  include_ipv6: false  # Include IPv6 addresses in network interfaces list
  url_format: "http://{IP}:{PORT}/"  # URL format for admin panel (use {IP} and {PORT} placeholders)

registration:
  approve: false           # Set to true to require admin approval
  username_label: ""       # Custom username field label (empty = use language default)
  fields:                  # Extra fields shown on the registration form
    - Grade
    - School
  disabled_fields:         # Fields preserved in config but hidden from the form
    - Teacher              # Toggle on/off in the admin Settings section
  field_options:           # Values to choose from (a drop-down list, in this order) instead of typing
    Grade: ["9", "10", "11"]

appearance:                # Background of the user quiz page (admin Settings: color or image)
  background_color: "#1f2937"   # Hex color, default dark
  background_image: ""          # e.g. /imgs/background.jpg (file in quizzes/imgs/) or https:// URL; empty = color only

admin:
  master_key: "secret"     # Key for the admin interface
  trusted_ips:             # Addresses that open the admin interface without the key
    - "127.0.0.1"          # Default: only this computer
```

All configuration sections are optional and have sensible defaults. `trusted_ips` takes exact addresses (no ranges) and replaces the default, so keep `127.0.0.1` in the list; only addresses of a private network work.

Answer visibility (`show_right_answer`, `show_answers_on_completion`) is set in each quiz file, not here.

### Language

The interface language can be set via the `language` option in `testum.yaml`:

- `language: uk` (default) — Ukrainian interface
- `language: en` — English interface

This affects all user-facing text: registration form, quiz buttons, progress indicators, error messages, and results display, as well as the admin panel (overview, quizzes, archive, settings, access) and the messages of the admin API. The setting is hot-reloadable — changes are applied immediately when saved via the admin panel without requiring a server restart (an open admin page switches language after a reload).

### Answer Visibility Options

Testum offers flexible control over when students can see correct answers:

- **`show_right_answer: true`** (default): Students see correct answers immediately after submitting each question
- **`show_right_answer: false`**: Correct answers are completely hidden during the quiz and on the final results page
- **`show_answers_on_completion: true`**: Works with `show_right_answer: false` to reveal answers dynamically:
  - Answers remain hidden until ALL students complete the quiz
  - Users see a waiting message; the results page checks every 5 s and shows the answers by itself, without a reload
  - Once all students finish, correct answers become visible
  - If new students register, answers are hidden again until everyone completes
  - In approval mode, only approved students count toward completion

**Example Use Case**: Useful for collaborative learning environments where you want students to discuss answers together after everyone has completed the quiz independently.

### Final Results Display

By default, the results screen shows the score summary and a table listing each question with the student's answer. You can hide the question list:

- **`show_final_list: true`** (default): Shows score summary and question-by-question results table
- **`show_final_list: false`**: Shows only the score summary (e.g., "3/5 (60%)")

This is a quiz-level setting configured in the quiz YAML file:
```yaml
show_final_list: false
```

### Connection Drops

The student quiz page keeps working through short network drops (unstable classroom Wi-Fi, a tunnel that reconnects):

- A request that fails because of the connection (network error, no response within 15 seconds, or `502`/`503`/`504` from a proxy or the tunnel) is repeated after 1, 2 and 4 seconds, then every 5 seconds, until the server answers
- While the page waits, a yellow banner at the top says the connection is lost; it disappears once the request gets through
- The chosen answer is locked while it is being sent, so the repeated request always carries the same answer
- A page opened or reloaded while the server is unreachable waits on the loading screen instead of showing the registration form
- The answer waits for the question-start request of the same question, so question timing stays correct

Repeated requests are safe on the server side, even when the first attempt got through and only the response was lost:

- **`POST /api/submit-answer`**: the same answer to an already answered question returns the stored result (same `is_correct`, `time_taken`, and so on) without recording anything; a different answer to an answered question is rejected with `409` (or `403`/`400` in randomized quizzes, as before)
- **`POST /api/register`**: the page sends a random `registration_token`; a repeated registration with the same token returns the user created by the first attempt instead of failing with "username already exists"
- **`POST /api/question-start`**: a notice for a question the student already answered is ignored, so it cannot restart timing

A malformed request to these endpoints (not a JSON object, a missing field, a wrong type, for example text as the answer to a choice question) gets `400` and records nothing. The `user_id` from registration is a random 32-character string: whoever knows it acts as that user, so treat it as a secret.

### SSH Tunnel for Public Access

Testum can expose your local server to the internet via an SSH reverse tunnel, making it accessible from a public URL. This is useful for:
- Running quizzes from a local computer without port forwarding
- Temporary public access without dedicated hosting
- Classroom environments where students connect from outside the network

**Configuration** (`testum.yaml`):

**Option 1: Fetch config from server**
```yaml
tunnel:
  server: "tunnel.example.com"          # SSH tunnel server hostname
  public_key: "keys/id_ed25519.pub"     # Path to SSH public key (auto-generated if missing)
  private_key: "keys/id_ed25519"        # Path to SSH private key (auto-generated if missing)
  # Config will be fetched from https://tunnel.example.com/tunnel_config.yaml
```

**Option 2: Local config (bypasses server fetch)**
```yaml
tunnel:
  server: "tunnel.example.com"
  public_key: "keys/id_ed25519.pub"
  private_key: "keys/id_ed25519"
  socket_name: "my-quiz-socket"      # Optional: Fixed socket name (default: random 6-8 chars)
  config:  # Optional: Provide locally to skip fetching from server
    username: "tunneluser"
    socket_directory: "/var/run/tunnels"
    base_url: "https://tunnel.example.com/tests"
```

**How it works:**

1. **Automatic Key Generation**: If keys don't exist, Testum automatically generates ED25519 SSH key pairs
2. **Admin Control**: Navigate to the admin panel to see the tunnel status
3. **Copy Public Key**: Copy the generated public key and add it to `~/.ssh/authorized_keys` on your tunnel server
4. **Connect**: Click the "Connect" button in the admin panel to establish the tunnel
5. **Public URL**: Once connected, a public URL will be displayed (e.g., `https://tunnel.example.com/tests/a3f7b2/`)
6. **Auto-Reconnect**: If the connection drops, Testum automatically attempts to reconnect

**Server Requirements:**
- The tunnel server must be configured to support Unix domain socket forwarding
- The server should provide a `tunnel_config.yaml` endpoint at `https://[server]/tunnel_config.yaml` with:
  ```yaml
  username: tunneluser
  socket_directory: /var/run/tunnels
  base_url: https://tunnel.example.com/tests
  ```

**Security Notes:**
- SSH keys are generated with no passphrase for automated connection
- Keys are stored with proper permissions (600 for private key)
- Connection is admin-initiated (no auto-connect on startup)
- Connection status is shown in real-time via WebSocket
- Tunnel traffic reaches Testum from `127.0.0.1`. Proxy headers (`X-Forwarded-For`, `X-Real-IP`) are trusted only from loopback connections, and the **last** `X-Forwarded-For` entry is used, because the proxy appends the real address. Visitors through the tunnel therefore count as public IPs and cannot open admin pages.
- With a fixed `socket_name`, a reconnect can fail for a few minutes: the tunnel server keeps the old socket file until its cleanup job removes it (every 5 minutes). Setting `StreamLocalBindUnlink yes` in the server's sshd config avoids this.

### Sending Files Between Servers

Servers connected to the **same tunnel server with the same SSH user** (one socket directory, e.g. all computers of one school) can send quizzes and archive records (whole run folders) to each other through the tunnel.

1. Give every server a fixed, unique `socket_name` (e.g. `room-12`) and connect the tunnel on both.
2. **Sender**: open the admin **Quizzes** section (`/admin/quizzes`) or **Archive** section (`/admin/archive`), tick the quizzes or records, type the name of the other server and click **Send**. Only a list of the files is sent at this point. The **Send files to another server** panel is shown only while the tunnel is connected.
3. **Receiver**: the admin **Quizzes** and **Archive** sections show the request (the Quizzes menu item gets a badge). For every file it shows what is already there and lets the admin choose what to do (see below), then **Accept** / **Reject**.
4. On **Accept**, the receiver downloads the files from the sender as chosen. The sender's panel shows the answer.

Images and attachments used by a quiz (`image`, image `options` and `file` fields, from `quizzes/imgs/` and `quizzes/attach/`) are added to the request automatically. Files that a quiz references but that do not exist on the sender are skipped.

Choosing what happens to each file:
- Quizzes, images, attachments and archive records are saved under their own name. A record is sent as `<run>.zip` (built on the fly with fixed timestamps, so identical runs have the same checksum) and unpacked into a folder of the receiver's archive; a renamed record gets the sender name at the end (`2026-10-15-143005-math-room-12`).
- For every file the receiver shows one case and a default action. The sender sends a SHA-256 checksum of every file, so the receiver can tell whether its own file has the same content.

| Case | Possible actions | Default |
|---|---|---|
| New file (no file with this name) | Save, Rename, Skip | Save |
| The same file already exists | Replace, Rename, Skip | Skip |
| A different file with this name exists | Replace, Rename, Skip | Rename |
| The running server uses this file (current archive record, active quiz) | Rename, Skip | Rename |

- **Rename** suggests a free name (`room-12_map.png`, then `_2`, `_3`, …); the admin can change it.
- Choices are checked before anything is downloaded. If a choice is not possible (for example, the new name already exists), nothing is saved and the request stays open.
- If an image or attachment is saved under a new name, the received quiz is updated to point to it (comments and formatting are kept). A skipped image keeps the quiz's original reference.

Rules and limits:
- Both servers must stay connected until the receiver accepts. A request expires after 30 minutes.
- Only `.yaml`/`.yml` quizzes, archive records and the images (`.png`, `.jpg`, `.jpeg`, `.gif`, `.bmp`, `.svg`, `.webp`) and attachments of sent quizzes; at most 100 files per request (images and attachments included) and 50 MB per file.
- All traffic goes through the public tunnel URL (`https://[server]/start/[name]/api/transfer/...`). A request carries a random token; the sender serves only the offered files, only with this token, and only until the request is answered or expires. The receiver downloads only from its own tunnel server, so files can only come from a server connected with a key of the same SSH user.

## 📊 Data Export

Every quiz switch or restart starts a new **archive record**: a folder `archive/YYYY-MM-DD-HHMMSS-<quiz>/` with
everything of that run — `answers.csv`, `users.csv`, the optional `answers_with_users.csv`, `server.log` (the log
of the run; the first run after a start also holds the startup information) and `summary.json` (numbers for the
admin **Archive** table). Old `data/` and `logs/` folders of earlier versions are left as they are.

**Example:** `archive/2026-10-15-143005-math_quiz/answers.csv`

```csv
Дата і час,ПІБ,Питання,Відповідь,Правильна відповідь,Результат,Витрачено часу
15.10.2026 14:31:20,student1,What is 2 + 2?,4,4,Вірно,00:00:03
15.10.2026 14:31:32,student1,What is 5 × 3?,10,15,Помилка,00:00:12
```

The headers and the results `Вірно` (correct) / `Помилка` (wrong) are always in Ukrainian. The columns are: date and
time, **user name**, question, answer, correct answer, result, time taken (HH:MM:SS). The file contains names, so it is
not anonymous.

`users.csv` contains user statistics:

```csv
№,ПІБ,School,Оцінка,Витрачено часу,Дано відповідей,Правильні відповіді,Всього питань,Старт тесту,Завершення тесту
1,student1,Lyceum 1,4,00:12:46,5,4,5,15.10.2026 14:31:05,15.10.2026 14:43:51
```

The columns are: number, user name, the registration fields, grade, time taken (HH:MM:SS), answers given, correct
answers, questions in the quiz, start and end of the test.

### Extra answers-with-users CSV (per-answer rows with user info)

If you set `extra_answers_with_users_csv: true` in `testum.yaml`, a **third**
CSV file `answers_with_users.csv` is generated in the run folder. It has one row
per submitted answer (like the answers CSV) but the user-identifying columns
(`user_id`, `username`, and any registration fields configured under
`registration.fields`) are prepended to each row. This avoids having to join
the two existing CSVs in a spreadsheet or analysis tool.

**Example:** `archive/2026-10-15-143005-math_quiz/answers_with_users.csv`

```csv
user_id,username,school,question,selected_answer,correct_answer,is_correct,time_taken_seconds
123456,student1,Lyceum 1,"What is 2 + 2?","4","4",True,3.45
123456,student1,Lyceum 1,"What is 5 × 3?","15","15",True,2.87
```

The option is hot-reloadable — toggling it on or off takes effect on the next
quiz switch or quiz restart.

CSV files are created with proper escaping and include all user response data. Files are flushed periodically (every 5 seconds) to ensure data persistence.

## 🎨 Customization

### Adding Your Own Quizzes

1. **Create a YAML file** in the `quizzes/` directory
   ```bash
   # Example: quizzes/science_quiz.yaml
   ```

2. **Add your questions** following the format:
   ```yaml
   title: "Science Quiz"
   questions:
     - question: "What is H2O?"
       options:
         - "Water"
         - "Hydrogen"
         - "Oxygen"
         - "Salt"
       correct_answer: 0
   ```

3. **Switch to your quiz** via the admin interface
   - Access `/admin` with your master key
   - Select your quiz from the dropdown
   - Click "Switch Quiz"

### Admin Interface

Enable admin features with a master key:

```bash
testum --master-key secret123
```

Admin app (one page with a menu at the top):
- `/admin/` - **Overview**: the current quiz (switch, restart, edit, open answers) and a live table of all participants with status, progress per question, points, grade, time left and approval buttons; a click on a row shows each answer the participant gave next to the correct one
- `/admin/quizzes` - Quiz files as a tree by folders (the `quizzes` folder itself on top, empty folders too), with question count, points, time limit and settings of each quiz: switch, edit, duplicate, unite, delete, download quiz sets; create, rename and delete folders and subfolders, a new quiz goes into the selected folder (the file name field takes the name alone)
- `/admin/archive` (also `/files/`, `/admin/files`) - Archive: every quiz run with its date, quiz, number of questions and users, share of correct answers and average time per question; a record expands to its files under readable names (answers, users, server log last): view (a resizable window you can drag by its title, as wide as the table up to 90% of the screen; CSV tables can be filtered by question and by user, refreshed while the quiz runs and opened in a new browser window that keeps the filters in its address), download CSV or XLSX, or download all files of the record as one zip; sending records to another server
- `/admin/settings` - Configuration (form or YAML); the form settings can be exported to `testum-settings.yaml` and imported into the form on another server
- `/admin/access` - URLs for other devices and the SSH tunnel; **For the projector** opens `/admin/projector`, one local network address in huge letters with a QR code for a projector or a TV

The admin panel automatically detects when the package has been updated while the server is running and displays a "Restart Required" notification, prompting you to restart the server to use the new version.

### Styling

- The pages live in `frontend/` (React + Ant Design 6, light theme set in `frontend/src/shared/AppProvider.tsx` for every page); the quiz page styles its answer options in `frontend/src/quiz/quiz.css`
- Responsive design works on mobile and desktop
- `static/index.html` is regenerated from the built page on every quiz switch

## 🛠️ Development

### Building Binary Executable

Create a standalone executable with PyInstaller:

```bash
# Build binary
poetry run build_binary

# Or directly
python -m testum.build

# The binary will be created at:
./dist/testum

# Run the binary
./dist/testum
./dist/testum --master-key secret123
```

The binary includes the built web pages, templates and configuration examples, with automatic directory creation on first run. Build the frontend first (`cd frontend && npm ci && npm run build`); `build_binary` stops with a message if `testum/ui/` is missing.

### Frontend Development

The web pages are a Vite multi-page app in `frontend/`:

```bash
cd frontend
npm ci            # install exact versions from package-lock.json
npm run dev       # dev server on http://localhost:5173 (proxies /api and /ws to TESTUM_URL, default http://localhost:8080)
npm test          # Vitest unit tests
npm run build     # type-check and build into ../testum/ui/
```

Open `http://localhost:5173/admin.html` (or `quiz.html`) while the Python server runs. The server serves the built files from `/ui/`, puts each page's data into `window.__TESTUM__` and writes the quiz page into `static/index.html`.

### Key Technical Decisions

- **Multi-quiz system**: Questions loaded from `quizzes/` directory with YAML files
- **Master key authentication**: Admin endpoints protected with decorator-based authentication
- **Server-side timing**: All timing calculated server-side for accuracy
- **Server-side question randomization**: Random question order generated server-side, stored per-user, ensures unique randomized order for each student with session persistence
- **Middleware error handling**: Clean error management with proper HTTP status codes
- **CSV module usage**: Proper escaping for data with commas/quotes
- **Archive folders**: Every quiz run has its own folder named by date, time and quiz, so results are never overwritten
- **Dynamic quiz switching**: Complete server state reset when switching quizzes
- **WebSocket support**: Real-time updates for the admin pages
- **Binary distribution**: PyInstaller for standalone executable with auto-configuration

### Architecture

- **Backend**: Python 3.11-3.14 with aiohttp async web framework
- **Frontend**: React 19 + TypeScript + Ant Design 6 (all pages), built with Vite into the Python package
- **Storage**: In-memory with periodic CSV backups (5-second intervals)
- **Session Management**: Cookie-based with server-side validation
- **Real-time Features**: WebSocket for the admin overview and notifications

## 🐛 Troubleshooting

### Common Issues

**Port already in use:**
```bash
# Kill process using port 8080
lsof -ti:8080 | xargs kill -9
```

**Virtual environment issues:**
```bash
# Recreate virtual environment
rm -rf venv
python3 -m venv venv
source venv/bin/activate
pip install poetry==2.5.3
poetry install
```

**Quiz not loading:**
- Check that quiz YAML files have valid syntax
- Verify `quizzes/` directory exists and contains `.yaml` files
- Check server logs for errors
- New quiz files appear in the admin panel without a server restart; reload the page if it was open

**Admin interface not accessible:**
- Ensure you started server with `--master-key` option
- Or set `TESTUM_MASTER_KEY` environment variable
- Check that you're using the correct master key
- After 10 wrong keys within a minute, login from that IP address is refused (`429`) until the minute passes

**Tests failing:**
- Always run tests in virtual environment: `source venv/bin/activate`
- Install test dependencies: `poetry install`
- Use parallel testing: `pytest tests/ -v -n 4`

**Daemon not stopping:**
```bash
# Check status
testum --status

# Force kill if needed
cat testum.pid | xargs kill -9
rm testum.pid
```

## 📝 License

MIT, see [LICENSE](LICENSE). Testum started as a fork of [WebQuiz](https://github.com/oduvan/webquiz) by Oleksandr Liabakh.

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

## 📞 Support

For questions or issues:
- Check the server log of the quiz run (`archive/<run>/server.log`, also in the admin **Archive** section)
- Run the test suite to verify setup
- Review this README and `CLAUDE.md` for detailed documentation
