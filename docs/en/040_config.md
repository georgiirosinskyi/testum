## Server Configuration File

### Language

```
language: en
```

- **language** — interface language. Supported values: `"uk"` (Ukrainian) and `"en"` (English).
  Without this line the language is that of the operating system: Ukrainian on a Ukrainian or Russian system, English on any other and when the system has no language set (some servers). The environment variable `TESTUM_LANGUAGE` (`uk` or `en`) replaces the system language.
  This setting controls all user-facing text: registration form labels, quiz buttons, progress indicators, validation error messages, and results display.
  The admin panel (overview, quizzes, archive, settings, access) and the server messages it shows use the same language.
  The `answers.csv` and `users.csv` files have headers in this language too; files of earlier runs keep theirs.
  Hot-reloadable — changes are applied immediately when saved via the admin panel; an open admin page switches language after a reload.

### Extra answers-with-users CSV export

```
extra_answers_with_users_csv: true
```

- **extra_answers_with_users_csv** — when set to `true`, the server generates
  a **third** CSV file alongside the standard answers and users CSVs. The
  `extra_` prefix signals that this is generated in addition to the two
  default files; `answers_with_users` describes exactly what is combined.
  The file is named `answers_with_users.csv`, is in the archive folder of the run and has one row
  per submitted answer, with `user_id`, `username`, and any registration
  fields configured under `registration.fields` prepended to the usual
  answer columns. This makes downstream analysis easier — you don't have to
  join the two existing CSVs yourself.
  Default is `false`. Hot-reloadable — the change takes effect on the next
  quiz switch or quiz restart.

### Question navigation

```
question_navigation: true
```

- **question_navigation** — shows the numbered question buttons on the quiz page in quizzes
  that do not allow skipping (`allow_skip_questions` is off). With them a user can go back to
  questions they have already opened. Quizzes that allow skipping always have the buttons.
  Default is `false`: no buttons, questions go one after another.
  Hot-reloadable. In the admin **Settings** section (Form view): **Question navigation when skipping is off**.

---

### Section `server`

```
server:
  host: "0.0.0.0"
  port: 8080
  include_ipv6: false
  url_format: "http://{IP}:{PORT}/"
```

- **host** — determines which network interfaces the server accepts connections on.
  - `"127.0.0.1"` — the server will only be accessible from the same computer (locally).
  - `"0.0.0.0"` — the server will be accessible to all devices on the local network (via Wi-Fi or Ethernet).
  Use `"0.0.0.0"` if other devices on your local network will be connecting to the quiz.
- **port** — the port on which the server runs.
  By default, `8080` is used. If this port is occupied, you can change it to another, such as `8000`.
  You can also set it on the command line with `testum --port 8000`, which overrides the config file.
- **include_ipv6** — whether to include IPv6 addresses in the network interfaces list.
  Default is `false`. If set to `true`, IPv6 addresses will be shown in the list of URLs for accessing from other devices.
- **url_format** — URL format for displaying in the admin panel.
  Default is `"http://{IP}:{PORT}/"`. Use placeholders `{IP}` and `{PORT}`.
  Example for reverse proxy: `"http://{IP}/testum/"`

---

### Section `paths`

```
paths:
  quizzes_dir: "quizzes"
  archive_dir: "archive"
  static_dir: "static"
```

The `paths` section defines the location of service folders. If the specified directories don't exist, they are created automatically on first launch.

- **quizzes_dir: "quizzes"**
  Directory for storing quizzes in YAML format.
  On first launch, an example quiz `default.yaml` is created here.
  It can also contain an **`imgs`** subfolder where images used in questions are stored.

- **archive_dir: "archive"**
  The archive of quiz runs. Every quiz switch or restart creates a folder `YYYY-MM-DD-HHMMSS-<quiz>` in it with all data of that run:
  - `answers.csv` — user answers with the date and time of each answer;
  - `users.csv` — user data with registration fields, grade and the total quiz time (HH:MM:SS);
  - `answers_with_users.csv` — only when `extra_answers_with_users_csv: true`: per-answer rows with `user_id`, `username`, and registration fields prepended to each answer;
  - `server.log` — the server log of this run;
  - `summary.json` — numbers for the **Archive** table (internal file).
  The CSV files open in any spreadsheet editor (Excel, Google Sheets). The `logs_dir` and `csv_dir` options of earlier versions are no longer used: if a config file has them, the server ignores them (with a warning in the log).

- **static_dir: "static"**
  Directory with static web files.
  The main file **index.html** is a service file that is generated or updated automatically.
  You don't need to edit it manually.

---

### Section `admin`

```
admin:
  master_key: a1
  trusted_ips:
    - "127.0.0.1"
```

- **master_key** — access key to the administrative interface.
  After 10 wrong keys within a minute, login from that IP address is refused until the minute passes.
  If a key **is specified**, the administrator can open the control panel from any device on the network by entering this key.
  If a key **is not specified**, the admin panel will be accessible **only from local addresses** (for example, `127.0.0.1` or `localhost`), and in this case, entering a key **is not required**.
- **trusted_ips** — IP addresses that open the admin panel without the key. Default: only `127.0.0.1` (this same computer).
  Give exact addresses, ranges are not supported. The list replaces the default, so keep `127.0.0.1` in it.
  In any case the admin panel is available only from private (local) networks. Hot-reloadable.

---

### Section `registration` (optional)

```
registration:
  approve: false
  username_label: "Ім'я користувача"
  fields:
    - Grade
    - School
  disabled_fields:
    - Teacher
    - City
  field_options:
    Grade:
      - "9"
      - "10"
      - "11"
```

This section defines how users register before taking quizzes.

- **approve**
  If set to `true`, the user will not be able to start the quiz immediately after filling out the form — their request will be added to a waiting list, and the administrator must approve it manually. Until then the user can correct the name and the other fields: a click on the name at the top of the page (with the ✎ icon) opens a dialog (**Save changes**); the administrator sees the new data right away. Once the administrator approves the user, the data can no longer be changed and an open dialog closes by itself.
  If the value is `false`, the user can start the quiz immediately after registration.
  The `testum.yaml` the server creates on the first start has `approve: true`; without this line in the file it is `false`.

- **username_label**
  Customizes the label text for the username input field in the registration form.
  Default: follows the `language` setting — `"Ім'я користувача"` for `uk`, `"Username"` for `en`.
  Usage examples:
  ```
  username_label: "Full Name"
  username_label: "Student ID"
  username_label: "Прізвище та ім'я"
  ```
  This label appears in both the registration form and the dialog for editing the data while waiting for approval.
  Supports special characters, emojis, and multilingual text.

- **fields**
  Additional registration fields that appear in the form before starting the quiz.
  For example:
  ```
  fields:
    - Grade
    - School
    - City
  ```
  All collected data is automatically saved to the CSV results file.

- **disabled_fields**
  Additional registration fields that are kept in the config but are not shown on the registration form. Use this to "park" fields you toggle on and off often without losing their names.

  In the admin **Settings** section (Form view), every additional field shows a checkbox: uncheck it to move the field from `fields` to `disabled_fields`, check it to move the field back. Saving the form simply shuffles each field between the two lists — nothing is deleted, so you can re-enable a field in one click later.

- **field_options**
  Fixed values for additional fields: field name → list of values. Such a field is a drop-down list (with search) instead of a text input, in the same order as the values are given; the server accepts only a value from the list (also when the data is edited while waiting for approval). On the admin overview the column of such a field sorts in the order of the values, not alphabetically. Fields without values take any text.
  In the admin **Settings** form the values are a list under each field (closed, opened with **Values to choose from**): add, edit, remove and move them up or down.

---

### Section `appearance` (optional)

```
appearance:
  background_color: "#1f2937"
  background_image: "/imgs/background.jpg"
  logo_left: "/imgs/logo.png"
  logo_right: ""
```

The background and the logos of the user quiz page.

- **background_color** — a hex color (`#rgb` or `#rrggbb`). Default: dark `#1f2937`.
- **background_image** — an image that covers the whole page instead of the color: a file from `quizzes/imgs/` (written as `/imgs/name.jpg`) or a full `https://` URL. Empty (default) — color only. The color stays under the image while it loads.
- **logo_left**, **logo_right** — logos in the top left and top right corners: a file from `quizzes/imgs/` or a full `https://` URL. Empty by default, which means no logos. A logo is 120 px wide and appears only on screens wider than 1100 px, so it does not get in the way of the questions.
  Before version 2.1.0 the logos were the files `static/img/top-left.png` and `top-right.png`. If you replaced them with your own, set `logo_left: "/img/top-left.png"` and `logo_right: "/img/top-right.png"`.

In the admin **Settings** section (Form view) the **Quiz page background** block switches between **Color** (a color picker with suggested colors) and **Image** (choose a file from `quizzes/imgs/` with **Choose** or type a path or URL) and shows a preview. Hot-reloadable: the quiz page gets the new background right after saving. The logos are chosen the same way in the **Logos on the quiz page** block.

---

### Section `quizzes` (optional)

```
quizzes:
  - name: "Basic Math Quiz"
    download_path: "https://example.com/quizzes/math.zip"
    folder: "math_questions/"
```

This section allows the administrator to download quizzes from external sources through the administrative interface.

- **name** — the name of the quiz that appears in the admin panel.
- **download_path** — link to an archive with the quiz (for example, `.zip`).
- **folder** — the folder **inside the archive** that holds the quizzes. Its contents are copied straight into `quizzes/`; files with the same names are replaced. If the archive has no such folder, the download fails with an error.

---

### Section `tunnel` (optional)

**Option 1: Fetch config from server**
```
tunnel:
  server: "tunnel.example.com"
  public_key: "keys/id_ed25519.pub"
  private_key: "keys/id_ed25519"
  socket_name: "my-quiz-socket"  # Optional: Fixed socket name (default: random 6-8 chars)
  # Config will be fetched from https://tunnel.example.com/tunnel_config.yaml
```

**Option 2: Local config (bypasses server fetch)**
```
tunnel:
  server: "tunnel.example.com"
  public_key: "keys/id_ed25519.pub"
  private_key: "keys/id_ed25519"
  config:  # Optional: Provide locally to skip fetching from server
    username: "tunneluser"
    socket_directory: "/var/run/tunnels"
    base_url: "https://tunnel.example.com/tests"
```

The `tunnel` section allows you to configure an SSH tunnel for public access to your local server through an external tunnel server. This is useful for:
- Running quizzes from a local computer without port forwarding configuration
- Temporary public access without dedicated hosting
- Classroom environments where students connect from outside the local network

**Parameters:**

- **server** — domain name or IP address of the tunnel server (e.g., `"tunnel.example.com"`).
  This is the server that provides public access to your local Testum instance.

- **public_key** — path to the SSH public key file.
  If the file doesn't exist, Testum will automatically generate an ED25519 key pair.
  Example: `"keys/id_ed25519.pub"`

- **private_key** — path to the SSH private key file.
  Used for authentication on the tunnel server.
  Example: `"keys/id_ed25519"`

- **socket_name** (optional) — fixed socket name instead of random generation.
  Allows having a predictable URL for public access through the tunnel.
  If not specified, a random identifier of 6-8 characters is generated.
  Required for sending files between servers: it is the name other servers use to reach this one.
  Use letters, digits, `-`, `_` and `.`.
  After a disconnect, the same name may be busy for up to 5 minutes, until the tunnel server removes the old socket file. To avoid this, add `StreamLocalBindUnlink yes` to the sshd config of the tunnel server.
  Example: `"my-quiz-socket"`

- **config** (optional subsection) — local tunnel configuration.
  If provided, Testum will use this configuration instead of fetching from the server.
  - **username** — SSH user for tunnel server connection
  - **socket_directory** — directory on server for Unix domain sockets
  - **base_url** — base URL for tunnel access (e.g., `"https://tunnel.example.com/tests"`)

**How it works:**

1. **Automatic key generation**: If keys are missing, Testum automatically creates an ED25519 key pair without a passphrase.

2. **Admin panel control**: Open the administrative panel to view the tunnel status.

3. **Copy public key**: Copy the generated public key and add it to the `~/.ssh/authorized_keys` file on your tunnel server.

4. **Connect**: Click the "Connect" button in the admin panel to establish the tunnel.

5. **Public URL**: Once connected, a public URL will be displayed (e.g., `https://tunnel.example.com/tests/a3f7b2/`).

6. **Auto-reconnect**: If the connection drops, Testum automatically attempts to restore it.

**Server requirements:**
- The tunnel server must support Unix domain socket forwarding
- The server must provide a `tunnel_config.yaml` endpoint at `https://[server]/tunnel_config.yaml` with the following parameters:
  ```yaml
  username: tunneluser
  socket_directory: /var/run/tunnels
  base_url: https://tunnel.example.com/tests
  ```

**Security notes:**
- SSH keys are generated without a passphrase for automated connection
- The private key is stored with 600 permissions (owner only)
- Connection is admin-initiated (no auto-connect on startup)
- Connection status is displayed in real-time via WebSocket
- Visitors through the tunnel cannot open the admin panel: their real address is public. Testum takes it from the last entry of the `X-Forwarded-For` header, so the proxy of the tunnel server must append the visitor's address there (in nginx, `$proxy_add_x_forwarded_for`)
